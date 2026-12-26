"""HTTP-safe status snapshot builders for LiveLoop.

Extracted from `live_loop.py` to keep the loop orchestration separate from
ledger-to-UI lifecycle, risk, pending-order, and closed-trade snapshot assembly.
All builders are strictly read-only and never perform network I/O.
"""
from __future__ import annotations

from typing import Any, Optional

from src.execution.protocols import LiveLoopSnapshotHost


def build_lifecycle(loop: LiveLoopSnapshotHost, st: dict) -> Optional[dict]:
    """Derive the Selected -> Pending -> Entered -> Protected -> Closed rail from ledger + runner."""
    pending_ref = st.get("pending")
    open_ref = st.get("open")
    states = loop.ledger.states()
    by_ref = {s.get("execution_ref"): s for s in states}
    session_start = int(loop.started_ts or loop.min_decision_ts)
    ref = open_ref or pending_ref
    if not ref and states:
        # Only show a closed rail from THIS live session; old paper/actual ledger rows are historical.
        recent = [
            s for s in states
            if int(((s.get("closed") or {}).get("ts") or 0)) >= session_start
            and s.get("closed")
        ]
        if recent:
            def _latest_ts(s):
                return max(
                    int((s.get(k) or {}).get("ts") or 0)
                    for k in ("submitted", "filled", "closed", "cancelled")
                )
            ref = max(recent, key=_latest_ts).get("execution_ref")
    s = by_ref.get(ref) if ref else None
    dec = loop._last_decision
    if s is not None:
        sub = s.get("submitted") or {}
        dec = {
            "ts": int(sub.get("ts") or 0), "action": "enter",
            "decision_ref": sub.get("decision_ref"), "release": sub.get("release"),
            "side": sub.get("side"), "reason_codes": [],
        }
    if s is None and dec is None:
        return None
    submitted = bool(s and s.get("submitted"))
    filled = bool(s and s.get("filled"))
    protected = (s or {}).get("protected") or {}
    closed = (s or {}).get("closed") or None
    cancelled = (s or {}).get("cancelled") or None
    hold = bool(dec and dec.get("action") == "hold" and not (pending_ref or open_ref))
    nodes = {}

    def node(state, ts=None, detail=""):
        return {"state": state, "ts": int(ts) if ts else None, "detail": detail}

    # selected
    if dec and dec.get("action") == "enter":
        nodes["selected"] = node("done", dec.get("ts"), "ENTER " + str(dec.get("release") or ""))
    elif dec:
        nodes["selected"] = node(
            "hold", dec.get("ts"),
            "HOLD " + ("· " + ", ".join(dec.get("reason_codes") or []) if dec.get("reason_codes") else ""),
        )
    else:
        nodes["selected"] = node("pending")

    # pending/order
    if submitted:
        ts = (s.get("submitted") or {}).get("ts")
        if cancelled:
            nodes["pending"] = node("fail", (cancelled or {}).get("ts"), "cancelled " + str(cancelled.get("reason") or ""))
        elif pending_ref == ref and not filled:
            nodes["pending"] = node("active", ts, "order submitted")
        else:
            nodes["pending"] = node("done", ts, "order submitted")
    else:
        nodes["pending"] = node("pending")

    # entered
    if filled:
        f = s.get("filled") or {}
        nodes["entered"] = node("done", f.get("ts"), f"{f.get('qty')} @ {f.get('price')}")
    else:
        nodes["entered"] = node("pending")

    # protected
    if protected:
        nodes["protected"] = node(
            "done" if protected.get("ok") else "fail", protected.get("ts"),
            "OCO " + ("ok" if protected.get("ok") else "failed"),
        )
    elif closed:
        nodes["protected"] = node("done", (s.get("submitted") or {}).get("ts"), "closed (no protect record)")
    else:
        nodes["protected"] = node("pending")

    # closed
    if closed:
        nodes["closed"] = node("done", closed.get("ts"), str(closed.get("reason") or "closed"))
    else:
        nodes["closed"] = node("pending")

    if hold:
        state = "hold"
    elif cancelled and not (pending_ref or open_ref):
        state = "cancelled"
    elif open_ref is not None and open_ref == ref:
        state = "open"
    elif pending_ref is not None and pending_ref == ref:
        state = "pending"
    elif closed:
        state = "closed"
    else:
        state = "idle"
    return {"ref": ref, "state": state, "nodes": nodes, "active": bool(pending_ref or open_ref)}


