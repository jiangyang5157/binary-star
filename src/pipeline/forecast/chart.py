"""Runtime-only chart snapshot for the dashboard forecast viewer.

The chart is a read-only projection of data that already exists in the
canonical stores: 1h bars, the latest Step2 context, and the latest stored
ForecastView. It does not create forecasts, write artifacts, or feed anything
back into the model.
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np
from src.analyzer.volume_profile import VolumeProfileAnalyzer

from src.pipeline.data import load_system_config
from src.store.io import read_jsonl_tail_before
from src.store.paths import klines_path

from src.pipeline.observation.config import load_observation_config
from src.pipeline.observation.vp import _df as _vp_df
from src.pipeline.observation.vp import vp_cfg_from

from .contract import load_forecast_input_spec
from .targets import target_series
from .view import build_forecast_tool_view

CHART_BARS = 168
MIN_BARS = 40
MAX_BARS = 400
VP_DISPLAY_BINS = 60


def _finite(v) -> Optional[float]:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _display_values(values: np.ndarray, target_id: str) -> list:
    is_range = target_id.startswith("range_")
    out: list[Optional[float]] = []
    for raw in values:
        v = _finite(raw)
        if v is None:
            out.append(None)
        elif is_range:
            out.append(round((math.exp(v) - 1.0) * 100.0, 4))
        else:
            out.append(round(math.exp(v) * 100.0, 4))
    return out


def _volume_profile(bars: list[dict], cfg: dict) -> dict:
    """Run the actual Step2 VP engine over the bars visible in the chart.

    This is deliberately not the stored Observation's prior-day/macro VP:
    the window is exactly the 168 visible 1h bars, so the POC/VAH/VAL lines
    and the histogram are on the same definition.
    """
    if len(bars) < 20:
        return {"method": "step2_volume_profile_engine", "window_bars": len(bars), "bins": []}
    vpcfg = vp_cfg_from(load_observation_config())
    df = _vp_df(bars)
    profile = VolumeProfileAnalyzer(config=vpcfg).engine.compute_profile(df)
    if not profile or not profile.get("profile_data"):
        return {"method": "step2_volume_profile_engine", "window_bars": len(bars), "bins": []}
    lo, hi = float(df["low"].min()), float(df["high"].max())
    n = int(vpcfg.resolution_bins)
    if hi <= lo or n <= 0:
        return {"method": "step2_volume_profile_engine", "window_bars": len(bars), "bins": []}
    width = (hi - lo) / n
    totals = np.zeros(n, dtype=float)
    for p in profile["profile_data"]:
        idx = int(round((float(p["price"]) - lo) / width))
        if 0 <= idx < n:
            totals[idx] += float(p.get("volume") or 0.0)
    total = float(totals.sum())
    display_bins = min(VP_DISPLAY_BINS, n)
    bins = []
    for group in np.array_split(np.arange(n), display_bins):
        vol = float(totals[group].sum())
        left = lo + int(group[0]) * width
        right = lo + (int(group[-1]) + 1) * width
        bins.append({
            "price": round((left + right) / 2.0, 4), "volume": round(vol, 4),
            "share": round(vol / total, 6) if total > 0 else 0.0,
        })
    return {
        "method": "step2_volume_profile_engine",
        "window_bars": len(bars), "resolution_bins": n, "display_bins": display_bins,
        "price_low": round(lo, 4), "price_high": round(hi, 4),
        "poc": _finite(profile.get("poc")), "vah": _finite(profile.get("vah")),
        "val": _finite(profile.get("val")), "bins": bins,
    }


def _levels(view: dict, vp_window: dict) -> list[dict]:
    c = view.get("context") or {}
    out: list[dict] = []
    for key, kind, label in (
        ("nearest_support", "support", "Nearest support"),
        ("nearest_resistance", "resistance", "Nearest resistance"),
    ):
        level = c.get(key)
        if isinstance(level, dict) and _finite(level.get("center")) is not None:
            out.append({"kind": kind, "label": label, "price": _finite(level["center"]),
                        "low": _finite(level.get("low")), "high": _finite(level.get("high"))})
    # The chart's VA lines use the same window/engine as the visible VP bars.
    # Prior-day context remains in the table below, but is a different window.
    use_win = bool(vp_window and vp_window.get("poc") is not None)
    va_src = {k: vp_window.get(k) for k in ("vah", "val", "poc")} if use_win else (c.get("prior_day") or {})
    prefix = "Window" if use_win else "Prior-day"
    for key, kind, label in (("vah", "vah", f"{prefix} VAH"),
                             ("val", "val", f"{prefix} VAL"),
                             ("poc", "poc", f"{prefix} POC")):
        v = _finite(va_src.get(key))
        if v is not None:
            out.append({"kind": kind, "label": label, "price": v})
    return out


def build_forecast_chart_snapshot(
    symbol: str, cfg: Optional[dict] = None, bar_count: int = CHART_BARS
) -> dict:
    """Build the chart payload at request time from existing stored data."""
    if not (MIN_BARS <= int(bar_count) <= MAX_BARS):
        raise ValueError(f"bar_count must be between {MIN_BARS} and {MAX_BARS}")
    cfg = cfg or load_system_config()
    view = build_forecast_tool_view(symbol, cfg)
    need_tail = int(bar_count) + 96
    all_bars = read_jsonl_tail_before(klines_path(symbol, "1h", cfg), "open_time", 10**15, need_tail)
    bars = all_bars[-int(bar_count):]
    out_bars = [
        {"ts": int(b["open_time"]), "open": float(b["open"]), "high": float(b["high"]),
         "low": float(b["low"]), "close": float(b["close"]),
         "volume": _finite(b.get("volume")) or 0.0}
        for b in bars
    ]

    histories = {}
    if bars:
        for t in view.get("targets", []):
            spec_id = t.get("spec_id")
            if not spec_id:
                continue
            spec = load_forecast_input_spec(spec_id)
            series = target_series(spec.transform, all_bars, spec.step_ms)[-len(bars):]
            histories[t["target_id"]] = {
                "unit": ("high_low_span_pct" if t["target_id"].startswith("range_")
                         else "hourly_rms_vol_pct"),
                "values": _display_values(series, t["target_id"]),
            }

    vp_window = _volume_profile(bars, cfg) if bars else {"method": "step2_volume_profile_engine", "bins": []}
    return {
        "schema": "forecast_chart_view/v1",
        "read_only": True,
        "symbol": view["symbol"],
        "timeframe": "1h",
        "bar_count": len(out_bars),
        "bars": out_bars,
        "target_history": histories,
        "volume_profile": vp_window,
        "levels": _levels(view, vp_window),
        "liquidation_estimates": (view.get("context") or {}).get("liquidation_estimates"),
        "view": view,
    }
