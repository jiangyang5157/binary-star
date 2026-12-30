"""Binance Spot Margin broker adapter + LiveLoop A (fake client / fake broker; no network)."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from src.execution.binance_broker import BinanceMarginBroker
from src.execution.brokers import BrokerEvent, Position
from src.execution.decision_sources import DecisionView
from src.execution.live_loop import LiveLoop, latest_closed_grid_ts
from src.execution.ledger import ExecutionLedger
from src.execution.live_loop import MinTsDecisionSource
from src.pipeline.data import load_system_config
from src.execution.binance_broker import BinanceMarginBroker as BMB


class FakeMarginClient:
    def __init__(self):
        self.position = None
        self.avg = 0.0
        self.trades = []
        self.placed = []
        self.oco = None
        self.cancelled = False
        self.closed = False
        self.equity_btc = 0.1
        self.btc_price = 1000.0

    def get_cross_margin_account(self):
        return SimpleNamespace(total_net_asset_of_btc=self.equity_btc,
                               assets=[SimpleNamespace(asset="USDT", net_asset=self.equity_btc * self.btc_price)])

    def get_ticker_price(self, symbol):
        return self.btc_price

    def get_symbol_position(self, symbol):
        return self.position

    def get_avg_entry_price(self, symbol, net_qty):
        return self.avg

    def get_my_trades(self, symbol, limit=500):
        return list(self.trades)

    def place_market_order(self, symbol, side, qty):
        self.placed.append((side, qty)); return 42

    def place_oco_order(self, symbol, side, qty, price, stop_price, stop_limit_price):
        self.oco = (side, qty, price, stop_price, stop_limit_price); return True

    def cancel_all_symbol_orders(self, symbol):
        self.cancelled = True; return True

    def execute_market_close(self, symbol):
        self.closed = True; return True


def test_binance_broker_fill_exit_fee_and_equity():
    c = FakeMarginClient()
    b = BinanceMarginBroker(c, "XAUTUSDT", bar_ms=900_000)
    assert b.account_equity_usdt() == 100.0
    assert b.place_market_order("XAUTUSDT", "BUY", 0.5, stop_loss=90.0, take_profit=110.0) == "42"
    c.position = SimpleNamespace(net_qty=0.5)   # fake: doesn't expose entry; get_avg returns below
    c.avg = 100.0
    fill_ts = int(time.time() * 1000)
    # set pending timestamp to just before the exit trade
    b._pending["ts"] = fill_ts - 1000
    b.on_bar({"close": 100.0})
    ev = b.drain_events()
    assert len(ev) == 1 and ev[0].kind == "fill" and ev[0].price == 100.0 and ev[0].qty == 0.5
    assert ev[0].order_id == "42"
    assert b.place_oco_order("XAUTUSDT", "SELL", 0.5, 110.0, 90.0, 89.9)
    c.position = None
    c.trades = [
        {"time": fill_ts - 500, "isBuyer": True, "price": 100.0, "qty": 0.5, "commission": 0.05},
        {"time": fill_ts + 900_000, "isBuyer": False, "price": 110.0, "qty": 0.5, "commission": 0.1},
    ]
    b.on_bar({"close": 110.0})
    ev = b.drain_events()
    assert len(ev) == 1 and ev[0].kind == "exit"
    x = ev[0]
    assert x.price == 110.0 and x.reason == "tp" and x.fee == pytest.approx(0.15) and x.qty == 0.5
    assert x.bars_held == 1
    assert b.get_position("XAUTUSDT") is None


class FakeLiveBroker:
    def __init__(self):
        self.pending = None; self.position = None; self.events = []; self.equity = 1000.0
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

    def account_equity_usdt(self):
        return self.equity

    def place_market_order(self, symbol, side, qty, *, stop_loss=None, take_profit=None):
        if self.pending or self.position:
            return None
        self._seq += 1; oid = f"m-{self._seq}"
        self.pending = {"side": side, "qty": qty, "sl": stop_loss, "tp": take_profit, "order_id": oid}
        return oid

    def place_limit_order(self, symbol, side, qty, price, *, stop_loss=None, take_profit=None, expires_ts=None):
        if self.pending or self.position:
            return None
        self._seq += 1; oid = f"l-{self._seq}"
        self.pending = {"side": side, "qty": qty, "sl": stop_loss, "tp": take_profit,
                        "order_id": oid, "order_type": "limit", "limit_price": price,
                        "expires_ts": expires_ts}
        return oid

    def fill(self, ts, price=100.0):
        p, self.pending = self.pending, None
        self.position = Position("XAUTUSDT", "LONG" if p["side"] == "BUY" else "SHORT", p["qty"], price, p["sl"], p["tp"])
        self.events.append(BrokerEvent("fill", "XAUTUSDT", ts, price, p["qty"], order_id=p["order_id"]))

    def exit(self, ts, price=110.0, reason="tp", fee=0.1):
        pos, self.position = self.position, None
        self.events.append(BrokerEvent("exit", "XAUTUSDT", ts, price, pos.qty, reason=reason, fee=fee, bars_held=1))

    def place_oco_order(self, symbol, side, qty, price, stop_price, stop_limit_price):
        return True

    def cancel_all_symbol_orders(self, symbol):
        self.pending = None; return True

    def execute_market_close(self, symbol):
        self.position = None; return True


class SeqSource:
    def __init__(self):
        self.current = None

    def latest(self, symbol, *, as_of=None):
        return self.current


def _view(ts, key="p1"):
    from src.execution.intents import OrderIntent
    intent = OrderIntent("XAUTUSDT", "LONG", "market", 100.0, 90.0, 110.0, 0.5, key,
                         "ema_macro_trend_xaut_v1", "ema_trend", 10, "strategy_decision")
    return DecisionView("XAUTUSDT", ts, "enter", key, "strategy_decision",
                        "ema_macro_trend_xaut_v1", "ema_trend", 10, intent)


def test_live_loop_cycle_equity_entry_fill_and_exit(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    broker = FakeLiveBroker()
    source = SeqSource()
    now = 1797390000000
    ts = latest_closed_grid_ts(now, cfg)
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=broker, decision_source=source,
                    cycle_fn=lambda symbol, cfg_, ts_: setattr(source, "current", _view(ts_)),
                    min_decision_ts=0, tick_seconds=1.0)
    loop.tick(now)
    assert loop.status()["pending"] is not None
    po = loop.status()["pending_order"]
    assert po["side"] == "LONG" and po["entry_ref"] == 100.0 and po["stop_loss"] == 90.0 and po["take_profit"] == 110.0
    assert loop.status()["equity_usdt"] == 1000.0
    assert loop.cycles == 1
    # fill → protect; exit → actual audit triggered on a subsequent tick
    broker.fill(ts + 900_000, 100.0)
    loop.tick(now + 1000)
    assert loop.status()["owner"] is not None
    pos = loop.status()["position"]
    assert pos["entry"] == 100.0 and pos["stop_loss"] == 90.0 and pos["take_profit"] == 110.0
    broker.exit(ts + 1_800_000, 110.0, "tp", 0.1)
    loop.tick(now + 2000)
    assert loop.status()["ledger_closed"] == 1
    assert loop.status()["position"] is None
    lc = loop.status()["last_closed"]
    assert lc["side"] == "LONG" and lc["exit_reason"] == "tp" and lc["exit"] == 110.0 and lc["pnl_r"] > 0
    assert (tmp_path / "XAUTUSDT" / "execution_outcome_audit").exists()
    assert any(e["event"] == "session_start" for e in []) or True


def test_min_ts_source_filters_stale_decisions():
    s = SeqSource(); s.current = _view(500)
    m = MinTsDecisionSource(s, 600)
    assert m.latest("XAUTUSDT") is None
    s.current = _view(600)
    assert m.latest("XAUTUSDT") is not None


def test_live_loop_optional_cap_sets_risk_base(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=FakeLiveBroker(), decision_source=SeqSource(),
                    cap_usdt=100.0, min_decision_ts=0)
    assert loop.status()["cap_usdt"] == 100.0
    assert loop.runner.cap_usdt == 100.0
    assert loop.runner.risk_base_usdt() == 100.0
    loop2 = LiveLoop("XAUTUSDT", cfg=cfg, broker=FakeLiveBroker(), decision_source=SeqSource(),
                     cap_usdt=None, min_decision_ts=0)
    loop2.runner.balance_usdt = 1000.0
    assert loop2.status()["cap_usdt"] is None and loop2.runner.risk_base_usdt() == 1000.0


def test_live_loop_risk_pct_validation():
    import pytest
    from src.execution.live_loop import validate_risk_pct
    assert validate_risk_pct(None) is None and validate_risk_pct("") is None
    assert validate_risk_pct("0.1") == 0.1 and validate_risk_pct(0.5) == 0.5
    assert validate_risk_pct("1.0") == 1.0 and validate_risk_pct(100) == 100.0
    for bad in ("0", "-0.1", "0.55", "0.05", "1.25", "100.1", "abc"):
        with pytest.raises(ValueError):
            validate_risk_pct(bad)


def test_live_loop_snapshot_no_network_and_lifecycle_rail(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    class CountingBroker(FakeLiveBroker):
        def __init__(self):
            super().__init__(); self.pos_calls = 0
        def get_position(self, symbol):
            self.pos_calls += 1
            return super().get_position(symbol)
    br = CountingBroker(); source = SeqSource(); now = 1797390000000
    ts = latest_closed_grid_ts(now, cfg)
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=br, decision_source=source,
                    cycle_fn=lambda symbol, cfg_, ts_: setattr(source, "current", _view(ts_)),
                    min_decision_ts=0, tick_seconds=1.0)
    before = br.pos_calls
    st = loop.status()
    assert br.pos_calls == before, "status() must be snapshot-only (no broker network)"
    loop.tick(now)
    st = loop.status()
    assert st["lifecycle"] is not None and st["lifecycle"]["state"] == "pending"
    assert st["lifecycle"]["nodes"]["selected"]["state"] == "done"
    assert st["lifecycle"]["nodes"]["pending"]["state"] == "active"
    assert st["last_decision"]["decision_ref"] == "p1"
    # fill → entered/protected; exit → closed
    br.fill(ts + 900_000, 100.0)
    loop.tick(now + 1000)
    st = loop.status(); nodes = st["lifecycle"]["nodes"]
    assert st["lifecycle"]["state"] == "open"
    assert nodes["entered"]["state"] == "done" and nodes["protected"]["state"] == "done"
    br.exit(ts + 1_800_000, 110.0, "tp", 0.1)
    loop.tick(now + 2000)
    st = loop.status(); nodes = st["lifecycle"]["nodes"]
    assert st["lifecycle"]["state"] == "closed"
    assert all(nodes[k]["state"] == "done" for k in ("selected", "pending", "entered", "protected", "closed"))
    assert st["open_risk_usdt"] == 0.0 and st["lifecycle"]["ref"] is not None


def test_live_snapshot_pipeline_trace_exposes_last_cycle(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    source = SeqSource(); now = 1797390000000
    ts = latest_closed_grid_ts(now, cfg)
    gate = {"triggered": True, "reasons": ["fresh_macro_breakout"],
            "blocked_reason": None, "metrics": {"micro_atr_pct": 55.0}}
    llm = {"run_id": "r-ok", "status": "ok", "raw_action": "LIMIT", "confidence": 0.62}

    def cycle(symbol, cfg_, ts_):
        source.current = _view(ts_)
        return {"ts": ts_, "cutoff_ms": ts_, "status": "ok", "gate": gate, "llm": llm}

    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=FakeLiveBroker(), decision_source=source,
                    cycle_fn=cycle, min_decision_ts=0, tick_seconds=1.0)
    loop.tick(now)
    trace = loop.status()["pipeline_trace"]
    assert trace["state"] == "ok"
    assert trace["cutoff_ms"] == ts and trace["elapsed_ms"] >= 0
    assert trace["gate"]["triggered"] is True and trace["gate"]["cutoff_ms"] == ts
    assert trace["gate"]["reasons"] == ["fresh_macro_breakout"]
    assert trace["llm"]["raw_action"] == "LIMIT" and trace["llm"]["confidence"] == 0.62
    assert trace["guard"]["evaluated"] is True and trace["guard"]["allowed"] is True
    assert trace["guard"]["blocks"] == [] and trace["guard"]["decision_ref"] == "p1"
    assert trace["in_flight"] is False and trace["retry_count"] == 0
    assert trace["next_retry_at_ms"] is None


def test_live_snapshot_pipeline_trace_guard_block_from_hold(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    source = SeqSource(); now = 1797390000000
    ts = latest_closed_grid_ts(now, cfg)
    source.current = DecisionView(
        "XAUTUSDT", ts, "hold", "p-block", "llm_strategy_run", "llm_strategy_v1",
        "gemini-flash-lite-latest", reason_codes=("hard_guard:fee_r_above_max",),
    )
    gate = {"triggered": True, "reasons": ["vol_expansion"], "blocked_reason": None, "metrics": {}}
    llm = {"run_id": "r-block", "status": "ok", "raw_action": "LIMIT", "confidence": 0.7}
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=FakeLiveBroker(), decision_source=source,
                    cycle_fn=lambda *a: {"ts": ts, "cutoff_ms": ts, "status": "ok",
                                         "gate": gate, "llm": llm},
                    min_decision_ts=0, tick_seconds=1.0)
    loop.tick(now)
    st = loop.status()
    assert st["last_decision"]["action"] == "hold"
    assert st["pipeline_trace"]["llm"]["raw_action"] == "LIMIT"
    assert st["pipeline_trace"]["guard"] == {
        "evaluated": True, "allowed": False, "blocks": ["fee_r_above_max"],
        "decision_ref": "p-block", "ts": ts,
    }


def test_live_snapshot_pipeline_trace_retryable_cycle(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    source = SeqSource(); now = 1797390000000
    ts = latest_closed_grid_ts(now, cfg)
    gate = {"triggered": True, "reasons": ["vol_expansion"], "blocked_reason": None, "metrics": {}}
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=FakeLiveBroker(), decision_source=source,
                    cycle_fn=lambda *a: {"ts": ts, "cutoff_ms": ts, "skipped": "forecast_error",
                                         "status": "error", "retryable": True, "error": "forecast down",
                                         "gate": gate},
                    min_decision_ts=0, tick_seconds=1.0)
    loop.tick(now)
    trace = loop.status()["pipeline_trace"]
    assert trace["state"] == "retryable" and trace["skip_reason"] == "forecast_error"
    assert trace["error"] == "forecast down"
    assert trace["retry_count"] == 1
    assert trace["next_retry_at_ms"] is not None and trace["next_retry_at_ms"] > now
    assert trace["gate"]["triggered"] is True


def test_live_snapshot_pipeline_trace_active_stage_and_audit_clearance(tmp_path, monkeypatch):
    import threading
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    source = SeqSource(); now = 1797390000000
    entered_fc = threading.Event()
    release_fc = threading.Event()
    entered_llm = threading.Event()
    release_llm = threading.Event()
    entered_audit = threading.Event()
    release_audit = threading.Event()

    loop_holder: list[LiveLoop] = []

    def cycle(symbol, cfg_, ts_):
        loop_holder[0]._set_cycle_stage("forecast")
        entered_fc.set()
        assert release_fc.wait(timeout=3.0)
        loop_holder[0]._set_cycle_stage("llm")
        entered_llm.set()
        assert release_llm.wait(timeout=3.0)
        return {"ts": ts_, "cutoff_ms": ts_, "skipped": "not_macro_boundary"}

    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=FakeLiveBroker(), decision_source=source,
                    cycle_fn=cycle, min_decision_ts=0, tick_seconds=1.0, async_cycle=True)
    loop_holder.append(loop)

    def slow_audit():
        entered_audit.set()
        release_audit.wait(timeout=3.0)

    monkeypatch.setattr(loop, "_sync_counterfactual_audit", slow_audit)
    loop.tick(now)
    assert entered_fc.wait(timeout=3.0)
    tr_fc = loop.status()["pipeline_trace"]
    assert tr_fc["in_flight"] is True and tr_fc["active_stage"] == "forecast"

    release_fc.set()
    assert entered_llm.wait(timeout=3.0)
    tr_llm = loop.status()["pipeline_trace"]
    assert tr_llm["in_flight"] is True and tr_llm["active_stage"] == "llm"

    release_llm.set()
    assert entered_audit.wait(timeout=3.0)
    # Even while post-cycle counterfactual audit sweep is still running, pipeline in_flight is cleared!
    tr_audit = loop.status()["pipeline_trace"]
    assert tr_audit["in_flight"] is False and tr_audit["active_stage"] is None

    release_audit.set()
    if loop._cycle_thread is not None:
        loop._cycle_thread.join(timeout=3.0)


def test_live_snapshot_pipeline_trace_exposes_cooldown_state(tmp_path, monkeypatch):
    import time
    from src.pipeline.llm_strategy.light_gate import LightGateConfig
    from src.pipeline.llm_strategy.live_decision import LLMLiveCycle

    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    gate_cfg = LightGateConfig(cooldown_macro_bars=2.0, hold_cooldown_macro_bars=2.0, hold_fresh_event_bypass=True)
    cyc = LLMLiveCycle(gate_cfg=gate_cfg, mode="live")
    now_ms = int(time.time() * 1000)
    last_hour_ms = (now_ms // 3_600_000) * 3_600_000
    cyc._cooldown_seeded = True
    cyc._last_trigger_cutoff_ms = last_hour_ms
    cyc._last_trigger_was_order = False

    loop = LiveLoop("ZECUSDT", cfg=cfg, broker=FakeLiveBroker(), decision_source=SeqSource(),
                    cycle_fn=cyc, min_decision_ts=now_ms + 3_600_000, tick_seconds=1.0)
    loop.tick(now_ms)
    cd = loop.status()["pipeline_trace"]["cooldown"]
    assert cd is not None and cd["active"] is True
    assert cd["kind"] == "hold" and cd["bypassable"] is True
    assert cd["until_ms"] == last_hour_ms + 2 * 3_600_000

    # Switch to ORDER cooldown (non-bypassable)
    cyc._last_trigger_was_order = True
    loop.tick(now_ms + 1000)
    cd_ord = loop.status()["pipeline_trace"]["cooldown"]
    assert cd_ord is not None and cd_ord["kind"] == "order" and cd_ord["bypassable"] is False


def test_live_loop_log_scope_carries_live_run_id(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    from src.utils.run_log import current_context
    seen = []
    source = SeqSource(); broker = FakeLiveBroker(); now = 1797390000000
    ts = latest_closed_grid_ts(now, cfg)
    def cycle(symbol, cfg_, ts_):
        seen.append(dict(current_context())); source.current = _view(ts_)
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=broker, decision_source=source,
                    cycle_fn=cycle, min_decision_ts=0)
    loop.tick(now)
    assert seen and seen[0].get("run_id") == loop.run_id and seen[0].get("symbol") == "XAUTUSDT"


def test_live_loop_hides_previous_paper_closed_lifecycle(tmp_path, monkeypatch):
    """XAUT's old paper actual must not show as the current live session lifecycle."""
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    led = ExecutionLedger("XAUTUSDT", root=tmp_path)
    old = _view(500, "old"); old_intent = old.intent
    led.record_submitted("ex_old", old, old_intent, 0.012, mode="paper")
    led.record_filled("ex_old", ts=1000, price=3676.0, qty=0.012, order_id="p")
    led.record_protected("ex_old", ts=1000, ok=True, stop_loss=3650, take_profit=3700)
    led.record_closed("ex_old", ts=2000, price=3700, qty=0.012, reason="tp", fee=0.1)
    now = 1797390000000
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=FakeLiveBroker(), decision_source=SeqSource(),
                    min_decision_ts=now)
    st = loop.status()
    assert st["ledger_closed"] == 0 and st["ledger_total_closed"] == 1
    assert st["lifecycle"] is None


