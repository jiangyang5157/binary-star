#!/usr/bin/env python3
"""0-LLM 方向基线对比：LLM read / rule(EMA+regime) / 动量 / 反转 / EMA / VP 状态。

只读；不写任何数据/配置；输出可直接用于判断「方向是否可预测、哪类方向源有增量」。
用法: python3 scripts/direction_baselines.py --out docs/notes/direction-baselines.md
"""
from __future__ import annotations

import argparse
import glob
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

from src.pipeline.distill import FeaturePack  # noqa: E402
from src.pipeline.profile import active_profile  # noqa: E402
from src.pipeline.read import rule_market_read  # noqa: E402

FEE_RT = 0.002  # 往返 0.1%/边；仅用于「方向下注」的粗略扣费（非真实策略成本模型）

DATASETS = [
    {"name": "BTC 29.4d（LLM read；15m/1h；30m 网格）", "root": "backtest", "sym": "BTCUSDT", "micro": "15m", "llm": True, "group": "29d"},
    {"name": "XAUT 29.4d（LLM read；15m/1h；30m 网格）", "root": "backtest", "sym": "XAUTUSDT", "micro": "15m", "llm": True, "group": "29d"},
    {"name": "BTC 60d shadow（rule read；15m/1h；30m 网格）", "root": "/tmp/bs_shadow", "sym": "BTCUSDT", "micro": "15m", "llm": False, "group": "60d"},
    {"name": "BTC 180d 1h_4h（rule read；1h/4h；4h 网格）", "root": "/tmp/bs_1h_4h_legacy", "sym": "BTCUSDT", "micro": "1h", "llm": False, "group": "180d"},
]
H = [1, 2, 4, 8, 24, 48, 72]  # hours


def _latest_by_ts(pattern: str, ts_key: str = "ts") -> Dict[int, dict]:
    out: Dict[int, dict] = {}
    for f in glob.glob(pattern):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        ts = int(d.get(ts_key) or 0)
        if not ts:
            continue
        if ts not in out or str(d.get("created_at") or "") > str(out[ts].get("created_at") or ""):
            out[ts] = d
    return out


def _load_bars(path: str) -> Dict[int, float]:
    out: Dict[int, float] = {}
    for line in open(path, encoding="utf-8"):
        try:
            b = json.loads(line)
            out[int(b["open_time"])] = float(b["close"])
        except Exception:
            continue
    return out


def _sign(x: Optional[float]) -> Optional[int]:
    if x is None or not math.isfinite(x) or x == 0:
        return None
    return 1 if x > 0 else -1


def _pack(sym: str, feat: dict) -> FeaturePack:
    f = feat.get("features") or {}
    return FeaturePack(symbol=sym, distilled_at="", macro=f.get("macro") or {}, micro=f.get("micro") or {},
                       regime=f.get("regime") or {}, derived=f.get("derived") or {})


