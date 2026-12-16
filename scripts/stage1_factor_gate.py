#!/usr/bin/env python3
"""阶段 1（0 LLM）：主分支 Sniper 因子映射 → 单因子诊断 + pre-LLM Gate 反事实。

只读；不写数据/配置；输出 docs/notes/exp-stage1-factor-gate.md。
因子阈值一律用「数据集内分位数」（不照搬 main 硬编码）；方向/收益/扣费/周窗/OOS 同口径。
"""
from __future__ import annotations

import argparse
import bisect
import glob
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FEE_RT = 0.002
HZ = [1, 4, 24]
DATASETS = [
    {"key": "btc_29d", "name": "BTC 29.4d（主根；15m/1h；30m 网格）", "root": "backtest", "sym": "BTCUSDT", "micro": "15m", "macro": "1h", "use_dec": True},
    {"key": "xaut_29d", "name": "XAUT 29.4d（主根；15m/1h；30m 网格）", "root": "backtest", "sym": "XAUTUSDT", "micro": "15m", "macro": "1h", "use_dec": True},
    {"key": "btc_60d", "name": "BTC 60d shadow（15m/1h；30m 网格）", "root": "/tmp/bs_shadow", "sym": "BTCUSDT", "micro": "15m", "macro": "1h", "use_dec": False},
    {"key": "btc_180d", "name": "BTC 180d 1h_4h shadow（1h/4h；4h 网格）", "root": "/tmp/bs_1h_4h_legacy", "sym": "BTCUSDT", "micro": "1h", "macro": "4h", "use_dec": False},
    {"key": "xaut_180d", "name": "XAUT 180d 1h_4h shadow（1h/4h；4h 网格）", "root": "/tmp/bs_xaut_1h_4h", "sym": "XAUTUSDT", "micro": "1h", "macro": "4h", "use_dec": False},
]
WEIGHTS = {
    "cvd_momentum": 0.65, "cvd_divergence": 0.70, "large_trade": 0.55, "volatility_surge": 0.55,
    "boundary_fade": 0.50, "vp_breakout": 0.50, "vp_poc_side": 0.50, "range_fade": 0.50,
    "wick_momentum": 0.50, "trend_regime": 0.65, "ema_macro_9_50": 0.55,
    "positioning_extreme": 0.50, "rev_4h": 0.55, "rev_24h": 0.55,
}
SOURCES = {
    "cvd_momentum": "flow", "cvd_divergence": "flow", "large_trade": "flow", "volatility_surge": "flow",
    "boundary_fade": "structure", "vp_breakout": "structure", "vp_poc_side": "structure", "range_fade": "structure",
    "wick_momentum": "structure", "trend_regime": "trend", "ema_macro_9_50": "trend",
    "positioning_extreme": "positioning", "rev_4h": "meanrev", "rev_24h": "meanrev",
}


def _latest(pattern: str) -> Dict[int, dict]:
    out: Dict[int, dict] = {}
    for f in glob.glob(pattern):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        ts = int(d.get("ts") or 0)
        if ts and (ts not in out or str(d.get("created_at") or "") > str(out[ts].get("created_at") or "")):
            out[ts] = d
    return out


def _bars(path: str) -> List[dict]:
    rows = []
    for line in open(path, encoding="utf-8"):
        b = json.loads(line)
        rows.append({"t": int(b["open_time"]), "o": float(b["open"]), "h": float(b["high"]), "l": float(b["low"]),
                     "c": float(b["close"]), "qv": float(b.get("quote_volume") or 0.0),
                     "tbq": float(b.get("taker_buy_quote") or 0.0), "tr": int(b.get("trades") or 0)})
    rows.sort(key=lambda x: x["t"])
    return rows


def _q(vals: List[float], p: float) -> float:
    xs = sorted(v for v in vals if v is not None)
    if not xs:
        return 0.0
    pos = min(len(xs) - 1, max(0, int(p * (len(xs) - 1))))
    return xs[pos]


def _sign(x: Optional[float]) -> Optional[int]:
    if x is None or not math.isfinite(x) or x == 0:
        return None
    return 1 if x > 0 else -1


