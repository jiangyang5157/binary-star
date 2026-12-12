"""
Session Agent — the "Thesis" role in the Binary Star adversarial protocol.

Terminology note: "Session" in this module refers to the LLM agent role
(Session Analyst / Thesis proposer).  It is distinct from:
  - A trading session (a market position lifecycle)
  - A log file (session.log)
  - A single inference cycle (execute_session_cycle)

The Session Agent proposes trade blueprints; the Critic Agent audits them.
"""
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from src.infrastructure.ai_client import AbstractAIClient
from src.agent.base_agent import BaseAgent, AgentConfig
from src.config.sub_configs import RegimeConfig, TemporalConfig, RiskConfig, AuditConfig, VisualConfig
from src.utils.path_utils import resolve_project_root
from src.utils.logger_utils import setup_logger
from src.utils.rate_limiter import CongestionController
from src.analyzer.regime_states import (
    compute_shared_regime_states,
    compute_session_states,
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
    """Strategic configuration for the Session Analyst (the Thesis agent in Binary Star).

    Composed from logical sub-configs.  Note: "Session" refers to the LLM agent
    role (not a trading session, log file, or inference cycle).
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
    """The Session Analyst & Decision Engine.

    Responsible for transforming topographical telemetry into tactical trade blueprints.
    Operates in an iterative cycle managed by the Orchestrator:
    1. Planning (Temp 0.7): Generates/Refines directional hypotheses and parameterization.
       Higher creativity for exploring potential alpha.
    2. Synthesis (Temp 0.3): Hardens the plan against Critic adversarial feedback in the final round.
       Cold-logic mode enforces alignment with all physical constraints for survivability.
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

    def execute_session_cycle(
        self,
        observation: Optional[Dict[str, Any]],
        symbol: str,
        temperature: float,
        agent_name: str,
        debate_history: Optional[List[Dict[str, Any]]] = None,
        tools: Optional[List[Any]] = None,
        visual_text: Optional[str] = None,
        system_instruction: Optional[str] = None,
        observation_json: Optional[str] = None
    ) -> Dict[str, Any]:
        """Core execution logic for a session reasoning step."""
        logger.info(f"[{symbol}] agent {agent_name} starting")
        try:
            prompt = self._build_prompt(
                observation=observation,
                debate_history=debate_history,
                observation_json=observation_json,
            )

            if visual_text:
                prompt = prompt + '\n\n' + visual_text
                logger.info(
                    "[%s] %s visual_text injected | chars=%d",
                    symbol, agent_name, len(visual_text),
                )

            return self._execute_ai_cycle(
                payload=[prompt],
                temperature=temperature,
                agent_name=agent_name,
                tools=tools,
                system_instruction=system_instruction
            )
        except Exception as e:
            logger.error(f"[{symbol}] agent {agent_name} failed | error={e}")
            raise

    def _build_prompt(
        self,
        observation: Optional[Dict[str, Any]],
        debate_history: Optional[List[Dict[str, Any]]] = None,
        observation_json: Optional[str] = None,
    ) -> str:
        """Internal logic for constructing the multimodal reasoning context."""
        if not observation_json:
            if observation:
                observation_json = compact_json(observation)
            else:
                raise ValueError("Session: Reasoning attempted without market telemetry.")
        elif not observation:
            raise ValueError("Session: Reasoning requires observation dict for regime state calculations.")

        # Pre-computed regime states (Python replaces LOGIC_MACROS)
        regime_states = compute_shared_regime_states(
            observation, self.config.regime,
        )
        session_states = compute_session_states(debate_history)

        context = {
            "observation_json": observation_json,
            "debate_history_json": compact_json(debate_history) if debate_history else "null",
            "strategy_intent": self.config.strategy_intent,
            "precomputed_regime_states": _format_states(regime_states),
            "precomputed_session_states": _format_states(session_states),
            "min_rr_ranging": self.config.risk.min_rr_ranging,
            "min_rr_trending": self.config.risk.min_rr_trending,
            "structural_buffer_atr": self.config.risk.structural_buffer_atr,
            "poc_gravity_atr_distance": self.config.risk.poc_gravity_atr_distance,
            "breakout_frontrun_atr": self.config.regime.breakout_frontrun_atr,
            "max_entry_distance_atr": self.config.risk.max_entry_distance_atr,
            "chaos_rr_discount": self.config.risk.chaos_rr_discount,
            "funding_extreme_threshold": self.config.regime.funding_extreme_threshold
        }

        return self._prepare_prompt(self.config.instruction_path, **context)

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


