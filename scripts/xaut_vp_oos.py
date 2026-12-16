#!/usr/bin/env python3
"""XAUT 180d VP breakout OOS（0 LLM）：直接由 1h klines 滚动计算 VP（14d=336 根 1h），
对比 XAUT 29d 原线索 / OOS 前段 / 全段，并以同样实现跑 BTC 对照。只读，不写产物。
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.analyzer.volume_profile import VolumeProfileAnalyzer, VolumeProfileConfig  # noqa: E402
from src.pipeline.data import Candle  # noqa: E402

FEE_RT = 0.002
H = [1, 4, 8, 24, 48, 72]
WIN = 336  # 1h bars = 14d（与 legacy macro VP 窗口一致）

VP_CFG = VolumeProfileConfig(
    value_area_ratio=0.68, atr_period=14, max_volume_node_count=5,
    high_volume_node_detection_threshold=0.3, low_volume_node_detection_threshold=0.1,
    min_node_gap_atr=0.5, resolution_bins=300,
)


def load_1h(root: str, sym: str) -> List[dict]:
    out = []
    for line in open(f"{root}/{sym}/history/1h.jsonl", encoding="utf-8"):
        b = json.loads(line)
        out.append({"open_time": int(b["open_time"]), "open": float(b["open"]), "high": float(b["high"]),
                    "low": float(b["low"]), "close": float(b["close"]), "volume": float(b["volume"]),
                    "close_time": int(b.get("close_time") or int(b["open_time"]) + 3600_000),
                    "quote_volume": b.get("quote_volume"), "trades": b.get("trades"),
                    "taker_buy_base": b.get("taker_buy_base"), "taker_buy_quote": b.get("taker_buy_quote")})
    out.sort(key=lambda x: x["open_time"])
    return out


def candles(rows: List[dict]) -> List[Candle]:
    return [Candle(open_time=r["open_time"], open=r["open"], high=r["high"], low=r["low"], close=r["close"],
                   volume=r["volume"], close_time=r["close_time"], quote_volume=r.get("quote_volume"),
                   trades=r.get("trades"), taker_buy_base=r.get("taker_buy_base"),
                   taker_buy_quote=r.get("taker_buy_quote")) for r in rows]


def rolling_vp(bars: List[dict], tss: List[int]) -> Dict[int, dict]:
    """每个 1h ts：用 [ts-WIN+1h, ts] 的 1h bars 算 VP；price=ts 收盘。"""
    idx = {b["open_time"]: i for i, b in enumerate(bars)}
    out: Dict[int, dict] = {}
    for ts in tss:
        i = idx.get(ts)
        if i is None or i + 1 < WIN:
            continue
        win = bars[i - WIN + 1:i + 1]
        df = VolumeProfileAnalyzer(config=VP_CFG).process_klines(candles(win))
        if df.empty:
            continue
        prof = VolumeProfileAnalyzer(config=VP_CFG).calculate_profile(df)
        out[ts] = {"poc": prof.get("poc"), "vah": prof.get("vah"), "val": prof.get("val"), "close": bars[i]["close"]}
    return out


def signals_at(vp: Dict[int, dict], tss: List[int], i: int) -> Dict[str, Optional[int]]:
    ts = tss[i]; v = vp.get(ts)
    sig: Dict[str, Optional[int]] = {k: None for k in ("vp_breakout", "vp_breakout_accept", "vp_fade", "vp_poc_side")}
    if not v or not v.get("vah") or not v.get("val") or not v.get("poc"):
        return sig
    p, vh, vl, pc = v["close"], v["vah"], v["val"], v["poc"]
    sig["vp_breakout"] = 1 if p > vh else (-1 if p < vl else None)
    sig["vp_poc_side"] = 1 if p > pc else (-1 if p < pc else None)
    sig["vp_fade"] = (1 if p < pc else -1) if (vl < p < vh) else None
    pv = vp.get(tss[i - 1]) if i >= 1 else None
    if pv and pv.get("vah") and pv.get("val") and sig["vp_breakout"]:
        if sig["vp_breakout"] == 1 and pv["close"] > pv["vah"]:
            sig["vp_breakout_accept"] = 1
        if sig["vp_breakout"] == -1 and pv["close"] < pv["val"]:
            sig["vp_breakout_accept"] = -1
    return sig


def fwd(bars: List[dict], by_ts: Dict[int, float], ts: int, h: int) -> Optional[float]:
    c0 = by_ts.get(ts); c1 = by_ts.get(ts + h * 3_600_000)
    return None if (c0 is None or c1 is None) else c1 / c0 - 1.0


def stats(vals: List[Tuple[int, float]]) -> dict:
    if not vals:
        return {"n": 0}
    sig = [s * r for s, r in vals]; n = len(sig); mean = statistics.mean(sig)
    sd = statistics.stdev(sig) if n > 1 else 0.0
    t = mean / (sd / math.sqrt(n)) if sd > 0 and n > 1 else None
    ok = sum(1 for s, r in vals if (s > 0) == (r > 0))
    return {"n": n, "acc": ok / n, "signed": mean, "net": mean - FEE_RT, "t": t}


def analyze(name: str, root: str, sym: str, ts_from: Optional[int], ts_to: Optional[int]) -> dict:
    bars = load_1h(root, sym)
    by_ts = {b["open_time"]: b["close"] for b in bars}
    tss = [b["open_time"] for b in bars if (ts_from is None or b["open_time"] >= ts_from) and (ts_to is None or b["open_time"] <= ts_to)]
    vp = rolling_vp(bars, tss)
    tss = [t for t in tss if t in vp]
    src = defaultdict(dict)
    for i, ts in enumerate(tss):
        for k, v in signals_at(vp, tss, i).items():
            src[k][ts] = v
    # weekly buckets
    t0 = min(tss); weeks: Dict[int, List[int]] = defaultdict(list)
    for ts in tss:
        weeks[int((ts - t0) // (7 * 86_400_000))].append(ts)
    res = {"name": name, "n": len(tss), "from": tss[0] if tss else None, "to": tss[-1] if tss else None,
           "period_ret": ((by_ts.get(tss[-1]) / by_ts.get(tss[0]) - 1.0) if tss else None), "horizons": {}, "weekly": {}}
    for h in H:
        rets = {ts: fwd(bars, by_ts, ts, h) for ts in tss}
        rr = [r for r in rets.values() if r is not None]
        if not rr:
            continue
        up = sum(1 for x in rr if x > 0) / len(rr)
        base = {"n": len(rr), "up": up, "down": 1 - up, "major": max(up, 1 - up), "mean": statistics.mean(rr)}
        hs = {}
        for k in src:
            vals = [(src[k][t], rets[t]) for t in tss if src[k].get(t) is not None and rets[t] is not None]
            st = stats(vals); st["excess"] = (st["acc"] - base["major"]) if st.get("n") else None
            hs[k] = st
        res["horizons"][h] = {"base": base, "sources": hs}
    for h in H:
        if h not in res["horizons"]:
            continue
        wm = {}
        for k in src:
            wl = []
            for w, wts in sorted(weeks.items()):
                vals = [(src[k][t], fwd(bars, by_ts, t, h)) for t in wts if src[k].get(t) is not None and fwd(bars, by_ts, t, h) is not None]
                st = stats(vals)
                if st.get("n"):
                    wl.append(st["net"])
            if wl:
                wm[k] = {"weeks": len(wl), "mean": statistics.mean(wl),
                         "pos%": sum(1 for x in wl if x > 0) / len(wl), "worst": min(wl), "best": max(wl)}
        res["weekly"][h] = wm
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/notes/exp-xaut-vp-breakout-oos.md")
    args = ap.parse_args(argv)
    UTC = timezone.utc
    def ms(s):
        from datetime import datetime
        return int(datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp() * 1000)
    cases = [
        ("XAUT 29d（原线索；2026-11-16..12-10）", "backtest", "XAUTUSDT", ms("2026-11-16T00:00:00"), ms("2026-12-10T23:00:00")),
        ("XAUT 180d OOS 前段（2026-06-13..11-15；不含原线索期）", "/tmp/bs_xaut_1h_4h", "XAUTUSDT", ms("2026-06-13T00:00:00"), ms("2026-11-15T23:00:00")),
        ("XAUT 180d 全段（2026-06-13..12-10）", "/tmp/bs_xaut_1h_4h", "XAUTUSDT", ms("2026-06-13T00:00:00"), ms("2026-12-10T23:00:00")),
        ("BTC 29d（2026-11-16..12-10）", "backtest", "BTCUSDT", ms("2026-11-16T00:00:00"), ms("2026-12-10T23:00:00")),
        ("BTC 180d 1h_4h（2026-06-13..12-10）", "/tmp/bs_1h_4h_legacy", "BTCUSDT", ms("2026-06-13T00:00:00"), ms("2026-12-10T23:00:00")),
    ]
    out = []
    out += ["# XAUT 180d VP breakout OOS（0 LLM、只读）", "",
            "> 2026-12-17 · `scripts/xaut_vp_oos.py` · 直接由 1h klines 滚动计算 VP（14d=336 根 1h）；price=1h close；信号：`vp_breakout`=close>VAH 做多 / close<VAL 做空；`vp_breakout_accept`=连续 2 根 1h close 在 VA 外同向；`vp_fade`=VA 内反向 POC；`vp_poc_side`=close vs POC。",
            "> 方向下注 net 扣 0.2% 往返；`excess`=准确率−多数方向 base。XAUT 29d 是原始线索（in-sample）；**OOS 前段**才是检验。", ""]
    summaries = {}
    for name, root, sym, a, b in cases:
        if not Path(root, sym, "history", "1h.jsonl").exists():
            out.append(f"## {name}\n\n> 数据缺失（{root}/{sym}/history/1h.jsonl），跳过。\n"); continue
        r = analyze(name, root, sym, a, b)
        summaries[name] = r
        out += [f"## {name}", "", f"> ts={r['n']} · 区间涨跌 {r['period_ret']*100:+.2f}% · {datetime.fromtimestamp(r['from']/1000, tz=UTC).date()}..{datetime.fromtimestamp(r['to']/1000, tz=UTC).date()}", ""]
        for h in (4, 24, 48):
            if h not in r["horizons"]:
                continue
            hh = r["horizons"][h]; base = hh["base"]
            out += [f"**horizon {h}h**（base 上涨 {base['up']*100:.1f}% / 下跌 {base['down']*100:.1f}%；均值 {base['mean']*100:+.2f}%）", "",
                    "| 源 | n | 准确率% | excess(pp) | 方向均值% | 扣费后% | t | 周均net% | 正周% | 最差周% |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
            for k, st in hh["sources"].items():
                if not st.get("n"):
                    continue
                w = r["weekly"].get(h, {}).get(k, {})
                out.append(f"| {k} | {st['n']} | {st['acc']*100:.1f}% | {st['excess']*100:+.1f} | {st['signed']*100:+.2f}% | {st['net']*100:+.2f}% | {st['t'] if st['t'] is None else round(st['t'],2)} | {w.get('mean',0)*100:+.2f}% | {w.get('pos%',0)*100:.0f}% | {w.get('worst',0)*100:+.2f}% |")
            out.append("")
    md = "\n".join(out) + "\n"
    Path(args.out).write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