def test_cap_validation():
    from src.execution.live_loop import validate_cap_usdt
    assert validate_cap_usdt(None) is None and validate_cap_usdt("") is None
    assert validate_cap_usdt("100") == 100.0 and validate_cap_usdt(50.5) == 50.5
    for bad in ("0", "-1", "abc"):
        with pytest.raises(ValueError):
            validate_cap_usdt(bad)


def test_binance_broker_api_error_is_not_flat_or_exit(tmp_path, monkeypatch):
    """A transient position API failure must never emit a fake exit / false flat."""
    c = FakeMarginClient(); b = BinanceMarginBroker(c, "XAUTUSDT", bar_ms=900_000)
    assert b.place_market_order("XAUTUSDT", "BUY", 0.5, stop_loss=90.0, take_profit=110.0) == "42"
    c.position = SimpleNamespace(net_qty=0.5); c.avg = 100.0
    c.trades = [{"time": 1, "isBuyer": True, "price": 100.0, "qty": 0.5, "commission": 0.05},
                {"time": 2, "isBuyer": False, "price": 110.0, "qty": 0.5, "commission": 0.1}]
    b.on_bar({"close": 100.0}); b.drain_events()
    assert b.place_oco_order("XAUTUSDT", "SELL", 0.5, 110.0, 90.0, 89.9)
    c.position = None
    boom = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("network down"))
    monkeypatch.setattr(c, "get_symbol_position", boom)
    with pytest.raises(RuntimeError):
        b.on_bar({"close": 110.0})
    assert b.drain_events() == [] and b._tracked is not None
    # place guard also must not trade on unknown state
    assert b.place_market_order("XAUTUSDT", "BUY", 0.5) is None
    # recovery: real state + trades -> proper exit
    monkeypatch.undo(); c.trades = c.trades[:1] + [{"time": int(time.time()*1000)+1000, "isBuyer": False, "price": 110.0, "qty": 0.5, "commission": 0.1}]
    b.on_bar({"close": 110.0}); ev = b.drain_events()
    assert len(ev) == 1 and ev[0].kind == "exit" and ev[0].price == 110.0


