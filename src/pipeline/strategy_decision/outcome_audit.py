"""Post-trade / outcome audit（独立于旧 Stage 6 audit）。

输入：`portfolio_decision`（selected）或 single `strategy_decision`（enter）；未来 raw bars。
输出：resolved outcome（tp/sl）artifact：market next-open entry、fixed SL/TP、SL-first、gap-through、fee/slip。
- **只审计 selected decision**（basis=selected_decision, counterfactual=True）；不读取 order management 的
  busy/owner/实际成交状态。actual execution audit 留待 order management 接入后（execution_ref）。
- 不重算策略；只消费源 artifact 的 order_intent。与旧 `src/stages/audit.py` 完全分开。
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from typing import Any, Dict, List, Optional

from src.store import keys

BASIS = "selected_decision"
SCHEMA = "portfolio_outcome_audit/v1"
STAGE = "portfolio_outcome_audit"


def selected_from_payload(payload: dict) -> Optional[dict]:
    """从 portfolio_decision（selected）或 strategy_decision（enter）提取可审计的 selected view。"""
    stage = str(payload.get("stage") or "")
    if stage == "portfolio_decision":
        sel = payload.get("selected")
        if not isinstance(sel, dict):
            return None
        return {"source_stage": stage, "source_key": payload.get("key"),
                "selected_key": sel.get("decision_key"), "release": sel.get("release"),
                "strategy": sel.get("strategy"), "priority": sel.get("priority"),
                "branch": sel.get("branch"), "side": sel.get("side"),
                "order_intent": sel.get("order_intent") or {},
                "read_mode": sel.get("read_mode"), "read_used": sel.get("read_used")}
    if stage == "strategy_decision":
        dec = payload.get("decision") or {}
        if str(dec.get("action") or "") != "enter":
            return None
        return {"source_stage": stage, "source_key": payload.get("key"),
                "selected_key": payload.get("key"), "release": payload.get("release"),
                "strategy": payload.get("strategy_id"), "priority": None,
                "branch": payload.get("branch"), "side": dec.get("side"),
                "order_intent": dec.get("order_intent") or {},
                "read_mode": payload.get("read_mode"), "read_used": payload.get("read_used")}
    raise ValueError(f"unsupported outcome-audit source stage: {stage!r}")


def simulate_selected(symbol: str, ts: int, selected: dict, bars: List[dict], cost: dict,
                      *, timeout_macro_bars: Optional[int] = None,
                      macro_minutes: Optional[int] = None) -> dict:
    """模拟一个 selected order 的 forward outcome（strategy_decision 口径；无状态）。

    返回 {"status": "hold"|"pending"|"open"|"resolved"|"bad_order", ...}。
    - pending：还没有下一根 micro bar / limit 未触价超时；open：已成交但未触及 SL/TP 且未到 deadline；resolved：tp/sl/timeout。
    - market: t1 = 下一根 micro bar open；limit: 在 pending_timeout_min 内 low<=limit (long) / high>=limit (short) 成交，成交价=limit（保守，不放宽到 gap open）。
    - timeout 用 macro 相对：deadline = ts + timeout_macro_bars*macro_minutes；到 deadline 后第一根 micro bar open 平仓。
    - 与 `scripts/eval_strategy_decision._simulate_symbol` 的 fixed SL/TP/gap/fee/slip 口径一致（research only；actual audit 用真实 fill）。
    """
    if not selected:
        return {"status": "hold"}
    oi = selected.get("order_intent") or {}
    order_type = str(oi.get("order_type") or "market").lower()
    if order_type not in ("market", "limit"):
        return {"status": "bad_order", "reason": "unsupported_order_type"}
    side = str(selected.get("side") or "")
    if side not in ("long", "short"):
        return {"status": "bad_order", "reason": "bad_side"}
    try:
        sl = float(oi["stop_loss"]); tp = float(oi["take_profit"])
    except Exception:  # noqa: BLE001
        return {"status": "bad_order", "reason": "missing_sl_tp"}
    if not bars:
        return {"status": "pending", "reason": "no_bars"}
    times = [int(b["open_time"]) for b in bars]
    start_i = bisect_left(times, int(ts))
    fill_i = bisect_right(times, int(ts))
    if fill_i >= len(bars):
        return {"status": "pending", "reason": "no_next_bar"}
    limit_price = None
    pending_deadline_ms = None
    if order_type == "market":
        entry = float(bars[fill_i]["open"])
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
        pending_deadline_ms = int(ts) + pto * 60_000
        fill_i = None
        for j in range(bisect_right(times, int(ts)), len(bars)):
            b = bars[j]
            if int(b["open_time"]) > pending_deadline_ms:
                break
            if side == "long":
                if float(b["low"]) <= limit_price:
                    fill_i = j; break
            else:
                if float(b["high"]) >= limit_price:
                    fill_i = j; break
        if fill_i is None:
            return {"status": "pending", "reason": "pending_timeout", "order_type": "limit",
                    "limit_price": limit_price, "pending_timeout_min": pto,
                    "pending_deadline_ms": pending_deadline_ms}
        entry = limit_price
    slip = float(cost["sl_slippage_buffer"]); fee_rate = float(cost["taker_fee_rate"])
    risk_unit = abs(entry - sl) + slip
    deadline_ms = None
    if timeout_macro_bars is not None and macro_minutes is not None:
        if int(timeout_macro_bars) <= 0 or int(macro_minutes) <= 0:
            return {"status": "bad_order", "reason": "bad_timeout_config"}
        deadline_ms = int(ts) + int(timeout_macro_bars) * int(macro_minutes) * 60_000
    if risk_unit <= 0:
        return {"status": "bad_order", "reason": "nonpositive_risk_unit"}
    exit_price = None; exit_reason = None; closed_i = None; gap_stop = False
    for j in range(fill_i, len(bars)):
        b = bars[j]; op = float(b["open"])
        # timeout after deadline: exit at first micro bar open with open_time > deadline (no lookahead)
        if deadline_ms is not None and int(b["open_time"]) > deadline_ms:
            exit_price = op; exit_reason = "timeout"; exit_stop = None; closed_i = j; break
        if side == "long":
            gap_stop = op <= sl
            hit_sl = gap_stop or float(b["low"]) <= sl
            hit_tp = float(b["high"]) >= tp
            if hit_sl:
                exit_price = (op - slip) if gap_stop else (sl - slip); exit_reason = "sl"; closed_i = j; break
            if hit_tp:
                exit_price = tp; exit_reason = "tp"; closed_i = j; break
        else:
            gap_stop = op >= sl
            hit_sl = gap_stop or float(b["high"]) >= sl
            hit_tp = float(b["low"]) <= tp
            if hit_sl:
                exit_price = (op + slip) if gap_stop else (sl + slip); exit_reason = "sl"; closed_i = j; break
            if hit_tp:
                exit_price = tp; exit_reason = "tp"; closed_i = j; break
    if exit_price is None:
        return {"status": "open", "entry": entry, "fill_ts": int(bars[fill_i]["open_time"]),
                "fill_wait_bars": fill_i - start_i, "reason": "no_exit_yet"}
    fee = 2.0 * fee_rate * entry
    gross = (exit_price - entry) if side == "long" else (entry - exit_price)
    net = gross - fee
    return {
        "status": "resolved",
        "outcome": {
            "filled": True, "entry": entry, "exit": exit_price, "exit_reason": exit_reason,
            "entry_ref": float(oi.get("entry")) if oi.get("entry") is not None else None,
            "sl": sl, "tp": tp, "risk_unit": risk_unit,
            "gross": gross, "fee": fee, "net": net,
            "gross_r": gross / risk_unit, "fee_r": fee / risk_unit, "pnl_r": net / risk_unit,
            "fill_ts": int(bars[fill_i]["open_time"]), "exit_ts": int(bars[closed_i]["open_time"]),
            "fill_wait_bars": fill_i - start_i, "bars_held": closed_i - fill_i + 1,
            "gap_stop": bool(gap_stop), "forward_end_ms": int(bars[closed_i]["open_time"]),
            "deadline_ms": deadline_ms, "timeout_macro_bars": timeout_macro_bars, "macro_minutes": macro_minutes,
            "order_type": order_type, "limit_price": limit_price,
            "pending_timeout_min": int(oi.get("pending_timeout_min") or 0) if order_type == "limit" else None,
            "pending_deadline_ms": pending_deadline_ms,
        },
    }


def build_outcome_audit_payload(symbol: str, ts: int, source_payload: dict, selected: dict, sim: dict,
                                cost: dict, audit_params_hash_str: str) -> dict:
    """resolved sim → audit payload（key 不含 forward_end；一个 source key 一个 audit）。"""
    source_key = str(source_payload.get("key") or "")
    akey = keys.portfolio_outcome_audit_key(source_key, symbol, audit_params_hash_str, BASIS)
    sel_view = {"release": selected.get("release"), "strategy": selected.get("strategy"),
                "priority": selected.get("priority"), "branch": selected.get("branch"),
                "side": selected.get("side"), "order_intent": selected.get("order_intent") or {},
                "decision_key": selected.get("selected_key"), "read_mode": selected.get("read_mode")}
    out = sim.get("outcome") or {}
    return {
        "key": akey, "stage": STAGE, "schema": SCHEMA, "symbol": str(symbol).upper(), "ts": int(ts),
        "source_stage": selected.get("source_stage"), "source_key": source_key,
        "decision_key": source_key, "decision_ref": f"{selected.get('source_stage')}/{keys.ts_name(int(ts))}_{source_key}.json",
        "basis": BASIS, "counterfactual": True, "execution_ref": None,
        "selected": sel_view,
        "outcome": out,
        "cost_model": cost,
        "audit_params_hash": audit_params_hash_str,
        "audit_version": keys.PORTFOLIO_OUTCOME_AUDIT_VERSION,
        "forward": {"start_ts": int(ts), "fill_ts": out.get("fill_ts"), "exit_ts": out.get("exit_ts"),
                    "forward_end_ms": out.get("forward_end_ms")},
        "resolved": True,
        "created_at": keys.now_iso(),
    }
