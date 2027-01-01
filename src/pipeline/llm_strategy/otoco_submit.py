"""Independent OTOCO sender for a confirmed LLM single-run LIMIT ticket.

This path deliberately does not use LiveLoop/ExecutionRunner: those manage one
owned position per symbol and read the broker's *net* position.  A single-run
ticket is an independent limit entry with its own TP/SL OCO, so its quantity is
the ticket qty even when the margin account already holds other BTC.

The shared ticket construction (OrderIntent validation and preview_sizing)
still lives in ``live_submit.build_live_view``.  This module only adds the
exchange transport and its own OTOCO submission state.
"""
from __future__ import annotations

import math
import threading
import time
from typing import Optional

from src.execution import live_loop as live_loop_module
from src.execution.executor import load_executor_config
from src.execution.manual_margin import compute_sl_limit_price, floor_qty
from src.pipeline.data import load_system_config
from src.store.io import read_json
from src.store.keys import now_iso
from src.store.paths import data_root_for

from .live_submit import (
    SUBMISSION_SCHEMA, LiveSubmitError,
    build_live_view, is_live_loop_record, read_submission, write_submission,
)

OTOCO_KIND = "otoco"
ACTIVE_STATUSES = {"pending", "filled"}
TERMINAL_STATUSES = {"closed", "cancelled", "rejected", "oco_cancelled"}
_MONITOR_INTERVAL_SECONDS = 10.0
_SUBMIT_LOCK = threading.Lock()
_IO_LOCK = threading.Lock()
_monitor_lock = threading.Lock()
_monitor_started = False


def _num(value) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _entry_side(side: str) -> str:
    return "BUY" if str(side).upper() == "LONG" else "SELL"


def is_retryable_rejected(submission: Optional[dict]) -> bool:
    """Only an explicitly verified no-order rejection may reuse the same run."""
    return bool(submission and submission.get("status") == "rejected"
                and submission.get("retryable") is True)


def _stop_limit_price(symbol: str, ticket: dict) -> float:
    """Compute buffered SL-limit price via shared manual_margin primitive (no Step4 dep)."""
    return compute_sl_limit_price(symbol, str(ticket["side"]).upper(), float(ticket["stop_loss"]))


def _order_ids_from_response(resp: dict) -> list:
    ids = []
    seen = set()
    for row in (resp.get("orderReports") or []) + (resp.get("orders") or []):
        oid = row.get("orderId")
        if oid is not None and str(oid) not in seen:
            seen.add(str(oid))
            ids.append(oid)
    return ids


def _close_quietly(client) -> None:
    close = getattr(client, "close", None)
    if callable(close):
        try:
            close()
        except Exception:  # noqa: BLE001
            pass


def submit_otoco_order(record: dict, *, now_ms: Optional[int] = None,
                       client=None) -> dict:
    """Submit one confirmed LLM LIMIT as an independent margin OTOCO.

    No broker-position precondition is checked.  ``pendingQuantity`` is set to
    the ticket qty by BinanceMarginClient.place_otoco_order.
    """
    with _SUBMIT_LOCK:
        if not isinstance(record, dict):
            raise LiveSubmitError("invalid run record")
        if is_live_loop_record(record):
            raise LiveSubmitError("automated live_loop runs cannot be submitted via manual OTOCO")
        if not live_loop_module.live_available():
            raise LiveSubmitError("LIVE is not configured (Binance credentials missing)")
        cfg = load_system_config()
        symbol = str(record.get("symbol") or "").upper()
        status_fn = getattr(live_loop_module, "live_status", None)
        live_sessions = status_fn() if callable(status_fn) else {}
        sess = live_sessions.get(symbol) if isinstance(live_sessions, dict) else None
        if isinstance(sess, dict) and (
            sess.get("running") or sess.get("stopping") or sess.get("position") or sess.get("pending")
        ):
            raise LiveSubmitError(
                f"{symbol} has an active LiveLoop session (running/open/pending); "
                "stop it on /live before submitting a manual OTOCO order"
            )
        from src.execution.live_registry import account_symbol_locked_by_other_process
        other_owner = account_symbol_locked_by_other_process(symbol)
        if other_owner:
            raise LiveSubmitError(
                f"{symbol} is actively running Real Live in another process ({other_owner}); "
                "stop it before submitting a manual OTOCO order"
            )
        run_id = str(record.get("run_id") or "")
        existing = read_submission(symbol, run_id, cfg)
        if existing is not None and not is_retryable_rejected(existing):
            raise LiveSubmitError("this run already has a live submission; create a new LLM run to submit again")

        _view, ticket = build_live_view(record, now_ms=now_ms)
        ex = load_executor_config(symbol)
        qty = floor_qty(float(ticket["qty"]), ex.precision_qty)
        if qty < ex.min_order_qty:
            raise LiveSubmitError(f"floored qty {qty} is below min_order_qty {ex.min_order_qty}")
        from src.infrastructure.binance.margin_client import BinanceMarginClient
        owns_client = client is None
        client = client or BinanceMarginClient()
        side = _entry_side(ticket["side"])
        try:
            resp = client.place_otoco_order_response(
                symbol, side, qty, float(ticket["limit_price"]),
                float(ticket["take_profit"]), float(ticket["stop_loss"]),
                _stop_limit_price(symbol, ticket),
            )
        finally:
            if owns_client:
                _close_quietly(client)
        if not resp or resp.get("orderListId") is None:
            raise LiveSubmitError(
                "Binance did not return an OTOCO orderListId; no submission record written. "
                "Check Binance open orders before retrying."
            )
        ids = _order_ids_from_response(resp)
        submission = {
            "schema": SUBMISSION_SCHEMA,
            "submission_kind": OTOCO_KIND,
            "run_id": record.get("run_id"),
            "symbol": symbol,
            "created_at": now_iso(),
            "user_confirmed": True,
            "decision_ref": "llm_strategy_run:" + run_id,
            "validation": record.get("validation") or {},
            "ticket": ticket,
            "status": "pending",
            "order_list_id": int(resp["orderListId"]),
            "working_order_id": ids[0] if ids else None,
            "order_ids": ids,
            "list_order_status": resp.get("listOrderStatus"),
        }
        if existing is not None:
            submission["retried_from"] = {
                "status": existing.get("status"),
                "created_at": existing.get("created_at"),
                "error": existing.get("error"),
            }
        write_submission(symbol, run_id, submission, cfg)
        return submission