def build_sources(feat: dict, close_by_ts: Dict[int, float], ts: int, llm_read: Optional[dict]) -> Dict[str, Optional[int]]:
    f = feat.get("features") or {}
    mac = f.get("macro") or {}; mic = f.get("micro") or {}
    mi = mac.get("indicators") or {}; mii = mic.get("indicators") or {}
    ms = mac.get("structure") or {}; mcs = mic.get("structure") or {}
    price = float((mic.get("last") or {}).get("close") or 0.0)
    c0 = close_by_ts.get(ts)

    def prior(h: int):
        if c0 is None:
            return None
        c = close_by_ts.get(ts - h * 3_600_000)
        return None if not c else c0 / c - 1.0

    def ema(inds, a, b):
        e = inds.get("ema") or {}
        return _sign((e.get(a) or 0) - (e.get(b) or 0)) if e.get(a) and e.get(b) else None

    poc, vah, val = ms.get("poc"), ms.get("vah"), ms.get("val")
    mpoc, mvah, mval = mcs.get("poc"), mcs.get("vah"), mcs.get("val")

    def vp_poc(p, pc):
        return None if not (p and pc) else (1 if p > pc else -1)

    def vp_breakout(p, vh, vl):
        if not p or not vh or not vl:
            return None
        if p > vh:
            return 1
        if p < vl:
            return -1
        return None

    def vp_fade(p, vh, vl, pc):
        if not (p and vh and vl and pc):
            return None
        if not (vl < p < vh):
            return None
        return 1 if p < pc else (-1 if p > pc else None)

    s: Dict[str, Optional[int]] = {
        "always_long": 1, "always_short": -1,
        "mom_1h": _sign(prior(1)), "mom_4h": _sign(prior(4)), "mom_24h": _sign(prior(24)),
        "rev_1h": None if _sign(prior(1)) is None else -_sign(prior(1)),
        "rev_4h": None if _sign(prior(4)) is None else -_sign(prior(4)),
        "rev_24h": None if _sign(prior(24)) is None else -_sign(prior(24)),
        "ema_macro_9_50": ema(mi, "9", "50"),
        "ema_micro_9_21": ema(mii, "9", "21"),
        "close_vs_macro_ema9": _sign(price - (mi.get("ema") or {}).get("9")) if price and (mi.get("ema") or {}).get("9") else None,
        "vp_macro_poc_side": vp_poc(price, poc),
        "vp_macro_breakout": vp_breakout(price, vah, val),
        "vp_macro_fade": vp_fade(price, vah, val, poc),
        "vp_micro_poc_side": vp_poc(price, mpoc),
        "vp_micro_breakout": vp_breakout(price, mvah, mval),
        "vp_micro_fade": vp_fade(price, mvah, mval, mpoc),
    }
    try:
        rr = rule_market_read(_pack("", feat), "rule_momentum")
        s["rule_macro"] = 1 if rr.macro == "TREND_UP" else (-1 if rr.macro == "TREND_DOWN" else None)
        s["rule_micro"] = 1 if rr.micro.startswith("LONG") else (-1 if rr.micro.startswith("SHORT") else None)
    except Exception:
        s["rule_macro"] = s["rule_micro"] = None
    try:
        rmo = rule_market_read(_pack("", feat), "rule_macro_only")
        s["rule_macro_only_micro"] = 1 if rmo.micro.startswith("LONG") else (-1 if rmo.micro.startswith("SHORT") else None)
    except Exception:
        s["rule_macro_only_micro"] = None
    if llm_read:
        m = str((llm_read.get("macro") or "")).upper(); u = str((llm_read.get("micro") or "")).upper()
        s["llm_macro"] = 1 if m == "TREND_UP" else (-1 if m == "TREND_DOWN" else None)
        s["llm_micro"] = 1 if u.startswith("LONG") else (-1 if u.startswith("SHORT") else None)
    return s