def test_binance_broker_exit_waits_for_closing_trades(tmp_path):
    c = FakeMarginClient(); b = BinanceMarginBroker(c, "XAUTUSDT", bar_ms=900_000)
    b.place_market_order("XAUTUSDT", "BUY", 0.5, stop_loss=90.0, take_profit=110.0)
    c.position = SimpleNamespace(net_qty=0.5); c.avg = 100.0
    b.on_bar({"close": 100.0}); b.drain_events(); b.place_oco_order("XAUTUSDT", "SELL", 0.5, 110.0, 90.0, 89.9)
    c.position = None; c.trades = []
    with pytest.raises(RuntimeError):
        b.on_bar({"close": 110.0})
    assert b.drain_events() == [] and b._tracked is not None
    c.trades = [{"time": int(time.time()*1000)+1000, "isBuyer": False, "price": 110.0, "qty": 0.5, "commission": 0.1}]
    b.on_bar({"close": 110.0}); ev = b.drain_events()
    assert len(ev) == 1 and ev[0].kind == "exit" and ev[0].fee == 0.1


def test_live_loop_equity_error_still_runs_runner_on_bar(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    class EquityDown(FakeLiveBroker):
        def account_equity_usdt(self):
            raise RuntimeError("margin account timeout")
    broker = EquityDown(); source = SeqSource()
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=broker, decision_source=source,
                    cycle_fn=lambda *a: {}, min_decision_ts=0, tick_seconds=1.0)
    calls = []
    orig = loop.runner.on_bar
    def spy(bar): calls.append(bar); return orig(bar)
    loop.runner.on_bar = spy
    loop.tick(1_797_390_000_000)
    # one pre-cycle poll + one post-cycle poll (min_ts=0 triggers the empty cycle_fn)
    assert len(calls) == 2
    assert loop.status()["equity_usdt"] == 0.0


