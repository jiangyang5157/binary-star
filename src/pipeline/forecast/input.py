"""Build a point-in-time ForecastInputSnapshot from Step1 raw klines."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np

from src.pipeline.data import load_system_config
from src.store.history import load_derived, load_klines
from src.store import keys

from .contract import (
    FORECAST_INPUT_SCHEMA,
    ForecastInputSpec,
    PAST_DERIVED_FIELDS,
    ROLLING_TARGET_WINDOW_HOURS,
    TARGET_UNITS,
    data_hash,
    forecast_input_key,
    forecast_input_spec_hash,
)
from .targets import target_series
from .storage import forecast_input_path, write_immutable


@dataclass(frozen=True)
class ForecastInputArrays:
    target_values: np.ndarray
    past_only_covariates: Optional[np.ndarray]
    past_future_covariates: Optional[np.ndarray]
    horizon_steps: int
    context_bars: int


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat()


def _find_bar_index(bars: list[dict], ts_ms: int) -> Optional[int]:
    opens = [int(b.get("open_time", 0)) for b in bars]
    i = bisect_left(opens, int(ts_ms))
    if i < len(opens) and opens[i] == int(ts_ms):
        return i
    return None


def _snapshot_values(values: np.ndarray) -> list[list[float]]:
    return [[float(x) for x in row] for row in values]


def _kline_covariate(window: list[dict], field: str) -> Optional[np.ndarray]:
    if field == "log_range":
        high = np.asarray([float(b["high"]) for b in window], dtype=np.float64)
        low = np.asarray([float(b["low"]) for b in window], dtype=np.float64)
        if (high <= 0).any() or (low <= 0).any():
            return None
        out = np.log(high / low)
    elif field == "log1p_volume":
        volume = np.asarray([float(b["volume"]) for b in window], dtype=np.float64)
        if (volume < 0).any():
            return None
        out = np.log1p(volume)
    elif field == "taker_buy_share":
        volume = np.asarray([float(b["volume"]) for b in window], dtype=np.float64)
        taker = np.asarray([float(b["taker_buy_base"]) for b in window], dtype=np.float64)
        if (volume <= 0).any():
            return None
        out = taker / volume - 0.5
    else:
        raise ValueError(f"unknown kline covariate field: {field}")
    if not np.isfinite(out).all():
        return None
    return out.astype(np.float32)


def _derived_covariate(
    window_ts: np.ndarray, field: str, source_rows: list[dict], max_staleness_ms: int,
) -> Optional[np.ndarray]:
    kind = "funding_rate" if field == "funding_rate" else (
        "open_interest" if field == "log_open_interest" else "long_short_ratio"
    )
    value_key = field.replace("log_", "") if field.startswith("log_") else field
    if kind == "funding_rate":
        value_key = "funding_rate"
    pairs: list[tuple[int, float]] = []
    for r in source_rows or ():
        if not isinstance(r, dict) or r.get("ts") is None:
            continue
        raw_v = r.get(value_key)
        if raw_v is None:
            continue
        try:
            t_val = int(r["ts"])
            f_val = float(raw_v)
        except (TypeError, ValueError):
            continue
        if t_val > 0 and np.isfinite(f_val):
            pairs.append((t_val, f_val))
    if not pairs:
        return None
    pairs.sort(key=lambda x: x[0])
    dts = np.asarray([p[0] for p in pairs], dtype=np.int64)
    vals = np.asarray([p[1] for p in pairs], dtype=np.float64)
    idx = np.searchsorted(dts, window_ts, side="right") - 1
    if (idx < 0).any():
        return None
    ages = window_ts - dts[idx]
    if (ages > max_staleness_ms).any():
        return None
    x = vals[idx]
    if field.startswith("log_"):
        if (x <= 0).any():
            return None
        x = np.log(x)
    if not np.isfinite(x).all():
        return None
    return x.astype(np.float32)


def _calendar_covariate(timestamps: np.ndarray, field: str) -> np.ndarray:
    day = 86_400_000
    if field in ("hour_sin", "hour_cos"):
        phase = 2.0 * np.pi * (timestamps % day) / day
        out = np.sin(phase) if field == "hour_sin" else np.cos(phase)
    elif field in ("weekday_sin", "weekday_cos"):
        # 1970-01-01 was Thursday; convert Unix day to Monday=0.
        weekday = (timestamps // day + 3) % 7
        phase = 2.0 * np.pi * weekday / 7.0
        out = np.sin(phase) if field == "weekday_sin" else np.cos(phase)
    else:
        raise ValueError(f"unknown calendar covariate field: {field}")
    return out.astype(np.float32)


def forecast_input_arrays(snapshot: dict) -> ForecastInputArrays:
    targets = np.asarray([t["values"] for t in snapshot.get("targets") or []], dtype=np.float32)
    grid = snapshot.get("grid") or {}
    ctx = int(grid.get("context_bars") or 0)
    steps = int(grid.get("horizon_steps") or 0)
    if targets.ndim != 2 or targets.shape[1] != ctx or ctx <= 0 or steps <= 0:
        raise ValueError("forecast input snapshot has invalid target shape")
    past = snapshot.get("past_covariates") or []
    future = snapshot.get("past_future_covariates") or []
    past_arr = np.asarray([x["values"] for x in past], dtype=np.float32) if past else None
    future_arr = np.asarray([x["values"] for x in future], dtype=np.float32) if future else None
    if past_arr is not None and past_arr.shape != (len(past), ctx):
        raise ValueError("past covariate shape mismatch")
    if future_arr is not None and future_arr.shape != (len(future), ctx + steps):
        raise ValueError("past_future covariate shape mismatch")
    return ForecastInputArrays(targets, past_arr, future_arr, steps, ctx)


def build_forecast_input(
    spec: ForecastInputSpec,
    ts_ms: int,
    cfg: Optional[dict] = None,
    *,
    bars: Optional[list[dict]] = None,
    derived: Optional[dict[str, list[dict]]] = None,
    write: bool = True,
) -> Optional[dict]:
    """Build a snapshot whose last input bar is ``ts_ms`` (its open_time).

    Returns None when the requested bar or a complete contiguous window is not available.
    No value after the last input bar is read.
    """
    cfg = cfg or load_system_config()
    ts_ms = int(ts_ms)
    if bars is None:
        bars = load_klines(spec.target_symbol, spec.interval, cfg)
    idx = _find_bar_index(bars, ts_ms)
    if idx is None or idx + 1 < spec.context_bars:
        return None
    window = bars[idx - spec.context_bars + 1: idx + 1]
    opens = [int(b.get("open_time", 0)) for b in window]
    if any(opens[i] - opens[i - 1] != spec.step_ms for i in range(1, len(opens))):
        return None
    try:
        if spec.transform == "ln_close_v1":
            # Keep the original float32 path so existing ln_close snapshot keys stay stable.
            closes = np.asarray([float(b["close"]) for b in window], dtype=np.float32)
            if not np.isfinite(closes).all() or (closes <= 0).any():
                return None
            target = np.log(closes).astype(np.float32).reshape(1, spec.context_bars)
        else:
            roll_h = ROLLING_TARGET_WINDOW_HOURS.get(spec.transform, 0)
            warmup_bars = int(round(roll_h * 3_600_000 / spec.step_ms)) if roll_h else 0
            need_bars = spec.context_bars + warmup_bars
            if idx + 1 < need_bars:
                return None
            sub_bars = bars[idx - need_bars + 1: idx + 1]
            sub_opens = [int(b.get("open_time", 0)) for b in sub_bars]
            if any(sub_opens[i] - sub_opens[i - 1] != spec.step_ms for i in range(1, len(sub_opens))):
                return None
            sub_target = target_series(spec.transform, sub_bars, spec.step_ms)
            values = sub_target[-spec.context_bars:]
            if len(values) != spec.context_bars or not np.isfinite(values).all():
                return None
            target = np.asarray(values, dtype=np.float32).reshape(1, spec.context_bars)
    except (KeyError, TypeError, ValueError):
        return None
    window_ts = np.asarray(opens, dtype=np.int64)
    start_ms = ts_ms - (spec.context_bars - 1) * spec.step_ms
    cov_ts = start_ms + np.arange(spec.context_bars + spec.horizon_steps, dtype=np.int64) * spec.step_ms
    loaded_derived: dict[str, list[dict]] = {}
    past_payload = []
    future_payload = []
    for c in spec.past_covariates:
        if c["source"] == "kline":
            arr = _kline_covariate(window, c["field"])
        else:
            kind = PAST_DERIVED_FIELDS[c["field"]]
            if derived is not None and kind in derived:
                rows = derived[kind]
            else:
                if kind not in loaded_derived:
                    loaded_derived[kind] = load_derived(spec.target_symbol, kind, cfg)
                rows = loaded_derived[kind]
            arr = _derived_covariate(
                window_ts, c["field"], rows, int(c["max_staleness_ms"]),
            )
        if arr is None:
            return None
        item = {"name": c["name"], "source": c["source"], "field": c["field"],
                "values": [float(v) for v in arr]}
        if c["source"] == "derived":
            item["max_staleness_ms"] = int(c["max_staleness_ms"])
        past_payload.append(item)
    for c in spec.past_future_covariates:
        arr = _calendar_covariate(cov_ts, c["field"])
        future_payload.append({
            "name": c["name"], "source": "calendar", "field": c["field"],
            "values": [float(v) for v in arr],
        })
    hash_args: dict[str, Any] = {"target_values": target}
    if past_payload:
        hash_args["past_only_covariates"] = np.asarray([x["values"] for x in past_payload], dtype=np.float32)
    if future_payload:
        hash_args["past_future_covariates"] = np.asarray([x["values"] for x in future_payload], dtype=np.float32)
    input_hash = data_hash(**hash_args)
    spec_hash = forecast_input_spec_hash(spec)
    cutoff_ms = ts_ms + spec.step_ms
    key = forecast_input_key(spec_hash, ts_ms, cutoff_ms, input_hash)
    payload = {
        "schema": FORECAST_INPUT_SCHEMA,
        "key": key,
        "spec": {"id": spec.id, "hash": spec_hash},
        "ts_ms": ts_ms,
        "information_cutoff_ms": cutoff_ms,
        "execution_earliest_ms": cutoff_ms,
        "context_start_ms": ts_ms - (spec.context_bars - 1) * spec.step_ms,
        "forecast_start_ms": cutoff_ms,
        "grid": {
            "interval": spec.interval,
            "step_ms": spec.step_ms,
            "context_bars": spec.context_bars,
            "horizon_steps": spec.horizon_steps,
        },
        "targets": [{
            "name": spec.target_name,
            "symbol": spec.target_symbol,
            "field": spec.target_field,
            "transform": spec.transform,
            "unit": TARGET_UNITS[spec.transform],
            "values": _snapshot_values(target)[0],
            "anchor": float(target[0, -1]),
        }],
        "past_covariates": past_payload,
        "past_future_covariates": future_payload,
        "input_hash": input_hash,
        "created_at": keys.now_iso(),
    }
    if write:
        payload, _ = write_immutable(
            forecast_input_path(spec.id, ts_ms, key, cfg), payload,
        )
    return payload
