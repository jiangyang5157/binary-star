"""Configuration holder for the risk/strategy parameters used by the
deterministic Phase-1 flow (geometry builder, veto chain, math checker).

Historically this lived next to an LLM ``CriticAgent``. The critic LLM was
removed in Phase 1, but the config groupings it carried (regime / risk /
temporal / audit / visual + strategy intent) are still consumed by the
deterministic layers, so the dataclass is kept as a plain config bundle.

Naming note: "critic" here refers to the risk-audit configuration namespace,
not to any LLM role.
"""
import os
from dataclasses import dataclass
from typing import Any, Optional

from src.agent.base_agent import AgentConfig
from src.config.sub_configs import (
    RegimeConfig, TemporalConfig, RiskConfig, AuditConfig, VisualConfig,
)
from src.utils.path_utils import resolve_project_root


@dataclass(frozen=True, kw_only=True)
class CriticConfig(AgentConfig):
    """Risk/strategy configuration composed from logical sub-configs."""
    regime: RegimeConfig
    temporal: TemporalConfig
    risk: RiskConfig
    audit: AuditConfig
    visual: VisualConfig
    strategy_intent: str
    macro_interval: str
    micro_interval: str
    cvd_micro_lookback_candles: int
    instruction_literal: Optional[str] = None

    @classmethod
    def from_dict(cls, cfg: dict[str, Any], instruction_literal: Optional[str] = None) -> "CriticConfig":
        """Factory method to assemble a CriticConfig from the global YAML structure."""
        from src.config.loader import (
            load_regime_config, load_temporal_config, load_risk_config,
            load_audit_config, load_visual_config,
        )
        llm_cfg = cfg["llm"]
        provider = llm_cfg.get("active_provider", "gemini").lower()
        provider_cfg = llm_cfg.get(provider, {})
        sampling = cfg["analysis_window"]
        agent_cfg = cfg["llm"]["agents"]["critic"]

        return cls(
            model=str(provider_cfg.get("model")),
            model_temperature=float(agent_cfg["temperature"]),
            instruction_path=os.path.join(resolve_project_root(), agent_cfg["role_prompt"]),
            max_tool_iterations=int(cfg["llm"]["max_tool_iterations"]),
            reasoning_effort=agent_cfg.get("reasoning_effort"),
            regime=load_regime_config(cfg),
            temporal=load_temporal_config(cfg),
            risk=load_risk_config(cfg),
            audit=load_audit_config(cfg),
            visual=load_visual_config(cfg),
            strategy_intent=str(cfg.get("strategy_intent", "")),
            macro_interval=str(sampling["macro_context"]["time_interval"]),
            micro_interval=str(sampling["micro_context"]["time_interval"]),
            cvd_micro_lookback_candles=int(sampling["metric_windows"]["cvd_micro_lookback_candles"]),
            instruction_literal=instruction_literal,
        )
