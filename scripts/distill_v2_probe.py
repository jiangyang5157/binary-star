#!/usr/bin/env python3
"""蒸馏 v2 原型（只读 raw history；侧车数据，不改 legacy feature/key）：
- VP 支撑/阻力区：当前/前一滚动窗口 macro VP 的 HVN/LVN 区（区宽/强度/触碰/接受-拒绝-突破/角色）+ micro 节点区；最近支撑/阻力；VP 演化（POC/VAH/VAL 迁移、VA 宽度、重叠）。
- derived 序列：OI/LS/funding 变化/z/分位/极值（原始小时/8h 历史都在，当前 feature 只取 last）。
- flow/micro：taker/CVD 4/8/24、CVD 背离、大单 z、成交量/影线/实体、realized vol、range 位置、RSI 背离。
产物：/tmp/distill_v2/<dataset>.jsonl.gz + docs/notes/exp-distill-v2.md + 样本 evidence。
"""
from __future__ import annotations

import argparse, bisect, glob, gzip, json, math, statistics, sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.analyzer.volume_profile import VolumeProfileAnalyzer, VolumeProfileConfig  # noqa: E402
from src.pipeline import indicators as ind  # noqa: E402

DS = [
    {"key": "btc_29d", "root": "backtest", "sym": "BTCUSDT", "micro": "15m", "macro": "1h", "mwin": 240, "Mwin": 336},
    {"key": "xaut_29d", "root": "backtest", "sym": "XAUTUSDT", "micro": "15m", "macro": "1h", "mwin": 240, "Mwin": 336},
    {"key": "btc_60d", "root": "/tmp/bs_shadow", "sym": "BTCUSDT", "micro": "15m", "macro": "1h", "mwin": 240, "Mwin": 336},
    {"key": "btc_180d", "root": "/tmp/bs_1h_4h_legacy", "sym": "BTCUSDT", "micro": "1h", "macro": "4h", "mwin": 240, "Mwin": 210},
    {"key": "xaut_180d", "root": "/tmp/bs_xaut_1h_4h", "sym": "XAUTUSDT", "micro": "1h", "macro": "4h", "mwin": 240, "Mwin": 210},
]
VP_CFG = VolumeProfileConfig(value_area_ratio=0.68, atr_period=14, max_volume_node_count=5,
                             high_volume_node_detection_threshold=0.3, low_volume_node_detection_threshold=0.1,
                             min_node_gap_atr=0.5, resolution_bins=300)
HZ = [4, 24]


def bars(path: str) -> List[dict]:
    out = []
    for l in open(path, encoding="utf-8"):
        b = json.loads(l)
        out.append({"t": int(b["open_time"]), "o": float(b["open"]), "h": float(b["high"]), "l": float(b["low"]),
                    "c": float(b["close"]), "v": float(b.get("volume") or 0.0), "qv": float(b.get("quote_volume") or 0.0),
                    "tbq": float(b.get("taker_buy_quote") or 0.0), "tr": int(b.get("trades") or 0)})
    out.sort(key=lambda x: x["t"]); return out


def load_series(path: str, key: str) -> Tuple[List[int], List[float]]:
    ts, vs = [], []
    if not Path(path).exists():
        return ts, vs
    for l in open(path, encoding="utf-8"):
        d = json.loads(l)
        v = d.get(key)
        if v is not None:
            ts.append(int(d["ts"])); vs.append(float(v))
    return ts, vs


def _at(ts: List[int], vs: List[float], t: int) -> Tuple[Optional[float], Optional[int]]:
    i = bisect.bisect_right(ts, t) - 1
    return (vs[i], i) if i >= 0 else (None, None)


def _change(a: List[int], v: List[float], t: int, hours: int) -> Optional[float]:
    cur, _ = _at(a, v, t); prev, _ = _at(a, v, t - hours * 3_600_000)
    return ((cur - prev) / abs(prev)) if (cur is not None and prev not in (None, 0)) else None


def _z(hist: List[float], x: Optional[float]) -> Optional[float]:
    if x is None or len(hist) < 10:
        return None
    mu = statistics.mean(hist); sd = statistics.pstdev(hist)
    return (x - mu) / sd if sd > 0 else None