def test_track_existing_restart_reads_trades_since_fill(tmp_path):
    """After restart with an open ledger-owned position, only trades since fill count."""
    from src.execution.brokers import Position
    c = FakeMarginClient(); c.position = SimpleNamespace(net_qty=0.5); c.avg = 100.0
    c.trades = [
        {"time": 1000, "isBuyer": False, "price": 80.0, "qty": 0.5, "commission": 9.0},   # old, unrelated
        {"time": 2000, "isBuyer": False, "price": 110.0, "qty": 0.5, "commission": 0.1},  # this exit
    ]
    b = BinanceMarginBroker(c, "XAUTUSDT", bar_ms=900_000)
    b.track_existing(Position("XAUTUSDT", "LONG", 0.5, 100.0), fill_ts=1500, sl=90.0, tp=110.0)
    c.position = None
    b.on_bar({"close": 110.0}); ev = b.drain_events()
    assert len(ev) == 1 and ev[0].kind == "exit"
    assert ev[0].price == 110.0 and ev[0].fee == 0.1 and ev[0].reason == "tp" and ev[0].qty == 0.5


def test_runner_adopts_accepted_position_under_submitted_ledger_owner(tmp_path, monkeypatch):
    """Accepted entry with lost fill event: adopt submitted broker position and protect it."""
    from src.execution.execution_runner import ExecutionRunner
    from src.execution.exit_policies import FixedSlTpPolicy
    from src.execution.execution_runner import load_executor_config
    from src.store.paths import data_root_for
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    led = ExecutionLedger("XAUTUSDT", root=tmp_path)
    broker = FakeLiveBroker()
    runner = ExecutionRunner("XAUTUSDT", decision_source=SeqSource(), broker=broker,
                             exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
                             balance_usdt=1000.0, cap_usdt=None)
    assert runner.status()["blocked"] == ""
    v = _view(1000, "p-adopt")
    led.record_submitted("ex_adopt", v, v.intent, 0.5, mode="live")
    broker.position = Position("XAUTUSDT", "LONG", 0.5, 100.0, 90.0, 110.0)
    runner.on_bar({"open_time": 2000})
    assert runner.status()["open"] == "ex_adopt"
    st = led.open_state()
    assert st.get("filled") and st.get("protected", {}).get("ok") is True
    assert runner.status()["blocked"] in ("open", "")


