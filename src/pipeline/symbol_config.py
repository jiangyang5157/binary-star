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
    "max_stablecoin_depeg_pct": 0.5,
}
SUPPORTED_EXECUTION_QUOTES: tuple[str, ...] = ("USDT", "FDUSD", "USDC")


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
    """品种基线：DEFAULTS ⊕ instruments.yaml[symbol]（亦支持按 execution_symbol 反查）。"""
    sym = str(symbol).upper()
    reg = load_instruments()
    entry = reg.get(sym)
    if entry is None:
        # Reverse-lookup when margin_client queries specs by execution_symbol (e.g. BTCFDUSD -> BTCUSDT)
        for k, v in reg.items():
            if str((v or {}).get("execution_symbol") or "").upper() == sym:
                entry = v
                break
    if entry is None:
        from src.utils.symbol_utils import split_symbol
        base, quote = split_symbol(sym)
        if base and quote != "USDT" and (base + "USDT") in reg:
            entry = reg[base + "USDT"]
    return {"symbol": sym, **DEFAULTS, **(entry or {})}


def validate_execution_symbol(symbol: str, execution_symbol: Optional[str]) -> str:
    """Validate optional USD-stablecoin execution pair override for a canonical data symbol."""
    from src.utils.symbol_utils import split_symbol

    data_sym = str(symbol).strip().upper()
    exec_sym = str(execution_symbol or data_sym).strip().upper()
    if exec_sym == data_sym:
        return data_sym
    data_base, _ = split_symbol(data_sym)
    matched_quote = next(
        (q for q in sorted(SUPPORTED_EXECUTION_QUOTES, key=len, reverse=True)
         if exec_sym.endswith(q) and len(exec_sym) > len(q)),
        None,
    )
    if matched_quote is None:
        raise ValueError(
            f"{data_sym}: unsupported execution_symbol quote in {exec_sym!r} "
            f"(supported USD stablecoins: {', '.join(SUPPORTED_EXECUTION_QUOTES)})"
        )
    exec_base = exec_sym[:-len(matched_quote)]
    if not data_base or exec_base != data_base:
        raise ValueError(
            f"{data_sym}: execution_symbol {exec_sym!r} base asset {exec_base!r} != {data_base!r}"
        )
    return exec_sym


def execution_symbol_for(symbol: str) -> str:
    """Return configured exchange execution symbol (defaults to canonical symbol, e.g. BTCUSDT)."""
    base = instrument_base(symbol)
    raw_exec = base.get("execution_symbol")
    return validate_execution_symbol(symbol, str(raw_exec) if raw_exec else None)


def max_stablecoin_depeg_pct_for(symbol: str) -> float:
    """Maximum tolerated stablecoin FX deviation (%) before failing closed on new entries."""
    base = instrument_base(symbol)
    val = float(base.get("max_stablecoin_depeg_pct", DEFAULTS["max_stablecoin_depeg_pct"]) or 0.5)
    return max(0.05, val)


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