def _levels(s: dict) -> List[float]:
    out = []
    for k in ("poc", "vah", "val"):
        if s.get(k):
            out.append(float(s[k]))
    for n in (s.get("hvn") or []) + (s.get("lvn") or []):
        if isinstance(n, dict) and n.get("price"):
            out.append(float(n["price"]))
    return out


def build_rows(ds: dict) -> Tuple[List[dict], dict, Dict[int, float], List[dict]]:
    root, sym, micro = ds["root"], ds["sym"], ds["micro"]
    feats = _latest(f"{root}/{sym}/feature/*.json")
    mb = _bars(f"{root}/{sym}/history/{micro}.jsonl")
    m_ts = [b["t"] for b in mb]; m_idx = {b["t"]: i for i, b in enumerate(mb)}
    closes = {b["t"]: b["c"] for b in mb}
    if ds["use_dec"]:
        decs = _latest(f"{root}/{sym}/decision/*.json")
        tss = sorted(t for t in decs if t in feats and t in m_idx)
    else:
        step = 30 * 60_000 if ds["micro"] == "15m" else 4 * 3_600_000
        tss = sorted(t for t in feats if t in m_idx and t % step == 0)
    rows = []
    for ts in tss:
        fi = feats[ts].get("features") or {}
        mac = fi.get("macro") or {}; mic = fi.get("micro") or {}
        mi = mac.get("indicators") or {}; mii = mic.get("indicators") or {}
        ms = mac.get("structure") or {}
        i = m_idx[ts]
        b = mb[i]
        info = {"ts": ts, "i": i, "price": b["c"], "atr_micro": float(mii.get("atr") or 0), "atr_macro": float(mi.get("atr") or 0),
                "mac": mac, "mic": mic, "mi": mi, "mii": mii, "ms": ms, "reg": fi.get("regime") or {}, "derived": fi.get("derived") or {}}
        # raw-derived
        bar = mb[i]
        rng = bar["h"] - bar["l"]
        info["clv"] = ((bar["c"] - bar["l"]) / rng) if rng > 0 else None
        info["ret1"] = (bar["c"] / mb[i - 1]["c"] - 1.0) if i >= 1 and mb[i - 1]["c"] else None
        info["ret4"] = (bar["c"] / mb[i - 4]["c"] - 1.0) if i >= 4 and mb[i - 4]["c"] else None
        info["ret24"] = (bar["c"] / mb[i - 24]["c"] - 1.0) if i >= 24 and mb[i - 24]["c"] else None
        # 4-bar CVD proxy (taker imbalance weighted)
        qv4 = sum(mb[k]["qv"] for k in range(max(0, i - 3), i + 1))
        tbq4 = sum(mb[k]["tbq"] for k in range(max(0, i - 3), i + 1))
        info["cvd4"] = ((2 * tbq4 / qv4) - 1.0) if qv4 > 0 else None
        # large trade z (avg trade size over prior 30 bars)
        avgs = []
        for k in range(max(0, i - 30), i):
            if mb[k]["tr"] > 0 and mb[k]["qv"] > 0:
                avgs.append(mb[k]["qv"] / mb[k]["tr"])
        cur_avg = (bar["qv"] / bar["tr"]) if bar["tr"] > 0 else None
        if cur_avg is not None and len(avgs) >= 5:
            mu = statistics.mean(avgs); sd = statistics.stdev(avgs)
            info["lt_z"] = ((cur_avg - mu) / sd) if sd > 0 else None
        else:
            info["lt_z"] = None
        info["bar_imb"] = ((2 * bar["tbq"] / bar["qv"]) - 1.0) if bar["qv"] > 0 else None
        info["cvd"] = float(mii.get("cvd_intensity_ratio") or 0.0)
        info["fwd"] = {}
        for h in HZ:
            tgt = ts + h * 3_600_000
            c1 = closes.get(tgt)
            info["fwd"][h] = (c1 / b["c"] - 1.0) if c1 else None
        rows.append(info)
    # quantile thresholds (dataset-specific, pre-registered top 20% / 10% / 80%)
    q = {
        "abs_cvd": _q([abs(r["cvd"]) for r in rows], 0.80),
        "abs_cvd4": _q([abs(r["cvd4"]) for r in rows if r["cvd4"] is not None], 0.80),
        "q_cvd4_95": _q([abs(r["cvd4"]) for r in rows if r["cvd4"] is not None], 0.95),
        "abs_ret4": _q([abs(r["ret4"]) for r in rows if r["ret4"] is not None], 0.60),
        "abs_ret24": _q([abs(r["ret24"]) for r in rows if r["ret24"] is not None], 0.70),
        "vol_exp": _q([float(r["mi"].get("volatility_expansion_index") or 0) for r in rows], 0.80),
        "q_vol_exp_95": _q([float(r["mi"].get("volatility_expansion_index") or 0) for r in rows], 0.95),
        "ls_hi": _q([float((r["derived"].get("long_short_ratio") or {}).get("last") or 0) for r in rows if (r["derived"].get("long_short_ratio") or {}).get("last")], 0.90),
        "ls_lo": _q([float((r["derived"].get("long_short_ratio") or {}).get("last") or 0) for r in rows if (r["derived"].get("long_short_ratio") or {}).get("last")], 0.10),
        "fr_hi": _q([float((r["derived"].get("funding_rate") or {}).get("last") or 0) for r in rows if (r["derived"].get("funding_rate") or {}).get("last") is not None], 0.90),
        "fr_lo": _q([float((r["derived"].get("funding_rate") or {}).get("last") or 0) for r in rows if (r["derived"].get("funding_rate") or {}).get("last") is not None], 0.10),
    }
    return rows, q, closes, mb


