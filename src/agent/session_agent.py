"""
Session Agent — the discrete market classifier (Phase 1).

In Phase 1 the LLM no longer proposes trade blueprints or prices. It only
emits a ``(direction, template)`` stance; the deterministic ``geometry_builder``
and ``veto_chain`` turn that into a trade (or NEUTRAL).

Terminology note: "Session" here refers to the LLM role; it is distinct from a
trading session (a position lifecycle) or a log file (session.log).
"""
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

from src.infrastructure.ai_client import AbstractAIClient
from src.agent.base_agent import BaseAgent, AgentConfig
from src.config.sub_configs import RegimeConfig, TemporalConfig, RiskConfig, AuditConfig, VisualConfig
from src.utils.path_utils import resolve_project_root
from src.utils.logger_utils import setup_logger
from src.utils.rate_limiter import CongestionController
from src.analyzer.regime_states import (
    compute_shared_regime_states,
    _format_states,
)
from src.utils.json_utils import compact_json
from src.analyzer.geometry_builder import DIRECTIONAL_TEMPLATES

# Initialize session-specific logger
logger = setup_logger(__name__, propagate=True)

CLASSIFIER_PROMPT_PATH = os.path.join(
    resolve_project_root(), "config", "prompts", "classifier.md",
)

@dataclass(frozen=True, kw_only=True)
class SessionConfig(AgentConfig):
    """Configuration for the classifier agent and the deterministic layers.

    Composed from logical sub-configs. "Session" refers to the LLM role
    (not a trading session, log file, or inference cycle).
    """
    regime: RegimeConfig
    temporal: TemporalConfig
    risk: RiskConfig
    audit: AuditConfig
    visual: VisualConfig
    strategy_intent: str
    macro_interval: str
    micro_interval: str
    instruction_literal: Optional[str] = None

    @classmethod
    def from_dict(cls, cfg: dict[str, Any], instruction_literal: Optional[str] = None) -> "SessionConfig":
        """Factory method to assemble a SessionConfig from the global YAML structure."""
        from src.config.loader import (
            load_regime_config, load_temporal_config, load_risk_config,
            load_audit_config, load_visual_config,
        )
        llm_cfg = cfg["llm"]
        provider = llm_cfg.get("active_provider", "gemini").lower()
        provider_cfg = llm_cfg.get(provider, {})
        sampling = cfg["analysis_window"]
        agent_cfg = cfg["llm"]["agents"]["session"]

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
            instruction_literal=instruction_literal,
        )

class SessionAgent(BaseAgent):
    """Discrete market classifier.

    Reads the market map and pre-computed regime states, then returns a
    normalised ``{direction, template, thesis}`` stance. It never produces
    prices; geometry is derived deterministically downstream.
    """

    def __init__(
        self,
        config: SessionConfig,
        ai_client: AbstractAIClient,
        api_timeout: int,
        retry_count: int,
        retry_multiplier: float,
        retry_min: int,
        retry_max: int,
        congestion_controller: Optional[CongestionController] = None
    ):
        """Standard constructor with dependency injection."""
        super().__init__(
            config=config,
            ai_client=ai_client,
            api_timeout=api_timeout,
            retry_count=retry_count,
            retry_multiplier=retry_multiplier,
            retry_min=retry_min,
            retry_max=retry_max,
            congestion_controller=congestion_controller
        )

    def classify(
        self,
        observation: Optional[Dict[str, Any]],
        symbol: str,
        visual_text: Optional[str] = None,
        system_instruction: Optional[str] = None,
        observation_json: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Phase 1 classifier: pick a discrete (direction, template) stance.

        The LLM is never asked for prices. Geometry is derived deterministically
        by ``geometry_builder`` from this stance. The returned dict is always
        normalised to a valid enum so a malformed response cannot leak through.
        """
        logger.info(f"[{symbol}] classifier stance")
        if not observation_json:
            if not observation:
                raise ValueError("Classifier: stance requested without market telemetry.")
            observation_json = compact_json(observation)

        regime_states = compute_shared_regime_states(observation, self.config.regime)
        context = {
            "observation_json": observation_json,
            "precomputed_regime_states": _format_states(regime_states),
            "strategy_intent": self.config.strategy_intent,
        }
        prompt = self._prepare_prompt(CLASSIFIER_PROMPT_PATH, **context)
        if visual_text:
            prompt = prompt + "\n\n" + visual_text

        result = self._execute_ai_cycle(
            payload=[prompt],
            temperature=0.0,
            agent_name="Session_Classifier",
            tools=None,
            system_instruction=system_instruction,
        )

        direction = str(result.get("direction", "NEUTRAL") or "NEUTRAL").strip().upper()
        if direction not in ("BULLISH", "BEARISH", "NEUTRAL"):
            logger.warning(
                "[%s] invalid classifier direction %r -> NEUTRAL", symbol, direction,
            )
            direction = "NEUTRAL"
        template = str(result.get("template", "none") or "none").strip().lower()
        if template not in DIRECTIONAL_TEMPLATES:
            template = "none"
        if direction == "NEUTRAL":
            template = "none"

        return {
            "direction": direction,
            "template": template,
            "thesis": str(result.get("thesis", ""))[:500],
            "raw": result,
        }


