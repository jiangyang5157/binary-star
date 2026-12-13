import os
import logging
from dataclasses import dataclass
from typing import Dict, Any, List, Optional

from src.infrastructure.ai_client import VisualPart, VisualMode
from src.analyzer.market_observer import MarketObserver, MarketObserverConfig
from src.analyzer.math_fact_checker import MathFactChecker
from src.analyzer.confidence_calculator import compute_confidence
from src.agent.session_agent import SessionAgent, SessionConfig
from src.agent.bs_agent_config import BSAgentConfig
from src.analyzer.geometry_builder import build_geometry
from src.analyzer.veto_chain import apply_vetoes
from src.infrastructure.ai_factory import AIFactory
from src.utils.math_utils import MathTools
from src.infrastructure.exchange.base_client import AbstractExchangeClient
from src.infrastructure.binance.client import BinanceFuturesClient
from src.analyzer.chart_generator import ChartGenerator
from src.utils.rate_limiter import CongestionController
from src.utils.pipeline_utils import load_config, get_file_hash, read_prompt_template, safe_format, get_project_version, get_git_commit
from src.utils.datetime_utils import parse_iso_to_utc, FILE_TIMESTAMP_FORMAT, get_interval_minutes
from src.utils.path_utils import resolve_project_root
from src.utils.logger_utils import setup_logger
from src.utils.json_utils import compact_json

# Initialize standard hardened logger for orchestrator telemetry
logger = setup_logger(__name__)


@dataclass(frozen=True)
class BinaryStarConfig:
    """Pre-computed configuration bundle for BinaryStarOrchestrator.

    Consolidates all resolved config values into one injectable object
    so the orchestrator constructor stays focused on wiring, not parsing.
    """

    # ── Network / retry ─────────────────────────────────────────────
    api_timeout: int
    retry_count: int
    retry_multiplier: float
    retry_min: int
    retry_max: int
    max_tool_iterations: int

    # ── Binary Star protocol ────────────────────────────────────────
    max_rounds: int
    shared_model: str
    shared_instruction: str
    bs_instruction_path: str

    # ── Sub-configs ─────────────────────────────────────────────────
    obs_config: MarketObserverConfig
    session_config: SessionConfig
    bs_agent_config: BSAgentConfig

    @classmethod
    def from_dicts(
        cls,
        config_dict: Dict[str, Any],
        global_config: Dict[str, Any],
        instruction_overrides: Dict[str, str] | None = None,
    ) -> "BinaryStarConfig":
        """Resolve all config values from raw dicts into a frozen bundle."""
        overrides = instruction_overrides or {}

        # LLM / provider
        llm_cfg = global_config["llm"]
        api_timeout = int(llm_cfg["api_timeout_seconds"])
        retry_count = int(llm_cfg["retry_count"])
        max_tool_iterations = int(llm_cfg["max_tool_iterations"])
        retry_strategy = llm_cfg["retry_strategy"]
        retry_multiplier = float(retry_strategy["multiplier"])
        retry_min = int(retry_strategy["min_seconds"])
        retry_max = int(retry_strategy["max_seconds"])
        bs_cfg = global_config["binary_star"]
        active_provider = llm_cfg.get("active_provider")
        if not active_provider:
            raise ValueError("active_provider is not set in llm configuration.")
        active_provider = active_provider.lower()
        provider_cfg = llm_cfg.get(active_provider, {})
        shared_model = provider_cfg.get("model")
        if not shared_model:
            raise ValueError(f"Missing 'model' in llm.{active_provider} configuration.")

        # Shared instruction
        bs_instruction_path = os.path.join(
            resolve_project_root(),
            bs_cfg.get("system_instruction", ""),
        )
        raw_instruction = (
            overrides.get("binary_star")
            or read_prompt_template(bs_instruction_path)
        )

        # Sub-configs
        local_context = {**config_dict, **global_config}
        obs_config = MarketObserverConfig.from_dict(local_context)
        session_config = SessionConfig.from_dict(
            local_context, instruction_literal=overrides.get("session"),
        )
        bs_agent_config = BSAgentConfig.from_dict(local_context)

        # Format shared instruction with constants
        shared_instruction = safe_format(
            raw_instruction,
            max_rounds=bs_cfg["max_rounds"],
            debate_history_json="[Provided in user prompt — cumulative round-by-round record]",
        )

        return cls(
            api_timeout=api_timeout,
            retry_count=retry_count,
            retry_multiplier=retry_multiplier,
            retry_min=retry_min,
            retry_max=retry_max,
            max_tool_iterations=max_tool_iterations,
            max_rounds=int(bs_cfg["max_rounds"]),
            shared_model=str(shared_model),
            shared_instruction=shared_instruction,
            bs_instruction_path=bs_instruction_path,
            obs_config=obs_config,
            session_config=session_config,
            bs_agent_config=bs_agent_config,
        )


