#!/usr/bin/env python3
"""阶段续：zone 锚点候选几何 0-LLM 回测（可执行性/费用结构，不期待方向 edge）。

对比（同一方向信号或 zone 方向）：
- zone_trend：趋势方向（regime IS_TREND/STRONG + macro trend 符号）；入场=最近 support/resistance 区边界（限价），
  止损=区间外沿外 0.25 ATR，目标=最近对侧 zone（无/不足则 measured 1.5R）。
- zone_trend_prior：同上，但只用 macro_prior 窗口 zones。
- zone_fade：无趋势过滤；价格靠近 support→LONG、靠近 resistance→SHORT（限价回踩区边界）。
- zone_fade_range：同 zone_fade，但排除 IS_TREND_STRONG。
- atr_trend：同 zone_trend 方向；入场=0.5 ATR 回踩，止损=1.0 ATR，目标=1.5 ATR（对照）。
评估：0.001/边 + SL buffer + ExitPolicy + 单仓位 accepted；eval_v2（成本/folds/周窗/bootstrap/门禁）。
"""
from __future__ import annotations

import argparse, bisect, collections, gzip, json, math, random, statistics, sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.execution.exit_policy import audit_cost_params, load_exit_policy  # noqa: E402
from src.pipeline import eval_v2  # noqa: E402
from src.pipeline.data import Candle  # noqa: E402
from src.stages.simulate import simulate_order  # noqa: E402
from src.strategies.base import OrderPlan  # noqa: E402

DS = [
    {"key": "btc_29d", "root": "backtest", "sym": "BTCUSDT", "micro": "15m", "fill": 8, "ms": 900_000},
    {"key": "xaut_29d", "root": "backtest", "sym": "XAUTUSDT", "micro": "15m", "fill": 8, "ms": 900_000},
    {"key": "btc_60d", "root": "/tmp/bs_shadow", "sym": "BTCUSDT", "micro": "15m", "fill": 8, "ms": 900_000},
    {"key": "btc_180d", "root": "/tmp/bs_1h_4h_legacy", "sym": "BTCUSDT", "micro": "1h", "fill": 4, "ms": 3_600_000},
    {"key": "xaut_180d", "root": "/tmp/bs_xaut_1h_4h", "sym": "XAUTUSDT", "micro": "1h", "fill": 4, "ms": 3_600_000},
]
FEE = 0.001
ZONE_BUF_ATR = 0.25
MAX_ENTRY_ATR = 1.2
MEASURED_R = 1.5
VARIANTS = ["zone_trend", "zone_trend_r15", "zone_trend_prior", "zone_fade", "zone_fade_r15", "zone_fade_range_r15", "atr_trend", "atr_trend_r15"]
MIN_RISK_ATR = 1.5


def bars(path: str) -> List[dict]:
    out = []
    for l in open(path, encoding="utf-8"):
        b = json.loads(l)
        out.append({"t": int(b["open_time"]), "o": float(b["open"]), "h": float(b["high"]), "l": float(b["low"]),
                    "c": float(b["close"]), "v": float(b.get("volume") or 0.0)})
    out.sort(key=lambda x: x["t"]); return out


def trend_dir(r: dict) -> Optional[str]:
    reg = r["regime"]; tr = r["flow"]["trend"]["macro"] or 0.0
    if not (reg.get("IS_TREND") or reg.get("IS_TREND_STRONG")): return None
    if abs(tr) < 1e-9: return None
    return "LONG" if tr > 0 else "SHORT"


def _zones(r: dict, source: Optional[str] = None) -> List[dict]:
    zs = r["vp"]["zones"]
    return [z for z in zs if z["side"] in ("support", "resistance") and (source is None or z["source"] == source)]


