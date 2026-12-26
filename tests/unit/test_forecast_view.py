"""Tests for the read-only ForecastView + dashboard forecast tool."""
from __future__ import annotations

import json
import math

import pytest
from fastapi import HTTPException

from src.dashboard.api.tools import forecast_chart as forecast_chart_endpoint
from src.dashboard.api.tools import forecast_view as forecast_tool_endpoint
from src.pipeline.forecast import (
    QUANTILE_LEVELS,
    forecast_key,
    forecast_model_hash,
    load_forecast_input_spec,
    load_forecast_model_profile,
)
from src.pipeline.forecast.chart import build_forecast_chart_snapshot
from src.pipeline.forecast.contract import forecast_input_spec_hash
from src.pipeline.forecast.storage import forecast_path
from src.pipeline.forecast.view import build_forecast_tool_view, latest_forecast_pair
from src.store.io import write_json
from src.store.paths import data_root_for, klines_path, observation_dir

TS = 1797966000000
SPEC_ID = "xaut_log_range24_1h_t1024_h24_v1"
MODEL_ID = "timesfm3_mlx_research"


def _fixture(tmp_path):
    cfg = {"data": {"root": str(tmp_path)}}
    spec = load_forecast_input_spec(SPEC_ID)
    profile = load_forecast_model_profile(MODEL_ID)
    input_key = "a1b2c3d4e5f60708"
    qrow = [-0.02, -0.015, -0.01, -0.005, 0.0, 0.005, 0.01, 0.02, 0.03]
    quantiles = [[list(qrow) for _ in range(spec.horizon_steps)]]
    fc_key = forecast_key(input_key, forecast_model_hash(profile))

    snap = {
        "schema": "forecast_input/v1", "key": input_key, "ts_ms": TS,
        "information_cutoff_ms": TS + 3_600_000,
        "spec": {"id": SPEC_ID, "hash": forecast_input_spec_hash(spec)},
        "grid": {"interval": "1h", "context_bars": spec.context_bars,
                 "horizon_steps": spec.horizon_steps, "step_ms": spec.step_ms},
    }
    write_json(data_root_for(cfg) / "forecast_input" / SPEC_ID / f"20261222T190000Z_{input_key}.json", snap)
    fc = {
        "schema": "forecast/v1", "key": fc_key, "input_key": input_key,
        "ts_ms": TS, "information_cutoff_ms": TS + 3_600_000,
        "input_spec": {"id": SPEC_ID, "hash": snap["spec"]["hash"]},
        "model_profile": {"id": MODEL_ID, "hash": forecast_model_hash(profile)},
        "horizon": {"steps": spec.horizon_steps, "step_ms": spec.step_ms},
        "quantile_levels": list(QUANTILE_LEVELS), "quantiles": quantiles,
    }
    write_json(forecast_path(MODEL_ID, TS, fc_key, cfg), fc)

    klines_path("XAUTUSDT", "1h", cfg).parent.mkdir(parents=True, exist_ok=True)
    klines_path("XAUTUSDT", "1h", cfg).write_text(
        json.dumps({"open_time": TS, "open": 3995.0, "high": 4010.0, "low": 3980.0,
                    "close": 4000.0, "volume": 100.0}) + "\n", encoding="utf-8")
    obs = {
        "ts": TS, "created_at": "2026-12-22T19:00:00Z",
        "context": {"last_price": 4000.0, "atr_micro": 2.0},
        "timeframes": {"micro": {"volatility": {"atr": {"percentile": 72.5}}}},
        "levels": {
            "nearest_support": {"center": 3900.0, "dist_atr": 1.2, "strength": 0.8,
                                "sources": ["swing"], "types": ["support"]},
            "nearest_resistance": {"center": 4100.0, "dist_atr": 1.6, "strength": 0.7,
                                   "sources": ["vah"], "types": ["resistance"]},
            "prior_day": {"vah": 4050.0, "val": 3950.0, "poc": 4000.0},
        },
        "liquidation_estimates": {
            "available": True, "estimated": True, "method": "synthetic_leverage_clusters_v1",
            "long_liquidation": [{"price": 3800.0, "intensity": 0.9, "distance_atr": 2.0, "distance_pct": -5.0}],
            "short_liquidation": [{"price": 4200.0, "intensity": 0.6, "distance_atr": 2.0, "distance_pct": 5.0}],
        },
    }
    write_json(observation_dir("XAUTUSDT", cfg) / "20261222T190000Z_obs.json", obs)
    return cfg, fc, qrow


