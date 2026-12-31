"""Deterministic target-series construction shared by input and evaluation.

All rolling targets use only bars up to each target timestamp. The last value
of the returned series can be fed to a model; future values only appear when
an evaluator has the realized bars.
"""
from __future__ import annotations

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
    if transform not in (
        "ln_rv24_v1", "ln_rv72_v1", "ln_rv96_v1",
        "ln_range24_v1", "ln_range72_v1", "ln_range96_v1",
        "up_excursion24_v1", "up_excursion72_v1",
        "down_excursion24_v1", "down_excursion72_v1",
        "ln_volume24_v1", "ln_volume72_v1",
        "taker_buy_share24_v1", "taker_buy_share72_v1",
        "trend_efficiency24_v1", "trend_efficiency72_v1",
    ):
        raise ValueError(f"unsupported target transform: {transform}")
    window = int(round(ROLLING_TARGET_WINDOW_HOURS[transform] * 3_600_000 / step_ms))
    if window < 2 or n < window:
        return np.full(n, np.nan)
    if transform in ("ln_rv24_v1", "ln_rv72_v1", "ln_rv96_v1"):
        close = _col(bars, "close")
        if (close <= 0).any() or not np.isfinite(close).all():
            raise ValueError("close must be finite and positive")
        r = np.diff(np.log(close), prepend=np.log(close[0]))
        cs = np.concatenate(([0.0], np.cumsum(r[1:] ** 2)))
        out = np.full(n, np.nan)
        var = np.maximum((cs[window:] - cs[:n - window]) / window, 0.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[window:] = np.log(np.sqrt(var))
        return out
    if transform in ("ln_range24_v1", "ln_range72_v1", "ln_range96_v1"):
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
    # Excursion targets are anchored at the close *before* the future window:
    # at t+h, up_excursion is ln(max(high[t+1..t+h]) / close[t]), and
    # down_excursion is ln(min(low[t+1..t+h]) / close[t]).
    if transform in (
        "up_excursion24_v1", "up_excursion72_v1",
        "down_excursion24_v1", "down_excursion72_v1",
    ):
        close = _col(bars, "close")
        high = _col(bars, "high")
        low = _col(bars, "low")
        if (
            (close <= 0).any() or (high <= 0).any() or (low <= 0).any()
            or not (np.isfinite(close).all() and np.isfinite(high).all() and np.isfinite(low).all())
        ):
            raise ValueError("close/high/low must be finite and positive")
        anchors = close[:n - window]
        out = np.full(n, np.nan)
        if transform.startswith("up_excursion"):
            extremes = np.lib.stride_tricks.sliding_window_view(high[1:], window).max(axis=1)
        else:
            extremes = np.lib.stride_tricks.sliding_window_view(low[1:], window).min(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[window:] = np.log(extremes / anchors)
        return out
    volumes = _col(bars, "volume")
    if (volumes < 0).any() or not np.isfinite(volumes).all():
        raise ValueError("volume must be finite and nonnegative")
    if transform in ("ln_volume24_v1", "ln_volume72_v1"):
        sums = np.lib.stride_tricks.sliding_window_view(volumes, window).sum(axis=1)
        out = np.full(n, np.nan)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[window - 1:] = np.log(sums)
        return out
    if transform in ("taker_buy_share24_v1", "taker_buy_share72_v1"):
        buy = _col(bars, "taker_buy_base")
        if (buy < 0).any() or not np.isfinite(buy).all():
            raise ValueError("taker_buy_base must be finite and nonnegative")
        buy_sum = np.lib.stride_tricks.sliding_window_view(buy, window).sum(axis=1)
        vol_sum = np.lib.stride_tricks.sliding_window_view(volumes, window).sum(axis=1)
        out = np.full(n, np.nan)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[window - 1:] = buy_sum / vol_sum
        return out
    # trend_efficiency: absolute net move / total path length over the trailing window.
    if transform in ("trend_efficiency24_v1", "trend_efficiency72_v1"):
        close = _col(bars, "close")
        if (close <= 0).any() or not np.isfinite(close).all():
            raise ValueError("close must be finite and positive")
        denom = np.abs(np.diff(close))
        cs = np.concatenate(([0.0], np.cumsum(denom)))
        out = np.full(n, np.nan)
        tail = cs[window:] - cs[:n - window]
        with np.errstate(divide="ignore", invalid="ignore"):
            out[window:] = np.where(tail > 0.0, np.abs(close[window:] - close[:n - window]) / tail, np.nan)
        return out
    raise ValueError(f"unsupported target transform: {transform}")