def factor_signals(r: dict, q: dict) -> Dict[str, Tuple[Optional[int], float]]:
    """返回 {factor: (direction ±1/None, strength 0..1)}；阈值=数据集分位/2σ。"""
    sig: Dict[str, Tuple[Optional[int], float]] = {}
    p = r["price"]; atr = r["atr_micro"]; ms = r["ms"]; mi = r["mi"]; mii = r["mii"]; reg = r["reg"]
    vah, val, poc = ms.get("vah"), ms.get("val"), ms.get("poc")
    # FLOW
    s = _sign(r["cvd"]); st = min(1.0, abs(r["cvd"]) / (q["abs_cvd"] * 1.5)) if q["abs_cvd"] else 0.0
    sig["cvd_momentum"] = (s, st) if s and abs(r["cvd"]) >= q["abs_cvd"] else (None, 0.0)
    c4 = r["cvd4"]; r4 = r["ret4"]
    if c4 is not None and r4 is not None and q["abs_cvd4"] and abs(c4) >= q["abs_cvd4"] and _sign(c4) and _sign(r4) and _sign(c4) != _sign(r4) and abs(r4) >= q["abs_ret4"]:
        sig["cvd_divergence"] = (_sign(c4), min(1.0, abs(c4) / q["q_cvd4_95"]))
    else:
        sig["cvd_divergence"] = (None, 0.0)
    z = r["lt_z"]; bi = r["bar_imb"]
    if z is not None and z >= 2.0 and bi is not None and _sign(bi):
        sig["large_trade"] = (_sign(bi), min(1.0, z / 4.0))
    else:
        sig["large_trade"] = (None, 0.0)
    ve = float(mi.get("volatility_expansion_index") or 0)
    sv = _sign(r["cvd"])
    sig["volatility_surge"] = (sv, min(1.0, ve / q["q_vol_exp_95"])) if sv and ve >= q["vol_exp"] else (None, 0.0)
    # STRUCTURE
    if vah and val and atr > 0:
        d_vah = abs(p - float(vah)) / atr; d_val = abs(p - float(val)) / atr
        if d_vah <= 0.5 and d_vah <= d_val:
            sig["boundary_fade"] = (-1, max(0.0, 1.0 - d_vah / 0.5))
        elif d_val <= 0.5:
            sig["boundary_fade"] = (1, max(0.0, 1.0 - d_val / 0.5))
        else:
            sig["boundary_fade"] = (None, 0.0)
        if p > float(vah):
            sig["vp_breakout"] = (1, min(1.0, (p - float(vah)) / (0.5 * atr)))
        elif p < float(val):
            sig["vp_breakout"] = (-1, min(1.0, (float(val) - p) / (0.5 * atr)))
        else:
            sig["vp_breakout"] = (None, 0.0)
    else:
        sig["boundary_fade"] = sig["vp_breakout"] = (None, 0.0)
    sig["vp_poc_side"] = (_sign(p - float(poc)), 1.0) if poc else (None, 0.0)
    if vah and val and poc and val < p < vah:
        sig["range_fade"] = ((1 if p < float(poc) else -1), min(1.0, abs(p - float(poc)) / max(1e-9, (float(vah) - float(val)) / 2)))
    else:
        sig["range_fade"] = (None, 0.0)
    clv = r["clv"]
    sig["wick_momentum"] = ((1 if clv >= 0.7 else (-1 if clv <= 0.3 else None)), min(1.0, abs(clv - 0.5) / 0.5) if clv is not None and abs(clv - 0.5) >= 0.2 else 0.0)
    # TREND
    ti = float(mi.get("trend_intensity") or 0.0)
    sig["trend_regime"] = ((_sign(ti) or 1), min(1.0, abs(ti) / 0.4)) if reg.get("IS_TREND") or reg.get("IS_TREND_STRONG") else (None, 0.0)
    e = mi.get("ema") or {}
    e9, e50 = e.get("9"), e.get("50")
    sig["ema_macro_9_50"] = (_sign(float(e9) - float(e50)), min(1.0, abs(float(e9) - float(e50)) / max(1e-9, r["atr_macro"]))) if e9 and e50 else (None, 0.0)
    # POSITIONING (contrarian on LS/funding extremes)
    d = r["derived"]; ls = (d.get("long_short_ratio") or {}).get("last"); fr = (d.get("funding_rate") or {}).get("last")
    dirs = []
    if ls is not None:
        if ls >= q["ls_hi"]:
            dirs.append(-1)
        elif ls <= q["ls_lo"]:
            dirs.append(1)
    if fr is not None:
        if fr >= q["fr_hi"]:
            dirs.append(-1)
        elif fr <= q["fr_lo"]:
            dirs.append(1)
    sig["positioning_extreme"] = (dirs[0], 1.0) if dirs and len(set(dirs)) == 1 else (None, 0.0)
    # MEAN REVERSION
    sig["rev_4h"] = (-_sign(r["ret4"]), 1.0) if r["ret4"] is not None and abs(r["ret4"]) >= q["abs_ret4"] and _sign(r["ret4"]) else (None, 0.0)
    sig["rev_24h"] = (-_sign(r["ret24"]), 1.0) if r["ret24"] is not None and abs(r["ret24"]) >= q["abs_ret24"] and _sign(r["ret24"]) else (None, 0.0)
    return sig


