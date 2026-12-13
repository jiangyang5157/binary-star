"""Configuration holder for the deterministic Phase-1 risk/strategy layers.

Deterministic risk/regime configuration for the pipeline (geometry, veto, math).
That agent is gone; the deterministic layers (geometry / veto / math) only
consume ``regime`` and ``risk``, so the dataclass is exactly those two.
"""
from dataclasses import dataclass
from typing import Any

from src.config.sub_configs import RegimeConfig, RiskConfig


@dataclass(frozen=True, kw_only=True)
class BSAgentConfig:
    """Risk/strategy configuration used by geometry/veto/math layers."""
    regime: RegimeConfig
    risk: RiskConfig

    @classmethod
    def from_dict(cls, cfg: dict[str, Any]) -> "BSAgentConfig":
        """Assemble the deterministic-risk config from the global YAML."""
        from src.config.loader import load_regime_config, load_risk_config
        return cls(regime=load_regime_config(cfg), risk=load_risk_config(cfg))
