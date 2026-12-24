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

from src.store.history import load_klines

from .contract import load_forecast_input_spec
from .targets import target_series
from .view import build_forecast_tool_view

CHART_BARS = 168
MIN_BARS = 40
MAX_BARS = 400
VP_BINS = 24


def _finite(v) -> Optional[float]:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _display_values(values: np.ndarray, target_id: str) -> list:
    is_range = target_id.startswith("range_")
    out = []
    for raw in values:
        v = _finite(raw)
        if v is None:
            out.append(None)
        elif is_range:
            out.append(round((math.exp(v) - 1.0) * 100.0, 4))
        else:
            out.append(round(math.exp(v) * 100.0, 4))
    return out


def _volume_profile(bars: list[dict]) -> dict:
    """Simple typical-price VP over the displayed 1h bars (not Step2's VP)."""
    if not bars:
        return {"method": "typical_price_volume", "window_bars": 0, "bins": []}
    lows = [float(b["low"]) for b in bars]
    highs = [float(b["high"]) for b in bars]
    lo, hi = min(lows), max(highs)
    if not (math.isfinite(lo) and math.isfinite(hi)) or hi <= lo:
        return {"method": "typical_price_volume", "window_bars": len(bars), "bins": []}
    totals = [0.0] * VP_BINS
    for b in bars:
        vol = _finite(b.get("volume")) or 0.0
        typical = (float(b["high"]) + float(b["low"]) + float(b["close"])) / 3.0
        idx = min(VP_BINS - 1, max(0, int((typical - lo) / (hi - lo) * VP_BINS)))
        totals[idx] += max(0.0, vol)
    total = sum(totals)
    width = (hi - lo) / VP_BINS
    return {
        "method": "typical_price_volume",
        "window_bars": len(bars),
        "price_low": round(lo, 4),
        "price_high": round(hi, 4),
        "bins": [
            {"price": round(lo + (i + 0.5) * width, 4), "volume": round(v, 4),
             "share": round(v / total, 6) if total > 0 else 0.0}
            for i, v in enumerate(totals)
        ],
    }


def _levels(view: dict) -> list[dict]:
    c = view.get("context") or {}
    out = []
    for key, kind, label in (
        ("nearest_support", "support", "Nearest support"),
        ("nearest_resistance", "resistance", "Nearest resistance"),
    ):
        level = c.get(key)
        if isinstance(level, dict) and _finite(level.get("center")) is not None:
            out.append({"kind": kind, "label": label, "price": _finite(level["center"]),
                        "low": _finite(level.get("low")), "high": _finite(level.get("high"))})
    prior = c.get("prior_day") or {}
    for key, kind, label in (("vah", "vah", "Prior-day VAH"),
                             ("val", "val", "Prior-day VAL"),
                             ("poc", "poc", "Prior-day POC")):
        v = _finite(prior.get(key))
        if v is not None:
            out.append({"kind": kind, "label": label, "price": v})
    return out


def build_forecast_chart_snapshot(
    symbol: str, cfg: Optional[dict] = None, bar_count: int = CHART_BARS
) -> dict:
    """Build the chart payload at request time from existing stored data."""
    if not (MIN_BARS <= int(bar_count) <= MAX_BARS):
        raise ValueError(f"bar_count must be between {MIN_BARS} and {MAX_BARS}")
    view = build_forecast_tool_view(symbol, cfg)
    all_bars = load_klines(symbol, "1h", cfg)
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

    return {
        "schema": "forecast_chart_view/v1",
        "read_only": True,
        "symbol": view["symbol"],
        "timeframe": "1h",
        "bar_count": len(out_bars),
        "bars": out_bars,
        "target_history": histories,
        "volume_profile": _volume_profile(bars),
        "levels": _levels(view),
        "liquidation_estimates": (view.get("context") or {}).get("liquidation_estimates"),
        "view": view,
    }
