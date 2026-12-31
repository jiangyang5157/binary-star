"""Startup reconciliation and submitted-position recovery for ExecutionRunner.

Extracted from `execution_runner.py` to isolate restart/crash safety flows:
- `reconcile_runner`: cleans up unfilled resting orders on restart, promotes
  offline fills, reconstructs offline exits from exchange trades, hydrates
  broker tracking & one-shot partial state, and verifies active OCO protection.
- `adopt_submitted_position`: resolves ambiguous submissions (`AmbiguousOrderError`)
  via deterministic `clientOrderId`, re-hydrates resting orders or fills, and
  protects newly adopted positions.
"""
from __future__ import annotations

from dataclasses import replace as _replace
import time
from typing import Any

from src.execution.binance_broker import make_client_order_id
from src.execution.brokers import Position
from src.execution.intents import OrderIntent
from src.execution.protocols import ReconcileRunnerHost, accepts_kwarg as _accepts_kwarg
from src.execution.reconciler import ReconcileResult, reconcile
from src.execution.timestamps import normalize_ts_ms


def _normalize_exec_price(broker: Any, px: float) -> float:
    """Normalize an exchange execution-symbol price to canonical quote via broker when available."""
    val = float(px or 0.0)
    if val <= 0:
        return val
    norm = getattr(broker, "normalize_exec_price", None)
    if callable(norm):
        try:
            return float(norm(val))
        except Exception:  # noqa: BLE001
            return val
    return val


def _recover_filled_and_closed(runner: ReconcileRunnerHost, ref: str, sub: dict, order: dict) -> bool:
    """Recover a submitted order that filled AND exited while offline (pos is None, order status=FILLED)."""
    exec_qty = float(order.get("executedQty") or 0.0)
    if exec_qty <= 0:
        return False
    oid = order.get("orderId")
    cum_q = float(order.get("cummulativeQuoteQty") or 0.0)
    order_px = (cum_q / exec_qty) if cum_q > 0 else float(order.get("price") or 0.0)
    if order_px > 0:
        fill_px = _normalize_exec_price(runner.broker, order_px)
    else:
        fill_px = float(sub.get("limit_price") or sub.get("entry_ref") or 0.0)
    fill_ts = normalize_ts_ms(order.get("updateTime") or order.get("transactTime") or order.get("time") or sub.get("ts") or 0) or int(time.time() * 1000)
    side = str(sub.get("side") or ("LONG" if str(order.get("side") or "").upper() == "BUY" else "SHORT")).upper()
    runner.ledger.record_filled(
        ref, ts=fill_ts, price=float(fill_px), qty=float(exec_qty),
        order_id=(str(oid) if oid is not None else sub.get("order_id")),
    )
    runner._log("reconcile_offline_filled", level="warn", execution_ref=ref,
                order_id=(str(oid) if oid is not None else None), price=fill_px, qty=exec_qty)
    notify_fill = getattr(runner, "_notify_fill", None)
    if callable(notify_fill):
        notify_fill(ref, None, price=float(fill_px), qty=float(exec_qty), fill_ts=fill_ts, protected_ok=False)
    recover = getattr(runner.broker, "recover_exit_event", None)
    if callable(recover):
        try:
            pos = Position(
                runner.symbol, side, float(exec_qty), float(fill_px),
                sub.get("stop_loss"), sub.get("take_profit"),
            )
            ev = recover(pos, fill_ts)
            if ev is not None:
                runner.ledger.record_closed(
                    ref, ts=ev.ts, price=ev.price, qty=ev.qty,
                    reason=ev.reason, fee=ev.fee,
                    gap_stop=ev.gap_stop, bars_held=ev.bars_held,
                )
                runner._log("reconcile_closed_from_trades", level="warn",
                            execution_ref=ref, price=ev.price, qty=ev.qty,
                            reason=ev.reason, fee=ev.fee)
                notify_exit = getattr(runner, "_notify_exit", None)
                if callable(notify_exit):
                    notify_exit(
                        ref, exit_price=float(ev.price), exit_qty=float(ev.qty),
                        exit_reason=str(ev.reason or "closed"), fee=float(ev.fee or 0.0),
                        close_ts=ev.ts, bars_held=ev.bars_held,
                    )
                return True
        except Exception as exc:  # noqa: BLE001
            runner._log("error", level="warn", reason="reconcile_offline_exit_recovery_failed",
                        execution_ref=ref, detail=str(exc)[:160])
    return False