def test_forecast_tool_view_reads_latest_stored_forecast_and_context(tmp_path):
    cfg, fc, qrow = _fixture(tmp_path)
    view = build_forecast_tool_view("XAUTUSDT", cfg)
    assert view["schema"] == "forecast_tool_view/v1"
    assert view["read_only"] is True
    # Only range_24h exists in this fixture, so the four-target view is not all current.
    assert view["freshness"]["is_latest"] is False
    assert view["freshness"]["latest_forecast_as_of_ms"] == TS
    assert view["freshness"]["forecast_information_cutoff_ms"] == TS + 3_600_000
    assert view["freshness"]["lag_hours"] == 0
    first = view["targets"][0]
    assert first["target_id"] == "range_24h"
    assert first["available"] is True
    assert first["display"]["q50"] == pytest.approx((math.exp(qrow[4]) - 1) * 100)
    assert first["quantiles"][-1]["level"] == 0.9
    assert first["provenance"]["forecast_key"] == fc["key"]
    assert first["research"]["verdict"] == "strong_baseline_passed"
    assert view["context"]["liquidation_estimates"]["available"] is True
    assert view["context"]["liquidation_estimates"]["short_liquidation"][0]["price"] == 4200.0
    # Read-only helper must not create another forecast/view artifact.
    before = sorted(p.name for p in (data_root_for(cfg) / "forecast").rglob("*.json"))
    build_forecast_tool_view("XAUTUSDT", cfg)
    after = sorted(p.name for p in (data_root_for(cfg) / "forecast").rglob("*.json"))
    assert before == after


def test_latest_forecast_pair_falls_back_when_latest_snapshot_has_no_forecast(tmp_path):
    cfg, _fc, _qrow = _fixture(tmp_path)
    # Newer snapshot, but no forecast artifact for its key.
    newer_ts = TS + 3_600_000
    snap_dir = data_root_for(cfg) / "forecast_input" / SPEC_ID
    write_json(snap_dir / f"20261222T200000Z_ffffffffffffffff.json",
               {"key": "ffffffffffffffff", "ts_ms": newer_ts})
    pair = latest_forecast_pair(SPEC_ID, cfg)
    assert pair is not None
    assert pair[0]["ts_ms"] == TS


def test_forecast_tool_rejects_symbol_without_capability_summary():
    with pytest.raises(HTTPException) as exc:
        forecast_tool_endpoint("DOGEUSDT")
    assert exc.value.status_code == 404


def test_forecast_chart_snapshot_is_aligned_and_read_only(tmp_path):
    cfg, _fc, _qrow = _fixture(tmp_path)
    rows = []
    for i in range(72):
        t = TS - (71 - i) * 3_600_000
        rows.append({"open_time": t, "open": 3990.0, "high": 4015.0, "low": 3985.0,
                     "close": 4000.0 + (i % 6), "volume": 100.0 + i})
    klines_path("XAUTUSDT", "1h", cfg).write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    chart = build_forecast_chart_snapshot("XAUTUSDT", cfg, bar_count=60)
    assert chart["schema"] == "forecast_chart_view/v1"
    assert chart["timeframe"] == "1h" and chart["read_only"] is True
    assert len(chart["bars"]) == 60
    assert chart["bars"][-1]["ts"] == TS
    f = chart["view"]["freshness"]
    assert chart["bars"][-1]["ts"] + 3_600_000 == f["forecast_information_cutoff_ms"]
    for t in chart["view"]["targets"]:
        if t["available"]:
            assert t["information_cutoff_ms"] == f["forecast_information_cutoff_ms"]
    assert len(chart["target_history"]["range_24h"]["values"]) == 60
    assert chart["target_history"]["range_24h"]["values"][-1] is not None
    assert {x["kind"] for x in chart["levels"]} == {
        "support", "resistance", "vah", "val", "poc"}
    assert chart["liquidation_estimates"]["available"] is True
    vp = chart["volume_profile"]["bins"]
    assert chart["volume_profile"]["method"] == "step2_volume_profile_engine"
    assert chart["volume_profile"]["window_bars"] == 60
    assert chart["volume_profile"]["resolution_bins"] == 300
    assert vp and abs(sum(b["share"] for b in vp) - 1.0) < 1e-4
    for kind in ("poc", "vah", "val"):
        assert next(x["price"] for x in chart["levels"] if x["kind"] == kind) == pytest.approx(
            chart["volume_profile"][kind])
    assert chart["view"]["symbol"] == "XAUTUSDT"
    # Chart rendering is a pure runtime projection.
    before = sorted(p.name for p in data_root_for(cfg).rglob("*.json"))
    build_forecast_chart_snapshot("XAUTUSDT", cfg, bar_count=60)
    assert before == sorted(p.name for p in data_root_for(cfg).rglob("*.json"))
    with pytest.raises(ValueError):
        build_forecast_chart_snapshot("XAUTUSDT", cfg, bar_count=10)


