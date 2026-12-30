"""Regression tests for Track 2 Execution, Broker, Ledger & Notification fixes."""
from __future__ import annotations

import os
import threading
from types import SimpleNamespace

import pytest

from src.execution.binance_broker import (
    AmbiguousOrderError,
    BinanceMarginBroker,
    make_client_order_id,
)
from src.execution.brokers import BrokerEvent, Position
from src.execution.decision_sources import DecisionView
from src.execution.execution_runner import ExecutionRunner
from src.execution.executor import ExecutorConfig
from src.execution.exit_policies import FixedSlTpPolicy, OneShotExitConfig, OneShotPartialBePolicy
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.execution.live_loop import LiveLoop, latest_closed_grid_ts
from src.execution.live_registry import _refresh_stopped_unresolved
from src.execution.live_snapshot import capture_live_snapshot
from src.execution.one_shot_manager import manage_open_one_shot
from src.execution.paper_broker import PaperBroker
from src.execution.reconciler import reconcile
from src.execution.runner_reconcile import adopt_submitted_position, reconcile_runner
from src.pipeline.data import load_system_config
from src.utils.symbol_utils import resolve_symbol


class _StaticSrc:
    def __init__(self, view=None):
        self.view = view

    def latest(self, symbol, *, as_of=None):
        return self.view


# ── Item 1: resolve_symbol USD_STABLECOIN_QUOTES ─────────────────────────────

def test_resolve_symbol_recognizes_stablecoin_quotes():
    assert resolve_symbol("BTCFDUSD") == "BTCFDUSD"
    assert resolve_symbol("btcfdusd") == "BTCFDUSD"
    assert resolve_symbol("BTCUSDC") == "BTCUSDC"
    assert resolve_symbol("BTCUSDT") == "BTCUSDT"
    assert resolve_symbol("BTCFDUSD", "USDT") == "BTCFDUSD"
    assert resolve_symbol("BTC") == "BTCUSDT"
    assert resolve_symbol("FDUSD", "USDT") == "FDUSDUSDT"


# ── Item 3: Dust after One-Shot shrink & restart orphan_position prevention ──

def test_dust_after_one_shot_shrink_closes_and_restart_is_flat(tmp_path):
    class _DustClient:
        def __init__(self):
            self.net = 0.0005  # BTCUSDT: tol=0.0001, min_order_qty=0.001
            self.trades = [
                {"id": 10, "time": 2000, "isBuyer": False, "price": "51000.0", "qty": "0.0035",
                 "commission": "0.0", "commissionAsset": "FDUSD"},
                {"id": 11, "time": 4000, "isBuyer": False, "price": "52000.0", "qty": "0.0010",
                 "commission": "0.0", "commissionAsset": "FDUSD"},
            ]

        def get_symbol_position(self, sym):
            return SimpleNamespace(net_qty=self.net)

        def get_avg_entry_price(self, sym, net):
            return 50000.0

        def get_my_trades(self, sym, lim=500):
            return list(self.trades)

        def get_ticker_price(self, sym):
            return 1.0 if sym in ("FDUSDUSDT", "USDTFDUSD") else 51000.0

    # 1) Restart with un-tradeable dust (0.0005 < min_order_qty=0.001): MUST be flat, not orphan_position
    c = _DustClient()
    b_restart = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    led = ExecutionLedger("BTCUSDT", root=tmp_path)
    assert b_restart.get_position("BTCUSDT") is None
    assert b_restart._fetch_signed_net_qty() == 0.0
    assert reconcile("BTCUSDT", led, b_restart).status == "flat"

    # 2) Tracked position shrank 70% via One-Shot (0.005 -> 0.0015 >= min_qty=0.001),
    #    then runner OCO closed leaving 0.0005 dust (33% of 0.0015, which previously failed 5% check!)
    b_live = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    c.net = 0.0015
    b_live.track_existing(Position("BTCUSDT", "LONG", 0.0015, 50000.0, 50100.0, 52000.0), fill_ts=1000, partial_done=True)
    c.net = 0.0005
    b_live.on_bar({"close": 52000.0})
    evs = b_live.drain_events()
    assert len(evs) == 1 and evs[0].kind == "exit"
    assert b_live._tracked is None

    # 3) Actively tracked sub-min_order_qty partial fill (0.0005) is still visible while tracked
    b_sub = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    b_sub.track_existing(Position("BTCUSDT", "LONG", 0.0005, 50000.0, 49000.0, 52000.0), fill_ts=1000)
    assert b_sub._fetch_signed_net_qty() == pytest.approx(0.0005)
    assert b_sub.get_position("BTCUSDT") is not None