class BinaryStarOrchestrator:
    """The central neurological hub for the adversarial reasoning pipeline.

    The Orchestrator implements the 'Binary Star' protocol, where the logic is
    standardized into a high-context debate between a Session Analyst (Thesis)
    and an Audit Critic (Antithesis).

    Key Innovations:
    1. Truth Bus (Shared Cache): Multimodal market topography is cached once and
       shared across the reasoning triad to eliminate context drift and cost.
    2. Physical Verification: AI proposals are cross-referenced against Python-native
       math fact-checks to prevent hallucination in trade geometry.
    3. Adversarial Hardening: Iterative debate rounds ensure the final trade
       blueprint is logically sound and structurally shielded.
    """
    obs_config: MarketObserverConfig
    session_config: SessionConfig
    bs_agent_config: BSAgentConfig

    def __init__(self,
                 config_dict: Dict[str, Any],
                 api_key: str,
                 data_root: str,
                 symbol: str,
                 instruction_overrides: Optional[Dict[str, str]] = None,
                 exchange_client: Optional[AbstractExchangeClient] = None,
                 bs_config: Optional[BinaryStarConfig] = None,
                 global_config: Optional[Dict[str, Any]] = None):
        """Initializes the orchestrator as a central resource and configuration hub.

        Args:
            config_dict: Strategy configuration (strategy_config.yaml).
            api_key: API key for the active LLM provider.
            data_root: Logical root directory for forensic asset persistence.
            symbol: Trading pair (e.g., BTCUSDT).
            instruction_overrides: In-memory overrides for agent prompt templates.
            exchange_client: Optional pre-configured exchange client for testing.
            bs_config: Pre-built BinaryStarConfig (bypasses internal config parsing).
            global_config: Optional pre-resolved global config (with per-symbol
                           overrides applied). If not provided, loads raw from disk.
        """
        self.config = config_dict
        self.api_key = api_key
        self.data_root = data_root
        self.symbol = symbol
        self.instruction_overrides = instruction_overrides or {}

        # ── 0. Global config & logging ──────────────────────────────
        if global_config is not None:
            self.global_config = global_config
        else:
            self.global_config = load_config('config/global_config.yaml')
        session_log_path = os.path.join(resolve_project_root(), self.data_root, "session.log")
        setup_logger("src.agent", log_level=logging.INFO, log_file=session_log_path,
                     max_bytes=10 * 1024 * 1024, backup_count=5,
                     propagate=False)
        logger.debug(f"Binary Star Session activated | root={self.data_root}")

        # ── 1. Resolve configuration bundle ─────────────────────────
        if bs_config is None:
            bs_config = BinaryStarConfig.from_dicts(
                config_dict, self.global_config, self.instruction_overrides,
            )
        self.bs = bs_config

        # Expose frequently-accessed values directly (backward compatibility)
        self.obs_config = bs_config.obs_config
        self.session_config = bs_config.session_config
        self.bs_agent_config = bs_config.bs_agent_config
        self.api_timeout = bs_config.api_timeout
        self.retry_count = bs_config.retry_count
        self.retry_multiplier = bs_config.retry_multiplier
        self.retry_min = bs_config.retry_min
        self.retry_max = bs_config.retry_max
        self.max_tool_iterations = bs_config.max_tool_iterations
        self.max_rounds = bs_config.max_rounds
        self.shared_model = bs_config.shared_model
        self.shared_instruction = bs_config.shared_instruction
        self.bs_instruction_path = bs_config.bs_instruction_path

        # ── 2. Infrastructure clients ───────────────────────────────
        self.client = AIFactory.create_client(api_key=api_key, config_dict=self.global_config)
        self._visual_mode = self.client.visual_mode
        self.exchange_client: AbstractExchangeClient = exchange_client or BinanceFuturesClient()

        # ── 3. Visualization pipeline ───────────────────────────────
        self.chart_gen = ChartGenerator(
            output_dir=os.path.join(resolve_project_root(), self.data_root, "klines"),
            up_color=self.obs_config.visual.up_color,
            down_color=self.obs_config.visual.down_color,
            bg_color=self.obs_config.visual.bg_color,
            poc_color=self.obs_config.visual.poc_color,
            vah_val_color=self.obs_config.visual.vah_val_color,
            current_price_color=self.obs_config.visual.current_price_color,
            volume_profile_width_ratio=self.obs_config.visual.volume_profile_width_ratio,
            render_dpi=self.obs_config.visual.render_dpi,
            volume_profile_smoothing_sigma=self.obs_config.volume_profile_smoothing_sigma,
            volume_profile_color=self.obs_config.volume_profile_color,
            volume_profile_alpha=self.obs_config.volume_profile_alpha,
            chart_main_panel_weight=self.obs_config.chart_main_panel_weight,
            chart_volume_panel_weight=self.obs_config.chart_volume_panel_weight,
            liquidation_cluster_atr_multiplier=self.obs_config.liquidation_cluster_atr_multiplier,
            liq_max_alpha=self.obs_config.liq_max_alpha,
            liq_min_alpha=self.obs_config.liq_min_alpha,
            liq_legacy_alpha_factor=self.obs_config.liq_legacy_alpha_factor,
            liq_legacy_min_alpha=self.obs_config.liq_legacy_min_alpha,
            liq_legacy_max_alpha=self.obs_config.liq_legacy_max_alpha,
            chart_trendline_peak_count=self.obs_config.chart_trendline_peak_count,
            chart_trendline_window=self.obs_config.chart_trendline_window,
        )

        # ── 4. Reasoning triad ──────────────────────────────────────
        self.observer = MarketObserver(
            config=self.obs_config,
            symbol=self.symbol,
            data_root=self.data_root,
            exchange_client=self.exchange_client,
            chart_generator=self.chart_gen,
        )
        self.math_tools = MathTools()

        self.session_agent = SessionAgent(
            config=self.session_config, ai_client=self.client,
            api_timeout=self.api_timeout, retry_count=self.retry_count,
            retry_multiplier=self.retry_multiplier,
            retry_min=self.retry_min, retry_max=self.retry_max,
        )

        # ── 5. Congestion control & caching ─────────────────────────
        llm_cfg = self.global_config['llm']
        pacing_seconds = float(llm_cfg.get('api_pacing_seconds', 0.0))
        self.congestion_controller = CongestionController(pacing_seconds)
        self.session_agent.congestion_controller = self.congestion_controller

        self.macro_interval = self.obs_config.macro_context.time_interval
        self.math_checker = MathFactChecker(
            math_tools=self.math_tools,
            session_config=self.session_config,
            bs_agent_config=self.bs_agent_config,
            macro_interval=self.macro_interval,
        )

    def execute_flow(self, observation: Dict[str, Any], symbol: str,
                     progress_callback=None) -> Dict[str, Any]:
        """Execute one Phase-1 cycle: classify -> deterministic geometry -> veto.

        The LLM only picks (direction, template); geometry and the veto decision
        are computed in Python. Phases: benchmarks -> cache setup -> classify
        -> geometry -> veto -> package.

        Args:
            progress_callback: Optional fn(stage, activity, stage_label=..., status=...)
                for progress reporting. Called at key phase transitions.
        """
        timestamp = self._resolve_timestamp(observation)
        logger.info(f"[{symbol}] cycle begin | ts={timestamp}")

        # 1. Inject regime benchmarks (pre-calculated physical constants)
        self._inject_regime_benchmarks(observation)
        observation_json = compact_json(observation)

        if progress_callback:
            progress_callback(stage=2, activity="Preparing LLM context…")

        visual_parts, visual_text = self._load_visual_assets(observation)

        if visual_text:
            segments = visual_text.split('VISUAL_CONTEXT: ')
            macro_len = len(segments[1]) if len(segments) > 1 else 0
            micro_len = len(segments[2]) if len(segments) > 2 else 0
            est_tokens = len(visual_text) // 3
            text_info = f"macro={macro_len}c micro={micro_len}c ~{est_tokens} tokens"
        else:
            text_info = "none"
        logger.info(
            "[%s] visual assets loaded | mode=%s | images=%d | text=%s",
            symbol, self._visual_mode.value, len(visual_parts), text_info,
        )

        logger.info(
            "[%s] session begin | model=%s | visual_parts=%d",
            symbol, self.shared_model, len(visual_parts),
        )
        self.client.begin_session(
            system_instruction=self.shared_instruction,
            tools=None,
            visual_parts=visual_parts,
            model=self.shared_model,
        )

        try:
            if progress_callback:
                progress_callback(stage=3, activity="Classifying market stance…")
            classification = self.session_agent.classify(
                observation=observation, symbol=symbol,
                visual_text=visual_text,
                system_instruction=self.shared_instruction,
                observation_json=observation_json,
            )
            logger.info(
                "[%s] stance | direction=%s template=%s | thesis=%s",
                symbol, classification["direction"], classification["template"],
                classification["thesis"][:160],
            )
            if progress_callback:
                progress_callback(
                    stage=4,
                    activity=f"Stance: {classification['direction']} / {classification['template']}",
                )

            final_decision, debate_entry = self._assemble_decision(
                classification, observation, symbol,
            )

            project_root = resolve_project_root()
            config_path = os.path.join(project_root, 'config', 'strategy_config.yaml')
            return {
                "final_decision": final_decision,
                "debate_history": [debate_entry],
                "observation": observation,
                "metadata": {
                    "config_snapshot": self.config,
                    "version_control": {
                        "project_version": get_project_version(),
                        "git_commit": get_git_commit(),
                        "session_hash": get_file_hash(self.session_agent.config.instruction_path),
                        "binary_star_hash": get_file_hash(self.bs_instruction_path),
                        "config_hash": get_file_hash(config_path),
                    },
                },
            }

        except Exception as e:
            logger.error(f"Binary Star flow failed | error={e}", exc_info=True)
            raise
        finally:
            logger.info("[%s] session released", symbol)
            self.client.end_session()

    def _assemble_decision(self, classification, observation, symbol):
        """Turn a discrete stance into a final decision via deterministic geometry + veto."""
        direction = str(classification.get("direction", "NEUTRAL")).upper()
        template = str(classification.get("template", "none")).lower()
        thesis = str(classification.get("thesis", "")).strip()

        def _neutral(reason: str, layer: str):
            decision = {
                "opinion": "NEUTRAL",
                "confidence_score": 0,
                "tactical_parameters": {},
                "reasoning_chain": f"{thesis} [vetoed: {layer} {reason}]".strip(),
                "critic_impact": f"deterministic veto chain: {layer} - {reason}",
                # Preserve the classifier's original stance so the evolver can
                # distinguish "no signal" from "signal suppressed by a veto".
                "template": template,
                "geometry_reference": None,
            }
            critic = {
                "veto_level": "TERMINAL",
                "invalidations": [f"[{layer}] {reason}"],
                "audit_evidence": reason,
                "critic_summary": f"{layer}: {reason}",
                "stance": {"direction": direction, "template": template},
            }
            return decision, {"round": 1, "plan": decision, "critic": critic, "math_fact_check": {}}

        if direction == "NEUTRAL" or template == "none":
            return _neutral("classifier returned NEUTRAL", "CLASSIFIER")

        geom_res = build_geometry(
            direction, template, observation,
            self.session_config.regime, self.session_config.risk,
        )
        veto = apply_vetoes(
            direction, template, geom_res.geometry, observation,
            self.session_config.regime, self.session_config.risk,
        )
        if not veto.passed:
            return _neutral(veto.reason, veto.layer)
        if geom_res.geometry is None:
            return _neutral(geom_res.reason, "GEOMETRY")

        g = geom_res.geometry
        dynamics = observation.get("quantitative_metrics", {}).get("price_dynamics", {}) or {}
        plan = {
            "opinion": direction,
            "tactical_parameters": {
                "current_price": float(dynamics.get("current_price", 0) or 0),
                "entry": g.entry,
                "take_profit": g.take_profit,
                "stop_loss": g.stop_loss,
                "rr_ratio": g.rr_ratio,
            },
            "reasoning_chain": thesis or f"{template}: {g.reference}",
            "critic_impact": f"deterministic veto chain passed ({g.reference})",
            "template": template,
            "geometry_reference": g.reference,
        }

        mfc = self.math_checker.verify(plan, observation)
        if mfc.get("blocking"):
            # A failed/aborted math verification must never reach execution.
            return _neutral(
                f"math verification failed: {mfc.get('details') or 'unknown'}",
                "MATH",
            )
        if mfc.get("status") == "VERIFIED":
            holding_v = mfc.get("holding_time_verification", {})
            if holding_v:
                plan["tactical_parameters"]["projected_holding_hours"] = holding_v.get("projected_holding_hours", 0)
                plan["tactical_parameters"]["projected_waiting_hours"] = holding_v.get("projected_waiting_hours", 0)
            rr_v = mfc.get("rr_verification", {})
            if rr_v and "rr_ratio" in rr_v:
                plan["tactical_parameters"]["rr_ratio"] = rr_v["rr_ratio"]
        plan["confidence_score"] = compute_confidence(
            plan, observation, mfc, [],
            self.bs_agent_config.regime, self.bs_agent_config.risk,
        )

        critic = {
            "veto_level": "PASS",
            "invalidations": [],
            "audit_evidence": f"{g.reference}; rr={g.rr_ratio}",
            "critic_summary": "deterministic veto chain passed",
        }
        return plan, {"round": 1, "plan": plan, "critic": critic, "math_fact_check": mfc}

    # ── Private helper methods ──────────────────────────────────────────────

    def _resolve_timestamp(self, observation: Dict[str, Any]) -> str:
        """Standardize forensic timestamp to YYYYMMDD_HHMMSS format."""
        obs_ts = observation.get("observed_at", "")
        if "_" in obs_ts and len(obs_ts) == 15:
            return obs_ts
        try:
            dt = parse_iso_to_utc(obs_ts)
            return dt.strftime(FILE_TIMESTAMP_FORMAT)
        except Exception:
            from datetime import datetime, timezone
            return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    def _inject_regime_benchmarks(self, observation: Dict[str, Any]) -> None:
        """Pre-calculate static market constants to reduce Agent tool calls."""
        try:
            metrics = observation.get('quantitative_metrics', {})
            dynamics = metrics.get('price_dynamics', {})
            regime = metrics.get('market_regime', {})

            from src.utils.math_utils import build_physics_config
            physics = build_physics_config(self.session_config, self.bs_agent_config)
            scalars = MathTools.get_regime_scalars(
                trend_intensity=float(regime.get('trend_intensity', 0)),
                volatility_intensity_index=float(dynamics.get('volatility_intensity_index', 0)),
                normalized_velocity=float(dynamics.get('normalized_velocity', 0)),
                physics=physics,
            )

            macro_interval_mins = get_interval_minutes(self.macro_interval)
            velocity_per_atr = scalars["effective_velocity_per_atr"]
            dilation_factor = scalars["temporal_dilation_factor"]
            unit_atr_holding_hours = round((1.0 / velocity_per_atr * macro_interval_mins * dilation_factor) / 60, 1)
            unit_atr_waiting_hours = round((1.0 / velocity_per_atr * macro_interval_mins * dilation_factor) / 60, 1)

            regime['temporal_physics'] = {
                "unit_atr_holding_hours": unit_atr_holding_hours,
                "unit_atr_waiting_hours": unit_atr_waiting_hours
            }
            logger.info(f"[{self.symbol}] regime benchmarks | hold={unit_atr_holding_hours}h/ATR | wait={unit_atr_waiting_hours}h/ATR")
        except Exception as e:
            logger.warning(f"failed to inject regime benchmarks | error={e}")

    def _load_visual_assets(self, observation: Dict[str, Any]) -> tuple[List[VisualPart], str | None]:
        """Load visual assets based on provider visual mode."""
        vc = observation.get('visual_context', {})

        match self._visual_mode:
            case VisualMode.IMAGE:
                parts: list[VisualPart] = []
                for key in ('macro_snapshot', 'micro_snapshot'):
                    path = vc.get(key)
                    if path and os.path.exists(path):
                        try:
                            with open(path, 'rb') as f:
                                parts.append(VisualPart(
                                    mime_type='image/png',
                                    data=f.read(),
                                    label=f'[VISUAL_CONTEXT: {key.upper()}]',
                                ))
                        except Exception as e:
                            logger.warning(f"failed to read visual asset {path}: {e}")
                return parts, None

            case VisualMode.TEXT:
                text_blocks: list[str] = []
                for label, key in [
                    ('VISUAL_CONTEXT: MACRO_SNAPSHOT', 'macro_snapshot_summary'),
                    ('VISUAL_CONTEXT: MICRO_SNAPSHOT', 'micro_snapshot_summary'),
                ]:
                    path = vc.get(key)
                    if path and os.path.exists(path):
                        try:
                            with open(path, 'r') as f:
                                text_blocks.append(f'{label}\n\n{f.read()}')
                        except Exception as e:
                            logger.warning(f"failed to read visual asset {path}: {e}")
                text = '\n\n'.join(text_blocks) if text_blocks else None
                return [], text

            case VisualMode.NONE:
                return [], None

            case _:
                return [], None
