"""Audit-key cost/params helpers (0-LLM legacy exit-policy removed; key values preserved)."""
from __future__ import annotations

from typing import Optional

import yaml

from src.utils.path_utils import resolve_project_root


def taker_fee_rate(path: str = "config/execution.yaml") -> float:
    from pathlib import Path
    p = Path(resolve_project_root()) / path
    cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {} if p.exists() else {}
    return float(cfg.get("taker_fee_rate", 0.001) or 0.0)


def cost_model(symbol: str, path: str = "config/execution.yaml") -> dict:
    """Canonical execution cost model: taker/maker fee + sl_slippage_buffer + execution_symbol."""
    from src.pipeline.symbol_config import execution_symbol_for, instrument_base
    base = instrument_base(symbol) or {}
    default_taker = taker_fee_rate(path)
    taker = float(base["taker_fee_rate"]) if base.get("taker_fee_rate") is not None else default_taker
    maker = float(base["maker_fee_rate"]) if base.get("maker_fee_rate") is not None else taker
    slip = float(base.get("sl_slippage_buffer") or 0.0)
    return {
        "taker_fee_rate": taker,
        "maker_fee_rate": maker,
        "sl_slippage_buffer": slip,
        "execution_symbol": execution_symbol_for(symbol),
    }


def audit_cost_params(symbol: Optional[str] = None, path: str = "config/execution.yaml", strategy: Optional[str] = None):
    from src.pipeline.symbol_config import load_symbol_config
    if symbol:
        cm = cost_model(symbol, path=path)
        fee = float(cm["taker_fee_rate"])
        buf = float(load_symbol_config(str(symbol).upper(), strategy).get("sl_slippage_buffer", cm["sl_slippage_buffer"]) or 0.0)
        return fee, buf
    return taker_fee_rate(path), 0.0


def audit_params(symbol: Optional[str] = None, strategy: Optional[str] = None) -> dict:
    from src.pipeline import profile as _profile
    fee, buf = audit_cost_params(symbol, strategy=strategy)
    maker = cost_model(symbol)["maker_fee_rate"] if symbol else fee
    prof = _profile.active_profile()
    return {"taker_fee_rate": fee, "maker_fee_rate": maker, "fee_per_side": True, "sl_slippage_buffer": buf,
            "pending_timeout_minutes": float(prof["pending_timeout_minutes"]),
            "fill_window": 8,  # legacy fill_window is part of the hash for old selected audits; live no pending fill window
            "profile": prof["key_profile"], "profile_hash": prof["profile_hash"]}