def _derive_status(submission: dict, order_list: dict, client) -> None:
    """Best-effort status from the margin order-list join (read-only)."""
    symbol = submission["symbol"]
    working_id = submission.get("working_order_id")
    orders = order_list.get("orders") or []
    if working_id is None:
        for row in orders:
            if row.get("orderId") is not None:
                working_id = row["orderId"]
                submission["working_order_id"] = working_id
                break

    working = None
    if working_id is not None:
        working = client.get_margin_order(symbol, working_id)
        if working is None:
            for row in orders:
                if str(row.get("orderId")) == str(working_id):
                    working = row if row.get("status") else None
                    break
    if working is not None:
        wstatus = str(working.get("status") or "").upper()
        executed = _num(working.get("executedQty")) or 0.0
        submission["working_status"] = wstatus
        submission["filled_qty"] = executed
        quote = _num(working.get("cummulativeQuoteQty"))
        if executed > 0 and quote is not None and quote > 0:
            submission["filled_avg_price"] = round(quote / executed, 8)
        if wstatus == "FILLED":
            submission["status"] = "filled"
        elif wstatus in ("CANCELED", "CANCELLED", "EXPIRED", "REJECTED"):
            submission["status"] = "cancelled"
            submission["cancel_reason"] = "exchange_" + wstatus.lower()
        elif wstatus in ("NEW", "PARTIALLY_FILLED", "PENDING_NEW"):
            submission["status"] = "pending"

    fill_children = []
    for row in orders:
        oid = row.get("orderId")
        if oid is None or str(oid) == str(working_id):
            continue
        child = client.get_margin_order(symbol, oid)
        if child is None and row.get("status"):
            child = row
        if child and str(child.get("status") or "").upper() == "FILLED":
            fill_children.append(child)
    if fill_children:
        child = fill_children[0]
        submission["status"] = "closed"
        submission["exit_type"] = str(child.get("type") or "")
        c_exec = _num(child.get("executedQty")) or 0.0
        c_quote = _num(child.get("cummulativeQuoteQty"))
        if c_exec > 0 and c_quote is not None and c_quote > 0:
            submission["exit_price"] = round(c_quote / c_exec, 8)
        else:
            submission["exit_price"] = _num(child.get("avgPrice")) or _num(child.get("price"))
        from src.execution.timestamps import normalize_ts_ms
        raw_closed = child.get("updateTime") or child.get("time")
        submission["closed_at_ms"] = normalize_ts_ms(raw_closed) if raw_closed is not None else None
    elif str(order_list.get("listOrderStatus") or "").upper() == "ALL_DONE":
        if submission.get("status") == "filled":
            submission["status"] = "oco_cancelled"
            submission["warning"] = "working_filled_oco_ended_without_fill; check exchange position"
        elif submission.get("status") not in ("closed", "oco_cancelled"):
            submission["status"] = "cancelled"
            submission["cancel_reason"] = "list_all_done"


