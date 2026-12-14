"""每标的执行参数（新链）：config/symbols/<SYMBOL>.yaml。

- 精度/数量/滑点缓冲（执行层）；
- exit_policy 覆盖（缺省用 config/execution.yaml 的默认值）；
- 未来可扩展 per-symbol 策略参数。
"""
from __future__ import annotations

from pathlib import Path
from typing import List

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
    return Path(resolve_project_root()) / "config" / "symbols"


def symbol_config_path(symbol: str) -> Path:
    return _symbols_dir() / f"{symbol}.yaml"


def load_symbol_config(symbol: str) -> dict:
    """读该标的的配置；文件缺失时返回默认值（symbol 字段总是存在）。"""
    path = symbol_config_path(symbol)
    data = {}
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {"symbol": symbol, **DEFAULTS, **data}


def all_symbols() -> List[str]:
    directory = _symbols_dir()
    return sorted(p.stem for p in directory.glob("*.yaml")) if directory.exists() else []


def executor_cfg(symbol: str):
    """把标的配置转成执行层参数（ExecutorCfg）。"""
    from src.execution.guardian_adapter import ExecutorCfg

    cfg = load_symbol_config(symbol)
    return ExecutorCfg(
        precision_qty=int(cfg["precision_qty"]),
        min_order_qty=float(cfg["min_order_qty"]),
        sl_slippage_buffer=float(cfg["sl_slippage_buffer"]),
    )
