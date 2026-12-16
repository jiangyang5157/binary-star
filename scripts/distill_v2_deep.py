#!/usr/bin/env python3
"""蒸馏 v2 深化诊断（0-LLM，只读 /tmp/distill_v2 + raw bars）：
1) VP 支撑/阻力区：按 source/强度/触碰/宽度/前后半段分组；与「置换安慰剂」（另一个事件的相对距离+宽度放到当前价）对照。
2) derived/flow 条件价值：LS / OI delta24 / rv24 / cvd8 / funding / large_trade 高低分位 → 未来 24h 收益与 |收益|；跨数据集 + 前后半段一致性。
"""
from __future__ import annotations

import bisect, gzip, json, math, statistics, sys
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
DS = [
    {"key": "btc_29d", "root": "backtest", "sym": "BTCUSDT", "micro": "15m"},
    {"key": "xaut_29d", "root": "backtest", "sym": "XAUTUSDT", "micro": "15m"},
    {"key": "btc_60d", "root": "/tmp/bs_shadow", "sym": "BTCUSDT", "micro": "15m"},
    {"key": "btc_180d", "root": "/tmp/bs_1h_4h_legacy", "sym": "BTCUSDT", "micro": "1h"},
    {"key": "xaut_180d", "root": "/tmp/bs_xaut_1h_4h", "sym": "XAUTUSDT", "micro": "1h"},
]
H = 24


def bars(path: str) -> List[dict]:
    out = []
    for l in open(path, encoding="utf-8"):
        b = json.loads(l)
        out.append({"t": int(b["open_time"]), "h": float(b["high"]), "l": float(b["low"]), "c": float(b["close"])})
    out.sort(key=lambda x: x["t"]); return out


