"""标的注册表与执行/exit 基线（A′）：`config/instruments.yaml` + per-strategy overrides。

- 品种/执行基线：`config/instruments.yaml`（symbol 列表 + precision/min_qty/slippage/exit_policy）；
- per-strategy 覆盖：`config/strategies/<name>/overrides/<SYMBOL>.yaml` 的 `overrides.execution`；
- 兼容层：旧 `config/symbols/<SYMBOL>.yaml` 仍读取（legacy fallback；无文件时不影响）。
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import yaml

from src.utils.path_utils import resolve_project_root

DEFAULTS = {
    "precision_qty": 3,
    "precision_price": 1,
    "min_order_qty": 0.001,
    "sl_slippage_buffer": 0.0,
    "net_qty_tolerance": 0.0001,
}


def _symbols_dir() -> Path:
    """legacy per-symbol 目录（兼容期仍读；P1 迁移后移除）。"""
    return Path(resolve_project_root()) / "config" / "symbols"


def instruments_path() -> Path:
    return Path(resolve_project_root()) / "config" / "instruments.yaml"


def symbol_config_path(symbol: str) -> Path:
    """legacy per-symbol 路径（兼容读写/旧测试）；新布局用 instruments.yaml + strategy overrides。"""
    return _symbols_dir() / f"{symbol}.yaml"


def load_instruments() -> dict:
    """读单一 instruments.yaml 注册表 → {symbol: {...}}（缺失 → {}）。"""
    path = instruments_path()
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    syms = data.get("symbols") or {}
    return {str(k).upper(): dict(v or {}) for k, v in syms.items()}


def instrument_base(symbol: str) -> dict:
    """品种基线：DEFAULTS ⊕ instruments.yaml[symbol]。"""
    reg = load_instruments()
    return {"symbol": str(symbol).upper(), **DEFAULTS, **reg.get(str(symbol).upper(), {})}


def load_symbol_config(symbol: str, strategy: Optional[str] = None) -> dict:
    """该标的生效执行配置：instruments 基线 ⊕ legacy symbols 文件 ⊕ strategy override.execution。

    - ``strategy=None`` → 与原行为一致（legacy symbols 覆盖 instruments；无 strategy override）。
    - strategy 给出 → 叠加 ``strategies/<strategy>/overrides/<SYMBOL>.yaml`` 的 execution/exit_policy domain。
    """
    from src.pipeline.overrides import _deep_merge, resolve_override

    sym = str(symbol).upper()
    data = instrument_base(sym)
    legacy_path = symbol_config_path(sym)
    if legacy_path.exists():
        legacy = yaml.safe_load(legacy_path.read_text(encoding="utf-8")) or {}
        data = {**data, **legacy}
    if strategy:
        ex = resolve_override(strategy, sym, "execution")
        if ex:
            data = {**data, **ex}
        ep = resolve_override(strategy, sym, "exit_policy")
        if ep and isinstance(ep, dict):
            data["exit_policy"] = _deep_merge(data.get("exit_policy") or {}, ep)
    return {"symbol": sym, **data}


def all_symbols() -> List[str]:
    """symbol universe = config/instruments.yaml 注册表 ∪ legacy config/symbols/*.yaml（兼容）。"""
    syms = set(load_instruments().keys())
    directory = _symbols_dir()
    if directory.exists():
        syms |= {p.stem.upper() for p in directory.glob("*.yaml")}
    return sorted(syms)


def executor_cfg(symbol: str, strategy: Optional[str] = None):
    """把标的配置转成执行层参数（ExecutorCfg）。"""
    from src.execution.guardian_adapter import ExecutorCfg

    cfg = load_symbol_config(symbol, strategy)
    return ExecutorCfg(
        precision_qty=int(cfg["precision_qty"]),
        min_order_qty=float(cfg["min_order_qty"]),
        sl_slippage_buffer=float(cfg["sl_slippage_buffer"]),
    )

def effective_exit_values(root: Optional[Path] = None, symbol: str = "", strategy: Optional[str] = None) -> dict:
    """该 symbol 的 exit 生效值（调试/旧测试用；与 load_exit_policy 同口径，不依赖进程 cwd）。

    层：execution.yaml 默认 ⊕ instruments.exit_policy ⊕ legacy config/symbols（兼容）⊕ strategy override.exit_policy。
    """
    root = Path(root) if root is not None else Path(resolve_project_root())

    def _load(pth: Path) -> dict:
        return (yaml.safe_load(pth.read_text(encoding="utf-8")) if pth.exists() else {}) or {}

    def _norm(ep: dict) -> dict:
        d = dict(ep or {}); tr = dict(d.get("trail") or {}) if isinstance(d.get("trail"), dict) else {}
        if "trail_start_r" in d: tr["start_r"] = d.pop("trail_start_r")
        if "trail_distance_r" in d: tr["distance_r"] = d.pop("trail_distance_r")
        if tr: d["trail"] = tr
        return d

    def _deep(a: dict, b: dict) -> dict:
        out = dict(a)
        for k, v in b.items():
            out[k] = _deep(out.get(k) or {}, v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
        return out
    ex = _norm(_load(root / "config" / "execution.yaml").get("exit_policy") or {})
    inst = (_load(root / "config" / "instruments.yaml").get("symbols") or {}).get(str(symbol).upper()) or {}
    ep = _deep(ex, _norm(inst.get("exit_policy") or {}))
    ep = _deep(ep, _norm(_load(root / "config" / "symbols" / f"{symbol}.yaml").get("exit_policy") or {}))
    if strategy:
        ov = _load(root / "config" / "strategies" / strategy / "overrides" / f"{str(symbol).upper()}.yaml").get("overrides") or {}
        ep = _deep(ep, _norm(ov.get("exit_policy") or {}))
    trail = ep.get("trail") or {}
    return {"breakeven_r": float(ep.get("breakeven_r", 1.0)), "trail_start_r": float(trail.get("start_r", 1.0)),
            "trail_distance_r": float(trail.get("distance_r", 1.0)),
            "partial_tp": [(float(x["at_r"]), float(x["ratio"])) for x in (ep.get("partial_tp") or [])]}