def _cancel_reason(submission: dict, client, now_ms: int) -> None:
    """Cancel a still-pending GTC entry after its valid_until window."""
    if submission.get("status") != "pending":
        return
    until = _num((submission.get("ticket") or {}).get("valid_until_ms"))
    if not until or now_ms < until:
        return
    filled = _num(submission.get("filled_qty")) or 0.0
    qty = _num((submission.get("ticket") or {}).get("qty")) or 0.0
    if filled > 0 and qty > 0 and filled < qty - 1e-12:
        # A partial fill is not covered by the OCO (it waits for a full fill).
        # Do not cancel and leave it naked: flag it for an operator instead.
        submission["warning"] = "partial_fill_expired; manual protection required"
        return
    if client.cancel_margin_order_list(submission["symbol"], int(submission["order_list_id"])):
        submission["status"] = "cancelled"
        submission["cancel_reason"] = "expired"
        submission["cancelled_at"] = now_iso()
    else:
        submission["last_refresh_error"] = "expiry_cancel_failed"


def refresh_otoco_order(submission: dict, *, client=None, now_ms: Optional[int] = None) -> dict:
    """Refresh one submission from the exchange order list; never sends an entry."""
    if submission.get("submission_kind") != OTOCO_KIND:
        return submission
    if submission.get("status") in TERMINAL_STATUSES:
        return submission
    order_list_id = submission.get("order_list_id")
    if order_list_id is None:
        return submission
    from src.infrastructure.binance.margin_client import BinanceMarginClient
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    owns_client = client is None
    try:
        if client is None:
            client = BinanceMarginClient()
        order_list = client.get_margin_order_list(int(order_list_id))
        if order_list:
            submission["list_order_status"] = order_list.get("listOrderStatus")
            _derive_status(submission, order_list, client)
            _cancel_reason(submission, client, now_ms)
        else:
            submission["last_refresh_error"] = "order_list_unavailable"
    except Exception as exc:  # noqa: BLE001 - status refresh must not break reads
        submission["last_refresh_error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    finally:
        if owns_client and client is not None:
            _close_quietly(client)
    submission["last_checked_at"] = now_iso()
    return submission


def refresh_submission(symbol: str, run_id: str, *, cfg: Optional[dict] = None,
                       client=None, now_ms: Optional[int] = None) -> Optional[dict]:
    cfg = cfg or load_system_config()
    with _IO_LOCK:
        sub = read_submission(symbol, run_id, cfg)
        if sub is None or sub.get("submission_kind") != OTOCO_KIND:
            return sub
        before = {k: v for k, v in sub.items() if k != "last_checked_at"}
        refresh_otoco_order(sub, client=client, now_ms=now_ms)
        if {k: v for k, v in sub.items() if k != "last_checked_at"} != before:
            write_submission(symbol, run_id, sub, cfg)
        return sub


def _active_otoco_submissions(cfg: dict) -> list[dict]:
    out = []
    root = data_root_for(cfg)
    for p in root.glob("*/llm_strategy_submission/*.json"):
        rec = read_json(p, default=None)
        if (isinstance(rec, dict) and rec.get("schema") == SUBMISSION_SCHEMA
                and rec.get("submission_kind") == OTOCO_KIND
                and rec.get("status") in ACTIVE_STATUSES):
            out.append(rec)
    return out


def refresh_active_otoco_submissions(*, client=None, now_ms: Optional[int] = None) -> int:
    """One monitor pass for pending/filled OTOCO tickets (safe for tests)."""
    cfg = load_system_config()
    rows = _active_otoco_submissions(cfg)
    if not rows:
        return 0
    from src.infrastructure.binance.margin_client import BinanceMarginClient
    owns_client = client is None
    client = client or BinanceMarginClient()
    try:
        for sub in rows:
            with _IO_LOCK:
                cur = read_submission(sub["symbol"], sub["run_id"], cfg)
                if cur is None or cur.get("status") not in ACTIVE_STATUSES:
                    continue
                before = {k: v for k, v in cur.items() if k != "last_checked_at"}
                refresh_otoco_order(cur, client=client, now_ms=now_ms)
                if {k: v for k, v in cur.items() if k != "last_checked_at"} != before:
                    write_submission(cur["symbol"], cur["run_id"], cur, cfg)
    finally:
        if owns_client:
            _close_quietly(client)
    return len(rows)


def _monitor_loop() -> None:
    while True:
        try:
            refresh_active_otoco_submissions()
        except Exception:  # noqa: BLE001 - daemon should survive transient failures
            pass
        time.sleep(_MONITOR_INTERVAL_SECONDS)


def ensure_otoco_monitor() -> None:
    global _monitor_started
    with _monitor_lock:
        if _monitor_started:
            return
        _monitor_started = True
    threading.Thread(target=_monitor_loop, name="llm-otoco-monitor", daemon=True).start()
