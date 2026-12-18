"""价格上下的支撑/阻力带：VP zones + swing pivots + prior-day levels → 合并/评分/排序。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

DEFAULT_WEIGHTS = {"vp_base": 1.0, "vp_strength": 0.6, "vp_touch": 0.15, "prior_day": 2.0,
                   "prior_vp": 1.2, "fib": 0.95, "fib_ext": 0.85, "round_major": 0.55,
                   "round_minor": 0.4, "swing": 0.8, "source_bonus": 0.8}


def _weights(cfg: dict) -> dict:
    w = dict(DEFAULT_WEIGHTS)
    w.update({k: float(v) for k, v in ((cfg.get("levels") or {}).get("weights") or {}).items() if v is not None})
    return w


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
    w = _weights(cfg)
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
                "role": z.get("role"), "weight": w["vp_base"] + w["vp_strength"] * float(z.get("strength") or 0)
                + w["vp_touch"] * min(int(z.get("touches") or 0), 4),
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
                    "weight": w["swing"], "age_bars": s.get("age_bars"),
                })
    if prior_day:
        for key, weight in (("high", w["prior_day"]), ("low", w["prior_day"]),
                            ("poc", w["prior_vp"]), ("vah", w["prior_vp"]), ("val", w["prior_vp"])):
            c = prior_day.get(key)
            if c is None:
                continue
            out.append({
                "center": float(c), "low": float(c) - half, "high": float(c) + half,
                "sources": ["prior_day"], "types": [f"prior_day_{key}"],
                "strength": 1.0, "touches": 0, "holds": 0, "breaks": 0, "role": f"prior_day_{key}",
                "weight": weight,
            })
    return out


def _merge(raw: List[dict], price: float, atr_ref: float, merge_atr: float, source_bonus: float = 0.8) -> List[dict]:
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
            "score": _r(g["weight"] + source_bonus * (len(g["sources"]) - 1), 3),
        })
    return out


def build_levels(micro: dict, macro: dict, prior_day: Optional[dict], price: float,
                 atr_ref: float, cfg: dict) -> dict:
    lv = cfg.get("levels") or {}
    merge_atr = float(lv.get("merge_atr", 0.35))
    max_per = int(lv.get("max_per_side", 8))
    raw = _raw_bands(micro, macro, prior_day, price, atr_ref, cfg)
    w = _weights(cfg)
    fib = _fibonacci(micro, macro, price, atr_ref, cfg)
    rounds = _round_levels(price, atr_ref, cfg)
    half = float(lv.get("band_half_width_atr", 0.12)) * atr_ref
    fc = lv.get("fibonacci") or {}
    if fib:
        for r in fc.get("band_ratios", [0.382, 0.5, 0.618, 0.786]):
            v = (fib["retracements"].get(f"{float(r):g}") or {}).get("level")
            if v is not None:
                raw.append({"center": float(v), "low": float(v) - half, "high": float(v) + half,
                            "sources": ["fib"], "types": [f"fib_{float(r):g}"], "strength": 0.9,
                            "touches": 0, "holds": 0, "breaks": 0, "role": f"fib_{float(r):g}", "weight": w["fib"]})
        for e in fc.get("band_extensions", [1.272, 1.618]):
            v = (fib["extensions"].get(f"{float(e):g}") or {}).get("level")
            if v is not None:
                raw.append({"center": float(v), "low": float(v) - half, "high": float(v) + half,
                            "sources": ["fib"], "types": [f"fib_ext_{float(e):g}"], "strength": 0.8,
                            "touches": 0, "holds": 0, "breaks": 0, "role": f"fib_ext_{float(e):g}", "weight": w["fib_ext"]})
    if rounds and (lv.get("round_numbers") or {}).get("bands", True):
        for r in rounds.get("levels", []):
            raw.append({"center": float(r["value"]), "low": float(r["value"]) - half, "high": float(r["value"]) + half,
                        "sources": ["round"], "types": [f"round_{r['kind']}"], "strength": 0.35,
                        "touches": 0, "holds": 0, "breaks": 0, "role": f"round_{r['kind']}",
                        "weight": (w["round_major"] if r["kind"] == "major" else w["round_minor"])})
    bands = _merge(raw, price, atr_ref, merge_atr, source_bonus=w["source_bonus"])
    sup = sorted([b for b in bands if b["side"] == "support"], key=lambda b: (b["dist_atr"] if b["dist_atr"] is not None else 1e9, -b["score"]))[:max_per]
    res = sorted([b for b in bands if b["side"] == "resistance"], key=lambda b: (b["dist_atr"] if b["dist_atr"] is not None else 1e9, -b["score"]))[:max_per]
    atp = sorted([b for b in bands if b["side"] == "at_price"], key=lambda b: -b["score"])[:max_per]
    return {
        "price": _r(price, 6), "atr_ref": _r(atr_ref, 6),
        "support": sup, "resistance": res, "at_price": atp,
        "nearest_support": sup[0] if sup else None,
        "nearest_resistance": res[0] if res else None,
        "prior_day": prior_day,
        "fibonacci": ({k: v for k, v in fib.items() if not k.startswith("_")} if fib else None),
        "round_numbers": rounds,
        "bands_total": len(bands),
        "merge_atr": merge_atr,
    }


def _fibonacci(micro: dict, macro: dict, price: float, atr_ref: float, cfg: dict) -> Optional[dict]:
    """基于最近 swing high/low 的 Fib 回撤/扩展位（哪个 swing 更近决定 basis 方向）。"""
    lv = cfg.get("levels") or {}
    fc = lv.get("fibonacci") or {}
    sw = ((micro.get("trend") or {}).get("swings") or {})
    highs = sw.get("highs") or []
    lows = sw.get("lows") or []
    if not highs or not lows:
        sw = ((macro.get("trend") or {}).get("swings") or {})
        highs = sw.get("highs") or []; lows = sw.get("lows") or []
    if not highs or not lows or atr_ref <= 0:
        return None
    lh, ll = highs[-1], lows[-1]
    hi, lo = float(lh["price"]), float(ll["price"])
    if hi <= lo:
        return None
    basis_cfg = str(fc.get("basis") or "auto").strip().lower()
    if basis_cfg in ("up", "down"):
        basis = basis_cfg
    else:
        basis = "up" if int(lh["ts"]) >= int(ll["ts"]) else "down"
    rng = hi - lo
    ratios = [float(x) for x in (fc.get("ratios") or [0.236, 0.382, 0.5, 0.618, 0.786])]
    exts = [float(x) for x in (fc.get("extensions") or [1.272, 1.618])]
    def _level(r):
        return (hi - rng * r) if basis == "up" else (lo + rng * r)
    def _ext(e):
        return (hi + rng * (e - 1.0)) if basis == "up" else (lo - rng * (e - 1.0))
    ret = {}
    for r in ratios:
        v = _level(r)
        ret[f"{r:g}"] = {"level": _r(v, 6), "dist_atr": _r((price - v) / atr_ref, 3), "dist_pct": _r(_pct_dist(price, v), 4), "price_side": "above" if price > v else "below"}
    ext = {}
    for e in exts:
        v = _ext(e)
        ext[f"{e:g}"] = {"level": _r(v, 6), "dist_atr": _r((price - v) / atr_ref, 3), "dist_pct": _r(_pct_dist(price, v), 4)}
    allv = [(v, f"fib_{k}") for k, v in ret.items()] + [(v, f"fib_ext_{k}") for k, v in ext.items()]
    near_v, near_k = min(((v["level"], k) for k, v in [*ret.items(), *ext.items()]), key=lambda x: abs(price - x[0]))
    return {
        "basis": basis, "swing_high": {"price": _r(hi, 6), "ts": int(lh["ts"]), "age_bars": lh.get("age_bars")},
        "swing_low": {"price": _r(lo, 6), "ts": int(ll["ts"]), "age_bars": ll.get("age_bars")},
        "range": _r(rng, 6), "range_atr": _r(rng / atr_ref, 3),
        "retracements": ret, "extensions": ext,
        "nearest": {"label": near_k, "level": _r(near_v, 6), "dist_atr": _r((price - near_v) / atr_ref, 3)},
        "band_ratios": [float(x) for x in (fc.get("band_ratios") or [0.382, 0.5, 0.618, 0.786])],
        "band_extensions": [float(x) for x in (fc.get("band_extensions") or [1.272, 1.618])],
        "_levels": {**_level_map(ratios, _level, "fib"), **_level_map(exts, _ext, "fib_ext")},
    }


def _level_map(ratios, fn, prefix):
    return {f"{prefix}_{r:g}": fn(r) for r in ratios}


def _round_levels(price: float, atr_ref: float, cfg: dict) -> Optional[dict]:
    """整数/心理关口（按价格量级选步长；输出价格上下最近的 major/minor 整数位）。"""
    lv = cfg.get("levels") or {}
    rc = lv.get("round_numbers") or {}
    if not rc.get("enabled", True) or price <= 0:
        return None
    tiers = rc.get("tiers") or [
        {"min_price": 10000, "major": 1000, "minor": 500},
        {"min_price": 1000, "major": 100, "minor": 50},
        {"min_price": 100, "major": 10, "minor": 5},
        {"min_price": 10, "major": 1, "minor": 0.5},
        {"min_price": 0, "major": 0.1, "minor": 0.05},
    ]
    chosen = None
    for t in sorted(tiers, key=lambda x: -float(x.get("min_price", 0))):
        if price >= float(t.get("min_price", 0)):
            chosen = t; break
    chosen = chosen or tiers[-1]
    steps = [(float(chosen["major"]), "major"), (float(chosen["minor"]), "minor")]
    per = int(rc.get("per_side", 2))
    found = {}
    for step, kind in steps:
        lo = int(price // step) * step
        for k in range(-per, per + 1):
            v = round(lo + k * step, 6)
            if v <= 0:
                continue
            key = round(v, 6)
            prev = found.get(key)
            # 同一价位优先 major
            if prev is None or (prev["kind"] == "minor" and kind == "major"):
                found[key] = {"value": key, "kind": kind, "step": step}
    vals = []
    for v in sorted(found.values(), key=lambda x: abs(price - x["value"])):
        d = price - v["value"]
        if atr_ref > 0 and abs(d) / atr_ref > 15:
            continue
        vals.append({**v, "side": ("support" if v["value"] < price else ("resistance" if v["value"] > price else "at_price")),
                     "dist_atr": _r((price - v["value"]) / atr_ref, 3) if atr_ref > 0 else None,
                     "dist_pct": _r(_pct_dist(price, v["value"]), 4)})
    vals.sort(key=lambda x: abs(x.get("dist_atr") or 1e9))
    return {"steps": [{"step": s, "kind": k} for s, k in steps], "levels": vals[: max(4, per * 4)]}