# ── Item 4: BTCFDUSD offline recovery normalizes exec price (no double-FX) ───

def test_btcfdusd_normalize_exec_price_and_offline_recovery(tmp_path):
    class _FxClient:
        def __init__(self):
            self.fx = 1.002  # 1 FDUSD = 1.002 USDT
            self.order_map: dict[str, tuple[str, dict]] = {}
            self.trades: list[dict] = []

        def get_ticker_price(self, sym):
            if sym == "FDUSDUSDT":
                return self.fx
            return 50000.0

        def get_symbol_position(self, sym):
            return None

        def query_margin_order_by_client_id(self, sym, coid):
            return self.order_map.get(coid, ("unknown", None))

        def get_my_trades(self, sym, lim=500):
            return list(self.trades)

        def cancel_all_symbol_orders(self, sym):
            return True

    c = _FxClient()
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCFDUSD")
    assert b.normalize_exec_price(50000.0) == pytest.approx(50100.0)

    b_same = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    assert b_same.normalize_exec_price(50000.0) == pytest.approx(50000.0)

    # 1) Offline filled & closed recovery: order executed at 50000 FDUSD (= 50100 USDT)
    led = ExecutionLedger("BTCUSDT", root=tmp_path / "rec1")
    intent = OrderIntent("BTCUSDT", "LONG", "limit", 50100.0, 49100.0, 52100.0, 1.0, "d_fx1",
                         limit_price=50100.0, pending_timeout_min=60)
    view = DecisionView("BTCUSDT", 1_700_000_000_000, "enter", "d_fx1", "llm_strategy_run", "r1", "m1", None, intent)
    ref = "ex_fx1"
    led.record_submitted(ref, view, intent, 0.01, mode="live")
    coid = make_client_order_id(ref)
    assert coid is not None
    c.order_map[coid] = ("found", {
        "orderId": 777, "status": "FILLED", "side": "BUY",
        "executedQty": "0.01", "cummulativeQuoteQty": "500.0",  # 50000 FDUSD -> 50100 USDT
        "updateTime": 1_700_000_010_000,
    })
    c.trades = [
        {"id": 1, "time": 1_700_000_020_000, "isBuyer": False,
         "price": "51996.007984", "qty": "0.01", "commission": "0.0", "commissionAsset": "FDUSD"},
    ]
    runner = ExecutionRunner(
        "BTCUSDT", decision_source=_StaticSrc(), broker=b,
        exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
        balance_usdt=1000.0, cap_usdt=1000.0,
    )
    closed = led.closed_trades()
    assert len(closed) == 1
    assert closed[0]["filled"]["price"] == pytest.approx(50100.0)
    assert closed[0]["closed"]["price"] == pytest.approx(52100.0, rel=1e-4)
    assert runner.reconcile_result.status == "flat"

    # 2) adopt_submitted_position fallback to order.get("price") normalizes FDUSD -> USDT before adopt_pending
    led2 = ExecutionLedger("BTCUSDT", root=tmp_path / "rec2")
    led2.append({
        "type": "submitted", "execution_ref": "ex_fx2", "owner": "ex_fx2",
        "symbol": "BTCUSDT", "ts": 1_700_000_000_000, "decision_ref": "d_fx2",
        "side": "LONG", "order_type": "limit", "entry_ref": 0.0, "limit_price": None,
        "stop_loss": 49100.0, "take_profit": 52100.0, "risk_pct": 1.0, "qty": 0.01, "mode": "live",
    })
    coid2 = make_client_order_id("ex_fx2")
    assert coid2 is not None
    c.order_map[coid2] = ("found", {
        "orderId": 888, "status": "NEW", "side": "BUY", "type": "LIMIT",
        "origQty": "0.01", "executedQty": "0.0", "price": "50000.0",  # FDUSD
        "time": 1_700_000_001_000,
    })
    r2 = ExecutionRunner.__new__(ExecutionRunner)
    r2.symbol = "BTCUSDT"
    r2.mode = "live"
    r2.bar_ms = 900_000
    r2.ledger = led2
    r2.broker = b
    r2._open = None
    r2._pending = None
    r2._blocked_reason = "pending"
    r2.reconcile_result = None
    r2._log = lambda *a, **k: None
    r2._infer_fill_ts = lambda *a, **k: 1_700_000_001_000
    r2._record_entry_failure = lambda *a, **k: None
    r2._protect_open = lambda *a, **k: None
    assert adopt_submitted_position(r2) is True
    assert r2._pending["limit_price"] == pytest.approx(50100.0)
    # broker._pending stores exec price (FDUSD) after single conversion, NOT double-divided!
    assert b._pending["limit_price"] == pytest.approx(50000.0)


