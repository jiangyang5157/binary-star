#!/usr/bin/env python3
"""成本感知候选几何 0-LLM 探针（zone / ATR 基线 + fee_R / min risk% / 成本后 RR 约束）。

在 zone_order_probe 的结论上：候选单必须带成本感知约束：
  required risk = max(结构性风险, min_risk_atr*ATR, min_risk_pct*entry)
  fee_R = 2*fee*entry/required_risk  <= max_fee_r
  target = 对侧结构 zone（若 net RR 够）否则 measured（使 net RR >= min_net_rr）
  net_rr = reward/risk - fee_R >= min_net_rr
比较 C1–C4 配置 × {zone_trend, zone_fade, atr_trend}；仍 0-LLM、单仓位 accepted、同口径。
"""
from __future__ import annotations

import argparse, bisect, collections, gzip, json, random, statistics, sys
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from src.execution.exit_policy import audit_cost_params, load_exit_policy  # noqa: E402
from src.pipeline import eval_v2  # noqa: E402
from src.pipeline.data import Candle  # noqa: E402
from src.stages.simulate import simulate_order  # noqa: E402
from src.strategies.base import OrderPlan  # noqa: E402

from zone_order_probe import DS, FEE, ZONE_BUF_ATR, MAX_ENTRY_ATR, bars, trend_dir, _zones, _boot, weekly  # noqa: E402

CFGS = {
    "C1": {"min_risk_pct": 0.008, "min_risk_atr": 1.5, "max_fee_r": 0.25, "min_net_rr": 0.8},
    "C2": {"min_risk_pct": 0.012, "min_risk_atr": 1.5, "max_fee_r": 0.17, "min_net_rr": 1.0},
    "C3": {"min_risk_pct": 0.020, "min_risk_atr": 1.5, "max_fee_r": 0.10, "min_net_rr": 1.0},
    "C4": {"min_risk_pct": 0.008, "min_risk_atr": 1.5, "max_fee_r": 0.25, "min_net_rr": 1.0},
}
MODES = ["zone_trend", "zone_fade", "atr_trend"]


def _pick(zs: List[dict], side: str, price: float) -> Optional[dict]:
    if side == "support":
        c = [z for z in zs if z["side"] == "support" and z["high"] < price]
        return min(c, key=lambda z: price - z["high"]) if c else None
    c = [z for z in zs if z["side"] == "resistance" and z["low"] > price]
    return min(c, key=lambda z: z["low"] - price) if c else None


def _raw_candidate(r: dict, mode: str) -> Tuple[Optional[dict], Optional[str]]:
    """返回原始结构候选：direction, entry, raw_stop, atr, zone/source, structural target."""
    price = r["price"]; atr_m = r["atr_macro"] or 0.0; atr_mi = r["atr_micro"] or 0.0; reg = r["regime"]
    if atr_m <= 0: return None, "no_atr"
    zs_all = _zones(r)
    def atr_of(z): return atr_m if z["source"] != "micro_current" else (atr_mi or atr_m)
    if mode == "atr_trend":
        d = trend_dir(r)
        if d is None: return None, "no_trend"
        atr = atr_m; entry = price - 0.5 * atr if d == "LONG" else price + 0.5 * atr
        stop = entry - 1.0 * atr if d == "LONG" else entry + 1.0 * atr
        return {"direction": d, "entry": entry, "stop": stop, "atr": atr, "ref": "atr", "struct_tp": None, "min_rr": 1.2}, None
    if mode == "zone_trend":
        d = trend_dir(r)
        if d is None: return None, "no_trend"
        z = _pick(zs_all, "support" if d == "LONG" else "resistance", price)
        if z is None: return None, "no_zone"
    elif mode == "zone_fade":
        if reg.get("IS_TREND_STRONG"): return None, "trend_strong"
        sup = _pick(zs_all, "support", price); res = _pick(zs_all, "resistance", price)
        cands = []
        if sup: cands.append(("LONG", sup, price - sup["high"]))
        if res: cands.append(("SHORT", res, res["low"] - price))
        if not cands: return None, "no_zone"
        d, z, dist = min(cands, key=lambda x: x[2])
        if dist / atr_of(z) > 0.75: return None, "too_far"
    else:
        return None, "bad_mode"
    atr = atr_of(z)
    entry = z["high"] if d == "LONG" else z["low"]
    if (d == "LONG" and entry >= price) or (d == "SHORT" and entry <= price): return None, "entry_side"
    if abs(entry - price) / atr > MAX_ENTRY_ATR: return None, "too_far"
    stop = (z["low"] - ZONE_BUF_ATR * atr) if d == "LONG" else (z["high"] + ZONE_BUF_ATR * atr)
    # structural target: nearest opposite zone
    tp = None
    if d == "LONG":
        opp = [q for q in zs_all if q["side"] == "resistance" and q["low"] > entry]
        if opp: tp = min(opp, key=lambda q: q["low"])["low"]
    else:
        opp = [q for q in zs_all if q["side"] == "support" and q["high"] < entry]
        if opp: tp = max(opp, key=lambda q: q["high"])["high"]
    return {"direction": d, "entry": entry, "stop": stop, "atr": atr, "ref": f"{z['source']}:{z['type']}", "struct_tp": tp, "min_rr": 1.2 if mode == "zone_trend" else 1.0}, None


