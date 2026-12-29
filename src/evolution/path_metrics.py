"""Deterministic excursion & path-quality metrics on closed micro bars.

Two core diagnostics for the Evolution Layer:
1. `compute_path_metrics`: MFE_R, MAE_R, time-to-MFE/MAE, profit capture ratio,
   and entry slippage for any filled trade (`fill_ts .. exit_ts`).
2. `compute_forward_excursion`: post-cutoff 24h ATR-normalized price excursion
   for Light Gate skips and LLM HOLD runs (anti-survivorship opportunity-cost check).
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from typing import Any, Dict, List, Optional


def compute_path_metrics(
    side: str,
    entry: float,
    risk_unit: float,
    fill_ts: int,
    exit_ts: int,
    bars: List[dict],
    *,
    pnl_r: Optional[float] = None,
    entry_ref: Optional[float] = None,
    hit_1r_threshold: float = 1.0,
) -> Dict[str, Any]:
    """Compute MFE_R, MAE_R, time_to_mfe_bars, capture_ratio, and entry_slippage_r."""
    side_u = str(side or "").upper()
    if side_u not in ("LONG", "SHORT") or risk_unit <= 0 or entry <= 0:
        return {}

    entry_slippage_r: Optional[float] = None
    if entry_ref is not None:
        try:
            ref_f = float(entry_ref)
            if ref_f > 0:
                # Positive = favorable improvement; negative = adverse slippage
                diff = (ref_f - entry) if side_u == "LONG" else (entry - ref_f)
                entry_slippage_r = round(diff / float(risk_unit), 4)
        except (TypeError, ValueError):
            pass

    if not bars or not fill_ts or not exit_ts or exit_ts < fill_ts:
        return {
            "mfe_r": None,
            "mae_r": None,
            "time_to_mfe_bars": None,
            "time_to_mae_bars": None,
            "capture_ratio": None,
            "hit_1r_before_exit": None,
            "entry_slippage_r": entry_slippage_r,
        }

    times = [int(b["open_time"]) for b in bars]
    lo_idx = bisect_left(times, int(fill_ts))
    if lo_idx >= len(times):
        bar_end = int(bars[-1].get("close_time") or 0) if bars else 0
        if times and bar_end <= times[-1]:
            step_ms = max(1, times[-1] - times[-2]) if len(times) >= 2 else 900_000
            bar_end = times[-1] + step_ms
        if times and times[-1] <= int(fill_ts) < bar_end:
            lo_idx = len(times) - 1
        else:
            return {
                "mfe_r": None,
                "mae_r": None,
                "time_to_mfe_bars": None,
                "time_to_mae_bars": None,
                "capture_ratio": None,
                "hit_1r_before_exit": None,
                "entry_slippage_r": entry_slippage_r,
            }
    # Include the bar containing fill_ts if fill_ts landed mid-bar
    if lo_idx > 0 and times[lo_idx - 1] <= int(fill_ts) < times[lo_idx]:
        lo_idx -= 1
    hi_idx = bisect_right(times, int(exit_ts))
    window = bars[lo_idx:hi_idx]
    if not window:
        return {
            "mfe_r": None,
            "mae_r": None,
            "time_to_mfe_bars": None,
            "time_to_mae_bars": None,
            "capture_ratio": None,
            "hit_1r_before_exit": None,
            "entry_slippage_r": entry_slippage_r,
        }

    mfe_r = 0.0
    mae_r = 0.0
    t_mfe = 0
    t_mae = 0
    for idx, b in enumerate(window):
        hi = float(b["high"])
        lo = float(b["low"])
        if side_u == "LONG":
            fav = (hi - entry) / risk_unit
            adv = (lo - entry) / risk_unit
        else:
            fav = (entry - lo) / risk_unit
            adv = (entry - hi) / risk_unit
        if fav > mfe_r:
            mfe_r = fav
            t_mfe = idx + 1
        if adv < mae_r:
            mae_r = adv
            t_mae = idx + 1

    capture_ratio: Optional[float] = None
    if pnl_r is not None and mfe_r >= 0.05:
        capture_ratio = round(float(pnl_r) / mfe_r, 4)

    return {
        "mfe_r": round(mfe_r, 4),
        "mae_r": round(mae_r, 4),
        "time_to_mfe_bars": t_mfe,
        "time_to_mae_bars": t_mae,
        "capture_ratio": capture_ratio,
        "hit_1r_before_exit": bool(mfe_r >= float(hit_1r_threshold)),
        "entry_slippage_r": entry_slippage_r,
    }


def compute_forward_excursion(
    cutoff_ms: int,
    ref_price: float,
    micro_atr: Optional[float],
    bars: List[dict],
    *,
    horizon_hours: float = 24.0,
) -> Optional[Dict[str, Any]]:
    """Compute post-cutoff forward price excursion in % and ATR multiples (zero lookahead)."""
    if not bars or cutoff_ms <= 0 or ref_price <= 0:
        return None
    times = [int(b["open_time"]) for b in bars]
    start_i = bisect_left(times, int(cutoff_ms))
    end_ms = int(cutoff_ms) + int(round(float(horizon_hours) * 3_600_000))
    end_i = bisect_left(times, end_ms)
    window = bars[start_i:end_i]
    if not window:
        return None

    max_hi = max(float(b["high"]) for b in window)
    min_lo = min(float(b["low"]) for b in window)
    last_close = float(window[-1]["close"])
    up_abs = max(0.0, max_hi - ref_price)
    dn_abs = max(0.0, ref_price - min_lo)
    max_move_abs = max(up_abs, dn_abs)

    res: Dict[str, Any] = {
        "bars_observed": len(window),
        "horizon_hours": float(horizon_hours),
        "fwd_max_up_pct": round(up_abs / ref_price * 100.0, 4),
        "fwd_max_dn_pct": round(dn_abs / ref_price * 100.0, 4),
        "fwd_max_move_pct": round(max_move_abs / ref_price * 100.0, 4),
        "fwd_net_pct": round((last_close - ref_price) / ref_price * 100.0, 4),
    }
    if micro_atr is not None and float(micro_atr) > 0:
        atr = float(micro_atr)
        res["fwd_max_up_atr"] = round(up_abs / atr, 3)
        res["fwd_max_dn_atr"] = round(dn_abs / atr, 3)
        res["fwd_max_move_atr"] = round(max_move_abs / atr, 3)
        res["fwd_net_atr"] = round((last_close - ref_price) / atr, 3)
    else:
        res["fwd_max_up_atr"] = None
        res["fwd_max_dn_atr"] = None
        res["fwd_max_move_atr"] = None
        res["fwd_net_atr"] = None
    return res