def _pct(hist: List[float], x: Optional[float]) -> Optional[float]:
    if x is None or not hist:
        return None
    return sum(1 for y in hist if y <= x) / len(hist)


def vp_profile(cands: List[dict], atr: float) -> Tuple[dict, dict]:
    kls = [SimpleNamespace(open_time=b["t"], open=b["o"], high=b["h"], low=b["l"], close=b["c"],
                           volume=b["v"], quote_volume=b["qv"], taker_buy_quote=b["tbq"], trades=b["tr"],
                           close_time=b["t"], taker_buy_base=0.0, number_of_trades=b["tr"]) for b in cands]
    an = VolumeProfileAnalyzer(config=VP_CFG)
    df = an.process_klines(kls)
    prof = an.calculate_profile(df); nodes = an.find_significant_nodes(prof, atr=atr)
    return prof, nodes


def zones_from_profile(prof: dict, nodes: dict, atr: float, price: float, micro: List[dict],
                       source: str, touch_bars: int = 120) -> List[dict]:
    bins = prof.get("profile_data") or []
    if not bins or atr <= 0:
        return []
    prices = np.array([b["price"] for b in bins]); vols = np.array([b["volume"] for b in bins])
    mx = float(vols.max()) if len(vols) else 0.0; tot = float(vols.sum()) or 1.0
    step = float(prices[1] - prices[0]) if len(prices) > 1 else 0.0
    out = []
    for kind, key, thr in (("HVN", "hvn", VP_CFG.high_volume_node_detection_threshold), ("LVN", "lvn", VP_CFG.low_volume_node_detection_threshold)):
        for n in (nodes.get(key) or []):
            c = float(n.get("price") or 0)
            if c <= 0: continue
            i = int(np.argmin(np.abs(prices - c))); lo = hi = i
            if kind == "HVN":
                while lo > 0 and vols[lo - 1] >= thr * mx: lo -= 1
                while hi + 1 < len(vols) and vols[hi + 1] >= thr * mx: hi += 1
            else:
                while lo > 0 and vols[lo - 1] <= thr * mx: lo -= 1
                while hi + 1 < len(vols) and vols[hi + 1] <= thr * mx: hi += 1
            lo = max(0, min(lo, i - 1)); hi = min(len(prices) - 1, max(hi, i + 1))
            zlo = float(prices[lo] - step / 2); zhi = float(prices[hi] + step / 2)
            width = max(zhi - zlo, step)
            touches = holds = breaks = 0; last_res = None
            for b in micro[-touch_bars:]:
                if b["l"] <= zhi and b["h"] >= zlo:
                    touches += 1
                    if b["c"] > zhi: holds += 1; last_res = "hold"
                    elif b["c"] < zlo: breaks += 1; last_res = "break"
                    else: last_res = "inside"
            side = "support" if zhi < price else ("resistance" if zlo > price else "at_price")
            out.append({"type": kind, "source": source, "low": round(zlo, 6), "high": round(zhi, 6), "center": round(c, 6),
                        "width_atr": round(width / atr, 3), "strength": round(float(n.get("strength") or 0), 3),
                        "volume_share": round(float(vols[lo:hi + 1].sum()) / tot, 4),
                        "side": side, "dist_atr": round((price - (zlo + zhi) / 2) / atr, 2),
                        "touches": touches, "holds": holds, "breaks": breaks, "last_touch": last_res,
                        "role": ("broken" if (side == "support" and breaks > holds) or (side == "resistance" and breaks > holds) else side)})
    return out


