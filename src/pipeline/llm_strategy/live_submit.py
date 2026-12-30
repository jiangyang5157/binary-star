"""Shared, user-confirmed LLM single-run ticket construction and persistence.

The LLM run is still a research record. Submission is a separate, explicit
action: only a user-confirmed ticket becomes an OrderIntent.  Order transport
is the independent OTOCO sender in otoco_submit.py; this module deliberately
does not own a LiveLoop or a broker-position predicate.
"""
from __future__ import annotations

import math
import re
import time
from pathlib import Path
from typing import Optional

from src.execution.decision_sources import DecisionView
from src.execution.executor import load_executor_config
from src.execution.intents import OrderIntent
from src.execution.sizing import preview_sizing
from src.pipeline.data import load_system_config
from src.store.io import read_json, write_json
from src.store.paths import data_root_for

from .validation import account_cap_risk

HOUR_MS = 3_600_000
SUBMISSION_SCHEMA = "llm_strategy_live_submission/v1"
RUN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class LiveSubmitError(RuntimeError):
    """A precondition for a real live submission is not met."""


def is_valid_run_id(run_id: object) -> bool:
    return isinstance(run_id, str) and bool(RUN_ID_RE.fullmatch(run_id))


def is_live_loop_record(record: object) -> bool:
    if not isinstance(record, dict):
        return False
    kind = str((record.get("transport") or {}).get("kind") or "")
    return kind.startswith("live_loop")


def _positive(value, label: str) -> float:
    if isinstance(value, bool) or value is None:
        raise LiveSubmitError(f"{label} is not a number")
    try:
        x = float(value)
    except (TypeError, ValueError) as exc:
        raise LiveSubmitError(f"{label} is not a number") from exc
    if not math.isfinite(x) or x <= 0:
        raise LiveSubmitError(f"{label} must be finite and > 0")
    return x


def _submission_dir(symbol: str, cfg: Optional[dict] = None) -> Path:
    return data_root_for(cfg or load_system_config()) / str(symbol).upper() / "llm_strategy_submission"


def read_submission(symbol: str, run_id: str, cfg: Optional[dict] = None) -> Optional[dict]:
    rid = str(run_id or "")
    if not is_valid_run_id(rid):
        return None
    p = _submission_dir(symbol, cfg) / (rid + ".json")
    rec = read_json(p, default=None)
    return rec if isinstance(rec, dict) and rec.get("schema") == SUBMISSION_SCHEMA else None


def write_submission(symbol: str, run_id: str, rec: dict, cfg: Optional[dict] = None) -> Path:
    rid = str(run_id or "")
    if not is_valid_run_id(rid):
        raise ValueError(f"invalid run_id: {run_id!r}")
    d = _submission_dir(symbol, cfg)
    d.mkdir(parents=True, exist_ok=True)
    p = d / (rid + ".json")
    write_json(p, rec)
    return p


def build_live_view(record: dict, *, now_ms: Optional[int] = None) -> tuple[DecisionView, dict]:
    """Turn a parseable LIMIT ticket into the canonical OrderIntent/DecisionView.

    The LLM's validation verdict is advisory and is NOT consulted here. We only
    require the numeric fields needed to construct an order, and the execution
    layer's own mechanical contract still applies.
    """
    if not isinstance(record, dict):
        raise LiveSubmitError("invalid run record")
    if is_live_loop_record(record):
        raise LiveSubmitError("automated live_loop runs cannot be submitted via manual OTOCO")
    decision = record.get("decision")
    if not isinstance(decision, dict) or decision.get("action") != "LIMIT":
        raise LiveSubmitError("this run has no LIMIT order to submit")
    order = decision.get("order")
    if not isinstance(order, dict):
        raise LiveSubmitError("LIMIT has no order object")

    symbol = str(record.get("symbol") or "").upper()
    if not symbol:
        raise LiveSubmitError("run has no symbol")
    side_raw = str(order.get("side") or "").lower()
    if side_raw not in ("long", "short"):
        raise LiveSubmitError("order side must be long or short")
    limit_price = _positive(order.get("limit_price"), "limit_price")
    stop_loss = _positive(order.get("stop_loss"), "stop_loss")
    take_profit = _positive(order.get("take_profit"), "take_profit")
    hours = _positive(order.get("valid_for_hours"), "valid_for_hours")
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    try:
        decision_as_of_ms = int(record["decision_as_of_ms"])
    except (KeyError, TypeError, ValueError) as exc:
        raise LiveSubmitError("run has no decision_as_of_ms") from exc
    expires_ts = decision_as_of_ms + int(hours * HOUR_MS)
    remaining_ms = expires_ts - now_ms
    if remaining_ms <= 0:
        raise LiveSubmitError("the LLM order's valid_for_hours window has expired")
    pending_timeout_min = max(1, int(math.ceil(remaining_ms / 60_000.0)))

    inp = record.get("input") or {}
    acct = inp.get("account_context") or {}
    numbers = account_cap_risk(acct)
    if numbers is None:
        raise LiveSubmitError("account_context has no valid risk_pct/cap_usdt")
    risk_budget = numbers["risk_budget_usdt"]
    cap = numbers["cap_usdt"]
    risk_pct = numbers["risk_pct"]
    run_id = str(record.get("run_id") or "")
    if not run_id:
        raise LiveSubmitError("run has no run_id")
    if not is_valid_run_id(run_id):
        raise LiveSubmitError("run has invalid run_id")
    decision_ref = "llm_strategy_run:" + run_id
    intent = OrderIntent(
        symbol=symbol,
        side=side_raw.upper(),
        order_type="limit",
        entry_ref=limit_price,
        stop_loss=stop_loss,
        take_profit=take_profit,
        risk_pct=risk_pct,
        decision_ref=decision_ref,
        release="llm_single_run",
        strategy="llm_strategy_single_run",
        source_stage="llm_strategy_run",
        limit_price=limit_price,
        pending_timeout_min=pending_timeout_min,
    )
    err = intent.validation_error()
    if err:
        raise LiveSubmitError(f"execution contract rejects the LLM order: {err}")
    from src.execution.executor import effective_risk_per_unit
    ex = load_executor_config(symbol)
    size = preview_sizing(intent, ex, cap_usdt=cap)
    if not size.ok or size.qty <= 0:
        raise LiveSubmitError(f"cannot size live order: {size.reason or 'qty is zero or below min_order_qty'}")
    effective_delta = effective_risk_per_unit(limit_price, stop_loss, ex, order_type="limit")
    binding = "risk" if risk_budget / effective_delta <= cap / limit_price else "notional"
    view = DecisionView(
        symbol=symbol,
        ts=now_ms,
        action="enter",
        decision_ref=decision_ref,
        source_stage="llm_strategy_run",
        release="llm_single_run",
        strategy="llm_strategy_single_run",
        intent=intent,
        reason_codes=("validation_warning",) if not bool((record.get("validation") or {}).get("valid")) else (),
        checks=({"validation": record.get("validation")},),
    )
    ticket = {
        "side": intent.side, "order_type": "limit", "limit_price": limit_price,
        "stop_loss": stop_loss, "take_profit": take_profit,
        "valid_for_hours": hours, "valid_until_ms": expires_ts,
        "pending_timeout_min": pending_timeout_min,
        "risk_budget_usdt": risk_budget, "cap_usdt": cap,
        "risk_pct": round(risk_pct, 8), "qty": size.qty,
        "notional_usdt": round(size.notional_usdt, 4),
        "estimated_max_loss_usdt": round(size.qty * effective_delta, 4),
        "binding_constraint": binding,
    }
    return view, ticket
