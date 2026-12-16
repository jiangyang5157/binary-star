"""Step 1/2 的数据模型与系统配置（策略无关）。

采集/落盘/窗口切片在 ``src/store/history.py``（history 是唯一 raw store）；
这里只保留共用的 ``Candle`` / ``RawMarketData`` 数据模型与 ``load_system_config``。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional

import yaml

from src.utils.path_utils import resolve_project_root


@dataclass
class Candle:
    """Pipeline 自己的标准化 K 线（与交易所模型解耦）。"""

    open_time: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    close_time: int
    quote_volume: Optional[float] = None
    trades: Optional[int] = None
    taker_buy_base: Optional[float] = None
    taker_buy_quote: Optional[float] = None


@dataclass
class RawMarketData:
    """一个窗口的原始底座（klines + derived）——蒸馏的输入。"""

    symbol: str
    collected_at: str
    macro: List[Candle]                 # 宏观周期 K 线（已收盘）
    micro: List[Candle]                 # 微观周期 K 线（已收盘）
    liquidations: List[Any] = field(default_factory=list)
    open_interest: List[Any] = field(default_factory=list)
    long_short_ratio: List[Any] = field(default_factory=list)
    funding_rate: List[Any] = field(default_factory=list)


def load_system_config(path: str = "config/system.yaml") -> dict:
    root = resolve_project_root()
    with open(os.path.join(root, path), encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    if "data" not in cfg:
        raise ValueError("system.yaml 缺少 data 段")
    if path == "config/system.yaml":
        from src.pipeline import profile as _profile
        cfg = _profile.apply_profile_overrides(cfg)
    return cfg


def symbol_root(symbol: str, cfg: dict) -> Path:
    """``<data.root>/<SYMBOL>/``（与 store.paths.symbol_dir 一致）。"""
    from src.store.paths import symbol_dir

    return symbol_dir(symbol, cfg)
