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


def symbol_strategy_overrides_path(name: str, symbol: str) -> Path:
    """LEGACY per-symbol 覆盖路径：``config/strategies/<name>/symbols/<SYMBOL>.yaml``（新布局见 ``overrides/<SYMBOL>.yaml`` 的 overrides.strategy）。"""
    return _strategy_dir(name) / "symbols" / f"{str(symbol).upper()}.yaml"


def load_symbol_strategy_overrides(name: str, symbol: Optional[str] = None) -> dict:
    """该 symbol 的策略参数覆盖（只含差异键）；无文件 → {}。"""
    if not symbol:
        return {}
    path = symbol_strategy_overrides_path(name, symbol)
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data if isinstance(data, dict) else {}


def load_strategy_config(name: str, symbol: Optional[str] = None) -> dict:
    """策略生效配置 = 全局 ``config.yaml`` ⊕ ``symbols/<SYMBOL>.yaml``（浅合并；symbol 覆盖优先）。

    ``symbol=None`` → 只读全局默认（新 symbol 的默认值 / 兼容旧调用）。
    """
    path = _strategy_dir(name) / "config.yaml"
    if not path.exists():
        raise FileNotFoundError(f"策略 {name} 缺少配置: {path}")
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    # Timeframe Profile defaults（legacy 无覆盖 → 不变）；放在 symbol override 之前（最具体赢）
    from src.pipeline import profile as _profile
    prof = _profile.active_profile()
    pov = (prof.get("strategy_defaults") or prof.get("strategy_overrides") or {}).get(name) or {}
    if pov:
        cfg = {**cfg, **pov}
    # 兼容层：旧 config/strategies/<name>/symbols/<SYM>.yaml；新布局 override.strategy 最具体
    if symbol:
        ov = load_symbol_strategy_overrides(name, symbol)
        if ov:
            cfg = {**cfg, **ov}
        from src.pipeline.overrides import resolve_override
        ov2 = resolve_override(name, symbol, "strategy")
        if ov2:
            cfg = {**cfg, **ov2}
    return cfg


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


def strategy_hash(name: str, symbol: Optional[str] = None) -> str:
    """策略身份 = 逻辑(AST，忽略注释/格式) + **生效配置**（全局 ⊕ 该 symbol 覆盖，YAML 解析）的 hash。

    - 无 symbol 覆盖时与旧版完全一致（``{**global, **{}} == global``）→ 现有 read/decision/audit 不失效；
    - 该 symbol 有覆盖（``overrides/<SYMBOL>.yaml`` 的 overrides.strategy；legacy ``symbols/<SYM>.yaml`` 仍兼容）→ 只有该 symbol 的版本变；
    - 用解析后的内容而不是原始字节：改注释/空行不应让 strategy_version 变化。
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
            merged = yaml.safe_load(raw) or {}
            # 与 load_strategy_config 同顺序：global < profile defaults < legacy symbol < new override.strategy
            from src.pipeline import profile as _profile
            prof = _profile.active_profile()
            pov = (prof.get("strategy_defaults") or prof.get("strategy_overrides") or {}).get(name) or {}
            if pov:
                merged = {**merged, **pov}
            if symbol:
                ov = load_symbol_strategy_overrides(name, symbol)
                if ov:
                    merged = {**merged, **ov}
                from src.pipeline.overrides import resolve_override
                ov2 = resolve_override(name, symbol, "strategy")
                if ov2:
                    merged = {**merged, **ov2}
            cfg = json.dumps(merged, sort_keys=True, default=str)
        except Exception:
            cfg = raw
    extra = []
    # 策略 prompt（config.prompt 指定 or 默认 prompt.md；相对策略目录）：进 strategy_hash；无 prompt 时保持旧公式
    try:
        _ptxt = load_strategy_prompt(name, symbol)
    except Exception:
        _ptxt = ""
    if _ptxt:
        extra.append(_ptxt)
    # 说明：strategy_hash 只覆盖「策略逻辑+策略参数+策略 prompt+profile」；
    # execution/exit 的 override 由 audit_params_hash/exit_policy_hash 捕获，避免改 exit 导致 decision key 变化。
    return _hash_text([code, cfg, *extra])


def system_version() -> str:
    """共享底座版本：当前 profile 的蒸馏清单 + 读盘 prompt + 策略契约。"""
    from src.pipeline import profile as _profile
    root = Path(resolve_project_root())
    prof = _profile.active_profile()
    return _hash_files([
        root / prof["distill_path"],
        root / (prof.get("prompt_path") or "config/prompts/market_read.md"),
        root / "src" / "strategies" / "base.py",
    ])


def strategy_kind(name: str, symbol: Optional[str] = None) -> str:
    """策略类型（strategy bundle 声明）：rule（默认）| classifier | llm；未知值报错。"""
    kind = str(load_strategy_config(name, symbol).get("kind") or "rule").strip().lower()
    if kind not in ("rule", "classifier", "llm"):
        raise ValueError(f"策略 {name} 的 kind 非法: {kind!r}（允许 rule|classifier|llm）")
    return kind


def load_strategy_prompt(name: str, symbol: Optional[str] = None) -> str:
    """读策略 bundle 的 prompt 文本（config `prompt:` 指定相对策略目录的路径；缺省 `prompt.md`；无 → ""）。

    安全：只允许策略目录内的相对路径（禁止绝对路径 / .. 逃逸）。
    """
    cfg = load_strategy_config(name, symbol)
    rel = str(cfg.get("prompt") or "prompt.md").strip()
    sdir = (Path(resolve_project_root()) / "config" / "strategies" / name).resolve()
    p = (sdir / rel).resolve()
    try:
        p.relative_to(sdir)
    except ValueError:
        raise ValueError(f"策略 {name} 的 prompt 路径必须位于策略目录内: {rel!r}")
    if not p.is_file():
        return ""
    return p.read_text(encoding="utf-8")


def load_strategy(name: str, symbol: Optional[str] = None) -> Strategy:
    cfg = load_strategy_config(name, symbol)
    if cfg.get("enabled", True) is False:
        raise ValueError(f"策略 {name} 已被配置禁用（symbol={symbol or 'global'}）")
    module = importlib.import_module(f"src.strategies.{name}.strategy")
    cls = getattr(module, "Strategy")
    strategy = cls(cfg)
    strategy.version = strategy_hash(name, symbol)
    return strategy


def load_strategies(names: List[str], symbol: Optional[str] = None) -> List[Strategy]:
    if not names:
        raise ValueError("至少需要启用一个策略（--strategy）")
    return [load_strategy(n, symbol) for n in names]
