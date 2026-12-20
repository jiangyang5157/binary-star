"""Reusable research engine for strategy decision streams.

This module is the single research simulator for:
- one-position / one-owner decision streams (enter signals in chronological order),
- market + limit entries via `outcome_audit.simulate_selected`,
- fees/slippage, fixed SL/TP, and an **explicit** audit timeout horizon,
- dev/val/full temporal checks and report stats/integrity checks.

Research only: it does not execute orders or write production artifacts. Actual paper/live
execution continues to use `ExecutionRunner`/`PaperBroker`/`BinanceMarginBroker`; actual
outcome audit uses `execution_outcome_audit`. The decision-stream contract is deliberately
small: a list of dicts with `ts`, `decision` (or selected-like fields), optional `branch`/
`release`/`side`/`order_intent`.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional

from .outcome_audit import simulate_selected

# Same temporal split as the existing Step4 research convention.
DEV_SPLIT_TS = 1792108800000  # 2026-10-16 00:00 UTC
SPLITS = ("dev", "val", "full")


def _ts(x: Any, default: int = 0) -> int:
    try:
        return int(x)
    except Exception:  # noqa: BLE001
        return default


def _selected(d: Dict[str, Any]) -> Optional[dict]:
    """Extract the selected order view from a decision record."""
    if not isinstance(d, dict):
        return None
    dec = d.get("decision") if isinstance(d.get("decision"), dict) else d
    action = str(dec.get("action") or d.get("action") or "")
    if action and action != "enter":
        return None
    side = dec.get("side") or d.get("side")
    oi = dec.get("order_intent") or d.get("order_intent")
    if not side or not isinstance(oi, dict):
        return None
    return {"side": str(side), "order_intent": dict(oi),
            "branch": d.get("branch"), "release": d.get("release"),
            "strategy": d.get("strategy") or d.get("strategy_id")}


def _split_mask(ts: int, split: str) -> bool:
    if split == "full":
        return True
    if split == "dev":
        return ts < DEV_SPLIT_TS
    if split == "val":
        return ts >= DEV_SPLIT_TS
    raise ValueError(f"unknown split: {split!r}")


def _tf_timeout(timeout_hours: float, macro_minutes: float) -> Optional[int]:
    """Convert an explicit research horizon (hours) to macro bars for outcome_audit.

    timeout_hours <= 0 disables the research timeout (no audit horizon) — this is a
    deliberate, explicit option; the canonical research headline should pass 48h.
    """
    if timeout_hours is None or float(timeout_hours) <= 0:
        return None
    if macro_minutes <= 0:
        raise ValueError("macro_minutes must be > 0")
    n = int(round(float(timeout_hours) * 60.0 / float(macro_minutes)))
    if n <= 0:
        raise ValueError("timeout_hours too small for macro_minutes")
    return n


def simulate_one_position(symbol: str, decisions: List[dict], bars: List[dict], cost: dict, *,
                          timeout_hours: float = 48.0, macro_minutes: float = 60.0) -> dict:
    """Simulate a chronological ENTER decision stream with one-position/busy semantics.

    Uses the same per-order fill/exit/timeout logic as `simulate_selected` (market at next
    open; limit touch within pending timeout; SL-before-TP; gap stop; fees/slippage;
    audit timeout exit at first open after deadline). A new ENTER while a position/pending
    is active is counted as `busy`.
    """
    tmo = _tf_timeout(timeout_hours, macro_minutes)
    end_ts = max([_ts(b.get("open_time")) for b in bars], default=0)
    busy_until_ts = -1
    trades: List[dict] = []
    busy = pending_timeout = pending_no_bar = open_end = bad_order = enter_signals = 0
    skipped_bad = 0
    enters: List[dict] = []
    for d in sorted([x for x in decisions if isinstance(x, dict)], key=lambda x: _ts(x.get("ts"))):
        dec = d.get("decision") if isinstance(d.get("decision"), dict) else d
        action = str(dec.get("action") or d.get("action") or "")
        if action != "enter":
            continue
        enter_signals += 1
        ts = _ts(d.get("ts"))
        enters.append({"ts": ts, "decision_ref": d.get("decision_ref") or d.get("ref") or d.get("key")})
        if ts <= busy_until_ts:
            busy += 1
            continue
        sel = _selected(d)
        if sel is None:
            bad_order += 1
            continue
        sim = simulate_selected(symbol, ts, sel, bars, cost,
                                timeout_macro_bars=tmo, macro_minutes=macro_minutes)
        st = str(sim.get("status") or "")
        if st == "resolved":
            o = sim["outcome"]
            t = dict(o)
            t.update({"decision_ts": ts, "branch": d.get("branch") or sel.get("branch"),
                      "release": d.get("release") or sel.get("release"),
                      "strategy": d.get("strategy") or d.get("strategy_id") or sel.get("strategy"),
                      "side": sel.get("side"), "r": float(o["pnl_r"])})
            trades.append(t)
            busy_until_ts = max(busy_until_ts, _ts(o.get("exit_ts")))
        elif st == "pending":
            reason = str(sim.get("reason") or "")
            if reason == "pending_timeout":
                pending_timeout += 1
                busy_until_ts = max(busy_until_ts, _ts(sim.get("pending_deadline_ms"), end_ts))
            else:
                pending_no_bar += 1
                busy_until_ts = max(busy_until_ts, end_ts)
        elif st == "open":
            open_end += 1
            busy_until_ts = max(busy_until_ts, end_ts)
        else:
            bad_order += 1
    return {"trades": trades, "enter_signals": enter_signals, "busy": busy,
            "pending_timeout": pending_timeout, "pending_no_bar": pending_no_bar,
            "open_end": open_end, "bad_order": bad_order,
            "timeout_macro_bars": tmo, "macro_minutes": macro_minutes,
            "timeout_hours": None if tmo is None else round(tmo * macro_minutes / 60.0, 6),
            "enters": enters, "bars": len(bars), "last_bar_ts": end_ts}


def trade_stats(trades: List[dict], sim: Optional[dict] = None, *, include_sides: bool = True) -> dict:
    """Aggregate metrics over resolved trades (R is net of fee/slippage in risk units)."""
    out: Dict[str, Any] = {"n": 0}
    if trades:
        rs = [float(t.get("pnl_r") or 0.0) for t in trades]
        cum = 0.0; peak = 0.0; maxdd = 0.0
        for r in rs:
            cum += r; peak = max(peak, cum); maxdd = min(maxdd, cum - peak)
        wins = [r for r in rs if r > 0]; losses = [r for r in rs if r <= 0]
        pos = sum(wins); neg = sum(losses)
        out = {
            "n": len(rs), "net_r": sum(rs), "avg_r": sum(rs) / len(rs),
            "win_rate": len(wins) / len(rs), "pf": (pos / abs(neg) if neg < 0 else None),
            "worst_trade_r": min(rs), "best_trade_r": max(rs), "max_dd_r": maxdd,
            "gross_r": sum(float(t.get("gross_r") or 0.0) for t in trades),
            "fee_r": sum(float(t.get("fee_r") or 0.0) for t in trades),
            "tp_n": sum(1 for t in trades if t.get("exit_reason") == "tp"),
            "sl_n": sum(1 for t in trades if t.get("exit_reason") == "sl"),
            "timeout_n": sum(1 for t in trades if t.get("exit_reason") == "timeout"),
            "avg_hold_bars": (sum(float(t.get("bars_held") or 0) for t in trades) / len(trades)),
            "avg_fill_wait_bars": (sum(float(t.get("fill_wait_bars") or 0) for t in trades) / len(trades)),
        }
        if include_sides:
            by_side = {}
            for side in ("long", "short"):
                ss = [t for t in trades if str(t.get("side")) == side]
                if ss:
                    b = trade_stats(ss, include_sides=False)
                    by_side[side] = {k: b[k] for k in ("n", "net_r", "avg_r", "win_rate", "pf", "max_dd_r", "tp_n", "sl_n", "timeout_n")}
            out["by_side"] = by_side
    if sim is not None:
        out.update({k: sim.get(k, 0) for k in ("enter_signals", "busy", "pending_timeout",
                                               "pending_no_bar", "open_end", "bad_order",
                                               "timeout_hours", "timeout_macro_bars")})
    return out


def integrity_checks(symbol: str, bars: List[dict], sim: dict, cost: dict) -> List[dict]:
    """Cheap structural checks for the research stream (not a replacement for strategy audit)."""
    trades = sorted(sim["trades"], key=lambda t: int(t.get("decision_ts") or 0))
    checks: List[dict] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    total = sim["enter_signals"]
    accounted = len(trades) + sim["busy"] + sim["pending_timeout"] + sim["pending_no_bar"] + sim["open_end"] + sim["bad_order"]
    add("enter == trades + busy + pending_timeout/no_bar + open_end + bad_order", total == accounted,
        f"{total} == {len(trades)}+{sim['busy']}+{sim['pending_timeout']}+{sim['pending_no_bar']}+{sim['open_end']}+{sim['bad_order']}")
    overlap = []
    prev_exit = None
    for t in trades:
        dt = int(t.get("decision_ts") or 0)
        if prev_exit is not None and dt <= prev_exit:
            overlap.append({"decision_ts": dt, "prev_exit_ts": prev_exit})
        prev_exit = int(t.get("exit_ts") or 0)
    add("no overlapping trades (one-position)", not overlap, f"overlaps={len(overlap)}")
    bad_r = []
    for t in trades:
        ru = float(t.get("risk_unit") or 0.0)
        net = float(t.get("net") or 0.0)
        r = float(t.get("pnl_r") or 0.0)
        if ru <= 0 or abs(net / ru - r) > 1e-7:
            bad_r.append({"decision_ts": t.get("decision_ts"), "risk_unit": ru, "net": net, "pnl_r": r})
    add("pnl_r == net / risk_unit", not bad_r, f"bad={len(bad_r)}")
    bad_dirs = []
    for t in trades:
        e = float(t.get("entry") or 0.0); ex = float(t.get("exit") or 0.0); sl = float(t.get("sl") or 0.0); tp = float(t.get("tp") or 0.0)
        if t.get("side") == "long" and not (sl < tp):
            bad_dirs.append({"ts": t.get("decision_ts"), "reason": "long_sl_ge_tp"})
        if t.get("side") == "short" and not (tp < sl):
            bad_dirs.append({"ts": t.get("decision_ts"), "reason": "short_tp_ge_sl"})
        if t.get("exit_reason") == "tp":
            ok = (ex >= tp - 1e-7) if t.get("side") == "long" else (ex <= tp + 1e-7)
            if not ok: bad_dirs.append({"ts": t.get("decision_ts"), "reason": "tp_direction"})
        if t.get("exit_reason") == "sl":
            ok = (ex <= sl + 1e-7) if t.get("side") == "long" else (ex >= sl - 1e-7)
            if not ok: bad_dirs.append({"ts": t.get("decision_ts"), "reason": "sl_direction"})
    add("SL/TP direction and exit_reason consistency", not bad_dirs, f"bad={len(bad_dirs)}")
    add("all checks", all(c["ok"] for c in checks), "no errors" if all(c["ok"] for c in checks) else "see failed checks")
    return checks


def split_report(symbol: str, decisions: List[dict], bars: List[dict], cost: dict, *,
                 splits: Iterable[str] = SPLITS, timeout_hours: float = 48.0,
                 macro_minutes: float = 60.0, ts_from: Optional[int] = None,
                 ts_to: Optional[int] = None) -> dict:
    """Run sim/stat/integrity for each temporal split. Decisions are generated on the
    full stream first (so stateful strategies keep their natural sequence), then filtered
    by ts for each split — matching the existing Step4 research convention."""
    out = {"symbol": symbol, "splits": {}, "timeout_hours": timeout_hours,
           "macro_minutes": macro_minutes, "timeout_macro_bars": _tf_timeout(timeout_hours, macro_minutes),
           "cost": cost}
    for split in splits:
        ds = [d for d in decisions
              if _split_mask(_ts(d.get("ts")), split)
              and (ts_from is None or _ts(d.get("ts")) >= int(ts_from))
              and (ts_to is None or _ts(d.get("ts")) < int(ts_to))]
        sim = simulate_one_position(symbol, ds, bars, cost, timeout_hours=timeout_hours,
                                    macro_minutes=macro_minutes)
        st = trade_stats(sim["trades"], sim)
        chk = integrity_checks(symbol, bars, sim, cost)
        out["splits"][split] = {"stats": st, "integrity": chk, "trades": sim["trades"],
                                "sim": {k: sim[k] for k in ("enter_signals", "busy", "pending_timeout",
                                                             "pending_no_bar", "open_end", "bad_order",
                                                             "timeout_hours", "timeout_macro_bars")}}
    return out
