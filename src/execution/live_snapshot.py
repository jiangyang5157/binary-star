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
    submitted = (s or {}).get("submitted")
    filled = (s or {}).get("filled")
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
        ts = submitted.get("ts")
        if cancelled:
            nodes["pending"] = node("fail", cancelled.get("ts"), "cancelled " + str(cancelled.get("reason") or ""))
        elif pending_ref == ref and not filled:
            nodes["pending"] = node("active", ts, "order submitted")
        else:
            nodes["pending"] = node("done", ts, "order submitted")
    else:
        nodes["pending"] = node("pending")

    # entered
    if filled:
        nodes["entered"] = node("done", filled.get("ts"), f"{filled.get('qty')} @ {filled.get('price')}")
    else:
        nodes["entered"] = node("pending")

    # protected
    if protected:
        nodes["protected"] = node(
            "done" if protected.get("ok") else "fail", protected.get("ts"),
            "OCO " + ("ok" if protected.get("ok") else "failed"),
        )
    elif closed:
        nodes["protected"] = node("done", (submitted or {}).get("ts"), "closed (no protect record)")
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
                        qty = max(0.0, float(pe["remaining_qty"]))
                    if pe.get("new_sl") is not None:
                        sl = float(pe["new_sl"])
            else:
                qty = float(sub.get("qty") or 0)
                otype = str(sub.get("order_type") or "").lower()
                if otype == "limit" and sub.get("limit_price") is not None:
                    entry = float(sub["limit_price"])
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
            anchor = int(sub["ts"]) + (loop._bar_ms if loop.mode == "live" else 0)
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


def build_cycle_trace(cyc_res: Optional[dict], *, ts: int, started_at_ms: int,
                      finished_at_ms: int) -> dict:
    """Compact, read-only view of the last LLMLiveCycle result.

    Keep only the fields needed by the dashboard. Do not copy the full LLM
    input/forecast payload or any state that can influence execution.
    """
    d = cyc_res if isinstance(cyc_res, dict) else {}
    skipped = d.get("skipped")
    if d.get("retryable"):
        state = "retryable"
    elif skipped:
        state = "skipped"
    elif d.get("status") == "invalid":
        state = "invalid"
    elif d.get("status") == "error":
        state = "error"
    else:
        state = "ok"
    cutoff_ms = d.get("cutoff_ms")
    gate = d.get("gate") if isinstance(d.get("gate"), dict) else None
    if gate is not None:
        gate = {"cutoff_ms": int(cutoff_ms or ts), **gate}
    llm = d.get("llm") if isinstance(d.get("llm"), dict) else None
    if llm is not None:
        llm = {"cutoff_ms": int(cutoff_ms or ts), **llm}
    return {
        "state": state,
        "cutoff_ms": int(cutoff_ms) if cutoff_ms is not None else int(ts),
        "started_at_ms": int(started_at_ms),
        "finished_at_ms": int(finished_at_ms),
        "elapsed_ms": max(0, int(finished_at_ms) - int(started_at_ms)),
        "skip_reason": str(skipped) if skipped else None,
        "error": str(d.get("error") or "")[:300] or None,
        "gate": gate,
        "llm": llm,
    }


def _guard_trace(last_decision: Optional[dict]) -> Optional[dict]:
    """Derive Hard Guard status from the post-guard DecisionView stored by LiveLoop."""
    if not isinstance(last_decision, dict):
        return None
    codes = [str(c) for c in (last_decision.get("reason_codes") or ())]
    blocks = [c.split("hard_guard:", 1)[1] for c in codes if c.startswith("hard_guard:")]
    evaluated = bool(blocks) or last_decision.get("action") == "enter" or any(
        c.startswith("llm_") and c.endswith("hard_guard_ok") for c in codes
    )
    if blocks:
        allowed = False
    elif evaluated:
        allowed = True
    else:
        allowed = None
    return {
        "evaluated": evaluated,
        "allowed": allowed,
        "blocks": blocks,
        "decision_ref": last_decision.get("decision_ref"),
        "ts": int(last_decision.get("ts") or 0) or None,
    }