def derived_feats(root: str, sym: str, t: int) -> dict:
    d = f"{root}/{sym}/history/derived"
    oi_t, oi_v = load_series(f"{d}/open_interest.jsonl", "open_interest")
    ls_t, ls_v = load_series(f"{d}/long_short_ratio.jsonl", "long_short_ratio")
    fr_t, fr_v = load_series(f"{d}/funding_rate.jsonl", "funding_rate")
    liq_t, _ = load_series(f"{d}/liquidations.jsonl", "price")
    oi, _ = _at(oi_t, oi_v, t); ls, _ = _at(ls_t, ls_v, t); fr, fi = _at(fr_t, fr_v, t)
    def deltas(ts, vs):
        return {str(h): _change(ts, vs, t, h) for h in (1, 4, 24)}
    oi_d = deltas(oi_t, oi_v); ls_d = deltas(ls_t, ls_v)
    oi_hist = [v for tt, v in zip(oi_t, oi_v) if t - 7 * 86_400_000 <= tt <= t]
    ls_hist = [v for tt, v in zip(ls_t, ls_v) if t - 7 * 86_400_000 <= tt <= t]
    fr_hist = [v for tt, v in zip(fr_t, fr_v) if t - 7 * 86_400_000 <= tt <= t]
    oi24_hist = []
    for i in range(len(oi_t)):
        if oi_t[i] <= t and i > 0:
            p, _ = _at(oi_t, oi_v, oi_t[i] - 24 * 3_600_000)
            if p: oi24_hist.append((oi_v[i] - p) / p)
    fr24 = [v for tt, v in zip(fr_t, fr_v) if t - 24 * 3_600_000 <= tt <= t]
    return {
        "oi": {"last": oi, "delta_pct": oi_d, "pct_7d": _pct(oi_hist, oi), "z_24h": _z(oi24_hist[-120:], oi_d["24"])},
        "ls": {"last": ls, "delta_pct": ls_d, "pct_7d": _pct(ls_hist, ls), "z_7d": _z(ls_hist, ls)},
        "funding": {"last": fr, "mean_24h": statistics.mean(fr24) if fr24 else None,
                    "sum_24h": sum(fr24) if fr24 else None, "pct_7d": _pct(fr_hist, fr),
                    "hours_since": round((t - fr_t[fi]) / 3_600_000, 1) if fi is not None and fr_t else None},
        "liquidations": {"available": len(liq_t) > 0, "count_24h": sum(1 for x in liq_t if t - 24 * 3_600_000 <= x <= t) if liq_t else 0},
    }


def flow_feats(mb: List[dict], i: int, feat: dict) -> dict:
    b = mb[i]; mii = (feat.get("micro") or {}).get("indicators") or {}; mi = (feat.get("macro") or {}).get("indicators") or {}
    def ret(n): return (mb[i]["c"] / mb[i - n]["c"] - 1.0) if i >= n and mb[i - n]["c"] else None
    def cvd(n):
        qv = sum(mb[k]["qv"] for k in range(max(0, i - n + 1), i + 1)); tb = sum(mb[k]["tbq"] for k in range(max(0, i - n + 1), i + 1))
        return (2 * tb / qv - 1.0) if qv > 0 else None
    rng = b["h"] - b["l"]
    clv = (b["c"] - b["l"]) / rng if rng > 0 else None
    upper = (b["h"] - max(b["o"], b["c"])) / rng if rng > 0 else None
    lower = (min(b["o"], b["c"]) - b["l"]) / rng if rng > 0 else None
    body = abs(b["c"] - b["o"]) / rng if rng > 0 else None
    avgs = [mb[k]["qv"] / mb[k]["tr"] for k in range(max(0, i - 30), i) if mb[k]["tr"] > 0 and mb[k]["qv"] > 0]
    cur_avg = (b["qv"] / b["tr"]) if b["tr"] > 0 else None
    lt_z = None
    if cur_avg is not None and len(avgs) >= 10:
        mu = statistics.mean(avgs); sd = statistics.pstdev(avgs)
        lt_z = (cur_avg - mu) / sd if sd > 0 else None
    qvs = [mb[k]["qv"] for k in range(max(0, i - 30), i)]
    vol_z = ((b["qv"] - statistics.mean(qvs)) / statistics.pstdev(qvs)) if len(qvs) >= 10 and statistics.pstdev(qvs) > 0 else None
    rets = [math.log(mb[k]["c"] / mb[k - 1]["c"]) for k in range(max(1, i - 23), i + 1) if mb[k]["c"] > 0 and mb[k - 1]["c"] > 0]
    rv24 = statistics.pstdev(rets) if len(rets) >= 5 else None
    highs = [mb[k]["h"] for k in range(max(0, i - 23), i + 1)]; lows = [mb[k]["l"] for k in range(max(0, i - 23), i + 1)]
    rng24 = max(highs) - min(lows) if highs and lows else None
    range_pos = ((b["c"] - min(lows)) / rng24) if rng24 and rng24 > 0 else None
    c4, c8, c24 = cvd(4), cvd(8), cvd(24); r4, r8, r24 = ret(4), ret(8), ret(24)
    divergence = None
    if c8 is not None and r8 is not None and c8 != 0 and r8 != 0:
        divergence = "bull_div" if (r8 < 0 and c8 > 0) else ("bear_div" if (r8 > 0 and c8 < 0) else None)
    return {"ret": {"1": ret(1), "4": r4, "8": r8, "24": r24}, "taker": {"last": ((2 * b["tbq"] / b["qv"] - 1) if b["qv"] > 0 else None), "cvd_4": c4, "cvd_8": c8, "cvd_24": c24, "divergence_8": divergence},
            "large_trade": {"z": lt_z, "avg_quote": cur_avg}, "volume": {"z": vol_z, "participation": mi.get("volume_participation_ratio")},
            "candle": {"clv": clv, "upper": upper, "lower": lower, "body": body, "wick_skew": (lower - upper) if (lower is not None and upper is not None) else None},
            "volatility": {"rv24": rv24, "range24_atr": (rng24 / mii.get("atr")) if (rng24 and mii.get("atr")) else None, "range_pos": range_pos, "atr_micro": mii.get("atr"), "atr_macro": mi.get("atr")},
            "rsi": {"last": mii.get("rsi"), "trend": mii.get("trend_intensity")}, "trend": {"macro": mi.get("trend_intensity")}}


