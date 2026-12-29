"""Regression tests for Round-2 adversarial code review fixes (3 P1 + key P2)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.dashboard.server import (
    RateLimitMiddleware,
    SameOriginMiddleware,
    SecurityHeadersMiddleware,
    TokenAuthMiddleware,
    app,
)
from src.evolution.path_metrics import compute_path_metrics
from src.execution.binance_broker import BinanceMarginBroker
from src.execution.binance_orders import place_partial_close_order
from src.execution.execution_runner import ExecutionRunner
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.execution.one_shot_manager import manage_open_one_shot
from src.infrastructure.binance.margin_client import BinanceMarginClient


# ---------------------------------------------------------------------------
# P1 #1: Fee-trimmed min_order_qty BUY fill must NOT wedge pending or cancel
# ---------------------------------------------------------------------------

def test_p1_fee_trimmed_min_qty_buy_fill_detected_via_raw_tolerance():
    """A valid BUY of min_order_qty=0.001 BTC trimmed by 0.1% base fee -> 0.000999
    must be detected as a fill once get_margin_order confirms executedQty > 0."""
    client = MagicMock()
    client.get_symbol_position.return_value = SimpleNamespace(net_qty=0.000999, avg_entry_price=90000.0)
    client.get_margin_order.return_value = {
        "orderId": 777,
        "status": "FILLED",
        "executedQty": "0.001",
        "cummulativeQuoteQty": "90.0",
        "updateTime": 1700000005000,
    }
    client.get_avg_entry_price.return_value = 90000.0
    client.get_margin_trades.return_value = []

    broker = BinanceMarginBroker(client, "BTCUSDT", execution_symbol="BTCUSDT")
    broker._specs_cache = (4, 2, 0.0001, 0.001)
    broker._pending = {
        "side": "LONG",
        "order_type": "market",
        "qty": 0.001,
        "order_id": "777",
        "client_order_id": "bs_fee_trim_1",
        "zero_net_polls": 1,  # next poll triggers order_info check
    }

    broker._poll()
    assert broker._pending is None
    assert broker._tracked is not None
    assert abs(float(broker._tracked["qty"]) - 0.000999) < 1e-9
    fills = [ev for ev in broker._events if ev.kind == "fill"]
    assert len(fills) == 1
    assert abs(fills[0].qty - 0.000999) < 1e-9
    # Subsequent get_position() stays visible because tracking_sub_min is True
    pos = broker.get_position("BTCUSDT")
    assert pos is not None and abs(pos.qty - 0.000999) < 1e-9


def test_p1_cancel_pending_refuses_cancelled_when_order_executed(tmp_path: Path):
    """_cancel_pending must NOT record_cancelled if resolve_submitted_order shows executedQty > 0."""
    broker = MagicMock()
    broker.cancel_all_symbol_orders.return_value = True
    broker.get_position.return_value = None
    broker.resolve_submitted_order.return_value = ("found", {"status": "FILLED", "executedQty": "0.001"})

    ledger = ExecutionLedger("BTCUSDT", root=tmp_path)
    runner = ExecutionRunner("BTCUSDT", decision_source=None, broker=broker, exit_policy=MagicMock(), ledger=ledger, mode="live")
    intent = OrderIntent(
        symbol="BTCUSDT", side="LONG", order_type="limit",
        entry_ref=90000.0, limit_price=89500.0, stop_loss=88000.0, take_profit=93000.0,
        risk_pct=1.0, decision_ref="d1", release="r1", strategy="llm_strategy_v1",
        source_stage="llm_strategy_run",
    )
    runner._pending = {
        "execution_ref": "ex_1",
        "intent": intent,
        "order_id": "123",
        "client_order_id": "bs_ex_1",
    }

    ok = runner._cancel_pending("timeout", 1700000010000)
    assert ok is False
    assert runner._pending is not None
    assert [e for e in ledger.events() if e.get("type") == "cancelled"] == []


# ---------------------------------------------------------------------------
# P1 #2: Partial close resets _last_order_response and validates side/coid
# ---------------------------------------------------------------------------

def test_p1_partial_close_resets_stale_last_order_response_and_guards_mismatch():
    """If new_margin_order returns None, stale entry response must never leak into partial close."""
    mc = object.__new__(BinanceMarginClient)
    mc.client = MagicMock()
    mc.client.new_margin_order.return_value = None
    mc._last_order_response = {
        "orderId": 111,
        "clientOrderId": "bs_entry_111",
        "side": "BUY",
        "executedQty": "0.01",
        "cummulativeQuoteQty": "900.0",
    }
    mc._precisions_cache = {"BTCUSDT": (4, 2, 0.0001)}
    mc._get_min_order_qty = MagicMock(return_value=0.001)

    filled = mc.execute_partial_market_close("BTCUSDT", "SELL", 0.007, client_order_id="bs_p_1")
    assert filled == pytest.approx(0.007)
    assert mc._last_order_response is None

    # Even if a mismatched _last_order_response somehow exists on client, binance_orders ignores it
    broker = MagicMock()
    broker.symbol = "BTCUSDT"
    broker.exec_symbol = "BTCUSDT"
    broker.client = MagicMock()
    broker.client.execute_partial_market_close.return_value = 0.007
    broker.client._last_order_response = {
        "orderId": 111,
        "clientOrderId": "bs_entry_111",
        "side": "BUY",
    }
    res = place_partial_close_order(broker, "BTCUSDT", "SELL", 0.007, client_order_id="bs_p_1")
    assert res == pytest.approx(0.007)
    assert broker._last_partial_order_id is None


def test_p1_one_shot_ignores_mismatched_last_order_response_price(tmp_path: Path):
    """One-Shot must fall back to current_price rather than adopting a mismatched BUY entry response."""
    @dataclass
    class _Pos:
        symbol: str
        side: str
        qty: float
        entry_price: float

    broker = MagicMock()
    broker.client = MagicMock()
    broker.client._last_order_response = {
        "orderId": 111,
        "clientOrderId": "bs_entry_other",
        "side": "BUY",
        "executedQty": "0.1",
        "cummulativeQuoteQty": "9000.0",  # 90,000 entry price (WRONG side/coid)
    }
    broker.place_partial_close_order.return_value = 0.07
    broker.get_position.side_effect = [
        _Pos("BTCUSDT", "LONG", 0.1, 90000.0),  # initial pre-cancel fetch
        _Pos("BTCUSDT", "LONG", 0.1, 90000.0),  # Step B post-cancel re-verify
        _Pos("BTCUSDT", "LONG", 0.03, 90000.0),  # Step D post-partial remaining
    ]
    broker.mark_price.return_value = 91050.0
    broker.cancel_all_symbol_orders.return_value = True
    broker.place_oco_order.return_value = True
    broker.update_tracked_protection = MagicMock()
    broker._last_partial_order_id = None
    broker.last_partial_order_id = None
    broker.normalize_exec_price = lambda x: x

    intent = OrderIntent(
        symbol="BTCUSDT", side="LONG", order_type="limit",
        entry_ref=90000.0, limit_price=90000.0, stop_loss=89000.0, take_profit=92000.0,
        risk_pct=1.0, decision_ref="d1", release="r1", strategy="llm_strategy_v1",
        source_stage="llm_strategy_run",
    )
    view = SimpleNamespace(ts=1, decision_ref="d1", source_stage="llm_strategy_run")
    ledger = ExecutionLedger("BTCUSDT", root=tmp_path)
    ledger.record_submitted("ex_os1", view, intent, 0.1, mode="live", order_id="111")
    ledger.record_filled("ex_os1", ts=2, price=90000.0, qty=0.1, order_id="111")

    policy = MagicMock()
    policy.evaluate_one_shot.return_value = SimpleNamespace(
        can_split=True, new_sl=90150.0, new_tp=92000.0, partial_qty=0.07, remaining_qty=0.03,
        unrealized_r=1.05, reason="one_shot_1r",
    )

    runner = ExecutionRunner("BTCUSDT", decision_source=None, broker=broker, exit_policy=policy, ledger=ledger, mode="live")
    runner._open = {"execution_ref": "ex_os1", "intent": intent, "needs_protect": False}

    manage_open_one_shot(runner, {"close": 91050.0, "close_time": 3})
    pe = [e for e in ledger.events() if e.get("type") == "partial_exit"][-1]
    assert pe["price"] == pytest.approx(91050.0)


# ---------------------------------------------------------------------------
# P1 #3: Middleware LIFO order places SecurityHeaders -> RateLimit -> TokenAuth -> SameOrigin
# ---------------------------------------------------------------------------

def test_p1_server_middleware_order_rate_limit_before_auth():
    classes = [m.cls for m in app.user_middleware]
    idx_sec = classes.index(SecurityHeadersMiddleware)
    idx_rl = classes.index(RateLimitMiddleware)
    idx_auth = classes.index(TokenAuthMiddleware)
    idx_csrf = classes.index(SameOriginMiddleware)
    # In app.user_middleware, index 0 is outermost (executed first on incoming requests).
    assert idx_sec < idx_rl < idx_auth < idx_csrf


# ---------------------------------------------------------------------------
# P2 #6: compute_path_metrics handles fill mid-bar inside the latest closed bar
# ---------------------------------------------------------------------------

def test_p2_path_metrics_latest_closed_bar_mid_bar_fill():
    bars = [
        {"open_time": 1000, "high": 102.0, "low": 99.0, "close": 101.0},
        {"open_time": 2000, "high": 105.0, "low": 99.5, "close": 104.0},
    ]
    res = compute_path_metrics(
        "LONG", 100.0, 2.0,
        fill_ts=2300, exit_ts=2900, bars=bars, pnl_r=1.5,
    )
    assert res["mfe_r"] == pytest.approx(2.5)
    assert res["mae_r"] == pytest.approx(-0.25)
    assert res["hit_1r_before_exit"] is True


# ---------------------------------------------------------------------------
# Hard Guard macro-bar LIMIT validity cap (scales with active timeframe macro bar)
# ---------------------------------------------------------------------------

def test_hard_guard_limit_valid_macro_bars_scales_with_macro_interval():
    from src.pipeline.llm_strategy.validation import check_live_hard_guard, load_hard_guard_config

    hg = load_hard_guard_config()
    assert hg.max_limit_valid_macro_bars == pytest.approx(24.0)
    assert hg.max_limit_valid_hours(3_600_000) == pytest.approx(24.0)
    assert hg.max_limit_valid_hours(4 * 3_600_000) == pytest.approx(96.0)

    def _dec(vh: int) -> dict:
        return {
            "action": "LIMIT",
            "reference_price": 100.0,
            "confidence": 0.7,
            "rationale": "Clean pullback setup at support.",
            "order": {
                "side": "long",
                "limit_price": 99.0,
                "stop_loss": 97.0,
                "take_profit": 104.0,
                "valid_for_hours": vh,
            },
        }

    facts = {"applicable": True, "rr_gross": 2.5, "rr_net": 2.3, "fee_r_estimate": 0.05}
    sizing = {"feasible": True, "qty": 1.0}
    inp = {"reference_price": 100.0}

    # 1h macro: 24h allowed, 48h blocked
    assert check_live_hard_guard(inp, _dec(24), facts, sizing, macro_ms=3_600_000)["allowed"] is True
    blocked = check_live_hard_guard(inp, _dec(48), facts, sizing, macro_ms=3_600_000)
    assert blocked["allowed"] is False
    assert any("limit_valid_too_long:48h>24h" in b for b in blocked["blocks"])

    # 4h macro: 48h and 96h both allowed (24 * 4h = 96h), 120h blocked
    assert check_live_hard_guard(inp, _dec(48), facts, sizing, macro_ms=4 * 3_600_000)["allowed"] is True
    assert check_live_hard_guard(inp, _dec(96), facts, sizing, macro_ms=4 * 3_600_000)["allowed"] is True
    blocked_4h = check_live_hard_guard(inp, _dec(120), facts, sizing, macro_ms=4 * 3_600_000)
    assert blocked_4h["allowed"] is False
    assert any("limit_valid_too_long:120h>96h" in b for b in blocked_4h["blocks"])
