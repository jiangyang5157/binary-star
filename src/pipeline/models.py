"""Pipeline 的轻量数据模型（不引入绘图等重型依赖）。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class TimeframeSnapshot:
    """单个周期的快照产物。"""

    interval: str
    png_path: Optional[str]
    text: str


@dataclass
class SnapshotBundle:
    """Step 2.5 输出：两个周期的快照。"""

    symbol: str
    generated_at: str
    macro: TimeframeSnapshot
    micro: TimeframeSnapshot