def build_open_risk(loop: LiveLoopSnapshotHost) -> tuple[float, float, float]:
    """(open_risk_usdt, notional_usdt, pending_risk_usdt) from the execution state."""
    states = loop.ledger.states()
    by_ref = {s.get("execution_ref"): s for s in states}
    st = loop.runner.status()
    open_ref = st.get("open")
    pending_ref = st.get("pending")
    out = [0.0, 0.0, 0.0]
    for idx, ref in ((0, open_ref), (2, pending_ref)):
        s = by_ref.get(ref)
        if not s:
            continue
        sub = s.get("submitted") or {}
        filled = s.get("filled") or {}
        pe = s.get("partial_exit") if idx == 0 else None
        try:
            side = str(sub.get("side") or "").upper()
            sl = float(sub.get("stop_loss") or 0)
            if idx == 0 and filled:
                qty = float(filled.get("qty") or sub.get("qty") or 0)
                entry = float(filled.get("price") or sub.get("limit_price") or sub.get("entry_ref") or 0)
                if isinstance(pe, dict):
                    if pe.get("remaining_qty") is not None:
                        qty = max(0.0, float(pe.get("remaining_qty")))
                    if pe.get("new_sl") is not None:
                        sl = float(pe.get("new_sl"))
            else:
                qty = float(sub.get("qty") or 0)
                otype = str(sub.get("order_type") or "").lower()
                if otype == "limit" and sub.get("limit_price") is not None:
                    entry = float(sub.get("limit_price"))
                else:
                    entry = float(sub.get("entry_ref") or 0)
            if side == "LONG":
                risk_per_unit = max(0.0, entry - sl)
            elif side == "SHORT":
                risk_per_unit = max(0.0, sl - entry)
            else:
                risk_per_unit = abs(entry - sl)
            out[idx] = round(qty * risk_per_unit, 4)
            if idx == 0:
                out[1] = round(qty * entry, 4)
        except (TypeError, ValueError):
            pass
    return out[0], out[1], out[2]


def build_pending_order_snapshot(loop: LiveLoopSnapshotHost, pending_ref: Any) -> Optional[dict]:
    if not pending_ref:
        return None
    runner_p = loop.runner._pending
    for st in loop.ledger.states():
        if st.get("execution_ref") != pending_ref:
            continue
        sub = st.get("submitted") or {}
        if not sub:
            return None
        otype = str(sub.get("order_type") or "market").lower()
        timeout = int(sub.get("pending_timeout_min") or 0)
        exp = None
        if runner_p and runner_p.get("execution_ref") == pending_ref and runner_p.get("expires_ts") is not None:
            exp = int(runner_p["expires_ts"])
        elif otype == "limit" and timeout > 0 and sub.get("ts") is not None:
            anchor = int(sub.get("ts")) + (loop._bar_ms if loop.mode == "live" else 0)
            exp = anchor + timeout * 60_000
        return {
            "execution_ref": pending_ref, "side": sub.get("side"), "qty": sub.get("qty"),
            "entry_ref": sub.get("entry_ref"), "stop_loss": sub.get("stop_loss"),
            "take_profit": sub.get("take_profit"), "release": sub.get("release"),
            "decision_ref": sub.get("decision_ref"),
            "order_type": otype,
            "limit_price": sub.get("limit_price") if otype == "limit" else None,
            "pending_timeout_min": timeout, "expires_ts": exp,
        }
    return None


