#!/usr/bin/env python3
"""A：read 重定义 + VP 结构假设（0 LLM，只读重放，不写产物/不改策略）。

对比：基线 read（LLM 或 rule_momentum）vs VP 结构 read（VA breakout / strict / POC trend），
策略逻辑/参数/成本/exit 完全不变（vp_trend + vp_range；注意 vp_range 的 OHLC 确认 bug 尚未修）。
输出：方向准确率、accepted 成本后 net/gross/fee、folds、4 周窗、bootstrap、相对基线门禁。
"""
from __future__ import annotations

import argparse
import bisect
from dataclasses import asdict
import glob
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.execution.exit_policy import audit_cost_params, load_exit_policy  # noqa: E402
from src.pipeline import eval_v2, profile  # noqa: E402
from src.pipeline.data import RawMarketData, load_system_config  # noqa: E402
from src.pipeline.distill import FeaturePack  # noqa: E402
from src.pipeline.read import MarketRead, rule_market_read  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages.simulate import simulate_order  # noqa: E402
from src.store import artifacts, keys  # noqa: E402
from src.store.history import to_candles  # noqa: E402
from src.strategies.base import MarketContext, load_strategy_config  # noqa: E402
from src.strategies.vp_range.strategy import Strategy as RangeS  # noqa: E402
from src.strategies.vp_trend.strategy import Strategy as TrendS  # noqa: E402
from src.pipeline.arbitrate import arbitrate  # noqa: E402

DATASETS = [
    {"key": "btc_29d", "name": "BTC 29.4d（baseline=LLM；15m/1h；30m 网格）", "root": "backtest", "sym": "BTCUSDT",
     "micro": "15m", "macro": "1h", "w": (240, 336), "step_min": 30, "fill": 8, "baseline": "llm", "use_decs": True, "profile": "15m_1h"},
    {"key": "btc_60d", "name": "BTC 60d shadow（baseline=rule；15m/1h；30m 网格）", "root": "/tmp/bs_shadow", "sym": "BTCUSDT",
     "micro": "15m", "macro": "1h", "w": (240, 336), "step_min": 30, "fill": 8, "baseline": "rule", "use_decs": False, "profile": "15m_1h"},
    {"key": "btc_180d", "name": "BTC 180d 1h_4h（baseline=rule；1h/4h；4h 网格）", "root": "/tmp/bs_1h_4h_legacy", "sym": "BTCUSDT",
     "micro": "1h", "macro": "4h", "w": (240, 210), "step_min": 240, "fill": 4, "baseline": "rule", "use_decs": False, "profile": "1h_4h"},
]
READS = ["baseline", "vp_breakout", "vp_breakout_strict", "vp_poc_trend", "vp_poc_strict"]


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
        b = json.loads(line); rows.append({"open_time": int(b["open_time"]), "open": float(b["open"]), "high": float(b["high"]),
                                            "low": float(b["low"]), "close": float(b["close"]), "volume": float(b["volume"]),
                                            "close_time": int(b.get("close_time") or int(b["open_time"]) + 1),
                                            "quote_volume": b.get("quote_volume"), "trades": b.get("trades"),
                                            "taker_buy_base": b.get("taker_buy_base"), "taker_buy_quote": b.get("taker_buy_quote")})
    rows.sort(key=lambda x: x["open_time"])
    return rows


def _pack(sym: str, feat: dict) -> FeaturePack:
    f = feat.get("features") or {}
    return FeaturePack(symbol=sym, distilled_at="", macro=f.get("macro") or {}, micro=f.get("micro") or {},
                       regime=f.get("regime") or {}, derived=f.get("derived") or {})


