#!/usr/bin/env python3
"""评估 LLM-as-strategy 薄 pilot 的 JSONL 结果（只读；0 LLM）。"""
from __future__ import annotations

import argparse
import collections
import json
import math
import random
import statistics
from datetime import datetime, timezone
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pipeline import eval_v2  # noqa: E402
from src.stages import common  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402


def _boot(pnls, n=3000, seed=7):
    if not pnls:
        return {"lo": None, "hi": None, "p": None}
    rng = random.Random(seed); m = len(pnls); vals = []
    for _ in range(n):
        vals.append(sum(pnls[rng.randrange(m)] for _ in range(m)))
    vals.sort()
    return {"lo": round(vals[int(0.025 * n)], 2), "hi": round(vals[int(0.975 * n) - 1], 2),
            "p": round(sum(1 for x in vals if x > 0) / n, 3)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--inp", default="/tmp/llm_strategy_pilot/results.jsonl")
    ap.add_argument("--out", default="docs/notes/exp-llm-strategy-pilot.md")
    ap.add_argument("--rules", default="accepted 24 closed −7.10R, test −2.31, 3 折 [−3.49,−1.30,−2.31], 4 周窗 [−2.66,−0.89,−2.33,−1.22], gross +2.65, fee +9.75（rule_momentum 基线）")
    args = ap.parse_args(argv)
    recs = [json.loads(l) for l in open(args.inp, encoding="utf-8") if l.strip()]
    rows = []; usable = []
    acts = collections.Counter(); rejects = collections.Counter(); errors = 0; parsed = 0
    dir_ok = {"4h": [0, 0], "24h": [0, 0]}
    for r in recs:
        ts = int(r["ts"]); usable.append(ts)
        if r.get("error"):
            errors += 1; rows.append({"ts": ts, "order": None, "result": None}); continue
        dec = r.get("decision") or {}
        acts[str(dec.get("action") or "?")] += 1
        if not dec:
            parsed += 0
        else:
            parsed += 1
        if r.get("reject"):
            rejects[r["reject"]] += 1
        act = str(dec.get("action") or "")
        for h, key in (("4h", "fwd_4h"), ("24h", "fwd_24h")):
            f = r.get(key)
            if f is not None and (act.startswith("LONG") or act.startswith("SHORT")):
                dir_ok[h][1] += 1
                if (f > 0) == act.startswith("LONG"):
                    dir_ok[h][0] += 1
        op = r.get("order_plan"); res = r.get("result")
        if op and res:
            rows.append({"ts": ts, "order": op, "result": res})
        else:
            rows.append({"ts": ts, "order": None, "result": None})
    # base rates from all recs with fwd
    base = {}
    for h, key in (("4h", "fwd_4h"), ("24h", "fwd_24h")):
        vs = [r[key] for r in recs if r.get(key) is not None]
        if vs:
            up = sum(1 for x in vs if x > 0) / len(vs)
            base[h] = {"n": len(vs), "up": up, "down": 1 - up, "major": max(up, 1 - up), "mean": statistics.mean(vs)}
    cfg_candidates = ["BINARY_STAR_PROFILE", "BINARY_STAR_DATA_ROOT"]
    import os
    os.environ["BINARY_STAR_PROFILE"] = "1h_4h"; os.environ["BINARY_STAR_DATA_ROOT"] = "/tmp/bs_1h_4h_legacy"
    cfg = load_system_config()
    micro_ms = common.micro_ms_of(cfg)
    ev = eval_v2.evaluate(rows, sorted(usable), 4, micro_ms, 0.001, n_folds=3)
    ev6 = eval_v2.evaluate(rows, sorted(usable), 4, micro_ms, 0.001, n_folds=6)
    acc, skipped = eval_v2.filter_single_position(rows, 4, micro_ms)
    pnls = [float(r["result"]["pnl_r"]) for r in acc if (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None]
    boot = _boot(pnls)
    zero = eval_v2.evaluate([], sorted(usable), 4, micro_ms, 0.001, n_folds=3)
    gate = eval_v2.gate_check(ev, zero)
    t0, t1 = min(usable), max(usable)
    wk = []
    for i in range(4):
        lo = t0 + i * (t1 - t0 + 1) // 4; hi = t0 + (i + 1) * (t1 - t0 + 1) // 4 if i < 3 else t1 + 1
        wk.append(round(sum(float(r["result"]["pnl_r"]) for r in acc if lo <= r["ts"] < hi
                            and (r["result"] or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None), 2))
    a = ev["accepted"]; test = ev["split"]["test"]; train = ev["split"]["train"]
    u = [r.get("usage") or {} for r in recs if r.get("usage")]
    tin = sum(int(x.get("in") or 0) for x in u); tout = sum(int(x.get("out") or 0) for x in u)
    el = [r.get("elapsed_s") for r in recs if r.get("elapsed_s") is not None]
    def f(x, nd=2, sign=False):
        return "—" if x is None else (f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}")
    L = ["# LLM-as-Strategy 薄 pilot 结果（BTC 180d `1h_4h`，every=2 → 8h 网格）", "",
         f"> 生成：{datetime.now(timezone.utc).isoformat(timespec='seconds')} · 输入 `{args.inp}` · prompt `config/prompts/strategy_master.md` + `config/prompts/strategy_vp_structure.md`（hash `{recs[0].get('prompt_hash') if recs else '—'}`）· model `{recs[0].get('model') if recs else '—'}`",
         f"> 数据：`/tmp/bs_1h_4h_legacy`（BTC 180d；4h 特征，every=2 → 8h 决策）；文本快照（VP+指标+regime+derived+最近 K 线）；validator 后模拟（fee 0.001/边 + SL buffer 10 + ExitPolicy + single-position）。", "",
         "## 调用/行为统计", "",
         f"- 记录 ts：{len(recs)} · 有 decision：{parsed} · 调用/API 错误：{errors} · 模拟错误：{sum(1 for r in recs if r.get('sim_error'))}",
         f"- action 分布：{dict(acts)}；validator 拒绝：{dict(rejects)}",
         f"- token：in={tin} · out={tout} · 平均 in/out={tin//max(1,len(u))}/{tout//max(1,len(u))} · 平均耗时={f(statistics.mean(el),1) if el else '—'}s；总耗时≈{f(sum(el),0) if el else '—'}s（并发）",
         f"- 方向：4h {dir_ok['4h'][0]}/{dir_ok['4h'][1]} = {f(100*dir_ok['4h'][0]/dir_ok['4h'][1],1) if dir_ok['4h'][1] else '—'}%（base 多数 {f(100*base['4h']['major'],1) if '4h' in base else '—'}%）；24h {dir_ok['24h'][0]}/{dir_ok['24h'][1]} = {f(100*dir_ok['24h'][0]/dir_ok['24h'][1],1) if dir_ok['24h'][1] else '—'}%（base 多数 {f(100*base['24h']['major'],1) if '24h' in base else '—'}%）", "",
         "## 核心指标（accepted 单仓位）", "",
         "| 指标 | 值 |", "|---|---:|",
         f"| accepted orders/closed | {a['orders']}/{a['closed']} |",
         f"| accepted net | **{f(a['total_r'],2,True)}R** |",
         f"| gross / fee | {f(a['gross_r'],2,True)} / {f(a['fee_r'],2,True)} |",
         f"| win% / TP / SL / no_fill / open | {f(a['win_rate']*100,1) if a['win_rate'] is not None else '—'}% / {a['tp']} / {a['sl']} / {a['no_fill']} / {a['open']} |",
         f"| avg risk% / breakeven fee | {a['avg_risk_pct']} / {a['breakeven_fee']} |",
         f"| train / test | {f(train['total_r'],2,True)} / **{f(test['total_r'],2,True)}**（test closed {test['closed']}） |",
         f"| 3 折 | {[round(x['total_r'],2) for x in ev['folds']]} |",
         f"| 6 折 | {[round(x['total_r'],2) for x in ev6['folds']]} |",
         f"| 4 周窗 | {wk} |",
         f"| bootstrap | [{f(boot['lo'],2,True)},{f(boot['hi'],2,True)}] · P(>0)={boot['p']} |",
         f"| 零基线门禁 | **{'PASS' if gate['accepted'] else 'FAIL'}**：通过 {[k for k,v in gate['checks'].items() if v]}；失败 {[k for k,v in gate['checks'].items() if not v]} |", "",
         "## 对比", "",
         f"- 同数据 rule 基线：{args.rules}",
         "- LLM-as-strategy 是否更强：看 accepted net/test/folds/周窗/门禁；若仍不过且无 OOS 优势 → 不支持该方向；若明显更强（尤其 test/折/周窗/成本后）→ 再做 29d/60d OOS 与多策略验证。", "",
         "## 局限", "",
         "- 单次 prompt 版本、未调 prompt；every=2（8h 网格，545 决策）而非全 4h；文本快照无图；单品种 BTC 180d；temp=0.2 非确定性（raw 已存可 replay）；validator 规则较严；单向验证（OOS 留待后续）。", ""]
    md = "\n".join(L) + "\n"
    Path(args.out).write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