def reconcile_runner(runner: ReconcileRunnerHost) -> ReconcileResult:
    """Reconcile ledger vs broker exchange truth for ``runner`` on startup."""
    res = reconcile(runner.symbol, runner.ledger, runner.broker)
    # Restart safety for unfilled entries (especially resting limit orders):
    # cancel open orders, mark the owner cancelled, then re-reconcile.
    if res.status == "pending":
        st = runner.ledger.open_state() or {}
        if st.get("submitted") and not st.get("filled"):
            ref = st.get("execution_ref")
            sub = st.get("submitted") or {}
            # Check exchange status BEFORE blind cancel: order may have filled & exited offline!
            handled_offline_fill = False
            resolver = getattr(runner.broker, "resolve_submitted_order", None)
            coid = make_client_order_id(ref)
            if callable(resolver) and coid:
                try:
                    ostatus, order = resolver(runner.symbol, coid)
                except Exception:  # noqa: BLE001
                    ostatus, order = "unknown", None
                if ostatus == "found" and isinstance(order, dict):
                    st_str = str(order.get("status") or "").upper()
                    exec_qty = float(order.get("executedQty") or 0.0)
                    if st_str == "FILLED" and exec_qty > 0 and ref:
                        _recover_filled_and_closed(runner, str(ref), sub, order)
                        res = reconcile(runner.symbol, runner.ledger, runner.broker)
                        handled_offline_fill = True
            if not handled_offline_fill:
                try:
                    ok = bool(runner.broker.cancel_all_symbol_orders(runner.symbol))
                except Exception:  # noqa: BLE001
                    ok = False
                if ok:
                    try:
                        pos_after = runner.broker.get_position(runner.symbol)
                    except Exception:  # noqa: BLE001
                        pos_after = None
                        ok = False
                    if ok and pos_after is None:
                        clear_pending = getattr(runner.broker, "clear_pending", None)
                        if callable(clear_pending):
                            clear_pending()
                        runner.ledger.record_cancelled(
                            ref, ts=int(time.time() * 1000), reason="restart_pending_cleanup"
                        )
                        runner._log(
                            "order_cancelled", level="warn",
                            execution_ref=ref, reason="restart_pending_cleanup",
                        )
                    res = reconcile(runner.symbol, runner.ledger, runner.broker)
                if not ok:
                    runner._log(
                        "order_cancel_failed", level="warn",
                        execution_ref=ref, reason="restart_pending_cleanup",
                    )

    # A fill may happen while the loop is down: promote `submitted` -> `filled`.
    if res.status == "open" and res.execution_ref and res.position is not None:
        st = runner.ledger.open_state() or {}
        if st.get("submitted") and not st.get("filled"):
            sub = st.get("submitted") or {}
            eff_oid = sub.get("order_id")
            pos_now = res.position
            resolver = getattr(runner.broker, "resolve_submitted_order", None)
            if callable(resolver):
                try:
                    ostatus, ord_info = resolver(runner.symbol, make_client_order_id(res.execution_ref))
                    if ostatus == "found" and isinstance(ord_info, dict):
                        if ord_info.get("orderId") is not None:
                            eff_oid = str(ord_info["orderId"])
                        ord_st = str(ord_info.get("status") or "").upper()
                        if ord_st in ("PARTIALLY_FILLED", "NEW") and eff_oid and str(eff_oid).isdigit():
                            canceler = getattr(runner.broker, "cancel_entry_order", None)
                            if callable(canceler) and canceler(runner.symbol, str(eff_oid)):
                                refreshed = runner.broker.get_position(runner.symbol)
                                if refreshed is not None:
                                    pos_now = refreshed
                except Exception:  # noqa: BLE001
                    pass
            fill_ts = runner._infer_fill_ts(
                pos_now.side,
                order_id=eff_oid,
                since_ts=int(sub.get("ts") or 0),
            )
            fill_price = float(
                pos_now.entry_price
                or sub.get("limit_price")
                or sub.get("entry_ref")
                or 0.0
            )
            runner.ledger.record_filled(
                res.execution_ref, ts=fill_ts,
                price=fill_price, qty=float(pos_now.qty),
                order_id=eff_oid,
            )
            res = reconcile(runner.symbol, runner.ledger, runner.broker)
            runner._log(
                "reconcile_filled_owner", level="warn",
                execution_ref=res.execution_ref,
                price=fill_price,
                qty=float(pos_now.qty),
            )
            notify_fill = getattr(runner, "_notify_fill", None)
            if callable(notify_fill):
                notify_fill(
                    res.execution_ref, None,
                    price=fill_price, qty=float(pos_now.qty),
                    fill_ts=fill_ts, protected_ok=bool((st.get("protected") or {}).get("ok")),
                )

    # Position closed while loop was down: reconstruct exit from broker trades.
    if res.status == "missing_position":
        st = runner.ledger.open_state() or {}
        sub = st.get("submitted") or {}
        filled = st.get("filled") or {}
        pe = st.get("partial_exit") or None
        ref = st.get("execution_ref") or res.execution_ref
        recover = getattr(runner.broker, "recover_exit_event", None)
        if callable(recover) and ref and filled:
            try:
                eff_sl = (pe.get("new_sl") if isinstance(pe, dict) else None) or sub.get("stop_loss")
                eff_tp = (pe.get("new_tp") if isinstance(pe, dict) else None) or sub.get("take_profit")
                pos = Position(
                    runner.symbol,
                    str(sub.get("side") or "LONG"),
                    float(filled.get("qty") or sub.get("qty") or 0.0),
                    float(filled.get("price") or 0.0),
                    eff_sl,
                    eff_tp,
                )
                rec_kwargs: dict[str, Any] = {}
                if _accepts_kwarg(recover, "partial_done"):
                    rec_kwargs["partial_done"] = isinstance(pe, dict)
                if _accepts_kwarg(recover, "partial_order_id"):
                    rec_kwargs["partial_order_id"] = (pe.get("order_id") if isinstance(pe, dict) else None)
                ev = recover(pos, int(filled.get("ts") or 0), **rec_kwargs)
                if ev is not None:
                    runner.ledger.record_closed(
                        ref, ts=ev.ts, price=ev.price, qty=ev.qty,
                        reason=ev.reason, fee=ev.fee,
                        gap_stop=ev.gap_stop, bars_held=ev.bars_held,
                    )
                    runner._log(
                        "reconcile_closed_from_trades", level="warn",
                        execution_ref=ref, price=ev.price, qty=ev.qty,
                        reason=ev.reason, fee=ev.fee,
                    )
                    notify_exit = getattr(runner, "_notify_exit", None)
                    if callable(notify_exit):
                        notify_exit(
                            ref, exit_price=float(ev.price), exit_qty=float(ev.qty),
                            exit_reason=str(ev.reason or "closed"), fee=float(ev.fee or 0.0),
                            close_ts=ev.ts, bars_held=ev.bars_held,
                        )
                    res = reconcile(runner.symbol, runner.ledger, runner.broker)
            except Exception as exc:  # noqa: BLE001 - keep blocked if reconstruction is uncertain
                runner._log(
                    "error", level="warn", reason="reconcile_recovery_failed",
                    execution_ref=ref, detail=str(exc)[:160],
                )

    runner.reconcile_result = res
    runner._blocked_reason = "" if res.can_trade else res.status
    if res.execution_ref and res.status == "open":
        runner._open = {"execution_ref": res.execution_ref}
        try:
            st = runner.ledger.open_state() or {}
            filled = st.get("filled") or {}
            sub = st.get("submitted") or {}
            pe = st.get("partial_exit") or None
            tracker = getattr(runner.broker, "track_existing", None)
            fill_ts = int(filled.get("ts") or sub.get("ts") or 0)
            eff_sl = (pe.get("new_sl") if isinstance(pe, dict) else None) or sub.get("stop_loss")
            eff_tp = (pe.get("new_tp") if isinstance(pe, dict) else None) or sub.get("take_profit")
            if isinstance(pe, dict):
                runner._open["partial_done"] = True
            if tracker is not None and res.position is not None:
                pos_to_track = res.position
                filled_px = float(filled.get("price") or 0.0)
                if float(pos_to_track.entry_price or 0.0) <= 0 and filled_px > 0:
                    pos_to_track = _replace(pos_to_track, entry_price=filled_px)
                tk_kwargs: dict[str, Any] = {"sl": eff_sl, "tp": eff_tp}
                if _accepts_kwarg(tracker, "orig_sl"):
                    tk_kwargs["orig_sl"] = sub.get("stop_loss")
                if _accepts_kwarg(tracker, "orig_tp"):
                    tk_kwargs["orig_tp"] = sub.get("take_profit")
                if _accepts_kwarg(tracker, "partial_done"):
                    tk_kwargs["partial_done"] = isinstance(pe, dict)
                    tk_kwargs["partial_ts"] = int((pe or {}).get("ts") or 0)
                if _accepts_kwarg(tracker, "partial_exit"):
                    tk_kwargs["partial_exit"] = pe if isinstance(pe, dict) else None
                if _accepts_kwarg(tracker, "entry_order_id"):
                    tk_kwargs["entry_order_id"] = filled.get("order_id")
                if _accepts_kwarg(tracker, "partial_order_id"):
                    tk_kwargs["partial_order_id"] = (pe.get("order_id") if isinstance(pe, dict) else None)
                tracker(pos_to_track, fill_ts, **tk_kwargs)
            needs_protect = not (st.get("protected") or {}).get("ok")
            if not needs_protect and runner.mode == "live" and res.position is not None:
                checker = getattr(runner.broker, "has_active_exit_orders", None)
                if callable(checker):
                    exit_side = "SELL" if str(res.position.side).upper() == "LONG" else "BUY"
                    try:
                        if not bool(checker(runner.symbol, exit_side, float(res.position.qty))):
                            needs_protect = True
                            runner._log(
                                "reconcile_missing_exit_orders", level="warn",
                                execution_ref=res.execution_ref,
                                side=res.position.side, qty=float(res.position.qty),
                            )
                    except Exception as exc:  # noqa: BLE001 - fail closed; _protect_open re-checks safely
                        needs_protect = True
                        runner._log(
                            "reconcile_exit_orders_check_failed", level="warn",
                            execution_ref=res.execution_ref, detail=str(exc)[:160],
                        )
            if needs_protect:
                runner._open["needs_protect"] = True
        except Exception as exc:  # noqa: BLE001 - fail closed: force protection re-check on next tick
            runner._open["needs_protect"] = True
            runner._log("error", level="warn", reason="track_existing_failed", detail=str(exc)[:160])

    runner._log(
        "reconcile",
        level=(None if res.can_trade else "warn"),
        status=res.status, can_trade=res.can_trade,
        execution_ref=res.execution_ref, detail=res.detail,
    )
    return res


