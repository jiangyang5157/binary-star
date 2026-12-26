"""Volume Profile / 区间 / S/R zones（Step 2；复用 VolumeProfileEngine）。"""
from __future__ import annotations

from typing import List, Optional

import pandas as pd

from src.analyzer.volume_profile import VolumeProfileAnalyzer, VolumeProfileConfig
from src.pipeline import indicators as ind

VP_KEYS = ("poc", "vah", "val", "va_width_atr", "value_area_ratio", "hvn", "lvn")


def _r(x, nd=6):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return round(f, nd) if f == f and abs(f) != float("inf") else None


def _df(candles) -> pd.DataFrame:
    if isinstance(candles, pd.DataFrame):
        if candles.empty:
            return candles
        return candles.sort_values("open_time").reset_index(drop=True) if "open_time" in candles else candles.reset_index(drop=True)
    rows = []
    for c in candles:
        if isinstance(c, dict):
            rows.append(dict(c))
        else:
            rows.append({k: getattr(c, k, None) for k in (
                "open_time", "open", "high", "low", "close", "volume", "quote_volume",
                "trades", "taker_buy_base", "taker_buy_quote", "close_time")})
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    return df.sort_values("open_time").reset_index(drop=True)


def vp_cfg_from(cfg: dict) -> VolumeProfileConfig:
    v = cfg.get("volume_profile") or {}
    return VolumeProfileConfig(
        value_area_ratio=float(v.get("value_area_ratio", 0.84)),
        atr_period=int(v.get("atr_period", 14)),
        max_volume_node_count=int(v.get("max_volume_node_count", 5)),
        high_volume_node_detection_threshold=float(v.get("high_volume_node_detection_threshold", 0.3)),
        low_volume_node_detection_threshold=float(v.get("low_volume_node_detection_threshold", 0.1)),
        min_node_gap_atr=float(v.get("min_node_gap_atr", 0.5)),
        resolution_bins=int(v.get("resolution_bins", 300)),
    )


def zones_from_profile(profile: dict, nodes: dict, atr: float, price: float,
                       touch_candles, vp_cfg: VolumeProfileConfig) -> List[dict]:
    """HVN/LVN → 支撑/阻力带（width/strength/touches/holds/breaks/role/side；相对当前价）。"""
    bins = profile.get("profile_data") or []
    if not bins or atr <= 0:
        return []
    prices = [float(b["price"]) for b in bins]
    vols = [float(b["volume"]) for b in bins]
    mx = max(vols) if vols else 0.0
    tot = sum(vols) or 1.0
    diffs = sorted(prices[k + 1] - prices[k] for k in range(len(prices) - 1) if prices[k + 1] > prices[k])
    step = diffs[0] if diffs else 0.0

    def _hlc(c):
        if isinstance(c, dict):
            return float(c.get("high") or 0.0), float(c.get("low") or 0.0), float(c.get("close") or 0.0)
        return float(getattr(c, "high", 0.0) or 0.0), float(getattr(c, "low", 0.0) or 0.0), float(getattr(c, "close", 0.0) or 0.0)

    tbs = [_hlc(c) for c in (touch_candles or [])]
    out = []
    for kind, key, thr in (("HVN", "hvn", vp_cfg.high_volume_node_detection_threshold),
                           ("LVN", "lvn", vp_cfg.low_volume_node_detection_threshold)):
        for nd in (nodes.get(key) or []):
            c = float(nd.get("price") or 0)
            if c <= 0:
                continue
            i = min(range(len(prices)), key=lambda k: abs(prices[k] - c))
            lo = hi = i
            if kind == "HVN":
                while lo > 0 and vols[lo - 1] >= thr * mx:
                    lo -= 1
                while hi + 1 < len(vols) and vols[hi + 1] >= thr * mx:
                    hi += 1
            else:
                while lo > 0 and vols[lo - 1] <= thr * mx:
                    lo -= 1
                while hi + 1 < len(vols) and vols[hi + 1] <= thr * mx:
                    hi += 1
            lo = max(0, min(lo, i - 1))
            hi = min(len(prices) - 1, max(hi, i + 1))
            zlo = float(prices[lo] - step / 2)
            zhi = float(prices[hi] + step / 2)
            width = max(zhi - zlo, step)
            side = "support" if zhi < price else ("resistance" if zlo > price else "at_price")
            touches = holds = breaks = 0
            last_res = None
            for h, l, cl in tbs:
                if h <= 0 or l <= 0:
                    continue
                if l <= zhi and h >= zlo:
                    touches += 1
                    if side == "resistance":
                        if cl < zlo:
                            holds += 1
                            last_res = "hold"
                        elif cl > zhi:
                            breaks += 1
                            last_res = "break"
                        else:
                            last_res = "inside"
                    elif side == "support":
                        if cl > zhi:
                            holds += 1
                            last_res = "hold"
                        elif cl < zlo:
                            breaks += 1
                            last_res = "break"
                        else:
                            last_res = "inside"
                    else:
                        if cl < zlo or cl > zhi:
                            breaks += 1
                            last_res = "break"
                        else:
                            last_res = "inside"
            out.append({
                "type": kind, "low": _r(zlo, 6), "high": _r(zhi, 6), "center": _r(c, 6),
                "width_atr": _r(width / atr, 3), "strength": _r(float(nd.get("strength") or 0), 3),
                "volume_share": _r(float(sum(vols[lo:hi + 1]) / tot), 4), "side": side,
                "dist_atr": _r((price - (zlo + zhi) / 2) / atr, 3),
                "touches": touches, "holds": holds, "breaks": breaks,
                "last_touch": last_res, "role": ("broken" if breaks > holds else side),
            })
    return out