def build_ds(ds: dict) -> List[dict]:
    root = ds["root"]; sym = ds["sym"]; mb = bars(f"{root}/{sym}/history/{ds['micro']}.jsonl"); Mb = bars(f"{root}/{sym}/history/{ds['macro']}.jsonl")
    m_ts = [b["t"] for b in mb]; M_ts = [b["t"] for b in Mb]
    feats = {}
    for f in glob.glob(f"{root}/{sym}/feature/*.json"):
        try:
            d = json.load(open(f)); feats[int(d["ts"])] = d["features"]
        except Exception: pass
    tss = sorted(feats)
    recs = []
    for ts in tss:
        f = feats[ts]; mi = (f.get("macro") or {}).get("indicators") or {}; mii = (f.get("micro") or {}).get("indicators") or {}
        atr_m = float(mi.get("atr") or 0); atr_mi = float(mii.get("atr") or 0)
        i = bisect.bisect_right(m_ts, ts) - 1; j = bisect.bisect_right(M_ts, ts) - 1
        if i < 30 or j < 10: continue
        micro = mb[max(0, i - ds["mwin"] + 1):i + 1]
        macro_cur = Mb[max(0, j - ds["Mwin"] + 1):j + 1]
        macro_prior = Mb[max(0, j - 2 * ds["Mwin"] + 1):max(0, j - ds["Mwin"] + 1)]
        price = mb[i]["c"]
        zones = []
        try:
            if len(macro_cur) >= 30:
                p_cur, n_cur = vp_profile(macro_cur, atr_m)
                zones += zones_from_profile(p_cur, n_cur, atr_m, price, micro, "macro_current")
                if len(macro_prior) >= 30:
                    p_pr, n_pr = vp_profile(macro_prior, atr_m)
                    zones += zones_from_profile(p_pr, n_pr, atr_m, price, micro, "macro_prior")
                    evol = {"poc_shift_atr": round((float(p_cur["poc"]) - float(p_pr["poc"])) / atr_m, 2) if p_cur and p_pr else None,
                            "vah_shift_atr": round((float(p_cur["vah"]) - float(p_pr["vah"])) / atr_m, 2) if p_cur and p_pr else None,
                            "val_shift_atr": round((float(p_cur["val"]) - float(p_pr["val"])) / atr_m, 2) if p_cur and p_pr else None,
                            "va_width_chg_atr": round(((float(p_cur["vah"]) - float(p_cur["val"])) - (float(p_pr["vah"]) - float(p_pr["val"]))) / atr_m, 2),
                            "va_overlap": round(max(0.0, min(float(p_cur["vah"]), float(p_pr["vah"])) - max(float(p_cur["val"]), float(p_pr["val"]))) / max(1e-9, float(p_cur["vah"]) - float(p_cur["val"])), 2),
                            "price_vs_va": "above" if price > float(p_cur["vah"]) else ("below" if price < float(p_cur["val"]) else "inside")}
                else:
                    evol = None
            else:
                evol = None
            # micro current nodes from feature (ATR-width zones)
            mstruct = (f.get("micro") or {}).get("structure") or {}
            for kind, key in (("HVN", "hvn"), ("LVN", "lvn")):
                for n in (mstruct.get(key) or [])[:3]:
                    c = float(n.get("price") or 0); w = 0.25 * atr_mi
                    if c <= 0 or atr_mi <= 0: continue
                    zlo, zhi = c - w, c + w; touches = holds = breaks = 0; last_res = None
                    for b in micro[-60:]:
                        if b["l"] <= zhi and b["h"] >= zlo:
                            touches += 1
                            if b["c"] > zhi: holds += 1; last_res = "hold"
                            elif b["c"] < zlo: breaks += 1; last_res = "break"
                            else: last_res = "inside"
                    side = "support" if zhi < price else ("resistance" if zlo > price else "at_price")
                    zones.append({"type": kind, "source": "micro_current", "low": round(zlo, 6), "high": round(zhi, 6), "center": round(c, 6),
                                  "width_atr": 0.5, "strength": round(float(n.get("strength") or 0), 3), "volume_share": None, "side": side,
                                  "dist_atr": round((price - c) / atr_mi, 2), "touches": touches, "holds": holds, "breaks": breaks,
                                  "last_touch": last_res, "role": ("broken" if breaks > holds else side)})
        except Exception as e:  # noqa: BLE001
            evol = None; zones = zones or []
        sup = [z for z in zones if z["side"] == "support" and z["low"] < price]; res = [z for z in zones if z["side"] == "resistance" and z["high"] > price]
        ns = min(sup, key=lambda z: abs(price - z["high"])) if sup else None
        nr = min(res, key=lambda z: abs(z["low"] - price)) if res else None
        rec = {"dataset": ds["key"], "symbol": sym, "ts": ts, "price": price, "atr_macro": atr_m, "atr_micro": atr_mi,
               "vp": {"zones": zones, "evolution": evol,
                      "nearest_support": ns, "nearest_resistance": nr,
                      "support_count": len(sup), "resistance_count": len(res)},
               "flow": flow_feats(mb, i, f), "derived_series": derived_feats(root, sym, ts),
               "regime": f.get("regime") or {},
               "fwd": {h: ((mb[bisect.bisect_right(m_ts, ts + h * 3_600_000) - 1]["c"] / price - 1.0) if bisect.bisect_right(m_ts, ts + h * 3_600_000) - 1 > i else None) for h in HZ}}
        recs.append(rec)
    return recs