def adopt_submitted_position(runner: ReconcileRunnerHost) -> bool:
    """Recover an accepted entry whose fill/pending event was lost to timeout or restart."""
    if runner._open is not None or runner._pending is not None:
        return False
    st = runner.ledger.open_state() or {}
    if not st or st.get("filled") or st.get("cancelled"):
        return False
    ref = st.get("execution_ref")
    if not ref:
        return False
    try:
        pos = runner.broker.get_position(runner.symbol)
    except Exception:  # noqa: BLE001 - unknown broker state; retry next tick
        return False
    sub = st.get("submitted") or {}
    if pos is None:
        resolver = getattr(runner.broker, "resolve_submitted_order", None)
        coid = make_client_order_id(ref)
        if callable(resolver) and coid:
            try:
                ostatus, order = resolver(runner.symbol, coid)
            except Exception:  # noqa: BLE001
                ostatus, order = "unknown", None
            if ostatus == "not_found":
                runner._record_entry_failure(ref, reason="ambiguous_confirmed_not_found")
                if runner._blocked_reason == "pending":
                    runner._blocked_reason = ""
                runner._log(
                    "order_cancelled", level="warn",
                    execution_ref=ref, reason="ambiguous_confirmed_not_found",
                )
            elif ostatus == "found" and isinstance(order, dict):
                st_str = str(order.get("status") or "").upper()
                exec_qty = float(order.get("executedQty") or 0.0)
                if st_str in ("CANCELED", "CANCELLED", "REJECTED", "EXPIRED") and exec_qty <= 0:
                    runner._record_entry_failure(ref, reason="exchange_order_inactive")
                    if runner._blocked_reason == "pending":
                        runner._blocked_reason = ""
                    runner._log(
                        "order_cancelled", level="warn",
                        execution_ref=ref, reason="exchange_order_inactive",
                    )
                elif st_str == "FILLED" and exec_qty > 0:
                    if _recover_filled_and_closed(runner, ref, sub, order):
                        if runner._blocked_reason == "pending":
                            runner._blocked_reason = ""
                        return True
                elif st_str in ("NEW", "PARTIALLY_FILLED"):
                    oid = order.get("orderId")
                    if oid is not None:
                        otype = str(sub.get("order_type") or order.get("type") or "limit").lower()
                        side = str(
                            sub.get("side")
                            or ("LONG" if str(order.get("side") or "").upper() == "BUY" else "SHORT")
                        ).upper()
                        qty = float(sub.get("qty") or order.get("origQty") or 0.0)
                        order_px_usdt = _normalize_exec_price(runner.broker, float(order.get("price") or 0.0))
                        entry_ref = float(sub.get("entry_ref") or 0.0) or order_px_usdt
                        sl = sub.get("stop_loss")
                        tp = sub.get("take_profit")
                        lp_raw = sub.get("limit_price")
                        limit_price = (
                            float(lp_raw) if lp_raw is not None
                            else ((order_px_usdt or entry_ref) if otype == "limit" else None)
                        )
                        timeout_min = int(sub.get("pending_timeout_min") or 0)
                        expires_ts = None
                        if otype == "limit" and timeout_min > 0 and sub.get("ts") is not None:
                            anchor_ts = int(sub["ts"]) + (runner.bar_ms if runner.mode == "live" else 0)
                            expires_ts = anchor_ts + timeout_min * 60_000
                        placed_ts = normalize_ts_ms(
                            order.get("transactTime") or order.get("time") or order.get("updateTime")
                            or sub.get("ts") or 0
                        )
                        rehydrated_intent = None
                        if sl is not None and tp is not None and entry_ref > 0:
                            rehydrated_intent = OrderIntent(
                                symbol=runner.symbol,
                                side=side,
                                order_type=otype,
                                entry_ref=entry_ref,
                                stop_loss=float(sl),
                                take_profit=float(tp),
                                risk_pct=float(sub.get("risk_pct") or 0.5),
                                decision_ref=str(sub.get("decision_ref") or ""),
                                release=str(sub.get("release") or ""),
                                strategy=str(sub.get("strategy") or ""),
                                priority=sub.get("priority"),
                                source_stage=str(sub.get("source_stage") or ""),
                                limit_price=limit_price,
                                pending_timeout_min=timeout_min,
                            )
                        runner._pending = {
                            "execution_ref": ref,
                            "intent": rehydrated_intent,
                            "qty": qty,
                            "order_id": str(oid),
                            "view": None,
                            "order_type": otype,
                            "limit_price": limit_price,
                            "pending_timeout_min": timeout_min,
                            "expires_ts": expires_ts,
                            "client_order_id": coid,
                        }
                        adopt_fn = getattr(runner.broker, "adopt_pending", None)
                        if callable(adopt_fn):
                            adopt_fn(
                                side=side,
                                qty=qty,
                                order_id=str(oid),
                                order_type=otype,
                                sl=(float(sl) if sl is not None else None),
                                tp=(float(tp) if tp is not None else None),
                                entry_ref=entry_ref,
                                limit_price=limit_price,
                                expires_ts=expires_ts,
                                placed_ts=placed_ts,
                                client_order_id=coid,
                            )
                        if runner._blocked_reason == "pending":
                            runner._blocked_reason = ""
                        runner._log(
                            "adopted_submitted_pending", level="warn",
                            execution_ref=ref, order_id=str(oid), order_status=st_str,
                            order_type=otype, qty=qty, limit_price=limit_price, expires_ts=expires_ts,
                        )
                        return True
        return False

    sub_side = str(sub.get("side") or "").upper()
    if sub_side and str(pos.side or "").upper() != sub_side:
        runner._log(
            "adopt_submitted_side_mismatch", level="error", execution_ref=ref,
            expected_side=sub_side, actual_side=pos.side, qty=float(pos.qty),
        )
        return False

    eff_oid = sub.get("order_id")
    resolver_fill = getattr(runner.broker, "resolve_submitted_order", None)
    if callable(resolver_fill):
        try:
            ostatus, ord_info = resolver_fill(runner.symbol, make_client_order_id(ref))
            if ostatus == "found" and isinstance(ord_info, dict):
                if ord_info.get("orderId") is not None:
                    eff_oid = str(ord_info["orderId"])
                ord_st = str(ord_info.get("status") or "").upper()
                if ord_st in ("PARTIALLY_FILLED", "NEW") and eff_oid and str(eff_oid).isdigit():
                    canceler = getattr(runner.broker, "cancel_entry_order", None)
                    if callable(canceler) and canceler(runner.symbol, str(eff_oid)):
                        refreshed = runner.broker.get_position(runner.symbol)
                        if refreshed is not None:
                            pos = refreshed
        except Exception:  # noqa: BLE001
            pass

    ts = runner._infer_fill_ts(
        pos.side,
        order_id=eff_oid,
        since_ts=int(sub.get("ts") or 0),
    )
    price = float(pos.entry_price or sub.get("limit_price") or sub.get("entry_ref") or 0.0)
    runner.ledger.record_filled(ref, ts=ts, price=price, qty=float(pos.qty), order_id=eff_oid)
    runner._open = {"execution_ref": ref, "intent": None, "needs_protect": True}
    runner._pending = None
    if runner._blocked_reason == "pending":
        runner._blocked_reason = ""
    tracker = getattr(runner.broker, "track_existing", None)
    if tracker is not None:
        try:
            pos_for_track = pos if float(pos.entry_price or 0.0) > 0 else (_replace(pos, entry_price=price) if price > 0 else pos)
            tk_kwargs = {"sl": sub.get("stop_loss"), "tp": sub.get("take_profit")}
            if _accepts_kwarg(tracker, "entry_order_id"):
                tk_kwargs["entry_order_id"] = eff_oid
            tracker(pos_for_track, ts, **tk_kwargs)
        except Exception:  # noqa: BLE001
            pass
    runner._log(
        "adopted_submitted_fill", level="warn", execution_ref=ref,
        qty=pos.qty, price=price, reason="broker_position_under_submitted_ledger_owner",
    )
    runner._protect_open(ref, None, ts)
    notify_fill = getattr(runner, "_notify_fill", None)
    if callable(notify_fill):
        notify_fill(
            ref, None,
            price=price, qty=float(pos.qty),
            fill_ts=ts, protected_ok=not bool((runner._open or {}).get("needs_protect")),
        )
    return True
