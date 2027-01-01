"""LLM Counterfactual Outcome Audit stage — `llm_strategy_run` -> `llm_outcome_audit` artifacts.

Evaluates every persisted `llm_strategy_run` (live_loop live/paper + Tools api/chat_manual
Single Runs) on closed forward micro bars using the active One-Shot ExitPolicy v2 config.
Zero LLM calls, deterministic, idempotent content-addressed artifacts.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import time
from typing import Any, Dict, List, Optional

from src.execution.audit_params import cost_model
from src.execution.bar_simulator import simulate_selected
from src.execution.exit_policies import load_one_shot_exit_config
from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.pipeline.llm_strategy import runner
from src.pipeline.llm_strategy.validation import check_live_hard_guard
from src.stages import common
from src.store import artifacts, keys
from src.store.history import interval_ms, load_klines
from src.utils.env_switch import add_switch_args, apply_switch_args
from src.utils.run_log import log_event

STAGE = "llm_outcome_audit"
SCHEMA = "llm_outcome_audit/v1"
BASIS = "llm_counterfactual"


def _selected_from_llm_run(rec: dict, micro_ms: int) -> Optional[dict]:
    """Convert a persisted `llm_strategy_run` record into a `simulate_selected` order dict."""
    if not isinstance(rec, dict) or str(rec.get("status") or "") != "ok":
        return None
    dec = rec.get("decision")
    if not isinstance(dec, dict):
        return None
    action = str(dec.get("action") or "").upper()
    if action not in ("LIMIT", "MARKET"):
        return None
    order = dec.get("order") or {}
    side = str(order.get("side") or "").lower()
    if side not in ("long", "short"):
        return None
    try:
        ref_px = float(dec["reference_price"])
        sl = float(order["stop_loss"])
        tp = float(order["take_profit"])
    except (KeyError, TypeError, ValueError):
        return None
    if action == "LIMIT":
        try:
            lp = float(order["limit_price"])
            vh = int(order["valid_for_hours"])
        except (KeyError, TypeError, ValueError):
            return None
        oi = {
            "order_type": "limit",
            "entry": lp,
            "limit_price": lp,
            "stop_loss": sl,
            "take_profit": tp,
            "pending_timeout_min": max(60, vh * 60),
            "valid_for_hours": vh,
        }
    else:
        oi = {
            "order_type": "market",
            "entry": ref_px,
            "stop_loss": sl,
            "take_profit": tp,
        }
    run_id = str(rec.get("run_id") or "")
    return {
        "source_stage": "llm_strategy_run",
        "source_key": f"llm_strategy_run:{run_id}",
        "selected_key": f"llm_strategy_run:{run_id}",
        "release": str(rec.get("prompt_id") or "llm_strategy_v1"),
        "strategy": str((rec.get("model") or {}).get("id") or "llm"),
        "priority": None,
        "side": side,
        "order_intent": oi,
    }


def _exit_policy_sig(os_cfg: Any) -> dict:
    if os_cfg is None or not getattr(os_cfg, "enabled", False):
        return {"one_shot_enabled": False}
    return {"one_shot": asdict(os_cfg)}


def audit_symbol(
    symbol: str,
    cfg: Optional[dict] = None,
    *,
    ts_from: Optional[int] = None,
    ts_to: Optional[int] = None,
    write: bool = True,
    log: bool = True,
    run_id: Optional[str] = None,
    flow_id: Optional[str] = None,
) -> dict:
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()

    prof = _profile.active_profile(cfg)
    micro_iv = str(prof["micro"])
    micro_ms = interval_ms(micro_iv)
    macro_minutes = int(prof.get("macro_minutes") or (interval_ms(str(prof["macro"])) // 60_000))
    timeout_macro_bars = prof.get("audit_timeout_macro_bars")
    timeout_macro_bars = int(timeout_macro_bars) if timeout_macro_bars is not None else 72

    cost = cost_model(symbol)
    one_shot_cfg = load_one_shot_exit_config(profile_id=str(prof.get("id") or "") or None)
    ep_sig = _exit_policy_sig(one_shot_cfg)
    aph_base = keys.audit_params_hash(symbol)
    aph = keys.canon_hash({
        "audit_params": aph_base,
        "audit_timeout_macro_bars": timeout_macro_bars,
        "macro_minutes": macro_minutes,
        "exit_policy": ep_sig,
    })

    runs = runner.list_runs(symbol, cfg)
    if ts_from is not None:
        runs = [r for r in runs if int(r.get("decision_as_of_ms") or 0) >= int(ts_from)]
    if ts_to is not None:
        runs = [r for r in runs if int(r.get("decision_as_of_ms") or 0) <= int(ts_to)]
    bars = load_klines(symbol, micro_iv, cfg) if runs else []

    counts: Dict[str, Any] = {
        "symbol": symbol,
        "source": "llm_strategy_run",
        "source_stage": "llm_strategy_run",
        "decisions": len(runs),
        "hold": 0,
        "resolved": 0,
        "no_fill": 0,
        "open": 0,
        "pending": 0,
        "bad_order": 0,
        "written": 0,
        "reused": 0,
        "failed": 0,
    }
    if log:
        log_event(STAGE, "start", symbol=symbol, run_id=run_id, flow_id=flow_id, count=len(runs))

    for rec in runs:
        try:
            rid = str(rec.get("run_id") or "")
            cutoff_ms = int(rec.get("decision_as_of_ms") or 0)
            if not rid or cutoff_ms <= 0:
                continue
            obs_ts = int(rec.get("observation_bar_open_ms") or (cutoff_ms - micro_ms))
            sel = _selected_from_llm_run(rec, micro_ms)
            if sel is None:
                counts["hold"] += 1
                continue
            sim = simulate_selected(
                symbol,
                obs_ts,
                sel,
                bars,
                cost,
                timeout_macro_bars=timeout_macro_bars,
                macro_minutes=macro_minutes,
                one_shot_cfg=one_shot_cfg,
            )
            st = str(sim.get("status") or "")
            is_expired_no_fill = bool(st == "pending" and sim.get("expired"))
            if st != "resolved" and not is_expired_no_fill:
                counts[st] = counts.get(st, 0) + 1
                continue
            if is_expired_no_fill:
                oi = sel["order_intent"]
                out = {
                    "filled": False,
                    "entry": None,
                    "exit": None,
                    "exit_reason": "no_fill",
                    "cancel_reason": str(sim.get("reason") or "pending_timeout"),
                    "entry_ref": float(oi.get("entry")) if oi.get("entry") is not None else None,
                    "sl": float(oi["stop_loss"]),
                    "tp": float(oi["take_profit"]),
                    "risk_unit": None,
                    "gross": None,
                    "fee": None,
                    "net": None,
                    "gross_r": None,
                    "fee_r": None,
                    "pnl_r": None,
                    "fill_ts": None,
                    "exit_ts": int(sim.get("invalidated_ts") or sim.get("pending_deadline_ms") or obs_ts),
                    "fill_wait_bars": None,
                    "bars_held": 0,
                    "gap_stop": False,
                    "forward_end_ms": int(sim.get("forward_end_ms") or sim.get("pending_deadline_ms") or obs_ts),
                    "deadline_ms": None,
                    "timeout_macro_bars": timeout_macro_bars,
                    "macro_minutes": macro_minutes,
                    "order_type": "limit",
                    "limit_price": sim.get("limit_price"),
                    "pending_timeout_min": sim.get("pending_timeout_min"),
                    "pending_deadline_ms": sim.get("pending_deadline_ms"),
                    "partial_done": False,
                }
            else:
                out = sim.get("outcome") or {}
            akey = keys.llm_outcome_audit_key(rid, symbol, aph)
            existing = artifacts.load_artifact(STAGE, symbol, obs_ts, akey, cfg)
            if existing is not None:
                counts["reused"] += 1
                if is_expired_no_fill:
                    counts["no_fill"] += 1
                else:
                    counts["resolved"] += 1
                continue

            transport = dict(rec.get("transport") or {})
            hg = rec.get("hard_guard")
            if not isinstance(hg, dict):
                hg = check_live_hard_guard(
                    rec.get("input") or {},
                    rec.get("decision") or {},
                    rec.get("facts"),
                    rec.get("sizing"),
                )
            source_key = f"llm_strategy_run:{rid}"
            from src.evolution.telemetry import config_fingerprint, extract_attribution_tags

            fp_cur = config_fingerprint()
            attr_tags = extract_attribution_tags(rec, fallback_fingerprint=fp_cur.get("gen_id"))
            payload = {
                "key": akey,
                "stage": STAGE,
                "schema": SCHEMA,
                "symbol": symbol,
                "ts": obs_ts,
                "decision_as_of_ms": cutoff_ms,
                "source_stage": "llm_strategy_run",
                "source_key": source_key,
                "decision_key": source_key,
                "decision_ref": source_key,
                "run_id": rid,
                "transport": transport,
                "hard_guard_allowed": bool(hg.get("allowed")),
                "hard_guard_blocks": list(hg.get("blocks") or ()),
                "attribution": attr_tags,
                "config_fingerprint": attr_tags.get("config_fingerprint") or fp_cur.get("gen_id"),
                "basis": BASIS,
                "counterfactual": True,
                "execution_ref": None,
                "selected": {
                    "release": sel["release"],
                    "strategy": sel["strategy"],
                    "priority": None,
                    "side": sel["side"].upper(),
                    "order_intent": sel["order_intent"],
                    "decision_key": source_key,
                },
                "outcome": {
                    **out,
                    "mode": str(transport.get("mode") or transport.get("kind") or "llm"),
                    "actual": False,
                },
                "cost_model": cost,
                "exit_policy": ep_sig,
                "audit_params_hash": aph,
                "audit_version": keys.LLM_OUTCOME_AUDIT_VERSION,
                "forward": {
                    "start_ts": obs_ts,
                    "fill_ts": out.get("fill_ts"),
                    "exit_ts": out.get("exit_ts"),
                    "forward_end_ms": out.get("forward_end_ms"),
                },
                "resolved": True,
                "created_at": keys.now_iso(),
            }
            if write:
                artifacts.write_artifact(STAGE, symbol, obs_ts, akey, payload, cfg)
            counts["written"] += 1
            if is_expired_no_fill:
                counts["no_fill"] += 1
            else:
                counts["resolved"] += 1
        except Exception as exc:  # noqa: BLE001
            counts["failed"] += 1
            if log:
                log_event(STAGE, "error", level="error", symbol=symbol,
                          run_id=run_id, flow_id=flow_id, error=str(exc)[:300])

    counts["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
    if log:
        log_event(STAGE, "done", run_id=run_id, flow_id=flow_id, **counts)
    return counts


def audit_all_symbols(
    symbols: List[str],
    cfg: Optional[dict] = None,
    *,
    write: bool = True,
    log: bool = True,
    run_id: Optional[str] = None,
    flow_id: Optional[str] = None,
) -> dict:
    cfg = cfg or load_system_config()
    per_symbol: Dict[str, dict] = {}
    totals = {"decisions": 0, "hold": 0, "resolved": 0, "no_fill": 0, "open": 0, "pending": 0,
              "bad_order": 0, "written": 0, "reused": 0, "failed": 0}
    for sym in symbols:
        st = audit_symbol(sym, cfg, write=write, log=log, run_id=run_id, flow_id=flow_id)
        per_symbol[st["symbol"]] = st
        for k in totals:
            totals[k] += int(st.get(k) or 0)
    return {"symbols": list(per_symbol), "per_symbol": per_symbol, **totals}


def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="llm_outcome_audit — LLM counterfactual audit (0 LLM calls)")
    ap.add_argument("symbol", help="Symbol (e.g. BTCUSDT) or ALL")
    ap.add_argument("--no-write", action="store_true")
    add_switch_args(ap)
    args = ap.parse_args(argv)
    apply_switch_args(args)
    cfg = load_system_config()
    if args.symbol.upper() == "ALL":
        from src.pipeline.symbol_config import load_instruments
        st = audit_all_symbols(sorted(load_instruments()), cfg, write=not args.no_write)
        print(f"ALL ({len(st['symbols'])}): decisions={st['decisions']} hold={st['hold']} "
              f"resolved={st['resolved']} written={st['written']} reused={st['reused']} "
              f"pending={st['pending']} open={st['open']} failed={st['failed']}")
    else:
        st = audit_symbol(args.symbol, cfg, write=not args.no_write)
        print(f"{st['symbol']}: decisions={st['decisions']} hold={st['hold']} "
              f"resolved={st['resolved']} written={st['written']} reused={st['reused']} "
              f"pending={st['pending']} open={st['open']} failed={st['failed']} ({st['elapsed_ms']}ms)")
    if st.get("failed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