def _vp_read(pack: FeaturePack, variant: str) -> MarketRead:
    mac = pack.macro or {}; mic = pack.micro or {}
    ms = mac.get("structure") or {}; mcs = mic.get("structure") or {}
    price = float((mic.get("last") or {}).get("close") or 0.0)
    vah, val, poc = ms.get("vah"), ms.get("val"), ms.get("poc")
    mvah, mval, mpoc = mcs.get("vah"), mcs.get("val"), mcs.get("poc")
    if not (price and vah and val and poc and mvah and mval and mpoc):
        return MarketRead(macro="RANGE", micro="HOLD", reasoning=f"feature-vp:{variant}:missing", macro_confidence="low")
    if variant in ("vp_poc_trend", "vp_poc_strict"):
        macro = "TREND_UP" if price > poc else "TREND_DOWN"
        conf = "medium"
        if variant == "vp_poc_trend":
            micro = "LONG_LIMIT" if macro == "TREND_UP" else "SHORT_LIMIT"
        else:
            if macro == "TREND_UP":
                micro = "LONG_LIMIT" if price > mpoc else "HOLD"
            else:
                micro = "SHORT_LIMIT" if price < mpoc else "HOLD"
    else:
        if price > vah:
            macro = "TREND_UP"; conf = "high"
        elif price < val:
            macro = "TREND_DOWN"; conf = "high"
        else:
            macro = "RANGE"; conf = "medium"
        if variant == "vp_breakout":
            micro = "LONG_LIMIT" if macro == "TREND_UP" else ("SHORT_LIMIT" if macro == "TREND_DOWN" else "HOLD")
        else:
            if macro == "TREND_UP" and price > mvah:
                micro = "LONG_LIMIT"
            elif macro == "TREND_DOWN" and price < mval:
                micro = "SHORT_LIMIT"
            else:
                micro = "HOLD"
    return MarketRead(macro=macro, micro=micro, reasoning=f"feature-vp:{variant}", macro_confidence=conf)


def _boot(pnls: List[float], n: int = 2000, seed: int = 7) -> dict:
    if not pnls:
        return {"lo": None, "hi": None, "p": None}
    rng = random.Random(seed); m = len(pnls); vals = []
    for _ in range(n):
        vals.append(sum(pnls[rng.randrange(m)] for _ in range(m)))
    vals.sort()
    return {"lo": round(vals[int(0.025 * n)], 2), "hi": round(vals[int(0.975 * n) - 1], 2),
            "p": round(sum(1 for x in vals if x > 0) / n, 3)}


