"""执行门控（Gate）：决定"何时值得跑一次 pipeline 决策"。

最小正确设计：pipeline 的输入是**已收盘蜡烛**的特征，所以输出只在新蜡烛收盘时变化
→ 决策按 `interval_minutes`（默认 15m，等于微周期）触发，而不是每个 tick 都跑。
零 LLM 成本：只用时间判断。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class GateConfig:
    interval_minutes: float = 15.0     # 决策间隔（优先由 profile/manifest 决定；见 live_runner）
    min_interval_minutes: float = 5.0  # 两次决策的最短间隔（防抖）


class ExecutionGate:
    """时间驱动的决策门控。"""

    def __init__(self, interval_minutes: float = 15.0, min_interval_minutes: float = 5.0):
        self.interval_ms = int(interval_minutes * 60_000)
        self.min_interval_ms = int(min_interval_minutes * 60_000)
        self.last_decision_ms: Optional[int] = None

    def should_decide(self, now_ms: int) -> bool:
        if self.interval_ms <= 0:
            return True
        if self.last_decision_ms is None:
            return True
        if now_ms - self.last_decision_ms < self.min_interval_ms:
            return False
        # 跨过了一个新的 interval 边界（新蜡烛收盘）
        return (now_ms // self.interval_ms) != (self.last_decision_ms // self.interval_ms)

    def mark_decided(self, now_ms: int) -> None:
        self.last_decision_ms = now_ms
