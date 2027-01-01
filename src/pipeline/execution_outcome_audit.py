"""Actual execution outcome audit — built from execution ledger fills/exits and unfilled cancellations.

`llm_outcome_audit` is the LLM counterfactual. This module is the actual side
(`basis=executed_order`, `execution_ref` = owner) and never uses counterfactual
simulation. Closed fills produce PnL audits; cancelled unfilled pending orders
produce `filled=False, exit_reason="no_fill"` telemetry records (excluded from PnL).
"""
from __future__ import annotations

from typing import List, Optional

from src.store import keys

STAGE = "execution_outcome_audit"
SCHEMA = "execution_outcome_audit/v1"
BASIS = "executed_order"


def _micro_bar_ms() -> int:
    try:
        from src.pipeline import profile as _profile
        from src.store.history import interval_ms
        return max(1, int(interval_ms(str(_profile.active_profile()["micro"]))))
    except Exception:  # noqa: BLE001
        return 900_000


def build_actual_payload(
    symbol: str,
    state: dict,
    cost: dict,
    audit_params_hash_str: str,
    *,
    bars: Optional[List[dict]] = None,
    run_rec: Optional[dict] = None,
) -> dict:
    """state = {submitted, filled, closed, optional partial_exit} from ExecutionLedger.closed_trades()."""
    sub, fill, close = state["submitted"], state["filled"], state["closed"]
    pe = state.get("partial_exit") if isinstance(state.get("partial_exit"), dict) else None
    entry = float(fill["price"])
    exit_price = float(close["price"])
    qty = float(fill.get("qty") or sub.get("qty") or 0.0)
    side = str(sub.get("side") or "").upper()
    sl = float(sub["stop_loss"]); tp = float(sub["take_profit"])
    slip = float(cost.get("sl_slippage_buffer") or 0.0)
    risk_unit = abs(entry - sl) + slip
    if risk_unit <= 0 or qty <= 0:
        raise ValueError("nonpositive risk_unit or qty")
    gross = (exit_price - entry) if side == "LONG" else (entry - exit_price)
    fee_total = float(close.get("fee") or 0.0)
    fee = fee_total / qty
    net = gross - fee
    ts = int(sub.get("ts") or 0)
    fill_ts = int(fill.get("ts") or 0)
    exit_ts = int(close.get("ts") or 0)
    bar_ms = _micro_bar_ms()
    if fill_ts > ts > 0:
        fill_wait_bars = max(1, int(round((fill_ts - ts) / float(bar_ms))))
    else:
        fill_wait_bars = 1
    order_type = str(sub.get("order_type") or "market").lower()
    execution_ref = str(state.get("execution_ref") or sub.get("execution_ref") or "")
    akey = keys.execution_outcome_audit_key(execution_ref, symbol, audit_params_hash_str)
    outcome = {
        "filled": True, "entry": entry, "exit": exit_price,
        "exit_reason": str(close.get("reason") or ""), "entry_ref": sub.get("entry_ref"),
        "order_type": order_type, "limit_price": sub.get("limit_price"),
        "sl": sl, "tp": tp, "risk_unit": round(risk_unit, 8),
        "gross": round(gross, 8), "fee": round(fee, 8), "net": round(net, 8),
        "gross_r": round(gross / risk_unit, 6), "fee_r": round(fee / risk_unit, 6),
        "pnl_r": round(net / risk_unit, 6),
        "fill_ts": fill_ts, "exit_ts": exit_ts,
        "fill_wait_bars": fill_wait_bars, "bars_held": close.get("bars_held"),
        "gap_stop": bool(close.get("gap_stop") or False),
        "forward_end_ms": exit_ts,
        "qty": qty, "fee_total": round(fee_total, 8), "owner": execution_ref,
        "mode": sub.get("mode"), "actual": True,
        "partial_done": bool(pe is not None or str(close.get("reason") or "").lower() == "be"),
    }
    if pe is not None:
        outcome["partial_exit"] = {
            "ts": int(pe.get("ts") or 0),
            "price": float(pe.get("price") or 0.0),
            "qty": float(pe.get("partial_qty") or pe.get("qty") or 0.0),
            "remaining_qty": float(pe.get("remaining_qty") or 0.0),
            "new_sl": float(pe.get("new_sl") or 0.0),
            "new_tp": float(pe.get("new_tp") or 0.0),
            "split_executed": bool(pe.get("split_executed")),
            "order_id": pe.get("order_id"),
        }
    try:
        from src.evolution.path_metrics import compute_path_metrics
        from src.evolution.telemetry import config_fingerprint, extract_attribution_tags

        pm = compute_path_metrics(
            side,
            entry,
            risk_unit,
            fill_ts,
            exit_ts,
            bars or [],
            pnl_r=net / risk_unit,
            entry_ref=sub.get("entry_ref"),
        )
        for k in ("mfe_r", "mae_r", "time_to_mfe_bars", "time_to_mae_bars",
                  "capture_ratio", "hit_1r_before_exit", "entry_slippage_r"):
            if pm.get(k) is not None:
                outcome[k] = pm[k]
        fp_id = config_fingerprint().get("gen_id")
        attr_tags = extract_attribution_tags(run_rec, fallback_fingerprint=fp_id) if isinstance(run_rec, dict) else None
    except Exception:  # noqa: BLE001 - path metrics are additive telemetry
        fp_id = None
        attr_tags = None
    hg_allowed = (
        bool((run_rec.get("hard_guard") or {}).get("allowed"))
        if isinstance(run_rec, dict) and isinstance(run_rec.get("hard_guard"), dict)
        else None
    )
    payload = {
        "key": akey, "stage": STAGE, "schema": SCHEMA, "symbol": str(symbol).upper(),
        "ts": ts, "decision_ref": sub.get("decision_ref"), "decision_ts": ts,
        "source_stage": sub.get("source_stage"), "source_key": sub.get("decision_ref"),
        "basis": BASIS, "counterfactual": False, "execution_ref": execution_ref,
        "owner": execution_ref,
        "config_fingerprint": (attr_tags or {}).get("config_fingerprint") or fp_id,
        "selected": {"release": sub.get("release"), "strategy": sub.get("strategy"),
                     "priority": sub.get("priority"), "side": side,
                     "order_intent": {"order_type": sub.get("order_type"), "entry": sub.get("entry_ref"),
                                      "stop_loss": sl, "take_profit": tp, "risk_pct": sub.get("risk_pct")},
                     "decision_key": sub.get("decision_ref")},
        "outcome": outcome,
        "cost_model": cost, "audit_params_hash": audit_params_hash_str,
        "audit_version": keys.EXECUTION_OUTCOME_AUDIT_VERSION,
        "resolved": True,
        "created_at": keys.now_iso(),
    }
    if attr_tags is not None:
        payload["attribution"] = attr_tags
    if hg_allowed is not None:
        payload["hard_guard_allowed"] = hg_allowed
    return payload