# ── Item 5: Thread-safe + fsync ExecutionLedger ──────────────────────────────

def test_execution_ledger_thread_safe_and_fsyncs(tmp_path, monkeypatch):
    fsync_calls = []
    orig_fsync = os.fsync

    def _spy_fsync(fd):
        fsync_calls.append(fd)
        return orig_fsync(fd)

    monkeypatch.setattr(os, "fsync", _spy_fsync)
    led = ExecutionLedger("ETHUSDT", root=tmp_path)
    errors: list[Exception] = []

    def _writer(tid: int):
        try:
            for i in range(15):
                led.append({"type": "filled", "execution_ref": f"ex_{tid}_{i}", "ts": i, "price": 100.0, "qty": 1.0})
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    def _reader():
        try:
            for _ in range(30):
                evs = led.events()
                assert isinstance(evs, list)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=_writer, args=(t,)) for t in range(3)]
    threads += [threading.Thread(target=_reader) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)
    assert errors == []
    assert len(led.events()) == 45
    assert len(fsync_calls) == 45


# ── Item 6: stop() keeps broker open on unresolved pending + self-heal + entry fallback ──

def test_stop_pending_cancel_deadlock_and_self_heal(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)

    class _FlakyBroker:
        def __init__(self):
            self.closed = False
            self.cancel_should_succeed = False
            self.cancel_calls = 0

        def on_bar(self, bar):
            pass

        def drain_events(self):
            return []

        def get_position(self, symbol):
            if self.closed:
                raise RuntimeError("session closed")
            return None

        def cancel_all_symbol_orders(self, symbol):
            if self.closed:
                raise RuntimeError("session closed")
            self.cancel_calls += 1
            return self.cancel_should_succeed

        def close(self):
            self.closed = True

    b = _FlakyBroker()
    loop = LiveLoop("ETHUSDT", cfg=cfg, broker=b, decision_source=_StaticSrc(),
                    cycle_fn=lambda *a: {}, min_decision_ts=0, mode="live")
    intent = OrderIntent("ETHUSDT", "LONG", "limit", 2000.0, 1950.0, 2100.0, 1.0, "d_stop",
                         limit_price=1990.0, pending_timeout_min=60)
    view = DecisionView("ETHUSDT", 1_700_000_000_000, "enter", "d_stop", "llm_strategy_run", "r1", "m1", None, intent)
    loop.ledger.record_submitted("ex_stop", view, intent, 0.1, mode="live")
    loop.runner._pending = {"execution_ref": "ex_stop", "intent": intent, "qty": 0.1, "order_id": "55", "view": view}
    loop._capture_snapshot()

    # Stop fails to cancel pending -> broker MUST NOT be closed!
    loop.stop()
    assert b.closed is False
    assert loop.status()["pending"] == "ex_stop"

    # Later Binance recovers: _refresh_stopped_unresolved retries cancel_pending_for_stop() and self-heals!
    b.cancel_should_succeed = True
    still_unresolved = _refresh_stopped_unresolved(loop)
    assert still_unresolved is False
    assert loop.status()["pending"] is None
    assert b.cancel_calls >= 2


