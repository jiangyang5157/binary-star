"""Stateless forward micro-bar simulator shared by counterfactual audits and offline eval.

Supports:
- Market (next bar open) and Limit (intrabar touch within pending_timeout_min) entries.
- Conservative SL-first intrabar conflict resolution + gap-through stop fills + fee/slippage.
- Optional One-Shot ExitPolicy v2 (partial TP @ +trigger_r + breakeven SL + runner TP floor).
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from typing import Any, Dict, List, Optional


def simulate_selected(
    symbol: str,
    ts: int,
    selected: dict,
    bars: List[dict],
    cost: dict,
    *,
    timeout_macro_bars: Optional[int] = None,
    macro_minutes: Optional[int] = None,
    one_shot_cfg: Optional[Any] = None,
    cancel_pending_on_tp_hit: Optional[bool] = None,
) -> dict:
    """Simulate a selected order's forward outcome on closed micro bars (stateless).

    Returns {"status": "hold"|"pending"|"open"|"resolved"|"bad_order", ...}.
    - pending: no next micro bar yet, or limit did not fill before pending_timeout_min.
    - open: filled, has not reached SL/TP or deadline yet.
    - resolved: closed by tp / be / sl / timeout.
    """
    if not selected:
        return {"status": "hold"}
    oi = selected.get("order_intent") or {}
    order_type = str(oi.get("order_type") or "market").lower()
    if order_type not in ("market", "limit"):
        return {"status": "bad_order", "reason": "unsupported_order_type"}
    side = str(selected.get("side") or "").lower()
    if side not in ("long", "short"):
        return {"status": "bad_order", "reason": "bad_side"}
    try:
        sl = float(oi["stop_loss"])
        tp = float(oi["take_profit"])
    except Exception:  # noqa: BLE001
        return {"status": "bad_order", "reason": "missing_sl_tp"}
    if not bars:
        return {"status": "pending", "reason": "no_bars"}
    times = [int(b["open_time"]) for b in bars]
    start_i = bisect_left(times, int(ts))
    init_fill_i = bisect_right(times, int(ts))
    if init_fill_i >= len(bars):
        return {"status": "pending", "reason": "no_next_bar"}

    fill_idx: int = init_fill_i
    limit_price = None
    pending_deadline_ms = None
    if order_type == "market":
        entry = float(bars[fill_idx]["open"])
    else:
        try:
            limit_price = float(oi["limit_price"]) if oi.get("limit_price") is not None else float(oi["entry"])
        except Exception:  # noqa: BLE001
            return {"status": "bad_order", "reason": "missing_limit_price"}
        pto = int(oi.get("pending_timeout_min") or 0)
        if pto <= 0:
            return {"status": "bad_order", "reason": "missing_pending_timeout"}
        if limit_price <= 0:
            return {"status": "bad_order", "reason": "bad_limit_price"}
        if side == "long" and not (sl < limit_price < tp):
            return {"status": "bad_order", "reason": "bad_limit_relative_to_sl_tp"}
        if side == "short" and not (tp < limit_price < sl):
            return {"status": "bad_order", "reason": "bad_limit_relative_to_sl_tp"}
        if cancel_pending_on_tp_hit is None:
            from src.execution.exit_policies import load_cancel_pending_on_tp_hit
            cancel_on_tp = load_cancel_pending_on_tp_hit()
        else:
            cancel_on_tp = bool(cancel_pending_on_tp_hit)
        # Only arm TP invalidation when decision-bar price is not already past TP
        # (prevents deep-pullback bounce orders with tp < ref_close from self-cancelling).
        if cancel_on_tp and start_i < len(bars):
            ref_close = float(bars[start_i]["close"])
            if (side == "long" and ref_close >= tp) or (side == "short" and ref_close <= tp):
                cancel_on_tp = False
        pending_deadline_ms = int(ts) + pto * 60_000
        found_fill_i: Optional[int] = None
        tp_invalidated_at: Optional[int] = None
        for j in range(bisect_right(times, int(ts)), len(bars)):
            b = bars[j]
            if int(b["open_time"]) > pending_deadline_ms:
                break
            if side == "long":
                if float(b["low"]) <= limit_price:
                    found_fill_i = j
                    break
                if cancel_on_tp and float(b["high"]) >= tp:
                    tp_invalidated_at = int(b["open_time"])
                    break
            else:
                if float(b["high"]) >= limit_price:
                    found_fill_i = j
                    break
                if cancel_on_tp and float(b["low"]) <= tp:
                    tp_invalidated_at = int(b["open_time"])
                    break
        if found_fill_i is None:
            last_bar_ts = int(bars[-1]["open_time"])
            if tp_invalidated_at is not None:
                return {
                    "status": "pending",
                    "reason": "pending_tp_invalidated",
                    "expired": True,
                    "order_type": "limit",
                    "limit_price": limit_price,
                    "pending_timeout_min": pto,
                    "pending_deadline_ms": pending_deadline_ms,
                    "invalidated_ts": tp_invalidated_at,
                    "forward_end_ms": last_bar_ts,
                }
            return {
                "status": "pending",
                "reason": "pending_timeout",
                "expired": bool(last_bar_ts >= pending_deadline_ms),
                "order_type": "limit",
                "limit_price": limit_price,
                "pending_timeout_min": pto,
                "pending_deadline_ms": pending_deadline_ms,
                "forward_end_ms": last_bar_ts,
            }
        fill_idx = found_fill_i
        entry = limit_price

    slip = float(cost["sl_slippage_buffer"])
    fee_rate = float(cost["taker_fee_rate"])
    entry_fee_rate = (
        float(cost["maker_fee_rate"])
        if (order_type == "limit" and cost.get("maker_fee_rate") is not None)
        else fee_rate
    )
    orig_sl = sl
    orig_tp = tp
    base_risk = abs(entry - orig_sl)
    risk_unit = base_risk + slip
    deadline_ms = None
    if timeout_macro_bars is not None and macro_minutes is not None:
        if int(timeout_macro_bars) <= 0 or int(macro_minutes) <= 0:
            return {"status": "bad_order", "reason": "bad_timeout_config"}
        deadline_ms = int(ts) + int(timeout_macro_bars) * int(macro_minutes) * 60_000
    if risk_unit <= 0 or base_risk <= 0:
        return {"status": "bad_order", "reason": "nonpositive_risk_unit"}

    # Optional One-Shot ExitPolicy v2 configuration
    os_enabled = bool(one_shot_cfg is not None and getattr(one_shot_cfg, "enabled", False))
    os_trigger_r = float(getattr(one_shot_cfg, "trigger_r", 1.0)) if os_enabled else 0.0
    os_partial_frac = min(0.95, max(0.0, float(getattr(one_shot_cfg, "partial_frac", 0.70)))) if os_enabled else 0.0
    os_be_offset_r = float(getattr(one_shot_cfg, "be_offset_r", 0.15)) if os_enabled else 0.0
    os_min_runner_tp_r = float(getattr(one_shot_cfg, "min_runner_tp_r", 2.0)) if os_enabled else 0.0
    os_trigger_price = (
        (entry + os_trigger_r * base_risk) if side == "long" else (entry - os_trigger_r * base_risk)
    ) if os_enabled else None

    cur_sl = orig_sl
    cur_tp = orig_tp
    partial_done = False
    partial_info: Optional[Dict[str, Any]] = None
    exit_price = None
    exit_reason: Optional[str] = None
    closed_i: Optional[int] = None
    gap_stop = False
    mfe_r = 0.0
    mae_r = 0.0
    time_to_mfe_bars = 0
    time_to_mae_bars = 0

    for j in range(fill_idx, len(bars)):
        b = bars[j]
        op = float(b["open"])
        hi = float(b["high"])
        lo = float(b["low"])
        cl = float(b.get("close", op))
        b_ts = int(b["open_time"])
        bar_idx = j - fill_idx + 1

        # Timeout after deadline: exit at first micro bar open with open_time > deadline (no lookahead)
        if deadline_ms is not None and b_ts > deadline_ms:
            exit_price = op
            exit_reason = "timeout"
            closed_i = j
            break

        # Track MFE/MAE in R across active position bars
        fav_r = ((hi - entry) / risk_unit) if side == "long" else ((entry - lo) / risk_unit)
        adv_r = ((lo - entry) / risk_unit) if side == "long" else ((entry - hi) / risk_unit)
        if fav_r > mfe_r:
            mfe_r = fav_r
            time_to_mfe_bars = bar_idx
        if adv_r < mae_r:
            mae_r = adv_r
            time_to_mae_bars = bar_idx

        # 1) Conservative SL-first check against active SL
        if side == "long":
            gap_stop = op <= cur_sl
            hit_sl = gap_stop or lo <= cur_sl
        else:
            gap_stop = op >= cur_sl
            hit_sl = gap_stop or hi >= cur_sl
        if hit_sl:
            if side == "long":
                exit_price = (op - slip) if gap_stop else (cur_sl - slip)
            else:
                exit_price = (op + slip) if gap_stop else (cur_sl + slip)
            exit_reason = "be" if partial_done else "sl"
            closed_i = j
            break

        # 2) One-shot partial TP + breakeven + runner TP upgrade (triggers once)
        # Skip One-Shot when resting orig_tp is already at or closer than trigger_r
        # (e.g. 1h_4h RR=1.3 < trigger_r=1.5), matching PaperBroker & exchange OCO where orig_tp fills 100%.
        tp_before_one_shot = False
        if os_enabled and (not partial_done) and os_trigger_price is not None:
            tp_before_one_shot = (orig_tp <= os_trigger_price) if side == "long" else (orig_tp >= os_trigger_price)
        if os_enabled and (not partial_done) and (not tp_before_one_shot) and os_trigger_price is not None:
            hit_trig = (hi >= os_trigger_price) if side == "long" else (lo <= os_trigger_price)
            if hit_trig:
                partial_done = True
                if side == "long":
                    new_sl = entry + os_be_offset_r * base_risk
                    runner_floor = entry + os_min_runner_tp_r * base_risk
                    new_tp = max(orig_tp, runner_floor)
                else:
                    new_sl = entry - os_be_offset_r * base_risk
                    runner_floor = max(1e-8, entry - os_min_runner_tp_r * base_risk)
                    new_tp = min(orig_tp, runner_floor)
                cur_sl = new_sl
                cur_tp = new_tp
                partial_info = {
                    "ts": b_ts,
                    "price": round(float(os_trigger_price), 8),
                    "partial_frac": os_partial_frac,
                    "new_sl": round(float(new_sl), 8),
                    "new_tp": round(float(new_tp), 8),
                    "trigger_r": os_trigger_r,
                }
                # Check if same bar also reaches the upgraded runner TP or closes back through BE SL
                hit_tp_now = (hi >= cur_tp) if side == "long" else (lo <= cur_tp)
                if hit_tp_now:
                    exit_price = cur_tp
                    exit_reason = "tp"
                    closed_i = j
                    break
                be_rev = (cl <= cur_sl) if side == "long" else (cl >= cur_sl)
                if be_rev:
                    exit_price = (cur_sl - slip) if side == "long" else (cur_sl + slip)
                    exit_reason = "be"
                    closed_i = j
                    break
                continue

        # 3) Active TP check
        hit_tp = (hi >= cur_tp) if side == "long" else (lo <= cur_tp)
        if hit_tp:
            exit_price = cur_tp
            exit_reason = "tp"
            closed_i = j
            break

    if exit_price is None or closed_i is None:
        return {
            "status": "open",
            "entry": entry,
            "fill_ts": int(bars[fill_idx]["open_time"]),
            "fill_wait_bars": fill_idx - start_i,
            "reason": "no_exit_yet",
            "partial_exit": partial_info,
        }
    closed_idx: int = closed_i

    # Blended weighted exit price when one-shot partial TP executed
    if partial_done and partial_info is not None and os_partial_frac > 0:
        part_px = float(partial_info["price"])
        rem_frac = 1.0 - os_partial_frac
        blended_exit = os_partial_frac * part_px + rem_frac * float(exit_price)
        fee = entry_fee_rate * entry + fee_rate * (os_partial_frac * part_px + rem_frac * float(exit_price))
        runner_exit_price = float(exit_price)
        exit_price = blended_exit
        partial_info = {**partial_info, "runner_exit_price": round(runner_exit_price, 8)}
    else:
        fee = entry_fee_rate * entry + fee_rate * float(exit_price)

    gross = (exit_price - entry) if side == "long" else (entry - exit_price)
    net = gross - fee
    pnl_r_val = net / risk_unit
    capture_ratio = round(pnl_r_val / mfe_r, 4) if mfe_r >= 0.05 else None
    entry_raw = oi.get("entry")
    outcome: Dict[str, Any] = {
        "filled": True,
        "entry": entry,
        "exit": exit_price,
        "exit_reason": exit_reason,
        "entry_ref": float(entry_raw) if entry_raw is not None else None,
        "sl": orig_sl,
        "tp": orig_tp,
        "risk_unit": risk_unit,
        "gross": gross,
        "fee": fee,
        "net": net,
        "gross_r": gross / risk_unit,
        "fee_r": fee / risk_unit,
        "pnl_r": pnl_r_val,
        "mfe_r": round(mfe_r, 4),
        "mae_r": round(mae_r, 4),
        "time_to_mfe_bars": time_to_mfe_bars,
        "time_to_mae_bars": time_to_mae_bars,
        "capture_ratio": capture_ratio,
        "hit_1r_before_exit": bool(mfe_r >= 1.0),
        "fill_ts": int(bars[fill_idx]["open_time"]),
        "exit_ts": int(bars[closed_idx]["open_time"]),
        "fill_wait_bars": fill_idx - start_i,
        "bars_held": closed_idx - fill_idx + 1,
        "gap_stop": bool(gap_stop),
        "forward_end_ms": int(bars[closed_idx]["open_time"]),
        "deadline_ms": deadline_ms,
        "timeout_macro_bars": timeout_macro_bars,
        "macro_minutes": macro_minutes,
        "order_type": order_type,
        "limit_price": limit_price,
        "pending_timeout_min": int(oi.get("pending_timeout_min") or 0) if order_type == "limit" else None,
        "pending_deadline_ms": pending_deadline_ms,
        "partial_done": bool(partial_done),
    }
    if partial_info is not None:
        outcome["partial_exit"] = partial_info
    return {"status": "resolved", "outcome": outcome}
