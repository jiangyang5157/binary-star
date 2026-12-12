"""Configuration holder for the deterministic Phase-1 risk/strategy layers.

Historically this lived next to an LLM ``CriticAgent``. That agent is gone; the
only fields the deterministic layers still consume are ``regime`` and ``risk``,
so the dataclass is reduced to exactly those.

Naming note: "critic" here refers to the risk-audit configuration namespace,
not to any LLM role.
"""
from dataclasses import dataclass
from typing import Any

from src.config.sub_configs import RegimeConfig, RiskConfig


@dataclass(frozen=True, kw_only=True)
class CriticConfig:
    """Risk/strategy configuration used by geometry/veto/math layers."""
    regime: RegimeConfig
    risk: RiskConfig

    @classmethod
    def from_dict(cls, cfg: dict[str, Any]) -> "CriticConfig":
        """Assemble the deterministic-risk config from the global YAML."""
        from src.config.loader import load_regime_config, load_risk_config
        return cls(regime=load_regime_config(cfg), risk=load_risk_config(cfg))