def test_entry_price_zero_fallbacks_and_reconcile_notifications(tmp_path):
    notified: list[tuple[str, dict]] = []

    class _ZeroEntryBroker:
        def __init__(self, pos):
            self.pos = pos
            self.tracked_positions: list[Position] = []
            self.recover_ev = None

        def get_position(self, symbol):
            return self.pos

        def cancel_all_symbol_orders(self, symbol):
            return True

        def track_existing(self, position, fill_ts=0, **kw):
            self.tracked_positions.append(position)

        def has_active_exit_orders(self, symbol, side, qty):
            return True

        def recover_exit_event(self, pos, fill_ts, **kw):
            return self.recover_ev

        def place_oco_order(self, *a, **k):
            return True

    # 1) reconcile_runner offline fill with entry_price=0.0 -> falls back to sub.limit_price + calls _notify_fill
    led = ExecutionLedger("ETHUSDT", root=tmp_path / "r1")
    intent = OrderIntent("ETHUSDT", "LONG", "limit", 2010.0, 1950.0, 2100.0, 1.0, "d_z1", limit_price=2000.0)
    view = DecisionView("ETHUSDT", 1_700_000_000_000, "enter", "d_z1", "llm_strategy_run", "r1", "m1", None, intent)
    led.record_submitted("ex_z1", view, intent, 0.2, mode="live")
    b1 = _ZeroEntryBroker(Position("ETHUSDT", "LONG", 0.2, 0.0, None, None))
    r1 = ExecutionRunner.__new__(ExecutionRunner)
    r1.symbol = "ETHUSDT"; r1.mode = "live"; r1.bar_ms = 900_000; r1.ledger = led; r1.broker = b1
    r1._open = None; r1._pending = None; r1._blocked_reason = ""; r1.reconcile_result = None
    r1._log = lambda *a, **k: None
    r1._infer_fill_ts = lambda *a, **k: 1_700_000_005_000
    r1._notify_fill = lambda ref, intent_, **kw: notified.append(("fill", {"ref": ref, **kw}))
    r1._notify_exit = lambda ref, **kw: notified.append(("exit", {"ref": ref, **kw}))
    reconcile_runner(r1)
    assert led.open_state()["filled"]["price"] == pytest.approx(2000.0)
    # Tracker also receives filled price (2000.0, NOT 0.0) so BE classification works after restart!
    assert b1.tracked_positions[-1].entry_price == pytest.approx(2000.0)
    assert any(k == "fill" and d["ref"] == "ex_z1" and d["price"] == 2000.0 for k, d in notified)

    # 2) missing_position exit recovery calls _notify_exit
    b1.pos = None
    b1.recover_ev = BrokerEvent("exit", "ETHUSDT", 1_700_000_900_000, 2100.0, 0.2, reason="tp", fee=0.6, bars_held=1)
    reconcile_runner(r1)
    assert any(k == "exit" and d["ref"] == "ex_z1" and d["exit_reason"] == "tp" for k, d in notified)

    # 3) _cancel_pending cancel-race with pos.entry_price=0.0 -> falls back to limit_price
    led3 = ExecutionLedger("ETHUSDT", root=tmp_path / "r3")
    led3.record_submitted("ex_z3", view, intent, 0.2, mode="live")
    b3 = _ZeroEntryBroker(Position("ETHUSDT", "LONG", 0.2, 0.0, None, None))
    r3 = ExecutionRunner(
        "ETHUSDT", decision_source=_StaticSrc(), broker=b3,
        exit_policy=FixedSlTpPolicy(), ledger=led3, mode="live",
        balance_usdt=1000.0, cap_usdt=1000.0,
    )
    r3._open = None
    r3._pending = {"execution_ref": "ex_z3", "intent": intent, "qty": 0.2, "order_id": "9", "view": view, "limit_price": 2000.0}
    assert r3._cancel_pending("pending_timeout", 1_700_000_020_000) is False
    assert led3.open_state()["filled"]["price"] == pytest.approx(2000.0)