def stats_for(vals: List[Tuple[int, float]]) -> dict:
    if not vals:
        return {"n": 0}
    sig = [s * r for s, r in vals]
    rets = [r for _, r in vals]
    ok = sum(1 for s, r in vals if (s > 0) == (r > 0))
    n = len(vals)
    mean = statistics.mean(sig)
    sd = statistics.stdev(sig) if n > 1 else 0.0
    t = (mean / (sd / math.sqrt(n))) if sd > 0 and n > 1 else None
    net = mean - FEE_RT
    return {"n": n, "acc": ok / n, "signed": mean, "net": net,
            "t": t, "pos_frac": sum(1 for x in sig if x > 0) / n,
            "ret_mean": statistics.mean(rets)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="0-LLM direction baselines")
    ap.add_argument("--out", default=None)
    ap.add_argument("--horizons", default="1,2,4,8,24,48,72")
    ap.add_argument("--key-horizons", default="4,24")
    args = ap.parse_args(argv)
    horizons = [int(x) for x in args.horizons.split(",")]
    key_h = [int(x) for x in args.key_horizons.split(",")]
    out_lines: List[str] = []
    for ds in DATASETS:
        root, sym, micro = ds["root"], ds["sym"], ds["micro"]
        fpat = f"{root}/{sym}/feature/*.json"
        if not glob.glob(fpat):
            out_lines.append(f"## {ds['name']}\n\n> 数据缺失（{fpat}），跳过。\n")
            continue
        feats = _latest_by_ts(fpat)
        closes = _load_bars(f"{root}/{sym}/history/{micro}.jsonl")
        reads: Dict[int, dict] = {}
        if ds["llm"]:
            for f in glob.glob(f"{root}/{sym}/read/*.json"):
                try:
                    r = json.load(open(f, encoding="utf-8"))
                except Exception:
                    continue
                reads[(int(r.get("ts") or 0), r.get("key"))] = r
            decs = _latest_by_ts(f"{root}/{sym}/decision/*.json")
            reads_by_ts = {}
            for ts, d in decs.items():
                r = reads.get((ts, d.get("read_key"))) or {}
                if r.get("read"):
                    reads_by_ts[ts] = r["read"]
        else:
            reads_by_ts = {}
        ts_list = sorted(t for t in feats if t in closes)
        ts0, ts1 = min(ts_list), max(ts_list)
        # forward returns
        fwd: Dict[int, Dict[int, Optional[float]]] = {}
        for ts in ts_list:
            c0 = closes[ts]
            fwd[ts] = {h: ((closes.get(ts + h * 3_600_000) / c0 - 1.0) if closes.get(ts + h * 3_600_000) else None) for h in horizons}
        # sources per ts
        src: Dict[str, Dict[int, Optional[int]]] = defaultdict(dict)
        for ts in ts_list:
            ss = build_sources(feats[ts], closes, ts, reads_by_ts.get(ts))
            for k, v in ss.items():
                src[k][ts] = v
        base: Dict[int, dict] = {}
        for h in horizons:
            rr = [fwd[t][h] for t in ts_list if fwd[t][h] is not None]
            if not rr:
                continue
            up = sum(1 for x in rr if x > 0) / len(rr)
            base[h] = {"n": len(rr), "up": up, "down": 1 - up, "mean": statistics.mean(rr),
                       "major": max(up, 1 - up)}
        period_ret = (closes[max(closes)] / closes[min(closes)] - 1.0) if closes else None
        out_lines += [f"## {ds['name']}", "",
                      f"> 区间 {datetime.fromtimestamp(ts0/1000, tz=timezone.utc).date()} .. {datetime.fromtimestamp(ts1/1000, tz=timezone.utc).date()} · ts={len(ts_list)} · 区间涨跌 **{period_ret*100:+.1f}%** · fee(RT)={FEE_RT*100:.1f}%", ""]
        out_lines += ["### 基准：无条件方向 / 均值收益", "", "| horizon | n | 上涨% | 下跌% | 多数方向 | 平均收益% |", "|---|---:|---:|---:|---:|---:|"]
        for h in horizons:
            if h in base:
                b = base[h]
                out_lines.append(f"| {h}h | {b['n']} | {b['up']*100:.1f}% | {b['down']*100:.1f}% | {'涨' if b['up']>=0.5 else '跌'} | {b['mean']*100:+.2f} |")
        out_lines += ["", "### 各方向源：准确率 / 相对 base 的增量 / 方向下注净收益（扣 0.2% 往返）", "",
                      "> 准确率=方向与未来收益同号；`excess`=准确率−多数方向base（pp）；`net%`=mean(signal×ret)−0.2%（单笔方向下注，非策略）；`t`=signed mean 的 t 值（|t|≥2 约显著）。", ""]
        for h in horizons:
            if h not in base:
                continue
            out_lines += [f"**horizon {h}h**", "", "| 源 | n | 准确率% | excess(pp) | 方向均值% | 扣费后% | t |", "|---|---:|---:|---:|---:|---:|---:|"]
            rows = []
            for name in src:
                vals = [(s, fwd[t][h]) for t, s in src[name].items() if s is not None and fwd[t][h] is not None]
                st = stats_for(vals)
                if not st.get("n"):
                    continue
                exc = (st["acc"] - base[h]["major"]) * 100
                rows.append((name, st, exc))
            for name, st, exc in rows:
                out_lines.append(f"| {name} | {st['n']} | {st['acc']*100:.1f}% | {exc:+.1f} | {st['signed']*100:+.2f}% | {st['net']*100:+.2f}% | {st['t'] if st['t'] is None else round(st['t'],2)} |")
            out_lines.append("")
        # weekly stability at key horizons
        weeks: Dict[int, List[int]] = defaultdict(list)
        for ts in ts_list:
            w = int((ts - ts0) // (7 * 86_400_000))
            weeks[w].append(ts)
        for h in key_h:
            if h not in base:
                continue
            out_lines += [f"**按周稳定性（horizon {h}h；方向均值扣 0.2% 后）**", "", "| 源 | 周数 | 周均net% | 正周占比 | 最差周% | 最好周% |", "|---|---:|---:|---:|---:|---:|"]
            for name in src:
                wm = []
                for w, tss in sorted(weeks.items()):
                    vals = [(src[name][t], fwd[t][h]) for t in tss if src[name].get(t) is not None and fwd[t][h] is not None]
                    st = stats_for(vals)
                    if st.get("n"):
                        wm.append(st["net"])
                if not wm:
                    continue
                out_lines.append(f"| {name} | {len(wm)} | {statistics.mean(wm)*100:+.2f}% | {sum(1 for x in wm if x>0)/len(wm)*100:.0f}% | {min(wm)*100:+.2f}% | {max(wm)*100:+.2f}% |")
            out_lines.append("")
    md = "\n".join(out_lines) + "\n"
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
