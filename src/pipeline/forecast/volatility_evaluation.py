"""Evaluate forecast distributions of future realized volatility / range."""
from __future__ import annotations

from bisect import bisect_left
from typing import Optional

import numpy as np

from src.pipeline.data import load_system_config
from src.store.history import load_klines
from src.store.io import read_json

from .contract import (
    ForecastInputSpec,
    QUANTILE_LEVELS,
    DISTRIBUTION_TARGET_TRANSFORMS,
    TARGET_UNITS,
    forecast_input_spec_hash,
    forecast_model_hash,
    load_forecast_model_profile,
)
from .evaluation import _load_forecasts, _metrics, _forecast_ts
from .storage import forecast_input_path
from .targets import target_series

VOLATILITY_EVALUATION_SCHEMA = "forecast_volatility_evaluation/v1"


def evaluate_volatility_forecasts(
    spec: ForecastInputSpec,
    profile_id: str,
    cfg: Optional[dict] = None,
    *,
    start_ms: Optional[int] = None,
    end_ms: Optional[int] = None,
    stride_hours: Optional[float] = None,
    horizons: Optional[tuple[int, ...]] = None,
    lookback: int = 1024,
) -> dict:
    """Compare stored forecasts with a persistence distribution baseline.

    Baseline at origin i: current target value + empirical quantiles of the
    previous ``lookback`` h-step changes in the same target series.
    """
    cfg = cfg or load_system_config()
    if spec.transform not in DISTRIBUTION_TARGET_TRANSFORMS:
        raise ValueError(f"not a distribution target: {spec.transform}")
    if horizons is None:
        horizons = (spec.horizon_steps,)
    bars = load_klines(spec.target_symbol, spec.interval, cfg)
    target = target_series(spec.transform, bars, spec.step_ms)
    by_ts = {int(b["open_time"]): i for i, b in enumerate(bars)}
    forecasts = _load_forecasts(profile_id, spec.id, cfg)
    if stride_hours is not None:
        if start_ms is None:
            raise ValueError("stride_hours filtering requires start_ms")
        stride_bars = int(round(float(stride_hours) * 3600_000 / spec.step_ms))
        if stride_bars < 1 or abs(stride_bars * spec.step_ms - float(stride_hours) * 3600_000) > 1:
            raise ValueError("stride_hours must align to the forecast grid")
        anchor_ms = ((int(start_ms) + spec.step_ms - 1) // spec.step_ms) * spec.step_ms
    rows = []
    for fc in forecasts:
        inp = read_json(
            forecast_input_path(spec.id, _forecast_ts(fc), fc["input_key"], cfg), default=None
        )
        if not isinstance(inp, dict):
            continue
        ts = int(inp["ts_ms"])
        if start_ms is not None and ts < int(start_ms):
            continue
        if end_ms is not None and ts > int(end_ms):
            continue
        if stride_hours is not None and (ts - anchor_ms) % (stride_bars * spec.step_ms):
            continue
        i = by_ts.get(ts)
        if i is None:
            continue
        q = np.asarray(fc["quantiles"], dtype=np.float64)
        if q.shape != (1, spec.horizon_steps, len(QUANTILE_LEVELS)):
            continue
        for h in horizons:
            if h < 1 or h > spec.horizon_steps or i + h >= len(bars) or not np.isfinite(target[i + h]):
                continue
            if int(bars[i + h]["open_time"]) != ts + h * spec.step_ms:
                continue
            hist = target[h:i + 1] - target[:i + 1 - h]
            if len(hist) < lookback or not np.isfinite(hist[-lookback:]).all():
                continue
            base_change = np.quantile(hist[-lookback:], QUANTILE_LEVELS)
            raw_levels = target[max(0, i - lookback + 1):i + 1]
            if len(raw_levels) < lookback or not np.isfinite(raw_levels).all():
                continue
            unconditional = np.quantile(raw_levels, QUANTILE_LEVELS)
            # Score changes from the current target level (translation invariant for
            # pinball/coverage, and keeps direction_accuracy meaningful for ln(RV)).
            anchor = float(target[i])
            rows.append((ts, h, float(target[i + h]) - anchor,
                         q[0, h - 1] - anchor, base_change, unconditional - anchor, i))
    if not rows:
        raise ValueError(f"no evaluable volatility forecasts for {spec.id} / {profile_id}")

    levels = np.asarray(QUANTILE_LEVELS)
    opens = [int(b["open_time"]) for b in bars]
    starts = [r[6] for r in rows]
    train_end_idx = (
        bisect_left(opens, int(start_ms)) if start_ms is not None else min(starts)
    )
    closes = np.asarray([float(b["close"]) for b in bars], dtype=float) \
        if spec.transform in ("ln_rv24_v1", "ln_rv72_v1") else None
    results = {}
    for h in sorted(set(r[1] for r in rows)):
        selected = [r for r in rows if r[1] == h]
        y = np.asarray([r[2] for r in selected], dtype=float)
        pred = np.asarray([r[3] for r in selected], dtype=float)
        base = np.asarray([r[4] for r in selected], dtype=float)
        uncond = np.asarray([r[5] for r in selected], dtype=float)
        f_metrics = _metrics(y, pred, levels)
        b_metrics = _metrics(y, base, levels)
        u_metrics = _metrics(y, uncond, levels)
        entry = {
            "forecast": f_metrics,
            "baseline_persistence": b_metrics,
            "baseline_unconditional": u_metrics,
            "pinball_improvement_pct": float((f_metrics["pinball"] / b_metrics["pinball"] - 1.0) * 100.0),
            "pinball_improvement_vs_unconditional_pct": float(
                (f_metrics["pinball"] / u_metrics["pinball"] - 1.0) * 100.0
            ),
            "n_forecasts": len(selected),
        }
        if closes is not None:
            from .volatility_baselines import ewma_baseline, garch11_baseline, har_baseline

            idx = np.asarray([r[6] for r in selected], dtype=int)
            anchors = np.asarray([target[i] for i in idx], dtype=float)
            for name, fn in (
                ("ewma", lambda: ewma_baseline(target, closes, h, train_end_idx)),
                ("garch11", lambda: garch11_baseline(target, closes, h, train_end_idx)),
                ("har", lambda: har_baseline(target, h, train_end_idx)),
            ):
                baseline = fn()
                q = baseline.quantiles[idx] - anchors[:, None]
                metrics = _metrics(y, q, levels)
                entry[f"baseline_{name}"] = metrics
                entry[f"pinball_improvement_vs_{name}_pct"] = float(
                    (f_metrics["pinball"] / metrics["pinball"] - 1.0) * 100.0
                )
                entry[f"metadata_{name}"] = baseline.metadata
        elif spec.transform.startswith(("ln_range", "up_excursion", "down_excursion")):
            from .volatility_baselines import ewma_level_baseline, har_baseline

            idx = np.asarray([r[6] for r in selected], dtype=int)
            anchors = np.asarray([target[i] for i in idx], dtype=float)
            for name, baseline in (
                ("ewma_level", ewma_level_baseline(target, h, train_end_idx)),
                ("har", har_baseline(target, h, train_end_idx)),
            ):
                q = baseline.quantiles[idx] - anchors[:, None]
                metrics = _metrics(y, q, levels)
                entry[f"baseline_{name}"] = metrics
                entry[f"pinball_improvement_vs_{name}_pct"] = float(
                    (f_metrics["pinball"] / metrics["pinball"] - 1.0) * 100.0
                )
                entry[f"metadata_{name}"] = baseline.metadata
        results[str(h)] = entry
    return {
        "schema": VOLATILITY_EVALUATION_SCHEMA,
        "input_spec": {"id": spec.id, "hash": forecast_input_spec_hash(spec)},
        "model_profile": {
            "id": profile_id,
            "hash": forecast_model_hash(load_forecast_model_profile(profile_id)),
        },
        "target": {"transform": spec.transform, "unit": TARGET_UNITS[spec.transform]},
        "range": {"first_ts_ms": rows[0][0], "last_ts_ms": rows[-1][0]},
        "sampling": {"stride_hours": stride_hours, "start_ms": start_ms, "end_ms": end_ms},
        "baseline_description": "persistence log-level + rolling empirical h-step changes (1024)",
        "unconditional_baseline_description": "empirical distribution of the previous 1024 target values",
        "lookback": lookback,
        "results": results,
        "interpretation": "Marginal volatility-target quality only; not trading PnL or execution evidence.",
    }
