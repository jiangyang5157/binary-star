#!/usr/bin/env python3
"""一次性 Step4 read A/B（0 LLM；不接 workflow/CI）：同策略/同候选 ts，read_mode=none vs required。

- 候选 ts 预注册：baseline read_mode=none 的 enter 信号按时间升序取前 N（默认 24；不看 read 结果）。
- required arm 需先用 `python -m src.stages.strategy_decision BTC --... --read-mode required` 对同一批 ts 生成；
  并使用已存在的 Step3 observation_read artifacts。
- 两臂仅在这 N 个 ts 上模拟（同 fee/slip/规则）；read 只作 filter/veto；n 小，只看方向，不作 edge 结论。
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.strategy_decision.config import load_decision_config  # noqa: E402
from src.store import artifacts  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402
from scripts.eval_strategy_decision import _simulate_symbol, _stats  # noqa: E402


def _enter_ts(recs: List[dict]) -> List[int]:
    return sorted(int(r["ts"]) for r in recs
                  if r.get("read_mode") == "none" and (r.get("decision") or {}).get("action") == "enter")


def _arm_decision(recs: List[dict], ts: int, mode: str):
    for r in recs:
        if int(r["ts"]) == int(ts) and r.get("read_mode") == mode:
            return r
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Step4 read A/B（none vs required）一次性离线评估")
    ap.add_argument("--root", default=None)
    ap.add_argument("--symbols", default="BTCUSDT")
    ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    if args.root:
        os.environ["DATA_ROOT"] = str(Path(args.root).resolve())
    cfg = load_system_config(); dec_cfg = load_decision_config(path="research/step4/base/strategy_decision.vp_regime.yaml")
    root = data_root_for(cfg)
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    all_trades: Dict[str, List[dict]] = {"none": [], "required": []}
    holds: Dict[str, Counter] = {"none": Counter(), "required": Counter()}
    sim_meta: Dict[str, dict] = {}
    arms: Dict[str, List[dict]] = {"none": [], "required": []}
    selected: List[int] = []
    read_stats = {"n": 0, "attempts": 0, "retries": 0, "usage_in": 0, "usage_out": 0, "usage_total": 0}
    read_used_n = 0; gates = Counter(); unavailable = 0
    for sym in symbols:
        recs = artifacts.list_artifacts("strategy_decision", sym, cfg)
        enter = _enter_ts(recs)
        selected = enter[:args.n]                     # pre-registered: chronological first N
        base_arm = [r for r in recs if r.get("read_mode") == "none" and int(r["ts"]) in selected]
        req_arm = [r for r in recs if r.get("read_mode") == "required" and int(r["ts"]) in selected]
        arms["none"] += base_arm; arms["required"] += req_arm
        for arm, rows in (("none", base_arm), ("required", req_arm)):
            sim = _simulate_symbol(sym, rows, cfg, dec_cfg)
            all_trades[arm] += sim["trades"]; holds[arm].update(sim["hold_reasons"])
            sim_meta[arm] = {"decisions": len(rows), "enter": sim["enter_signals"],
                             "pending_timeout": sim["pending_timeout"], "open_end": sim["open_end"],
                             "busy": sim["skipped_busy"]}
        for r in req_arm:
            d = r.get("decision") or {}
            if r.get("read_used"): read_used_n += 1
            if d.get("degraded"): unavailable += 1
            for c in d.get("reason_codes") or []:
                if str(c).startswith("read_"): gates[str(c)] += 1
        # Step3 read usage for selected ts (observation_read artifacts)
        rrecs = artifacts.list_artifacts("observation_read", sym, cfg)
        sel_set = set(selected)
        for r in rrecs:
            if int(r.get("ts") or 0) in sel_set:
                read_stats["n"] += 1
                llm = r.get("llm") or {}
                read_stats["attempts"] += int(llm.get("attempts") or 0)
                if int(llm.get("attempts") or 0) > 1: read_stats["retries"] += 1
                u = llm.get("usage_total") or llm.get("usage") or {}
                for k in ("in", "out", "total"): read_stats["usage_" + k] += int(u.get(k) or 0)
    base_st = _stats(all_trades["none"]); req_st = _stats(all_trades["required"])
    L: List[str] = ["# Step4 read A/B（none vs required；一次性；0 LLM 评估；不接 workflow/CI）", "",
                    f"> 数据根：`{root}`；symbols={symbols}；候选规则（预注册）：baseline read_mode=none 的 enter 信号按时间升序前 **{args.n}** 个；"
                    f"selected={len(selected)} ts；同策略/同参数/同模拟器；read_mode=required 只作 filter/veto（bias 同向 + confidence≥{dec_cfg.get('read',{}).get('min_confidence',0.55)} + alignment≠conflicting；缺失/不符→hold）。", "",
                    "## 0. 候选选择（预注册）", "",
                    f"- baseline enter 信号总数：{len(_enter_ts(artifacts.list_artifacts('strategy_decision', symbols[0], cfg))) if symbols else 0}；取按时间前 {args.n}：{selected}", "",
                    "## 1. 两臂结果（只在这 N 个候选 ts 上模拟；n 很小，只看方向）", "",
                    "| arm | decisions | enter signals | closed | win rate | net R | avg R | gross R | fee R | max DD | TP/SL | pending timeout | busy skip | read_used |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|"]
    for arm, st in (("none", base_st), ("required", req_st)):
        m = sim_meta.get(arm, {})
        if st.get("n"):
            L.append(f"| {arm} | {m.get('decisions',0)} | {m.get('enter',0)} | {st['n']} | {st['win_rate']:.1%} | {st['net_r']:.3f} | {st['avg_r']:.3f} | {st['gross_r']:.1f} | {st['fee']:.1f} | {st['max_dd_r']:.2f} | {st['tp_n']}/{st['sl_n']} | {m.get('pending_timeout',0)} | {m.get('busy',0)} | {read_used_n if arm=='required' else 0} |")
        else:
            L.append(f"| {arm} | {m.get('decisions',0)} | {m.get('enter',0)} | 0 | — | — | — | — | — | — | — | {m.get('pending_timeout',0)} | {m.get('busy',0)} | {read_used_n if arm=='required' else 0} |")
    L += ["", "## 2. read 过滤/失败", "",
          f"- required arm read_used={read_used_n}/{len(arms['required'])}；degraded（read unavailable）={unavailable}；read gate 原因：{dict(gates)}",
          f"- required arm hold 原因 top：{dict(holds['required'].most_common(12))}",
          f"- baseline arm hold 原因 top：{dict(holds['none'].most_common(12))}", "",
          "## 3. Step3 read 成本（仅这 N 个候选 ts）", "",
          f"- observation_read artifacts：{read_stats['n']}（应为 {len(selected)}）；attempts 合计 {read_stats['attempts']}（含重试 read {read_stats['retries']} 条）；usage_total：in={read_stats['usage_in']} / out={read_stats['usage_out']} / total={read_stats['usage_total']} tokens", "",
          "## 4. 限制", "",
          "- 候选只取 baseline enter 的前 N 个 → 时间/regime 偏置；两臂只在这 N 个 ts 上模拟，和完整 baseline（1411）不完全可比；",
          "- n 很小；只看 read 过滤是否改善信号质量/flow 是否通；不宣称 accuracy/edge；",
          "- read 只作过滤，不改 entry/SL/TP/qty；Step3 价值最终还需更大样本/Step4 集成验证；",
          "- read 成本只统计这些 ts 的 observation_read usage_total（失败 read 不落 artifact，成本不完整）；", ""]
    md = "\n".join(L) + "\n"
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8"); print(f"written {args.out}")
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