# ── Item 7a: live_snapshot unrealized_usdt & unrealized_r ────────────────────

def test_live_snapshot_includes_unrealized_pnl_and_r(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    loop = LiveLoop("ETHUSDT", cfg=cfg, mode="paper", equity_usdt=1000.0,
                    decision_source=_StaticSrc(), cycle_fn=lambda *a: {}, min_decision_ts=0)
    intent = OrderIntent("ETHUSDT", "LONG", "market", 2000.0, 1950.0, 2100.0, 1.0, "d_snap")
    view = DecisionView("ETHUSDT", 1_700_000_000_000, "enter", "d_snap", "llm_strategy_run", "r1", "m1", None, intent)
    loop.ledger.record_submitted("ex_snap", view, intent, 0.5, mode="paper")
    loop.ledger.record_filled("ex_snap", ts=1_700_000_001_000, price=2000.0, qty=0.5)
    loop.runner._open = {"execution_ref": "ex_snap"}
    # Simulate One-Shot already moved current stop_loss to BE (2007.5), while orig_sl in ledger is 1950.0
    loop._position_cache = Position("ETHUSDT", "LONG", 0.15, 2000.0, 2007.5, 2100.0)
    loop.last_mark_price = 2075.0
    snap = capture_live_snapshot(loop)
    pos = snap["position"]
    assert pos["unrealized_usdt"] == pytest.approx(0.15 * 75.0)
    # R uses orig_sl (1950 -> risk_unit=50), so +75 / 50 = +1.5R
    assert pos["unrealized_r"] == pytest.approx(1.5)


# ── Item 7c: one_shot_manager ambiguous inference & actual normalized fill price ──

def test_one_shot_ambiguous_qty_drop_inference_and_actual_fill_price(tmp_path):
    os_cfg = OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0, min_notional_usdt=10.0)
    pol = OneShotPartialBePolicy(sl_slippage_buffer=0.0, one_shot_cfg=os_cfg)
    intent = OrderIntent("BTCUSDT", "LONG", "market", 50000.0, 49000.0, 52000.0, 1.0, "d_os")
    view = DecisionView("BTCUSDT", 1_700_000_000_000, "enter", "d_os", "llm_strategy_run", "r1", "m1", None, intent)

    # Case 1: Normal partial close records normalized cummulativeQuoteQty/executedQty from _last_order_response
    led1 = ExecutionLedger("BTCUSDT", root=tmp_path / "os1")
    led1.record_submitted("ex_os1", view, intent, 0.01, mode="live")
    led1.record_filled("ex_os1", ts=1_700_000_001_000, price=50000.0, qty=0.01)

    class _BrokerActualPx:
        def __init__(self):
            self.client = SimpleNamespace(_last_order_response={
                "orderId": 501, "executedQty": "0.007", "cummulativeQuoteQty": "350.35",  # 50050 FDUSD
            })
            self.rem = Position("BTCUSDT", "LONG", 0.01, 50000.0, 49000.0, 52000.0)
            self.last_partial_order_id = "501"

        def mark_price(self):
            return 51000.0  # pre-cancel ticker (+1R)

        def get_position(self, sym):
            return self.rem

        def cancel_all_symbol_orders(self, sym):
            return True

        def place_partial_close_order(self, sym, side, qty, *, client_order_id=None):
            self.rem = Position("BTCUSDT", "LONG", 0.003, 50000.0, 49000.0, 52000.0)
            return 0.007

        def normalize_exec_price(self, px):
            return px * 1.002  # 50050 * 1.002 = 50150.10 USDT

        def place_oco_order(self, *a, **k):
            return True

    r1 = SimpleNamespace(
        symbol="BTCUSDT", mode="live", ledger=led1, broker=_BrokerActualPx(),
        exit_policy=pol, executor_cfg=ExecutorConfig("BTCUSDT", precision_qty=4, min_order_qty=0.001),
        last_error="", _open={"execution_ref": "ex_os1", "intent": intent},
        _protect_open=lambda *a, **k: None, _bar_ts=lambda b: 1_700_000_050_000,
        _log=lambda *a, **k: None,
    )
    manage_open_one_shot(r1, {})
    pe1 = led1.open_state()["partial_exit"]
    assert pe1["split_executed"] is True
    assert pe1["price"] == pytest.approx(50150.10)

    # Case 2: Step C raises AmbiguousOrderError, first lookup unknown, Step D shows qty dropped >= min_order_qty -> infers split!
    led2 = ExecutionLedger("BTCUSDT", root=tmp_path / "os2")
    led2.record_submitted("ex_os2", view, intent, 0.01, mode="live")
    led2.record_filled("ex_os2", ts=1_700_000_001_000, price=50000.0, qty=0.01)

    class _BrokerAmbiguous:
        def __init__(self):
            self.client = SimpleNamespace(_last_order_response=None)
            self.pos = Position("BTCUSDT", "LONG", 0.01, 50000.0, 49000.0, 52000.0)
            self.resolve_calls = 0

        def mark_price(self):
            return 51000.0

        def get_position(self, sym):
            return self.pos

        def cancel_all_symbol_orders(self, sym):
            return True

        def place_partial_close_order(self, sym, side, qty, *, client_order_id=None):
            # Exchange actually filled 0.007 before timing out!
            self.pos = Position("BTCUSDT", "LONG", 0.003, 50000.0, 49000.0, 52000.0)
            raise AmbiguousOrderError("timeout", client_order_id=client_order_id)

        def resolve_submitted_order(self, sym, coid):
            self.resolve_calls += 1
            return "unknown", None

        def place_oco_order(self, *a, **k):
            return True

    b2 = _BrokerAmbiguous()
    r2 = SimpleNamespace(
        symbol="BTCUSDT", mode="live", ledger=led2, broker=b2,
        exit_policy=pol, executor_cfg=ExecutorConfig("BTCUSDT", precision_qty=4, min_order_qty=0.001),
        last_error="", _open={"execution_ref": "ex_os2", "intent": intent},
        _protect_open=lambda *a, **k: None, _bar_ts=lambda b: 1_700_000_050_000,
        _log=lambda *a, **k: None,
    )
    manage_open_one_shot(r2, {})
    assert b2.resolve_calls == 3  # pre-Step-C idempotency check + Step C catch + re-query after Step D qty drop!
    pe2 = led2.open_state()["partial_exit"]
    assert pe2["split_executed"] is True
    assert pe2["partial_qty"] == pytest.approx(0.007)
    assert pe2["remaining_qty"] == pytest.approx(0.003)


