"""Exchange trade matching and exit-reason classification helpers.

Extracted from `binance_broker.py` so entry/exit trade selection and TP/SL/BE/manual
exit classification are pure, deterministic, and independently testable without a
live Binance client.
"""
from __future__ import annotations

from typing import Callable, Optional

from src.execution.timestamps import normalize_ts_ms


def exit_side_for(side: str) -> str:
    return "SELL" if str(side or "").upper() == "LONG" else "BUY"


def classify_exit_reason(
    rows: list,
    *,
    side: str,
    entry: float,
    sl: Optional[float],
    tp: Optional[float],
    exit_price: float,
    round_exit_price_fn: Callable[[Optional[float], str], Optional[float]],
    partial_done: bool = False,
    partial_order_id: Optional[str] = None,
) -> str:
    """Classify closing exit reason (``tp`` | ``be`` | ``sl`` | ``manual``) from exchange trades."""
    if sl is None or tp is None:
        return "manual"
    side_u = str(side or "").upper()
    exit_side = exit_side_for(side_u)
    eff_sl = round_exit_price_fn(float(sl), exit_side)
    eff_tp = round_exit_price_fn(float(tp), exit_side)
    if eff_sl is None or eff_tp is None:
        return "manual"

    reason_px = float(exit_price)
    if partial_done and rows:
        # Exclude explicit partial-TP orderId when known so the 70% partial fill never
        # skews classification of the remaining 30% leg (even when both occur within 2s).
        candidates = rows
        if partial_order_id is not None and str(partial_order_id):
            poid = str(partial_order_id)
            non_partial = [
                r for r in rows
                if r.get("orderId") is None or str(r.get("orderId")) != poid
            ]
            if non_partial:
                candidates = non_partial
        max_row_ts = max(normalize_ts_ms(r.get("time") or r.get("updateTime") or 0) for r in candidates)
        tail_rows = [
            r for r in candidates
            if normalize_ts_ms(r.get("time") or r.get("updateTime") or 0) >= max_row_ts - 2000
        ]
        if tail_rows:
            tq = sum(float(r.get("qty") or r.get("executedQty") or 0) for r in tail_rows)
            tp_sum = sum(
                float(r.get("price") or 0) * float(r.get("qty") or r.get("executedQty") or 0)
                for r in tail_rows
            )
            if tq > 0:
                reason_px = tp_sum / tq

    # Only label SL exit as "be" when SL is actually at/better than entry.
    entry_f = float(entry or 0.0)
    is_be_sl = False
    if partial_done and entry_f > 0:
        is_be_sl = (eff_sl >= entry_f) if side_u == "LONG" else (eff_sl <= entry_f)
    sl_label = "be" if is_be_sl else "sl"

    # Prefer authoritative Binance order type when attached to closing trade rows.
    if rows:
        tail_for_type = rows
        if partial_done and partial_order_id is not None and str(partial_order_id):
            poid = str(partial_order_id)
            non_partial = [r for r in rows if r.get("orderId") is None or str(r.get("orderId")) != poid]
            if non_partial:
                tail_for_type = non_partial
        types = {
            str(r.get("orderType") or r.get("type") or "").strip().upper()
            for r in tail_for_type
            if r.get("orderType") or r.get("type")
        }
        if types:
            if types & {"STOP_LOSS", "STOP_LOSS_LIMIT", "STOP_MARKET"}:
                return sl_label
            if types == {"LIMIT_MAKER"}:
                return "tp"

    if side_u == "LONG":
        return sl_label if reason_px <= eff_sl else ("tp" if reason_px >= eff_tp else "manual")
    return sl_label if reason_px >= eff_sl else ("tp" if reason_px <= eff_tp else "manual")


def match_entry_trades(
    trades: list,
    *,
    side: str,
    order_id: Optional[str] = None,
    since_ts: int = 0,
    until_ts: Optional[int] = None,
    target_qty: Optional[float] = None,
    clock_skew_ms: int = 5_000,
) -> list:
    """Find opening-side trades belonging to an execution."""
    want_buyer = str(side).upper() == "LONG"
    by_oid = []
    if order_id:
        oid_s = str(order_id)
        for t in trades:
            if t.get("orderId") is not None and str(t.get("orderId")) == oid_s:
                by_oid.append(t)
    if by_oid:
        return by_oid

    since_norm = normalize_ts_ms(since_ts)
    until_norm = normalize_ts_ms(until_ts) if until_ts is not None else None
    candidates = []
    for t in trades:
        try:
            is_buyer = bool(t.get("isBuyer", False))
            if is_buyer != want_buyer:
                continue
            ts = normalize_ts_ms(t.get("time") or t.get("updateTime") or 0)
            if since_norm > 0 and ts < since_norm - clock_skew_ms:
                continue
            if until_norm is not None and until_norm > 0 and ts > until_norm:
                continue
            candidates.append(t)
        except Exception:  # noqa: BLE001
            continue
    if not candidates or target_qty is None or target_qty <= 0:
        return candidates
    candidates.sort(key=lambda r: (normalize_ts_ms(r.get("time") or r.get("updateTime") or 0), int(r.get("id") or 0)), reverse=True)
    picked = []
    acc = 0.0
    for r in candidates:
        q = float(r.get("qty") or r.get("executedQty") or 0.0)
        if q <= 0:
            continue
        picked.append(r)
        acc += q
        if acc + 1e-9 >= target_qty:
            break
    return picked


def select_closing_trades(
    trades: list,
    *,
    side: str,
    since: int,
    entry_last_trade_id: int = 0,
    clock_skew_ms: int = 5_000,
) -> list:
    """Select closing-side trades after entry, tolerating trade-ID order and clock skew."""
    closing = exit_side_for(side)
    want_buyer = (closing == "BUY")
    since_norm = normalize_ts_ms(since)
    strict_rows = []
    skew_rows = []
    for t in trades:
        try:
            is_buyer = bool(t.get("isBuyer", False))
            if is_buyer != want_buyer:
                continue
            ts = normalize_ts_ms(t.get("time") or t.get("updateTime") or 0)
            tid = int(t.get("id") or 0)
            if entry_last_trade_id > 0 and tid > 0:
                if tid > entry_last_trade_id:
                    strict_rows.append(t)
                continue
            if ts and ts >= since_norm:
                strict_rows.append(t)
            elif ts and since_norm >= clock_skew_ms and (since_norm - clock_skew_ms) <= ts < since_norm:
                skew_rows.append(t)
        except Exception:  # noqa: BLE001
            continue
    return strict_rows if strict_rows else skew_rows