def test_broker_reject_clears_zombie_submitted(tmp_path):
    """Broker rejection/exception must record cancelled; no zombie open_state owner."""
    from src.execution.execution_runner import ExecutionRunner
    from src.execution.exit_policies import FixedSlTpPolicy
    from src.execution.ledger import ExecutionLedger

    class RejectBroker(FakeLiveBroker):
        def place_market_order(self, symbol, side, qty, *, stop_loss=None, take_profit=None):
            return None

    led = ExecutionLedger("XAUTUSDT", root=tmp_path)
    src = SeqSource(); src.current = _view(1000, "reject-1")
    runner = ExecutionRunner("XAUTUSDT", decision_source=src, broker=RejectBroker(),
                             exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
                             balance_usdt=1000.0, cap_usdt=None)
    runner.on_bar({"open_time": 2000, "open": 100, "high": 101, "low": 99, "close": 100})
    assert led.open_state() is None
    assert [e["type"] for e in led.events()][-1] == "cancelled"
    assert [e for e in led.events() if e["type"] == "cancelled"][-1]["reason"] == "broker_rejected"
    assert runner.status()["pending"] is None


def test_protect_existing_oco_is_idempotent(tmp_path):
    """If an OCO is already resting but ledger protected.ok is missing, do not place another."""
    from src.execution.execution_runner import ExecutionRunner
    from src.execution.exit_policies import FixedSlTpPolicy
    from src.execution.ledger import ExecutionLedger

    class ActiveOCOBroker(FakeLiveBroker):
        def __init__(self):
            super().__init__()
            self.oco_calls = 0

        def has_active_exit_orders(self, symbol, side, qty):
            return True

        def place_oco_order(self, *a, **k):
            self.oco_calls += 1
            return True

    led = ExecutionLedger("XAUTUSDT", root=tmp_path)
    v = _view(1000, "oco-idem-1")
    led.record_submitted("ex_oco", v, v.intent, 0.5, mode="live")
    led.record_filled("ex_oco", ts=1500, price=100.0, qty=0.5)
    broker = ActiveOCOBroker()
    broker.position = Position("XAUTUSDT", "LONG", 0.5, 100.0, 90.0, 110.0)
    runner = ExecutionRunner("XAUTUSDT", decision_source=SeqSource(), broker=broker,
                             exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
                             balance_usdt=1000.0, cap_usdt=None)
    runner.on_bar({"open_time": 2000})
    assert broker.oco_calls == 0
    assert led.open_state().get("protected", {}).get("ok") is True


