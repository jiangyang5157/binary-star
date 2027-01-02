"""Real Live 15s fast-heartbeat One-Shot Partial TP + Breakeven + Runner OCO manager.

Extracted from ExecutionRunner to isolate the multi-step exchange state machine:
  Step A: Mark unconfirmed protection in ledger & cancel existing OCO.
  Step B: Re-verify position still exists & matches expected side; re-evaluate plan.
  Step C: Execute partial market close (when split is feasible above min_order_qty).
  Step D: Re-fetch remaining position (with retry, never treating API errors as flat).
  Step E: Protect remaining position with BE SL + runner TP OCO (fallback to orig_sl,
          then emergency market close so the position is NEVER left naked).
  Step F: Persist one-shot state to ledger + broker tracker strictly once.
"""
from __future__ import annotations

from dataclasses import replace as _replace
import time
from typing import Any, Optional

from src.execution.binance_broker import AmbiguousOrderError, make_client_order_id
from src.execution.brokers import Broker
from src.execution.protocols import OneShotRunnerHost, accepts_kwarg as _accepts_kwarg


def _extract_order_fill_price(order: Any, broker: Any) -> float:
    """Extract weighted fill price from an exchange order response, normalized to canonical quote."""
    if not isinstance(order, dict):
        return 0.0
    try:
        ex_q = float(order.get("executedQty") or 0.0)
        cum_q = float(order.get("cummulativeQuoteQty") or 0.0)
        raw_px = (cum_q / ex_q) if (ex_q > 0 and cum_q > 0) else float(order.get("price") or 0.0)
    except (TypeError, ValueError, ZeroDivisionError):
        return 0.0
    if raw_px <= 0:
        return 0.0
    norm = getattr(broker, "normalize_exec_price", None)
    if callable(norm):
        try:
            return float(norm(raw_px))
        except Exception:  # noqa: BLE001
            return raw_px
    return raw_px


