#!/usr/bin/env python3
"""评估某个 Timeframe Profile 在独立数据根上的真实产物（feature→read→decision→audit）。

只读；0 LLM。输出 accepted/all 指标、3/6 折、4 周窗、bootstrap、与零基线门禁、成本/毛 edge 分解。
用法:
  BINARY_STAR_PROFILE=swing_1h_4h BINARY_STAR_DATA_ROOT=/tmp/bs_swing \
      python3 scripts/eval_profile_run.py --symbol BTCUSDT --out docs/notes/exp-swing-1h-4h.md
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import random
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.execution.exit_policy import audit_params  # noqa: E402
from src.pipeline import eval_v2, profile  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.stages import common  # noqa: E402
from src.store import keys, query  # noqa: E402


def _boot(pnls: List[float], n: int = 3000, seed: int = 7) -> dict:
    if not pnls:
        return {"lo": None, "hi": None, "p_positive": None, "n": 0}
    rng = random.Random(seed); m = len(pnls); vals = []
    for _ in range(n):
        vals.append(sum(pnls[rng.randrange(m)] for _ in range(m)))
    vals.sort()
    return {"n": m, "lo": round(vals[int(0.025 * n)], 2), "hi": round(vals[int(0.975 * n) - 1], 2),
            "p_positive": round(sum(1 for x in vals if x > 0) / n, 3)}


def _fmt(x, nd=2):
    return "—" if x is None else (f"{x:+.{nd}f}" if isinstance(x, float) else str(x))


def _weekly(rows: List[dict], t0: int, t1: int, weeks: int = 4) -> List[dict]:
    out = []
    span = max(1, t1 - t0 + 1)
    for i in range(weeks):
        lo = t0 + i * span // weeks
        hi = t0 + (i + 1) * span // weeks if i < weeks - 1 else t1 + 1
        fr = [r for r in rows if lo <= int(r.get("ts") or 0) < hi]
        pnls = [float(r["result"]["pnl_r"]) for r in fr
                if (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None]
        out.append({"i": i + 1, "from": keys.iso_of(lo), "to": keys.iso_of(hi - 1), "closed": len(pnls),
                    "r": round(sum(pnls), 2)})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate a profile run from real artifacts (read-only, 0 LLM)")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--profile", default="swing_1h_4h")
    ap.add_argument("--data-root", default="/tmp/bs_swing")
    ap.add_argument("--out", default=None)
    ap.add_argument("--title", default="swing_1h_4h")
    args = ap.parse_args(argv)
    os.environ["BINARY_STAR_PROFILE"] = args.profile
    os.environ["BINARY_STAR_DATA_ROOT"] = args.data_root
    profile._CACHE.clear()
    cfg = load_system_config()
    sym = common.resolve(args.symbol, cfg)
    prof = profile.active_profile(cfg)
    micro_ms = common.micro_ms_of(cfg)
    fill_window = int(audit_params(sym)["fill_window"])
    fee = float(audit_params(sym)["taker_fee_rate"])
    rows_all = query.decision_rows(sym, cfg)
    rows = []
    for r in rows_all:
        chosen = r.get("chosen") or {}
        order = chosen.get("order")
        if not order:
            rows.append({"ts": int(r["ts"]), "order": None, "result": None})
            continue
        rows.append({"ts": int(r["ts"]), "order": order, "result": r.get("result")})
    usable_ts = [int(r["ts"]) for r in rows]
    ev3 = eval_v2.evaluate(rows, usable_ts, fill_window, micro_ms, fee, n_folds=3)
    ev6 = eval_v2.evaluate(rows, usable_ts, fill_window, micro_ms, fee, n_folds=6)
    acc, skipped = eval_v2.filter_single_position(rows, fill_window, micro_ms)
    pnls = [float(r["result"]["pnl_r"]) for r in acc
            if (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None]
    boot = _boot(pnls)
    zero_eval = eval_v2.evaluate([], usable_ts, fill_window, micro_ms, fee, n_folds=3)
    gate = eval_v2.gate_check(ev3, zero_eval)
    t0, t1 = min(usable_ts), max(usable_ts)
    wk = _weekly(acc, t0, t1, 4)
    a = ev3["accepted"]; allm = ev3["all"]; test = ev3["split"]["test"]; train = ev3["split"]["train"]
    fee_per = (a["fee_r"] / a["closed"]) if a["closed"] else None
    gross_per = (a["gross_r"] / a["closed"]) if a["closed"] else None
    now = _dt.datetime.now(_dt.timezone.utc)
    # read macro 分布
    from collections import Counter
    macro_dist = Counter((r.get("read") or {}).get("macro") or "—" for r in rows_all)
    L = [f"# {args.title}：真实产物评估（{sym}，{prof['id']}，rule-read 0 LLM）", "",
         f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{args.data_root}` · 区间 {keys.iso_of(t0)} .. {keys.iso_of(t1)}（{(t1-t0)/86400000+1:.1f}d）· 决策 ts={len(rows)} · 网格={prof['decision_interval_minutes']:.0f}m（micro={prof['micro']}/macro={prof['macro']}）",
         f"> 成本：fee {fee}/边 + SL buffer（来自 execution/symbol）；pending {prof['pending_timeout_minutes']:.0f}min → fill_window {fill_window} micro bars；accepted=live 单仓位近似。",
         "> 门禁：与**零基线**（baseline total=0，即绝对门槛：test>1R、accepted/train>0、≥2/3 折正、fills≥15/test≥5、breakeven fee≥0.0008）比较；并非相对某候选。", "",
         "## 核心指标", "",
         "| 口径 | 订单/成交/closed | net R | 毛 R | fee R | 每笔净 R | 每笔毛 R | 每笔 fee R | win% | breakeven fee/边 | avg risk% | max DD |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for label, m in (("all（不滤重叠）", allm), ("accepted（单仓位）", a)):
        per_net = m["total_r"] / m["closed"] if m["closed"] else None
        per_gross = m["gross_r"] / m["closed"] if m["closed"] else None
        per_fee = m["fee_r"] / m["closed"] if m["closed"] else None
        L.append(f"| {label} | {m['orders']}/{m['fills']}/{m['closed']} | **{_fmt(m['total_r'])}** | {_fmt(m['gross_r'])} | {_fmt(m['fee_r'])} | {_fmt(per_net, 3)} | {_fmt(per_gross, 3)} | {_fmt(per_fee, 3)} | {m['win_rate']*100 if m['win_rate'] is not None else '—'} | {m['breakeven_fee']} | {m['avg_risk_pct']} | {_fmt(m['max_dd_r'])} |")
    L += ["", f"- accepted closed={a['closed']}（fills={a['fills']}，no_fill={a['no_fill']}，open={a['open']}）；skip overlap={len(skipped)}", "",
          "## 分段 / 折 / 周窗 / bootstrap", "",
          "| 口径 | net R | closed |", "|---|---:|---:|",
          f"| train（70%）| {_fmt(train['total_r'])} | {train['closed']} |",
          f"| test（30%）| {_fmt(test['total_r'])} | {test['closed']} |"]
    for i, f in enumerate(ev3["folds"], 1):
        L.append(f"| 3 折 F{i} | {_fmt(f['total_r'])} | {f['closed']} |")
    for i, f in enumerate(ev6["folds"], 1):
        L.append(f"| 6 折 F{i} | {_fmt(f['total_r'])} | {f['closed']} |")
    for w in wk:
        L.append(f"| 4 周窗 W{w['i']}（{w['from'][5:10]}..{w['to'][5:10]}）| {_fmt(w['r'])} | {w['closed']} |")
    L += ["", f"- bootstrap（accepted closed pnls, 3000 次）：95% CI [{_fmt(boot['lo'])}, {_fmt(boot['hi'])}] · P(>0)={boot['p_positive']}",
          f"- 3 折 folds：{[round(f['total_r'], 2) for f in ev3['folds']]}；6 折：{[round(f['total_r'], 2) for f in ev6['folds']]}",
          f"- 4 周窗：{[w['r'] for w in wk]}",
          f"- read.macro 分布：{dict(macro_dist)}", "",
          "## 门禁（零基线）", "",
          f"- **{'PASS' if gate['accepted'] else 'FAIL'}**：{ {k: v for k, v in gate['checks'].items()} }",
          f"- 通过项：{[k for k, v in gate['checks'].items() if v]}；失败项：{[k for k, v in gate['checks'].items() if not v]}", "",
          "## 解读要点", "",
          f"- **每笔毛 edge ≈ {_fmt(gross_per, 3)}R/笔 vs 每笔 fee ≈ {_fmt(fee_per, 3)}R/笔**（avg risk {a['avg_risk_pct']}%）。",
          "- 若毛 edge 仍 ≈0 且不过门禁 → 高周期/宽风险并未带来可覆盖成本的 edge；若毛 edge 转正且覆盖 fee → 才值得下一步（更多样本/LLM 对照/策略适配）。",
          "- 局限：swing 的指标/regime 阈值用「与 legacy 相同 regime 占比」校准（见 exp-swing-calibration），非逐参数优化；180d、单品种 BTC、rule-read；4h 决策样本仍有限；regime 阈值/指标长度可再研究。", ""]
    md = "\n".join(L) + "\n"
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
