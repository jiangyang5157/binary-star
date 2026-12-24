"""Manually confirmed live submission for an LLM single-run LIMIT ticket.

The LLM run is still a research record. Submission is a separate, explicit
action: only a user-confirmed ticket becomes an OrderIntent, and it is handed to
the existing ExecutionRunner through a manual-only LiveLoop (no strategy
decision cycle).
"""
from __future__ import annotations

import math
import threading
import time
from pathlib import Path
from typing import Optional

from src.execution import live_loop as live_loop_module
from src.execution.decision_sources import DecisionView
from src.execution.executor import load_executor_config
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger, make_execution_ref
from src.execution.sizing import preview_sizing
from src.pipeline.data import load_system_config
from src.store.io import read_json, write_json
from src.store.keys import now_iso
from src.store.paths import data_root_for

from .validation import account_cap_risk

HOUR_MS = 3_600_000
SUBMISSION_SCHEMA = "llm_strategy_live_submission/v1"
_SUBMIT_LOCK = threading.Lock()


class LiveSubmitError(RuntimeError):
    """A precondition for a real live submission is not met."""


class ManualDecisionSource:
    """One DecisionSource driven by explicitly confirmed LLM LIMIT tickets."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._view: Optional[DecisionView] = None

    def submit(self, view: DecisionView) -> None:
        with self._lock:
            self._view = view

    def latest(self, symbol: str, *, as_of: Optional[int] = None) -> Optional[DecisionView]:
        with self._lock:
            view = self._view
        if view is None or view.symbol != str(symbol).upper():
            return None
        if as_of is not None and int(view.ts) > int(as_of):
            return None
        return view


def _noop_cycle(symbol: str, cfg: dict, ts: int) -> dict:
    """Manual-only live loop: no local strategy decision is produced."""
    return {"manual_only": True, "symbol": symbol, "ts": ts}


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
    p = _submission_dir(symbol, cfg) / (str(run_id) + ".json")
    rec = read_json(p, default=None)
    return rec if isinstance(rec, dict) and rec.get("schema") == SUBMISSION_SCHEMA else None


def _write_submission(symbol: str, run_id: str, rec: dict, cfg: Optional[dict] = None) -> Path:
    d = _submission_dir(symbol, cfg)
    d.mkdir(parents=True, exist_ok=True)
    p = d / (str(run_id) + ".json")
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
    ex = load_executor_config(symbol)
    size = preview_sizing(intent, ex, cap_usdt=cap)
    if not size.ok or size.qty <= 0:
        raise LiveSubmitError(f"cannot size live order: {size.reason or 'qty is zero or below min_order_qty'}")
    effective_delta = abs(limit_price - stop_loss) + 2.0 * ex.taker_fee_rate * limit_price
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


def _wait_for_outcome(loop, decision_ref: str, timeout: float = 20.0) -> dict:
    """Wait for the next live loop tick to accept our decision."""
    deadline = time.monotonic() + timeout
    execution_ref = make_execution_ref(loop.symbol, decision_ref)
    while time.monotonic() < deadline:
        status = loop.status()
        pending_order = status.get("pending_order") or {}
        if status.get("pending") == execution_ref or pending_order.get("decision_ref") == decision_ref:
            pending = getattr(loop.runner, "_pending", None) or {}
            return {"status": "pending", "order_id": pending.get("order_id"), "execution_ref": execution_ref}
        if status.get("owner") == execution_ref:
            return {"status": "filled", "execution_ref": execution_ref}
        err = str(status.get("last_error") or "")
        if err and err not in ("broker_rejected", "size_zero") and "bad_intent" not in err:
            # The loop may carry an old error; only report one that appeared while
            # waiting by comparing after the wait when no accepted order exists.
            pass
        time.sleep(0.25)
    err = str(loop.status().get("last_error") or "")
    return {"status": "queued", **({"error": err} if err else {})}


def submit_live_order(record: dict, *, now_ms: Optional[int] = None) -> dict:
    """Explicitly submit one LLM LIMIT to the live execution path.

    Returns the persisted submission record. Raises LiveSubmitError before any
    real order request when an environment/precondition is not met.
    """
    with _SUBMIT_LOCK:
        view, ticket = build_live_view(record, now_ms=now_ms)
        symbol = view.symbol
        decision_ref = view.decision_ref
        if not live_loop_module.live_available():
            raise LiveSubmitError("LIVE is not configured (Binance credentials missing)")

        cfg = load_system_config()
        if read_submission(symbol, str(record.get("run_id")), cfg) is not None:
            raise LiveSubmitError("this run already has a live submission; create a new LLM run to submit again")
        ledger = ExecutionLedger(symbol, root=data_root_for(cfg))
        if ledger.has_decision(decision_ref):
            raise LiveSubmitError("this run was already submitted; refusing to place a duplicate order")

        loop = live_loop_module.get_live(symbol)
        if loop is not None:
            if not getattr(loop, "llm_manual", False):
                raise LiveSubmitError("a normal live strategy session exists for this symbol; stop it before submitting an LLM order")
            st = loop.status()
            if not st.get("running") or st.get("stopping"):
                raise LiveSubmitError("the LLM live session for this symbol is not running")
            if st.get("pending") or st.get("position"):
                raise LiveSubmitError("the LLM live session already has a pending order or open position")
            if st.get("blocked"):
                raise LiveSubmitError(f"the LLM live session is blocked ({st.get('blocked')})")
            if loop.cap_usdt is None or abs(float(loop.cap_usdt) - ticket["cap_usdt"]) > 1e-8:
                raise LiveSubmitError("the active LLM live session cap differs from this run; stop it and retry")
            source = getattr(loop, "llm_manual_source", None)
        else:
            source = ManualDecisionSource()
            try:
                loop = live_loop_module.start_live(
                    symbol,
                    cap_usdt=ticket["cap_usdt"],
                    decision_source=source,
                    cycle_fn=_noop_cycle,
                    min_decision_ts=0,
                    tick_seconds=5.0,
                )
            except Exception as exc:  # noqa: BLE001 - surface live precondition as a readable error
                raise LiveSubmitError(f"could not start manual-only live session: {exc}") from exc
            loop.llm_manual = True
            loop.llm_manual_source = source
            st = loop.status()
            if st.get("position") is not None or st.get("blocked"):
                try:
                    live_loop_module.stop_live(symbol)
                except Exception:  # noqa: BLE001 - preserve the preflight refusal
                    pass
                raise LiveSubmitError(
                    f"live preflight refused ({st.get('blocked') or 'position_present'}): "
                    "broker already has a position with no ledger owner; protect/close it before trading. "
                    "No LLM order was sent."
                )
        if source is None:
            raise LiveSubmitError("active LLM live session has no manual decision source")

        pre_error = str(loop.status().get("last_error") or "")
        source.submit(view)
        outcome = _wait_for_outcome(loop, decision_ref)
        if outcome.get("status") == "queued":
            if outcome.get("error") and outcome["error"] != pre_error:
                outcome["status"] = "rejected"
            elif outcome.get("error"):
                outcome.pop("error", None)
        submission = {
            "schema": SUBMISSION_SCHEMA,
            "run_id": record.get("run_id"),
            "symbol": symbol,
            "created_at": now_iso(),
            "user_confirmed": True,
            "decision_ref": decision_ref,
            "validation": record.get("validation") or {},
            "ticket": ticket,
            "live_session_run_id": loop.run_id,
            **outcome,
        }
        _write_submission(symbol, str(record.get("run_id")), submission, cfg)
        if submission.get("status") == "queued" and submission.get("error"):
            submission["message"] = "ExecutionRunner has not accepted the order yet; check Live before retrying."
        return submission
