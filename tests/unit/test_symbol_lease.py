"""Real multi-process tests for `src.execution.symbol_lease` (Form A dual-process coordination)."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from src.execution import symbol_lease as SL

HOUR = 3_600_000
MACRO_4H = 4 * HOUR
TEST_KEY = "unit-test-symbol-lease-api-key-98765"


def _spawn_child(code: str, env_extra: dict[str, str] | None = None) -> subprocess.Popen:
    env = dict(os.environ)
    env["BINANCE_API_KEY"] = TEST_KEY
    if env_extra:
        env.update(env_extra)
    return subprocess.Popen(
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )


def test_same_profile_blocked_while_different_profiles_coexist(tmp_path: Path) -> None:
    lock_dir = str(tmp_path / "locks")
    child = _spawn_child(
        "import time; from pathlib import Path; from src.execution import symbol_lease as SL; "
        f"SL.register_peer('BTCUSDT', '1h_4h', {MACRO_4H}, 'data/live_1h_4h', lock_dir=Path({lock_dir!r})); "
        "print('READY', flush=True); time.sleep(20)"
    )
    try:
        assert child.stdout is not None
        assert child.stdout.readline().strip() == "READY"
        # Same profile ('1h_4h') in parent process must be blocked!
        with pytest.raises(RuntimeError, match="already running Real Live in another process"):
            SL.register_peer("BTCUSDT", "1h_4h", MACRO_4H, "data/live_1h_4h", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        # Different profile ('15m_1h') on same symbol must succeed cleanly!
        assert SL.register_peer("BTCUSDT", "15m_1h", HOUR, "data/live_15m_1h", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        peers = SL.active_peers("BTCUSDT", exclude_profile="15m_1h", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        assert len(peers) == 1
        assert peers[0]["profile"] == "1h_4h"
        assert peers[0]["macro_ms"] == MACRO_4H
    finally:
        SL.unregister_peer("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        child.terminate()
        child.wait(timeout=5)


def test_trade_lease_exclusivity_clean_release_and_kill9_unclean_breadcrumb(tmp_path: Path) -> None:
    lock_dir = str(tmp_path / "locks")
    # 1. Child acquires trade lease as 1h_4h
    child = _spawn_child(
        "import time; from pathlib import Path; from src.execution import symbol_lease as SL; "
        f"ok, _ = SL.acquire_trade_lease('BTCUSDT', '1h_4h', 'data/live_1h_4h', lock_dir=Path({lock_dir!r})); "
        "assert ok; print('CLAIMED', flush=True); time.sleep(20)"
    )
    try:
        assert child.stdout is not None
        assert child.stdout.readline().strip() == "CLAIMED"
        # Parent (15m_1h) sees held_by_other and cannot acquire
        insp = SL.inspect_trade_lease("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        assert insp["status"] == "held_by_other"
        assert insp["holder"]["profile"] == "1h_4h"
        ok, holder = SL.acquire_trade_lease("BTCUSDT", "15m_1h", "data/live_15m_1h", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        assert not ok and holder is not None and holder["profile"] == "1h_4h"

        # 2. Simulate hard crash (SIGKILL / kill -9) of lease holder while holding position!
        os.kill(child.pid, signal.SIGKILL)
        child.wait(timeout=5)

        # OS released flock, BUT breadcrumb persists -> sibling MUST see 'unclean_other' (Fail-Closed!)
        insp_after_crash = SL.inspect_trade_lease("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        assert insp_after_crash["status"] == "unclean_other"
        assert insp_after_crash["holder"]["profile"] == "1h_4h"

        # Same profile ('1h_4h') restarting recognizes its own breadcrumb as free to adopt/reconcile
        insp_self = SL.inspect_trade_lease("BTCUSDT", "1h_4h", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        assert insp_self["status"] == "free"

        # Clearing breadcrumb after flat verification restores free state for 15m_1h
        SL.clear_unclean_breadcrumb("BTCUSDT", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        assert SL.inspect_trade_lease("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=Path(lock_dir))["status"] == "free"
        ok2, _ = SL.acquire_trade_lease("BTCUSDT", "15m_1h", "data/live_15m_1h", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        assert ok2
        SL.release_trade_lease("BTCUSDT", "15m_1h", api_key=TEST_KEY, lock_dir=Path(lock_dir))
        assert SL.inspect_trade_lease("BTCUSDT", "1h_4h", api_key=TEST_KEY, lock_dir=Path(lock_dir))["status"] == "free"
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)


def test_htf_priority_barrier_claimed_passed_crash_and_single_process_fastpath(tmp_path: Path) -> None:
    lock_dir = Path(tmp_path / "locks")
    cutoff_4h = (int(time.time() * 1000) // MACRO_4H) * MACRO_4H  # fresh 4h boundary (never pruned by 24h TTL)
    cutoff_1h = cutoff_4h + HOUR   # NOT a 4h boundary

    # 0. Single-process fast path: 0ms wait when no peers registered
    t0 = time.monotonic()
    dec, who = SL.wait_for_higher_timeframe_peers(
        "BTCUSDT", "15m_1h", HOUR, cutoff_4h, timeout_seconds=5.0, api_key=TEST_KEY, lock_dir=lock_dir
    )
    assert dec == "proceed" and who is None and (time.monotonic() - t0) < 0.2

    # 1. Peer publishes 'claimed' after 0.25s -> lower TF immediately skips with 'claimed'
    c1 = _spawn_child(
        "import time; from pathlib import Path; from src.execution import symbol_lease as SL; "
        f"ld = Path({str(lock_dir)!r}); "
        f"SL.register_peer('BTCUSDT', '1h_4h', {MACRO_4H}, 'data/live_1h_4h', lock_dir=ld); "
        "print('READY', flush=True); time.sleep(0.25); "
        f"SL.publish_macro_barrier('BTCUSDT', '1h_4h', {cutoff_4h}, 'claimed', lock_dir=ld); "
        "time.sleep(5)"
    )
    try:
        assert c1.stdout is not None and c1.stdout.readline().strip() == "READY"
        # Non-4h boundary must proceed immediately without waiting!
        t_non4h = time.monotonic()
        d0, _ = SL.wait_for_higher_timeframe_peers(
            "BTCUSDT", "15m_1h", HOUR, cutoff_1h, timeout_seconds=5.0, poll_interval=0.05, api_key=TEST_KEY, lock_dir=lock_dir
        )
        assert d0 == "proceed" and (time.monotonic() - t_non4h) < 0.2

        # 4h boundary waits and observes 'claimed'
        waited: list[list[str]] = []
        d1, p1 = SL.wait_for_higher_timeframe_peers(
            "BTCUSDT", "15m_1h", HOUR, cutoff_4h, timeout_seconds=5.0, poll_interval=0.05,
            on_wait_start=lambda peers: waited.append(peers), api_key=TEST_KEY, lock_dir=lock_dir,
        )
        assert d1 == "claimed" and p1 == "1h_4h" and waited == [["1h_4h"]]
    finally:
        c1.terminate()
        c1.wait(timeout=5)

    # 2. Peer publishes 'passed' -> lower TF proceeds immediately
    cutoff_8h = cutoff_4h + MACRO_4H
    c2 = _spawn_child(
        "import time; from pathlib import Path; from src.execution import symbol_lease as SL; "
        f"ld = Path({str(lock_dir)!r}); "
        f"SL.register_peer('BTCUSDT', '1h_4h', {MACRO_4H}, 'data/live_1h_4h', lock_dir=ld); "
        "print('READY', flush=True); time.sleep(0.2); "
        f"SL.publish_macro_barrier('BTCUSDT', '1h_4h', {cutoff_8h}, 'passed', lock_dir=ld); "
        "time.sleep(5)"
    )
    try:
        assert c2.stdout is not None and c2.stdout.readline().strip() == "READY"
        d2, p2 = SL.wait_for_higher_timeframe_peers(
            "BTCUSDT", "15m_1h", HOUR, cutoff_8h, timeout_seconds=5.0, poll_interval=0.05, api_key=TEST_KEY, lock_dir=lock_dir
        )
        assert d2 == "proceed" and p2 == "1h_4h"
    finally:
        c2.terminate()
        c2.wait(timeout=5)

    # 3. Peer crashes mid-wait -> fail-open proceeds immediately
    cutoff_12h = cutoff_8h + MACRO_4H
    c3 = _spawn_child(
        "import os, signal, time; from pathlib import Path; from src.execution import symbol_lease as SL; "
        f"ld = Path({str(lock_dir)!r}); "
        f"SL.register_peer('BTCUSDT', '1h_4h', {MACRO_4H}, 'data/live_1h_4h', lock_dir=ld); "
        "print('READY', flush=True); time.sleep(0.25); os.kill(os.getpid(), signal.SIGKILL)"
    )
    try:
        assert c3.stdout is not None and c3.stdout.readline().strip() == "READY"
        t_c3 = time.monotonic()
        d3, _ = SL.wait_for_higher_timeframe_peers(
            "BTCUSDT", "15m_1h", HOUR, cutoff_12h, timeout_seconds=5.0, poll_interval=0.05, api_key=TEST_KEY, lock_dir=lock_dir
        )
        assert d3 == "proceed" and (time.monotonic() - t_c3) < 2.0
    finally:
        c3.wait(timeout=5)


def test_liveloop_respects_dynamic_lease_and_unclean_crash_fail_closed(tmp_path: Path) -> None:
    from unittest.mock import MagicMock
    from src.execution.brokers import Position
    from src.execution.live_loop import LiveLoop
    from src.pipeline.data import load_system_config

    lock_dir = tmp_path / "locks"
    cfg = {**load_system_config(), "data": {**load_system_config()["data"], "root": str(tmp_path / "live_15m")}}

    broker = MagicMock()
    broker.get_position.return_value = Position("BTCUSDT", "LONG", 0.01, 50000.0, 49000.0, 52000.0)
    broker.open_order_count.return_value = 1
    broker.get_open_order.return_value = None
    broker.account_equity_usdt.return_value = 1000.0
    broker.drain_events.return_value = []

    child = _spawn_child(
        "import time; from pathlib import Path; from src.execution import symbol_lease as SL; "
        f"ok, _ = SL.acquire_trade_lease('BTCUSDT', '1h_4h', 'data/live_1h_4h', lock_dir=Path({str(lock_dir)!r})); "
        "assert ok; print('CLAIMED', flush=True); time.sleep(20)"
    )
    try:
        assert child.stdout is not None and child.stdout.readline().strip() == "CLAIMED"
        coord = SL.SymbolLeaseCoordinator(
            "BTCUSDT", "15m_1h", HOUR, str(tmp_path / "live_15m"),
            enabled=True, api_key=TEST_KEY, lock_dir=lock_dir,
        )
        cycle_calls: list[int] = []
        loop = LiveLoop(
            "BTCUSDT", cfg=cfg, broker=broker,
            cycle_fn=lambda s, c, t: (cycle_calls.append(t) or {"ok": True}),
            min_decision_ts=1_700_000_000_000,
            lease_coordinator=coord,
        )
        loop.runner.on_bar = MagicMock()

        # 1. While 1h_4h holds live lease -> 15m_1h skips runner.on_bar, broker.get_position, and cycle_fn
        broker.get_position.reset_mock()
        loop.tick(now_ms=1_798_776_005_000)
        assert loop.runner.on_bar.call_count == 0
        assert broker.get_position.call_count == 0
        assert cycle_calls == []
        st = loop.status()
        assert st["position"] is None
        assert st["lease"]["status"] == "held_by_other"
        assert st["lease"]["holder"] == "1h_4h"

        # 2. Simulate kill -9 of 1h_4h while position is STILL open on exchange -> Fail-Closed!
        os.kill(child.pid, signal.SIGKILL)
        child.wait(timeout=5)
        loop.tick(now_ms=1_798_776_020_000)
        assert loop.runner.on_bar.call_count == 0
        assert cycle_calls == []
        st2 = loop.status()
        assert st2["lease"]["status"] == "unclean_other"
        assert "unclean_peer_exit:1h_4h" in st2["last_error"]

        # 3. Once exchange is verified completely flat -> stale breadcrumb clears and 15m_1h resumes!
        broker.get_position.return_value = None
        broker.open_order_count.return_value = 0
        loop.tick(now_ms=1_798_776_035_000)
        assert loop.runner.on_bar.call_count >= 1
        assert len(cycle_calls) == 1
        assert loop.status()["lease"]["status"] == "free"
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)


def test_dashboard_meta_parses_peer_dashboard_urls(monkeypatch) -> None:
    from fastapi.testclient import TestClient
    from src.dashboard.server import app

    c = TestClient(app)
    monkeypatch.delenv("PEER_DASHBOARD_URLS", raising=False)
    monkeypatch.setenv("TIMEFRAME_PROFILE", "15m_1h")
    assert c.get("/api/meta").json()["peers"] == []

    monkeypatch.setenv(
        "PEER_DASHBOARD_URLS",
        "15m_1h=http://127.0.0.1:8123, 1h_4h=http://127.0.0.1:8124/, bad=javascript:alert(1)",
    )
    peers = c.get("/api/meta").json()["peers"]
    assert peers == [{"profile": "1h_4h", "timeframe": "1h/4h", "url": "http://127.0.0.1:8124"}]