def manage_open_one_shot(runner: OneShotRunnerHost, bar: Any) -> None:
    """Execute one tick of the One-Shot partial TP + BE state machine for ``runner``."""
    eval_fn = getattr(runner.exit_policy, "evaluate_one_shot", None)
    if not callable(eval_fn) or not runner._open:
        return
    ref = str(runner._open.get("execution_ref") or "")
    if not ref:
        return
    st = runner.ledger.open_state() or {}
    if st.get("execution_ref") != ref:
        return
    if st.get("partial_exit") is not None:
        runner._open["partial_done"] = True
        return
    sub = st.get("submitted") or {}
    filled = st.get("filled") or {}
    orig_entry = float(filled.get("price") or sub.get("limit_price") or sub.get("entry_ref") or 0.0)
    orig_sl = float(sub.get("stop_loss") or 0.0)
    orig_tp = float(sub.get("take_profit") or 0.0)
    if orig_entry <= 0 or orig_sl <= 0 or orig_tp <= 0:
        return

    mark_fn = getattr(runner.broker, "mark_price", None)
    if not callable(mark_fn):
        return
    try:
        current_price = float(mark_fn() or 0.0)
    except Exception:  # noqa: BLE001 - retry next 15s tick
        return
    if current_price <= 0:
        return

    try:
        pos = runner.broker.get_position(runner.symbol)
    except Exception:  # noqa: BLE001
        return
    if pos is None:
        return

    plan = eval_fn(
        pos,
        current_price,
        orig_entry=orig_entry,
        orig_sl=orig_sl,
        orig_tp=orig_tp,
        precision_qty=runner.executor_cfg.precision_qty,
        min_order_qty=runner.executor_cfg.min_order_qty,
        already_triggered=False,
    )
    if plan is None:
        return

    now_ms = int(runner._bar_ts(bar) or time.time() * 1000)
    orig_side = str(pos.side or "").upper()

    # P0-2: Immediately BEFORE cancelling the existing OCO, mark protection as unconfirmed
    # in both ledger and in-memory state so ANY subsequent failure/crash forces _protect_open()
    # on the next tick (or after restart) instead of leaving a naked position.
    runner.ledger.record_protected(ref, ts=now_ms, ok=False, stop_loss=orig_sl, take_profit=orig_tp)
    runner._open["needs_protect"] = True

    # Step A: Cancel existing OCO to free locked balance; abort cleanly if cancel fails.
    try:
        cancelled = bool(runner.broker.cancel_all_symbol_orders(runner.symbol))
    except Exception as exc:  # noqa: BLE001
        runner._log("one_shot_cancel_failed", level="warn", execution_ref=ref, detail=str(exc)[:160])
        return
    if not cancelled:
        runner._log("one_shot_cancel_failed", level="warn", execution_ref=ref)
        return

    # Step B: Re-verify position still exists (cancel race: old OCO may have just filled!).
    try:
        pos = runner.broker.get_position(runner.symbol)
    except Exception as exc:  # noqa: BLE001
        runner._log("one_shot_pos_check_failed", level="warn", execution_ref=ref, detail=str(exc)[:160])
        return
    if pos is None:
        runner._open["needs_protect"] = False
        runner._log("one_shot_already_closed", execution_ref=ref)
        return

    # P1-3: Verify side still matches and re-evaluate plan against Step B's fresh qty
    # so a cancel-race partial fill on the old OCO can NEVER over-close and flip position side.
    if str(pos.side or "").upper() != orig_side:
        runner._open["needs_protect"] = False
        setattr(runner, "_blocked_reason", "side_mismatch")
        runner._log("one_shot_side_mismatch", level="error", execution_ref=ref,
                    expected_side=orig_side, actual_side=pos.side, qty=float(pos.qty))
        return
    plan = eval_fn(
        pos,
        current_price,
        orig_entry=orig_entry,
        orig_sl=orig_sl,
        orig_tp=orig_tp,
        precision_qty=runner.executor_cfg.precision_qty,
        min_order_qty=runner.executor_cfg.min_order_qty,
        already_triggered=False,
    )
    if plan is None:
        # Same-side position still open after Step A cancel: re-protect immediately (zero 15s naked gap).
        runner._log("one_shot_plan_invalidated", level="warn", execution_ref=ref,
                    qty=float(pos.qty), current_price=current_price)
        runner._protect_open(ref, runner._open.get("intent"), now_ms)
        return

    exit_side = "SELL" if pos.side == "LONG" else "BUY"
    split_executed = False
    partial_filled_qty = 0.0
    partial_order_id: Optional[str] = None
    partial_exec_price = current_price
    step_c_ambiguous = False
    partial_cid: Optional[str] = None

    # Step C: Execute partial market close (if split is feasible above min_order_qty / min_notional)
    if plan.can_split and plan.partial_qty > 0:
        partial_fn = getattr(runner.broker, "place_partial_close_order", None)
        if callable(partial_fn):
            partial_cid = make_client_order_id(ref + "_ptp")
            filled_q = None
            resolved_order: Optional[dict] = None
            # Idempotency guard: if a prior tick/crash already executed _ptp on the exchange, adopt it
            # instead of submitting a second 70% market close.
            resolver_pre = getattr(runner.broker, "resolve_submitted_order", None)
            if callable(resolver_pre) and partial_cid:
                try:
                    pre_st, pre_ord = resolver_pre(runner.symbol, partial_cid)
                    if pre_st == "found" and isinstance(pre_ord, dict) and float(pre_ord.get("executedQty") or 0.0) > 0:
                        filled_q = float(pre_ord["executedQty"])
                        resolved_order = pre_ord
                        if pre_ord.get("orderId") is not None:
                            partial_order_id = str(pre_ord["orderId"])
                        runner._log("one_shot_partial_adopted", level="warn", execution_ref=ref,
                                    client_order_id=partial_cid, qty=filled_q)
                except Exception:  # noqa: BLE001
                    pass
            if filled_q is None:
                try:
                    if _accepts_kwarg(partial_fn, "client_order_id"):
                        filled_q = partial_fn(runner.symbol, exit_side, plan.partial_qty, client_order_id=partial_cid)
                    else:
                        filled_q = partial_fn(runner.symbol, exit_side, plan.partial_qty)
                except AmbiguousOrderError as exc:
                    step_c_ambiguous = True
                    runner._log("one_shot_partial_ambiguous", level="warn", execution_ref=ref,
                                client_order_id=partial_cid, detail=str(exc)[:160])
                    resolver = getattr(runner.broker, "resolve_submitted_order", None)
                    if callable(resolver) and partial_cid:
                        try:
                            ostatus, order = resolver(runner.symbol, partial_cid)
                            if ostatus == "found" and isinstance(order, dict):
                                ex_q = float(order.get("executedQty") or 0.0)
                                if ex_q > 0:
                                    filled_q = ex_q
                                    resolved_order = order
                                    if order.get("orderId") is not None:
                                        partial_order_id = str(order.get("orderId"))
                        except Exception:  # noqa: BLE001
                            filled_q = None
                except Exception as exc:  # noqa: BLE001
                    filled_q = None
                    runner._log("one_shot_partial_failed", level="warn", execution_ref=ref, detail=str(exc)[:160])
            if filled_q is not None and float(filled_q) > 0:
                split_executed = True
                partial_filled_qty = float(filled_q)
                if partial_order_id is None:
                    raw_poid = getattr(runner.broker, "last_partial_order_id", None)
                    if raw_poid is None:
                        raw_poid = getattr(runner.broker, "_last_partial_order_id", None)
                    if raw_poid is not None:
                        partial_order_id = str(raw_poid)
                order_resp = resolved_order if isinstance(resolved_order, dict) else getattr(
                    getattr(runner.broker, "client", None), "_last_order_response", None
                )
                if isinstance(order_resp, dict):
                    resp_coid = order_resp.get("clientOrderId")
                    resp_side = order_resp.get("side")
                    coid_ok = (not partial_cid) or (not resp_coid) or (str(resp_coid) == str(partial_cid)[:36])
                    side_ok = (not resp_side) or (str(resp_side).upper() == str(exit_side).upper())
                    if coid_ok and side_ok:
                        actual_px = _extract_order_fill_price(order_resp, runner.broker)
                        if actual_px > 0:
                            partial_exec_price = actual_px
            else:
                runner._log("one_shot_partial_fallback_be", level="warn", execution_ref=ref,
                            requested_qty=plan.partial_qty)

    # Step D: Re-fetch actual remaining live position after partial close.
    # P0-1: NEVER treat a get_position() exception as pos_rem = None ("entire position closed").
    # P0-2: After a confirmed partial fill, Binance cross-margin balance can lag sub-second and
    # still return the pre-partial qty; wait/retry until qty drops, and HARD-CLAMP the final qty
    # to `pos.qty - partial_filled_qty` so the runner OCO can NEVER over-size and flip the position!
    min_q_d = float(getattr(runner.executor_cfg, "min_order_qty", 0.0) or 0.0)
    expected_rem = max(0.0, float(pos.qty) - float(partial_filled_qty)) if split_executed else float(pos.qty)
    qty_tol = max(1e-8, float(pos.qty) * 1e-4)
    pos_rem = None
    pos_rem_err: Optional[Exception] = None
    err_attempts = 0
    stale_waits = 0
    while True:
        try:
            pos_rem = runner.broker.get_position(runner.symbol)
            pos_rem_err = None
            if (
                split_executed
                and pos_rem is not None
                and str(pos_rem.side).upper() == str(pos.side).upper()
                and float(pos_rem.qty) > expected_rem + qty_tol
                and stale_waits < 4
            ):
                # Exchange balance hasn't reflected the partial fill yet; wait and retry.
                stale_waits += 1
                time.sleep(0.4)
                continue
            break
        except Exception as exc:  # noqa: BLE001
            pos_rem_err = exc
            err_attempts += 1
            if err_attempts >= 3:
                break
            time.sleep(0.3)

    if pos_rem_err is not None:
        runner._log("one_shot_rem_pos_error", level="error", execution_ref=ref,
                    detail=str(pos_rem_err)[:160], split_executed=split_executed)
        runner._open["needs_protect"] = True
        runner.ledger.record_protected(
            ref, ts=now_ms, ok=False,
            stop_loss=float(plan.new_sl), take_profit=float(plan.new_tp),
        )
        if split_executed:
            est_rem = max(0.0, float(pos.qty) - float(partial_filled_qty))
            runner.ledger.record_partial_exit(
                ref, ts=now_ms, price=partial_exec_price,
                partial_qty=partial_filled_qty, remaining_qty=est_rem,
                new_sl=float(plan.new_sl), new_tp=float(plan.new_tp),
                split_executed=True, mode=runner.mode,
                order_id=partial_order_id,
            )
            _mark_broker_partial(
                runner.broker, sl=float(plan.new_sl), tp=float(plan.new_tp),
                partial_ts=now_ms, remaining_qty=est_rem, partial_order_id=partial_order_id,
            )
            runner._open["partial_done"] = True
        return

    if split_executed and pos_rem is not None:
        if str(pos_rem.side).upper() != str(pos.side).upper():
            # Side already flipped unexpectedly; NEVER place an exit OCO for the wrong side.
            runner._log(
                "one_shot_rem_side_flipped", level="error", execution_ref=ref,
                orig_side=pos.side, rem_side=pos_rem.side, rem_qty=float(pos_rem.qty),
                partial_qty=partial_filled_qty,
            )
            pos_rem = None
        elif float(pos_rem.qty) > expected_rem + qty_tol:
            runner._log(
                "one_shot_rem_qty_clamped", level="warn", execution_ref=ref,
                fetched_qty=float(pos_rem.qty), expected_rem=expected_rem,
                orig_qty=float(pos.qty), partial_qty=partial_filled_qty,
            )
            if expected_rem <= 1e-12 or (min_q_d > 0 and expected_rem < min_q_d):
                pos_rem = None
            else:
                pos_rem = _replace(pos_rem, qty=expected_rem)

    # If Step C was AmbiguousOrderError and Step D shows qty dropped >= min_order_qty,
    # re-query resolve_submitted_order once (or infer split_executed from the qty drop).
    if step_c_ambiguous and not split_executed:
        rem_q_now = float(pos_rem.qty) if pos_rem is not None else 0.0
        dropped_qty = float(pos.qty) - rem_q_now
        min_q = float(getattr(runner.executor_cfg, "min_order_qty", 0.0) or 0.0)
        if dropped_qty > 1e-12 and (min_q <= 0 or dropped_qty >= min_q):
            re_found = False
            resolver = getattr(runner.broker, "resolve_submitted_order", None)
            if callable(resolver) and partial_cid:
                try:
                    ostatus, order = resolver(runner.symbol, partial_cid)
                    if ostatus == "found" and isinstance(order, dict):
                        ex_q = float(order.get("executedQty") or 0.0)
                        if ex_q > 0:
                            split_executed = True
                            partial_filled_qty = ex_q
                            if order.get("orderId") is not None:
                                partial_order_id = str(order.get("orderId"))
                            actual_px = _extract_order_fill_price(order, runner.broker)
                            if actual_px > 0:
                                partial_exec_price = actual_px
                            re_found = True
                except Exception:  # noqa: BLE001
                    re_found = False
            if not re_found:
                split_executed = True
                partial_filled_qty = dropped_qty
                runner._log(
                    "one_shot_partial_inferred_from_qty", level="warn",
                    execution_ref=ref, dropped_qty=dropped_qty,
                    prev_qty=float(pos.qty), rem_qty=rem_q_now,
                )

    if pos_rem is None:
        # Entire position confirmed closed (or dust below tolerance): record partial_exit & clear needs_protect.
        runner._open["needs_protect"] = False
        runner.ledger.record_partial_exit(
            ref, ts=now_ms, price=partial_exec_price,
            partial_qty=partial_filled_qty, remaining_qty=0.0,
            new_sl=plan.new_sl, new_tp=plan.new_tp,
            split_executed=split_executed, mode=runner.mode,
            order_id=partial_order_id,
        )
        if split_executed:
            _mark_broker_partial(
                runner.broker, sl=float(plan.new_sl), tp=float(plan.new_tp),
                partial_ts=now_ms, remaining_qty=None, partial_order_id=partial_order_id,
            )
        runner._open["partial_done"] = True
        runner._log("one_shot_partial_closed_all", execution_ref=ref,
                    price=partial_exec_price, partial_qty=partial_filled_qty)
        return

    # Step E: Protect remaining position with new BE SL + runner TP OCO (zero naked path!).
    pos_new = _replace(pos_rem, stop_loss=float(plan.new_sl), take_profit=float(plan.new_tp))
    ok_oco = bool(runner.exit_policy.protect(runner.broker, pos_new))
    eff_sl, eff_tp = float(plan.new_sl), float(plan.new_tp)
    em = False
    if not ok_oco:
        # Fallback 1a: price may have wicked below new_sl during the 0.3s gap -> restore orig_sl + new_tp
        pos_fallback = _replace(pos_rem, stop_loss=orig_sl, take_profit=float(plan.new_tp))
        ok_oco = bool(runner.exit_policy.protect(runner.broker, pos_fallback))
        if ok_oco:
            eff_sl = orig_sl
            runner._log("one_shot_oco_fallback_orig_sl", level="warn", execution_ref=ref,
                        stop_loss=orig_sl, take_profit=eff_tp)
        else:
            # Fallback 1b: new_tp may violate PERCENT_PRICE_BY_SIDE -> restore orig_sl + orig_tp
            if float(orig_tp) != float(plan.new_tp):
                pos_fb2 = _replace(pos_rem, stop_loss=orig_sl, take_profit=orig_tp)
                ok_oco = bool(runner.exit_policy.protect(runner.broker, pos_fb2))
                if ok_oco:
                    eff_sl, eff_tp = orig_sl, orig_tp
                    runner._log("one_shot_oco_fallback_orig_bracket", level="warn", execution_ref=ref,
                                stop_loss=orig_sl, take_profit=orig_tp)
        if not ok_oco:
            # Fallback 2: emergency market close so remaining position is NEVER left naked!
            try:
                runner.broker.cancel_all_symbol_orders(runner.symbol)
            except Exception:  # noqa: BLE001
                pass
            try:
                em = bool(runner.broker.execute_market_close(runner.symbol))
            except Exception:  # noqa: BLE001
                em = False
            runner.last_error = "one_shot_protect_failed_emergency_close" if em else "one_shot_protect_failed"
            runner._log("one_shot_protect_failed", level="error", execution_ref=ref, emergency_close=em)

    # P0-2: Clear needs_protect ONLY when Step E confirms OCO placement or emergency close succeeded.
    runner._open["needs_protect"] = bool(not ok_oco and not em)

    # Step F: Persist one-shot state to ledger + broker tracker (strictly once!)
    runner.ledger.record_partial_exit(
        ref, ts=now_ms, price=partial_exec_price,
        partial_qty=partial_filled_qty, remaining_qty=float(pos_rem.qty),
        new_sl=eff_sl, new_tp=eff_tp,
        split_executed=split_executed, mode=runner.mode,
        order_id=partial_order_id,
    )
    runner.ledger.record_protected(ref, ts=now_ms, ok=bool(ok_oco), stop_loss=eff_sl, take_profit=eff_tp)
    _mark_broker_partial(
        runner.broker, sl=eff_sl, tp=eff_tp,
        partial_ts=now_ms, remaining_qty=float(pos_rem.qty), partial_order_id=partial_order_id,
    )
    runner._open["partial_done"] = True
    runner._log(
        "one_shot_partial_be",
        execution_ref=ref,
        trigger_price=plan.trigger_price,
        current_price=current_price,
        exec_price=partial_exec_price,
        split_executed=split_executed,
        partial_qty=partial_filled_qty,
        remaining_qty=float(pos_rem.qty),
        new_sl=eff_sl,
        new_tp=eff_tp,
        oco_ok=ok_oco,
    )
    notify_fn = getattr(runner, "_notify_one_shot", None)
    if callable(notify_fn):
        notify_fn(
            ref,
            exec_price=partial_exec_price,
            partial_qty=partial_filled_qty,
            remaining_qty=float(pos_rem.qty),
            new_sl=eff_sl,
            new_tp=eff_tp,
            split_executed=split_executed,
            oco_ok=bool(ok_oco),
            ts=now_ms,
        )


def _mark_broker_partial(
    broker: Broker,
    *,
    sl: float,
    tp: float,
    partial_ts: int,
    remaining_qty: Optional[float],
    partial_order_id: Optional[str],
) -> None:
    marker = getattr(broker, "mark_partial_exit", None)
    if not callable(marker):
        return
    mk_kwargs: dict[str, Any] = {
        "sl": sl,
        "tp": tp,
        "partial_ts": partial_ts,
        "remaining_qty": remaining_qty,
    }
    if _accepts_kwarg(marker, "partial_order_id"):
        mk_kwargs["partial_order_id"] = partial_order_id
    marker(**mk_kwargs)
