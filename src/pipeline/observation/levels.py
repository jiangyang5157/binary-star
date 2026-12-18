"""价格上下的支撑/阻力带：VP zones + swing pivots + prior-day levels → 合并/评分/排序。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

LEVEL_HEIGHT_WEIGHT = {"prior_day": 2.0, "vp": 1.0, "swing": 0.8, "prior_vp": 1.2}


def _r(x, nd=4):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return round(f, nd)


def _pct_dist(price: float, level: float) -> Optional[float]:
    if not price or level is None:
        return None
    return (price / level - 1.0) * 100.0


def _raw_bands(micro: dict, macro: dict, prior_day: Optional[dict], price: float,
               atr_ref: float, cfg: dict) -> List[dict]:
    lv = cfg.get("levels") or {}
    half = float(lv.get("band_half_width_atr", 0.12)) * atr_ref
    out: List[dict] = []
    for tfname, tf in (("micro", micro), ("macro", macro)):
        if not tf or not tf.get("available"):
            continue
        vp = tf.get("vp") or {}
        for z in (vp.get("zones") or []):
            if z.get("center") is None:
                continue
            out.append({
                "center": float(z["center"]), "low": float(z["low"]), "high": float(z["high"]),
                "sources": [f"vp_{tfname}"], "types": [f"VP_{z.get('type', 'zone')}"],
                "strength": float(z.get("strength") or 0.0), "touches": int(z.get("touches") or 0),
                "holds": int(z.get("holds") or 0), "breaks": int(z.get("breaks") or 0),
                "role": z.get("role"), "weight": LEVEL_HEIGHT_WEIGHT["vp"] + 0.6 * float(z.get("strength") or 0)
                + 0.15 * min(int(z.get("touches") or 0), 4),
            })
        sw = (tf.get("trend") or {}).get("swings") or {}
        for kind, items in (("swing_high", sw.get("highs") or []), ("swing_low", sw.get("lows") or [])):
            for s in items[-4:]:
                c = s.get("price")
                if c is None:
                    continue
                out.append({
                    "center": float(c), "low": float(c) - half, "high": float(c) + half,
                    "sources": [f"swing_{tfname}"], "types": [kind],
                    "strength": 0.5, "touches": 1, "holds": 0, "breaks": 0, "role": kind,
                    "weight": LEVEL_HEIGHT_WEIGHT["swing"], "age_bars": s.get("age_bars"),
                })
    if prior_day:
        for key, w in (("high", 2.0), ("low", 2.0), ("poc", 1.2), ("vah", 1.2), ("val", 1.2)):
            c = prior_day.get(key)
            if c is None:
                continue
            out.append({
                "center": float(c), "low": float(c) - half, "high": float(c) + half,
                "sources": ["prior_day"], "types": [f"prior_day_{key}"],
                "strength": 1.0, "touches": 0, "holds": 0, "breaks": 0, "role": f"prior_day_{key}",
                "weight": w,
            })
    return out


def _merge(raw: List[dict], price: float, atr_ref: float, merge_atr: float) -> List[dict]:
    if not raw:
        return []
    items = sorted(raw, key=lambda b: b["center"])
    groups: List[dict] = []
    for b in items:
        placed = False
        for g in groups:
            if abs(b["center"] - g["center"]) <= merge_atr * atr_ref:
                n = g["_n"] + 1
                g["center"] = (g["center"] * g["_n"] + b["center"]) / n
                g["low"] = min(g["low"], b["low"]); g["high"] = max(g["high"], b["high"])
                g["_n"] = n
                g["sources"] = sorted(set(g["sources"]) | set(b["sources"]))
                g["types"] = sorted(set(g["types"]) | set(b["types"]))
                g["strength"] = max(g["strength"], b["strength"])
                g["touches"] += b["touches"]; g["holds"] += b["holds"]; g["breaks"] += b["breaks"]
                g["weight"] += b["weight"]
                placed = True
                break
        if not placed:
            g = dict(b); g["_n"] = 1; groups.append(g)
    out = []
    for g in groups:
        c, lo, hi = g["center"], g["low"], g["high"]
        side = "support" if hi < price else ("resistance" if lo > price else "at_price")
        dist = (price - hi) if side == "support" else ((lo - price) if side == "resistance" else 0.0)
        role = g.get("role")
        if side == "support" and "swing_high" in g["types"]:
            role = "broken_resistance"
        elif side == "resistance" and "swing_low" in g["types"]:
            role = "broken_support"
        out.append({
            "side": side, "center": _r(c, 6), "low": _r(lo, 6), "high": _r(hi, 6),
            "width_atr": _r((hi - lo) / atr_ref, 3) if atr_ref > 0 else None,
            "dist_atr": _r(dist / atr_ref, 3) if atr_ref > 0 else None,
            "dist_pct": _r(_pct_dist(price, hi if side == "support" else (lo if side == "resistance" else c)), 4),
            "sources": g["sources"], "types": g["types"], "n_sources": len(g["sources"]),
            "strength": _r(g["strength"], 3), "touches": g["touches"], "holds": g["holds"],
            "breaks": g["breaks"], "role": role,
            "score": _r(g["weight"] + 0.8 * (len(g["sources"]) - 1), 3),
        })
    return out


def build_levels(micro: dict, macro: dict, prior_day: Optional[dict], price: float,
                 atr_ref: float, cfg: dict) -> dict:
    lv = cfg.get("levels") or {}
    merge_atr = float(lv.get("merge_atr", 0.35))
    max_per = int(lv.get("max_per_side", 8))
    raw = _raw_bands(micro, macro, prior_day, price, atr_ref, cfg)
    bands = _merge(raw, price, atr_ref, merge_atr)
    sup = sorted([b for b in bands if b["side"] == "support"], key=lambda b: (b["dist_atr"] if b["dist_atr"] is not None else 1e9, -b["score"]))[:max_per]
    res = sorted([b for b in bands if b["side"] == "resistance"], key=lambda b: (b["dist_atr"] if b["dist_atr"] is not None else 1e9, -b["score"]))[:max_per]
    atp = sorted([b for b in bands if b["side"] == "at_price"], key=lambda b: -b["score"])[:max_per]
    return {
        "price": _r(price, 6), "atr_ref": _r(atr_ref, 6),
        "support": sup, "resistance": res, "at_price": atp,
        "nearest_support": sup[0] if sup else None,
        "nearest_resistance": res[0] if res else None,
        "prior_day": prior_day,
        "bands_total": len(bands),
        "merge_atr": merge_atr,
    }
