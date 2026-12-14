"""Step 5 — 本地仲裁：多个策略 Action → 选一个订单。

规则（owner 定）：
  1. 方向必须对齐 Step 3 的 micro 方向（反向丢弃）；
  2. 丢弃 HOLD；
  3. 按 RR 降序取第一。
不做全局风控/复合评分——每个策略在 Step 4 已自校验。
"""
from __future__ import annotations

from typing import List, Optional

from src.pipeline.read import MarketRead
from src.strategies.base import LONG, SHORT, Action


def read_direction(read: MarketRead) -> Optional[str]:
    """Step 3 的 micro 动作 → 方向（HOLD 返回 None）。"""
    micro = (read.micro or "").upper()
    if micro.startswith("LONG"):
        return LONG
    if micro.startswith("SHORT"):
        return SHORT
    return None


def arbitrate(actions: List[Action], read: MarketRead) -> Optional[Action]:
    """方向过滤 → 丢 HOLD → RR 降序取第一；无候选返回 None。"""
    direction = read_direction(read)
    if direction is None:
        return None
    candidates = [
        action for action in actions
        if action is not None
        and not action.is_hold
        and action.direction == direction
        and action.order is not None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda action: action.order.rr)
