#!/usr/bin/env python3
"""Step4-BTC v1.1 trailing overlay research (0 LLM).

Entry rules frozen = main binding BTC -> ema_adx_band_btc_v1. Only exit overlay varies.
Semantics (conservative, no lookahead):
- overlay updates only from CLOSED bars; new stop applies on the NEXT bar.
- activation_r measured in initial risk units (risk_unit = |entry-sl| + sl_slippage_buffer).
- BE: stop -> entry; ATR trail: stop = extreme -/+ trail_atr*ATR_entry, only tighter.
- keep_tp=true keeps fixed 2R target; keep_tp=false drops the target (exit only stop/trail).
- exit order per bar: stop first, then TP; stop fill price = stop -/+ sl_slippage_buffer; TP = tp.
- same fee/slip, same single-position busy logic as v1. Exit changes can change later busy/trades (path effect).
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
import yaml  # noqa: E402

from scripts.eval_strategy_decision import _simulate_symbol, _stats  # noqa: E402
from scripts.step4_research import OLD_CUTOFF, SPLIT_TS, load_obs_files  # noqa: E402
from scripts.step4_strategy_audit import _audit_checks  # noqa: E402
from src.pipeline import profile as _profile  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.strategy_decision.builder import decide  # noqa: E402
from src.pipeline.strategy_decision.config import cost_model, load_decision_config  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402


def _pct(x):
    return "—" if x is None else f"{x:.1%}"


def _fmt(x, n=3):
    return "—" if x is None else f"{x:.{n}f}"


def load_variants(path: str):
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    if isinstance(raw, dict):
        raw = [raw]
    if not any(str(v.get("id")) == "trail_none" for v in raw):
        raw = [{"id": "trail_none", "description": "baseline", "exit_overlay": None}] + list(raw)
    return raw


def validate_overlay(ov):
    if ov is None:
        return {"mode": "none"}
    if not isinstance(ov, dict):
        raise ValueError(f"exit_overlay must be mapping/null: {ov!r}")
    mode = str(ov.get("mode") or "")
    if mode not in ("be", "atr_trail"):
        raise ValueError(f"exit_overlay.mode must be be|atr_trail: {ov!r}")
    a = float(ov.get("activation_r", 0) or 0)
    t = float(ov.get("trail_atr", 0) or 0)
    if a < 0:
        raise ValueError("activation_r must be >=0")
    if mode == "atr_trail" and t <= 0:
        raise ValueError("atr_trail requires trail_atr>0")
    if "keep_tp" in ov and not isinstance(ov["keep_tp"], bool):
        raise ValueError("keep_tp must be bool")
    if float(ov.get("floor_r", 0) or 0) < 0:
        raise ValueError("floor_r must be >=0")
    return ov


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Step4 BTC trailing overlay research (0 LLM; entry frozen)")
    ap.add_argument("--root", default="data")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--variants", default="research/step4/configs/ema_adx_band_trailing_round1.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args(argv)
    os.environ["DATA_ROOT"] = str(Path(args.root).resolve())
    t0 = time.time()
    cfg = load_system_config(); root = Path(data_root_for(cfg)); root = root if root.is_absolute() else ROOT / root
    sym = args.symbol.upper()
    dec_cfg = load_decision_config(symbol=sym)
    if dec_cfg.get("strategy") != "ema_adx_band":
        raise SystemExit(f"trailing study expects ema_adx_band binding; got {dec_cfg.get('strategy')}")
    pending = int(_profile.active_profile(cfg).get("pending_timeout_minutes", 120))
    cost = cost_model(sym)
    decisions = []
    for f in load_obs_files(sym, root):
        obs = json.loads(Path(f).read_text(encoding="utf-8"))
        res = decide(obs, dec_cfg, cost, pending, read_mode="none")
        decisions.append({"ts": int(obs["ts"]), "branch": res["branch"], "decision": res["decision"], "risk": res["risk"]})
    variants = []
    for v in load_variants(args.variants):
        rid = str(v.get("id") or "")
        if not rid:
            raise SystemExit("variant missing id")
        if v.get("overrides"):
            raise SystemExit(f"{rid}: trailing study only changes exit_overlay; use main binding for entry")
        ov = validate_overlay(v.get("exit_overlay"))
        variants.append({"id": rid, "description": v.get("description", ""), "exit_overlay": ov})
    if len({v["id"] for v in variants}) != len(variants):
        raise SystemExit("duplicate variant id")
    splits = {"full": decisions,
              "dev": [d for d in decisions if d["ts"] < SPLIT_TS],
              "val": [d for d in decisions if d["ts"] >= SPLIT_TS],
              "old": [d for d in decisions if d["ts"] < OLD_CUTOFF],
              "new": [d for d in decisions if d["ts"] >= OLD_CUTOFF]}
    results = {}
    for v in variants:
        res = {}
        for sp, decs in splits.items():
            sim = _simulate_symbol(sym, decs, cfg, dec_cfg, exit_overlay=None if v["exit_overlay"] == {"mode": "none"} else v["exit_overlay"])
            st = _stats(sim["trades"])
            checks = _audit_checks(sim["trades"], sym, cfg, sim, cost, exit_overlay=v["exit_overlay"])
            enter = int(sim["enter_signals"]); busy = int(sim["skipped_busy"]); timeout = int(sim["pending_timeout"])
            closed = int(st.get("n", 0)); open_end = int(sim["open_end"]); filled = closed + open_end; active = max(0, enter - busy)
            st.update({"enter_signals": enter, "busy": busy, "pending_timeout": timeout, "open_end": open_end,
                       "filled": filled, "orders_active": active,
                       "fill_rate": (filled / active if active else None),
                       "signal_fill_rate": (filled / enter if enter else None),
                       "all_checks_ok": all(c["ok"] for c in checks)})
            res[sp] = {"stats": st, "checks": checks, "exit_reasons": dict(Counter(t["exit_reason"] for t in sim["trades"])),
                       "trades": sim["trades"]}
        results[v["id"]] = {"description": v["description"], "exit_overlay": v["exit_overlay"], "splits": res}
    base = results.get("trail_none")
    L = ["# Step4-BTC v1.1 — trailing overlay research（0 LLM；entry frozen）", "",
         f"> release=`{dec_cfg.get('release')}`; strategy=`{dec_cfg.get('strategy')}`; symbol={sym}; root=`{root}`; "
         f"variants=`{args.variants}`; elapsed={time.time()-t0:.1f}s.", "",
         "## 口径（pre-registered）", "",
         "- 入场/参数完全冻结为 `ema_adx_band_btc_v1`；只改 exit overlay；baseline = fixed SL 2.5 ATR / TP 2R。",
         "- **BE**：MFE≥activation_r 后 stop→entry；**ATR trail**：stop=extreme−/+trail_atr×ATR_entry（只收紧）；keep_tp=true 保留 2R TP；false 去掉 TP。",
         "- 更新只用**已收盘 bar**，下一根才生效（无 intrabar/未来）；每根 bar **stop first**，再 TP；SL/trail 成交=stop∓/±sl_buffer；TP=tp；fee=2×taker×entry。",
         "- 单 symbol 单仓位；exit 改变可能改变后续 busy/可交易信号（path effect）；不重调任何入场参数。", "",
         "## 1. Full 720d comparison（baseline 在前）", "",
         "| variant | n | win | net R | Δnet vs base | gross R | fee R | avg R | avgWin | avgLoss | payoff | PF | worst | maxDD | TP/SL/trail | fill/sig | checks |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|"]
    order = [v["id"] for v in variants if v["id"] != "trail_none"]
    order = ["trail_none"] + order if "trail_none" in results else order
    base_net = base["splits"]["full"]["stats"].get("net_r") if base else None
    for rid in order:
        s = results[rid]["splits"]["full"]["stats"]
        d = (s.get("net_r", 0) - base_net) if base_net is not None else None
        L.append(f"| {rid} | {s.get('n',0)} | {_pct(s.get('win_rate'))} | {_fmt(s.get('net_r'))} | {('—' if d is None else f'{d:+.3f}')} | {_fmt(s.get('gross_r'))} | {_fmt(s.get('fee'))} | {_fmt(s.get('avg_r'))} | {_fmt(s.get('avg_win_r'))} | {_fmt(s.get('avg_loss_r'))} | {_fmt(s.get('payoff_ratio'))} | {_fmt(s.get('profit_factor'))} | {_fmt(s.get('worst_trade_r'))} | {_fmt(s.get('max_dd_r'))} | {s.get('tp_n',0)}/{s.get('sl_n',0)}/{s.get('trail_n',0)} | {_fmt(s.get('signal_fill_rate'),2)} | {'✅' if s.get('all_checks_ok') else '❌'} |")
    L += ["", "## 2. old / new（时间两半）", "",
          "| variant | split | n | win | net R | Δnet vs base | PF | worst | maxDD | TP/SL/trail |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for rid in order:
        for sp in ("old", "new"):
            s = results[rid]["splits"][sp]["stats"]
            bs = base["splits"][sp]["stats"].get("net_r") if base else None
            d = (s.get("net_r", 0) - bs) if bs is not None else None
            L.append(f"| {rid} | {sp} | {s.get('n',0)} | {_pct(s.get('win_rate'))} | {_fmt(s.get('net_r'))} | {('—' if d is None else f'{d:+.3f}')} | {_fmt(s.get('profit_factor'))} | {_fmt(s.get('worst_trade_r'))} | {_fmt(s.get('max_dd_r'))} | {s.get('tp_n',0)}/{s.get('sl_n',0)}/{s.get('trail_n',0)} |")
    L += ["", "## 3. dev / val", "", "| variant | split | n | net R | PF | worst | maxDD |", "|---|---|---:|---:|---:|---:|---:|"]
    for rid in order:
        for sp in ("dev", "val"):
            s = results[rid]["splits"][sp]["stats"]
            L.append(f"| {rid} | {sp} | {s.get('n',0)} | {_fmt(s.get('net_r'))} | {_fmt(s.get('profit_factor'))} | {_fmt(s.get('worst_trade_r'))} | {_fmt(s.get('max_dd_r'))} |")
    L += ["", "## 4. exit reasons (full)", "", "| variant | tp | sl | trail | open_end | busy | enter | closed |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for rid in order:
        s = results[rid]["splits"]["full"]["stats"]
        er = results[rid]["splits"]["full"]["exit_reasons"]
        L.append(f"| {rid} | {er.get('tp',0)} | {er.get('sl',0)} | {er.get('trail',0)} | {s.get('open_end',0)} | {s.get('busy',0)} | {s.get('enter_signals',0)} | {s.get('n',0)} |")
    L += ["", "## 5. notes / limits", "",
          "- 30 closed / val 2 / single asset；trailing 的效果可能由少数交易驱动；必须看 old/new、PF/worst/maxDD，不仅 net。",
          "- 该研究只比较 exit overlay；不改变 entry；最终是否采用看 old/new 一致性与经济意义；候选 v1.1 仍需 forward/audit。",
          "- gap-through：若 next bar open 已跳过 stop，按 open∓/±slip 成交（保守；v1 baseline 0 gap，数字不变）；无资金费/额外滑点。", ""]
    Path(args.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    out_json = {"release": dec_cfg.get("release"), "strategy": dec_cfg.get("strategy"), "symbol": sym,
                "variants": {rid: {"description": v["description"], "exit_overlay": v["exit_overlay"],
                                   "splits": {sp: {"stats": r["stats"], "checks": r["checks"],
                                                   "exit_reasons": r["exit_reasons"]} for sp, r in v["splits"].items()}}
                             for rid, v in results.items()}}
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(out_json, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"written {args.out}; elapsed {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
