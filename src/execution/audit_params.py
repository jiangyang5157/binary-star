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
    """Canonical execution cost model: taker_fee_rate (execution.yaml) + sl_slippage_buffer (instruments.yaml)."""
    from src.pipeline.symbol_config import instrument_base
    fee = taker_fee_rate(path)
    slip = float((instrument_base(symbol) or {}).get("sl_slippage_buffer") or 0.0)
    return {"taker_fee_rate": fee, "sl_slippage_buffer": slip}


def audit_cost_params(symbol: Optional[str] = None, path: str = "config/execution.yaml", strategy: Optional[str] = None):
    from src.pipeline.symbol_config import load_symbol_config
    fee = taker_fee_rate(path)
    buf = float(load_symbol_config(str(symbol).upper(), strategy).get("sl_slippage_buffer", 0.0) or 0.0) if symbol else 0.0
    return fee, buf


def audit_params(symbol: Optional[str] = None, strategy: Optional[str] = None) -> dict:
    from src.pipeline import profile as _profile
    fee, buf = audit_cost_params(symbol, strategy=strategy)
    prof = _profile.active_profile()
    return {"taker_fee_rate": fee, "fee_per_side": True, "sl_slippage_buffer": buf,
            "pending_timeout_minutes": float(prof["pending_timeout_minutes"]),
            "fill_window": 8,  # legacy fill_window is part of the hash for old selected audits; live no pending fill window
            "profile": prof["key_profile"], "profile_hash": prof["profile_hash"]}
