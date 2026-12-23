from dataclasses import replace
from datetime import datetime, timezone

import numpy as np
import pytest

from src.pipeline.forecast import (
    build_forecast_input,
    forecast_input_spec_hash,
    forecast_model_hash,
    load_forecast_input_spec,
    load_forecast_model_profile,
    run_forecast,
)
from src.pipeline.forecast.backends.fake import FakeBackend
from src.pipeline.forecast.contract import QUANTILE_LEVELS
from src.pipeline.forecast.evaluation import evaluate_forecasts
from src.pipeline.forecast.input import forecast_input_arrays
from src.pipeline.forecast.storage import forecast_input_path, forecast_path
from src.pipeline.forecast.targets import target_series
from src.pipeline.forecast.volatility_evaluation import evaluate_volatility_forecasts
from src.store.history import klines_path
from src.store.io import read_json, write_jsonl


def _bars(n=1100, interval_ms=3600000):
    start = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    return [
        {"open_time": start + i * interval_ms, "open": 100 + i, "high": 101 + i,
         "low": 99 + i, "close": 100 + i, "volume": 2.0, "taker_buy_base": 1.2}
        for i in range(n)
    ]


def _cfg(tmp_path):
    return {"data": {"root": str(tmp_path)}}


def test_forecast_configs_and_hashes():
    spec = load_forecast_input_spec("btc_log_close_1h_t1024_h72_v1")
    assert (spec.scope, spec.interval, spec.context_bars, spec.horizon_steps) == (
        ("BTCUSDT",), "1h", 1024, 72,
    )
    assert spec.step_ms == 3600000
    assert spec.normalized().get("model") is None
    changed = replace(spec, horizon_steps=48)
    assert forecast_input_spec_hash(spec) != forecast_input_spec_hash(changed)

    profile = load_forecast_model_profile("timesfm3_mlx_research")
    assert profile.quantile_levels == QUANTILE_LEVELS
    assert profile.usage_scope == "research_only"
    assert forecast_model_hash(profile) != forecast_model_hash(replace(profile, max_context=1024))
    spec15 = load_forecast_input_spec("btc_log_close_15m_t4096_h288_v1")
    assert (spec15.interval, spec15.context_bars, spec15.horizon_steps) == ("15m", 4096, 288)


def test_input_snapshot_uses_only_data_through_cutoff():
    spec = load_forecast_input_spec("btc_log_close_1h_t1024_h72_v1")
    bars = _bars()
    i = 1090
    ts = bars[i]["open_time"]
    s1 = build_forecast_input(spec, ts, _cfg("/nonexistent"), bars=bars[:i + 1], write=False)
    altered = [dict(b) for b in bars[:i + 2]]
    altered[-1]["close"] = 1.0
    s2 = build_forecast_input(spec, ts, _cfg("/nonexistent"), bars=altered, write=False)
    assert s1 is not None and s2 is not None
    assert s1["key"] == s2["key"]
    assert s1["targets"][0]["values"] == s2["targets"][0]["values"]
    assert s1["information_cutoff_ms"] == ts + spec.step_ms
    assert s1["forecast_start_ms"] == s1["information_cutoff_ms"]
    assert s1["context_start_ms"] == ts - (spec.context_bars - 1) * spec.step_ms
    assert len(s1["targets"][0]["values"]) == spec.context_bars
    assert s1["targets"][0]["anchor"] == pytest.approx(np.log(bars[i]["close"]), abs=1e-5)
    assert s1["schema"] == "forecast_input/v1"


def test_snapshot_rejects_incomplete_or_gapped_window():
    spec = load_forecast_input_spec("btc_log_close_1h_t1024_h72_v1")
    bars = _bars()
    assert build_forecast_input(spec, bars[10]["open_time"], _cfg("/nonexistent"),
                                bars=bars, write=False) is None
    gapped = bars[:1090] + bars[1091:]
    assert build_forecast_input(spec, bars[1090]["open_time"], _cfg("/nonexistent"),
                                bars=gapped, write=False) is None


def test_snapshot_storage_is_immutable_and_reusable(tmp_path):
    spec = load_forecast_input_spec("btc_log_close_1h_t1024_h72_v1")
    cfg = _cfg(tmp_path)
    bars = _bars()
    i = 1090
    write_jsonl(klines_path("BTCUSDT", "1h", cfg), bars[:i + 1])
    a = build_forecast_input(spec, bars[i]["open_time"], cfg)
    b = build_forecast_input(spec, bars[i]["open_time"], cfg)
    assert a == b
    path = forecast_input_path(spec.id, bars[i]["open_time"], a["key"], cfg)
    assert path.is_file()
    write_jsonl(klines_path("BTCUSDT", "1h", cfg), bars)
    c = build_forecast_input(spec, bars[i]["open_time"], cfg)
    assert c["key"] == a["key"] and c["targets"] == a["targets"]


class _BadBackend:
    def predict(self, arrays, horizon_steps):
        return np.zeros((1, horizon_steps, 8), dtype=np.float32)