def _weekly(acc: List[dict], t0: int, t1: int) -> List[float]:
    span = max(1, t1 - t0 + 1); out = []
    for i in range(4):
        lo = t0 + i * span // 4; hi = t0 + (i + 1) * span // 4 if i < 3 else t1 + 1
        pn = [float(r["result"]["pnl_r"]) for r in acc if lo <= int(r["ts"]) < hi
              and (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None]
        out.append(round(sum(pn), 2))
    return out


def run_dataset(ds: dict) -> dict:
    os_env = {"BINARY_STAR_PROFILE": ds["profile"], "BINARY_STAR_DATA_ROOT": ds["root"]}
    import os
    old = {k: os.environ.get(k) for k in os_env}
    os.environ.update(os_env); profile._CACHE.clear()
    try:
        cfg = load_system_config(); sym = ds["sym"]
        micro_ms = common.micro_ms_of(cfg); macro_ms = common.macro_ms_of(cfg)
        fm = _latest(f"{ds['root']}/{sym}/feature/*.json")
        mb = _bars(f"{ds['root']}/{sym}/history/{ds['micro']}.jsonl")
        mab = _bars(f"{ds['root']}/{sym}/history/{ds['macro']}.jsonl")
        m_ts = [b["open_time"] for b in mb]; ma_ts = [b["open_time"] for b in mab]
        m_close = {b["open_time"]: b["close"] for b in mb}
        # ts grid
        if ds["use_decs"]:
            decs = _latest(f"{ds['root']}/{sym}/decision/*.json")
            reads = _latest(f"{ds['root']}/{sym}/read/*.json")
            ts_list = sorted(t for t in decs if t in fm)
        else:
            step = ds["step_min"] * 60_000
            ts_list = sorted(t for t in fm if t % step == 0)
        # LLM read map (ts, read_key)
        llm_by_ts: Dict[int, dict] = {}
        if ds["baseline"] == "llm":
            decs = _latest(f"{ds['root']}/{sym}/decision/*.json")
            rmap = {(int(r["ts"]), r.get("key")): r for r in _latest(f"{ds['root']}/{sym}/read/*.json").values()}
            for ts, d in decs.items():
                r = rmap.get((ts, d.get("read_key"))) or {}
                if r.get("read"):
                    llm_by_ts[ts] = r["read"]
        tcfg = load_strategy_config("vp_trend", sym)
        rcfg = load_strategy_config("vp_range", sym)
        rcfg["quality_lookback_bars"] = 8 if ds["key"] == "btc_180d" else 32
        trend_s = TrendS(tcfg); range_s = RangeS(rcfg)
        policy = load_exit_policy(symbol=sym); fee, buf = audit_cost_params(sym)
        w_micro, w_macro = ds["w"]
        fixed = []  # contexts: ts, pack, fwd_candles, order stuff
        for ts in ts_list:
            feat = fm.get(ts); fi = feat.get("features") if feat else None
            if not fi:
                continue
            i = bisect.bisect_right(m_ts, ts) - 1
            j = bisect.bisect_right(ma_ts, ts + micro_ms - macro_ms - 1)
            if i + 1 < w_micro or j + 1 < w_macro:
                continue
            mic = mb[i - w_micro + 1:i + 1]; mac = mab[j - w_macro + 1:j + 1]
            raw = RawMarketData(symbol=sym, collected_at=keys.now_iso(), macro=to_candles(mac), micro=to_candles(mic))
            pack = _pack(sym, feat)
            fwd = mb[i + 1:i + 1 + 320]
            fixed.append((ts, raw, pack, to_candles(fwd)))
        out = {"name": ds["name"], "ts": len(fixed), "reads": {}}
        if not fixed:
            return out
        # direction accuracy helpers (macro 4h/24h; micro 4h/24h)
        def fwd_ret(ts, h):
            c0 = m_close.get(ts); c1 = m_close.get(ts + h * 3_600_000)
            return None if (c0 is None or c1 is None) else c1 / c0 - 1.0
        base_ret = {h: [fwd_ret(ts, h) for ts, *_ in fixed if fwd_ret(ts, h) is not None] for h in (4, 24)}
        base_major = {h: max(sum(1 for x in v if x > 0) / len(v), sum(1 for x in v if x < 0) / len(v)) for h, v in base_ret.items() if v}
        for rname in READS:
            rows = []; macro_acc = {h: [0, 0] for h in (4, 24)}; micro_acc = {h: [0, 0] for h in (4, 24)}
            for ts, raw, pack, fwd in fixed:
                if rname == "baseline":
                    if ds["baseline"] == "llm":
                        lr = llm_by_ts.get(ts)
                        rd = MarketRead(macro=lr.get("macro", ""), micro=lr.get("micro", ""), reasoning=lr.get("reasoning", ""),
                                        macro_confidence=lr.get("macro_confidence")) if lr else MarketRead(macro="RANGE", micro="HOLD", reasoning="missing", macro_confidence="low")
                    else:
                        rd = rule_market_read(pack, "rule_momentum")
                else:
                    rd = _vp_read(pack, rname)
                for h in (4, 24):
                    r = fwd_ret(ts, h)
                    if r is not None and rd.macro in ("TREND_UP", "TREND_DOWN"):
                        macro_acc[h][1] += 1
                        if (r > 0) == (rd.macro == "TREND_UP"):
                            macro_acc[h][0] += 1
                    if r is not None and (rd.micro.startswith("LONG") or rd.micro.startswith("SHORT")):
                        micro_acc[h][1] += 1
                        if (r > 0) == rd.micro.startswith("LONG"):
                            micro_acc[h][0] += 1
                ctx = MarketContext(symbol=sym, raw=raw, features=pack, read=rd)
                chosen = arbitrate([s.evaluate(ctx) for s in (trend_s, range_s)])
                if chosen is None or chosen.order is None:
                    rows.append({"ts": ts, "order": None, "result": None}); continue
                o = chosen.order
                res = asdict(simulate_order(o, fwd, fee, ds["fill"], exit_policy=policy, sl_slippage_buffer=buf))
                rows.append({"ts": ts, "order": {"direction": o.direction, "kind": o.kind, "entry": o.entry, "sl": o.sl, "tp": o.tp}, "result": res})
            usable = [ts for ts, *_ in fixed]
            ev = eval_v2.evaluate(rows, usable, ds["fill"], micro_ms, fee, n_folds=3)
            acc, _sk = eval_v2.filter_single_position(rows, ds["fill"], micro_ms)
            pnls = [float(r["result"]["pnl_r"]) for r in acc if (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None]
            out["reads"][rname] = {
                "ev": ev, "acc": acc, "pnls": pnls,
                "macro_acc": {h: (a / b if b else None, a, b) for h, (a, b) in macro_acc.items()},
                "micro_acc": {h: (a / b if b else None, a, b) for h, (a, b) in micro_acc.items()},
                "base_major": base_major,
            }
        return out
    finally:
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
        profile._CACHE.clear()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/notes/exp-vp-read-29d-60d-180d.md")
    args = ap.parse_args(argv)
    results = [run_dataset(ds) for ds in DATASETS]
    L = ["# A：read 重定义 + VP 结构假设（0 LLM、只读重放）", "",
         "> 2026-12-17 · `scripts/vp_read_experiment.py`。策略逻辑/参数/成本/exit 不变（vp_trend+vp_range；`vp_range` 的 OHLC 确认 bug 尚未修）；只替换 read。",
         "> VP reads：`vp_breakout`（close>macro VAH→TREND_UP；close<VAL→TREND_DOWN；否则 RANGE；micro 跟 macro 方向）；`vp_breakout_strict`（micro 还需 close 突破 micro VAH/VAL 才给 LONG/SHORT）；`vp_poc_trend`（macro = close vs macro POC，永远趋势；micro 跟 macro）；`vp_poc_strict`（micro 需 close 同侧 micro POC）。基线：29d=LLM read，60d/180d=rule_momentum。", ""]
    for r in results:
        L += [f"## {r['name']}", ""]
        if not r.get("reads"):
            L += ["> 无可用上下文。", ""]; continue
        base = r["reads"]["baseline"]
        L += ["| read | orders/closed | accepted net | gross | fee | test | folds | 4 周窗 | bootstrap CI·P(>0) | 相对基线 gate | macro acc 4h/24h (base) | micro acc 4h/24h |", "|---|---:|---:|---:|---:|---:|---|---|---|---:|---|"]
        for rname in READS:
            x = r["reads"][rname]; ev = x["ev"]; a = ev["accepted"]; test = ev["split"]["test"]
            b = _boot(x["pnls"])
            wk = _weekly(x["acc"], int(min(x["acc"], key=lambda z: z["ts"])["ts"]) if x["acc"] else 0,
                         int(max(x["acc"], key=lambda z: z["ts"])["ts"]) if x["acc"] else 0) if x["acc"] else []
            gate = "—" if rname == "baseline" else ("PASS" if eval_v2.gate_check(ev, base["ev"])["accepted"] else "FAIL:" + ",".join(k for k, v in eval_v2.gate_check(ev, base["ev"])["checks"].items() if not v))
            bm = x["base_major"]
            def accfmt(k):
                return "/".join(("—" if x[k][h][0] is None else f"{x[k][h][0]*100:.1f}%") for h in (4, 24))
            L.append(f"| {rname} | {a['orders']}/{a['closed']} | {a['total_r']:+.2f} | {a['gross_r']:+.2f} | {a['fee_r']:+.2f} | {test['total_r']:+.2f} | {[round(f['total_r'],2) for f in ev['folds']]} | {wk} | [{b['lo']},{b['hi']}]·{b['p']} | {gate} | {accfmt('macro_acc')} (base {bm.get(4,0)*100:.0f}/{bm.get(24,0)*100:.0f}%) | {accfmt('micro_acc')} |")
        L += [""]
    md = "\n".join(L) + "\n"
    Path(args.out).write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
