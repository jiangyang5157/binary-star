"""Post-trade / outcome audit（独立于旧 Stage 6 audit）。

输入：`portfolio_decision`（selected）或 single `strategy_decision`（enter）；未来 raw bars。
输出：resolved outcome（tp/sl）artifact：market next-open entry、fixed SL/TP、SL-first、gap-through、fee/slip。
- **只审计 selected decision**（basis=selected_decision, counterfactual=True）；不读取 order management 的
  busy/owner/实际成交状态。actual execution audit 留待 order management 接入后（execution_ref）。
- 不重算策略；只消费源 artifact 的 order_intent。与旧 `src/stages/audit.py` 完全分开。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from src.execution.bar_simulator import simulate_selected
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
