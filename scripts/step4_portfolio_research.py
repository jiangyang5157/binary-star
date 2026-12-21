#!/usr/bin/env python3
"""Step4 portfolio research（阶段 1；0 LLM）— one symbol one order + explicit priority arbitration.

- 读 main/config 的 symbol binding（支持 `strategies: [...]` 多 release / 兼容单 release）。
- 每个 release 独立生成 decisions（现有 decide，read_mode=none）。
- `simulate_portfolio`：flat 时按 priority 选第一个 enter；其余 suppressed_by_priority；
  持仓/挂单期间所有 enter suppressed_busy；只有 owner 管理退出；fixed SL/TP；单仓位。
- 输出组合 P&L、每策略候选/选中/抑制计数、owner 归因、单策略对照、完整性检查。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.eval_strategy_decision import _stats  # noqa: E402
from scripts.step4_research import OLD_CUTOFF, SPLIT_TS, load_obs_files  # noqa: E402
from src.pipeline import profile as _profile  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.strategy_decision.builder import decide  # noqa: E402
from src.pipeline.strategy_decision.config import (cost_model, load_decision_portfolio,  # noqa: E402
                                                   validate_decision_config)
from src.pipeline.strategy_decision.portfolio import simulate_portfolio  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402


def _fmt(x, n=3):
    return "—" if x is None else f"{x:.{n}f}"


def _pct(x):
    return "—" if x is None else f"{x:.1%}"


def _checks(sim, cost):
    """portfolio integrity checks（phase1 fixed SL/TP, one-position priority arbitration）."""
    errs = []
    fee_rate = float(cost["taker_fee_rate"]); slip = float(cost["sl_slippage_buffer"])
    rels = set(sim["releases"])
    events = {int(e["ts"]): e for e in sim["selected_events"]}
    prev = None
    seen = set()
    for t in sim["trades"]:
        try:
            owner = t["owner_release"]; entry = float(t["entry"]); sl = float(t["sl"]); tp = float(t["tp"])
            r = float(t["r"]); risk = float(t["risk_unit"]); ex = t["exit_reason"]
            if owner not in rels: errs.append(f"owner_missing:{t['ts']}")
            if int(t["ts"]) in seen: errs.append(f"duplicate_ts:{t['ts']}")
            seen.add(int(t["ts"]))
            _gap_entry = ((t["side"] == "long" and entry <= sl < tp) or (t["side"] == "short" and tp < sl <= entry))
            if t["side"] == "long" and not (sl < entry < tp) and not _gap_entry: errs.append(f"sl_tp_side:{t['ts']}")
            if t["side"] == "short" and not (tp < entry < sl) and not _gap_entry: errs.append(f"sl_tp_side:{t['ts']}")
            if int(t["fill_ts"]) <= int(t["ts"]): errs.append(f"fill_before_signal:{t['ts']}")
            if int(t["exit_ts"]) < int(t["fill_ts"]): errs.append(f"exit_before_fill:{t['ts']}")
            if ex not in ("tp", "sl"): errs.append(f"exit_reason:{t['ts']}:{ex}")
            if ex == "tp" and abs(float(t["exit"]) - tp) > 1e-6: errs.append(f"tp_exit:{t['ts']}")
            fee = 2 * fee_rate * entry
            gross = (float(t["exit"]) - entry) if t["side"] == "long" else (entry - float(t["exit"]))
            if abs(risk - (abs(entry - sl) + slip)) > 1e-7: errs.append(f"risk_unit:{t['ts']}")
            if abs(r - ((gross - fee) / risk)) > 1e-6: errs.append(f"r:{t['ts']}")
            ev = events.get(int(t["ts"]))
            if not ev or ev["release"] != owner: errs.append(f"selected_event_mismatch:{t['ts']}")
            elif any(int(ev["priority"]) >= int(pp) for pp in []): pass
            if prev is not None and int(t["fill_ts"]) <= int(prev["exit_ts"]): errs.append(f"overlap:{t['ts']}")
            prev = t
        except Exception as e:  # noqa: BLE001
            errs.append(f"exception:{t.get('ts')}:{e}")
    for e in sim["selected_events"]:
        if any(int(e["priority"]) >= int(p) for p in []): pass
    # priority: suppressed_by_priority entries must have priority > winner
    for e in sim["selected_events"]:
        win_p = int(e["priority"])
        for rel in e.get("suppressed_by_priority") or []:
            if int(sim["priorities"].get(rel, -1)) <= win_p:
                errs.append(f"priority_order:{e['ts']}:{rel}")
    # counts: selected == trades owner count + timeout? selected events includes timeouts; can't infer owner for open_end
    for rel in sim["releases"]:
        c = sim["counts"][rel]
        if c["selected"] < 0 or c["suppressed_by_priority"] < 0 or c["suppressed_busy"] < 0:
            errs.append(f"negative_count:{rel}")
    return errs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Step4 portfolio priority arbitration research (0 LLM, phase1)")
    ap.add_argument("--root", default="data/live_fut_15m")
    ap.add_argument("--symbol", default="XAUTUSDT")
    ap.add_argument("--config", default=None, help="main binding config（默认 config/strategy_decision.yaml）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args(argv)
    os.environ["DATA_ROOT"] = str(Path(args.root).resolve())
    t0 = time.time()
    cfg = load_system_config(); root = Path(data_root_for(cfg)); root = root if root.is_absolute() else ROOT / root
    sym = args.symbol.upper()
    p = load_decision_portfolio(sym, path=args.config)
    strategies = [validate_decision_config(d) for d in p["strategies"]]
    portfolio = p["portfolio"]
    if len(strategies) == 0:
        raise SystemExit("no strategies")
    # one symbol one order; phase1 only market / none read / none exit
    for s in strategies:
        if str(s.get("read_mode") or "none") != "none":
            raise SystemExit("portfolio phase1 只支持 read_mode=none")
        if str((s.get("exit_overlay") or {}).get("mode") or "none") != "none":
            raise SystemExit("portfolio phase1 只支持 exit_overlay=none")
    pending = int(_profile.active_profile(cfg).get("pending_timeout_minutes", 120))
    cost = cost_model(sym)
    obs = [json.loads(Path(f).read_text(encoding="utf-8")) for f in load_obs_files(sym, root)]
    decs_by = {}
    for s in strategies:
        rel = s["release"]
        ds = []
        for o in obs:
            r = decide(o, s, cost, pending, read_mode="none")
            ds.append({"ts": int(o["ts"]), "branch": r["branch"], "decision": r["decision"], "risk": r["risk"]})
        decs_by[rel] = ds
    dec_cfgs = {s["release"]: s for s in strategies}

    def split_decs(split):
        out = {}
        for rel, ds in decs_by.items():
            if split == "dev": out[rel] = [d for d in ds if d["ts"] < SPLIT_TS]
            elif split == "val": out[rel] = [d for d in ds if d["ts"] >= SPLIT_TS]
            elif split == "old": out[rel] = [d for d in ds if d["ts"] < OLD_CUTOFF]
            elif split == "new": out[rel] = [d for d in ds if d["ts"] >= OLD_CUTOFF]
            else: out[rel] = ds
        return out

    results = {}
    for sp in ("full", "dev", "val"):
        sim = simulate_portfolio(sym, split_decs(sp), cfg, dec_cfgs, portfolio)
        st = _stats(sim["trades"])
        results[sp] = {"stats": st, "counts": sim["counts"], "selected_events": len(sim["selected_events"]),
                       "suppressed_events": len(sim["suppressed_events"]),
                       "checks": _checks(sim, cost), "trades": sim["trades"], "open_end": sim["open_end"]}
    # single-strategy baselines（full）
    singles = {}
    for rel in dec_cfgs:
        sim1 = simulate_portfolio(sym, {"__one__": decs_by[rel]}, cfg, {"__one__": {**dec_cfgs[rel], "priority": dec_cfgs[rel].get("priority", 0)}}, portfolio)
        st1 = _stats(sim1["trades"])
        singles[rel] = {"stats": st1, "counts": {rel: sim1["counts"]["__one__"]}}
    L = ["# Step4 portfolio priority arbitration — research（phase 1；0 LLM）", "",
         f"> symbol={sym}; config=`{args.config or 'config/strategy_decision.yaml'}`; root=`{root}`; portfolio={portfolio}; "
         f"strategies={[(s['release'], s.get('priority')) for s in strategies]}; elapsed={time.time()-t0:.1f}s.", "",
         "## 规则", "",
         "- **one symbol one order / one position**；无持仓时按显式 priority（越小越优先）选第一个合法 enter；其余 `suppressed_by_priority`。",
         "- 持仓/挂单期间（含 exit bar 的 ts）所有 enter `suppressed_busy`；只有 owner 管理退出；固定 SL/TP；无 trailing/partial。",
         "- priority 固定写在 symbol 配置；运行中不热改；多个 release 的 decisions 独立生成，再仲裁。", "",
         "## 1. Portfolio full / dev / val", "",
         "| split | n | win | net R | gross R | fee R | avg R | avgWin/avgLoss | payoff | PF | worst | maxDD | TP/SL | checks |",
         "|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|---|"]
    for sp in ("full", "dev", "val"):
        st = results[sp]["stats"]
        L.append(f"| {sp} | {st.get('n',0)} | {_pct(st.get('win_rate'))} | {_fmt(st.get('net_r'))} | {_fmt(st.get('gross_r'))} | {_fmt(st.get('fee'))} | {_fmt(st.get('avg_r'))} | {_fmt(st.get('avg_win_r'))} / {_fmt(st.get('avg_loss_r'))} | {_fmt(st.get('payoff_ratio'))} | {_fmt(st.get('profit_factor'))} | {_fmt(st.get('worst_trade_r'))} | {_fmt(st.get('max_dd_r'))} | {st.get('tp_n',0)}/{st.get('sl_n',0)} | {'✅' if not results[sp]['checks'] else '❌ '+str(results[sp]['checks'][:3])} |")
    L += ["", "## 2. 每策略候选/仲裁计数（full）", "", "| release | priority | enter | selected | suppressed_by_priority | suppressed_busy | timeout |", "|---|---:|---:|---:|---:|---:|---:|"]
    for s in strategies:
        rel = s["release"]; c = results["full"]["counts"][rel]
        L.append(f"| {rel} | {s.get('priority')} | {c['enter_signals']} | {c['selected']} | {c['suppressed_by_priority']} | {c['suppressed_busy']} | {c['timeout']} |")
    L += ["", "## 3. 单策略对照（full；单独跑）", "", "| release | n | win | net R | PF | worst | maxDD |", "|---|---:|---:|---:|---:|---:|---:|"]
    for rel, r in singles.items():
        st = r["stats"]
        L.append(f"| {rel} | {st.get('n',0)} | {_pct(st.get('win_rate'))} | {_fmt(st.get('net_r'))} | {_fmt(st.get('profit_factor'))} | {_fmt(st.get('worst_trade_r'))} | {_fmt(st.get('max_dd_r'))} |")
    L += ["", "## 4. owner attribution（full）", "", "| release | trades | net R | PF |", "|---|---:|---:|---:|"]
    for s in strategies:
        rel = s["release"]; tr = [t for t in results["full"]["trades"] if t["owner_release"] == rel]; st = _stats(tr)
        L.append(f"| {rel} | {st.get('n',0)} | {_fmt(st.get('net_r'))} | {_fmt(st.get('profit_factor'))} |")
    L += ["", "## 5. checks", ""]
    for sp in ("full", "dev", "val"):
        L.append(f"- {sp}: {'all pass' if not results[sp]['checks'] else results[sp]['checks'][:5]}")
    L += ["", "## 6. 限制", "",
          "- Phase 1：research/portfolio simulator；主 strategy_decision stage / live execution / dashboard 尚未接入多策略 stateful 仲裁（stage 对 multi binding 会明确报错，避免只跑 top priority）。",
          "- 单策略对照为独立 `simulate_portfolio` 结果，不等同于组合；组合结果才计入实际 one-position 冲突。",
          "- 当前 main config 每个 symbol 仍只有 1 个 release（BTC 1、XAUT 1）；多策略能力用单元测试合成案例验证；等第二个 release 出现再用 --config 指定多策略 binding。", ""]
    Path(args.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    if args.json_out:
        out = {"symbol": sym, "portfolio": portfolio, "strategies": [{"release": s["release"], "priority": s.get("priority")} for s in strategies],
               "results": {sp: {"stats": results[sp]["stats"], "counts": results[sp]["counts"], "checks": results[sp]["checks"]} for sp in results},
               "singles": {rel: r["stats"] for rel, r in singles.items()}}
        Path(args.json_out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"written {args.out}; elapsed {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
