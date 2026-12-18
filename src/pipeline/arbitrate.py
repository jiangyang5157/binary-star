# LEGACY（P3c）：跨策略仲裁（RR 最大）仅用于旧多策略 artifacts 的只读评估；单策略路径不使用。
"""Step 5 — 本地仲裁：多个策略 Action → 选一个订单。

规则（C：策略主导方向）：
  1. 丢弃 HOLD / 无订单；
  2. 按 RR 降序取第一。
方向由各策略的 Action 自带（策略内部用 read.macro 做域门控、自校验）；
read.micro 不再作为全局方向过滤——趋势策略用它当入场触发，震荡策略可以忽略它。
不做全局风控/复合评分——每个策略在 Step 4 已自校验。
"""
from __future__ import annotations

from typing import List, Optional

from src.pipeline.read import MarketRead
from src.strategies.base import LONG, SHORT, Action


def read_direction(read: MarketRead) -> Optional[str]:
    """micro 动作 → 方向（HOLD 返回 None）。保留给需要 micro 的策略/展示用。"""
    micro = (read.micro or "").upper()
    if micro.startswith("LONG"):
        return LONG
    if micro.startswith("SHORT"):
        return SHORT
    return None


def arbitrate(actions: List[Action]) -> Optional[Action]:
    """丢 HOLD → RR 降序取第一；无候选返回 None。"""
    candidates = [
        action for action in actions
        if action is not None and not action.is_hold and action.order is not None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda action: action.order.rr)