def _nearest(zones: List[dict], price: float, side: str) -> Optional[dict]:
    c = [z for z in zones
         if z.get("side") == side and ((z["high"] < price) if side == "support" else (z["low"] > price))]
    if not c:
        return None
    return min(c, key=lambda z: (price - z["high"]) if side == "support" else (z["low"] - price))


def vp_snapshot(candles, cfg: dict, price: float, touch_candles=None) -> dict:
    """一个窗口的 VP 快照（POC/VAH/VAL/HVN/LVN/zones/nearest）。"""
    df = _df(candles)
    if len(df) < 20:
        return {"available": False, "reason": f"too_few_bars:{len(df)}"}
    vp_cfg = vp_cfg_from(cfg)
    atr_s = ind.atr(df["high"], df["low"], df["close"], vp_cfg.atr_period)
    atr = float(atr_s.iloc[-1]) if atr_s.notna().any() else 0.0
    analyzer = VolumeProfileAnalyzer(config=vp_cfg)
    profile = analyzer.engine.compute_profile(df)
    if not profile:
        return {"available": False, "reason": "profile_empty"}
    nodes = analyzer.node_finder.find_nodes(profile, atr=atr) if atr > 0 else {"hvn": [], "lvn": []}
    poc, vah, val = profile.get("poc"), profile.get("vah"), profile.get("val")
    zones = zones_from_profile(profile, nodes, atr, price, touch_candles, vp_cfg)
    loc = "above_vah" if (vah is not None and price > vah) else (
        "below_val" if (val is not None and price < val) else "in_va")
    return {
        "available": True, "poc": _r(poc, 6), "vah": _r(vah, 6), "val": _r(val, 6),
        "price_location": loc,
        "va_width_atr": _r((float(vah) - float(val)) / atr, 3) if (vah is not None and val is not None and atr > 0) else None,
        "dist_poc_atr": _r((price - float(poc)) / atr, 3) if (poc is not None and atr > 0) else None,
        "hvn": [{"price": _r(n.get("price"), 6), "strength": _r(n.get("strength"), 3)} for n in (nodes.get("hvn") or [])],
        "lvn": [{"price": _r(n.get("price"), 6), "vacuum_score": _r(n.get("vacuum_score"), 3)} for n in (nodes.get("lvn") or [])],
        "zones": zones,
        "nearest_support": _nearest(zones, price, "support"),
        "nearest_resistance": _nearest(zones, price, "resistance"),
    }