# ── Item 7d: Paper Live passes bounded start_ms to load_klines ───────────────

def test_paper_tick_passes_bounded_start_ms_to_load_klines(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    t0 = latest_closed_grid_ts(1_797_390_000_000, cfg)
    bars_store = [
        {"open_time": t0, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": t0 + 900_000, "open": 100.0, "high": 102.0, "low": 99.5, "close": 101.0},
    ]
    seen_start_ms: list[int | None] = []

    def _spy_load_klines(symbol, interval, cfg_=None, start_ms=None, end_ms=None):
        seen_start_ms.append(start_ms)
        return [b for b in bars_store if start_ms is None or b["open_time"] >= start_ms]

    monkeypatch.setattr("src.execution.live_loop.load_klines", _spy_load_klines)
    loop = LiveLoop("ETHUSDT", cfg=cfg, mode="paper", equity_usdt=1000.0,
                    decision_source=_StaticSrc(), cycle_fn=lambda *a: {}, min_decision_ts=0)
    loop.tick(t0 + 900_000 + 1000)
    # Initial tick uses bounded recent lookback (not None!)
    assert seen_start_ms[0] is not None and seen_start_ms[0] > 0
    # After feeding t0, tick 2 first seeks to _last_paper_bar_ts == t0, replays t0+900k, then seeks to t0+900k!
    seen_start_ms.clear()
    loop.tick(t0 + 2 * 900_000 + 1000)
    assert seen_start_ms[0] == t0
    assert seen_start_ms[-1] == t0 + 900_000


# ── Item 7e: PaperBroker.track_existing + Paper Live restart recovery ────────

def test_paper_live_recovers_open_position_and_partial_across_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    t0 = latest_closed_grid_ts(1_797_390_000_000, cfg)

    # Pre-populate a paper ledger with an open LONG that ALREADY executed One-Shot 70% partial exit!
    ledger_root = tmp_path / "paper_live"
    led = ExecutionLedger("ETHUSDT", root=ledger_root)
    intent = OrderIntent("ETHUSDT", "LONG", "market", 100.0, 90.0, 120.0, 1.0, "d_paper_rec")
    view = DecisionView("ETHUSDT", t0, "enter", "d_paper_rec", "llm_strategy_run", "r1", "m1", None, intent)
    led.record_submitted("ex_prec", view, intent, 1.0, mode="paper")
    led.record_filled("ex_prec", ts=t0 + 900_000, price=100.0, qty=1.0, order_id="paper-1")
    led.record_partial_exit(
        "ex_prec", ts=t0 + 2 * 900_000, price=110.0,
        partial_qty=0.7, remaining_qty=0.3,
        new_sl=101.5, new_tp=120.0, split_executed=True, mode="paper",
    )

    bars_store = [
        {"open_time": t0 + 2 * 900_000, "open": 108.0, "high": 111.0, "low": 107.0, "close": 110.0},
        # Next bar after restart hits runner TP=120!
        {"open_time": t0 + 3 * 900_000, "open": 110.0, "high": 121.0, "low": 109.0, "close": 120.5},
    ]
    monkeypatch.setattr(
        "src.execution.live_loop.load_klines",
        lambda sym, iv, cfg_=None, start_ms=None, end_ms=None: [
            b for b in bars_store if start_ms is None or b["open_time"] >= start_ms
        ],
    )

    # Simulate server restart: brand new LiveLoop + brand new PaperBroker pointing at same paper ledger
    loop = LiveLoop("ETHUSDT", cfg=cfg, mode="paper", equity_usdt=1000.0,
                    ledger_root=ledger_root, decision_source=_StaticSrc(),
                    cycle_fn=lambda *a: {}, min_decision_ts=t0 + 4 * 900_000)

    # MUST recover as "open" (NOT blocked with "missing_position"!)
    assert loop.runner.reconcile_result.status == "open"
    assert loop.status()["blocked"] == "open"
    assert loop.status()["owner"] == "ex_prec"
    pos = loop.broker.get_position("ETHUSDT")
    assert pos is not None and pos.qty == pytest.approx(0.3) and pos.stop_loss == pytest.approx(101.5)
    assert isinstance(loop.broker, PaperBroker)
    assert loop.broker._partial_done is True
    assert len(loop.broker._partial_legs) == 1
    assert loop.broker._orig_entry == pytest.approx(100.0)
    assert loop.broker._orig_sl == pytest.approx(90.0)

    # Next tick replays the bar at t0 + 3*900_000 -> closes runner at 120 with combined 2-leg qty=1.0 & price=113.0!
    loop.tick(t0 + 4 * 900_000 + 1000)
    closed = led.closed_trades()
    assert len(closed) == 1
    assert closed[0]["closed"]["reason"] == "tp"
    assert closed[0]["closed"]["qty"] == pytest.approx(1.0)
    assert closed[0]["closed"]["price"] == pytest.approx(113.0)
    assert loop.broker.get_position("ETHUSDT") is None
    assert loop.status()["blocked"] == ""