def _read_llm_run(symbol: str, dref, cfg: Optional[dict]) -> Optional[dict]:
    s = str(dref or "")
    if not s.startswith("llm_strategy_run:"):
        return None
    rid = s.split(":", 1)[1].strip()
    if not rid:
        return None
    try:
        from src.pipeline.llm_strategy import runner as _llm_runner
        return _llm_runner.read_run(symbol, rid, cfg)
    except Exception:  # noqa: BLE001
        return None


def build_actual_unfilled_payload(
    symbol: str,
    state: dict,
    cost: dict,
    audit_params_hash_str: str,
    *,
    run_rec: Optional[dict] = None,
    cfg_fp: Optional[str] = None,
) -> dict:
    """Build an actual `no_fill` audit record from `ExecutionLedger.unfilled_orders()`.

    Strictly carries `filled=False, exit_reason="no_fill", pnl_r=None` so it is
    always excluded from PnL / Win Rate / PF / Max DD / Equity denominators while
    giving exact `actual_limit_fill_rate` and cancel-reason attribution.
    """
    sub = state["submitted"]
    cancel = state["cancelled"]
    side = str(sub.get("side") or "").upper()
    ts = int(sub.get("ts") or 0)
    cancel_ts = int(cancel.get("ts") or ts)
    cancel_reason = str(cancel.get("reason") or "cancelled")
    order_type = str(sub.get("order_type") or "limit").lower()
    execution_ref = str(state.get("execution_ref") or sub.get("execution_ref") or "")
    akey = keys.execution_outcome_audit_key(execution_ref, symbol, audit_params_hash_str)
    sl = float(sub["stop_loss"]) if sub.get("stop_loss") is not None else None
    tp = float(sub["take_profit"]) if sub.get("take_profit") is not None else None
    outcome = {
        "filled": False,
        "entry": None,
        "exit": None,
        "exit_reason": "no_fill",
        "cancel_reason": cancel_reason,
        "entry_ref": sub.get("entry_ref"),
        "order_type": order_type,
        "limit_price": sub.get("limit_price"),
        "pending_timeout_min": sub.get("pending_timeout_min"),
        "sl": sl,
        "tp": tp,
        "risk_unit": None,
        "gross": None,
        "fee": None,
        "net": None,
        "gross_r": None,
        "fee_r": None,
        "pnl_r": None,
        "fill_ts": None,
        "exit_ts": cancel_ts,
        "fill_wait_bars": None,
        "bars_held": 0,
        "gap_stop": False,
        "forward_end_ms": cancel_ts,
        "qty": float(sub.get("qty") or 0.0),
        "fee_total": 0.0,
        "owner": execution_ref,
        "mode": sub.get("mode"),
        "actual": True,
        "partial_done": False,
    }
    try:
        from src.evolution.telemetry import config_fingerprint, extract_attribution_tags

        fp_id = cfg_fp if cfg_fp is not None else config_fingerprint().get("gen_id")
        attr_tags = extract_attribution_tags(run_rec, fallback_fingerprint=fp_id) if isinstance(run_rec, dict) else None
    except Exception:  # noqa: BLE001
        fp_id = None
        attr_tags = None
    hg_allowed = (
        bool((run_rec.get("hard_guard") or {}).get("allowed"))
        if isinstance(run_rec, dict) and isinstance(run_rec.get("hard_guard"), dict)
        else None
    )
    payload = {
        "key": akey,
        "stage": STAGE,
        "schema": SCHEMA,
        "symbol": str(symbol).upper(),
        "ts": ts,
        "decision_ref": sub.get("decision_ref"),
        "decision_ts": ts,
        "source_stage": sub.get("source_stage"),
        "source_key": sub.get("decision_ref"),
        "basis": BASIS,
        "counterfactual": False,
        "execution_ref": execution_ref,
        "owner": execution_ref,
        "config_fingerprint": (attr_tags or {}).get("config_fingerprint") or fp_id,
        "selected": {
            "release": sub.get("release"),
            "strategy": sub.get("strategy"),
            "priority": sub.get("priority"),
            "side": side,
            "order_intent": {
                "order_type": sub.get("order_type"),
                "entry": sub.get("entry_ref"),
                "limit_price": sub.get("limit_price"),
                "stop_loss": sl,
                "take_profit": tp,
                "risk_pct": sub.get("risk_pct"),
            },
            "decision_key": sub.get("decision_ref"),
        },
        "outcome": outcome,
        "cost_model": cost,
        "audit_params_hash": audit_params_hash_str,
        "audit_version": keys.EXECUTION_OUTCOME_AUDIT_VERSION,
        "resolved": True,
        "created_at": keys.now_iso(),
    }
    if attr_tags is not None:
        payload["attribution"] = attr_tags
    if hg_allowed is not None:
        payload["hard_guard_allowed"] = hg_allowed
    return payload


