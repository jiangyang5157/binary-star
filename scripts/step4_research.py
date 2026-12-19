#!/usr/bin/env python3
"""Step4 0-LLM research runner：读新根 observations → vp_regime 变体 → 固定 SL/TP 模拟 → dev/val 报告。

不写生产 strategy_decision artifacts；不调 LLM；只读 data/。变体用 YAML override（deep merge），
记录 resolved config hash；split 预注册：dev ts<1792108800000；val >= 1792108800000。
"""
from __future__ import annotations

import argparse
import copy
import glob
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline import profile as _profile  # noqa: E402
from src.pipeline.strategy_decision.config import cost_model, load_decision_config, validate_decision_config  # noqa: E402
from src.pipeline.strategy_decision.builder import decide, strategy_identity  # noqa: E402
from src.store import keys  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402
from scripts.eval_strategy_decision import _simulate_symbol, _stats  # noqa: E402

SPLIT_TS = 1792108800000   # 2026-10-16 00:00 UTC
OLD_CUTOFF = 1766361600000  # 2025-12-22 00:00 UTC = data_360 BTC obs start; 720d older period is independent validation
SPLIT_LABEL = {0: "dev", 1: "val"}


def _merge(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_variants(path: str) -> List[dict]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    if isinstance(raw, dict):
        raw = [raw]
    return raw


def load_obs_files(sym: str, root: Path) -> List[Path]:
    return sorted(glob.glob(str(root / sym / "observation" / "*.json")))


def simulate_arm(sym: str, decisions: List[dict], cfg: dict, dec_cfg: dict, split: str) -> dict:
    if split == "dev":
        decs = [d for d in decisions if int(d["ts"]) < SPLIT_TS]
    elif split == "val":
        decs = [d for d in decisions if int(d["ts"]) >= SPLIT_TS]
    elif split == "old":
        decs = [d for d in decisions if int(d["ts"]) < OLD_CUTOFF]
    elif split == "new":
        decs = [d for d in decisions if int(d["ts"]) >= OLD_CUTOFF]
    else:
        decs = decisions
    sim = _simulate_symbol(sym, decs, cfg, dec_cfg)
    st = _stats(sim["trades"])
    closed = int(st.get("n", 0)); open_end = int(sim["open_end"]); filled = closed + open_end
    enter = int(sim["enter_signals"]); busy = int(sim["skipped_busy"]); timeout = int(sim["pending_timeout"])
    active = max(0, enter - busy)   # orders actually evaluated for fill (not skipped while busy)
    fills_wait = [t.get("fill_wait_bars") for t in sim["trades"] if t.get("fill_wait_bars") is not None]
    # branch stats (orders/fills + P&L by decision branch)
    bstats = {}
    branch_keys = set(sim["branch_enter"]) | set(sim["branch_timeout"]) | set(sim["branch_busy"]) | {str(t.get("branch") or "none") for t in sim["trades"]}
    for b in sorted(branch_keys):
        bs = [t for t in sim["trades"] if str(t.get("branch") or "none") == b]
        bst = _stats(bs)
        b_enter = int(sim["branch_enter"].get(b, 0)); b_busy = int(sim["branch_busy"].get(b, 0))
        b_timeout = int(sim["branch_timeout"].get(b, 0)); b_open = int(sim["branch_open_end"].get(b, 0))
        b_active = max(0, b_enter - b_busy); b_filled = int(bst.get("n", 0)) + b_open
        bstats[b] = {"n": bst.get("n", 0), "win_rate": bst.get("win_rate"), "net_r": bst.get("net_r"),
                     "gross_r": bst.get("gross_r"), "fee": bst.get("fee"), "avg_r": bst.get("avg_r"),
                     "payoff_ratio": bst.get("payoff_ratio"), "profit_factor": bst.get("profit_factor"),
                     "enter_signals": b_enter, "busy": b_busy, "timeout": b_timeout,
                     "filled": b_filled, "fill_rate": (b_filled / b_active if b_active else None),
                     "timeout_rate": (b_timeout / b_active if b_active else None),
                     "signal_fill_rate": (b_filled / b_enter if b_enter else None)}
    st.update({"decisions": len(decs), "enter_signals": enter,
               "pending_timeout": timeout, "open_end": open_end,
               "busy": busy, "orders_active": active, "filled": filled,
               "fill_rate": (filled / active if active else None),
               "timeout_rate": (timeout / active if active else None),
               "signal_fill_rate": (filled / enter if enter else None),
               "busy_rate": (busy / enter if enter else None),
               "avg_fill_wait_bars": (sum(fills_wait) / len(fills_wait) if fills_wait else None),
               "hold_reasons": dict(sim["hold_reasons"].most_common(10)),
               "branch_enter": dict(sim["branch_enter"]), "branch_counts": dict(sim["branch_counts"]),
               "branch_timeout": dict(sim["branch_timeout"]), "branch_busy": dict(sim["branch_busy"]),
               "branches": bstats})
    return {"stats": st, "trades": sim["trades"]}


def fmt_pct(x):
    return "—" if x is None else f"{x:.1%}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Step4 0-LLM research runner（vp_regime variants）")
    ap.add_argument("--root", default=None)
    ap.add_argument("--base", default="research/step4/base/strategy_decision.vp_regime.yaml")
    ap.add_argument("--variants", default="research/step4/configs/vp_regime_baseline.yaml")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--out", default="research/step4/reports/step4-research-tmp.md")
    ap.add_argument("--json-out", default="")
    args = ap.parse_args(argv)
    if args.root:
        os.environ["DATA_ROOT"] = str(Path(args.root).resolve())
    cfg = load_system_config()
    root = Path(data_root_for(cfg))
    if not root.is_absolute():
        root = ROOT / root
    base = validate_decision_config(load_decision_config(path=args.base))
    variants = []
    for v in load_variants(args.variants):
        rid = str(v.get("id") or "variant")
        dec = validate_decision_config(_merge(base, v.get("overrides") or {}))
        if str(dec.get("read_mode") or "none") != "none":
            raise SystemExit(f"{rid}: research baseline 只允许 read_mode=none（read 不作方向输入）")
        _sid = str(dec.get("strategy") or "vp_regime")
        ident = strategy_identity(dec)
        variants.append({"id": rid, "description": v.get("description", ""), "dec": dec,
                         "strategy_id": _sid, "strategy_hash": ident["strategy_hash"], "decisions": {s: [] for s in args.symbols.split(",")}})
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    pending = int(_profile.active_profile(cfg).get("pending_timeout_minutes", 120))
    t0 = time.time()
    counts = {s: 0 for s in symbols}
    for sym in symbols:
        cost = cost_model(sym)
        files = load_obs_files(sym, root)
        counts[sym] = len(files)
        for f in files:
            obs = json.loads(Path(f).read_text(encoding="utf-8"))
            for v in variants:
                res = decide(obs, v["dec"], cost, pending, read_mode="none")
                v["decisions"][sym].append({"ts": int(obs["ts"]), "branch": res["branch"],
                                             "decision": res["decision"], "risk": res["risk"]})
        print(f"[loaded/decided] {sym}: {len(files)} obs ({time.time()-t0:.1f}s)", flush=True)
    results: Dict[str, Any] = {}
    for v in variants:
        vres = {}
        for sym in symbols:
            decs = sorted(v["decisions"][sym], key=lambda d: d["ts"])
            vres[sym] = {}
            for sp in ("full", "dev", "val", "old", "new"):
                vres[sym][sp] = simulate_arm(sym, decs, cfg, v["dec"], sp)
        results[v["id"]] = {"description": v["description"], "strategy_hash": v["strategy_hash"],
                             "overrides": v["dec"], "symbols": vres}
    # markdown
    L = ["# Step4 research run（0 LLM）", "",
         f"> variants=`{args.variants}`; split dev ts<{SPLIT_TS} / val ts≥{SPLIT_TS}; symbols={symbols}; observations={counts}; read_mode=none; fixed SL/TP; elapsed={time.time()-t0:.1f}s.", ""]
    for v in variants:
        L += [f"## Variant `{v['id']}`", "", f"{v['description']}", "", f"- strategy: `{v['strategy_id']}`; strategy_hash: `{v['strategy_hash']}`", ""]
        for sym in symbols:
            for sp in ("full", "dev", "val", "old", "new"):
                st = results[v["id"]]["symbols"][sym][sp]["stats"]
                L.append(f"- {sym} [{sp}] decisions={st['decisions']} enter={st['enter_signals']} timeout={st['pending_timeout']} busy={st['busy']} closed={st.get('n',0)} win={fmt_pct(st.get('win_rate'))} netR={st.get('net_r',0):.3f} grossR={st.get('gross_r',0):.3f} feeR={st.get('fee',0):.3f} avgR={st.get('avg_r',0):.3f} maxDD={st.get('max_dd_r',0):.2f} TP/SL={st.get('tp_n',0)}/{st.get('sl_n',0)}")
        # aggregate both symbols table
        L += ["", "> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。", "",
              "| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for sym in symbols:
            for sp in ("dev", "val", "full", "old", "new"):
                st = results[v["id"]]["symbols"][sym][sp]["stats"]
                fmt = lambda x, f=".2f": "—" if x is None else format(x, f)
                L.append(f"| {v['id']} | {sp} | {sym} | {st.get('n',0)} | {fmt_pct(st.get('win_rate'))} | {st.get('net_r',0):.3f} | {st.get('avg_r',0):.3f} | {st.get('gross_r',0):.3f} | {st.get('fee',0):.3f} | {fmt(st.get('fee_r_per_trade'))} | {fmt(st.get('avg_win_r'))} | {fmt(st.get('avg_loss_r'))} | {fmt(st.get('payoff_ratio'))} | {fmt(st.get('profit_factor'))} | {fmt(st.get('worst_trade_r'))} | {st.get('max_consec_losses',0)} | {st.get('max_dd_r',0):.2f} | {st.get('tp_n',0)}/{st.get('sl_n',0)} |")
        L += ["", "### 订单/入场质量（fillability；**与 P&L 独立评价**）", "",
              "> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。", "",
              "| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for sym in symbols:
            for sp in ("dev", "val", "full", "old", "new"):
                st = results[v["id"]]["symbols"][sym][sp]["stats"]
                fmt = lambda x, f=".2f": "—" if x is None else format(x, f)
                L.append(f"| {v['id']} | {sp} | {sym} | {st.get('enter_signals',0)} | {st.get('busy',0)} | {st.get('orders_active',0)} | {st.get('filled',0)} | {st.get('n',0)} | {st.get('open_end',0)} | {st.get('pending_timeout',0)} | **{fmt_pct(st.get('fill_rate'))}** | {fmt_pct(st.get('timeout_rate'))} | {fmt_pct(st.get('signal_fill_rate'))} | {fmt(st.get('avg_fill_wait_bars'))} |")
        L += ["", "### Branch（full；含订单/入场）", "", "| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for sym in symbols:
            for b in sorted(results[v["id"]]["symbols"][sym]["full"]["stats"].get("branches", {}).keys()):
                bs = results[v["id"]]["symbols"][sym]["full"]["stats"].get("branches", {}).get(b, {})
                if not bs.get("n") and not bs.get("enter_signals"): continue
                fmt = lambda x, f=".2f": "—" if x is None else format(x, f)
                L.append(f"| {v['id']} | {sym} | {b} | {bs.get('enter_signals',0)} | {bs.get('busy',0)} | {bs.get('timeout',0)} | {bs.get('filled',0)} | {fmt_pct(bs.get('fill_rate'))} | {bs.get('n',0)} | {fmt_pct(bs.get('win_rate'))} | {fmt(bs.get('net_r'),'.3f')} | {fmt(bs.get('gross_r'),'.3f')} | {fmt(bs.get('fee'),'.3f')} | {fmt(bs.get('payoff_ratio'))} | {fmt(bs.get('profit_factor'))} |")
        L += ["", "hold reasons（full, top): " + str({sym: results[v['id']]['symbols'][sym]['full']['stats']['hold_reasons'] for sym in symbols}), ""]
    md = "\n".join(L) + "\n"
    Path(args.out).write_text(md, encoding="utf-8")
    if args.json_out:
        # drop trade details to keep JSON compact; keep stats only
        slim = {vid: {"description": vr["description"], "strategy_hash": vr["strategy_hash"],
                      "overrides": vr["overrides"],
                      "symbols": {sym: {sp: vr["symbols"][sym][sp]["stats"] for sp in ("full", "dev", "val", "old", "new")} for sym in symbols}}
                for vid, vr in results.items()}
        Path(args.json_out).write_text(json.dumps(slim, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"written {args.out}; elapsed {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