def rolling_vp(candles, cfg: dict, price: float, interval_ms: int) -> dict:
    """当前 rolling_hours 窗口 vs 前一窗口 VP（POC/VA 迁移）。"""
    hours = float((cfg.get("volume_profile") or {}).get("rolling_hours", 24))
    n = int(round(hours * 3_600_000 / interval_ms))
    df = _df(candles)
    if len(df) < 2 * n + 5:
        return {"available": False, "reason": "not_enough_bars", "bars_per_window": n}
    cur = vp_snapshot(df.tail(n), cfg, price)
    prev = vp_snapshot(df.iloc[-2 * n:-n], cfg, price)
    if not cur.get("available") or not prev.get("available"):
        return {"available": False, "reason": "profile_unavailable"}
    atr_s = ind.atr(df["high"], df["low"], df["close"], int((cfg.get("volume_profile") or {}).get("atr_period", 14)))
    atr = float(atr_s.iloc[-1]) if atr_s.notna().any() else 0.0
    def _delta(k):
        a, b = cur.get(k), prev.get(k)
        return _r((a - b), 6) if (a is not None and b is not None) else None
    dpoc = _delta("poc"); dvah = _delta("vah"); dval = _delta("val")
    def _dir(d, atr_):
        if d is None or not atr_:
            return None
        return "up" if d / atr_ > 0.1 else ("down" if d / atr_ < -0.1 else "flat")
    return {
        "available": True, "hours": hours, "bars_per_window": n,
        "current": {k: cur.get(k) for k in ("poc", "vah", "val", "price_location", "va_width_atr")},
        "prior": {k: prev.get(k) for k in ("poc", "vah", "val", "price_location", "va_width_atr")},
        "migration": {"poc_delta": dpoc, "poc_delta_atr": _r(dpoc / atr, 3) if (dpoc is not None and atr > 0) else None,
                      "poc_direction": _dir(dpoc, atr), "vah_delta": dvah, "val_delta": dval,
                      "va_direction": _dir(((dvah or 0) + (dval or 0)) / 2 if (dvah is not None or dval is not None) else None, atr)},
    }


def prior_day_vp(micro_candles, ts: int, cfg: dict, interval_ms: int) -> Optional[dict]:
    """前一个 UTC 日的 VP + H/L/C（用 micro bars；需窗口覆盖该日）。"""
    day = 86_400_000
    day_start = (int(ts) // day) * day
    p0, p1 = day_start - day, day_start
    df = _df(micro_candles)
    if df.empty:
        return None
    sub = df[(df["open_time"] >= p0) & (df["open_time"] < p1)]
    expected = max(1, int(round(day / interval_ms)))
    if len(sub) < max(12, int(expected * 0.8)):
        return None
    price = float(df["close"].iloc[-1])
    snap = vp_snapshot(sub, cfg, price)
    if not snap.get("available"):
        return None
    tp = (sub["high"] + sub["low"] + sub["close"]) / 3.0
    vv = float(sub["volume"].sum())
    pd_vwap = float((tp * sub["volume"]).sum() / vv) if vv > 0 else None
    return {
        "date": time.strftime("%Y-%m-%d", time.gmtime(p0 / 1000)),
        "bars": len(sub), "open": _r(sub["open"].iloc[0], 6), "high": _r(sub["high"].max(), 6),
        "low": _r(sub["low"].min(), 6), "close": _r(sub["close"].iloc[-1], 6),
        "vwap": _r(pd_vwap, 6),
        "poc": snap.get("poc"), "vah": snap.get("vah"), "val": snap.get("val"),
    }


import time  # noqa: E402  (used by prior_day_vp)