def actual_audit_payloads(symbol: str, *,
                          root=None, cfg: Optional[dict] = None) -> List[dict]:
    from src.execution.audit_params import cost_model
    from src.execution.ledger import ExecutionLedger
    from src.store import keys

    cfg = cfg or {}
    if root is None:
        from src.store.paths import data_root_for
        root = data_root_for(cfg)
    cost = cost_model(symbol)
    aph = keys.audit_params_hash(symbol)
    ledger = ExecutionLedger(symbol, root=root)
    closed = ledger.closed_trades()
    bars: Optional[List[dict]] = None
    if closed:
        try:
            from src.pipeline import profile as _profile
            from src.store.history import interval_ms, load_klines
            micro_iv = str(_profile.active_profile(cfg).get("micro") or "15m")
            bar_ms = max(1, int(interval_ms(micro_iv)))
            ts_vals = []
            for st in closed:
                fill_ts = int((st.get("filled") or {}).get("ts") or 0)
                sub_ts = int((st.get("submitted") or {}).get("ts") or 0)
                t = fill_ts if fill_ts > 0 else sub_ts
                if t > 0:
                    ts_vals.append(t)
            start_ms = max(0, min(ts_vals) - bar_ms) if ts_vals else None
            bars = load_klines(symbol, micro_iv, cfg, start_ms=start_ms)
        except Exception:  # noqa: BLE001
            bars = None

    return [
        build_actual_payload(
            symbol,
            st,
            cost,
            aph,
            bars=bars,
            run_rec=_read_llm_run(symbol, (st.get("submitted") or {}).get("decision_ref"), cfg),
        )
        for st in closed
    ]


def actual_unfilled_payloads(symbol: str, *,
                             root=None, cfg: Optional[dict] = None) -> List[dict]:
    """Read-only actual `no_fill` audit payloads built from cancelled unfilled ledger orders."""
    from src.execution.audit_params import cost_model
    from src.execution.ledger import ExecutionLedger
    from src.store import keys

    cfg = cfg or {}
    if root is None:
        from src.store.paths import data_root_for
        root = data_root_for(cfg)
    ledger = ExecutionLedger(symbol, root=root)
    unfilled = ledger.unfilled_orders()
    if not unfilled:
        return []
    cost = cost_model(symbol)
    aph = keys.audit_params_hash(symbol)
    try:
        from src.evolution.telemetry import config_fingerprint
        shared_fp = config_fingerprint().get("gen_id")
    except Exception:  # noqa: BLE001
        shared_fp = None
    return [
        build_actual_unfilled_payload(
            symbol,
            st,
            cost,
            aph,
            run_rec=_read_llm_run(symbol, (st.get("submitted") or {}).get("decision_ref"), cfg),
            cfg_fp=shared_fp,
        )
        for st in unfilled
    ]
