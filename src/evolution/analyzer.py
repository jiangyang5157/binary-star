"""Read-only multi-source Evolution Analyzer.

Joins:
  1. `execution_outcome_audit` (Real Live + Paper Live actual closed trades)
  2. `llm_outcome_audit` (Counterfactual 15m One-Shot replay of LLM runs)
  3. `llm_strategy_run` (ENTER / HOLD / Hard Guard blocks + full context)
  4. `evolution/gate_events.jsonl` (Light Gate hits, misses, cooldowns)
  5. `history/15m.jsonl` (MFE/MAE backfill + post-HOLD/gate-skip 24h excursion)

Enforces an explicit statistical sample-size guard (`min_sample_n`, default 15) on
every attribution slice so small-sample noise is never mistaken for signal.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import time
from typing import Any, Dict, List, Optional, Tuple

from src.audit.store import load_actual_audits, load_llm_audits, split_filled_and_unfilled
from src.evolution.path_metrics import compute_forward_excursion, compute_path_metrics
from src.evolution.telemetry import (
    config_fingerprint,
    extract_attribution_tags,
    read_gate_events,
)
from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.pipeline.llm_strategy import runner
from src.pipeline.symbol_config import load_instruments
from src.store.history import load_klines


def _metrics_for_rows(rows: List[dict], *, min_sample_n: int = 15) -> Dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {
            "n": 0,
            "sufficient_sample": False,
            "status": "INSUFFICIENT_SAMPLE",
            "wins": 0,
            "losses": 0,
            "win_rate": None,
            "net_r": 0.0,
            "gross_r": 0.0,
            "fee_r": 0.0,
            "avg_r": None,
            "pf": None,
            "max_dd_r": 0.0,
            "worst_r": None,
            "tp_n": 0,
            "be_n": 0,
            "sl_n": 0,
            "manual_n": 0,
            "timeout_n": 0,
            "one_shot_n": 0,
            "one_shot_rate": None,
            "avg_mfe_r": None,
            "avg_mae_r": None,
            "avg_capture_ratio": None,
            "net_usdt": None,
        }

    ordered = sorted(rows, key=lambda r: int(r.get("exit_ts") or r.get("ts") or 0))
    pnls = [float(r.get("pnl_r") or 0.0) for r in ordered]
    grosses = [float(r.get("gross_r") or 0.0) for r in ordered]
    fees = [float(r.get("fee_r") or 0.0) for r in ordered]
    wins = sum(1 for x in pnls if x > 0)
    losses = sum(1 for x in pnls if x <= 0)
    win_sum = sum(x for x in pnls if x > 0)
    loss_sum = abs(sum(x for x in pnls if x < 0))
    pf = round(win_sum / loss_sum, 3) if loss_sum > 1e-9 else (None if win_sum <= 0 else 99.0)

    cum = 0.0
    peak = 0.0
    max_dd = 0.0
    for x in pnls:
        cum += x
        if cum > peak:
            peak = cum
        dd = peak - cum
        if dd > max_dd:
            max_dd = dd

    reasons = [str(r.get("exit_reason") or "").lower() for r in ordered]
    os_n = sum(1 for r in ordered if r.get("partial_done"))
    mfes = [float(r["mfe_r"]) for r in ordered if r.get("mfe_r") is not None]
    maes = [float(r["mae_r"]) for r in ordered if r.get("mae_r") is not None]
    caps = [float(r["capture_ratio"]) for r in ordered if r.get("capture_ratio") is not None]
    usdts = [float(r["net_usdt"]) for r in ordered if r.get("net_usdt") is not None]

    return {
        "n": n,
        "sufficient_sample": n >= int(min_sample_n),
        "status": "OK" if n >= int(min_sample_n) else "INSUFFICIENT_SAMPLE",
        "wins": wins,
        "losses": losses,
        "win_rate": round(wins / n, 4),
        "net_r": round(sum(pnls), 4),
        "gross_r": round(sum(grosses), 4),
        "fee_r": round(sum(fees), 4),
        "avg_r": round(sum(pnls) / n, 4),
        "pf": pf,
        "max_dd_r": round(max_dd, 4),
        "worst_r": round(min(pnls), 4),
        "tp_n": sum(1 for x in reasons if x == "tp"),
        "be_n": sum(1 for x in reasons if x == "be"),
        "sl_n": sum(1 for x in reasons if x == "sl"),
        "manual_n": sum(1 for x in reasons if x == "manual"),
        "timeout_n": sum(1 for x in reasons if x == "timeout"),
        "one_shot_n": os_n,
        "one_shot_rate": round(os_n / n, 4),
        "avg_mfe_r": round(sum(mfes) / len(mfes), 4) if mfes else None,
        "avg_mae_r": round(sum(maes) / len(maes), 4) if maes else None,
        "avg_capture_ratio": round(sum(caps) / len(caps), 4) if caps else None,
        "net_usdt": round(sum(usdts), 4) if usdts else None,
    }


def _normalize_audit_row(
    payload: dict,
    *,
    run_map: Dict[Tuple[str, str], dict],
    bars_by_sym: Dict[str, List[dict]],
) -> Dict[str, Any]:
    sym = str(payload.get("symbol") or "").upper()
    out = payload.get("outcome") or {}
    sel = payload.get("selected") or {}
    oi = sel.get("order_intent") or {}
    dref = str(payload.get("decision_ref") or payload.get("source_key") or payload.get("decision_key") or "")
    rec = run_map.get((sym, dref))

    # Prefer embedded attribution tags, else derive cleanly from joined llm_strategy_run
    embedded_attr = payload.get("attribution") if isinstance(payload.get("attribution"), dict) else None
    attr = dict(embedded_attr) if embedded_attr else extract_attribution_tags(rec)

    side = str(sel.get("side") or attr.get("side") or "").upper() or "UNKNOWN"
    order_type = str(out.get("order_type") or oi.get("order_type") or attr.get("order_type") or "unknown").lower()
    entry = out.get("entry")
    entry_ref = out.get("entry_ref")
    risk_unit = out.get("risk_unit")
    fill_ts = int(out.get("fill_ts") or 0)
    exit_ts = int(out.get("exit_ts") or 0)
    pnl_r = out.get("pnl_r")

    # Use stored path metrics if present, else compute deterministically on the fly from micro bars
    mfe_r = out.get("mfe_r")
    mae_r = out.get("mae_r")
    t_mfe = out.get("time_to_mfe_bars")
    t_mae = out.get("time_to_mae_bars")
    cap_ratio = out.get("capture_ratio")
    slip_r = out.get("entry_slippage_r")
    hit_1r = out.get("hit_1r_before_exit")
    if (mfe_r is None or mae_r is None) and entry is not None and risk_unit is not None and fill_ts > 0 and exit_ts >= fill_ts:
        pm = compute_path_metrics(
            side,
            float(entry),
            float(risk_unit),
            fill_ts,
            exit_ts,
            bars_by_sym.get(sym, []),
            pnl_r=float(pnl_r) if pnl_r is not None else None,
            entry_ref=float(entry_ref) if entry_ref is not None else None,
        )
        mfe_r = pm.get("mfe_r")
        mae_r = pm.get("mae_r")
        t_mfe = pm.get("time_to_mfe_bars")
        t_mae = pm.get("time_to_mae_bars")
        cap_ratio = pm.get("capture_ratio")
        slip_r = pm.get("entry_slippage_r")
        hit_1r = pm.get("hit_1r_before_exit")

    net_usdt = None
    try:
        if out.get("qty") is not None and out.get("net") is not None:
            net_usdt = round(float(out["qty"]) * float(out["net"]), 6)
    except (TypeError, ValueError):
        net_usdt = None

    fp = payload.get("config_fingerprint")
    if isinstance(fp, dict):
        fp = fp.get("gen_id")
    gen_id = str(fp or attr.get("config_fingerprint") or "untracked")

    return {
        "symbol": sym,
        "key": str(payload.get("key") or ""),
        "decision_ref": dref,
        "execution_ref": payload.get("execution_ref"),
        "actual": bool(payload.get("basis") == "executed_order" and payload.get("execution_ref")),
        "basis": str(payload.get("basis") or ""),
        "mode": str(out.get("mode") or ""),
        "ts": int(payload.get("ts") or 0),
        "fill_ts": fill_ts,
        "exit_ts": exit_ts,
        "side": side,
        "order_type": order_type,
        "exit_reason": str(out.get("exit_reason") or "").lower(),
        "cancel_reason": str(out.get("cancel_reason") or "").lower() or None,
        "partial_done": bool(out.get("partial_done") or isinstance(out.get("partial_exit"), dict) or str(out.get("exit_reason") or "").lower() == "be"),
        "pnl_r": float(pnl_r) if pnl_r is not None else 0.0,
        "gross_r": float(out.get("gross_r") or 0.0),
        "fee_r": float(out.get("fee_r") or 0.0),
        "net_usdt": net_usdt,
        "bars_held": out.get("bars_held"),
        "fill_wait_bars": out.get("fill_wait_bars"),
        "entry": entry,
        "entry_ref": entry_ref,
        "sl": out.get("sl"),
        "tp": out.get("tp"),
        "mfe_r": mfe_r,
        "mae_r": mae_r,
        "time_to_mfe_bars": t_mfe,
        "time_to_mae_bars": t_mae,
        "capture_ratio": cap_ratio,
        "hit_1r_before_exit": hit_1r,
        "entry_slippage_r": slip_r,
        "hard_guard_allowed": payload.get("hard_guard_allowed"),
        "gate_triggers": list(attr.get("gate_triggers") or ()),
        "regime": str(attr.get("regime") or "unknown"),
        "session_utc": str(attr.get("session_utc") or "unknown"),
        "confidence": attr.get("confidence"),
        "confidence_bucket": str(attr.get("confidence_bucket") or "unknown"),
        "valid_for_hours": attr.get("valid_for_hours"),
        "model": attr.get("model") or sel.get("strategy"),
        "prompt_id": attr.get("prompt_id") or sel.get("release"),
        "config_fingerprint": gen_id,
    }


def _slice_attribution(rows: List[dict], *, min_sample_n: int) -> Dict[str, Dict[str, Any]]:
    """Compute 7-dimension attribution tables with sample-size guardrails."""
    dims: Dict[str, Dict[str, List[dict]]] = {
        "symbol": defaultdict(list),
        "gate_trigger": defaultdict(list),
        "order_type": defaultdict(list),
        "side": defaultdict(list),
        "regime": defaultdict(list),
        "session_utc": defaultdict(list),
        "confidence_bucket": defaultdict(list),
    }
    for r in rows:
        dims["symbol"][r["symbol"]].append(r)
        dims["order_type"][r["order_type"]].append(r)
        dims["side"][r["side"]].append(r)
        dims["regime"][r["regime"]].append(r)
        dims["session_utc"][r["session_utc"]].append(r)
        dims["confidence_bucket"][r["confidence_bucket"]].append(r)
        triggers = r.get("gate_triggers") or []
        if triggers:
            for trig in triggers:
                dims["gate_trigger"][str(trig)].append(r)
        else:
            dims["gate_trigger"]["none_or_manual"].append(r)

    out: Dict[str, Dict[str, Any]] = {}
    for dim, groups in dims.items():
        out[dim] = {
            k: _metrics_for_rows(v, min_sample_n=min_sample_n)
            for k, v in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        }
    return out


def _execution_leak_report(
    actual_rows: List[dict],
    actual_no_fill_rows: List[dict],
    llm_audit_rows: List[dict],
    llm_no_fill_rows: List[dict],
    llm_runs: List[dict],
    *,
    min_sample_n: int,
) -> Dict[str, Any]:
    """Compare paired Actual vs Counterfactual outcomes on the exact same decision_ref."""
    cf_by_ref: Dict[Tuple[str, str], dict] = {
        (r["symbol"], r["decision_ref"]): r for r in llm_audit_rows if r.get("decision_ref")
    }
    paired: List[Dict[str, Any]] = []
    manual_pairs: List[Dict[str, Any]] = []
    slip_vals: List[float] = []
    fee_deltas: List[float] = []

    for a in actual_rows:
        if a.get("entry_slippage_r") is not None:
            slip_vals.append(float(a["entry_slippage_r"]))
        cf = cf_by_ref.get((a["symbol"], a["decision_ref"]))
        if cf is None:
            continue
        delta_r = round(float(a["pnl_r"]) - float(cf["pnl_r"]), 4)
        fee_delta_r = round(float(a["fee_r"]) - float(cf["fee_r"]), 4)
        fee_deltas.append(fee_delta_r)
        entry = {
            "symbol": a["symbol"],
            "decision_ref": a["decision_ref"],
            "mode": a["mode"],
            "actual_exit_reason": a["exit_reason"],
            "counterfactual_exit_reason": cf["exit_reason"],
            "actual_r": round(float(a["pnl_r"]), 4),
            "counterfactual_r": round(float(cf["pnl_r"]), 4),
            "delta_r": delta_r,
            "fee_delta_r": fee_delta_r,
            "entry_slippage_r": a.get("entry_slippage_r"),
        }
        paired.append(entry)
        if a["exit_reason"] == "manual":
            manual_pairs.append(entry)

    # Limit fill rate across automated live_loop LIMIT runs
    live_limits = 0
    live_markets = 0
    for rec in llm_runs:
        tr = rec.get("transport") or {}
        if str(tr.get("kind") or "").startswith("live_loop") and rec.get("status") == "ok":
            act = str((rec.get("decision") or {}).get("action") or "").upper()
            if act == "LIMIT":
                live_limits += 1
            elif act == "MARKET":
                live_markets += 1
    actual_limit_fills = sum(1 for a in actual_rows if a["order_type"] == "limit")
    actual_limit_no_fill = sum(1 for a in actual_no_fill_rows if a["order_type"] == "limit")
    actual_limit_fill_rate = (
        round(actual_limit_fills / (actual_limit_fills + actual_limit_no_fill), 4)
        if (actual_limit_fills + actual_limit_no_fill)
        else None
    )
    cancel_reasons: Dict[str, int] = defaultdict(int)
    for a in actual_no_fill_rows:
        cr = str(a.get("cancel_reason") or "cancelled")
        cancel_reasons[cr] += 1
    cf_filled_limits = sum(1 for r in llm_audit_rows if r["order_type"] == "limit")
    cf_no_fill_n = len(llm_no_fill_rows)
    cf_limit_fill_rate = (
        round(cf_filled_limits / (cf_filled_limits + cf_no_fill_n), 4)
        if (cf_filled_limits + cf_no_fill_n)
        else None
    )

    return {
        "paired_count": len(paired),
        "sufficient_sample": len(paired) >= int(min_sample_n),
        "total_actual_r": round(sum(p["actual_r"] for p in paired), 4),
        "total_counterfactual_r": round(sum(p["counterfactual_r"] for p in paired), 4),
        "total_leak_r": round(sum(p["delta_r"] for p in paired), 4),
        "avg_leak_r": round(sum(p["delta_r"] for p in paired) / len(paired), 4) if paired else None,
        "avg_entry_slippage_r": round(sum(slip_vals) / len(slip_vals), 4) if slip_vals else None,
        "avg_fee_delta_r": round(sum(fee_deltas) / len(fee_deltas), 4) if fee_deltas else None,
        "manual_interventions": {
            "count": len(manual_pairs),
            "net_delta_vs_hold_to_end_r": round(sum(p["delta_r"] for p in manual_pairs), 4),
            "helped_count": sum(1 for p in manual_pairs if p["delta_r"] > 0),
            "hurt_count": sum(1 for p in manual_pairs if p["delta_r"] < 0),
        },
        "live_limit_orders": live_limits,
        "live_market_orders": live_markets,
        "actual_limit_fills": actual_limit_fills,
        "actual_limit_no_fill": actual_limit_no_fill,
        "actual_limit_fill_rate": actual_limit_fill_rate,
        "actual_cancel_reasons": dict(sorted(cancel_reasons.items())),
        "counterfactual_limit_filled": cf_filled_limits,
        "counterfactual_limit_no_fill": cf_no_fill_n,
        "counterfactual_limit_fill_rate": cf_limit_fill_rate,
        "paired_trades": paired[-20:],
    }


def _exit_diagnostics(rows: List[dict]) -> Dict[str, Any]:
    sl_rows = [r for r in rows if r["exit_reason"] == "sl"]
    sl_with_mfe = [r for r in sl_rows if r.get("mfe_r") is not None]
    sl_hit_08 = sum(1 for r in sl_with_mfe if float(r["mfe_r"]) >= 0.8)
    sl_hit_10 = sum(1 for r in sl_with_mfe if float(r["mfe_r"]) >= 1.0)
    sl_wrong_immediately = sum(1 for r in sl_with_mfe if float(r["mfe_r"]) < 0.3)

    # Fill wait buckets for LIMIT orders
    limit_rows = [r for r in rows if r["order_type"] == "limit" and r.get("fill_wait_bars") is not None]
    fresh_limits = [r for r in limit_rows if int(r["fill_wait_bars"]) <= 48]   # <= 12h on 15m
    mid_limits = [r for r in limit_rows if 48 < int(r["fill_wait_bars"]) <= 96]  # 12h-24h
    stale_limits = [r for r in limit_rows if int(r["fill_wait_bars"]) > 96]    # > 24h

    def _mini(rs: List[dict]) -> Dict[str, Any]:
        if not rs:
            return {"n": 0, "net_r": 0.0, "avg_r": None}
        nr = sum(float(x["pnl_r"]) for x in rs)
        return {"n": len(rs), "net_r": round(nr, 4), "avg_r": round(nr / len(rs), 4)}

    mfes = [float(r["mfe_r"]) for r in rows if r.get("mfe_r") is not None]
    maes = [float(r["mae_r"]) for r in rows if r.get("mae_r") is not None]
    caps = [float(r["capture_ratio"]) for r in rows if r.get("capture_ratio") is not None]

    return {
        "n_trades": len(rows),
        "avg_mfe_r": round(sum(mfes) / len(mfes), 4) if mfes else None,
        "median_mfe_r": round(sorted(mfes)[len(mfes) // 2], 4) if mfes else None,
        "avg_mae_r": round(sum(maes) / len(maes), 4) if maes else None,
        "avg_capture_ratio": round(sum(caps) / len(caps), 4) if caps else None,
        "sl_analysis": {
            "sl_total": len(sl_rows),
            "sl_with_mfe": len(sl_with_mfe),
            "sl_reached_0_8r_pct": round(sl_hit_08 / len(sl_with_mfe), 4) if sl_with_mfe else None,
            "sl_reached_1_0r_pct": round(sl_hit_10 / len(sl_with_mfe), 4) if sl_with_mfe else None,
            "sl_immediate_wrong_pct": round(sl_wrong_immediately / len(sl_with_mfe), 4) if sl_with_mfe else None,
        },
        "limit_fill_age": {
            "fresh_le_12h": _mini(fresh_limits),
            "mid_12h_to_24h": _mini(mid_limits),
            "stale_gt_24h": _mini(stale_limits),
        },
    }


def _opportunity_cost(
    llm_runs: List[dict],
    gate_events: List[dict],
    bars_by_sym: Dict[str, List[dict]],
) -> Dict[str, Any]:
    """Anti-survivorship check: 24h forward ATR excursion after HOLD runs & Light Gate misses."""
    hold_moves: List[float] = []
    hold_big = 0
    blocked_moves: List[float] = []
    for rec in llm_runs:
        if rec.get("status") != "ok":
            continue
        dec = rec.get("decision") or {}
        action = str(dec.get("action") or "").upper()
        hg_allowed = (rec.get("hard_guard") or {}).get("allowed", True)
        if action != "HOLD" and hg_allowed:
            continue
        sym = str(rec.get("symbol") or "").upper()
        cutoff_ms = int(rec.get("decision_as_of_ms") or 0)
        inp = rec.get("input") or {}
        ref_px = float(dec.get("reference_price") or inp.get("reference_price") or 0.0)
        obs = inp.get("observation") or {}
        micro_atr = ((((obs.get("timeframes") or {}).get("micro") or {}).get("volatility") or {}).get("atr") or {}).get("value")
        exc = compute_forward_excursion(cutoff_ms, ref_px, micro_atr, bars_by_sym.get(sym, []), horizon_hours=24.0)
        if not exc or exc.get("fwd_max_move_atr") is None:
            continue
        mv = float(exc["fwd_max_move_atr"])
        if action == "HOLD":
            hold_moves.append(mv)
            if mv >= 3.0:
                hold_big += 1
        else:
            blocked_moves.append(mv)

    gate_miss_moves: List[float] = []
    gate_miss_big = 0
    gate_hits = 0
    gate_misses = 0
    gate_cooldowns = 0
    for ge in gate_events:
        oc = str(ge.get("outcome") or "")
        if oc == "hit":
            gate_hits += 1
            continue
        if oc == "cooldown":
            gate_cooldowns += 1
        else:
            gate_misses += 1
        sym = str(ge.get("symbol") or "").upper()
        cutoff_ms = int(ge.get("cutoff_ms") or ge.get("ts_ms") or 0)
        close_px = float(ge.get("close") or 0.0)
        atr = ge.get("micro_atr")
        if close_px > 0 and atr:
            exc = compute_forward_excursion(cutoff_ms, close_px, atr, bars_by_sym.get(sym, []), horizon_hours=24.0)
            if exc and exc.get("fwd_max_move_atr") is not None:
                mv = float(exc["fwd_max_move_atr"])
                gate_miss_moves.append(mv)
                if mv >= 3.0:
                    gate_miss_big += 1

    return {
        "hold_evaluated": len(hold_moves),
        "hold_avg_fwd_24h_atr": round(sum(hold_moves) / len(hold_moves), 3) if hold_moves else None,
        "hold_missed_big_move_ge_3atr_pct": round(hold_big / len(hold_moves), 4) if hold_moves else None,
        "hard_guard_blocked_evaluated": len(blocked_moves),
        "hard_guard_blocked_avg_fwd_24h_atr": round(sum(blocked_moves) / len(blocked_moves), 3) if blocked_moves else None,
        "gate_telemetry": {
            "total_events": len(gate_events),
            "hits": gate_hits,
            "misses": gate_misses,
            "cooldowns": gate_cooldowns,
            "hit_rate": round(gate_hits / len(gate_events), 4) if gate_events else None,
            "miss_evaluated": len(gate_miss_moves),
            "miss_avg_fwd_24h_atr": round(sum(gate_miss_moves) / len(gate_miss_moves), 3) if gate_miss_moves else None,
            "miss_big_move_ge_3atr_pct": round(gate_miss_big / len(gate_miss_moves), 4) if gate_miss_moves else None,
        },
    }


def run_evolution_analysis(
    cfg: Optional[dict] = None,
    *,
    symbols: Optional[List[str]] = None,
    days: Optional[float] = None,
    min_sample_n: int = 15,
    include_paper: bool = True,
) -> Dict[str, Any]:
    """Run read-only multi-source evolution analysis across persisted runs, audits, gate logs & history."""
    cfg = cfg or load_system_config()
    sym_list = [str(s).upper() for s in (symbols or sorted(load_instruments().keys()))]
    now_ms = int(time.time() * 1000)
    ts_from = int(now_ms - float(days) * 86_400_000) if days is not None and days > 0 else None

    prof = _profile.active_profile(cfg)
    micro_iv = str(prof.get("micro") or "15m")

    bars_by_sym: Dict[str, List[dict]] = {}
    llm_runs: List[dict] = []
    run_map: Dict[Tuple[str, str], dict] = {}
    gate_events: List[dict] = []

    for sym in sym_list:
        bars_by_sym[sym] = load_klines(sym, micro_iv, cfg)
        for rec in runner.list_runs(sym, cfg):
            cm = int(rec.get("decision_as_of_ms") or 0)
            if ts_from is not None and cm < ts_from:
                continue
            llm_runs.append(rec)
            rid = str(rec.get("run_id") or "")
            if rid:
                run_map[(sym, f"llm_strategy_run:{rid}")] = rec
        gate_events.extend(read_gate_events(sym, cfg, ts_from=ts_from))

    # Load deduplicated audits via unified AuditStore (splits filled trades vs expired/cancelled no_fill limits)
    llm_audit_all = load_llm_audits(sym_list, cfg, include_unfilled=True, ts_from=ts_from)
    llm_audit_filled_raw, llm_audit_unfilled_raw = split_filled_and_unfilled(llm_audit_all)
    actual_all = load_actual_audits(
        sym_list, cfg, include_live=True, include_paper=include_paper, include_unfilled=True, ts_from=ts_from
    )
    actual_filled_raw, actual_unfilled_raw = split_filled_and_unfilled(actual_all)

    llm_audit_rows = [
        _normalize_audit_row(a, run_map=run_map, bars_by_sym=bars_by_sym)
        for a in llm_audit_filled_raw
    ]
    llm_no_fill_rows = [
        _normalize_audit_row(a, run_map=run_map, bars_by_sym=bars_by_sym)
        for a in llm_audit_unfilled_raw
    ]
    actual_rows = [
        _normalize_audit_row(a, run_map=run_map, bars_by_sym=bars_by_sym)
        for a in actual_filled_raw
    ]
    actual_no_fill_rows = [
        _normalize_audit_row(a, run_map=run_map, bars_by_sym=bars_by_sym)
        for a in actual_unfilled_raw
    ]
    actual_live_rows = [r for r in actual_rows if r["mode"] == "live"]
    actual_paper_rows = [r for r in actual_rows if r["mode"] == "paper"]

    # Primary attribution source: prefer actual_live when >= min_sample_n, else llm_counterfactual
    primary_source = "actual_live" if len(actual_live_rows) >= min_sample_n else "llm_counterfactual"
    primary_rows = actual_live_rows if primary_source == "actual_live" else llm_audit_rows

    # Generation slicing (actual + counterfactual)
    by_gen_actual: Dict[str, List[dict]] = defaultdict(list)
    by_gen_cf: Dict[str, List[dict]] = defaultdict(list)
    for r in actual_live_rows:
        by_gen_actual[r["config_fingerprint"]].append(r)
    for r in llm_audit_rows:
        by_gen_cf[r["config_fingerprint"]].append(r)

    # LLM run decision breakdown
    ok_runs = [r for r in llm_runs if r.get("status") == "ok"]
    hold_n = sum(1 for r in ok_runs if str((r.get("decision") or {}).get("action") or "").upper() == "HOLD")
    limit_n = sum(1 for r in ok_runs if str((r.get("decision") or {}).get("action") or "").upper() == "LIMIT")
    market_n = sum(1 for r in ok_runs if str((r.get("decision") or {}).get("action") or "").upper() == "MARKET")
    hg_block_n = sum(
        1 for r in ok_runs
        if str((r.get("decision") or {}).get("action") or "").upper() in ("LIMIT", "MARKET")
        and not bool((r.get("hard_guard") or {}).get("allowed", True))
    )

    cycle_id = datetime.now(timezone.utc).strftime("evo_%Y%m%dT%H%M%SZ")
    active_fp = config_fingerprint()

    return {
        "schema": "evolution_snapshot/v2",
        "cycle_id": cycle_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "symbols": sym_list,
        "window_days": days,
        "min_sample_n": int(min_sample_n),
        "active_fingerprint": active_fp,
        "primary_attribution_source": primary_source,
        "summary": {
            "llm_runs_total": len(llm_runs),
            "llm_runs_ok": len(ok_runs),
            "hold_n": hold_n,
            "limit_n": limit_n,
            "market_n": market_n,
            "hold_rate": round(hold_n / len(ok_runs), 4) if ok_runs else None,
            "hard_guard_blocked_n": hg_block_n,
            "actual_live": _metrics_for_rows(actual_live_rows, min_sample_n=min_sample_n),
            "actual_paper": _metrics_for_rows(actual_paper_rows, min_sample_n=min_sample_n),
            "llm_counterfactual": _metrics_for_rows(llm_audit_rows, min_sample_n=min_sample_n),
        },
        "by_generation": {
            "actual_live": {k: _metrics_for_rows(v, min_sample_n=min_sample_n) for k, v in sorted(by_gen_actual.items())},
            "llm_counterfactual": {k: _metrics_for_rows(v, min_sample_n=min_sample_n) for k, v in sorted(by_gen_cf.items())},
        },
        "attribution": _slice_attribution(primary_rows, min_sample_n=min_sample_n),
        "attribution_actual_live": _slice_attribution(actual_live_rows, min_sample_n=min_sample_n),
        "execution_leak": _execution_leak_report(
            actual_rows, actual_no_fill_rows, llm_audit_rows, llm_no_fill_rows, llm_runs, min_sample_n=min_sample_n
        ),
        "exit_diagnostics": {
            "llm_counterfactual": _exit_diagnostics(llm_audit_rows),
            "actual_live": _exit_diagnostics(actual_live_rows),
        },
        "opportunity_cost": _opportunity_cost(llm_runs, gate_events, bars_by_sym),
        "_internal": {
            "llm_runs": llm_runs,
            "bars_by_sym": bars_by_sym,
        },
    }