def test_forecast_contract_versioning_and_validation(tmp_path):
    spec = load_forecast_input_spec("btc_log_close_1h_t1024_h72_v1")
    profile = load_forecast_model_profile("timesfm3_mlx_research")
    cfg = _cfg(tmp_path)
    bars = _bars()
    snap = build_forecast_input(spec, bars[1090]["open_time"], cfg, bars=bars, write=False)
    fc, _ = run_forecast(snap, profile, backend=FakeBackend(), cfg=cfg, write=False)
    assert fc["schema"] == "forecast/v1"
    assert np.asarray(fc["quantiles"]).shape == (1, 72, 9)
    q = np.asarray(fc["quantiles"])
    assert np.isfinite(q).all()
    assert (np.diff(q, axis=-1) >= 0).all()
    assert fc["quantile_levels"] == list(QUANTILE_LEVELS)
    other = replace(profile, weights_sha256="0" * 64)
    fc2, _ = run_forecast(snap, other, backend=FakeBackend(), cfg=cfg, write=False)
    assert fc["key"] != fc2["key"]
    with pytest.raises(ValueError, match="quantiles shape"):
        run_forecast(snap, profile, backend=_BadBackend(), cfg=cfg, write=False)


def test_forecast_artifact_write_and_reuse(tmp_path):
    spec = load_forecast_input_spec("btc_log_close_1h_t1024_h72_v1")
    profile = load_forecast_model_profile("timesfm3_mlx_research")
    cfg = _cfg(tmp_path)
    bars = _bars()
    ts = bars[1090]["open_time"]
    write_jsonl(klines_path("BTCUSDT", "1h", cfg), bars[:1091])
    snap = build_forecast_input(spec, ts, cfg)
    fc, status = run_forecast(snap, profile, backend=FakeBackend(), cfg=cfg)
    assert status == "built"
    path = forecast_path(profile.id, ts, fc["key"], cfg)
    assert path.is_file()
    fc2, status2 = run_forecast(snap, profile, backend=FakeBackend(), cfg=cfg)
    assert status2 == "reused" and fc2["created_at"] == fc["created_at"]


def test_forecast_evaluator_scores_stored_forecasts(tmp_path):
    spec = replace(load_forecast_input_spec("btc_log_close_1h_t1024_h72_v1"),
                   horizon_steps=1)
    profile = load_forecast_model_profile("timesfm3_mlx_research")
    cfg = _cfg(tmp_path)
    bars = _bars()
    ts = bars[1090]["open_time"]
    write_jsonl(klines_path("BTCUSDT", "1h", cfg), bars)
    snap = build_forecast_input(spec, ts, cfg)
    run_forecast(snap, profile, backend=FakeBackend(), cfg=cfg)
    report = evaluate_forecasts(spec, profile.id, cfg, horizons=(1,))
    assert report["schema"] == "forecast_evaluation/v1"
    assert report["n_forecasts"] == 1
    assert report["model_profile"]["id"] == profile.id
    assert "1" in report["forecast"] and "1" in report["baseline"]
    assert report["forecast"]["1"]["coverage_80"] in (0.0, 1.0)
    assert report["forecast"]["1"]["direction_accuracy"] in (0.0, 1.0)
    assert report["baseline"]["name"].startswith("random_walk")
    assert report["baseline"]["1"]["median_abs_error"] < 1.0


def test_covariate_specs_and_point_in_time_arrays():
    calendar = load_forecast_input_spec("btc_log_close_15m_t4096_h288_calendar_v1")
    assert len(calendar.past_covariates) == 0
    assert len(calendar.past_future_covariates) == 4
    full = load_forecast_input_spec(
        "btc_log_close_15m_t4096_h288_calendar_activity_positioning_v1"
    )
    assert len(full.past_covariates) == 6
    assert len(full.past_future_covariates) == 4
    bars = _bars(n=4500, interval_ms=900000)
    ts = bars[4400]["open_time"]
    hourly = [{"ts": b["open_time"], "open_interest": 1000.0 + i,
               "long_short_ratio": 1.5} for i, b in enumerate(bars) if i % 4 == 0]
    funding = [{"ts": b["open_time"], "funding_rate": 0.0001}
               for i, b in enumerate(bars) if i % 32 == 0]
    snap = build_forecast_input(
        full, ts, _cfg("/nonexistent"), bars=bars[:4401],
        derived={"open_interest": hourly, "long_short_ratio": hourly,
                 "funding_rate": funding}, write=False,
    )
    assert snap is not None
    arr = forecast_input_arrays(snap)
    assert arr.target_values.shape == (1, 4096)
    assert arr.past_only_covariates.shape == (6, 4096)
    assert arr.past_future_covariates.shape == (4, 4096 + 288)
    assert len(snap["past_covariates"]) == 6 and len(snap["past_future_covariates"]) == 4
    last_bar = bars[4400]
    assert snap["past_covariates"][0]["values"][-1] == pytest.approx(
        np.log(last_bar["high"] / last_bar["low"]), abs=1e-6,
    )
    assert snap["past_covariates"][0]["values"][-1] != 0
    # Future calendar values are known without looking at future prices.
    changed_future = [dict(b) for b in bars[:4401]]
    changed_future.append({"open_time": ts + 900000, "open": 1, "high": 9,
                           "low": 0.1, "close": 2, "volume": 1, "taker_buy_base": 0.5})
    snap2 = build_forecast_input(
        full, ts, _cfg("/nonexistent"), bars=changed_future,
        derived={"open_interest": hourly, "long_short_ratio": hourly,
                 "funding_rate": funding}, write=False,
    )
    assert snap2 is not None and snap2["key"] == snap["key"]
    assert snap2["past_future_covariates"] == snap["past_future_covariates"]