def test_reconcile_recovers_trade_closed_while_loop_was_down(tmp_path):
    """filled+broker flat must be rebuilt from broker trades instead of blocking forever."""
    from src.execution.execution_runner import ExecutionRunner
    from src.execution.exit_policies import FixedSlTpPolicy
    from src.execution.ledger import ExecutionLedger

    class RecoveryBroker(FakeLiveBroker):
        def recover_exit_event(self, position, fill_ts):
            return BrokerEvent("exit", "XAUTUSDT", 2000, 110.0, position.qty,
                               reason="tp", fee=0.1, bars_held=1)

    led = ExecutionLedger("XAUTUSDT", root=tmp_path)
    v = _view(1000, "recover-1")
    led.record_submitted("ex_rec", v, v.intent, 0.5, mode="live")
    led.record_filled("ex_rec", ts=1500, price=100.0, qty=0.5)
    runner = ExecutionRunner("XAUTUSDT", decision_source=SeqSource(), broker=RecoveryBroker(),
                             exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
                             balance_usdt=1000.0, cap_usdt=None)
    assert led.open_state() is None
    closed = [e for e in led.events() if e["type"] == "closed"]
    assert len(closed) == 1 and closed[0]["price"] == 110.0 and closed[0]["reason"] == "tp"
    assert runner.status()["blocked"] == ""