def test_forecast_chart_endpoint_validates_symbol_and_bars():
    with pytest.raises(HTTPException) as exc:
        forecast_chart_endpoint("DOGEUSDT", 168)
    assert exc.value.status_code == 404
    with pytest.raises(HTTPException) as exc:
        forecast_chart_endpoint("XAUTUSDT", 10)
    assert exc.value.status_code == 422


def test_dashboard_registers_forecast_tool_page_and_endpoint():
    from fastapi.testclient import TestClient
    from src.dashboard.server import app

    c = TestClient(app)
    page = c.get("/tools").text
    assert 'id="fv-symbol"' in page and 'id="fv-refresh"' in page
    assert 'id="fv-chart"' in page and "/static/forecast_chart.js" in page
    assert 'id="fv-load"' not in page
    assert c.get("/api/tools/forecast", params={"symbol": "DOGEUSDT"}).status_code == 404
    assert c.get("/api/tools/forecast/chart", params={"symbol": "DOGEUSDT"}).status_code == 404
    assert c.post("/api/tools/forecast/refresh", params={"symbol": "DOGEUSDT"}).status_code == 404


def test_step2f_audit_fixes_garch_flat_chart_warmup_gap_and_stderr_drain(tmp_path):
    import sys
    import numpy as np
    from src.pipeline.forecast.chart import _volume_profile
    from src.pipeline.forecast.input import build_forecast_input
    from src.pipeline.forecast.volatility_baselines import garch11_baseline
    from src.pipeline.forecast.warm_worker import WarmForecastWorker

    # 1. GARCH(1,1) multi-step variance mean-reverts to unconditional variance omega/(1-phi), not omega
    rng = np.random.default_rng(7)
    rets = rng.normal(0.0, 0.01, size=800)
    closes = 100.0 * np.exp(np.cumsum(rets))
    target = np.log(np.full(800, 0.01))
    res = garch11_baseline(target, closes, h=72, train_end_idx=600)
    # Center = 0.5*log(avg_var) must stay near log(0.01) ~ -4.6, NOT collapse toward 0.5*log(omega) ~ -6.5
    assert float(np.median(res.centers[600:])) > -5.3

    # 2. Flat-bar chart volume profile does not raise ZeroDivisionError
    flat_bars = [
        {"open_time": TS + i * 3_600_000, "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0, "volume": 50.0}
        for i in range(40)
    ]
    vp = _volume_profile(flat_bars, {})
    assert vp["bins"] == []

    # 3. Rolling target warmup gap is rejected by build_forecast_input
    spec = load_forecast_input_spec(SPEC_ID)
    step = spec.step_ms
    n = spec.context_bars + 24
    gapped = [
        {"open_time": TS + (i if i >= 5 else i - 2) * step, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 10.0}
        for i in range(n)
    ]
    assert build_forecast_input(spec, gapped[-1]["open_time"], {"data": {"root": str(tmp_path)}}, bars=gapped, write=False) is None

    # 4. WarmForecastWorker unbuffered IPC + stderr drain handles ping cleanly without hanging
    w = WarmForecastWorker(sys.executable, str(tmp_path), idle_timeout=30)
    try:
        resp = w.request({"cmd": "ping"}, timeout_seconds=15.0)
        assert resp.get("ok") is True and resp.get("status") == "pong"
    finally:
        w.close()