def zone_study(recs: List[dict], mb_by_key: Dict[str, Tuple[List[dict], List[int]]]) -> List[str]:
    L = ["## VP 支撑/阻力区事件研究（0-LLM，描述性）", "",
         "> 每个 ts 取最近的支撑/阻力区（现价到区边界距离 ≤1.0×macro ATR；micro 区用 micro ATR）；统计随后 4h/24h 内：是否跌破区间低点/突破区间高点、方向收益。分组：current/prior（macro 当前/前窗）、micro；强度、触碰次数。**仅描述，不是策略回测**。", ""]
    agg = {}
    for r in recs:
        key = r["dataset"]; mb, m_ts = mb_by_key[key]; i = bisect.bisect_right(m_ts, r["ts"]) - 1; price = r["price"]
        for side, z, field in (("support", r["vp"]["nearest_support"], "low"), ("resistance", r["vp"]["nearest_resistance"], "high")):
            if not z: continue
            atr = r["atr_micro"] if z["source"] == "micro_current" else r["atr_macro"]
            if not atr or abs(z[field] - price) / atr > 1.0: continue
            for h in HZ:
                k_end = bisect.bisect_right(m_ts, r["ts"] + h * 3_600_000) - 1
                if k_end <= i: continue
                fwd = mb[k_end]["c"] / price - 1.0
                lows = [mb[k]["l"] for k in range(i + 1, k_end + 1)]; highs = [mb[k]["h"] for k in range(i + 1, k_end + 1)]
                if side == "support":
                    held = min(lows) >= z["low"]; ret = fwd
                else:
                    held = max(highs) <= z["high"]; ret = -fwd
                bucket = f"{side}|{z['source']}|{h}h"
                for b in (bucket, f"{side}|ALL|{h}h"):
                    a = agg.setdefault(b, {"n": 0, "held": 0, "pos": 0, "rets": []})
                    a["n"] += 1; a["held"] += int(held); a["pos"] += int(ret > 0); a["rets"].append(ret)
    base = {}
    for r in recs:
        mb, m_ts = mb_by_key[r["dataset"]]; i = bisect.bisect_right(m_ts, r["ts"]) - 1
        for h in HZ:
            k_end = bisect.bisect_right(m_ts, r["ts"] + h * 3_600_000) - 1
            if k_end > i:
                base.setdefault(h, []).append(mb[k_end]["c"] / r["price"] - 1.0)
    L += ["| 组 | n | 守住区边界% | 方向为正% | 方向平均收益% |", "|---|---:|---:|---:|---:|"]
    for k in sorted(agg, key=lambda x: (x.split("|")[0], x.split("|")[2] != "4h", x.split("|")[1])):
        a = agg[k]; L.append(f"| {k} | {a['n']} | {100*a['held']/a['n']:.1f}% | {100*a['pos']/a['n']:.1f}% | {100*statistics.mean(a['rets']):+.3f}% |")
    for h in HZ:
        if h in base: L.append(f"\n- 基准（全部 ts 的 {h}h 平均收益）：{100*statistics.mean(base[h]):+.3f}%（n={len(base[h])}）；正收益占比 {100*sum(1 for x in base[h] if x>0)/len(base[h]):.1f}%")
    return L