def build_candidate(r: dict, variant: str) -> Tuple[Optional[dict], Optional[str]]:
    """返回 (候选单, 拒绝原因/备注)。候选：{direction, kind, entry, sl, tp, ref, rr, meta}。"""
    price = r["price"]; atr_m = r["atr_macro"] or 0.0; atr_mi = r["atr_micro"] or 0.0
    if atr_m <= 0: return None, "no_atr"
    reg = r["regime"]
    def atr_of(z): return atr_m if z["source"] != "micro_current" else (atr_mi or atr_m)
    def pick_zone(zs, side, require_dist_side):
        # side: support (high < price) / resistance (low > price)
        if side == "support":
            c = [z for z in zs if z["side"] == "support" and z["high"] < price]
            return min(c, key=lambda z: price - z["high"]) if c else None
        c = [z for z in zs if z["side"] == "resistance" and z["low"] > price]
        return min(c, key=lambda z: z["low"] - price) if c else None
    def make(direction: str, z: dict, ref: str, min_rr: float, target_mode: str = "zone", min_risk_atr: float = 0.0) -> Tuple[Optional[dict], Optional[str]]:
        atr = atr_of(z); buf = ZONE_BUF_ATR * atr; smode = "zone+buf"
        if direction == "LONG":
            entry = z["high"]
            if entry >= price: return None, "entry_not_below"
            if (price - entry) / atr > MAX_ENTRY_ATR: return None, "too_far"
            stop = z["low"] - buf
            if min_risk_atr and (entry - stop) / atr < min_risk_atr:
                stop = entry - min_risk_atr * atr; smode = f"min_risk_{min_risk_atr}"
            risk = entry - stop
            if risk <= 0: return None, "zero_risk"
            opp = [q for q in zs_all if q["side"] == "resistance" and q["low"] > entry]
            tgt = min(opp, key=lambda q: q["low"]) if opp else None
            tp = tgt["low"] if tgt else None; tmode = "zone" if tgt else "measured"
            if tp is None or (tp - entry) / risk < min_rr:
                tp = entry + MEASURED_R * risk; tmode = "measured"
            rr = (tp - entry) / risk
        else:
            entry = z["low"]
            if entry <= price: return None, "entry_not_above"
            if (entry - price) / atr > MAX_ENTRY_ATR: return None, "too_far"
            stop = z["high"] + buf
            if min_risk_atr and (stop - entry) / atr < min_risk_atr:
                stop = entry + min_risk_atr * atr; smode = f"min_risk_{min_risk_atr}"
            risk = stop - entry
            if risk <= 0: return None, "zero_risk"
            opp = [q for q in zs_all if q["side"] == "support" and q["high"] < entry]
            tgt = max(opp, key=lambda q: q["high"]) if opp else None
            tp = tgt["high"] if tgt else None; tmode = "zone" if tgt else "measured"
            if tp is None or (entry - tp) / risk < min_rr:
                tp = entry - MEASURED_R * risk; tmode = "measured"
            rr = (entry - tp) / risk
        if rr < min_rr: return None, "rr_low"
        if not (tp > 0 and stop > 0): return None, "non_finite"
        return {"direction": direction, "kind": "limit", "entry": round(entry, 6), "sl": round(stop, 6),
                "tp": round(tp, 6), "ref": ref, "rr": round(rr, 2), "mode": tmode, "stop_mode": smode, "risk_atr": round(risk / max(1e-9, atr), 2)}, None

    if variant in ("atr_trend", "atr_trend_r15"):
        d = trend_dir(r)
        if d is None: return None, "no_trend"
        rmult = 1.5 if variant == "atr_trend_r15" else 1.0
        if d == "LONG":
            entry = price - 0.5 * atr_m; stop = entry - rmult * atr_m; tp = entry + 1.5 * rmult * atr_m
        else:
            entry = price + 0.5 * atr_m; stop = entry + rmult * atr_m; tp = entry - 1.5 * rmult * atr_m
        return {"direction": d, "kind": "limit", "entry": round(entry, 6), "sl": round(stop, 6), "tp": round(tp, 6),
                "ref": "atr_baseline", "rr": 1.5, "mode": "atr", "risk_atr": rmult}, None

    if variant in ("zone_trend", "zone_trend_r15", "zone_trend_prior"):
        zs_all = _zones(r, "macro_prior" if variant == "zone_trend_prior" else None)
        d = trend_dir(r)
        if d is None: return None, "no_trend"
        z = pick_zone(zs_all, "support" if d == "LONG" else "resistance", True)
        if z is None: return None, "no_zone"
        return make(d, z, f"{z['source']}:{z['type']}", 1.2, min_risk_atr=(MIN_RISK_ATR if variant.endswith("_r15") else 0.0))

    if variant in ("zone_fade", "zone_fade_r15", "zone_fade_range_r15"):
        if variant == "zone_fade_range_r15" and reg.get("IS_TREND_STRONG"): return None, "trend_strong"
        zs_all = _zones(r)
        sup = pick_zone(zs_all, "support", True); res = pick_zone(zs_all, "resistance", True)
        cands = []
        if sup is not None: cands.append(("LONG", sup, price - sup["high"]))
        if res is not None: cands.append(("SHORT", res, res["low"] - price))
        if not cands: return None, "no_zone"
        d, z, dist = min(cands, key=lambda x: x[2])
        if dist / atr_of(z) > 0.75: return None, "too_far"
        return make(d, z, f"fade:{z['source']}:{z['type']}", 1.0, min_risk_atr=(MIN_RISK_ATR if variant.endswith("_r15") else 0.0))

    return None, "bad_variant"


