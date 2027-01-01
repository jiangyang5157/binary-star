"""Read-only adapter: LLMStrategyRun records → Decisions page rows.

LLM runs keep their own artifact/schema; this module maps them into the
dashboard's presentation row contract without writing or relabelling the
source artifacts.
"""
from __future__ import annotations

import math
from typing import Any, Optional

from src.pipeline.llm_strategy.contract import RUN_SCHEMA
from src.pipeline.llm_strategy.validation import account_cap_risk

LLM_SOURCE_STAGE = "llm_strategy_run"
LLM_RELEASE = "llm_single_run"
LLM_LIVE_RELEASE = "llm_live_loop"


def llm_decision_key(run_id: str) -> str:
    """Stable dashboard key; equals the ExecutionRunner decision_ref/audit source_key."""
    return f"{LLM_SOURCE_STAGE}:{run_id}"


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _safe_int(v: Any) -> Optional[int]:
    x = _num(v)
    return int(x) if x is not None else None


def _order_intent(rec: dict, order: dict, *, src_action: str = "LIMIT") -> tuple[dict, Optional[float]]:
    """Map the LLM order (LIMIT or MARKET) to the same price names used by the dashboard detail view."""
    is_market = src_action == "MARKET"
    ref = _num((rec.get("decision") or {}).get("reference_price")) or _num((rec.get("input") or {}).get("reference_price"))
    limit = None if is_market else _num(order.get("limit_price"))
    entry = ref if is_market else limit
    sl = _num(order.get("stop_loss"))
    tp = _num(order.get("take_profit"))
    hours = None if is_market else _num(order.get("valid_for_hours"))
    acct = ((rec.get("input") or {}).get("account_context") or {})
    numbers = account_cap_risk(acct)
    risk_pct = numbers["risk_pct"] if numbers else None
    oi = {
        "order_type": "market" if is_market else "limit",
        "entry": entry,
        "limit_price": limit,
        "stop_loss": sl,
        "take_profit": tp,
        "valid_for_hours": hours,
        "pending_timeout_min": _safe_int(hours * 60) if hours is not None else None,
    }
    if risk_pct is not None:
        oi["risk_pct"] = round(risk_pct, 8)
    return oi, hours


def adapt_llm_run(rec: dict, *, detail: bool = False, include_errors: bool = False) -> Optional[dict]:
    """Return a Decisions-page row for a parseable LLM HOLD/LIMIT/MARKET (or error/invalid if include_errors)."""
    if not isinstance(rec, dict) or rec.get("schema") != RUN_SCHEMA:
        return None
    status = str(rec.get("status") or "").strip().lower()
    decision = rec.get("decision")
    is_err_row = False
    if isinstance(decision, dict):
        src_action = str(decision.get("action") or "").upper()
        if src_action not in ("HOLD", "LIMIT", "MARKET"):
            if include_errors and status in ("error", "invalid"):
                is_err_row = True
                src_action = "ERROR" if status == "error" else "INVALID"
            else:
                return None
    else:
        if include_errors and status in ("error", "invalid"):
            decision = {}
            is_err_row = True
            src_action = "ERROR" if status == "error" else "INVALID"
        else:
            return None
    action = "error" if is_err_row else ("enter" if src_action in ("LIMIT", "MARKET") else "hold")
    order: dict[str, Any] = decision["order"] if isinstance(decision.get("order"), dict) else {}
    side = str(order.get("side") or "").lower() or None
    run_id = str(rec.get("run_id") or "")
    key = llm_decision_key(run_id)
    ts = int(rec.get("decision_as_of_ms") or 0)
    model: dict[str, Any] = rec["model"] if isinstance(rec.get("model"), dict) else {}
    model_id = str(model.get("id") or "")
    transport: dict[str, Any] = rec["transport"] if isinstance(rec.get("transport"), dict) else {}
    transport_kind = str(transport.get("kind") or "")
    is_chat = transport_kind == "chat_manual"
    is_live_loop = transport_kind.startswith("live_loop")
    release = LLM_LIVE_RELEASE if is_live_loop else LLM_RELEASE
    display_model = "chat_manual" if is_chat else model_id
    size = rec.get("sizing") if isinstance(rec.get("sizing"), dict) else {}
    validation = rec.get("validation") if isinstance(rec.get("validation"), dict) else {}
    facts = rec.get("facts") if isinstance(rec.get("facts"), dict) else {}

    oi, hours = _order_intent(rec, order, src_action=src_action) if not is_err_row else ({}, None)
    selected = None
    if not is_err_row and src_action in ("LIMIT", "MARKET"):
        selected = {
            "release": release, "strategy": display_model, "priority": None,
            "branch": None, "side": side, "order_intent": oi,
            "decision_key": key, "read_mode": "none", "read_used": False,
        }
    llm = {
        "run_id": run_id,
        "status": rec.get("status"),
        "error": rec.get("error"),
        "truncated": bool(rec.get("truncated")),
        "source_action": src_action,
        "prompt_id": rec.get("prompt_id"),
        "reference_price": (rec.get("input") or {}).get("reference_price"),
        "account_context": (rec.get("input") or {}).get("account_context"),
        "account_sizing": account_cap_risk((rec.get("input") or {}).get("account_context")),
        "valid_for_hours": hours,
        "valid_until_ms": (ts + int(hours * 3_600_000)) if hours is not None else None,
        "rationale": decision.get("rationale"),
        "validation": validation,
        "hard_guard": rec.get("hard_guard"),
        "light_gate": rec.get("light_gate"),
        "sizing": size,
        "model": model,
        "transport": transport,
        "is_chat_manual": is_chat,
        "is_live_loop": is_live_loop,
        "runtime_ms": rec.get("runtime_ms"),
        "usage": (rec.get("response") or {}).get("usage"),
        "prompt_hash": rec.get("prompt_hash"),
        "input_hash": rec.get("input_hash"),
    }
    if detail:
        llm.update({
            "facts": facts,
            "decision": decision if not is_err_row else None,
            "request_params": (rec.get("request") or {}).get("params"),
            "created_at": rec.get("created_at"),
            "request_hash": rec.get("request_hash"),
        })
    return {
        "key": key, "ts": ts, "symbol": str(rec.get("symbol") or "").upper(),
        "source_stage": LLM_SOURCE_STAGE, "source_action": src_action,
        "action": action, "side": side if action == "enter" else None,
        "release": release, "strategy": display_model, "priority": None,
        "selected": selected, "candidates": [], "suppressed_by_priority": [],
        "n_candidates": 1, "created_at": rec.get("created_at"),
        "hard_guard": rec.get("hard_guard"),
        "llm": llm,
    }
