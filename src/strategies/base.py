"""策略插件契约（Step 4：热插拔策略）。

每个策略 = 独立目录（`src/strategies/<name>/strategy.py` 定义 `class Strategy`）
+ 独立配置（`config/strategies/<name>/config.yaml`）。策略消费市场信息
（`MarketContext` = 原始数据 + 蒸馏特征 + LLM 读盘），产出恰好 1 个 `Action`。
"""
from __future__ import annotations

import ast
import hashlib
import importlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

import yaml

from src.pipeline.data import RawMarketData
from src.pipeline.distill import FeaturePack
from src.pipeline.read import MarketRead
from src.utils.path_utils import resolve_project_root

LONG = "LONG"
SHORT = "SHORT"


@dataclass
class MarketContext:
    """策略输入：同一份市场信息，所有策略共享。"""

    symbol: str
    raw: RawMarketData
    features: FeaturePack
    read: MarketRead


@dataclass
class OrderPlan:
    direction: str      # "LONG" | "SHORT"
    kind: str           # "limit" | "market"
    entry: float
    tp: float
    sl: float

    @property
    def rr(self) -> float:
        risk = abs(self.entry - self.sl)
        return abs(self.tp - self.entry) / risk if risk > 0 else 0.0


def order_dict(order: "OrderPlan") -> dict:
    """OrderPlan → 可序列化 dict（显式带计算属性 rr）。"""
    return {
        "direction": order.direction, "kind": order.kind,
        "entry": order.entry, "tp": order.tp, "sl": order.sl,
        "rr": round(order.rr, 4),
    }


@dataclass
class Action:
    """策略输出：一个订单方案，或 HOLD。"""

    strategy_id: str
    direction: Optional[str] = None
    order: Optional[OrderPlan] = None
    reference_price: Optional[float] = None   # 决策时的现价（entry 相对它算距离）
    strategy_version: str = ""      # 产出该 action 的策略内容 hash（进化归因用）
    meta: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_hold(self) -> bool:
        return self.order is None or self.direction is None

    @staticmethod
    def hold(strategy_id: str, reason: str = "") -> "Action":
        return Action(strategy_id=strategy_id, meta={"reason": reason})


@runtime_checkable
class Strategy(Protocol):
    id: str
    def evaluate(self, ctx: MarketContext) -> Action: ...


def _strategy_dir(name: str) -> Path:
    return Path(resolve_project_root()) / "config" / "strategies" / name


def load_strategy_config(name: str) -> dict:
    path = _strategy_dir(name) / "config.yaml"
    if not path.exists():
        raise FileNotFoundError(f"策略 {name} 缺少配置: {path}")
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _hash_files(paths: List[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        if path.exists():
            digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def _hash_text(parts: List[str]) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
    return digest.hexdigest()[:12]


def strategy_hash(name: str) -> str:
    """策略身份 = 逻辑(AST，忽略注释/格式) + 配置值(YAML 解析，忽略注释) 的 hash。

    用解析后的内容而不是原始字节：改注释/空行不应让 strategy_version 变化
    （否则 audit 指纹会误判为"输入已变"）。
    """
    root = Path(resolve_project_root())
    code = ""
    code_path = root / "src" / "strategies" / name / "strategy.py"
    if code_path.exists():
        src = code_path.read_text(encoding="utf-8")
        try:
            code = ast.dump(ast.parse(src))
        except SyntaxError:
            code = src
    cfg = ""
    cfg_path = root / "config" / "strategies" / name / "config.yaml"
    if cfg_path.exists():
        raw = cfg_path.read_text(encoding="utf-8")
        try:
            cfg = json.dumps(yaml.safe_load(raw) or {}, sort_keys=True, default=str)
        except Exception:
            cfg = raw
    return _hash_text([code, cfg])


def system_version() -> str:
    """共享底座版本：蒸馏清单 + 读盘 prompt + 策略契约。"""
    root = Path(resolve_project_root())
    return _hash_files([
        root / "config" / "distill.yaml",
        root / "config" / "prompts" / "market_read.md",
        root / "src" / "strategies" / "base.py",
    ])


def load_strategy(name: str) -> Strategy:
    cfg = load_strategy_config(name)
    if cfg.get("enabled", True) is False:
        raise ValueError(f"策略 {name} 已被配置禁用")
    module = importlib.import_module(f"src.strategies.{name}.strategy")
    cls = getattr(module, "Strategy")
    strategy = cls(cfg)
    strategy.version = strategy_hash(name)
    return strategy


def load_strategies(names: List[str]) -> List[Strategy]:
    if not names:
        raise ValueError("至少需要启用一个策略（--strategies）")
    return [load_strategy(n) for n in names]
