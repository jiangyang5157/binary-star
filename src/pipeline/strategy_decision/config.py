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
    sid = str(cfg.get("strategy") or "")
    if sid not in ("vp_regime", "ema_trend", "squeeze_breakout"):
        raise ValueError("strategy_decision.strategy 只能是 vp_regime|ema_trend|squeeze_breakout")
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
    if sid == "vp_regime":
        br = cfg.get("branches") or {}
        for name in ("trend", "range"):
            b = br.get(name)
            if not isinstance(b, dict):
                raise ValueError(f"strategy_decision.branches.{name} 缺失")
            if not isinstance(b.get("enabled", True), bool):
                raise ValueError(f"strategy_decision.branches.{name}.enabled 必须是 bool")
    elif sid == "ema_trend":
        ep = cfg.get("ema_trend")
        if not isinstance(ep, dict):
            raise ValueError("strategy_decision.ema_trend 缺失")
        for k in ("fast", "slow", "trend"):
            if int(ep.get(k) or 0) not in (8, 21, 55, 200):
                raise ValueError(f"strategy_decision.ema_trend.{k} 必须是 8|21|55|200")
        if not (int(ep["fast"]) < int(ep["slow"]) < int(ep["trend"])):
            raise ValueError("ema_trend 需要 fast < slow < trend")
        if float(ep.get("atr_stop", 0) or 0) <= 0 or float(ep.get("target_r", 0) or 0) <= 0:
            raise ValueError("ema_trend atr_stop/target_r 必须为正")
        if str(ep.get("order_type") or "market") != "market":
            raise ValueError("ema_trend 目前只支持 order_type=market")
        if str(ep.get("allow_side") or "both") not in ("both", "long", "short"):
            raise ValueError("ema_trend.allow_side 必须是 both|long|short")
        _mn = float(ep.get("min_adx", 0) or 0); _mx = float(ep.get("max_adx", 0) or 0)
        if _mn < 0 or _mx < 0 or (_mx and _mx < _mn):
            raise ValueError("ema_trend min_adx/max_adx 无效（max_adx 为 0 关闭）")
    else:  # squeeze_breakout
        sp = cfg.get("squeeze_breakout")
        if not isinstance(sp, dict):
            raise ValueError("strategy_decision.squeeze_breakout 缺失")
        if not (0 <= float(sp.get("max_bandwidth_percentile", 20)) <= 100):
            raise ValueError("squeeze_breakout.max_bandwidth_percentile 应在 0..100")
        if float(sp.get("atr_stop", 0) or 0) <= 0 or float(sp.get("target_r", 0) or 0) <= 0:
            raise ValueError("squeeze_breakout atr_stop/target_r 必须为正")
        if str(sp.get("order_type") or "market") != "market":
            raise ValueError("squeeze_breakout 目前只支持 order_type=market")
    return cfg


def cost_model(symbol: str) -> dict:
    """成本口径：taker fee（execution.yaml）+ 品种 sl_slippage_buffer（instruments.yaml 绝对价格）。"""
    from src.execution.exit_policy import taker_fee_rate
    from src.pipeline.symbol_config import instrument_base
    slip = float((instrument_base(symbol) or {}).get("sl_slippage_buffer") or 0.0)
    return {"taker_fee_rate": float(taker_fee_rate()), "sl_slippage_buffer": slip}
