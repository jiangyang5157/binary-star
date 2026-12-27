"""Step 2: estimated liquidation clusters from klines, OI and taker flow.

This is a point-in-time adaptation of main's LiquidationEstimator. It is a
derived structural estimate, not observed liquidation events. OI/taker series
can be lower cadence than klines (currently 1h vs 15m), so values are joined
by timestamp: each bar uses the latest row known at or before its open time.
"""
from __future__ import annotations

import math
from bisect import bisect_right
from typing import Any, Iterable, Optional

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

METHOD = "synthetic_leverage_clusters_v1"

DEFAULTS = {
    "enabled": True,
    "lookback_bars": 192,
    "volume_moving_average_period": 21,
    "volume_surge_vs_ma_ratio": 1.5,
    "max_clusters_per_side": 2,
    "long_taker_threshold": 1.05,
    "short_taker_threshold": 0.95,
    "gaussian_sigma": 2.0,
    "grid_bins": 500,
    "grid_padding_atr": 5.0,
    "leverage_levels": [50.0, 25.0],
    "max_staleness_ms": 7_200_000,
}


def _get(row: Any, key: str, default: Any = None) -> Any:
    if isinstance(row, dict):
        return row.get(key, default)
    return getattr(row, key, default)


def _row_ts(row: Any) -> int:
    value = _get(row, "ts", _get(row, "timestamp", 0))
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _series(rows: Iterable[Any], value_key: str, ts_limit: int) -> list[tuple[int, float]]:
    by_ts: dict[int, float] = {}
    for row in rows or ():
        ts = _row_ts(row)
        try:
            value = float(_get(row, value_key))
        except (TypeError, ValueError):
            continue
        if ts and ts <= int(ts_limit) and math.isfinite(value):
            by_ts[ts] = value
    return sorted(by_ts.items())


def _align(series: list[tuple[int, float]], bar_times: list[int],
           max_staleness_ms: int) -> Optional[list[float]]:
    """as-of join: latest known value at/before each bar open; reject stale data."""
    times = [x[0] for x in series]
    values = [x[1] for x in series]
    out: list[float] = []
    for t in bar_times:
        i = bisect_right(times, t) - 1
        if i < 0 or t - times[i] > max_staleness_ms:
            return None
        out.append(values[i])
    return out


def _empty(ts: Any, reason: str) -> dict:
    return {
        "available": False,
        "estimated": True,
        "method": METHOD,
        "intensity_scale": "within_side_max_1",
        "reason": reason,
        "as_of_ts": int(ts) if ts is not None else None,
        "counts": {"long": 0, "short": 0},
        "long_liquidation": [],
        "short_liquidation": [],
    }


def _sma(data: np.ndarray, period: int) -> np.ndarray:
    out = np.full(len(data), np.nan, dtype=float)
    if period <= 0 or len(data) < period:
        return out
    sums = np.cumsum(np.insert(data.astype(float), 0, 0.0))
    out[period - 1:] = (sums[period:] - sums[:len(data) - period + 1]) / period
    return out


def _cluster(points: list[dict], *, atr: float, low: float, high: float,
             sigma: float, bins: int, padding_atr: float, max_clusters: int,
             current_price: float, side: str) -> list[dict]:
    """Preserve main's density/gaussian/peak method and add distance fields."""
    if not points:
        return []
    prices = [p["price"] for p in points]
    weights = [p["weight"] for p in points]
    grid_min = min(min(prices), low) - padding_atr * atr
    grid_max = max(max(prices), high) + padding_atr * atr
    grid = np.linspace(grid_min, grid_max, int(bins))
    density = np.zeros_like(grid)
    for price, weight in zip(prices, weights):
        density[int(np.abs(grid - price).argmin())] += weight
    smoothed = gaussian_filter1d(density, sigma=float(sigma))
    peaks, props = find_peaks(smoothed, height=0)
    heights = props.get("peak_heights", [])
    clusters = [
        {"price": float(grid[peaks[i]]), "intensity": float(heights[i])}
        for i in range(len(peaks))
    ]
    clusters.sort(key=lambda x: x["intensity"], reverse=True)
    clusters = clusters[:int(max_clusters)]
    if not clusters:
        return []
    top = clusters[0]["intensity"]
    for c in clusters:
        c["price"] = round(c["price"], 6)
        c["intensity"] = round(c["intensity"] / (top + 1e-9), 2)
        if side == "long":
            c["distance_atr"] = round((current_price - c["price"]) / atr, 4)
        else:
            c["distance_atr"] = round((c["price"] - current_price) / atr, 4)
        c["distance_pct"] = round((c["price"] / current_price - 1.0) * 100.0, 4)
    return clusters


