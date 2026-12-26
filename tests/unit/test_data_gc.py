"""Unit tests for `scripts/data_gc.py` retention, orphan pruning, and safety invariants."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts import data_gc


def _ts_name(dt: datetime, suffix: str = "abcd1234") -> str:
    return f"{dt.strftime('%Y%m%dT%H%M%SZ')}_{suffix}.json"


def _write_dated(path: Path, payload: object, mtime: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    os.utime(path, (mtime, mtime))


def test_data_gc_dry_run_and_execute_respect_safety_guards(tmp_path: Path):
    now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    now_ts = now.timestamp()
    old_mtime = (now - timedelta(days=5)).timestamp()
    fresh_mtime = (now - timedelta(hours=2)).timestamp()

    active_spec = "btc_log_rv24_1h_t1024_h24_v1"
    orphan_spec = "btc_legacy_ablation_v0"

    # 1. Observations: 3 expired (>30d), 2 recent, 1 old-bar but recently modified (must be protected!)
    obs_dir = tmp_path / "BTCUSDT" / "observation"
    for i in range(3):
        _write_dated(obs_dir / _ts_name(now - timedelta(days=45 + i), f"old{i}"), {"i": i}, old_mtime)
    for i in range(2):
        _write_dated(obs_dir / _ts_name(now - timedelta(days=5 + i), f"new{i}"), {"i": i}, old_mtime)
    fresh_old_bar = obs_dir / _ts_name(now - timedelta(days=90), "freshwrite")
    _write_dated(fresh_old_bar, {"fresh": True}, fresh_mtime)

    # 2. Protected directories that GC must NEVER touch even if files are ancient
    protected_files = [
        tmp_path / "BTCUSDT" / "history" / "klines_15m.parquet",
        tmp_path / "BTCUSDT" / "execution" / "ledger.jsonl",
        tmp_path / "BTCUSDT" / "llm_strategy_run" / _ts_name(now - timedelta(days=120), "run1"),
        tmp_path / "BTCUSDT" / "execution_outcome_audit" / _ts_name(now - timedelta(days=120), "aud1"),
        tmp_path / "paper_live" / "BTCUSDT" / "execution" / "ledger.jsonl",
        tmp_path / "logs" / "app.jsonl",
    ]
    for pf in protected_files:
        _write_dated(pf, {"keep": True}, old_mtime)

    # 3. Forecast inputs: 1 active spec (1 old + 1 recent) and 1 orphan spec (2 recent files -> pruned!)
    _write_dated(tmp_path / "forecast_input" / active_spec / _ts_name(now - timedelta(days=50), "fiold"), {}, old_mtime)
    _write_dated(tmp_path / "forecast_input" / active_spec / _ts_name(now - timedelta(days=3), "finew"), {}, old_mtime)
    _write_dated(tmp_path / "forecast_input" / orphan_spec / _ts_name(now - timedelta(days=3), "fiorph1"), {}, old_mtime)
    _write_dated(tmp_path / "forecast_input" / orphan_spec / _ts_name(now - timedelta(days=2), "fiorph2"), {}, old_mtime)

    # 4. Forecasts: 1 active recent, 1 active expired, 1 orphan recent (must be pruned as orphan!)
    fc_dir = tmp_path / "forecast" / "timesfm3_mlx_research"
    _write_dated(fc_dir / _ts_name(now - timedelta(days=3), "fcactnew"), {"input_spec": {"id": active_spec}}, old_mtime)
    _write_dated(fc_dir / _ts_name(now - timedelta(days=50), "fcactold"), {"input_spec": {"id": active_spec}}, old_mtime)
    _write_dated(fc_dir / _ts_name(now - timedelta(days=4), "fcorph"), {"input_spec": {"id": orphan_spec}}, old_mtime)

    # Dry-run first: zero files removed
    dry = data_gc.run_data_gc(
        tmp_path,
        keep_days=30,
        min_keep_per_dir=1,
        min_mtime_hours=24,
        prune_orphan_specs=True,
        execute=False,
        active_specs={active_spec},
        now_ts=now_ts,
    )
    assert dry["mode"] == "dry_run"
    assert dry["categories"]["observation"]["delete_expired_files"] == 3
    assert dry["categories"]["observation"]["kept_files"] == 3  # 2 recent + 1 fresh mtime
    assert dry["categories"]["forecast_input"]["delete_expired_files"] == 1
    assert dry["categories"]["forecast_input"]["delete_orphan_files"] == 2
    assert dry["categories"]["forecast"]["delete_expired_files"] == 1
    assert dry["categories"]["forecast"]["delete_orphan_files"] == 1
    assert dry["totals"]["deleted_files"] == 0
    assert len(list(obs_dir.glob("*.json"))) == 6

    # Execute: removes only matched files and empty orphan dir; protected dirs untouched
    exe = data_gc.run_data_gc(
        tmp_path,
        keep_days=30,
        min_keep_per_dir=1,
        min_mtime_hours=24,
        prune_orphan_specs=True,
        execute=True,
        active_specs={active_spec},
        now_ts=now_ts,
    )
    assert exe["mode"] == "execute"
    assert exe["totals"]["deleted_files"] == 8
    assert exe["totals"]["removed_orphan_dirs"] == 1
    assert fresh_old_bar.exists()
    assert not (tmp_path / "forecast_input" / orphan_spec).exists()
    assert len(list(obs_dir.glob("*.json"))) == 3
    assert len(list(fc_dir.glob("*.json"))) == 1
    for pf in protected_files:
        assert pf.exists(), f"protected file was touched: {pf}"


def test_data_gc_min_keep_prevents_emptying_active_dir(tmp_path: Path):
    now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    old_mtime = (now - timedelta(days=5)).timestamp()
    obs_dir = tmp_path / "SOLUSDT" / "observation"
    for i in range(5):
        _write_dated(obs_dir / _ts_name(now - timedelta(days=40 + i), f"k{i}"), {"i": i}, old_mtime)

    res = data_gc.run_data_gc(
        tmp_path,
        keep_days=30,
        min_keep_per_dir=4,
        min_mtime_hours=24,
        execute=True,
        active_specs=set(),
        now_ts=now.timestamp(),
    )
    assert res["categories"]["observation"]["deleted_files"] == 1
    assert len(list(obs_dir.glob("*.json"))) == 4


def test_discover_active_forecast_specs_returns_all_configured_symbols():
    specs = data_gc.discover_active_forecast_specs()
    assert len(specs) >= 20
    for prefix in ("btc", "eth", "sol", "xaut", "zec"):
        assert f"{prefix}_log_rv24_1h_t1024_h24_v1" in specs
        assert f"{prefix}_log_range72_1h_t1024_h72_v1" in specs