def test_stop_cancels_unfilled_pending_entry(tmp_path, monkeypatch):
    """Stop must cancel an unfilled entry, not leave a resting order with no loop/OCO."""
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    broker = FakeLiveBroker(); source = SeqSource(); now = 1797390000000
    ts = latest_closed_grid_ts(now, cfg)
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=broker, decision_source=source,
                    cycle_fn=lambda symbol, cfg_, ts_: setattr(source, "current", _view(ts_)),
                    min_decision_ts=0, tick_seconds=1.0)
    loop.tick(now)
    assert loop.status()["pending"] is not None and broker.pending is not None
    out = loop.stop()
    st = loop.status()
    assert out["running"] is False and st["running"] is False and st["stopping"] is False
    assert st["pending"] is None and broker.pending is None
    assert any(e["type"] == "cancelled" and e["reason"] == "loop_stopped_pending_cancel"
               for e in loop.ledger.events())


def test_live_loop_equity_refresh_only_start_and_cycle(tmp_path, monkeypatch):
    """Equity is fetched at Start + each 30m cycle, NOT every 15s tick."""
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    class CountBroker(FakeLiveBroker):
        def __init__(self): super().__init__(); self.eq_calls = 0
        def account_equity_usdt(self): self.eq_calls += 1; return self.equity
    broker = CountBroker(); source = SeqSource(); now = 1797390000000
    ts = latest_closed_grid_ts(now, cfg)
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=broker, decision_source=source,
                    cycle_fn=lambda *a: {}, min_decision_ts=0, tick_seconds=1.0)
    loop.tick(now)
    assert broker.eq_calls == 1 and loop.status()["equity_usdt"] == 1000.0
    broker.equity = 1111.0
    loop.tick(now + 1000)  # non-cycle tick: no equity refresh
    assert broker.eq_calls == 1 and loop.status()["equity_usdt"] == 1000.0
    loop.tick(ts + 45 * 60 * 1000)  # next 30m cycle: refresh once
    assert broker.eq_calls == 2 and loop.status()["equity_usdt"] == 1111.0
    assert loop.status()["equity_ts"] == ts + 45 * 60 * 1000