def build(r: dict, mode: str, cfg: dict) -> Tuple[Optional[dict], Optional[str]]:
    raw, why = _raw_candidate(r, mode)
    if raw is None: return None, why
    d = raw["direction"]; entry = raw["entry"]; atr = raw["atr"]; price = r["price"]
    risk0 = abs(entry - raw["stop"])
    need = max(risk0, cfg["min_risk_atr"] * atr, cfg["min_risk_pct"] * entry)
    stop = entry - need if d == "LONG" else entry + need
    fee_r = 2 * FEE * entry / need
    if fee_r > cfg["max_fee_r"]: return None, "fee_r_too_high"
    fee_cost = 2 * FEE * entry
    # nominal target needed to meet min_net_rr after fee
    tp_need = entry + (cfg["min_net_rr"] * need + fee_cost) if d == "LONG" else entry - (cfg["min_net_rr"] * need + fee_cost)
    tp = raw["struct_tp"]; tmode = "zone"
    if tp is None or (d == "LONG" and tp < tp_need) or (d == "SHORT" and tp > tp_need):
        tp = tp_need; tmode = "measured"
    reward = (tp - entry) if d == "LONG" else (entry - tp); risk = abs(entry - stop)
    net_rr = reward / risk - fee_r
    if net_rr < cfg["min_net_rr"] - 1e-9: return None, "net_rr_low"
    if tp <= 0 or stop <= 0: return None, "non_finite"
    if abs(entry - price) / atr > MAX_ENTRY_ATR: return None, "too_far"
    return {"direction": d, "kind": "limit", "entry": round(entry, 6), "sl": round(stop, 6), "tp": round(tp, 6),
            "ref": raw["ref"], "risk_pct": round(risk / entry * 100, 2), "fee_r": round(fee_r, 3), "net_rr": round(net_rr, 2),
            "rr_nominal": round(reward / risk, 2), "target_mode": tmode, "risk_atr": round(risk / atr, 2)}, None


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--report", default="docs/notes/exp-cost-aware-order-probe.md"); args = ap.parse_args(argv)
    L = ["# 成本感知候选几何 0-LLM 探针（fee_R / min risk% / 成本后 RR）", "",
         "> 2026-12-18 · `scripts/cost_aware_order_probe.py`。在 zone_order_probe 基础上加成本约束：`required risk = max(结构风险, min_risk_atr*ATR, min_risk_pct*entry)`；`fee_R = 2*fee*entry/risk ≤ max_fee_r`；target=对侧结构 zone（不足则 measured 使 net RR 达标）；`net_rr = reward/risk − fee_R ≥ min_net_rr`。",
         "> 配置：C1(min_risk 0.8%/fee≤0.25/netRR≥0.8)、C2(1.2%/0.17/1.0)、C3(2.0%/0.10/1.0)、C4(0.8%/0.25/1.0)；模式 zone_trend / zone_fade / atr_trend。仍 0-LLM、同口径（0.001/边 + SL buffer + ExitPolicy + 单仓位 accepted）。", "",
         "## 0. 原始 zone 候选（无成本约束）的 risk%/fee_R 中位数（解释为什么需要 floor）", "",
         "| 数据集 | 事件 | 中位 risk% 价格 | 中位 fee_R | 中位名义 RR |", "|---|---:|---:|---:|---:|"]
    DS_RAW = {}
    for ds in DS:
        if not Path(f"/tmp/distill_v2/{ds['key']}.jsonl.gz").exists(): continue
        recs = [json.loads(l) for l in gzip.open(f"/tmp/distill_v2/{ds['key']}.jsonl.gz", "rt", encoding="utf-8") if l.strip()]
        DS_RAW[ds["key"]] = recs
        rp, fr, rr = [], [], []
        for r in recs:
            for mode in ("zone_trend", "zone_fade"):
                raw, _ = _raw_candidate(r, mode)
                if raw is None: continue
                risk = abs(raw["entry"] - raw["stop"]); entry = raw["entry"]
                if risk <= 0: continue
                rp.append(risk / entry * 100); fr.append(2 * FEE * entry / risk)
                if raw.get("struct_tp"):
                    rew = abs(raw["struct_tp"] - entry); rr.append(rew / risk)
        if rp:
            L.append(f"| {ds['key']} | {len(rp)} | {statistics.median(rp):.2f}% | {statistics.median(fr):.2f} | {(statistics.median(rr) if rr else 0):.2f} |")
    L.append("")
    summary = []
    for ds in DS:
        recs = DS_RAW.get(ds["key"])
        if not recs: continue
        mb = bars(f"{ds['root']}/{ds['sym']}/history/{ds['micro']}.jsonl"); m_ts = [b["t"] for b in mb]; m_idx = {b["t"]: i for i, b in enumerate(mb)}
        sym = ds["sym"]; fee, buf = audit_cost_params(sym); policy = load_exit_policy(symbol=sym); fill = ds["fill"]; ms = ds["ms"]
        L += [f"## {ds['key']}（{ds['sym']}；ts={len(recs)}）", "",
              "| 配置 | 模式 | built | 拒绝(top) | orders/closed | fill% | net | gross/fee | win% | TP/SL/no_fill | risk% | fee_R | netRR | test | folds | 4周 |", "|---|---|---:|---|---:|---:|---:|---|---:|---|---:|---:|---:|---:|---|---|"]
        for cname, cfg in CFGS.items():
            for mode in MODES:
                rows = []; reasons = collections.Counter(); built = 0
                for r in recs:
                    ts = r["ts"]; i = m_idx.get(ts)
                    if i is None: rows.append({"ts": ts, "order": None, "result": None}); continue
                    cand, why = build(r, mode, cfg)
                    if cand is None:
                        reasons[why or "reject"] += 1; rows.append({"ts": ts, "order": None, "result": None}); continue
                    built += 1
                    fwd = mb[i + 1:i + 1 + 600]
                    cds = [Candle(open_time=b["t"], open=b["o"], high=b["h"], low=b["l"], close=b["c"], volume=b["v"], close_time=b["t"] + ms) for b in fwd]
                    o = OrderPlan(direction=cand["direction"], kind=cand["kind"], entry=cand["entry"], sl=cand["sl"], tp=cand["tp"])
                    rr = simulate_order(o, cds, fee, fill, exit_policy=policy, sl_slippage_buffer=buf)
                    rows.append({"ts": ts, "order": {k: cand[k] for k in ("direction", "kind", "entry", "sl", "tp")}, "result": asdict(rr), "meta": cand})
                ev = eval_v2.evaluate(rows, [r["ts"] for r in recs], fill, ms, fee, n_folds=3)
                acc, _ = eval_v2.filter_single_position(rows, fill, ms)
                pnls = [float(x["result"]["pnl_r"]) for x in acc if (x.get("result") or {}).get("exit_reason") in ("tp", "sl") and x["result"].get("pnl_r") is not None]
                zero = eval_v2.evaluate([], [r["ts"] for r in recs], fill, ms, fee, n_folds=3); g = eval_v2.gate_check(ev, zero)
                a = ev["accepted"]; test = ev["split"]["test"]
                metas = [x["meta"] for x in rows if x.get("meta")]
                avg = lambda k: (statistics.mean([m[k] for m in metas]) if metas else 0.0)
                fills = sum(1 for x in acc if (x.get("result") or {}).get("exit_reason") not in ("no_fill", "no_data"))
                rej = ",".join(f"{k}:{n}" for k, n in sorted(reasons.items(), key=lambda kv: -kv[1])[:3]) or "—"
                L.append(f"| {cname} | {mode} | {built} | {rej} | {a['orders']}/{a['closed']} | {(100*(fills/a['orders'] if a['orders'] else 0)):.0f}% | **{a['total_r']:+.2f}R** | {a['gross_r']:+.2f}/{a['fee_r']:+.2f} | {((a['win_rate'] or 0)*100):.1f}% | {a['tp']}/{a['sl']}/{a['no_fill']} | {avg('risk_pct'):.2f}% | {avg('fee_r'):.2f} | {avg('net_rr'):.2f} | {test['total_r']:+.2f} | {[round(f['total_r'],2) for f in ev['folds']]} | {weekly(acc, recs[0]['ts'], recs[-1]['ts'])} |")
                summary.append((ds["key"], cname, mode, built, a["orders"], a["closed"], a["total_r"], a["gross_r"], a["fee_r"], avg("risk_pct"), avg("fee_r"), avg("net_rr"), g["accepted"]))
        L.append("")
    L += ["## 汇总（负/正与费用）", "", "| 数据集 | 配置 | 模式 | built | orders | closed | net | gross | fee | risk% | fee_R | netRR | gate |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for row in summary:
        L.append(f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]} | {row[5]} | **{row[6]:+.2f}R** | {row[7]:+.2f} | {row[8]:+.2f} | {row[9]:.2f}% | {row[10]:.2f} | {row[11]:.2f} | {'PASS' if row[12] else 'FAIL'} |")
    L += ["", "## 读法", "",
          "- 成本约束会让一部分候选被拒（fee_R 过高 / net RR 不足 / too_far），样本量下降；重点看：约束后是否还有足够 fills、费用/净亏是否收敛、BTC 是否仍负、XAUT 是否几乎没有可执行候选；",
          "- 若成本约束后仍全负且不优于 ATR 基线 → 成本感知几何只能减少无效单，仍不能创造 edge；LLM/策略必须提供选择 edge；",
          "- XAUT 如果 min_risk_pct 0.8–2% 才能满足 fee_R，意味着止损要放到 5–15 ATR，需重新评估该品种/周期/费率（maker/更长持有）。", ""]
    Path(args.report).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("written", args.report, "rows", len(summary), flush=True)


if __name__ == "__main__":
    main()
