"""价格-振荡器背离检测（RSI / MACD hist / OBV / CVD）；pivot 基于局部极值。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd

from src.pipeline import indicators as ind


def _r(x, nd=4):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return round(f, nd) if f == f and abs(f) != float("inf") else None


def detect_divergences(low: pd.Series, high: pd.Series, osc: pd.Series,
                       timestamps: List[int], indicator: str, cfg: dict) -> List[dict]:
    """检测最近 lookback 内的 regular/hidden bullish/bearish 背离（最近两个 swing 对比）。

    规则（第二个 pivot 为最近）：
      low pivots : price LL + osc HL → regular_bullish；price HL + osc LL → hidden_bullish
      high pivots: price HH + osc LH → regular_bearish；price LH + osc HH → hidden_bearish
    """
    d = cfg.get("divergence") or {}
    look = int(d.get("lookback_bars", 120))
    left = int(d.get("pivot_left", 3)); right = int(d.get("pivot_right", 3))
    max_age = int(d.get("max_age_bars", 12)); min_gap = int(d.get("min_bars_between", 5))
    n = len(low)
    if n < left + right + min_gap + 3:
        return []
    start = max(0, n - look)
    lows = low.iloc[start:].reset_index(drop=True)
    highs = high.iloc[start:].reset_index(drop=True)
    os_ = osc.iloc[start:].reset_index(drop=True)
    ts = timestamps[start:]
    m = len(lows)
    out: List[dict] = []

    def _matches(side: str, piv_idx: List[int], price_vals: pd.Series, kinds: List[tuple]):
        if len(piv_idx) < 2:
            return
        i1, i2 = piv_idx[-2], piv_idx[-1]
        if i2 - i1 < min_gap:
            return
        age = m - 1 - i2
        if age > max_age:
            return
        p1, p2 = float(price_vals.iloc[i1]), float(price_vals.iloc[i2])
        o1, o2 = float(os_.iloc[i1]), float(os_.iloc[i2])
        if any(pd.isna(v) for v in (p1, p2, o1, o2)):
            return
        for kind, cond in kinds:
            if not cond(p1, p2, o1, o2):
                continue
            osc_chg = (o2 - o1) / (abs(o1) + 1e-9)
            price_chg = (p2 - p1) / (abs(p1) + 1e-9)
            out.append({
                "indicator": indicator, "side": side, "kind": kind,
                "regular": kind.startswith("regular"),
                "price_pivots": [
                    {"ts": int(ts[i1]), "price": _r(p1, 6), "age_bars": m - 1 - i1},
                    {"ts": int(ts[i2]), "price": _r(p2, 6), "age_bars": age},
                ],
                "osc_pivots": [
                    {"ts": int(ts[i1]), "value": _r(o1, 4), "age_bars": m - 1 - i1},
                    {"ts": int(ts[i2]), "value": _r(o2, 4), "age_bars": age},
                ],
                "bars_between": int(i2 - i1), "age_bars": int(age),
                "price_change_pct": _r(price_chg * 100, 3),
                "osc_change_pct": _r(osc_chg * 100, 3),
                "strength": _r(abs(osc_chg) * 100, 3),
            })
            break

    # 价格 swing lows → bullish divergence
    low_idx = [i for i in ind.pivot_indices(lows, left, right, mode="low")]
    _matches("bull", low_idx, lows, [
        ("regular_bullish", lambda p1, p2, o1, o2: p2 < p1 and o2 > o1),
        ("hidden_bullish", lambda p1, p2, o1, o2: p2 > p1 and o2 < o1),
    ])
    high_idx = [i for i in ind.pivot_indices(highs, left, right, mode="high")]
    _matches("bear", high_idx, highs, [
        ("regular_bearish", lambda p1, p2, o1, o2: p2 > p1 and o2 < o1),
        ("hidden_bearish", lambda p1, p2, o1, o2: p2 < p1 and o2 > o1),
    ])
    return out
