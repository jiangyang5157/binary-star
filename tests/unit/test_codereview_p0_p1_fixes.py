"""Regression tests for Code Review P0/P1 fixes across multi-timeframe, live safety, and Dashboard."""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from src.dashboard.server import app
from src.evolution.telemetry import config_fingerprint
from src.execution.brokers import Position
from src.execution.exit_policies import OneShotExitConfig, OneShotPartialBePolicy
from src.execution.live_loop import LiveLoop, latest_closed_grid_ts, next_unclosed_grid_ts
from src.execution.live_registry import (
    _acquire_account_symbol_lock,
    _release_account_symbol_lock,
    account_symbol_locked_by_other_process,
)
from src.execution.paper_broker import PaperBroker
from src.execution.paper_replay import paper_replay_root
from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config


def test_1h_4h_latest_closed_grid_ts_hits_every_4h_macro_boundary() -> None:
    cfg = load_system_config()
    cfg_4h = {**cfg, "data": {**cfg["data"], "profile": "1h_4h"}}
    hour = 3_600_000
    macro = 4 * hour
    day0 = 1_798_761_600_000  # 2027-01-01T00:00:00Z (multiple of 4h)

    # Just after 04:00:05Z -> latest closed 4h-aligned micro bar open_time must be 03:00Z (cutoff 04:00Z)
    ts = latest_closed_grid_ts(day0 + 4 * hour + 5_000, cfg_4h)
    assert ts == day0 + 3 * hour
    assert (ts + hour) % macro == 0

    # Restarting mid-candle at 03:15:00Z -> next_unclosed_grid_ts is 03:00Z (fires at upcoming 04:00Z close)
    min_ts = next_unclosed_grid_ts(day0 + 3 * hour + 900_000, cfg_4h)
    assert min_ts == day0 + 3 * hour
    assert latest_closed_grid_ts(day0 + 3 * hour + 900_000, cfg_4h) < min_ts
    assert latest_closed_grid_ts(day0 + 4 * hour + 1_000, cfg_4h) == min_ts

    # Sanity: 15m_1h unchanged
    cfg_15m = {**cfg, "data": {**cfg["data"], "profile": "15m_1h"}}
    assert latest_closed_grid_ts(day0 + 4 * hour + 5_000, cfg_15m) == day0 + 4 * hour - 900_000


