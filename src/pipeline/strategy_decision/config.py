"""Step4 strategy_decision 配置加载/校验 + cost model。"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml

from src.utils.path_utils import resolve_project_root

CONFIG_PATH = "config/strategy_decision.yaml"


def _root() -> Path:
    return Path(resolve_project_root())


def load_decision_config() -> dict:
    p = _root() / CONFIG_PATH
    cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return validate_decision_config(cfg)


def validate_decision_config(cfg: Optional[dict]) -> dict:
    if not isinstance(cfg, dict):
        raise ValueError("strategy_decision config 必须是 mapping")
    if int(cfg.get("schema") or 0) != 1:
        raise ValueError("strategy_decision.schema 必须为 1")
    if str(cfg.get("strategy") or "") != "vp_regime":
        raise ValueError("strategy_decision.strategy 目前只支持 vp_regime")
    if str(cfg.get("read_mode") or "") not in ("none", "required"):
        raise ValueError("strategy_decision.read_mode 必须是 none|required")
    rd = cfg.get("read") or {}
    mc = rd.get("min_confidence", 0.55)
    if not isinstance(mc, (int, float)) or not (0 <= float(mc) <= 1):
        raise ValueError("strategy_decision.read.min_confidence 应在 0..1")
    risk = cfg.get("risk") or {}
    for k in ("risk_pct", "min_sl_atr", "min_rr", "min_rr_net"):
        v = risk.get(k)
        if not isinstance(v, (int, float)) or float(v) <= 0:
            raise ValueError(f"strategy_decision.risk.{k} 必须是正数")
    br = cfg.get("branches") or {}
    for name in ("trend", "range"):
        b = br.get(name)
        if not isinstance(b, dict):
            raise ValueError(f"strategy_decision.branches.{name} 缺失")
        if not isinstance(b.get("enabled", True), bool):
            raise ValueError(f"strategy_decision.branches.{name}.enabled 必须是 bool")
    return cfg


def cost_model(symbol: str) -> dict:
    """成本口径：taker fee（execution.yaml）+ 品种 sl_slippage_buffer（instruments.yaml 绝对价格）。"""
    from src.execution.exit_policy import taker_fee_rate
    from src.pipeline.symbol_config import instrument_base
    slip = float((instrument_base(symbol) or {}).get("sl_slippage_buffer") or 0.0)
    return {"taker_fee_rate": float(taker_fee_rate()), "sl_slippage_buffer": slip}