def corr_report(recs: List[dict], label: str) -> List[str]:
    # 连续变量 vs 未来 4h/24h 收益 & |收益| 的相关性（描述性）
    vars_ = {
        "oi_delta24": lambda r: (r["derived_series"]["oi"]["delta_pct"].get("24")),
        "oi_delta4": lambda r: (r["derived_series"]["oi"]["delta_pct"].get("4")),
        "ls_last": lambda r: (r["derived_series"]["ls"]["last"]),
        "funding_last": lambda r: (r["derived_series"]["funding"]["last"]),
        "cvd8": lambda r: r["flow"]["taker"]["cvd_8"],
        "large_trade_z": lambda r: r["flow"]["large_trade"]["z"],
        "wick_skew": lambda r: r["flow"]["candle"]["wick_skew"],
        "rv24": lambda r: r["flow"]["volatility"]["rv24"],
        "range_pos": lambda r: r["flow"]["volatility"]["range_pos"],
        "rsi": lambda r: r["flow"]["rsi"]["last"],
    }
    rows = []
    for name, fn in vars_.items():
        for h in HZ:
            xs, ys, ya = [], [], []
            for r in recs:
                f = r["fwd"].get(h)
                if f is None: continue
                x = fn(r)
                if x is None or not math.isfinite(x): continue
                xs.append(x); ys.append(f); ya.append(abs(f))
            if len(xs) >= 30:
                def corr(a, b):
                    ma, mb_ = statistics.mean(a), statistics.mean(b); sa = statistics.pstdev(a); sb = statistics.pstdev(b)
                    return (sum((u - ma) * (v - mb_) for u, v in zip(a, b)) / (len(a) * sa * sb)) if sa > 0 and sb > 0 else 0.0
                rows.append((name, h, len(xs), round(corr(xs, ys), 3), round(corr(xs, ya), 3)))
    L = [f"**{label}：连续变量与未来收益/Abs 收益的 Pearson 相关（n≥30；仅描述，非扣费收益）**", "", "| 变量 | h | n | r(ret) | r(|ret|) |", "|---|---:|---:|---:|---:|"]
    for x in rows:
        if abs(x[3]) >= 0.04 or abs(x[4]) >= 0.04:
            L.append(f"| {x[0]} | {x[1]}h | {x[2]} | {x[3]:+.3f} | {x[4]:+.3f} |")
    return L


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="/tmp/distill_v2")
    ap.add_argument("--report", default="docs/notes/exp-distill-v2.md")
    ap.add_argument("--only", default="")
    args = ap.parse_args(argv)
    outdir = Path(args.out_dir); outdir.mkdir(parents=True, exist_ok=True)
    L = ["# 蒸馏 v2 原型：VP 支撑/阻力区 + derived 序列 + flow/micro（侧车数据，0-LLM）", "",
         "> 2026-12-17 · `scripts/distill_v2_probe.py`。**不改 legacy feature/key**；侧车 `distill_v2`；原始数据全部来自现有 history/derived；每 dataset 存 `/tmp/distill_v2/<key>.jsonl.gz`。", ""]
    all_recs = {}
    mb_by_key = {}
    for ds in DS:
        if args.only and ds["key"] not in args.only.split(","):
            continue
        if not Path(ds["root"], ds["sym"], "history", f"{ds['micro']}.jsonl").exists():
            continue
        recs = build_ds(ds)
        if not recs: continue
        all_recs[ds["key"]] = recs
        mb = bars(f"{ds['root']}/{ds['sym']}/history/{ds['micro']}.jsonl"); mb_by_key[ds["key"]] = (mb, [b["t"] for b in mb])
        with gzip.open(outdir / f"{ds['key']}.jsonl.gz", "wt", encoding="utf-8") as fh:
            for r in recs:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        n = len(recs); nz = [len(r["vp"]["zones"]) for r in recs]
        cov = {k: sum(1 for r in recs if r["derived_series"][k].get("last") not in (None,)) for k in ("oi", "ls", "funding")}
        L += [f"## {ds['key']}（{ds['root']} / {ds['sym']}；ts={n}）", "",
              f"- 平均 zones/ts={statistics.mean(nz):.1f}；nearest support/resistance 覆盖={sum(1 for r in recs if r['vp']['nearest_support'])/n*100:.0f}%/{sum(1 for r in recs if r['vp']['nearest_resistance'])/n*100:.0f}%；derived last 覆盖 OI/LS/funding={cov['oi']}/{cov['ls']}/{cov['funding']}；liquidations available={recs[0]['derived_series']['liquidations']['available']}",
              f"- flow 字段覆盖：cvd_8={sum(1 for r in recs if r['flow']['taker']['cvd_8'] is not None)/n*100:.0f}%，large_trade_z={sum(1 for r in recs if r['flow']['large_trade']['z'] is not None)/n*100:.0f}%，wick={sum(1 for r in recs if r['flow']['candle']['wick_skew'] is not None)/n*100:.0f}%，rv24={sum(1 for r in recs if r['flow']['volatility']['rv24'] is not None)/n*100:.0f}%", ""]
        L += zone_study(recs, {ds["key"]: mb_by_key[ds["key"]]})
        L.append("")
        L += corr_report(recs, ds["key"])
        L.append("")
        # sample
        Path("docs/notes/evidence").mkdir(parents=True, exist_ok=True)
        Path(f"docs/notes/evidence/distill-v2-sample-{ds['key']}.json").write_text(json.dumps(recs[len(recs)//2], ensure_ascii=False, indent=1), encoding="utf-8")
    Path(args.report).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("written", args.report, "datasets", list(all_recs), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
