"""Phase 5 hardening tests: Step 4 Execution, Broker, One-Shot, Reconcile, Paper & LiveLoop."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from binance.error import ClientError, ServerError

from src.execution.binance_broker import AmbiguousOrderError, BinanceMarginBroker
from src.execution.brokers import BrokerEvent, Position
from src.execution.decision_sources import DecisionView
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_classifier import classify_exit_reason, select_closing_trades
from src.execution.exit_policies import FixedSlTpPolicy, OneShotExitConfig, OneShotPartialBePolicy
from src.execution.executor import ExecutorConfig
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.execution.live_loop import LiveLoop, _LIVE, start_live
from src.execution.paper_broker import PaperBroker
from src.execution.stablecoin_fx import resolve_fx_rate, trade_fee_usdt
from src.pipeline.data import load_system_config


class _EmptySource:
    def latest(self, symbol, *, as_of=None):
        return None


class _OneSource:
    def __init__(self, view):
        self.view = view

    def latest(self, symbol, *, as_of=None):
        return self.view


def test_ledger_mtime_cache_and_invalidation(tmp_path, monkeypatch):
    led = ExecutionLedger("BTCUSDT", root=tmp_path)
    led.append({"type": "submitted", "execution_ref": "ex1", "ts": 1})
    reads = {"n": 0}
    orig_read_text = type(led.path).read_text

    def spy_read_text(self, *a, **kw):
        if self == led.path:
            reads["n"] += 1
        return orig_read_text(self, *a, **kw)

    monkeypatch.setattr(type(led.path), "read_text", spy_read_text)
    ev1 = led.events()
    ev2 = led.events()
    assert len(ev1) == 1 and len(ev2) == 1 and reads["n"] == 1
    # Appending invalidates cache immediately
    led.append({"type": "filled", "execution_ref": "ex1", "ts": 2, "price": 100.0, "qty": 1.0})
    assert len(led.events()) == 2 and reads["n"] == 2


def test_stablecoin_fx_inverse_pair_and_unknown_bnb_fee_zero():
    class _InvClient:
        def get_ticker_price(self, sym):
            if sym == "FDUSDUSDT":
                return 0.0
            if sym == "USDTFDUSD":
                return 1.001
            return 0.0

    fx, cache = resolve_fx_rate(
        client=_InvClient(),
        market_symbol="BTCUSDT",
        exec_symbol="BTCFDUSD",
        is_cross_quote=True,
        max_depeg_pct=0.5,
        fx_cache=None,
        strict=True,
    )
    assert fx == pytest.approx(1.0 / 1.001) and cache is not None

    # Unknown BNB ticker returns 0.0 instead of falsely recording raw 0.01 BNB as $0.01 USDT
    fee = trade_fee_usdt(
        {"commission": "0.01", "commissionAsset": "BNB", "price": "50000"},
        client=_InvClient(),
        market_symbol="BTCUSDT",
        exec_symbol="BTCUSDT",
        fx=1.0,
    )
    assert fee == 0.0


def test_exit_classifier_boundary_ts_and_order_type_priority():
    # Boundary ts == since is included when entry_last_trade_id == 0
    rows = select_closing_trades(
        [{"time": 1000, "isBuyer": False, "qty": "1.0", "price": "105.0"}],
        side="LONG", since=1000, entry_last_trade_id=0,
    )
    assert len(rows) == 1

    # Authoritative orderType overrides ambiguous price heuristic
    reason_sl = classify_exit_reason(
        [{"time": 2000, "qty": "1.0", "price": "99.5", "orderType": "STOP_LOSS_LIMIT"}],
        side="LONG", entry=100.0, sl=98.0, tp=105.0, exit_price=99.5,
        round_exit_price_fn=lambda v, s: v,
    )
    assert reason_sl == "sl"
    reason_tp = classify_exit_reason(
        [{"time": 2000, "qty": "1.0", "price": "104.5", "orderType": "LIMIT_MAKER"}],
        side="LONG", entry=100.0, sl=98.0, tp=105.0, exit_price=104.5,
        round_exit_price_fn=lambda v, s: v,
    )
    assert reason_tp == "tp"


def test_short_one_shot_tp_clamped_positive():
    pol = OneShotPartialBePolicy(one_shot_cfg=OneShotExitConfig(enabled=True, trigger_r=1.0, min_runner_tp_r=2.0))
    pos = Position("ZECUSDT", "SHORT", 1.0, 100.0, stop_loss=160.0, take_profit=50.0)
    # risk = 60, min_runner_tp_r * risk = 120 > entry 100 -> must clamp >= 1e-8 even with allow_past_tp=True!
    plan = pol.evaluate_one_shot(
        pos, current_price=35.0, orig_entry=100.0, orig_sl=160.0, orig_tp=50.0,
        precision_qty=3, min_order_qty=0.001, allow_past_tp=True,
    )
    assert plan is not None and plan.new_tp >= 1e-8


def test_binance_orders_stop_type_90pct_coverage_neg1007_and_limit_cancel():
    class _Client:
        def __init__(self):
            self.active_orders = []
            self.pos = None
            self.order_resp = None
            self.oco_attempts = 0
            self.closed = False

        def get_symbol_position(self, sym):
            return self.pos

        def get_active_orders(self, sym):
            return self.active_orders

        def place_market_order(self, sym, side, qty, client_order_id=None, raise_ambiguous=False):
            raise ClientError(400, -1007, "Timeout waiting for response from backend server", {})

        def query_margin_order_by_client_id(self, sym, coid):
            return ("found", {"orderId": 777, "status": "FILLED", "executedQty": "0.1", "transactTime": 5000})

        def get_margin_order(self, sym, order_id=None, orig_client_order_id=None):
            return self.order_resp

        def place_oco_order(self, *a, **kw):
            self.oco_attempts += 1
            if self.oco_attempts == 1:
                raise ServerError(503, "unavailable")
            return True

        def get_ticker_price(self, sym):
            return 1.002 if sym == "FDUSDUSDT" else 50000.0

        def close(self):
            self.closed = True

    c = _Client()
    b = BinanceMarginBroker(c, "BTCUSDT")

    # 1) Lone LIMIT_MAKER TP without STOP_LOSS is rejected!
    c.active_orders = [SimpleNamespace(side="SELL", status="NEW", type="LIMIT_MAKER", orig_qty=0.01)]
    assert b.has_active_exit_orders("BTCUSDT", "SELL", 0.01) is False
    # Partial 60% STOP_LOSS_LIMIT is rejected (<90% coverage)!
    c.active_orders = [SimpleNamespace(side="SELL", status="NEW", type="STOP_LOSS_LIMIT", orig_qty=0.006)]
    assert b.has_active_exit_orders("BTCUSDT", "SELL", 0.01) is False
    # Full STOP_LOSS_LIMIT passes!
    c.active_orders = [SimpleNamespace(side="SELL", status="NEW", type="STOP_LOSS_LIMIT", orig_qty=0.01)]
    assert b.has_active_exit_orders("BTCUSDT", "SELL", 0.01) is True

    # 2) -1007 ClientError recovers via origClientOrderId!
    oid = b.place_market_order("BTCUSDT", "BUY", 0.1, stop_loss=49000.0, take_profit=52000.0, client_order_id="bs_test")
    assert oid == "777"

    # 3) place_oco_order retries once on transient 503 ServerError
    assert b.place_oco_order("BTCUSDT", "SELL", 0.1, 52000.0, 49000.0, 48990.0) is True
    assert c.oco_attempts == 2

    # 4) Resting LIMIT externally cancelled detected on 2nd zero-net poll
    b.clear_pending()
    b.adopt_pending(side="LONG", qty=0.01, order_id="888", order_type="limit",
                    sl=49000.0, tp=52000.0, entry_ref=50000.0, limit_price=49500.0)
    c.order_resp = {"orderId": 888, "status": "CANCELED", "executedQty": "0", "updateTime": 9000}
    b.on_bar({"close": 50000.0})
    assert b.drain_events() == []
    b.on_bar({"close": 50000.0})
    evs = b.drain_events()
    assert len(evs) == 1 and evs[0].kind == "cancelled" and "limit_canceled" in evs[0].reason

    # 5) Cross-quote adopt_pending converts SL/TP via FX
    b_fx = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCFDUSD")
    b_fx.adopt_pending(side="LONG", qty=0.01, order_id="999", order_type="limit",
                       sl=49000.0, tp=52000.0, entry_ref=50000.0, limit_price=49500.0)
    assert b_fx._pending["sl"] == pytest.approx(49000.0 / 1.002)
    b_fx.close()
    assert c.closed is True


def test_reconcile_recovers_offline_filled_and_closed_pending_and_watermark_not_poisoned(tmp_path):
    class _OfflineBroker:
        def __init__(self):
            self.cancelled = False
            self.pf_calls = 0

        def get_position(self, sym):
            return None

        def resolve_submitted_order(self, sym, coid):
            return ("found", {
                "orderId": 555, "status": "FILLED", "side": "BUY",
                "executedQty": "0.1", "cummulativeQuoteQty": "1000.0", "updateTime": 2000,
            })

        def recover_exit_event(self, pos, fill_ts, **kw):
            return BrokerEvent("exit", "ETHUSDT", 3000, 10500.0, 0.1, reason="tp", fee=0.5)

        def cancel_all_symbol_orders(self, sym):
            self.cancelled = True
            return True

        def on_bar(self, bar):
            pass

        def drain_events(self):
            return []

        def preflight_order(self, intent):
            self.pf_calls += 1
            if self.pf_calls == 1:
                raise RuntimeError("transient network error")
            return True, ""

        def place_limit_order(self, *a, **kw):
            return "lim-1"

    led = ExecutionLedger("ETHUSDT", root=tmp_path)
    intent = OrderIntent("ETHUSDT", "LONG", "limit", 10000.0, 9800.0, 10500.0, 1.0, "d_old",
                         limit_price=10000.0, pending_timeout_min=60)
    view_old = DecisionView("ETHUSDT", 1000, "enter", "d_old", "llm_strategy_run", "p", "m", None, intent)
    led.record_submitted("ex_offline", view_old, intent, 0.1, mode="live")

    b = _OfflineBroker()
    # Startup reconcile must recover FILLED+CLOSED trade instead of erasing it as cancelled!
    r = ExecutionRunner("ETHUSDT", decision_source=_EmptySource(), broker=b,
                        exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
                        balance_usdt=5000.0, cap_usdt=5000.0)
    assert b.cancelled is False
    assert r.reconcile_result.status == "flat"
    assert len(led.closed_trades()) == 1 and led.closed_trades()[0]["closed"]["reason"] == "tp"

    # Transient preflight error must NOT advance _watermark_ts -> next bar retries and submits!
    intent_new = OrderIntent("ETHUSDT", "LONG", "limit", 10000.0, 9800.0, 10500.0, 1.0, "d_new",
                             limit_price=10000.0, pending_timeout_min=60)
    view_new = DecisionView("ETHUSDT", 5000, "enter", "d_new", "llm_strategy_run", "p", "m", None, intent_new)
    r.decision_source = _OneSource(view_new)
    r.on_bar({"open_time": 5000, "open": 10000, "high": 10000, "low": 10000, "close": 10000})
    assert r._pending is None and r._watermark_ts is None
    r.on_bar({"open_time": 6000, "open": 10000, "high": 10000, "low": 10000, "close": 10000})
    assert r._pending is not None and r._watermark_ts == 5000


def test_one_shot_ambiguous_partial_and_fallback_orig_bracket(tmp_path):
    class _AmbigPartialBroker:
        def __init__(self):
            self.pos = Position("ETHUSDT", "LONG", 1.0, 100.0, 98.0, 103.0)
            self.oco_calls = []

        def get_position(self, sym):
            return self.pos

        def mark_price(self):
            return 102.5  # > +1.0R trigger (102.0)

        def cancel_all_symbol_orders(self, sym):
            return True

        def place_partial_close_order(self, sym, side, qty, client_order_id=None):
            # Simulate exchange actually filled 0.70 despite timeout!
            self.pos = Position("ETHUSDT", "LONG", 0.3, 100.0, 98.0, 103.0)
            raise AmbiguousOrderError("read timeout", client_order_id=client_order_id)

        def resolve_submitted_order(self, sym, cid):
            return ("found", {"orderId": 444, "status": "FILLED", "executedQty": "0.7"})

        def place_oco_order(self, sym, side, qty, price, stop_price, stop_limit_price):
            self.oco_calls.append((price, stop_price))
            # Reject new_sl and new_tp (104.0), accept Fallback 1b (orig_sl=98.0, orig_tp=103.0)!
            return abs(stop_price - 98.0) < 1e-6 and abs(price - 103.0) < 1e-6

        def on_bar(self, bar):
            pass

        def drain_events(self):
            return []

    led = ExecutionLedger("ETHUSDT", root=tmp_path)
    intent = OrderIntent("ETHUSDT", "LONG", "market", 100.0, 98.0, 103.0, 1.0, "d_os")
    view = DecisionView("ETHUSDT", 1000, "enter", "d_os", "llm_strategy_run", "p", "m", None, intent)
    led.record_submitted("ex_os", view, intent, 1.0, mode="live")
    led.record_filled("ex_os", ts=1000, price=100.0, qty=1.0)
    led.record_protected("ex_os", ts=1000, ok=True, stop_loss=98.0, take_profit=103.0)

    b = _AmbigPartialBroker()
    pol = OneShotPartialBePolicy(one_shot_cfg=OneShotExitConfig(enabled=True, min_notional_usdt=5.0))
    ec = ExecutorConfig("ETHUSDT", precision_qty=2, precision_price=2, min_order_qty=0.01)
    r = ExecutionRunner("ETHUSDT", decision_source=_EmptySource(), broker=b, exit_policy=pol,
                        ledger=led, mode="live", balance_usdt=1000.0, cap_usdt=1000.0, executor_cfg=ec)
    r.on_bar({"open_time": 2000})
    st = led.open_state()
    assert st["partial_exit"]["split_executed"] is True
    assert st["partial_exit"]["partial_qty"] == pytest.approx(0.7)
    assert st["partial_exit"]["order_id"] == "444"
    assert st["partial_exit"]["new_sl"] == pytest.approx(98.0)
    assert st["partial_exit"]["new_tp"] == pytest.approx(103.0)
    assert r._open["needs_protect"] is False
    assert len(b.oco_calls) == 3  # (new_sl,new_tp) -> (orig_sl,new_tp) -> (orig_sl,orig_tp)


def test_paper_broker_same_bar_be_reversal_and_liveloop_retryable_equity_and_unblock(tmp_path, monkeypatch):
    # 1) PaperBroker: One-Shot trigger followed by same-bar close <= new_sl -> closes at BE!
    pol = OneShotPartialBePolicy(one_shot_cfg=OneShotExitConfig(enabled=True, min_notional_usdt=5.0))
    pb = PaperBroker("ETHUSDT", pol, taker_fee_rate=0.0, sl_slippage_buffer=0.0, precision_qty=2, min_order_qty=0.01)
    pb.on_bar({"open_time": 1000, "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0})
    pb.place_market_order("ETHUSDT", "BUY", 1.0, stop_loss=98.0, take_profit=106.0)
    # Bar 2: opens 100 (fills LONG @ 100), rallies to 102.5 (triggers +1.0R partial @ 102, BE=100.3), closes at 100.0 (<= 100.3)!
    pb.on_bar({"open_time": 2000, "open": 100.0, "high": 102.5, "low": 99.8, "close": 100.0})
    evs = pb.drain_events()
    assert [e.kind for e in evs] == ["fill", "exit"]
    assert evs[1].reason == "be"
    assert evs[1].price == pytest.approx(0.7 * 102.0 + 0.3 * 100.3)

    # 2) LiveLoop: retryable cycle does NOT advance last_cycle_ts; equity preserves across 2 transient failures
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)

    class _FlakyEqBroker:
        def __init__(self):
            self.eq_seq = [1000.0, 0.0, 0.0, 0.0]
            self.idx = 0
            self.pos = None

        def account_equity_usdt(self):
            v = self.eq_seq[min(self.idx, len(self.eq_seq) - 1)]
            self.idx += 1
            return v

        def get_position(self, sym):
            return self.pos

        def on_bar(self, bar):
            pass

        def drain_events(self):
            return []

        def cancel_all_symbol_orders(self, sym):
            return True

    b_eq = _FlakyEqBroker()
    retry_calls = {"n": 0}

    def retry_cycle(sym, c, ts):
        retry_calls["n"] += 1
        return {"skipped": "forecast_error", "retryable": retry_calls["n"] < 2}

    loop = LiveLoop("ETHUSDT", cfg=cfg, broker=b_eq, decision_source=_EmptySource(),
                    cycle_fn=retry_cycle, min_decision_ts=0, tick_seconds=1.0)
    t0 = 1_797_390_000_000
    loop.tick(t0)
    assert loop.last_equity == 1000.0
    assert loop.last_cycle_ts == 0  # retryable=True prevented advancing last_cycle_ts!
    # Backoff allows retry after 2s -> 2nd call fails equity once (preserved!), finishes cycle
    loop.tick(t0 + 5_000)
    assert loop.last_equity == 1000.0  # preserved across transient glitch #1!
    assert loop.last_cycle_ts > 0
    # 2nd & 3rd consecutive equity errors: glitch #2 preserved, glitch #3 fails closed to 0.0
    loop._refresh_equity("cycle", t0 + 10_000)
    assert loop.last_equity == 1000.0
    loop._refresh_equity("cycle", t0 + 15_000)
    assert loop.last_equity == 0.0

    # 3) Stopped unresolved live loop automatically unblocks when exchange position is manually closed flat!
    monkeypatch.setenv("BINANCE_API_KEY", "k")
    monkeypatch.setenv("BINANCE_API_SECRET", "s")
    import src.execution.live_registry as reg
    monkeypatch.setattr(reg, "load_system_config", lambda: cfg)
    b_eq.pos = Position("ETHUSDT", "LONG", 0.5, 2000.0, 1900.0, 2200.0)
    loop._position_cache = b_eq.pos
    loop._capture_snapshot()
    monkeypatch.setitem(_LIVE, "ETHUSDT", loop)
    # Manually closed on exchange -> b_eq.pos = None -> start_live re-probes and unblocks!
    b_eq.pos = None
    b_eq.eq_seq = [1000.0]
    b_eq.idx = 0
    new_loop = start_live("ETHUSDT", broker=b_eq, decision_source=_EmptySource(),
                          cycle_fn=lambda *a: {}, cap_usdt=500.0, tick_seconds=60.0)
    try:
        assert new_loop is not loop and new_loop.status()["running"] is True
    finally:
        new_loop.stop()
        _LIVE.pop("ETHUSDT", None)
