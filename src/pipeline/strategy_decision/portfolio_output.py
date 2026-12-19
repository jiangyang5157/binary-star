"""Step4 无状态多策略输出（phase 2）。

- Step4 决策层只做：每 ts 评估全部绑定 strategy → candidates（按 priority）→ selected（最高优先级合法 enter）
  → suppressed_by_priority。**不读取/不保存** busy、owner、仓位状态 —— 这些归 order management / live loop。
- selected 是唯一可执行 OrderIntent 视图；candidates 保留全部策略的原始 decision 供审计。
- 与 single strategy_decision artifact 分开：single 模式继续写 `strategy_decision`（兼容）；
  multi 模式写 `portfolio_decision`。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from src.pipeline.strategy_decision.builder import decide, strategy_identity
from src.pipeline.strategy_decision.config import cost_model
from src.store import artifacts, keys

STAGE = "portfolio_decision"
SCHEMA = "portfolio_decision/v1"


def portfolio_binding_hash(strategies: List[dict], portfolio: dict, *, cost: dict,
                           pending_timeout_min: int) -> str:
    items = []
    for s in strategies:
        ident = strategy_identity(s)
        items.append({"strategy": s.get("strategy"), "release": s.get("release"),
                      "priority": int(s.get("priority", 0)), "read_mode": s.get("read_mode") or "none",
                      "read_support": s.get("read_support"), "exit_overlay": s.get("exit_overlay"),
                      "strategy_hash": ident["strategy_hash"], "risk_hash": ident["risk_hash"]})
    h = {"version": keys.PORTFOLIO_DECISION_VERSION, "portfolio": portfolio,
         "strategies": items, "cost_hash": keys.canon_hash(cost),
         "pending_timeout_min": int(pending_timeout_min)}
    return keys.canon_hash(h)


def select_portfolio_candidates(candidates: List[dict]) -> Tuple[List[dict], Optional[dict], List[str]]:
    """无状态仲裁纯函数：priority 升序 → 第一个合法 enter = selected；其余 enter suppressed。

    - priority 必须唯一；candidates 不要求已排序（返回排序后的）。
    - HOLD 不进入 suppressed_by_priority；只记录在 candidates。
    - 不处理 busy/owner；这是 execution/order manager 的职责。
    """
    prs = [int(c.get("priority", 0)) for c in candidates]
    if len(set(prs)) != len(prs):
        raise ValueError("portfolio candidates 的 priority 必须唯一")
    ordered = sorted(candidates, key=lambda c: int(c.get("priority", 0)))
    enters = [c for c in ordered if str((c.get("decision") or {}).get("action") or "") == "enter"]
    selected = enters[0] if enters else None
    suppressed = [str(c.get("release")) for c in enters[1:]]
    return ordered, selected, suppressed


def _selected_view(c: Optional[dict]) -> Optional[dict]:
    if c is None:
        return None
    d = c.get("decision") or {}
    return {"release": c.get("release"), "strategy": c.get("strategy"), "priority": c.get("priority"),
            "branch": c.get("branch"), "side": d.get("side"),
            "order_intent": d.get("order_intent"), "decision_key": c.get("decision_key"),
            "read_mode": c.get("read_mode"), "read_used": c.get("read_used"),
            "observation_read_key": c.get("observation_read_key")}


def build_portfolio_decision_artifact(symbol: str, ts: int, observation: dict, cfg: dict,
                                      strategies: List[dict], portfolio: dict, *,
                                      cost: Optional[dict] = None, pending_timeout_min: Optional[int] = None,
                                      read_record: Optional[dict] = None, read_mode_override: Optional[str] = None,
                                      write: bool = True) -> dict:
    """评估全部 strategies，按 priority 输出 candidates + selected + suppressed；无状态。"""
    from src.pipeline import profile as _profile
    symbol = str(symbol).upper(); ts = int(ts)
    if not strategies:
        raise ValueError("portfolio 没有 strategies")
    strategies = sorted(strategies, key=lambda s: int(s.get("priority", 0)))
    prs = [int(s.get("priority", 0)) for s in strategies]
    if len(set(prs)) != len(prs):
        raise ValueError("portfolio strategies 的 priority 必须唯一")
    portfolio = dict(portfolio or {})
    if int(portfolio.get("max_positions", 1) or 1) != 1 or str(portfolio.get("selection") or "priority") != "priority":
        raise ValueError("portfolio 目前只支持 max_positions=1, selection=priority")
    for _s in strategies:
        if str((_s.get("exit_overlay") or {}).get("mode") or "none") != "none":
            raise ValueError(f"{symbol}/{_s.get('release')}: exit_overlay non-none 尚未接入 Step4/执行链（当前只允许 none）")
    cost = cost if cost is not None else cost_model(symbol)
    if pending_timeout_min is None:
        pending_timeout_min = int(_profile.active_profile(cfg).get("pending_timeout_minutes", 120))
    cost_hash = keys.canon_hash(cost)
    candidates = []
    read_key = ""
    for s in strategies:
        ident = strategy_identity(s)
        mode = str(read_mode_override or s.get("read_mode") or "none")
        support = s.get("read_support")
        if support is not None and mode not in support:
            raise ValueError(f"{symbol}/{s.get('release')}: read_mode={mode} 不被 read_support={support} 支持")
        res = decide(observation, s, cost, int(pending_timeout_min), read_record=read_record, read_mode=mode)
        if res.get("observation_read_key"):
            read_key = str(res["observation_read_key"])
        ckey = keys.strategy_decision_key(str(observation.get("key") or ""), str(s.get("strategy") or ""),
                                          ident["strategy_hash"], res["read_mode"],
                                          res.get("observation_read_key") or "", ident["risk_hash"], cost_hash)
        candidates.append({"release": s.get("release"), "strategy": s.get("strategy"), "priority": int(s.get("priority", 0)),
                           "branch": res["branch"], "decision": res["decision"], "risk": res["risk"],
                           "read_mode": res["read_mode"], "read_used": bool(res["read_used"]),
                           "observation_read_key": res.get("observation_read_key"),
                           "strategy_hash": ident["strategy_hash"], "risk_hash": ident["risk_hash"],
                           "decision_key": ckey})
    ordered, selected, suppressed = select_portfolio_candidates(candidates)
    bh = portfolio_binding_hash(strategies, portfolio, cost=cost, pending_timeout_min=int(pending_timeout_min))
    pkey = keys.portfolio_decision_key(str(observation.get("key") or ""), bh, read_key)
    payload: Dict[str, Any] = {
        "key": pkey, "stage": STAGE, "schema": SCHEMA,
        "symbol": symbol, "ts": ts,
        "stateless": True,
        "observation_key": observation.get("key"),
        "observation_ref": f"observation/{keys.ts_name(ts)}_{observation.get('key')}.json",
        "portfolio": {"max_positions": 1, "selection": "priority", "binding_hash": bh,
                      "strategies": [{"release": c["release"], "strategy": c["strategy"], "priority": c["priority"],
                                      "read_mode": c["read_mode"], "strategy_hash": c["strategy_hash"]}
                                     for c in ordered]},
        "candidates": ordered,
        "selected": _selected_view(selected),
        "suppressed_by_priority": suppressed,
        "config_hashes": {"binding": bh, "cost": cost_hash},
        "cost_model": cost, "pending_timeout_min": int(pending_timeout_min),
        "created_at": keys.now_iso(),
    }
    if write:
        artifacts.write_artifact(STAGE, symbol, ts, pkey, payload, cfg)
    return payload
