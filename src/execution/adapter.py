"""执行适配器：把 Step 5 选出的 Action(OrderPlan) 映射到现有 order_executor。

- `preview_execution()`：只做映射 + 校验 + 预估数量，不触碰交易所（dry-run）；
- `submit()`：dry_run=True 时返回预览；False 时才调用
  `MarginOrderExecutor.sync_with_opinion(...)` 真正下单。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

from src.strategies.base import Action


@dataclass
class ExecutionPreview:
    symbol: str
    strategy_id: str
    strategy_version: str
    ready: bool
    status: str                      # "dry_run" | "submitted" | "rejected"
    reason: str = ""
    direction: Optional[str] = None
    kind: Optional[str] = None
    entry: Optional[float] = None
    tp: Optional[float] = None
    sl: Optional[float] = None
    rr: Optional[float] = None
    qty: Optional[float] = None
    order_id: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def preview_execution(action: Optional[Action], symbol: str,
                      balance: Optional[float] = None,
                      risk_per_trade: Optional[float] = None,
                      taker_fee: Optional[float] = None) -> ExecutionPreview:
    """把 Action 映射成执行预览（不触碰交易所）。"""
    base = dict(symbol=symbol,
                strategy_id=getattr(action, "strategy_id", ""),
                strategy_version=getattr(action, "strategy_version", ""))
    if action is None or action.is_hold or action.order is None:
        return ExecutionPreview(**base, ready=False, status="rejected",
                                reason=(action.meta.get("reason") if action else "no action") or "hold")

    order = action.order
    qty = None
    if balance and risk_per_trade and taker_fee is not None:
        effective = abs(order.entry - order.sl) + 2 * taker_fee * order.entry
        if effective > 0:
            qty = round(balance * risk_per_trade / effective, 8)

    return ExecutionPreview(
        **base, ready=True, status="dry_run",
        direction=order.direction, kind=order.kind,
        entry=order.entry, tp=order.tp, sl=order.sl, rr=round(order.rr, 4), qty=qty,
    )


def submit(action: Optional[Action], symbol: str, executor: Any = None,
           dry_run: bool = True, balance: Optional[float] = None,
           risk_per_trade: Optional[float] = None,
           taker_fee: Optional[float] = None) -> ExecutionPreview:
    """dry_run=False 且 preview.ready 时才真正下单。"""
    preview = preview_execution(action, symbol, balance, risk_per_trade, taker_fee)
    if dry_run or not preview.ready:
        return preview
    if executor is None:
        raise ValueError("submit(dry_run=False) 需要传入 executor")
    order_id = executor.sync_with_opinion(
        symbol, preview.direction, preview.entry, preview.tp, preview.sl)
    preview.order_id = order_id
    preview.status = "submitted"
    return preview