def test_cross_process_account_symbol_lock_blocks_same_symbol(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BINANCE_API_KEY", "unit-test-cross-proc-key-12345")
    cfg = {**load_system_config(), "data": {"root": str(tmp_path)}}
    holder = subprocess.Popen(
        [
            sys.executable, "-c",
            (
                "import sys, time; "
                "from src.execution.live_registry import _acquire_account_symbol_lock; "
                f"_acquire_account_symbol_lock('BTCUSDT', {{'data': {{'root': {str(tmp_path)!r}}}}}); "
                "print('LOCKED', flush=True); "
                "time.sleep(15)"
            ),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        line = holder.stdout.readline().strip()
        assert line == "LOCKED", f"child failed: {holder.stderr.read()}"
        owner = account_symbol_locked_by_other_process("BTCUSDT")
        assert owner is not None and "BTCUSDT" in owner
        with pytest.raises(RuntimeError, match="already running Real Live in another process"):
            _acquire_account_symbol_lock("BTCUSDT", cfg)
        # Disjoint symbol on same Binance account must still acquire cleanly
        _acquire_account_symbol_lock("XAUTUSDT", cfg)
        _release_account_symbol_lock("XAUTUSDT")
    finally:
        holder.terminate()
        holder.wait(timeout=5)


def test_async_cycle_notifies_order_intent_after_equity_refresh(tmp_path: Path, monkeypatch) -> None:
    cfg = {**load_system_config(), "data": {**load_system_config()["data"], "root": str(tmp_path)}}
    broker = MagicMock()
    broker.get_position.return_value = None
    broker.get_open_order.return_value = None
    broker.account_equity_usdt.return_value = 1000.0
    broker.drain_events.return_value = []
    broker.latest_price.return_value = 100.0

    decision = MagicMock()
    decision.ts = 1_798_761_600_000
    decision.action = "enter"
    decision.decision_ref = "llm:BTCUSDT:async_test_1"
    decision.release = "llm_live_loop"
    decision.reason_codes = ()
    decision.checks = ()
    decision.rationale = "breakout"
    decision.intent = MagicMock(side="LONG", risk_pct=1.0)

    source = MagicMock()
    source.latest.return_value = decision

    loop = LiveLoop(
        "BTCUSDT",
        cfg=cfg,
        broker=broker,
        cycle_fn=lambda s, c, t: {"ok": True},
        decision_source=source,
        min_decision_ts=decision.ts,
        async_cycle=True,
    )
    notified: list[str] = []
    loop._notify_order_intent = lambda v: notified.append(v.decision_ref)  # type: ignore[method-assign]
    loop.runner.on_bar = MagicMock()
    # Simulate an async cycle that just finished
    loop._cycle_pending_result = {"ok": True, "ts": decision.ts}
    loop._cycle_pending_trace = {"state": "ok"}

    loop.tick(now_ms=decision.ts + 900_000)
    assert notified == ["llm:BTCUSDT:async_test_1"]


def test_one_shot_skipped_when_orig_tp_at_or_closer_than_trigger_r() -> None:
    os_cfg = OneShotExitConfig(enabled=True, trigger_r=1.5, partial_frac=0.5, be_offset_r=0.15, min_runner_tp_r=2.0)
    pol = OneShotPartialBePolicy(one_shot_cfg=os_cfg)
    # RR = 1.3 (< trigger_r 1.5): orig_tp=113 < trigger_price=115
    pos = Position(symbol="BTCUSDT", side="LONG", qty=1.0, entry_price=100.0, stop_loss=90.0, take_profit=113.0)
    # PaperBroker must fill 100% at orig_tp=113 instead of triggering One-Shot at 1.5R and extending TP to 2.0R=120
    pb = PaperBroker("BTCUSDT", pol, taker_fee_rate=0.0)
    pb.track_existing(pos, 1000, sl=90.0, tp=113.0, orig_entry=100.0, orig_sl=90.0, orig_tp=113.0)
    pb.on_bar({"open_time": 2000, "open": 102.0, "high": 122.0, "low": 101.0, "close": 121.0})
    evs = pb.drain_events()
    assert len(evs) == 1
    assert evs[0].reason == "tp"
    assert evs[0].price == pytest.approx(113.0)


def test_config_fingerprint_distinguishes_profiles() -> None:
    fp_15m = config_fingerprint(profile_id="15m_1h")
    fp_4h = config_fingerprint(profile_id="1h_4h")
    assert fp_15m["gen_id"] != fp_4h["gen_id"]
    assert fp_15m["profile"] == "15m_1h"
    assert fp_4h["profile"] == "1h_4h"


def test_default_data_root_avoids_obsolete_backtest() -> None:
    assert _profile.default_data_root("15m_1h") == "data/live_15m_1h"
    assert _profile.default_data_root("1h_4h") == "data/live_1h_4h"


def test_token_auth_middleware_non_ascii_returns_401_not_500(monkeypatch) -> None:
    monkeypatch.setenv("DASHBOARD_TOKEN", "secret-token")
    c = TestClient(app)
    raw = base64.b64encode("user:héllo-非ASCII".encode("utf-8")).decode("ascii")
    r = c.get("/api/meta", headers={"Authorization": f"Basic {raw}"})
    assert r.status_code == 401


def test_paper_replay_isolated_root_and_blocked_when_live_active(tmp_path: Path, monkeypatch) -> None:
    cfg = {**load_system_config(), "data": {"root": str(tmp_path)}}
    assert paper_replay_root(cfg) == tmp_path / "paper_replay"

    from src.dashboard.api import live_routes
    monkeypatch.setattr(live_routes, "live_status", lambda: {"BTCUSDT": {"running": True}})
    monkeypatch.setattr(live_routes, "paper_status", lambda: {})
    c = TestClient(app)
    r = c.post("/api/paper/replay?symbol=BTCUSDT")
    assert r.status_code == 409


def test_analytics_1h_4h_forecast_freshness_and_posture(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TIMEFRAME_PROFILE", "1h_4h")
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    from src.pipeline.forecast.contract import standard_forecast_spec_ids
    from src.pipeline.forecast.view import view_targets_for_cfg

    cfg = load_system_config()
    for sp in standard_forecast_spec_ids("BTCUSDT", target_ids=view_targets_for_cfg(cfg)).values():
        d = tmp_path / "forecast_input" / sp
        d.mkdir(parents=True, exist_ok=True)
        (d / "20270101T000000Z.json").write_text("{}", encoding="utf-8")

    c = TestClient(app)
    data = c.get("/api/data").json()
    assert data["runtime"]["llm"]["decision_posture"] == "strict"
    assert data["symbols"]["BTCUSDT"]["forecast"]["targets_ready"] == 4
    assert data["symbols"]["BTCUSDT"]["forecast"]["targets_total"] == 4


def test_logs_api_includes_paper_status_and_filters_window(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    log_file = tmp_path / "logs" / "app.jsonl"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    now_dt = datetime.now(timezone.utc)
    old_ts = (now_dt - timedelta(hours=5)).isoformat()
    new_ts = (now_dt - timedelta(minutes=2)).isoformat()
    log_file.write_text(
        json.dumps({"ts": old_ts, "level": "info", "component": "live", "event": "old_ev"}) + "\n"
        + json.dumps({"ts": new_ts, "level": "info", "component": "live", "event": "new_ev"}) + "\n",
        encoding="utf-8",
    )
    from src.execution import live_loop
    monkeypatch.setattr(live_loop, "live_status", lambda: {})
    monkeypatch.setattr(live_loop, "paper_status", lambda: {"XAUTUSDT": {"running": True, "stopping": False}})

    c = TestClient(app)
    r = c.get("/api/logs?window=60&limit=50").json()
    assert r["live"]["running"] == ["XAUTUSDT"]
    events = [x.get("event") for x in r["logs"]]
    assert "new_ev" in events and "old_ev" not in events