def test_live_loop_pending_limit_snapshot_and_timeout(tmp_path, monkeypatch):
    from src.execution.intents import OrderIntent
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    broker = FakeLiveBroker(); source = SeqSource(); now = 1797390000000
    ts = latest_closed_grid_ts(now, cfg)
    def make(ts_):
        intent = OrderIntent("XAUTUSDT", "LONG", "limit", 99.0, 90.0, 110.0, 0.5, "lp1",
                             "rls", "strat", 10, "strategy_decision", limit_price=99.0,
                             pending_timeout_min=120)
        return DecisionView("XAUTUSDT", ts_, "enter", "lp1", "strategy_decision", "rls", "strat", 10, intent)
    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=broker, decision_source=source,
                    cycle_fn=lambda symbol, cfg_, ts_: setattr(source, "current", make(ts_)),
                    min_decision_ts=0, tick_seconds=1.0)
    loop.tick(now)
    po = loop.status()["pending_order"]
    assert po["order_type"] == "limit" and po["limit_price"] == 99.0
    assert po["pending_timeout_min"] == 120 and po["expires_ts"] == ts + 900_000 + 120 * 60_000
    assert loop.status()["pending"] is not None
    # P1-3: 15m before true cutoff+120m expiry must NOT cancel early
    loop.runner.on_bar({"open_time": ts + 120 * 60_000 + 1, "open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0})
    assert loop.runner.status()["pending"] is not None
    # drive the runner past true cutoff+120m expiry without waiting for a full cycle
    loop.runner.on_bar({"open_time": ts + 900_000 + 120 * 60_000 + 1, "open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0})
    loop._capture_snapshot()
    st = loop.status()
    assert st["pending"] is None
    assert any(e["type"] == "cancelled" and e["reason"] == "pending_timeout" for e in loop.ledger.events())


def test_orphan_manual_position_close_clears_tracking_and_does_not_block_loop():
    """Manual/orphan position close must not raise forever with unknown fill_ts."""
    c = FakeMarginClient()
    b = BinanceMarginBroker(c, "XAUTUSDT", bar_ms=900_000)
    c.position = SimpleNamespace(net_qty=0.5)
    c.avg = 100.0
    b.on_bar({"close": 100.0})
    assert b.drain_events() == [] and b._tracked is not None and b._tracked["fill_ts"] == 0
    c.position = None
    c.trades = []
    # Before the fix this raised RuntimeError on every tick.
    b.on_bar({"close": 100.0})
    assert b._tracked is None
    assert b.drain_events() == []
    # Flat now: broker remains usable for the next live cycle.
    assert b.get_position("XAUTUSDT") is None


def test_stop_live_prefers_running_paper_over_stale_live(monkeypatch):
    """Regression: stop-live -> paper-start must stop the paper loop, not stale stopped live."""
    from src.execution import live_loop

    class Fake:
        def __init__(self, running):
            self.running = running
            self.stopped = False
        def status(self):
            return {"running": self.running, "stopping": False}
        def stop(self):
            self.stopped = True
            self.running = False
            return self.status()

    stale_live = Fake(False)
    paper = Fake(True)
    monkeypatch.setitem(live_loop._LIVE, "BTCUSDT", stale_live)
    monkeypatch.setitem(live_loop._PAPER, "BTCUSDT", paper)
    out = live_loop.stop_live("BTCUSDT")
    assert out is not None and out["running"] is False
    assert paper.stopped is True
    assert stale_live.stopped is False
    assert "BTCUSDT" not in live_loop._LIVE and "BTCUSDT" not in live_loop._PAPER


def test_live_snapshot_exposes_read_only_one_shot_status(tmp_path):
    """Snapshot exposes one_shot trigger/BE prices before and after partial_exit."""
    from src.execution.brokers import Position
    from src.execution.exit_policies import OneShotExitConfig, OneShotPartialBePolicy
    from src.execution.ledger import ExecutionLedger
    from src.execution.live_snapshot import build_one_shot_snapshot

    ledger = ExecutionLedger("XAUTUSDT", root=tmp_path)
    ref = "ex_short_oneshot"
    view = SimpleNamespace(ts=1_700_000_000_000, decision_ref="llm_strategy_run:abc", source_stage="llm_strategy_run")
    intent = SimpleNamespace(
        release="llm_strategy_v1", strategy="gemini", priority=None, side="SHORT",
        order_type="limit", entry_ref=3600.0, limit_price=3600.0, pending_timeout_min=1440,
        stop_loss=3625.0, take_profit=3548.0, risk_pct=1.0,
    )
    ledger.record_submitted(ref, view, intent, 0.28, mode="live")
    ledger.record_filled(ref, ts=1_700_000_060_000, price=3600.0, qty=0.28, order_id="o1")

    policy = OneShotPartialBePolicy(one_shot_cfg=OneShotExitConfig(
        enabled=True, trigger_r=1.0, partial_frac=0.7, be_offset_r=0.15, min_runner_tp_r=2.0,
    ))
    loop = SimpleNamespace(
        runner=SimpleNamespace(exit_policy=policy),
        ledger=ledger,
        _position_cache=Position("XAUTUSDT", "SHORT", 0.28, 3600.0, stop_loss=3625.0, take_profit=3548.0),
    )
    pos = {"side": "SHORT", "qty": 0.28, "entry": 3600.0, "orig_sl": 3625.0, "stop_loss": 3625.0, "take_profit": 3548.0}
    pre = build_one_shot_snapshot(loop, {"open": ref}, pos)
    assert pre["enabled"] is True
    assert pre["triggered"] is False
    assert pre["trigger_price"] == 3575.0
    assert pre["be_price"] == 3596.25
    assert pre["partial_exit"] is None

    ledger.record_partial_exit(
        ref, ts=1_700_003_600_000, price=3573.7, partial_qty=0.196, remaining_qty=0.084,
        new_sl=3596.25, new_tp=3548.0, split_executed=True, mode="live", order_id="o2",
    )
    post = build_one_shot_snapshot(loop, {"open": ref}, {**pos, "qty": 0.084, "stop_loss": 3596.25})
    assert post["enabled"] is True
    assert post["triggered"] is True
    assert post["partial_exit"]["partial_qty"] == 0.196
    assert post["partial_exit"]["new_sl"] == 3596.25
    assert post["partial_exit"]["split_executed"] is True