def build_liquidation_estimates(
    klines: Optional[Iterable[Any]],
    derived: Optional[dict[str, Any]],
    ts: int,
    current_price: float,
    atr: float,
    cfg: Optional[dict],
) -> dict:
    """Return synthetic liquidation clusters for one Step2 decision point.

    The inputs are only observations available at ``ts``. No future bar or
    derived row is read. All assumptions/parameters live in the Observation
    config and therefore in its config hash/key.
    """
    c = {**DEFAULTS, **(cfg or {})}
    if not bool(c.get("enabled", True)):
        return _empty(ts, "disabled")
    if not klines:
        return _empty(ts, "missing_klines")
    try:
        current_price = float(current_price)
        atr = float(atr)
    except (TypeError, ValueError):
        return _empty(ts, "invalid_price_or_atr")
    if not (math.isfinite(current_price) and current_price > 0
            and math.isfinite(atr) and atr > 0):
        return _empty(ts, "invalid_price_or_atr")

    bars = list(klines)[-int(c["lookback_bars"]):]
    try:
        bar_times = [int(_get(b, "open_time")) for b in bars]
        closes = np.asarray([float(_get(b, "close")) for b in bars], dtype=float)
        highs = np.asarray([float(_get(b, "high")) for b in bars], dtype=float)
        lows = np.asarray([float(_get(b, "low")) for b in bars], dtype=float)
        volumes = np.asarray([float(_get(b, "volume")) for b in bars], dtype=float)
    except (TypeError, ValueError):
        return _empty(ts, "invalid_kline_values")
    if any(not np.isfinite(x).all() for x in (closes, highs, lows, volumes)):
        return _empty(ts, "invalid_kline_values")
    period = int(c["volume_moving_average_period"])
    if len(bars) < period:
        return _empty(ts, "insufficient_klines")
    if (highs <= 0).any() or (lows <= 0).any() or (closes <= 0).any() or (volumes < 0).any():
        return _empty(ts, "invalid_kline_values")

    derived = derived or {}
    oi = _series(derived.get("open_interest") or [], "open_interest", ts)
    taker = _series(derived.get("taker_long_short_ratio") or [], "long_short_ratio", ts)
    if not oi:
        return _empty(ts, "missing_open_interest")
    if not taker:
        return _empty(ts, "missing_taker_long_short_ratio")
    stale = int(c["max_staleness_ms"])
    oi_values = _align(oi, bar_times, stale)
    taker_values = _align(taker, bar_times, stale)
    if oi_values is None:
        return _empty(ts, "stale_open_interest")
    if taker_values is None:
        return _empty(ts, "stale_taker_long_short_ratio")

    oi_arr = np.asarray(oi_values, dtype=float)
    taker_arr = np.asarray(taker_values, dtype=float)
    if (oi_arr <= 0).any() or (taker_arr < 0).any():
        return _empty(ts, "invalid_derived_values")
    vol_ma = _sma(volumes, period)
    # Carry forward positive OI expansion across sub-bars within the same OI bucket
    # (hourly OI joined onto 15m bars would otherwise zero out :15/:30/:45 bars).
    oi_deltas = np.diff(oi_arr, prepend=oi_arr[0])
    eff_oi_delta = np.zeros_like(oi_deltas)
    last_nonzero = 0.0
    for i in range(len(oi_deltas)):
        if oi_deltas[i] != 0.0:
            last_nonzero = float(oi_deltas[i])
        eff_oi_delta[i] = last_nonzero

    # Suffix extrema: stops already swept by subsequent bars [i+1:] are no longer resting liquidity
    n_bars = len(bars)
    suffix_min_low = np.full(n_bars, np.inf, dtype=float)
    suffix_max_high = np.full(n_bars, -np.inf, dtype=float)
    for i in range(n_bars - 2, -1, -1):
        suffix_min_low[i] = min(float(lows[i + 1]), suffix_min_low[i + 1])
        suffix_max_high[i] = max(float(highs[i + 1]), suffix_max_high[i + 1])

    surge = float(c["volume_surge_vs_ma_ratio"])
    long_th = float(c["long_taker_threshold"])
    short_th = float(c["short_taker_threshold"])
    projections = [1.0 / float(x) for x in c["leverage_levels"]]

    active_above: list[dict] = []
    active_below: list[dict] = []
    for i in range(n_bars):
        if not (volumes[i] > vol_ma[i] * surge and eff_oi_delta[i] > 0):
            continue
        entry = float(closes[i])
        weight = float(eff_oi_delta[i])
        ratio = float(taker_arr[i])
        if ratio > long_th:
            for proj in projections:
                stop = entry * (1.0 - proj)
                if stop < current_price and stop < suffix_min_low[i]:
                    active_below.append({"price": stop, "weight": weight})
        elif ratio < short_th:
            for proj in projections:
                stop = entry * (1.0 + proj)
                if stop > current_price and stop > suffix_max_high[i]:
                    active_above.append({"price": stop, "weight": weight})

    long_points = [p for p in (active_above + active_below) if p["price"] < current_price]
    short_points = [p for p in (active_above + active_below) if p["price"] >= current_price]
    lows_min = float(lows.min())
    highs_max = float(highs.max())
    long_clusters = _cluster(
        long_points, atr=atr, low=lows_min, high=highs_max,
        sigma=float(c["gaussian_sigma"]), bins=int(c["grid_bins"]),
        padding_atr=float(c["grid_padding_atr"]),
        max_clusters=int(c["max_clusters_per_side"]),
        current_price=current_price, side="long",
    )
    short_clusters = _cluster(
        short_points, atr=atr, low=lows_min, high=highs_max,
        sigma=float(c["gaussian_sigma"]), bins=int(c["grid_bins"]),
        padding_atr=float(c["grid_padding_atr"]),
        max_clusters=int(c["max_clusters_per_side"]),
        current_price=current_price, side="short",
    )
    return {
        "available": True,
        "estimated": True,
        "method": METHOD,
        "intensity_scale": "within_side_max_1",
        "reason": None,
        "as_of_ts": int(ts),
        "lookback_bars": len(bars),
        "price": round(current_price, 6),
        "atr": round(atr, 6),
        "counts": {"long": len(long_clusters), "short": len(short_clusters)},
        "long_liquidation": long_clusters,
        "short_liquidation": short_clusters,
    }
