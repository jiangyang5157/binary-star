"""Offline forecast-quality evaluation (never used by the forecast input path)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np

from src.pipeline.data import load_system_config
from src.store.history import load_klines
from src.store.io import read_json
from src.store.paths import data_root_for

from .contract import (
    ForecastInputSpec,
    QUANTILE_LEVELS,
    forecast_input_spec_hash,
    forecast_model_hash,
    load_forecast_model_profile,
)
from .storage import forecast_input_path

EVALUATION_SCHEMA = "forecast_evaluation/v1"
DEFAULT_HORIZON_HOURS = (1, 4, 24, 48, 72)


def _metrics(y: np.ndarray, pred: np.ndarray, levels: np.ndarray) -> dict:
    """Marginal quantile scores at one horizon.

    y: (n,), pred: (n, q), levels: (q,)
    """
    err = y[:, None] - pred
    pinball = np.maximum(levels[None, :] * err, (levels[None, :] - 1.0) * err)
    nonzero = y != 0
    return {
        "pinball": float(np.mean(pinball)),
        "coverage_80": float(np.mean((y >= pred[:, 0]) & (y <= pred[:, -1]))),
        "interval_width_log": float(np.mean(pred[:, -1] - pred[:, 0])),
        "median_abs_error": float(np.mean(np.abs(y - pred[:, 4]))),
        "direction_accuracy": (
            float(np.mean(np.sign(y[nonzero]) == np.sign(pred[nonzero, 4])))
            if nonzero.any() else None
        ),
    }


def _rolling_returns(logc: np.ndarray, end_idx: int, horizon: int, lookback: int) -> Optional[np.ndarray]:
    if end_idx < lookback + horizon:
        return None
    ends = logc[horizon:end_idx + 1] - logc[:end_idx + 1 - horizon]
    if len(ends) < lookback:
        return None
    return ends[-lookback:]


def _load_forecasts(profile_id: str, spec_id: str, cfg: dict) -> list[dict]:
    root = data_root_for(cfg) / "forecast" / profile_id
    if not root.is_dir():
        return []
    out: list[dict] = []
    for path in sorted(root.glob("*.json")):
        rec = read_json(path, default=None)
        if isinstance(rec, dict) and rec.get("schema") == "forecast/v1" \
                and (rec.get("input_spec") or {}).get("id") == spec_id:
            rec["_path"] = str(path)
            out.append(rec)
    out.sort(key=lambda r: int(r.get("ts_ms") or _ts_from_name(r.get("_path", ""))))
    return out


def _ts_from_name(name: str) -> int:
    from datetime import datetime, timezone
    stem = Path(name).stem.split("_", 1)[0]
    return int(datetime.strptime(stem, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp() * 1000)


def evaluate_forecasts(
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
    """Evaluate stored forecasts against realized bars.

    The baseline is a random-walk anchor plus rolling empirical quantiles of
    1024 past h-step log returns. No future data enters the baseline.
    """
    cfg = cfg or load_system_config()
    if horizons is None:
        horizons = tuple(
            int(h * 3600_000 // spec.step_ms)
            for h in DEFAULT_HORIZON_HOURS
            if h * 3600_000 % spec.step_ms == 0
            and 1 <= int(h * 3600_000 // spec.step_ms) <= spec.horizon_steps
        )
    bars = load_klines(spec.target_symbol, spec.interval, cfg)
    by_ts = {int(b["open_time"]): i for i, b in enumerate(bars)}
    logc = np.log(np.asarray([float(b["close"]) for b in bars], dtype=np.float64))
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
        # Older/partial artifacts may not have ts_ms; the input snapshot has the canonical value.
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
        if i is None or i + spec.horizon_steps >= len(bars):
            continue
        if int(bars[i + spec.horizon_steps]["open_time"]) != ts + spec.horizon_steps * spec.step_ms:
            continue
        q = np.asarray(fc["quantiles"], dtype=np.float64)
        if q.shape != (1, spec.horizon_steps, len(QUANTILE_LEVELS)):
            continue
        anchor = float(inp["targets"][0]["anchor"])
        actual = logc[i + 1:i + 1 + spec.horizon_steps] - anchor
        pred = q[0] - anchor
        base = np.full_like(pred, np.nan)
        for h in horizons:
            hist = _rolling_returns(logc, i, h, lookback)
            if hist is not None:
                # Predictions are log returns relative to the last known log close.
                base[h - 1] = np.quantile(hist, QUANTILE_LEVELS)
        rows.append((ts, actual, pred, base))
    if not rows:
        raise ValueError(f"no evaluable forecasts for {spec.id} / {profile_id}")

    horizons = tuple(h for h in horizons if 1 <= h <= spec.horizon_steps)
    levels = np.asarray(QUANTILE_LEVELS)
    per_forecast: dict[str, dict] = {}
    per_baseline: dict[str, dict] = {}
    for h in horizons:
        y = np.asarray([r[1][h - 1] for r in rows])
        pred = np.asarray([r[2][h - 1] for r in rows])
        base = np.asarray([r[3][h - 1] for r in rows])
        ok = np.isfinite(base).all(axis=1)
        if not ok.any():
            continue
        per_forecast[str(h)] = _metrics(y[ok], pred[ok], levels)
        per_baseline[str(h)] = _metrics(y[ok], base[ok], levels)
    if not per_forecast:
        raise ValueError("no horizons with enough baseline history")

    return {
        "schema": EVALUATION_SCHEMA,
        "input_spec": {"id": spec.id, "hash": forecast_input_spec_hash(spec)},
        "model_profile": {
            "id": profile_id,
            "hash": forecast_model_hash(load_forecast_model_profile(profile_id)),
        },
        "n_forecasts": len(rows),
        "range": {"first_ts_ms": rows[0][0], "last_ts_ms": rows[-1][0]},
        "sampling": {"stride_hours": stride_hours, "start_ms": start_ms, "end_ms": end_ms},
        "horizons": sorted(int(k) for k in per_forecast),
        "nominal_coverage": 0.8,
        "forecast": per_forecast,
        "baseline": {
            "name": "random_walk_rolling_empirical_1024",
            "lookback": lookback,
            **per_baseline,
        },
        "interpretation": "Marginal forecast quality only; not trading PnL or execution evidence.",
    }


def _forecast_ts(fc: dict) -> int:
    return int(fc.get("ts_ms") or _ts_from_name(fc["_path"]))
