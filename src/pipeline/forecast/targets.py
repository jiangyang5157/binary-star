"""Deterministic target-series construction shared by input and evaluation.

All rolling targets use only bars up to each target timestamp. The last value
of the returned series can be fed to a model; future values only appear when
an evaluator has the realized bars.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from .contract import ROLLING_TARGET_WINDOW_HOURS


def _col(bars: list[dict], key: str) -> np.ndarray:
    return np.asarray([float(b[key]) for b in bars], dtype=np.float64)


def target_series(transform: str, bars: list[dict], step_ms: int) -> np.ndarray:
    """Return target values aligned to ``bars``; leading warmup values are NaN."""
    n = len(bars)
    if n == 0:
        return np.asarray([], dtype=np.float64)
    if transform == "ln_close_v1":
        close = _col(bars, "close")
        if (close <= 0).any() or not np.isfinite(close).all():
            raise ValueError("close must be finite and positive")
        return np.log(close)
    if transform not in ("ln_rv24_v1", "ln_rv72_v1", "ln_range24_v1", "ln_range72_v1"):
        raise ValueError(f"unsupported target transform: {transform}")
    window = int(round(ROLLING_TARGET_WINDOW_HOURS[transform] * 3_600_000 / step_ms))
    if window < 2 or n < window:
        return np.full(n, np.nan)
    if transform in ("ln_rv24_v1", "ln_rv72_v1"):
        close = _col(bars, "close")
        if (close <= 0).any() or not np.isfinite(close).all():
            raise ValueError("close must be finite and positive")
        r = np.diff(np.log(close), prepend=np.log(close[0]))
        cs = np.concatenate(([0.0], np.cumsum(r[1:] ** 2)))
        out = np.full(n, np.nan)
        var = (cs[window:] - cs[:n - window]) / window
        with np.errstate(divide="ignore", invalid="ignore"):
            out[window:] = np.log(np.sqrt(var))
        return out
    high = _col(bars, "high")
    low = _col(bars, "low")
    if (high <= 0).any() or (low <= 0).any() or not np.isfinite(high).all() or not np.isfinite(low).all():
        raise ValueError("high/low must be finite and positive")
    highs = np.lib.stride_tricks.sliding_window_view(high, window).max(axis=1)
    lows = np.lib.stride_tricks.sliding_window_view(low, window).min(axis=1)
    out = np.full(n, np.nan)
    with np.errstate(divide="ignore", invalid="ignore"):
        out[window - 1:] = np.log(highs / lows)
    return out