def _boot(pnls, n=2000, seed=7):
    if not pnls: return {"lo": None, "hi": None, "p": None}
    rng = random.Random(seed); m = len(pnls); vals = []
    for _ in range(n): vals.append(sum(pnls[rng.randrange(m)] for _ in range(m)))
    vals.sort()
    return {"lo": round(vals[int(0.025 * n)], 2), "hi": round(vals[int(0.975 * n) - 1], 2), "p": round(sum(1 for x in vals if x > 0) / n, 3)}


def weekly(acc, t0, t1, k=4):
    out = []
    for i in range(k):
        lo = t0 + i * (t1 - t0 + 1) // k; hi = t0 + (i + 1) * (t1 - t0 + 1) // k if i < k - 1 else t1 + 1
        out.append(round(sum(float(r["result"]["pnl_r"]) for r in acc if lo <= r["ts"] < hi and (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None), 2))
    return out


def run_ds(ds: dict) -> dict:
    recs = [json.loads(l) for l in gzip.open(f"/tmp/distill_v2/{ds['key']}.jsonl.gz", "rt", encoding="utf-8") if l.strip()]
    mb = bars(f"{ds['root']}/{ds['sym']}/history/{ds['micro']}.jsonl"); m_ts = [b["t"] for b in mb]; m_idx = {b["t"]: i for i, b in enumerate(mb)}
    sym = ds["sym"]; fee, buf = audit_cost_params(sym); policy = load_exit_policy(symbol=sym); fill = ds["fill"]; ms = ds["ms"]
    out = {}
    for v in VARIANTS:
        rows = []; reasons = collections.Counter(); built = 0; dirs = []; modes = collections.Counter()
        for r in recs:
            ts = r["ts"]; i = m_idx.get(ts)
            if i is None: rows.append({"ts": ts, "order": None, "result": None}); continue
            cand, why = build_candidate(r, v)
            if cand is None:
                reasons[why or "reject"] += 1; rows.append({"ts": ts, "order": None, "result": None}); continue
            built += 1; modes[cand.get("mode", "")] += 1
            dirs.append((cand["direction"], r["fwd"].get("4"), r["fwd"].get("24")))
            fwd = mb[i + 1:i + 1 + 600]
            cds = [Candle(open_time=b["t"], open=b["o"], high=b["h"], low=b["l"], close=b["c"], volume=b["v"], close_time=b["t"] + ms) for b in fwd]
            o = OrderPlan(direction=cand["direction"], kind=cand["kind"], entry=cand["entry"], sl=cand["sl"], tp=cand["tp"])
            rr = simulate_order(o, cds, fee, fill, exit_policy=policy, sl_slippage_buffer=buf)
            rows.append({"ts": ts, "order": {k: cand[k] for k in ("direction", "kind", "entry", "sl", "tp")}, "result": asdict(rr), "meta": cand})
        ev = eval_v2.evaluate(rows, [r["ts"] for r in recs], fill, ms, fee, n_folds=3)
        acc, _ = eval_v2.filter_single_position(rows, fill, ms)
        pnls = [float(x["result"]["pnl_r"]) for x in acc if (x.get("result") or {}).get("exit_reason") in ("tp", "sl") and x["result"].get("pnl_r") is not None]
        zero = eval_v2.evaluate([], [r["ts"] for r in recs], fill, ms, fee, n_folds=3)
        g = eval_v2.gate_check(ev, zero)
        t0, t1 = recs[0]["ts"], recs[-1]["ts"]
        a = ev["accepted"]; test = ev["split"]["test"]
        dacc = {}
        for h in (4, 24):
            vs = [(d, f) for d, f4, f24 in dirs if (f := (f4 if h == 4 else f24)) is not None]
            dacc[h] = (sum(1 for d, f in vs if (f > 0) == (d == "LONG")) / len(vs), len(vs)) if vs else (None, 0)
        # fill rate among built orders
        fills = sum(1 for x in acc if (x.get("result") or {}).get("exit_reason") not in ("no_fill", "no_data"))
        out[v] = {"signals": len(recs), "n_recs": len(recs), "built": built, "reasons": dict(reasons), "modes": dict(modes),
                  "acc_orders": a["orders"], "closed": a["closed"], "fill_rate": (fills / a["orders"] if a["orders"] else None),
                  "net": a["total_r"], "gross": a["gross_r"], "fee": a["fee_r"], "win": a["win_rate"],
                  "tp": a["tp"], "sl": a["sl"], "no_fill": a["no_fill"], "open": a["open"],
                  "test": test["total_r"], "test_closed": test["closed"], "folds": [round(f["total_r"], 2) for f in ev["folds"]],
                  "weekly": weekly(acc, t0, t1), "boot": _boot(pnls), "gate": g["accepted"], "gate_checks": g["checks"],
                  "dacc": dacc, "avg_rr": (statistics.mean([x["meta"]["rr"] for x in rows if x.get("meta")]) if built else None),
                  "avg_risk_atr": (statistics.mean([x["meta"]["risk_atr"] for x in rows if x.get("meta")]) if built else None)}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--report", default="docs/notes/exp-zone-order-probe.md"); args = ap.parse_args(argv)
    L = ["# Zone 锚点候选几何 0-LLM 回测：可执行性/费用结构（不期待方向 edge）", "",
         "> 2026-12-18 · `scripts/zone_order_probe.py`；读 `/tmp/distill_v2` 侧车 zones + raw bars。**目标不是创造 alpha，而是检验**：zone 锚点入场/止损/目标 是否比 ATR 基线更可执行（成交率/拒绝原因/RR/费用结构）；LLM 是否/如何参与后续再定。",
         "> 变体：`zone_trend`（趋势方向 + 最近 support/resistance 入场，目标对侧 zone/measured 1.5R）、`zone_trend_prior`（只用 macro_prior zones）、`zone_fade`（靠近 support 做多/resistance 做空）、`zone_fade_range`（排除 IS_TREND_STRONG）、`atr_trend`（同趋势方向，0.5 ATR 回踩/1.0 ATR 止损/1.5 ATR 目标）。",
         "> 口径：限价 fill_window（30m 网格 8 / 4h 网格 4）+ 0.001/边 + SL buffer + ExitPolicy + 单仓位 accepted；所有变体 FAIL 门禁是预期，重点看相对差异与结构。", ""]
    all_out = {}; summary_rows = []
    for ds in DS:
        if not Path(f"/tmp/distill_v2/{ds['key']}.jsonl.gz").exists():
            continue
        res = run_ds(ds); all_out[ds["key"]] = res
        L += [f"## {ds['key']}（{ds['sym']}；{ds['micro']} bars；ts={res['zone_trend']['n_recs']}）", "",
              "| 变体 | signals→built | rejected | orders/closed | fill% | net | gross/fee | win% | TP/SL/no_fill | test | folds | 4周 | 方向acc 4h/24h | avgRR |",
              "|---|---:|---|---:|---:|---:|---|---:|---|---:|---|---|---|---:|"]
        for v in VARIANTS:
            x = res[v]
            rej = ",".join(f"{k}:{n}" for k, n in sorted(x["reasons"].items(), key=lambda kv: -kv[1])[:4]) or "—"
            da = x["dacc"]; dastr = f"{((da[4][0] or 0)*100):.0f}%/{((da[24][0] or 0)*100):.0f}%"
            L.append(f"| {v} | {x['signals']}→{x['built']} | {rej} | {x['acc_orders']}/{x['closed']} | {(100*(x['fill_rate'] or 0)):.0f}% | **{x['net']:+.2f}R** | {x['gross']:+.2f}/{x['fee']:+.2f} | {((x['win'] or 0)*100):.1f}% | {x['tp']}/{x['sl']}/{x['no_fill']} | {x['test']:+.2f} | {x['folds']} | {x['weekly']} | {dastr} | {(x['avg_rr'] or 0):.2f} |")
            summary_rows.append((ds["key"], v, x["built"], x["acc_orders"], x["closed"], x["net"], x["gross"], x["fee"], x["fill_rate"], x["avg_rr"]))
        L += ["", f"- gate 通过: " + ", ".join(f"{v}:{'PASS' if res[v]['gate'] else 'FAIL'}" for v in VARIANTS), ""]
    L += ["## 汇总（所有数据集 × 变体）", "", "| 数据集 | 变体 | built | orders | closed | net | gross | fee | fill% | avgRR |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for row in summary_rows:
        k, v, b, o, c, n, g, f, fr, rr = row
        L.append(f"| {k} | {v} | {b} | {o} | {c} | **{n:+.2f}R** | {g:+.2f} | {f:+.2f} | {(100*(fr or 0)):.0f}% | {(rr or 0):.2f} |")
    L += ["", "## 读法", "",
          "- 看 **built / fill% / avgRR / 拒绝原因 / gross-fee** 的相对差异：zone 锚点是否提高了可执行候选（更少 no_target/too_far）、是否更靠近结构、RR/费用结构是否改善；",
          "- 若所有变体都是 gross≈0/负、net 深负 → 说明即使 zone 改善结构/执行，仍没有方向 edge；LLM 参与只能改善“选方向/选候选”，不能凭空造 edge；",
          "- 门禁/折/周窗用于判断是否有任何子集值得继续；单看 net 会被 regime/费用误导。", ""]
    Path(args.report).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("written", args.report, flush=True)


if __name__ == "__main__":
    main()
