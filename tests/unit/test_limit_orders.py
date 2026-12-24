"""Limit-entry support: intent/config contract, PaperBroker, runner pending lifecycle,
Binance adapter fill/partial-fill, research outcome audit parity."""
from __future__ import annotations

import copy
import time
from types import SimpleNamespace

import pytest

from src.execution.binance_broker import BinanceMarginBroker
from src.execution.brokers import BrokerEvent, Position
from src.execution.decision_sources import DecisionView, StrategyDecisionSource
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import FixedSlTpPolicy
from src.execution.executor import ExecutorConfig
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.execution.paper_broker import PaperBroker
from src.pipeline.data import load_system_config
from src.pipeline.strategy_decision import builder as sb
from src.pipeline.strategy_decision.config import cost_model, load_decision_config, validate_decision_config
from src.pipeline.strategy_decision.outcome_audit import simulate_selected
from src.store import artifacts

ROOT = "XAUTUSDT"
TS = 1_000_000
BARS = [
    {"open_time": TS, "open": 100.0, "high": 101.0, "low": 99.5, "close": 100.0},
    {"open_time": TS + 900_000, "open": 100.0, "high": 101.0, "low": 99.5, "close": 100.0},
    {"open_time": TS + 1_800_000, "open": 100.0, "high": 101.0, "low": 98.0, "close": 100.0},
    {"open_time": TS + 2_700_000, "open": 100.0, "high": 112.0, "low": 99.0, "close": 111.0},
]
COST = {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0}


def _cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    return load_system_config()


def _limit_intent(entry=99.0, sl=90.0, tp=120.0, *, timeout=15, ref="l1", side="LONG"):
    return OrderIntent(ROOT, side, "limit", entry, sl, tp, 0.5, ref, "rls", "strat", 10,
                       "strategy_decision", limit_price=entry, pending_timeout_min=timeout)


def _view(ts, ref="l1", entry=99.0, sl=90.0, tp=120.0, timeout=15):
    return DecisionView(ROOT, ts, "enter", ref, "strategy_decision", "rls", "strat", 10,
                        _limit_intent(entry, sl, tp, timeout=timeout, ref=ref))


def _pbroker():
    return PaperBroker(ROOT, FixedSlTpPolicy(sl_slippage_buffer=1.0), taker_fee_rate=0.001, sl_slippage_buffer=1.0)


class SeqSource:
    def __init__(self, view=None):
        self.current = view

    def latest(self, symbol, *, as_of=None):
        return self.current