def _boot(pnls, n=2000, seed=7):
    if not pnls:
        return {"lo": None, "hi": None, "p": None}
    import random
    rng = random.Random(seed); m = len(pnls); vals = []
    for _ in range(n):
        vals.append(sum(pnls[rng.randrange(m)] for _ in range(m)))
    vals.sort()
    return {"lo": round(vals[int(0.025 * n)], 2), "hi": round(vals[int(0.975 * n) - 1], 2), "p": round(sum(1 for x in vals if x > 0) / n, 3)}


def eval_sig(rows, sigs, h):
    vals = []
    for r, sg in zip(rows, sigs):
        s = sg["dir"]; ret = r["fwd"][h]
        if s is not None and ret is not None:
            vals.append((s, ret, r["ts"], r))
    if not vals:
        return None
    acl = [v for v in vals if (v[0] > 0) == (v[1] > 0)]
    sret = [v[0] * v[1] for v in vals]
    base = [r["fwd"][h] for r in rows if r["fwd"][h] is not None]
    up = sum(1 for x in base if x > 0) / len(base) if base else 0
    major = max(up, 1 - up)
    mid = len(vals) // 2
    def net(vs): return (statistics.mean([v[0] * v[1] for v in vs]) - FEE_RT) if vs else None
    weeks = defaultdict(list)
    t0 = min(r["ts"] for r in rows)
    for s, ret, ts, _ in vals:
        weeks[int((ts - t0) // (7 * 86_400_000))].append(s * ret - FEE_RT)
    wm = [statistics.mean(v) for v in weeks.values()]
    return {"n": len(vals), "acc": len(acl) / len(vals), "major": major, "excess": len(acl) / len(vals) - major,
            "signed": statistics.mean(sret), "net": statistics.mean(sret) - FEE_RT,
            "net_h1": net(vals[:mid]), "net_h2": net(vals[mid:]),
            "weeks": len(wm), "wpos": (sum(1 for x in wm if x > 0) / len(wm)) if wm else None, "wmean": statistics.mean(wm) if wm else None}


SPARSE = {"cvd_momentum", "cvd_divergence", "large_trade", "volatility_surge", "boundary_fade",
          "vp_breakout", "trend_regime", "positioning_extreme"}


def gate(rows, sigs, threshold=0.34, min_active_nt=3, min_active_tr=1, min_sources=0,
         factor_set=None, conf_quantile=None):
    raw = []
    for r, sg in zip(rows, sigs):
        use = sg if factor_set is None else {k: v for k, v in sg.items() if k in factor_set}
        s_up = 0.0; s_dn = 0.0; act_up = 0; act_dn = 0; src_up = set(); src_dn = set()
        for k, (d, st) in use.items():
            if d is None or st <= 0:
                continue
            w = WEIGHTS.get(k, 0.5) * st
            if d > 0:
                s_up = 1 - (1 - s_up) * (1 - w); act_up += 1; src_up.add(SOURCES.get(k, k))
            else:
                s_dn = 1 - (1 - s_dn) * (1 - w); act_dn += 1; src_dn.add(SOURCES.get(k, k))
        d = 1 if s_up > s_dn else (-1 if s_dn > s_up else None)
        raw.append((r, d, max(s_up, s_dn), act_up if d and d > 0 else act_dn, len(src_up if d and d > 0 else src_dn)))
    if conf_quantile is not None:
        cs = sorted(x[2] for x in raw if x[1] is not None)
        threshold = _q(cs, conf_quantile) if cs else 1e9
    wakes = []
    for r, d, conf, act, nsrc in raw:
        if d is None:
            continue
        reg = r["reg"]
        if reg.get("IS_CHAOS"):
            mod, regime = 1.5, "chaos"
        elif reg.get("IS_SQUEEZING"):
            mod, regime = 0.75, "squeeze"
        elif reg.get("IS_TREND") or reg.get("IS_TREND_STRONG"):
            mod, regime = 0.85, "trend"
        else:
            mod, regime = 1.0, "ranging"
        need = min_active_tr if regime == "trend" else min_active_nt
        ok = conf >= threshold * (mod if conf_quantile is None else 1.0) and act >= need and nsrc >= min_sources
        if ok:
            wakes.append({"dir": d, "conf": conf, "regime": regime, "n": act, "src": nsrc, "ts": r["ts"]})
    return wakes


def _gate_old(rows, sigs, threshold=0.34, min_active_nt=3, min_active_tr=1, min_sources=0):
    wakes = []
    mods = []
    for r, sg in zip(rows, sigs):
        reg = r["reg"]; s_up = 0.0; s_dn = 0.0; act_up = 0; act_dn = 0; src_up = set(); src_dn = set()
        for k, (d, st) in sg.items():
            if d is None or st <= 0:
                continue
            w = WEIGHTS.get(k, 0.5) * st
            if d > 0:
                s_up = 1 - (1 - s_up) * (1 - w); act_up += 1; src_up.add(SOURCES.get(k, k))
            else:
                s_dn = 1 - (1 - s_dn) * (1 - w); act_dn += 1; src_dn.add(SOURCES.get(k, k))
        d = 1 if s_up > s_dn else (-1 if s_dn > s_up else None)
        conf = max(s_up, s_dn)
        if d is None:
            continue
        if reg.get("IS_CHAOS"):
            mod, regime = 1.5, "chaos"
        elif reg.get("IS_SQUEEZING"):
            mod, regime = 0.75, "squeeze"
        elif reg.get("IS_TREND") or reg.get("IS_TREND_STRONG"):
            mod, regime = 0.85, "trend"
        else:
            mod, regime = 1.0, "ranging"
        act = act_up if d > 0 else act_dn; nsrc = len(src_up if d > 0 else src_dn)
        need = min_active_tr if regime == "trend" else min_active_nt
        ok = conf >= threshold * mod and act >= need and nsrc >= min_sources
        if ok:
            wakes.append({"dir": d, "conf": conf, "regime": regime, "n": act, "src": nsrc, "ts": r["ts"]})
    return wakes


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/notes/exp-stage1-factor-gate.md")
    args = ap.parse_args(argv)
    L = ["# 阶段 1：Sniper 因子映射 → 单因子诊断 + pre-LLM Gate 反事实（0 LLM、只读）", "",
         "> 2026-12-17 · `scripts/stage1_factor_gate.py`。因子阈值=**数据集内分位**（不照搬 main 硬编码）；方向下注 net 扣 0.2% 往返；`excess`=准确率−多数方向 base；`h1/h2`=前后半段 OOS；`wpos`=按周正收益占比。",
         "> 因子：cvd_momentum/cvd_divergence/large_trade/volatility_surge（flow）；boundary_fade/vp_breakout/vp_poc_side/range_fade/wick_momentum（structure）；trend_regime/ema_macro_9_50（trend）；positioning_extreme（LS/funding 极值反向）；rev_4h/rev_24h（meanrev）。清算簇/leader_sync 暂缺（我们 liquidations 为空；跨品种未接）。", ""]
    all_out = {}
    for ds in DATASETS:
        if not Path(ds["root"], ds["sym"], "feature").is_dir():
            L += [f"## {ds['name']}\n\n> 数据缺失，跳过。\n"]; continue
        rows, q, closes, mb = build_rows(ds)
        if not rows:
            L += [f"## {ds['name']}\n\n> 无 rows。\n"]; continue
        sigs = [factor_signals(r, q) for r in rows]
        t0, t1 = rows[0]["ts"], rows[-1]["ts"]
        base = {}
        for h in HZ:
            v = [r["fwd"][h] for r in rows if r["fwd"][h] is not None]
            up = sum(1 for x in v if x > 0) / len(v) if v else 0
            base[h] = {"n": len(v), "up": up, "major": max(up, 1 - up), "mean": statistics.mean(v) if v else 0}
        L += [f"## {ds['name']}", "",
              f"> ts={len(rows)} · {t0}..{t1} · 区间涨跌 {(closes[rows[-1]['ts']]/closes[rows[0]['ts']]-1)*100:+.2f}% · base 多数方向 1h/4h/24h = {base[1]['major']*100:.1f}% / {base[4]['major']*100:.1f}% / {base[24]['major']*100:.1f}%", ""]
        # factor tables per horizon
        for h in (4, 24):
            L += [f"**单因子（horizon {h}h）**", "", "| 因子 | source | n | 覆盖% | 准确率% | excess(pp) | 扣费后% | h1 net% | h2 net% | 周均net% | 正周% |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
            for f in WEIGHTS:
                sg = [{"dir": x[f][0]} for x in sigs]
                st = eval_sig(rows, sg, h)
                if not st:
                    continue
                L.append(f"| {f} | {SOURCES.get(f,'')} | {st['n']} | {100*st['n']/len(rows):.0f}% | {st['acc']*100:.1f}% | {st['excess']*100:+.1f} | {st['net']*100:+.2f}% | {((st['net_h1'] or 0)*100):+.2f}% | {((st['net_h2'] or 0)*100):+.2f}% | {((st['wmean'] or 0)*100):+.2f}% | {(st['wpos'] or 0)*100:.0f}% |")
            L.append("")
        # gate counterfactuals
        L += ["**Gate 反事实（主分支风格：confluence + regime 阈值 + 活跃数/来源；gate 决定何时调 LLM/下单）**", "",
              "| 配置 | wakes | wake% | 方案：准确率%(4h/24h) | 方向净%(4h/24h) | excess(pp,4h/24h) | 周均net%(4h) | 正周%(4h) |", "|---|---:|---:|---|---|---|---:|---:|"]
        configs = [
            ("G1: th=0.34, act>=1, src>=0", dict(threshold=0.34, min_active_nt=1, min_active_tr=1, min_sources=0)),
            ("G2: th=0.34, act>=2, src>=0", dict(threshold=0.34, min_active_nt=2, min_active_tr=2, min_sources=0)),
            ("G3: main-style th=0.34, act>=3/1", dict(threshold=0.34, min_active_nt=3, min_active_tr=1, min_sources=0)),
            ("G4: th=0.25, act>=2, src>=2", dict(threshold=0.25, min_active_nt=2, min_active_tr=2, min_sources=2)),
            ("G5: th=0.45, act>=2, src>=2", dict(threshold=0.45, min_active_nt=2, min_active_tr=2, min_sources=2)),
            ("G6: top20% conf, act>=2", dict(min_active_nt=2, min_active_tr=2, conf_quantile=0.80)),
            ("G7: top10% conf, act>=2", dict(min_active_nt=2, min_active_tr=2, conf_quantile=0.90)),
            ("G8: sparse, th=0.34, act>=2", dict(threshold=0.34, min_active_nt=2, min_active_tr=2, factor_set=SPARSE)),
            ("G9: sparse top10% conf, act>=2", dict(min_active_nt=2, min_active_tr=2, factor_set=SPARSE, conf_quantile=0.90)),
            ("G10: sparse th=0.45, act>=2, src>=2", dict(threshold=0.45, min_active_nt=2, min_active_tr=2, min_sources=2, factor_set=SPARSE)),
        ]
        gate_results = {}
        for label, kw in configs:
            wakes = gate(rows, sigs, **kw)
            by_ts = {w["ts"]: w["dir"] for w in wakes}
            res = {}
            for h in (4, 24):
                vals = [(by_ts[r["ts"]], r["fwd"][h]) for r in rows if r["ts"] in by_ts and r["fwd"][h] is not None]
                if not vals:
                    res[h] = None; continue
                acc = sum(1 for s, ret in vals if (s > 0) == (ret > 0)) / len(vals)
                net = statistics.mean([s * ret for s, ret in vals]) - FEE_RT
                wks = defaultdict(list); t00 = min(r["ts"] for r in rows)
                for s, ret in vals:
                    pass
                for r in rows:
                    if r["ts"] in by_ts and r["fwd"][h] is not None:
                        wks[int((r["ts"] - t00) // (7 * 86_400_000))].append(by_ts[r["ts"]] * r["fwd"][h] - FEE_RT)
                wm = [statistics.mean(v) for v in wks.values()]
                res[h] = {"n": len(vals), "acc": acc, "net": net, "excess": acc - base[h]["major"], "wmean": statistics.mean(wm) if wm else 0, "wpos": sum(1 for x in wm if x > 0) / len(wm) if wm else 0}
            gate_results[label] = (len(wakes), res)
            r4, r24 = res[4] or {}, res[24] or {}
            L.append(f"| {label} | {len(wakes)} | {100*len(wakes)/max(1,len(rows)):.1f}% | {r4.get('acc',0)*100:.1f}% / {r24.get('acc',0)*100:.1f}% | {(r4.get('net',0))*100:+.2f}% / {(r24.get('net',0))*100:+.2f}% | {r4.get('excess',0)*100:+.1f} / {r24.get('excess',0)*100:+.1f} | {(r4.get('wmean') or 0)*100:+.2f}% | {(r4.get('wpos') or 0)*100:.0f}% |")
        L.append("")
        # also ensemble always-on (all ts with any directional factor, majority weighted) for reference
        all_sigs = []
        for r, sg in zip(rows, sigs):
            s_up = 0.0; s_dn = 0.0
            for k, (d, st) in sg.items():
                if d is None or st <= 0: continue
                w = WEIGHTS.get(k, 0.5) * st
                if d > 0: s_up = 1 - (1 - s_up) * (1 - w)
                else: s_dn = 1 - (1 - s_dn) * (1 - w)
            all_sigs.append({"dir": (1 if s_up > s_dn else (-1 if s_dn > s_up else None)), "conf": max(s_up, s_dn)})
        L += ["**参考：全 ts 无 gate 的因子 ensemble（任何方向，按权重多数；用于对比 gate 的筛选效果）**", ""]
        for h in (4, 24):
            st = eval_sig(rows, all_sigs, h)
            if st:
                L.append(f"- {h}h：n={st['n']}（覆盖 {100*st['n']/len(rows):.0f}%）· 准确率 {st['acc']*100:.1f}%（excess {st['excess']*100:+.1f}pp）· 扣费后 {st['net']*100:+.2f}% · h1/h2 {((st['net_h1'] or 0)*100):+.2f}/{(st['net_h2'] or 0)*100:+.2f}% · 周均 {(st['wmean'] or 0)*100:+.2f}%")
        L.append("")
        all_out[ds["key"]] = {"rows": len(rows), "gate": {k: {"wakes": v[0]} for k, v in gate_results.items()}}
    Path(args.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("written", args.out, "|", json.dumps(all_out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