def build_last_closed_snapshot(loop: LiveLoopSnapshotHost, all_closed: list, session_start: int) -> Optional[dict]:
    recent = [s for s in all_closed if int(((s.get("closed") or {}).get("ts") or 0)) >= session_start]
    if not recent:
        return None
    st = max(recent, key=lambda s: int((s.get("closed") or {}).get("ts") or 0))
    sub = st.get("submitted") or {}
    fill = st.get("filled") or {}
    close = st.get("closed") or {}
    try:
        side = str(sub.get("side") or "").upper()
        entry = float(fill.get("price") or 0.0)
        exit_price = float(close.get("price") or 0.0)
        qty = float(fill.get("qty") or sub.get("qty") or 0.0)
        sl = float(sub.get("stop_loss") or 0.0)
        tp = float(sub.get("take_profit") or 0.0)
        fee_total = float(close.get("fee") or 0.0)
        if entry <= 0 or exit_price <= 0 or qty <= 0 or sl <= 0:
            return None
        risk_unit = abs(entry - sl) + float(loop.policy.sl_slippage_buffer or 0.0)
        if risk_unit <= 0:
            return None
        gross = (exit_price - entry) if side == "LONG" else (entry - exit_price)
        net = gross - (fee_total / qty)
        return {
            "execution_ref": st.get("execution_ref"), "side": side, "qty": qty,
            "entry": entry, "exit": exit_price, "stop_loss": sl, "take_profit": tp,
            "exit_reason": str(close.get("reason") or ""), "exit_ts": int(close.get("ts") or 0),
            "pnl_r": round(net / risk_unit, 4), "fee_total": fee_total,
        }
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def capture_live_snapshot(loop: LiveLoopSnapshotHost) -> dict:
    """Build the full thread-safe status snapshot dict for ``loop`` (zero network I/O)."""
    st = loop.runner.status()
    try:
        open_risk, notional, pending_risk = loop._open_risk()
        life = loop._build_lifecycle(st)
    except Exception:  # noqa: BLE001
        open_risk = notional = pending_risk = 0.0
        life = None
    session_start = int(loop.started_ts or loop.min_decision_ts)
    all_closed = loop.ledger.closed_trades()
    session_closed = sum(
        1 for s in all_closed
        if int(((s.get("closed") or {}).get("ts") or 0)) >= session_start
    )
    pos = None
    p = loop._position_cache
    if p is not None:
        orig_sl = None
        open_ref = st.get("open")
        if open_ref:
            open_st = loop.ledger.open_state()
            if open_st and open_st.get("execution_ref") == open_ref:
                orig_sl = (open_st.get("submitted") or {}).get("stop_loss")
        pos = {
            "side": p.side, "qty": p.qty, "entry": p.entry_price,
            "stop_loss": p.stop_loss, "orig_sl": orig_sl, "take_profit": p.take_profit,
            "mark_price": round(loop.last_mark_price, 8) if loop.last_mark_price > 0 else None,
            "mark_ts": loop.last_mark_ts,
        }
    dec = dict(loop._last_decision) if loop._last_decision else None
    risk_pct = loop.runner.risk_pct_override
    if risk_pct is None and loop._last_decision:
        risk_pct = loop._last_decision.get("risk_pct")
    pending_ref = st.get("pending")
    return {
        "symbol": loop.symbol, "run_id": loop.run_id, "mode": loop.mode,
        "strategy_mode": loop.strategy_mode, "started_ts": loop.started_ts,
        "last_cycle_ts": loop.last_cycle_ts, "last_cycle_at": loop.last_cycle_at,
        "cycles": loop.cycles, "equity_usdt": round(loop.last_equity, 4),
        "equity_ts": loop.last_equity_ts, "equity_error": loop.equity_error,
        "mark_price": round(loop.last_mark_price, 8) if loop.last_mark_price > 0 else None,
        "mark_ts": loop.last_mark_ts,
        "position": pos, "pending": pending_ref, "pending_order": loop._pending_order_snapshot(pending_ref),
        "owner": st.get("open"), "last_closed": loop._last_closed_snapshot(all_closed, session_start),
        "last_error": loop.last_error or st.get("last_error") or "", "blocked": st.get("blocked", ""),
        "risk_pct_override": loop.runner.risk_pct_override, "cap_usdt": loop.cap_usdt,
        "risk_pct_effective": risk_pct, "risk_base_usdt": round(loop.runner.risk_base_usdt(), 4),
        "open_risk_usdt": open_risk, "notional_usdt": notional, "pending_risk_usdt": pending_risk,
        "ledger_closed": session_closed, "ledger_total_closed": len(all_closed),
        "last_decision": dec, "lifecycle": life,
    }