def test_limit_intent_validation_and_decision_source_mapping(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    ok = _limit_intent()
    assert ok.validation_error() is None
    assert _limit_intent(timeout=0).validation_error().find("pending_timeout_min") >= 0
    assert _limit_intent(entry=130.0).validation_error().find("LONG order must satisfy") >= 0
    # source artifact → OrderIntent carries limit price + timeout, not lost
    p = {"stage": "strategy_decision", "key": "lim1", "ts": TS, "symbol": ROOT,
         "release": "ema_macro_trend_xaut_v1", "strategy_id": "ema_trend",
         "decision": {"action": "enter", "side": "long",
                      "order_intent": {"order_type": "limit", "entry": 99.0, "stop_loss": 90.0,
                                       "take_profit": 120.0, "pending_timeout_min": 45}}}
    artifacts.write_artifact("strategy_decision", ROOT, TS, "lim1", p, cfg)
    v = StrategyDecisionSource(cfg=cfg, cache_ttl=0).latest(ROOT)
    assert v is not None and v.intent is not None
    assert v.intent.order_type == "limit" and v.intent.limit_price == 99.0
    assert v.intent.pending_timeout_min == 45 and v.intent.entry_ref == 99.0


def test_order_type_config_contract_and_default_behavior():
    b = load_decision_config(path="research/step4/base/strategy_decision.macro_pullback_btc_v1.yaml")
    assert b["order_types"] == ["market"] and b["default_order_type"] == "market"
    assert load_decision_config("BTCUSDT")["order_types"] == ["market"]
    assert load_decision_config("BTCUSDT")["default_order_type"] == "market"
    assert load_decision_config("XAUTUSDT")["order_types"] == ["market"]
    assert load_decision_config("XAUTUSDT")["default_order_type"] == "market"
    # vp reference emits limit; its base declares [limit]
    vp = load_decision_config(path="research/step4/base/strategy_decision.vp_regime.yaml")
    assert vp["order_types"] == ["limit"] and vp["default_order_type"] == "limit"
    bad = copy.deepcopy(b); bad["order_types"] = ["limit"]; bad["default_order_type"] = "limit"
    with pytest.raises(ValueError):
        validate_decision_config(bad)  # params.order_type=market not allowed
    bad2 = copy.deepcopy(b); bad2["default_order_type"] = "limit"
    with pytest.raises(ValueError):
        validate_decision_config(bad2)


def test_paper_broker_limit_touch_and_expiry():
    br = _pbroker()
    br.on_bar(BARS[0])
    assert br.place_limit_order(ROOT, "BUY", 0.5, 99.0, stop_loss=90.0, take_profit=120.0,
                                expires_ts=TS + 1_800_000)
    assert br.get_position(ROOT) is None
    br.on_bar(BARS[1])                      # low 99.5: no touch
    assert br.get_position(ROOT) is None and br.drain_events() == []
    br.on_bar(BARS[2])                      # low 98.0: touch; fill at limit (99), not open
    ev = br.drain_events()
    assert [e.kind for e in ev] == ["fill"] and ev[0].price == 99.0
    pos = br.get_position(ROOT)
    assert pos is not None and pos.entry_price == 99.0 and pos.stop_loss == 90.0
    # untouched + expired: no fill, pending cleared
    br2 = _pbroker(); br2.on_bar(BARS[0])
    br2.place_limit_order(ROOT, "BUY", 0.5, 98.0, stop_loss=90.0, take_profit=120.0,
                          expires_ts=TS + 900_000)
    br2.on_bar(BARS[1]); br2.on_bar(BARS[2])
    assert br2.get_position(ROOT) is None and br2.drain_events() == []
    assert br2.cancel_all_symbol_orders(ROOT) is True


def _runner(cfg, tmp_path, source, broker):
    pol = FixedSlTpPolicy(sl_slippage_buffer=1.0)
    led = ExecutionLedger(ROOT, root=tmp_path)
    ec = ExecutorConfig(symbol=ROOT, precision_qty=3, min_order_qty=0.01,
                        sl_slippage_buffer=1.0, taker_fee_rate=0.001)
    return ExecutionRunner(ROOT, decision_source=source, broker=broker, exit_policy=pol,
                           ledger=led, balance_usdt=1000.0, cap_usdt=1000.0, executor_cfg=ec)


def test_runner_limit_fills_on_touch_and_newer_enter_replaces_pending(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    src = SeqSource(_view(TS, "l1", timeout=60)); br = _pbroker()
    r = _runner(cfg, tmp_path, src, br)
    r.on_bar(BARS[0])
    old_ref = r.status()["pending"]
    assert old_ref and br.get_position(ROOT) is None
    # newer ENTER while a resting limit is pending: cancels old pending and submits l2
    src.current = _view(TS + 900_000, "l2", timeout=60)
    r.on_bar(BARS[1])
    ev = r.ledger.events()
    assert [e["decision_ref"] for e in ev if e["type"] == "submitted"] == ["l1", "l2"]
    assert any(e["type"] == "cancelled" and e["execution_ref"] == old_ref
               and e["reason"] == "superseded_by_newer_enter" for e in ev)
    assert r.status()["pending"] and r.status()["pending"] != old_ref and br.get_position(ROOT) is None
    # touch fill on l2; protect; open position must not be replaced by l3
    r.on_bar(BARS[2])
    assert r.status()["pending"] is None and r.status()["open"]
    assert r.ledger.open_state()["filled"]["price"] == 99.0
    assert r.ledger.open_state()["filled"]["qty"] > 0
    src.current = _view(TS + 2_700_000, "l3", timeout=60)
    r.on_bar({"open_time": TS + 2_700_000, "open": 100.0, "high": 101.0, "low": 99.5, "close": 100.0})
    assert [e["decision_ref"] for e in r.ledger.events() if e["type"] == "submitted"] == ["l1", "l2"]


def test_runner_limit_timeout_cancels_without_position(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    src = SeqSource(_view(TS, "l1", timeout=1)); br = _pbroker()
    r = _runner(cfg, tmp_path, src, br)
    r.on_bar(BARS[0])                       # expires at TS + 60_000
    assert r.status()["pending"]
    r.on_bar(BARS[1])                       # TS + 900_000 > expiry; untouched
    assert r.status()["pending"] is None
    ev = r.ledger.events()
    assert any(e["type"] == "cancelled" and e["reason"] == "pending_timeout" for e in ev)
    assert br.get_position(ROOT) is None and r.ledger.open_state() is None
    assert r.status()["open"] is None


def test_runner_restart_cancels_stale_unfilled_pending(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    led = ExecutionLedger(ROOT, root=tmp_path)
    led.append({"type": "submitted", "execution_ref": "ex_stale", "owner": "ex_stale",
                "symbol": ROOT, "ts": TS, "order_type": "limit", "entry_ref": 99.0,
                "limit_price": 99.0, "pending_timeout_min": 120, "qty": 0.5, "mode": "live"})
    br = _pbroker()
    r = _runner(cfg, tmp_path, SeqSource(None), br)
    assert r.ledger.open_state() is None
    assert any(e["type"] == "cancelled" and e["reason"] == "restart_pending_cleanup"
               for e in r.ledger.events())
    assert r.status()["blocked"] == ""


class FakeLimitClient:
    def __init__(self):
        self.position = None; self.avg = 0.0; self.trades = []
        self.placed = []; self.cancelled = 0; self.oco = None

    def get_symbol_position(self, symbol): return self.position
    def get_avg_entry_price(self, symbol, net): return self.avg
    def get_ticker_price(self, symbol): return 100.0
    def get_my_trades(self, symbol, limit=500): return list(self.trades)
    def place_limit_order(self, symbol, side, qty, price):
        self.placed.append((side, qty, price)); return 77
    def cancel_all_symbol_orders(self, symbol):
        self.cancelled += 1; return True
    def execute_market_close(self, symbol): return True


def test_binance_limit_place_fill_partial_cancels_remainder():
    c = FakeLimitClient(); b = BinanceMarginBroker(c, ROOT, bar_ms=900_000)
    oid = b.place_limit_order(ROOT, "BUY", 1.0, 99.0, stop_loss=90.0, take_profit=120.0,
                              expires_ts=TS + 7_200_000)
    assert oid == "77" and c.placed == [("BUY", 1.0, 99.0)]
    b.on_bar({"close": 100.0})
    assert b.drain_events() == [] and c.cancelled == 0
    # partial fill: 0.4 of 1.0 → fill event + cancel remaining order
    c.position = SimpleNamespace(net_qty=0.4); c.avg = 99.0
    b.on_bar({"close": 99.0})
    ev = b.drain_events()
    assert len(ev) == 1 and ev[0].kind == "fill" and ev[0].qty == 0.4 and ev[0].price == 99.0
    assert c.cancelled == 1 and b._pending is None and b._cancel_remainder is False
    assert b._tracked["qty"] == 0.4 and b._tracked["sl"] == 90.0


def _obars():
    return [
        {"open_time": 0, "open": 100.0, "high": 101.0, "low": 99.5, "close": 100.0},
        {"open_time": 900_000, "open": 100.0, "high": 101.0, "low": 98.0, "close": 100.0},
        {"open_time": 1_800_000, "open": 100.0, "high": 112.0, "low": 99.0, "close": 111.0},
    ]


def _sel(limit=99.0, timeout=30):
    return {"side": "long", "order_intent": {"order_type": "limit", "entry": limit,
            "limit_price": limit, "stop_loss": 90.0, "take_profit": 110.0,
            "pending_timeout_min": timeout}}


def test_outcome_audit_limit_touch_timeout_and_parity():
    bars = _obars()
    sim = simulate_selected("XAUTUSDT", 0, _sel(), bars, COST)
    assert sim["status"] == "resolved"
    o = sim["outcome"]
    assert o["entry"] == 99.0 and o["order_type"] == "limit" and o["limit_price"] == 99.0
    assert o["fill_ts"] == 900_000 and o["fill_wait_bars"] == 1 and o["exit_reason"] == "tp"
    assert o["limit_price"] == o["entry"]
    # limit_price is the fill price even when entry is a different reference
    s2 = _sel(); s2["order_intent"]["entry"] = 100.0
    sim_ref = simulate_selected("XAUTUSDT", 0, s2, bars, COST)
    assert sim_ref["status"] == "resolved" and sim_ref["outcome"]["entry"] == 99.0
    # untouched within 1-bar pending timeout → no fill, not an open trade
    sim2 = simulate_selected("XAUTUSDT", 0, _sel(timeout=1), bars, COST)
    assert sim2["status"] == "pending" and sim2["reason"] == "pending_timeout"
    # market remains unchanged
    m = {"side": "long", "order_intent": {"order_type": "market", "entry": 100.0,
         "stop_loss": 90.0, "take_profit": 110.0}}
    sm = simulate_selected("XAUTUSDT", 0, m, bars, COST)
    assert sm["status"] == "resolved" and sm["outcome"]["entry"] == 100.0


def test_actual_audit_after_limit_fill(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    src = SeqSource(_view(TS, "l1", tp=110.0, timeout=60)); br = _pbroker()
    r = _runner(cfg, tmp_path, src, br)
    r.on_bar(BARS[0]); r.on_bar(BARS[1]); r.on_bar(BARS[2]); r.on_bar(BARS[3])
    tr = r.ledger.closed_trades()
    assert len(tr) == 1
    assert tr[0]["filled"]["price"] == 99.0 and tr[0]["closed"]["reason"] == "tp"
    from src.stages.execution_outcome_audit import audit_symbol
    st = audit_symbol(ROOT, cfg)
    assert st["written"] == 1 and st["resolved"] == 1
    audits = artifacts.list_artifacts("execution_outcome_audit", ROOT, cfg)
    a = audits[0]
    assert a["basis"] == "executed_order" and a["outcome"]["entry"] == 99.0
    assert a["outcome"]["exit"] == 110.0 and a["outcome"]["exit_reason"] == "tp"
    assert a["selected"]["order_intent"]["order_type"] == "limit"