def med(xs):
    xs = sorted(x for x in xs if x is not None)
    return xs[len(xs) // 2] if xs else 0.0


def path_at(mb, m_ts, i, ts):
    k = bisect.bisect_right(m_ts, ts + H * 3_600_000) - 1
    if k <= i:
        return None
    return {"lows": [mb[j]["l"] for j in range(i + 1, k + 1)], "highs": [mb[j]["h"] for j in range(i + 1, k + 1)],
            "closes": [mb[j]["c"] for j in range(i + 1, k + 1)]}


def eval_geo(price, side, lo, hi, path):
    if side == "support":
        held = min(path["closes"]) > lo; held_w = min(path["lows"]) >= lo
        fwd = path["closes"][-1] / price - 1.0
    else:
        held = max(path["closes"]) < hi; held_w = max(path["highs"]) <= hi
        fwd = -(path["closes"][-1] / price - 1.0)
    return {"held": held, "held_w": held_w, "pos": fwd > 0, "fwd": fwd}


def main():
    L = ["# 蒸馏 v2 深化诊断（0-LLM）：VP 区/置换安慰剂 + derived/flow 条件价值", "",
         "> 2026-12-17 · `scripts/distill_v2_deep.py`；只读 `/tmp/distill_v2` + raw bars。H=24h；**描述性研究，非策略回测、未扣费**。",
         "> 安慰剂（置换）：取同一数据集同 side 另一个事件的「相对距离 d + 宽度 w」，放到当前价上算守住/方向；其边际几何分布与真实 zone 相同，若真实 zone 位置有 S/R 信息，应显著优于置换。", ""]
    recs_by = {}
    for ds in DS:
        p = Path(f"/tmp/distill_v2/{ds['key']}.jsonl.gz")
        if not p.exists(): continue
        recs = [json.loads(l) for l in gzip.open(p, "rt", encoding="utf-8") if l.strip()]
        mb = bars(f"{ds['root']}/{ds['sym']}/history/{ds['micro']}.jsonl"); m_ts = [b["t"] for b in mb]
        recs_by[ds["key"]] = (ds, recs, mb, m_ts)
    L += ["## 1. VP 支撑/阻力区：分组 + 置换安慰剂对照（24h）", "",
          "> 事件=最近 support/resistance 且距边界 ≤1.0 ATR。`held_w`=未来 24h 未刺破区间外沿；`pos`=方向为正（support=上涨/resistance=下跌）；安慰剂列=置换几何的同一指标。", ""]
    for key, (ds, recs, mb, m_ts) in recs_by.items():
        ev_s, ev_r = [], []
        for r in recs:
            i = bisect.bisect_right(m_ts, r["ts"]) - 1; price = r["price"]; path = path_at(mb, m_ts, i, r["ts"])
            if path is None: continue
            for side, z in (("support", r["vp"]["nearest_support"]), ("resistance", r["vp"]["nearest_resistance"])):
                if not z: continue
                atr = r["atr_micro"] if z["source"] == "micro_current" else r["atr_macro"]
                if not atr: continue
                bound = z["high"] if side == "support" else z["low"]
                if abs(bound - price) / atr > 1.0: continue
                lo, hi = z["low"], z["high"]; w = hi - lo
                dist = (price - hi) if side == "support" else (lo - price)
                st = eval_geo(price, side, lo, hi, path)
                ev = {"ts": r["ts"], "side": side, "src": z["source"], "strength": z.get("strength") or 0,
                      "touches": z.get("touches") or 0, "width": z.get("width_atr") or 0,
                      "dist": dist, "w": w, "price": price, "path": path, **st}
                (ev_s if side == "support" else ev_r).append(ev)
        mid = (recs[0]["ts"] + recs[-1]["ts"]) / 2
        L += [f"### {key}（support n={len(ev_s)} / resistance n={len(ev_r)}）", "",
              "| side | 组 | n | held_w% | 置换安慰剂 held_w% | 方向为正% | 方向均收益% |", "|---|---|---:|---:|---:|---:|---:|"]
        for side, evs in (("support", ev_s), ("resistance", ev_r)):
            if not evs: continue
            off = max(1, len(evs) // 2)
            for j, e in enumerate(evs):
                d = evs[(j + off) % len(evs)]
                if side == "support":
                    pl_hi = e["price"] - d["dist"]; pl_lo = pl_hi - d["w"]
                else:
                    pl_lo = e["price"] + d["dist"]; pl_hi = pl_lo + d["w"]
                e["pl"] = eval_geo(e["price"], side, pl_lo, pl_hi, e["path"])
            smed = med([e["strength"] for e in evs]); wmed = med([e["width"] for e in evs])
            groups = [("ALL", lambda e: True), ("macro_current", lambda e: e["src"] == "macro_current"),
                      ("macro_prior", lambda e: e["src"] == "macro_prior"), ("micro_current", lambda e: e["src"] == "micro_current"),
                      ("strength_hi", lambda e: e["strength"] > smed), ("strength_lo", lambda e: e["strength"] <= smed),
                      ("touched>=1", lambda e: e["touches"] > 0), ("touched=0", lambda e: e["touches"] == 0),
                      ("width_hi", lambda e: e["width"] >= wmed), ("width_lo", lambda e: e["width"] < wmed),
                      ("half1", lambda e: e["ts"] < mid), ("half2", lambda e: e["ts"] >= mid)]
            for name, fn in groups:
                g = [e for e in evs if fn(e)]
                if len(g) < 8: continue
                L.append(f"| {side} | {name} | {len(g)} | {100*sum(e['held_w'] for e in g)/len(g):.1f}% | {100*sum(e['pl']['held_w'] for e in g)/len(g):.1f}% | {100*sum(e['pos'] for e in g)/len(g):.1f}% | {100*statistics.mean(e['fwd'] for e in g):+.3f}% |")
        L.append("")
    L += ["## 2. derived/flow 条件价值（24h；高低分位 = 25% vs 75%）", "",
          "> 每数据集内按变量分位分高低组，比较未来 24h `|收益|` 与 `方向收益`；`OOS`=前后半段 `high−low |ret|` 同号（且与全段同号）。跨数据集一致性比单数据集显著更重要。", "",
          "| 变量 | 数据集 | n | high\\|ret\\|% | low\\|ret\\|% | high ret% | low ret% | 方向一致(前后半) |", "|---|---|---:|---:|---:|---:|---:|---|"]
    vars_ = {"ls_last": lambda r: r["derived_series"]["ls"]["last"],
             "oi_delta24": lambda r: r["derived_series"]["oi"]["delta_pct"].get("24"),
             "rv24": lambda r: r["flow"]["volatility"]["rv24"],
             "cvd8": lambda r: r["flow"]["taker"]["cvd_8"],
             "funding_last": lambda r: r["derived_series"]["funding"]["last"],
             "large_trade_z": lambda r: r["flow"]["large_trade"]["z"]}
    summary = {}
    for key, (ds, recs, mb, m_ts) in recs_by.items():
        for name, fn in vars_.items():
            vals = []
            for r in recs:
                i = bisect.bisect_right(m_ts, r["ts"]) - 1; k = bisect.bisect_right(m_ts, r["ts"] + H * 3_600_000) - 1
                if k <= i: continue
                x = fn(r); f = mb[k]["c"] / r["price"] - 1.0
                if x is None or not math.isfinite(x): continue
                vals.append((r["ts"], x, f))
            if len(vals) < 80: continue
            xs = sorted(v[1] for v in vals); q1 = xs[int(0.25 * len(xs))]; q3 = xs[int(0.75 * len(xs))]
            hi = [v for v in vals if v[1] >= q3]; lo = [v for v in vals if v[1] <= q1]
            mid = (recs[0]["ts"] + recs[-1]["ts"]) / 2
            def stat(g):
                return (statistics.mean(abs(v[2]) for v in g) * 100, statistics.mean(v[2] for v in g) * 100) if g else (0, 0)
            h1, h2 = stat(hi); l1, l2 = stat(lo)
            def half_diff(field):
                out = []
                for cond in ("hi", "lo"):
                    a = [v for v in hi if v[0] < mid]; b = [v for v in hi if v[0] >= mid]
                    c = [v for v in lo if v[0] < mid]; d = [v for v in lo if v[0] >= mid]
                    if min(len(a), len(b), len(c), len(d)) < 3: return 0.0
                    f = (lambda g: statistics.mean(abs(v[2]) for v in g)) if field == "abs" else (lambda g: statistics.mean(v[2] for v in g))
                    out.append((f(a) - f(c)) if cond == "hi" else (f(b) - f(d)))
                return out
            d1 = half_diff("abs")
            oos = "✓" if isinstance(d1, list) and len(d1) == 2 and d1[0] * d1[1] > 0 and (d1[0] + d1[1]) * (h1 - l1) > 0 else "×"
            L.append(f"| {name} | {key} | {len(vals)} | {h1:.3f}% | {l1:.3f}% | {h2:+.3f}% | {l2:+.3f}% | {oos} |")
            summary.setdefault(name, []).append((key, h1 - l1, h2 - l2, oos))
    L += ["", "**跨数据集汇总（high−low |ret| / high−low ret 方向）**", ""]
    for name, xs in summary.items():
        L.append(f"- `{name}`： " + "；".join(f"{k}: Δ|ret|={a:+.3f}pp, Δret={b:+.3f}pp, {o}" for k, a, b, o in xs))
    L.append("")
    Path("docs/notes/exp-distill-v2-deep.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("written", flush=True)


if __name__ == "__main__":
    main()
