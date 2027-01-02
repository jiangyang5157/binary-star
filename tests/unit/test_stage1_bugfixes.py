"""Stage 1 regression tests: Form A lease safety, stop/recheck locks, expired LIMITs,
bar_simulator One-Shot alignment, chat draft superseding, and profile_id threading."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.execution import live_registry as LR
from src.execution import symbol_lease as SL
from src.execution.bar_simulator import simulate_selected
from src.execution.brokers import Position
from src.execution.decision_sources import DecisionView, OrderIntent
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import OneShotExitConfig, load_exit_policy
from src.execution.ledger import ExecutionLedger
from src.execution.live_loop import LiveLoop
from src.pipeline.llm_strategy import chat, validation

HOUR = 3_600_000
TEST_KEY = "stage1-regression-test-api-key-55555"


def _spawn_lease_holder(lock_dir: Path, symbol: str = "BTCUSDT", profile: str = "15m_1h") -> subprocess.Popen:
    env = dict(os.environ)
    env["BINANCE_API_KEY"] = TEST_KEY
    code = (
        "import time; from pathlib import Path; from src.execution import symbol_lease as SL; "
        f"ok, _ = SL.acquire_trade_lease({symbol!r}, {profile!r}, 'data/live_15m_1h', lock_dir=Path({str(lock_dir)!r})); "
        "assert ok; print('CLAIMED', flush=True); time.sleep(20)"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
    )
    assert proc.stdout is not None
    assert proc.stdout.readline().strip() == "CLAIMED"
    return proc


class _DummyBroker:
    def __init__(self, *, pos=None, raise_on_pos: bool = False):
        self.pos = pos
        self.raise_on_pos = raise_on_pos
        self.pos_calls = 0
        self.placed_limits: list[dict] = []
        self.closed = False

    def get_position(self, symbol: str):
        self.pos_calls += 1
        if self.raise_on_pos:
            raise RuntimeError("binance timeout")
        return self.pos

    def get_balance_usdt(self) -> float:
        return 1000.0

    def on_bar(self, bar: dict) -> None:
        return None

    def drain_events(self) -> list:
        return []

    def open_order_count(self, symbol: str) -> int:
        return 0

    def get_order_status(self, symbol: str, order_id: str) -> str:
        return "NEW"

    def cancel_order(self, symbol: str, order_id: str) -> bool:
        return True

    def place_limit_order(self, symbol: str, side: str, qty: float, price: float, **kwargs) -> str:
        self.placed_limits.append({"symbol": symbol, "side": side, "qty": qty, "price": price, **kwargs})
        return "ord-1"

    def close(self) -> None:
        self.closed = True


class _EmptySource:
    def latest(self, symbol: str, *, as_of=None, now_ms=None):
        return None

    def latest_selected(self, symbol: str, *, as_of=None, now_ms=None):
        return None


def _base_cfg(tmp_path: Path, monkeypatch=None) -> dict:
    root = str(tmp_path / "data")
    if monkeypatch is not None:
        monkeypatch.setenv("DATA_ROOT", root)
    return {
        "data": {"root": root},
        "timeframe": {"profile": "15m_1h", "micro": "15m", "macro": "1h"},
    }


def test_live_loop_stop_skips_get_position_when_lease_blocked(tmp_path: Path, monkeypatch) -> None:
    lock_dir = tmp_path / "locks"
    monkeypatch.setenv("BINANCE_API_KEY", TEST_KEY)
    monkeypatch.setenv("BINARYSTAR_LOCK_DIR", str(lock_dir))
    sibling = _spawn_lease_holder(lock_dir, "BTCUSDT", "15m_1h")
    try:
        sibling_pos = Position(symbol="BTCUSDT", side="LONG", qty=0.1, entry_price=100_000.0)
        broker = _DummyBroker(pos=sibling_pos)
        cfg = _base_cfg(tmp_path, monkeypatch)
        cfg["timeframe"]["profile"] = "1h_4h"
        coord = SL.SymbolLeaseCoordinator(
            "BTCUSDT", "1h_4h", 4 * HOUR, str(tmp_path / "data"),
            enabled=True, api_key=TEST_KEY, lock_dir=lock_dir,
        )
        loop = LiveLoop(
            "BTCUSDT", cfg=cfg, broker=broker, decision_source=_EmptySource(),
            cycle_fn=lambda *a, **kw: {}, min_decision_ts=10**18, async_cycle=False,
            lease_coordinator=coord,
        )
        loop.tick(now_ms=int(time.time() * 1000))
        assert loop.status()["position"] is None
        assert loop.status()["lease"]["status"] == "held_by_other"
        calls_before = broker.pos_calls

        # Mark _stop so stop() exercises _finalize_stopped_state() instead of early-returning
        loop._stop.set()
        st = loop.stop()
        assert st["position"] is None
        assert broker.pos_calls == calls_before  # never probed sibling's exchange position
    finally:
        sibling.terminate()
        sibling.wait(timeout=5)


def test_live_loop_tick_preserves_lease_on_barrier_claim_ledger_open_and_pos_error(tmp_path: Path, monkeypatch) -> None:
    lock_dir = tmp_path / "locks"
    monkeypatch.setenv("BINANCE_API_KEY", TEST_KEY)
    monkeypatch.setenv("BINARYSTAR_LOCK_DIR", str(lock_dir))
    cfg = _base_cfg(tmp_path, monkeypatch)
    broker = _DummyBroker(pos=None)
    coord = SL.SymbolLeaseCoordinator(
        "BTCUSDT", "15m_1h", HOUR, str(tmp_path / "data"),
        enabled=True, api_key=TEST_KEY, lock_dir=lock_dir,
    )
    loop = LiveLoop(
        "BTCUSDT", cfg=cfg, broker=broker, decision_source=_EmptySource(),
        cycle_fn=lambda *a, **kw: {}, min_decision_ts=10**18, async_cycle=False,
        lease_coordinator=coord,
    )
    try:
        # 1) Simulate background worker calling publish_barrier(produced_order=True) AFTER runner.on_bar
        ok, _ = SL.acquire_trade_lease("BTCUSDT", "15m_1h", str(tmp_path / "data"), api_key=TEST_KEY, lock_dir=lock_dir)
        assert ok
        orig_on_bar = loop.runner.on_bar

        def _inject_barrier_after_on_bar(bar):
            orig_on_bar(bar)
            with loop._lease._barrier_claim_lock:
                loop._lease._barrier_claim_cutoff_ms = 1_798_776_000_000

        monkeypatch.setattr(loop.runner, "on_bar", _inject_barrier_after_on_bar)
        loop.tick(now_ms=int(time.time() * 1000))
        assert SL.inspect_trade_lease("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=lock_dir)["status"] == "held_by_self"

        # Next tick consumes barrier claim cleanly -> since still flat, lease releases!
        monkeypatch.setattr(loop.runner, "on_bar", orig_on_bar)
        loop.tick(now_ms=int(time.time() * 1000))
        assert SL.inspect_trade_lease("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=lock_dir)["status"] == "free"

        # 2) Broker get_position raises -> do NOT release held lease
        ok, _ = SL.acquire_trade_lease("BTCUSDT", "15m_1h", str(tmp_path / "data"), api_key=TEST_KEY, lock_dir=lock_dir)
        assert ok
        broker.raise_on_pos = True
        loop.tick(now_ms=int(time.time() * 1000))
        assert SL.inspect_trade_lease("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=lock_dir)["status"] == "held_by_self"

        # 3) Ledger open_state() non-null (ambiguous submit) -> preserve lease even when get_position returns None
        broker.raise_on_pos = False
        intent = OrderIntent(
            symbol="BTCUSDT", side="LONG", order_type="limit", entry_ref=100.0,
            stop_loss=95.0, take_profit=115.0, risk_pct=1.0, decision_ref="llm_strategy_run:r1",
            release="v3", strategy="gemini", source_stage="llm_strategy_run", limit_price=100.0,
            pending_timeout_min=60,
        )
        view = DecisionView(
            symbol="BTCUSDT", ts=1_798_776_000_000, action="enter", decision_ref="llm_strategy_run:r1",
            source_stage="llm_strategy_run", release="v3", strategy="gemini", intent=intent,
        )
        loop.ledger.record_submitted("exec_ambig_1", view, intent, 1.0, mode="live")
        loop.tick(now_ms=int(time.time() * 1000))
        assert SL.inspect_trade_lease("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=lock_dir)["status"] == "held_by_self"
    finally:
        SL.release_trade_lease("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=lock_dir)


def test_deferred_reconcile_retries_on_error_and_unclean_clear_fails_closed(tmp_path: Path) -> None:
    lock_dir = tmp_path / "locks"
    coord = SL.SymbolLeaseCoordinator(
        "BTCUSDT", "1h_4h", 4 * HOUR, "data/live_1h_4h", api_key=TEST_KEY, lock_dir=lock_dir
    )
    coord._deferred_reconcile = True
    calls = {"n": 0}

    class _FlakyRunner:
        def reconcile(self):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("transient network error")

    runner = _FlakyRunner()
    ok1, reason1 = coord.before_tick(_DummyBroker(), runner)
    assert not ok1 and reason1 and reason1.startswith("deferred_reconcile_error:")
    assert coord._deferred_reconcile is True  # NOT lost on first error!

    ok2, reason2 = coord.before_tick(_DummyBroker(), runner)
    assert ok2 and reason2 is None
    assert coord._deferred_reconcile is False and calls["n"] == 2

    # clear_unclean_breadcrumb must NOT unlink breadcrumb while another process holds the lease flock
    sibling = _spawn_lease_holder(lock_dir, "BTCUSDT", "15m_1h")
    try:
        assert SL.clear_unclean_breadcrumb("BTCUSDT", api_key=TEST_KEY, lock_dir=lock_dir) is False
        assert SL.inspect_trade_lease("BTCUSDT", "1h_4h", api_key=TEST_KEY, lock_dir=lock_dir)["status"] == "held_by_other"
    finally:
        sibling.terminate()
        sibling.wait(timeout=5)


def test_disarm_and_recheck_release_stopped_live_locks(tmp_path: Path, monkeypatch) -> None:
    lock_dir = tmp_path / "locks"
    monkeypatch.setenv("BINANCE_API_KEY", TEST_KEY)
    monkeypatch.setenv("BINARYSTAR_LOCK_DIR", str(lock_dir))
    released: list[str] = []
    monkeypatch.setattr(LR, "_release_account_symbol_lock", lambda sym: released.append(sym))

    class _FakeStoppedLoop:
        symbol = "BTCUSDT"
        runner = SimpleNamespace(_open=None, _pending=None)

        def __init__(self, has_pos: bool):
            self._position_cache = Position("BTCUSDT", "LONG", 0.1, 100_000.0) if has_pos else None
            self.broker = _DummyBroker(pos=None)
            self._running = True

        def stop(self):
            self._running = False
            return self.status()

        def status(self):
            return {"running": self._running, "stopping": False, "pending": False, "position": self._position_cache}

    with LR._LOCK:
        saved_live = dict(LR._LIVE)
        saved_armed = LR._ARMED
        LR._LIVE.clear()
    try:
        lp_flat = _FakeStoppedLoop(has_pos=False)
        with LR._LOCK:
            LR._LIVE["BTCUSDT"] = lp_flat  # type: ignore[assignment]
        LR.disarm_live()
        assert "BTCUSDT" not in LR._LIVE
        assert "BTCUSDT" in released

        # Stopped unresolved loop whose position was manually closed on exchange -> recheck unlocks it
        released.clear()
        lp_closed = _FakeStoppedLoop(has_pos=True)
        lp_closed._running = False
        with LR._LOCK:
            LR._LIVE["BTCUSDT"] = lp_closed  # type: ignore[assignment]
        out = LR.recheck_stopped_live("BTCUSDT")
        assert out["resolved"] is True and out["still_unresolved"] is False
        assert "BTCUSDT" not in LR._LIVE
        assert "BTCUSDT" in released
    finally:
        with LR._LOCK:
            LR._LIVE.clear()
            LR._LIVE.update(saved_live)
            LR._ARMED = saved_armed


def test_expired_limit_blocked_by_hard_guard_and_execution_runner(tmp_path: Path) -> None:
    cutoff_ms = 1_798_776_000_000
    inp = {
        "reference_price": 100.0,
        "timeframe": "4h",
        "observation": {"timeframes": {"micro": {"timeframe": "1h"}, "macro": {"timeframe": "4h"}}},
    }
    decision = {
        "action": "LIMIT",
        "reference_price": 100.0,
        "confidence": 0.7,
        "rationale": "test",
        "order": {"side": "long", "limit_price": 99.0, "stop_loss": 95.0, "take_profit": 107.0, "valid_for_hours": 4},
    }
    facts = {"applicable": True, "rr_gross": 2.0, "fee_r_estimate": 0.05, "rr_net": 1.85}
    sizing = {"applicable": True, "feasible": True, "qty": 1.0, "notional_usdt": 99.0}

    # Not expired yet (3h after cutoff) -> allowed
    ok = validation.check_live_hard_guard(
        inp, decision, facts, sizing, now_ms=cutoff_ms + 3 * HOUR, decision_as_of_ms=cutoff_ms, macro_ms=4 * HOUR
    )
    assert ok["allowed"] is True

    # Expired (5h after cutoff with valid_for_hours=4) -> blocked with limit_expired
    bad = validation.check_live_hard_guard(
        inp, decision, facts, sizing, now_ms=cutoff_ms + 5 * HOUR, decision_as_of_ms=cutoff_ms, macro_ms=4 * HOUR
    )
    assert bad["allowed"] is False
    assert any(b.startswith("limit_expired:") for b in bad["blocks"])

    # _level_anchors respects string timeframe="4h" + micro="1h"
    inp_lv = {
        **inp,
        "observation": {
            "timeframes": {
                "micro": {"timeframe": "1h", "vp": {"poc": 99.5}},
                "macro": {"timeframe": "4h", "vp": {"poc": 101.0}},
            },
            "levels": {"prior_day": {"vah": 102.0}},
        },
    }
    anchors = validation._level_anchors(inp_lv, 99.0, 95.0, 107.0, 1.0)
    tfs = {a["name"]: a["timeframe"] for a in anchors}
    assert tfs["micro_vp_poc"] == "micro 1h"
    assert tfs["macro_vp_poc"] == "macro 4h"
    assert tfs["prior_day_vah"] == "micro 1h prior UTC day"

    # ExecutionRunner._maybe_enter also refuses already-expired LIMIT in live mode without touching broker/ledger
    broker = _DummyBroker()
    ledger = ExecutionLedger("BTCUSDT", root=tmp_path / "led")
    intent = OrderIntent(
        symbol="BTCUSDT", side="LONG", order_type="limit", entry_ref=99.0,
        stop_loss=95.0, take_profit=107.0, risk_pct=1.0, decision_ref="llm_strategy_run:exp1",
        release="v3", strategy="gemini", source_stage="llm_strategy_run", limit_price=99.0,
        pending_timeout_min=240,
    )
    view = DecisionView(
        symbol="BTCUSDT", ts=cutoff_ms - HOUR, action="enter", decision_ref="llm_strategy_run:exp1",
        source_stage="llm_strategy_run", release="v3", strategy="gemini", intent=intent,
    )

    class _FixedSource:
        def latest(self, symbol, *, as_of=None, now_ms=None):
            return view

        def latest_selected(self, symbol, *, as_of=None, now_ms=None):
            return view

    runner = ExecutionRunner(
        "BTCUSDT", broker=broker, ledger=ledger, decision_source=_FixedSource(),
        exit_policy=load_exit_policy(), mode="live", bar_ms=HOUR, balance_usdt=1000.0,
        notify_lifecycle=False,
    )
    runner._maybe_enter({"open_time": cutoff_ms + 5 * HOUR})
    assert broker.placed_limits == []
    assert ledger.open_state() is None
    assert runner.last_error == "limit_expired"


def test_bar_simulator_respects_tp_before_one_shot_and_same_bar_be_reversal() -> None:
    os_cfg = OneShotExitConfig(
        enabled=True, trigger_r=1.5, partial_frac=0.5,
        be_offset_r=0.15, min_runner_tp_r=2.0,
    )
    cost = {"maker_fee_rate": 0.0, "taker_fee_rate": 0.0, "sl_slippage_buffer": 0.0}
    # 1) orig_tp = 1.3R < trigger_r = 1.5R: must fill 100% at orig_tp (no One-Shot trigger!)
    bars_tp = [
        {"open_time": 1000, "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0},
        {"open_time": 2000, "open": 100.0, "high": 116.0, "low": 99.5, "close": 115.5},
    ]
    sel_tp = {"side": "long", "order_intent": {"order_type": "market", "stop_loss": 90.0, "take_profit": 113.0}}
    res = simulate_selected("BTCUSDT", 1000, sel_tp, bars_tp, cost, one_shot_cfg=os_cfg)
    assert res["status"] == "resolved"
    out1 = res["outcome"]
    assert out1["exit_reason"] == "tp"
    assert out1["partial_done"] is False
    assert out1["exit"] == pytest.approx(113.0)

    # 2) Same-bar spike above trigger_r (1.5R = 115) then close back below BE SL (101.5) -> resolves BE on same bar!
    bars_be = [
        {"open_time": 1000, "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0},
        {"open_time": 2000, "open": 100.0, "high": 116.0, "low": 99.5, "close": 100.5},
    ]
    sel_be = {"side": "long", "order_intent": {"order_type": "market", "stop_loss": 90.0, "take_profit": 125.0}}
    res2 = simulate_selected("BTCUSDT", 1000, sel_be, bars_be, cost, one_shot_cfg=os_cfg)
    assert res2["status"] == "resolved"
    out2 = res2["outcome"]
    assert out2["partial_done"] is True
    assert out2["exit_reason"] == "be"
    assert out2["bars_held"] == 1


def test_prepare_chat_request_supersedes_prior_awaiting_draft(tmp_path: Path, monkeypatch) -> None:
    cfg = _base_cfg(tmp_path, monkeypatch)
    fake_plan = {
        "input": {
            "decision_as_of_ms": 1_798_776_000_000,
            "information_cutoff_ms": 1_798_776_000_000,
            "provenance": {"input_hash": "ih"},
        },
        "messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": "usr"}],
        "params": {"model": "gemini"},
        "prompt_hash": "ph",
        "request_hash": "rh",
        "prompt_id": "v3",
        "provenance": {"profile": "15m_1h"},
    }
    monkeypatch.setattr(chat.runner, "build_call_plan", lambda *a, **kw: fake_plan)
    req1 = chat.prepare_chat_request("BTCUSDT", cfg, cap_usdt=1000.0)
    req2 = chat.prepare_chat_request("BTCUSDT", cfg, cap_usdt=500.0)
    old_loaded = chat.read_chat_request("BTCUSDT", req1["request_id"], cfg)
    assert old_loaded is not None and old_loaded["status"] == "superseded"
    assert chat.latest_pending_chat_request("BTCUSDT", cfg)["request_id"] == req2["request_id"]
    assert chat.discard_chat_request("BTCUSDT", req2["request_id"], cfg) is True
    # After discarding req2, req1 must NOT resurrect!
    assert chat.latest_pending_chat_request("BTCUSDT", cfg) is None


def test_publish_barrier_skips_claim_when_stopped_and_unresolved_keeps_held_lease(tmp_path: Path, monkeypatch) -> None:
    import threading
    lock_dir = tmp_path / "locks"
    monkeypatch.setenv("BINANCE_API_KEY", TEST_KEY)
    monkeypatch.setenv("BINARYSTAR_LOCK_DIR", str(lock_dir))
    # Spawn a sibling peer so has_sibling_peers() is True
    sibling = subprocess.Popen(
        [
            sys.executable, "-c",
            "import time; from pathlib import Path; from src.execution import symbol_lease as SL; "
            f"SL.register_peer('BTCUSDT', '1h_4h', {4 * HOUR}, 'data/live_1h_4h', lock_dir=Path({str(lock_dir)!r})); "
            "print('READY', flush=True); time.sleep(20)",
        ],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        env={**os.environ, "BINANCE_API_KEY": TEST_KEY},
    )
    try:
        assert sibling.stdout is not None and sibling.stdout.readline().strip() == "READY"
        coord = SL.SymbolLeaseCoordinator(
            "BTCUSDT", "15m_1h", HOUR, str(tmp_path / "data"),
            enabled=True, api_key=TEST_KEY, lock_dir=lock_dir,
        )
        stopped_ev = threading.Event()
        stopped_ev.set()
        cutoff = 1_798_776_000_000
        # Orphaned async thread finishes after stop(): must NOT claim lease!
        coord.publish_barrier("BTCUSDT", cutoff, produced_order=True, stop_event=stopped_ev)
        assert SL.inspect_trade_lease("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=lock_dir)["status"] == "free"

        # _unresolved() must return True when loop holds its own trade lease (fail-closed)
        fake_held = SimpleNamespace(
            status=lambda: {"running": False, "stopping": False, "pending": False, "position": None, "lease": {"status": "held_by_self"}},
            ledger=None,
        )
        assert LR._unresolved(fake_held) is True  # type: ignore[arg-type]
    finally:
        sibling.terminate()
        sibling.wait(timeout=5)


def test_entry_cache_ttl_and_tracked_entry_precedence(monkeypatch) -> None:
    from unittest.mock import MagicMock
    from src.execution.binance_broker import BinanceMarginBroker
    from src.infrastructure.binance.margin_client import BinanceMarginClient

    # 1) MarginClient._entry_cache expires after TTL even when net_qty is unchanged
    mc = object.__new__(BinanceMarginClient)
    mc._entry_cache = {}
    mc._entry_cache_ttl_s = 10.0
    mc.client = MagicMock()
    t_now = [1000.0]
    monkeypatch.setattr("src.infrastructure.binance.margin_client.time.monotonic", lambda: t_now[0])
    # First call: margin_my_trades lags (only old trade 968.0 present)
    mc.client.margin_my_trades.return_value = [
        {"id": 1, "isBuyer": True, "qty": "0.351", "price": "968.0", "time": 100},
    ]
    assert mc.get_avg_entry_price("ZECUSDT", 0.332) == pytest.approx(968.0)
    # Within TTL: returns cached value without re-querying
    mc.client.margin_my_trades.return_value = [
        {"id": 1, "isBuyer": True, "qty": "0.351", "price": "968.0", "time": 100},
        {"id": 2, "isBuyer": False, "qty": "0.351", "price": "1010.0", "time": 200},
        {"id": 3, "isBuyer": True, "qty": "0.332", "price": "1042.9", "time": 300},
    ]
    t_now[0] = 1005.0
    assert mc.get_avg_entry_price("ZECUSDT", 0.332) == pytest.approx(968.0)
    # Past TTL: re-queries and picks up the new trade 1042.9
    t_now[0] = 1011.0
    assert mc.get_avg_entry_price("ZECUSDT", 0.332) == pytest.approx(1042.9)

    # 2) BinanceMarginBroker._position_obj prefers verified tracked fill entry over lagging get_avg_entry_price
    fake_client = MagicMock()
    fake_client.get_symbol_position.return_value = SimpleNamespace(net_qty=0.332)
    fake_client.get_avg_entry_price.return_value = 968.0  # lagging history
    broker = object.__new__(BinanceMarginBroker)
    broker.symbol = "ZECUSDT"
    broker.exec_symbol = "ZECUSDT"
    broker.client = fake_client
    broker._fx_rate = lambda strict=False: 1.0  # type: ignore[method-assign]
    broker._from_exec_price = lambda px, fx: float(px)  # type: ignore[method-assign]
    broker._is_untradeable_dust = lambda net: False  # type: ignore[method-assign]
    broker._instrument_specs = lambda: (3, 2, 0.001, 0.001)  # type: ignore[method-assign]
    broker._tracked = {"side": "LONG", "qty": 0.332, "entry": 1042.9, "fill_ts": 1798826431223, "sl": 1015.0, "tp": 1095.0}
    pos = broker._position_obj()
    assert pos is not None
    assert pos.entry_price == pytest.approx(1042.9)
    fake_client.get_avg_entry_price.assert_not_called()


def test_limit_fill_uses_order_endpoint_instead_of_lagging_my_trades() -> None:
    from unittest.mock import MagicMock
    from src.execution.binance_broker import BinanceMarginBroker

    fake_client = MagicMock()
    fake_client.get_symbol_position.return_value = SimpleNamespace(net_qty=-0.154)
    fake_client.get_margin_order.return_value = {
        "orderId": 7498203457,
        "executedQty": "0.154",
        "cummulativeQuoteQty": "137.83",  # 137.83 / 0.154 = 895.0
        "price": "895.0",
        "updateTime": 1798877103000,
    }
    # Simulate margin_my_trades lagging and returning a stale 958.0 from a prior trade
    fake_client.get_avg_entry_price.return_value = 958.0
    fake_client.get_my_trades.return_value = []

    broker = object.__new__(BinanceMarginBroker)
    broker.symbol = "ZECUSDT"
    broker.exec_symbol = "ZECUSDT"
    broker.client = fake_client
    broker._fx_rate = lambda strict=False: 1.0  # type: ignore[method-assign]
    broker._from_exec_price = lambda px, fx: float(px)  # type: ignore[method-assign]
    broker._to_exec_price = lambda px, fx: float(px)  # type: ignore[method-assign]
    broker._is_untradeable_dust = lambda net: False  # type: ignore[method-assign]
    broker._instrument_specs = lambda: (3, 2, 0.001, 0.001)  # type: ignore[method-assign]
    broker._events = []
    broker._tracked = None
    broker._closed_dust_cap = 0.0
    broker._cancel_remainder = False
    broker._pending = {
        "side": "SHORT",
        "qty": 0.154,
        "order_type": "limit",
        "order_id": "7498203457",
        "ts": 1798876831000,
        "sl": 925.0,
        "tp": 835.0,
    }

    broker._poll()
    assert broker._tracked is not None
    assert broker._tracked["entry"] == pytest.approx(895.0)
    fill_evs = [e for e in broker._events if e.kind == "fill"]
    assert len(fill_evs) == 1 and fill_evs[0].price == pytest.approx(895.0)
    fake_client.get_avg_entry_price.assert_not_called()


def test_one_shot_step_d_retries_and_clamps_stale_exchange_qty(monkeypatch) -> None:
    from unittest.mock import MagicMock
    from src.execution.brokers import Position
    from src.execution.one_shot_manager import manage_open_one_shot

    monkeypatch.setattr("src.execution.one_shot_manager.time.sleep", lambda _s: None)
    broker = MagicMock()
    # Always returns stale pre-partial qty 0.2081 even after partial fill of 0.1456!
    broker.mark_price.return_value = 1495.0
    broker.get_position.return_value = Position("ETHUSDT", "SHORT", 0.2081, 1524.26, 1545.0, 1488.14)
    broker.cancel_all_symbol_orders.return_value = True
    broker.resolve_submitted_order = None
    broker.normalize_exec_price = None
    broker.place_partial_close_order.return_value = 0.1456
    broker.last_partial_order_id = "53177050942"
    broker.client = SimpleNamespace(_last_order_response={
        "executedQty": "0.1456", "cummulativeQuoteQty": "218.32222", "side": "BUY",
    })
    protected_positions: list[Position] = []
    exit_policy = SimpleNamespace(
        evaluate_one_shot=lambda *a, **kw: SimpleNamespace(
            triggered=True, can_split=True, partial_qty=0.1456,
            new_sl=1521.15, new_tp=1482.78, trigger_price=1503.52,
        ),
        protect=lambda _b, p: protected_positions.append(p) or True,
    )
    partial_records: list[dict] = []
    ledger = SimpleNamespace(
        open_state=lambda: {
            "execution_ref": "ex_eth_1",
            "submitted": {"side": "SHORT", "stop_loss": 1545.0, "take_profit": 1488.14},
            "filled": {"price": 1524.26, "qty": 0.2081},
            "partial_exit": None,
        },
        record_protected=lambda *a, **kw: None,
        record_partial_exit=lambda *a, **kw: partial_records.append(kw),
    )
    logs: list[str] = []
    runner = SimpleNamespace(
        symbol="ETHUSDT",
        mode="live",
        broker=broker,
        ledger=ledger,
        exit_policy=exit_policy,
        executor_cfg=SimpleNamespace(min_order_qty=0.001, precision_qty=4),
        _open={"execution_ref": "ex_eth_1", "intent": SimpleNamespace(stop_loss=1545.0, take_profit=1488.14)},
        _bar_ts=lambda b: int(b["timestamp"]),
        _log=lambda ev, **kw: logs.append(ev),
        _notify_one_shot=lambda *a, **kw: None,
    )
    manage_open_one_shot(runner, {"close": 1495.0, "low": 1494.0, "high": 1500.0, "timestamp": 1798898906970})

    # Must have retried Step D and HARD-CLAMPED the runner OCO qty to 0.2081 - 0.1456 = 0.0625!
    assert len(protected_positions) == 1
    assert protected_positions[0].qty == pytest.approx(0.0625)
    assert partial_records and partial_records[0]["remaining_qty"] == pytest.approx(0.0625)
    assert "one_shot_rem_qty_clamped" in logs
    assert broker.get_position.call_count >= 6


def test_binance_broker_side_flip_non_dust_closes_tracked_without_hiding_as_dust() -> None:
    from unittest.mock import MagicMock
    from src.execution.binance_broker import BinanceMarginBroker

    fake_client = MagicMock()
    # Exchange flipped from SHORT -0.0625 to LONG +0.1456 (>= min_order_qty 0.001)
    fake_client.get_symbol_position.return_value = SimpleNamespace(net_qty=0.1456)
    fake_client.get_my_trades.return_value = [
        {"id": 100, "orderId": 53177051951, "isBuyer": True, "qty": "0.2081", "price": "1482.79", "time": 1798904109000, "commission": "0.0", "commissionAsset": "USDT"},
    ]
    broker = object.__new__(BinanceMarginBroker)
    broker.symbol = "ETHUSDT"
    broker.exec_symbol = "ETHUSDT"
    broker.bar_ms = 900_000
    broker._last_price = 1482.79
    broker.client = fake_client
    broker._fx_rate = lambda strict=False: 1.0  # type: ignore[method-assign]
    broker._from_exec_price = lambda px, fx: float(px)  # type: ignore[method-assign]
    broker._to_exec_price = lambda px, fx: float(px)  # type: ignore[method-assign]
    broker._is_untradeable_dust = lambda net: abs(net) < 0.0001  # type: ignore[method-assign]
    broker._instrument_specs = lambda: (4, 2, 0.0001, 0.001)  # type: ignore[method-assign]
    broker._events = []
    broker._pending = None
    broker._closed_dust_cap = 0.0
    broker._cancel_remainder = False
    broker._tracked = {
        "side": "SHORT", "qty": 0.0625, "entry": 1524.26, "fill_ts": 1798877089000,
        "entry_last_trade_id": 50, "entry_fee_usdt": 0.2, "entry_order_id": "53171376403",
        "sl": 1521.15, "tp": 1482.78, "partial_done": True, "partial_ts": 1798898906970,
    }

    broker._poll()
    assert broker._tracked is None
    assert broker._closed_dust_cap == 0.0  # MUST NOT hide +0.1456 as dust!
    assert any(e.kind == "exit" for e in broker._events)