def test_invalid_covariate_config_is_rejected():
    from src.pipeline.forecast.contract import parse_forecast_input_spec

    raw = {
        "schema": 1, "id": "x", "scope": ["BTCUSDT"],
        "grid": {"interval": "15m", "context_bars": 32},
        "horizon": {"steps": 1},
        "targets": [{"name": "btc_log_close",
                     "source": {"symbol": "BTCUSDT", "field": "close", "interval": "15m"},
                     "transform": "ln_close_v1"}],
        "past_covariates": [{"name": "f", "source": "derived", "field": "funding_rate"}],
    }
    with pytest.raises(ValueError, match="max_staleness_ms"):
        parse_forecast_input_spec(raw)


def test_volatility_targets_match_manual_formulas_and_are_past_only():
    bars = _bars(n=160, interval_ms=3600000)
    closes = np.asarray([float(b["close"]) for b in bars])
    highs = np.asarray([float(b["high"]) for b in bars])
    lows = np.asarray([float(b["low"]) for b in bars])
    rv24 = target_series("ln_rv24_v1", bars, 3600000)
    rng24 = target_series("ln_range24_v1", bars, 3600000)
    vol24 = target_series("ln_volume24_v1", bars, 3600000)
    share24 = target_series("taker_buy_share24_v1", bars, 3600000)
    eff24 = target_series("trend_efficiency24_v1", bars, 3600000)
    up24 = target_series("up_excursion24_v1", bars, 3600000)
    down24 = target_series("down_excursion24_v1", bars, 3600000)
    assert np.isnan(rv24[:24]).all() and np.isfinite(rv24[24:]).all()
    assert np.isnan(rng24[:23]).all() and np.isfinite(rng24[23:]).all()
    i = 40
    returns_tail = np.diff(np.log(closes[:i + 1]))[-24:]
    assert rv24[i] == pytest.approx(np.log(np.sqrt(np.mean(returns_tail ** 2))), abs=1e-12)
    assert rng24[i] == pytest.approx(
        np.log(highs[i - 23:i + 1].max() / lows[i - 23:i + 1].min()), abs=1e-12,
    )
    assert vol24[i] == pytest.approx(np.log(24 * 2.0), abs=1e-12)
    assert share24[i] == pytest.approx(1.2 / 2.0, abs=1e-12)
    assert eff24[i] == pytest.approx(1.0, abs=1e-12)
    assert np.isnan(up24[:24]).all() and np.isfinite(up24[24:]).all()
    assert np.isnan(down24[:24]).all() and np.isfinite(down24[24:]).all()
    assert up24[i] == pytest.approx(np.log(highs[17:i + 1].max() / closes[16]), abs=1e-12)
    assert down24[i] == pytest.approx(np.log(lows[17:i + 1].min() / closes[16]), abs=1e-12)
    changed = [dict(b) for b in bars]
    changed[-1]["close"] = 999999.0
    assert target_series("ln_rv24_v1", changed, 3600000)[i] == rv24[i]


def test_volatility_snapshot_and_distribution_evaluator(tmp_path):
    spec = load_forecast_input_spec("btc_log_rv24_1h_t1024_h24_v1")
    profile = load_forecast_model_profile("timesfm3_mlx_research")
    cfg = _cfg(tmp_path)
    bars = _bars(n=1200)
    ts = bars[1100]["open_time"]
    write_jsonl(klines_path("BTCUSDT", "1h", cfg), bars)
    snap = build_forecast_input(spec, ts, cfg)
    assert snap is not None and snap["targets"][0]["unit"] == "ln_realized_vol_24h"
    assert snap["targets"][0]["transform"] == "ln_rv24_v1"
    run_forecast(snap, profile, backend=FakeBackend(), cfg=cfg)
    report = evaluate_volatility_forecasts(
        spec, profile.id, cfg, horizons=(24,), lookback=100,
    )
    assert report["schema"] == "forecast_volatility_evaluation/v1"
    assert report["target"]["transform"] == "ln_rv24_v1"
    assert report["results"]["24"]["n_forecasts"] == 1
    assert "pinball_improvement_pct" in report["results"]["24"]
    assert "baseline_har" in report["results"]["24"]
    assert "baseline_garch11" in report["results"]["24"]
    assert "baseline_ewma" in report["results"]["24"]