def _cooldown_trace(loop: LiveLoopSnapshotHost) -> Optional[dict]:
    """Read-only view of whether the upcoming macro bar is inside order/hold cooldown."""
    cyc = getattr(loop, "cycle_fn", None)
    if cyc is None or not hasattr(cyc, "_last_trigger_cutoff_ms"):
        return None
    try:
        import time
        from src.pipeline import profile as _profile
        from src.pipeline.llm_strategy.cooldown import evaluate_pre_gate_cooldown
        from src.store.history import interval_ms

        cfg = getattr(loop, "cfg", None)
        if getattr(cyc, "_cooldown_seeded", True) is False and getattr(cyc, "_last_trigger_cutoff_ms", None) is None:
            seed = getattr(cyc, "_seed_cooldown", None)
            if callable(seed) and isinstance(cfg, dict):
                seed(loop.symbol, cfg)
        last_cut = getattr(cyc, "_last_trigger_cutoff_ms", None)
        if last_cut is None:
            return None
        was_order = bool(getattr(cyc, "_last_trigger_was_order", False))
        prof = _profile.active_profile(cfg) if isinstance(cfg, dict) else {"macro": "1h"}
        macro_ms = int(interval_ms(str(prof.get("macro") or "1h")))
        if macro_ms <= 0:
            macro_ms = 3_600_000
        gate_fn = getattr(cyc, "_active_gate_cfg", None)
        gate_cfg = gate_fn() if callable(gate_fn) else getattr(cyc, "gate_cfg", None)
        if gate_cfg is None:
            return None
        from src.execution.timestamps import normalize_ts_ms
        last_exec_fn = getattr(cyc, "_last_execution_ts", None)
        last_exec_raw = last_exec_fn() if (was_order and callable(last_exec_fn)) else None
        last_exec = normalize_ts_ms(last_exec_raw) if last_exec_raw is not None else None
        last_cut_ms = normalize_ts_ms(last_cut)
        now_ms = int(time.time() * 1000)
        next_cutoff_ms = ((now_ms // macro_ms) + 1) * macro_ms
        ev = evaluate_pre_gate_cooldown(
            cutoff_ms=next_cutoff_ms,
            last_trigger_cutoff_ms=last_cut_ms,
            last_trigger_was_order=was_order,
            gate_cfg=gate_cfg,
            macro_ms=macro_ms,
            last_execution_ts_ms=last_exec,
        )
        if not ev.blocked and not ev.in_hold_cooldown:
            return None
        kind = "order" if was_order else (ev.cooldown_kind or "hold")
        anchor_ms = last_cut_ms
        if was_order and last_exec is not None and last_exec > anchor_ms:
            anchor_ms = last_exec
        until_ms = anchor_ms + int(ev.cooldown_ms)
        if until_ms <= now_ms:
            return None
        return {
            "active": True,
            "kind": kind,
            "bypassable": bool(ev.in_hold_cooldown),
            "until_ms": until_ms,
            "cooldown_ms": int(ev.cooldown_ms),
        }
    except Exception:  # noqa: BLE001 - UI telemetry must never break snapshot
        return None


def _seed_gate_from_disk(loop: LiveLoopSnapshotHost) -> Optional[dict]:
    """Hydrate latest Light Gate telemetry (ATR%, trigger, block reason) from gate_events.jsonl after restart."""
    if getattr(loop, "_gate_disk_seeded", False):
        return None
    try:
        setattr(loop, "_gate_disk_seeded", True)
        from src.evolution.telemetry import read_gate_events
        evs = read_gate_events(loop.symbol, getattr(loop, "cfg", None))
        mode_l = str(getattr(loop, "mode", "live") or "live").lower()
        for ev in reversed(evs):
            if str(ev.get("mode") or "live").lower() != mode_l:
                continue
            metrics: dict[str, Any] = {}
            if ev.get("micro_atr_pct") is not None:
                metrics["micro_atr_pct"] = ev["micro_atr_pct"]
            if ev.get("micro_atr") is not None:
                metrics["micro_atr"] = ev["micro_atr"]
            seeded = {
                "cutoff_ms": ev.get("cutoff_ms"),
                "triggered": bool(ev.get("triggered")),
                "reasons": list(ev.get("reasons") or ()),
                "blocked_reason": ev.get("blocked_reason"),
                "metrics": metrics,
            }
            setattr(loop, "_last_gate_trace", seeded)
            return seeded
    except Exception:  # noqa: BLE001 - UI telemetry must never break snapshot
        pass
    return None


def build_pipeline_trace(loop: LiveLoopSnapshotHost) -> dict:
    """Read-only view of the latest cycle plus the last evaluated gate/LLM/guard.

    ``state`` belongs to the latest finished attempt. ``in_flight`` is true
    while the next decision cycle is running, and ``active_stage`` reports the
    exact live substage (``feed`` | ``gate`` | ``forecast`` | ``llm``). Gate/LLM
    persist across later skipped cycles and carry their own cutoff_ms.
    """
    base = getattr(loop, "_last_cycle_trace", None)
    trace = dict(base) if isinstance(base, dict) else {
        "state": "idle", "cutoff_ms": None, "started_at_ms": None,
        "finished_at_ms": None, "elapsed_ms": None,
        "skip_reason": None, "error": None,
    }
    thread = getattr(loop, "_cycle_thread", None)
    thread_alive = bool(thread is not None and thread.is_alive())
    if hasattr(loop, "_cycle_in_flight_ts"):
        trace["in_flight"] = bool(getattr(loop, "_cycle_in_flight_ts", None) is not None)
    else:
        trace["in_flight"] = thread_alive
    stage = getattr(loop, "_cycle_stage", None)
    trace["active_stage"] = str(stage) if (trace["in_flight"] and stage) else None
    trace["retry_count"] = int(getattr(loop, "_cycle_fail_count", 0) or 0)
    next_retry = int(getattr(loop, "_cycle_next_retry_at", 0) or 0)
    trace["next_retry_at_ms"] = next_retry or None
    gate = getattr(loop, "_last_gate_trace", None)
    if gate is None:
        gate = _seed_gate_from_disk(loop)
    llm = getattr(loop, "_last_llm_trace", None)
    trace["gate"] = dict(gate) if isinstance(gate, dict) else None
    trace["llm"] = dict(llm) if isinstance(llm, dict) else None
    trace["guard"] = _guard_trace(getattr(loop, "_last_decision", None))
    trace["cooldown"] = _cooldown_trace(loop)
    return trace


def build_one_shot_snapshot(loop: LiveLoopSnapshotHost, st: dict, pos: Optional[dict]) -> dict:
    """Read-only One-Shot ExitPolicy status for the current open position (if any)."""
    policy = getattr(loop.runner, "exit_policy", None)
    cfg = getattr(policy, "one_shot_cfg", None)
    enabled = bool(cfg is not None and getattr(cfg, "enabled", False))
    if not enabled:
        return {"enabled": False, "triggered": False, "partial_exit": None}

    trigger_r = float(getattr(cfg, "trigger_r", 1.0))
    partial_frac = float(getattr(cfg, "partial_frac", 0.70))
    be_offset_r = float(getattr(cfg, "be_offset_r", 0.15))
    min_runner_tp_r = float(getattr(cfg, "min_runner_tp_r", 2.0))

    pe: Optional[dict] = None
    open_ref = st.get("open")
    if open_ref:
        open_st = loop.ledger.open_state()
        if isinstance(open_st, dict) and open_st.get("execution_ref") == open_ref:
            raw_pe = open_st.get("partial_exit")
            if isinstance(raw_pe, dict):
                pe = {
                    "ts": int(raw_pe.get("ts") or 0),
                    "price": raw_pe.get("price"),
                    "partial_qty": raw_pe.get("partial_qty"),
                    "remaining_qty": raw_pe.get("remaining_qty"),
                    "new_sl": raw_pe.get("new_sl"),
                    "new_tp": raw_pe.get("new_tp"),
                    "split_executed": bool(raw_pe.get("split_executed")),
                }

    trigger_price: Optional[float] = None
    be_price: Optional[float] = None
    if isinstance(pos, dict):
        try:
            entry = float(pos.get("entry") or 0.0)
            orig_sl = float(pos.get("orig_sl") or pos.get("stop_loss") or 0.0)
            side = str(pos.get("side") or "").upper()
            risk = abs(entry - orig_sl) if (entry > 0 and orig_sl > 0) else 0.0
            if risk > 1e-12 and side in ("LONG", "SHORT"):
                sign = 1.0 if side == "LONG" else -1.0
                trigger_price = round(entry + sign * trigger_r * risk, 8)
                be_price = round(entry + sign * be_offset_r * risk, 8)
        except (TypeError, ValueError):
            pass

    return {
        "enabled": True,
        "trigger_r": trigger_r,
        "partial_frac": partial_frac,
        "be_offset_r": be_offset_r,
        "min_runner_tp_r": min_runner_tp_r,
        "trigger_price": trigger_price,
        "be_price": be_price,
        "triggered": pe is not None,
        "partial_exit": pe,
    }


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
        mark = round(loop.last_mark_price, 8) if loop.last_mark_price > 0 else None
        entry = float(p.entry_price or 0.0)
        qty = float(p.qty or 0.0)
        side_u = str(p.side or "").upper()
        unrealized_usdt: Optional[float] = None
        unrealized_r: Optional[float] = None
        if mark is not None and mark > 0 and entry > 0 and qty > 0 and side_u in ("LONG", "SHORT"):
            sign = 1.0 if side_u == "LONG" else -1.0
            delta = sign * (float(mark) - entry)
            unrealized_usdt = round(delta * qty, 4)
            ref_sl = float(orig_sl or p.stop_loss or 0.0)
            risk_unit = abs(entry - ref_sl) if ref_sl > 0 else 0.0
            if risk_unit > 1e-12:
                unrealized_r = round(delta / risk_unit, 4)
        pos = {
            "side": p.side, "qty": p.qty, "entry": p.entry_price,
            "stop_loss": p.stop_loss, "orig_sl": orig_sl, "take_profit": p.take_profit,
            "mark_price": mark,
            "mark_ts": loop.last_mark_ts,
            "unrealized_usdt": unrealized_usdt,
            "unrealized_r": unrealized_r,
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
        "pipeline_trace": build_pipeline_trace(loop),
        "one_shot": build_one_shot_snapshot(loop, st, pos),
        "lease": dict(getattr(loop, "_lease_status", None) or {"status": "free", "holder": None, "peers": []}),
    }
