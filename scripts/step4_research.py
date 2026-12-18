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
    else:
        decs = decisions
    sim = _simulate_symbol(sym, decs, cfg, dec_cfg)
    st = _stats(sim["trades"])
    # branch stats (trades by decision branch)
    bstats = {}
    for b in sorted({str(t.get("branch") or "none") for t in sim["trades"]}):
        bs = [t for t in sim["trades"] if str(t.get("branch") or "none") == b]
        bst = _stats(bs)
        bstats[b] = {"n": bst.get("n", 0), "win_rate": bst.get("win_rate"), "net_r": bst.get("net_r"),
                     "gross_r": bst.get("gross_r"), "fee": bst.get("fee"), "avg_r": bst.get("avg_r")}
    st.update({"decisions": len(decs), "enter_signals": sim["enter_signals"],
               "pending_timeout": sim["pending_timeout"], "open_end": sim["open_end"],
               "busy": sim["skipped_busy"], "hold_reasons": dict(sim["hold_reasons"].most_common(10)),
               "branch_enter": dict(sim["branch_enter"]), "branch_counts": dict(sim["branch_counts"]),
               "branches": bstats})
    return {"stats": st, "trades": sim["trades"]}


def fmt_pct(x):
    return "—" if x is None else f"{x:.1%}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Step4 0-LLM research runner（vp_regime variants）")
    ap.add_argument("--root", default=None)
    ap.add_argument("--variants", default="config/research/step4/vp_regime_baseline.yaml")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--out", default="docs/notes/step4-research-tmp.md")
    ap.add_argument("--json-out", default="")
    args = ap.parse_args(argv)
    if args.root:
        os.environ["DATA_ROOT"] = str(Path(args.root).resolve())
    cfg = load_system_config()
    root = Path(data_root_for(cfg))
    if not root.is_absolute():
        root = ROOT / root
    base = validate_decision_config(load_decision_config())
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
            for sp in ("full", "dev", "val"):
                vres[sym][sp] = simulate_arm(sym, decs, cfg, v["dec"], sp)
        results[v["id"]] = {"description": v["description"], "strategy_hash": v["strategy_hash"],
                             "overrides": v["dec"], "symbols": vres}
    # markdown
    L = ["# Step4 research run（0 LLM）", "",
         f"> variants=`{args.variants}`; split dev ts<{SPLIT_TS} / val ts≥{SPLIT_TS}; symbols={symbols}; observations={counts}; read_mode=none; fixed SL/TP; elapsed={time.time()-t0:.1f}s.", ""]
    for v in variants:
        L += [f"## Variant `{v['id']}`", "", f"{v['description']}", "", f"- strategy: `{v['strategy_id']}`; strategy_hash: `{v['strategy_hash']}`", ""]
        for sym in symbols:
            for sp in ("full", "dev", "val"):
                st = results[v["id"]]["symbols"][sym][sp]["stats"]
                L.append(f"- {sym} [{sp}] decisions={st['decisions']} enter={st['enter_signals']} timeout={st['pending_timeout']} busy={st['busy']} closed={st.get('n',0)} win={fmt_pct(st.get('win_rate'))} netR={st.get('net_r',0):.3f} grossR={st.get('gross_r',0):.3f} feeR={st.get('fee',0):.3f} avgR={st.get('avg_r',0):.3f} maxDD={st.get('max_dd_r',0):.2f} TP/SL={st.get('tp_n',0)}/{st.get('sl_n',0)}")
        # aggregate both symbols table
        L += ["", "> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。", "",
              "| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for sym in symbols:
            for sp in ("dev", "val", "full"):
                st = results[v["id"]]["symbols"][sym][sp]["stats"]
                fmt = lambda x, f=".2f": "—" if x is None else format(x, f)
                L.append(f"| {v['id']} | {sp} | {sym} | {st.get('n',0)} | {fmt_pct(st.get('win_rate'))} | {st.get('net_r',0):.3f} | {st.get('avg_r',0):.3f} | {st.get('gross_r',0):.3f} | {st.get('fee',0):.3f} | {fmt(st.get('fee_r_per_trade'))} | {fmt(st.get('avg_win_r'))} | {fmt(st.get('avg_loss_r'))} | {fmt(st.get('payoff_ratio'))} | {fmt(st.get('profit_factor'))} | {fmt(st.get('worst_trade_r'))} | {st.get('max_consec_losses',0)} | {st.get('max_dd_r',0):.2f} | {st.get('tp_n',0)}/{st.get('sl_n',0)} |")
        L += ["", "### Branch（full）", "", "| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |", "|---|---|---|---:|---:|---:|---:|---:|---:|"]
        for sym in symbols:
            for b in sorted(results[v["id"]]["symbols"][sym]["full"]["stats"].get("branches", {}).keys()):
                bs = results[v["id"]]["symbols"][sym]["full"]["stats"].get("branches", {}).get(b, {})
                if not bs.get("n"): continue
                L.append(f"| {v['id']} | {sym} | {b} | {bs.get('n',0)} | {fmt_pct(bs.get('win_rate'))} | {bs.get('net_r',0):.3f} | {bs.get('gross_r',0):.3f} | {bs.get('fee',0):.3f} | {bs.get('avg_r',0):.3f} |")
        L += ["", "hold reasons（full, top): " + str({sym: results[v['id']]['symbols'][sym]['full']['stats']['hold_reasons'] for sym in symbols}), ""]
    md = "\n".join(L) + "\n"
    Path(args.out).write_text(md, encoding="utf-8")
    if args.json_out:
        # drop trade details to keep JSON compact; keep stats only
        slim = {vid: {"description": vr["description"], "strategy_hash": vr["strategy_hash"],
                      "overrides": vr["overrides"],
                      "symbols": {sym: {sp: vr["symbols"][sym][sp]["stats"] for sp in ("full", "dev", "val")} for sym in symbols}}
                for vid, vr in results.items()}
        Path(args.json_out).write_text(json.dumps(slim, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"written {args.out}; elapsed {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
