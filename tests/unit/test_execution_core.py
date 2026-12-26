"""New execution core: DecisionSource → OrderIntent → PaperBroker/ExecutionRunner → ledger → actual audit."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.execution.brokers import BrokerEvent, Position
from src.execution.decision_sources import (DecisionView, PortfolioDecisionSource,
                                             StrategyDecisionSource)
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import FixedSlTpPolicy
from src.execution.executor import ExecutorConfig
from src.execution.ledger import ExecutionLedger, make_execution_ref
from src.execution.paper_broker import PaperBroker
from src.execution.reconciler import reconcile
from src.pipeline.data import load_system_config
from src.store import artifacts

ROOT = "XAUTUSDT"
TS = 1_000_000
BARS = [
    {"open_time": TS, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
    {"open_time": TS + 900_000, "open": 100.0, "high": 111.0, "low": 99.0, "close": 110.0},
    {"open_time": TS + 1_800_000, "open": 110.0, "high": 112.0, "low": 109.0, "close": 111.0},
]
COST = {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0}


def _cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    return load_system_config()


def _write_strategy(cfg, *, ts=TS, key="d1", side="long", entry=100.0, sl=90.0, tp=110.0):
    p = {"stage": "strategy_decision", "key": key, "ts": ts, "symbol": ROOT,
         "release": "xaut_pdva_short_r1", "strategy_id": "xaut_pdva_short", "priority": 10,
         "decision": {"action": "enter", "side": side,
                      "order_intent": {"order_type": "market", "entry": entry,
                                       "stop_loss": sl, "take_profit": tp, "risk_pct": 0.5}}}
    artifacts.write_artifact("strategy_decision", ROOT, ts, key, p, cfg)
    return p


def _runner(cfg, tmp_path, source=None, policy=None, broker=None):
    src = source or StrategyDecisionSource(cfg=cfg, cache_ttl=0)
    pol = policy or FixedSlTpPolicy(sl_slippage_buffer=1.0)
    br = broker or PaperBroker(ROOT, pol, taker_fee_rate=0.001, sl_slippage_buffer=1.0)
    led = ExecutionLedger(ROOT, root=tmp_path)
    ec = ExecutorConfig(symbol=ROOT, precision_qty=3, min_order_qty=0.01,
                        sl_slippage_buffer=1.0, taker_fee_rate=0.001)
    return ExecutionRunner(ROOT, decision_source=src, broker=br, exit_policy=pol, ledger=led,
                           balance_usdt=1000.0, cap_usdt=1000.0, executor_cfg=ec)


def test_strategy_decision_source_maps_intent_and_hold(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    _write_strategy(cfg)
    src = StrategyDecisionSource(cfg=cfg, cache_ttl=0)
    v = src.latest(ROOT)
    assert v is not None and v.ts == TS and v.action == "enter" and v.decision_ref == "d1"
    assert v.source_stage == "strategy_decision"
    assert v.intent is not None and v.intent.side == "LONG" and v.intent.stop_loss == 90.0
    assert v.priority == 10
    # HOLD artifact at a later ts → no intent
    later = TS + 900_000
    p = {"stage": "strategy_decision", "key": "d2", "ts": later, "symbol": ROOT,
         "release": "xaut_pdva_short_r1", "strategy_id": "xaut_pdva_short",
         "decision": {"action": "hold", "side": "none", "order_intent": None}}
    artifacts.write_artifact("strategy_decision", ROOT, later, "d2", p, cfg)
    v2 = src.latest(ROOT)
    assert v2 is not None and v2.ts == later and v2.action == "hold" and v2.intent is None


def test_portfolio_decision_source_maps_selected(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    sel = {"release": "xaut_pdva_short_r1", "strategy": "xaut_pdva_short", "priority": 10,
           "side": "short", "decision_key": "ck",
           "order_intent": {"order_type": "market", "entry": 100.0, "stop_loss": 110.0,
                            "take_profit": 80.0, "risk_pct": 0.5}}
    p = {"stage": "portfolio_decision", "key": "p1", "ts": TS, "symbol": ROOT,
         "selected": sel, "candidates": [sel], "suppressed_by_priority": []}
    artifacts.write_artifact("portfolio_decision", ROOT, TS, "p1", p, cfg)
    v = PortfolioDecisionSource(cfg=cfg, cache_ttl=0).latest(ROOT)
    assert v is not None and v.source_stage == "portfolio_decision" and v.decision_ref == "p1"
    assert v.intent is not None and v.intent.side == "SHORT" and v.intent.take_profit == 80.0
    assert v.intent.priority == 10 and v.action == "enter"


def test_paper_broker_next_open_tp_sl_and_gap():
    pol = FixedSlTpPolicy(sl_slippage_buffer=1.0)
    br = PaperBroker(ROOT, pol, taker_fee_rate=0.001, sl_slippage_buffer=1.0)
    # bar0: place market order — no same-bar fill
    br.on_bar(BARS[0])
    oid = br.place_market_order(ROOT, "BUY", 0.5, stop_loss=90.0, take_profit=110.0)
    assert oid and br.get_position(ROOT) is None and br.drain_events() == []
    # bar1: fill at open=100, TP=110 same bar; fee recorded
    br.on_bar(BARS[1])
    ev = br.drain_events()
    assert [e.kind for e in ev] == ["fill", "exit"]
    assert ev[0].price == 100.0 and ev[1].price == 110.0 and ev[1].reason == "tp"
    assert ev[1].fee > 0 and br.get_position(ROOT) is None
    # SL gap-through: entry at 100, next bar opens 85 (< SL 90) → exit at open - buffer = 84
    br2 = PaperBroker(ROOT, pol, taker_fee_rate=0.001, sl_slippage_buffer=1.0)
    br2.on_bar({"open_time": 0, "open": 100, "high": 101, "low": 99, "close": 100})
    br2.place_market_order(ROOT, "BUY", 1.0, stop_loss=90.0, take_profit=120.0)
    br2.on_bar({"open_time": 900_000, "open": 100, "high": 101, "low": 99, "close": 100})
    br2.drain_events()
    br2.on_bar({"open_time": 1_800_000, "open": 85, "high": 86, "low": 84, "close": 85})
    ex = [e for e in br2.drain_events() if e.kind == "exit"][0]
    assert ex.reason == "sl" and ex.price == 84.0 and ex.gap_stop is True


def test_runner_one_order_actual_tp_and_audit(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    _write_strategy(cfg)
    r = _runner(cfg, tmp_path)
    r.run_bars(BARS[:2])
    led = r.ledger
    assert len(led.closed_trades()) == 1
    trade = led.closed_trades()[0]
    assert trade["filled"]["price"] == 100.0 and trade["closed"]["price"] == 110.0
    assert trade["closed"]["reason"] == "tp"
    # already closed; same decision must not be re-entered
    r.run_bars(BARS[2:])
    assert len(led.closed_trades()) == 1 and led.open_state() is None
    # actual audit generated from ledger (not selected counterfactual)
    from src.stages.execution_outcome_audit import audit_symbol
    st = audit_symbol(ROOT, cfg)
    assert st["written"] == 1 and st["resolved"] == 1
    audits = artifacts.list_artifacts("execution_outcome_audit", ROOT, cfg)
    assert len(audits) == 1
    a = audits[0]
    assert a["basis"] == "executed_order" and a["counterfactual"] is False
    assert a["execution_ref"] == trade["execution_ref"] and a["outcome"]["actual"] is True
    assert a["outcome"]["entry"] == 100.0 and a["outcome"]["exit"] == 110.0
    assert a["outcome"]["exit_reason"] == "tp"
    assert a["selected"]["release"] == "xaut_pdva_short_r1"
    # idempotent reuse
    assert audit_symbol(ROOT, cfg)["reused"] == 1


class SeqSource:
    def __init__(self, views):
        self.views = views
        self.current = views[0]

    def latest(self, symbol, *, as_of=None):
        return self.current


def _view(ts, ref, side="LONG"):
    from src.execution.intents import OrderIntent
    intent = OrderIntent(ROOT, side, "market", 100.0, 90.0 if side == "LONG" else 110.0,
                         120.0 if side == "LONG" else 80.0, 0.5, ref, "rls", "strat", 10, "strategy_decision")
    return DecisionView(ROOT, ts, "enter", ref, "strategy_decision", "rls", "strat", 10, intent)


def test_runner_ignores_decision_while_busy_and_does_not_reenter_stale(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    src = SeqSource([_view(TS, "d1")])
    r = _runner(cfg, tmp_path, source=src)
    b0 = {"open_time": TS, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0}
    b1 = {"open_time": TS + 900_000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0}
    b2 = {"open_time": TS + 1_800_000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0}
    b3 = {"open_time": TS + 2_700_000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0}
    r.on_bar(b0)                                  # submit d1
    r.on_bar(b1)                                  # fill d1 (no TP: tp=120)
    src.current = _view(TS + 1_800_000, "d2")     # new selected while busy
    r.on_bar(b2)                                  # d2 must be skipped, watermark advances
    assert r.broker.execute_market_close(ROOT)    # manual actual exit
    r.on_bar(b3)                                  # process exit; stale d2 must not execute
    refs = [e for e in r.ledger.events() if e.get("type") == "submitted"]
    assert len(refs) == 1
    assert refs[0]["decision_ref"] == "d1"
    assert r.ledger.open_state() is None


def test_reconciler_orphan_missing_open_flat(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    led = ExecutionLedger(ROOT, root=tmp_path)

    class B:
        def __init__(self, pos): self.pos = pos
        def get_position(self, symbol): return self.pos

    pos = Position(ROOT, "LONG", 1.0, 100.0, 90.0, 110.0)
    assert reconcile(ROOT, led, B(pos)).status == "orphan_position"
    assert reconcile(ROOT, led, B(None)).status == "flat"
    led.append({"type": "submitted", "execution_ref": "ex1", "symbol": ROOT, "ts": 1})
    assert reconcile(ROOT, led, B(None)).status == "pending"
    led.append({"type": "filled", "execution_ref": "ex1", "ts": 2, "price": 100.0, "qty": 1.0})
    assert reconcile(ROOT, led, B(None)).status == "missing_position"
    assert reconcile(ROOT, led, B(pos)).status == "open"


def test_sizing_risk_base_is_cap_then_equity_and_min_qty(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    v = _view(TS, "sizing")
    r = _runner(cfg, tmp_path, source=SeqSource([v]))
    r.cap_usdt = 100.0; r.balance_usdt = 1000.0
    q_cap = r.size(v.intent)
    r.cap_usdt = None
    q_equity = r.size(v.intent)
    assert 0 < q_cap < q_equity
    # 0.1% of cap 100 = $0.10 → below min qty for the current config → zero (never round up)
    r.cap_usdt = 100.0; r.risk_pct_override = 0.1
    assert r.size(v.intent) == 0.0


def test_paper_reset_refuses_non_paper_and_clears_paper(tmp_path, monkeypatch):
    from src.execution.paper_replay import reset_paper_state
    cfg = _cfg(tmp_path, monkeypatch)
    led = ExecutionLedger(ROOT, root=tmp_path)
    led.append({"type": "submitted", "execution_ref": "ex1", "symbol": ROOT, "ts": 1, "mode": "paper"})
    reset_paper_state(ROOT, cfg)
    assert not led.path.exists()
    led.append({"type": "submitted", "execution_ref": "ex2", "symbol": ROOT, "ts": 2, "mode": "live"})
    with pytest.raises(ValueError):
        reset_paper_state(ROOT, cfg)


class ManualBroker:
    """Broker test double: pending entries wait until explicitly filled (to test replacement)."""
    def __init__(self):
        self.pending = None
        self.position = None
        self.events = []
        self._seq = 0

    def on_bar(self, bar):
        pass

    def drain_events(self):
        out, self.events = self.events, []
        return out

    def get_position(self, symbol):
        return self.position

    def get_avg_entry_price(self, symbol, qty):
        return self.position.entry_price if self.position else 0.0

    def place_market_order(self, symbol, side, qty, *, stop_loss=None, take_profit=None):
        if self.pending is not None or self.position is not None:
            return None
        self._seq += 1
        oid = f"m-{self._seq}"
        self.pending = {"side": side, "qty": qty, "stop_loss": stop_loss,
                        "take_profit": take_profit, "order_id": oid}
        return oid

    def place_limit_order(self, symbol, side, qty, price, *, stop_loss=None,
                          take_profit=None, expires_ts=None):
        if self.pending is not None or self.position is not None:
            return None
        self._seq += 1
        oid = f"l-{self._seq}"
        self.pending = {"side": side, "qty": qty, "price": price, "stop_loss": stop_loss,
                        "take_profit": take_profit, "expires_ts": expires_ts, "order_id": oid}
        return oid

    def fill(self, ts, price=100.0):
        p, self.pending = self.pending, None
        assert p is not None
        self.position = Position("XAUTUSDT", "LONG" if p["side"] == "BUY" else "SHORT",
                                 p["qty"], price, p.get("stop_loss"), p.get("take_profit"))
        self.events.append(BrokerEvent("fill", "XAUTUSDT", ts, price, p["qty"], order_id=p["order_id"]))

    def exit(self, ts, price=110.0, reason="tp", fee=0.1):
        pos, self.position = self.position, None
        assert pos is not None
        self.events.append(BrokerEvent("exit", "XAUTUSDT", ts, price, pos.qty, reason=reason,
                                       fee=fee, bars_held=1))

    def place_oco_order(self, symbol, side, qty, price, stop_price, stop_limit_price):
        return True

    def cancel_all_symbol_orders(self, symbol):
        self.pending = None
        return True

    def execute_market_close(self, symbol):
        self.exit(0, price=100.0, reason="manual", fee=0.0)
        return True


def test_pending_entry_replaced_by_newer_enter_open_not_replaced(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)
    src = SeqSource([_view(TS, "p1")])
    br = ManualBroker()
    r = _runner(cfg, tmp_path, source=src, broker=br)
    b0 = {"open_time": TS, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0}
    b1 = {"open_time": TS + 900_000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0}
    r.on_bar(b0)                                   # p1 submitted (pending, not entered)
    assert r.status()["pending"] and r.ledger.open_state()["execution_ref"].startswith("ex_")
    old_ref = r.ledger.open_state()["execution_ref"]
    src.current = _view(TS + 900_000, "p2")        # newer ENTER while pending
    r.on_bar(b1)
    ev = r.ledger.events()
    assert any(e["type"] == "cancelled" and e["execution_ref"] == old_ref for e in ev)
    subs = [e for e in ev if e["type"] == "submitted"]
    assert [e["decision_ref"] for e in subs] == ["p1", "p2"]
    new_ref = r.ledger.open_state()["execution_ref"]
    assert new_ref != old_ref
    # fill p2, then a newer signal while OPEN must be ignored (no new order / no close)
    br.fill(TS + 1_800_000, 100.0)
    src.current = _view(TS + 2_700_000, "p3")
    r.on_bar({"open_time": TS + 1_800_000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0})
    r.on_bar({"open_time": TS + 2_700_000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0})
    subs = [e for e in r.ledger.events() if e["type"] == "submitted"]
    assert [e["decision_ref"] for e in subs] == ["p1", "p2"]       # p3 ignored while open
    assert r.ledger.open_state()["execution_ref"] == new_ref
    assert r.ledger.closed_trades() == []


def test_decision_source_for_picks_newer_strategy_over_stale_portfolio(tmp_path, monkeypatch):
    from src.execution.decision_sources import decision_source_for
    cfg = _cfg(tmp_path, monkeypatch)
    # Historical portfolio_decision at TS
    sel = {"release": "xaut_pdva_short_r1", "strategy": "xaut_pdva_short", "priority": 10,
           "side": "short", "decision_key": "ck",
           "order_intent": {"order_type": "market", "entry": 100.0, "stop_loss": 110.0,
                            "take_profit": 80.0, "risk_pct": 0.5}}
    p = {"stage": "portfolio_decision", "key": "p_old", "ts": TS, "symbol": ROOT,
         "selected": sel, "candidates": [sel], "suppressed_by_priority": []}
    artifacts.write_artifact("portfolio_decision", ROOT, TS, "p_old", p, cfg)
    src = decision_source_for(ROOT, cfg, cache_ttl=0.0, items_ttl=0.0)
    # Before any newer strategy_decision exists, reads historical portfolio_decision
    v0 = src.latest(ROOT)
    assert v0 is not None and v0.decision_ref == "p_old" and v0.source_stage == "portfolio_decision"
    # Once a newer strategy_decision is written (e.g. single-strategy live cycle), sees it immediately
    newer = TS + 900_000
    _write_strategy(cfg, ts=newer, key="s_new", side="short", entry=100.0, sl=110.0, tp=80.0)
    v1 = src.latest(ROOT)
    assert v1 is not None and v1.decision_ref == "s_new" and v1.source_stage == "strategy_decision"
    v_sel = src.latest_selected(ROOT)
    assert v_sel is not None and v_sel.decision_ref == "s_new"


def test_pending_limit_replaced_by_newer_enter_and_kept_on_hold(tmp_path, monkeypatch):
    from src.execution.intents import OrderIntent
    cfg = _cfg(tmp_path, monkeypatch)

    def _lim_view(ts, ref, lp, sl=95.0, tp=110.0):
        intent = OrderIntent(symbol=ROOT, side="LONG", order_type="limit",
                             entry_ref=100.0, limit_price=lp, stop_loss=sl, take_profit=tp,
                             risk_pct=1.0, decision_ref=ref, release="llm_v1",
                             strategy="gemini", source_stage="llm_strategy_run",
                             pending_timeout_min=720)
        return DecisionView(symbol=ROOT, ts=ts, action="enter", decision_ref=ref,
                            source_stage="llm_strategy_run", release="llm_v1", intent=intent)

    src = SeqSource([_lim_view(TS, "l1", 99.0)])
    br = ManualBroker()
    r = _runner(cfg, tmp_path, source=src, broker=br)
    b0 = {"open_time": TS, "open": 100.0, "high": 101.0, "low": 99.5, "close": 100.0}
    b1 = {"open_time": TS + 900_000, "open": 100.0, "high": 101.0, "low": 99.5, "close": 100.0}
    b2 = {"open_time": TS + 1_800_000, "open": 100.0, "high": 101.0, "low": 99.5, "close": 100.0}

    r.on_bar(b0)
    old_ref = r.status()["pending"]
    assert old_ref is not None

    # HOLD leaves resting limit untouched
    src.current = DecisionView(symbol=ROOT, ts=TS + 900_000, action="hold",
                               decision_ref="h1", source_stage="llm_strategy_run")
    r.on_bar(b1)
    assert r.status()["pending"] == old_ref

    # Newer valid LIMIT cancels old resting limit and submits new one
    src.current = _lim_view(TS + 1_800_000, "l2", 98.5)
    r.on_bar(b2)
    new_ref = r.status()["pending"]
    assert new_ref is not None and new_ref != old_ref
    ev = r.ledger.events()
    assert any(e["type"] == "cancelled" and e["execution_ref"] == old_ref
               and e["reason"] == "superseded_by_newer_enter" for e in ev)
    subs = [e for e in ev if e["type"] == "submitted"]
    assert [e["decision_ref"] for e in subs] == ["l1", "l2"]


def test_external_open_orders_replaced_and_abort_on_cancel_fill_race(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path, monkeypatch)

    class ExtBroker(ManualBroker):
        def __init__(self, *, ext_orders=1, race_fill_on_cancel=False):
            super().__init__()
            self.ext_orders = ext_orders
            self.race_fill_on_cancel = race_fill_on_cancel
            self.cancel_calls = 0

        def open_order_count(self, symbol):
            return self.ext_orders

        def cancel_all_symbol_orders(self, symbol):
            self.cancel_calls += 1
            self.ext_orders = 0
            ok = super().cancel_all_symbol_orders(symbol)
            if self.race_fill_on_cancel:
                # Simulate old external order filling right as cancel was in flight
                self.position = Position(symbol, "LONG", 0.01, 100.0)
            return ok

    # Case A: external open order cancelled cleanly -> new order submitted
    br_ok = ExtBroker(ext_orders=2, race_fill_on_cancel=False)
    src = SeqSource([_view(TS, "e1")])
    r_ok = _runner(cfg, tmp_path / "ok", source=src, broker=br_ok)
    r_ok.on_bar({"open_time": TS, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0})
    assert br_ok.cancel_calls == 1
    assert len([e for e in r_ok.ledger.events() if e["type"] == "submitted"]) == 1

    # Case B: external order fills during cancel window -> new order MUST abort
    br_race = ExtBroker(ext_orders=1, race_fill_on_cancel=True)
    src2 = SeqSource([_view(TS, "e2")])
    r_race = _runner(cfg, tmp_path / "race", source=src2, broker=br_race)
    r_race.on_bar({"open_time": TS, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0})
    assert br_race.cancel_calls == 1
    assert r_race.last_error == "filled_during_cancel_race"
    assert [e for e in r_race.ledger.events() if e["type"] == "submitted"] == []

    # Case C: preflight failure on newer ENTER must NOT cancel existing resting pending order
    class PreflightFailBroker(ManualBroker):
        def __init__(self):
            super().__init__()
            self.fail_preflight = False
            self.cancel_calls = 0

        def preflight_order(self, intent):
            return (False, "band_exceeded") if self.fail_preflight else (True, "")

        def cancel_all_symbol_orders(self, symbol):
            self.cancel_calls += 1
            return super().cancel_all_symbol_orders(symbol)

    br_pf = PreflightFailBroker()
    src3 = SeqSource([_view(TS, "p1")])
    r_pf = _runner(cfg, tmp_path / "pf", source=src3, broker=br_pf)
    r_pf.on_bar({"open_time": TS, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0})
    old_ref = r_pf.status()["pending"]
    assert old_ref is not None
    br_pf.fail_preflight = True
    src3.current = _view(TS + 900_000, "p2")
    r_pf.on_bar({"open_time": TS + 900_000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0})
    assert br_pf.cancel_calls == 0
    assert r_pf.status()["pending"] == old_ref
    assert r_pf.last_error == "price_band_preflight"
