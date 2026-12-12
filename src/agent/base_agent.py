import os
import re
from typing import Any
from tenacity import Retrying, RetryError, stop_after_attempt, wait_exponential, retry_if_exception
from dataclasses import dataclass

from src.infrastructure.ai_client import AbstractAIClient, AIResponse
from src.utils.pipeline_utils import read_prompt_template, safe_format
from src.utils.json_utils import extract_json_from_text
from src.utils.logger_utils import setup_logger
from src.utils.rate_limiter import CongestionController
from src.utils.exceptions import (
    AgentInferenceError,
    EmptyModelResponseError,
    MalformedJSONError,
    AIProviderError,
)

# Initialize standard hardened logger for base agent telemetry
logger = setup_logger(__name__)

@dataclass(frozen=True)
class AgentConfig:
    """Base configuration for neural agents.

    Attributes:
        model: The model identifier (e.g., 'deepseek-v4-pro').
        model_temperature: Model creativity override.
        instruction_path: Absolute path to the system instruction template.
        max_tool_iterations: Safety ceiling for autonomous tool-looping.
        reasoning_effort: "high" | "max" | None. Enables DeepSeek thinking
            mode; ignored by providers that don't support it.
    """
    model: str
    model_temperature: float
    instruction_path: str
    max_tool_iterations: int
    reasoning_effort: str | None = None

class BaseAgent:
    """Abstract Base Class for all AI-driven agents in the BinaryStar pipeline.

    Provides standardized orchestration for multimodal neural inference,
    autonomous tool-call handshaking, and robust error recovery patterns.

    Attributes:
        config: Standardized AgentConfig.
        client: The shared AbstractAIClient instance.
        api_timeout: HTTP timeout limit in seconds.
    """

    def __init__(
        self,
        config: AgentConfig,
        ai_client: AbstractAIClient,
        api_timeout: int,
        retry_count: int,
        retry_multiplier: float,
        retry_min: int,
        retry_max: int,
        congestion_controller: CongestionController | None = None
    ):
        """Initializes the agent with core AI configuration and dependencies.

        Args:
            config: Type-safe AgentConfig object.
            ai_client: The shared AbstractAIClient instance.
            api_timeout: Global timeout for neural inference.
            retry_count: Number of retry attempts on transient failure.
            retry_multiplier: Exponential backoff multiplier.
            retry_min: Minimum backoff time (seconds).
            retry_max: Maximum backoff time (seconds).
            congestion_controller: Pacing manager for RPM compliance.
        """
        self.config = config
        self.model = config.model
        self.temperature = config.model_temperature
        self.max_tool_iterations = config.max_tool_iterations
        self.client = ai_client
        self.api_timeout = api_timeout
        self.retry_count = retry_count
        self.retry_multiplier = retry_multiplier
        self.retry_min = retry_min
        self.retry_max = retry_max
        self.congestion_controller = congestion_controller

    def _prepare_prompt(self, template_path: str, **context: Any) -> str:
        """Reads a prompt template and injects semantic context variables.

        Prioritizes the in-memory instruction_literal if provided in the config,
        otherwise falls back to reading from the template_path on disk.
        """
        try:
            # Phase 1: Context Retrieval (Literal vs. Disk)
            # Prioritizing instruction_literal for sandbox/in-memory experiments
            instruction_literal = getattr(self.config, 'instruction_literal', None)

            if instruction_literal:
                template = instruction_literal
            else:
                template = read_prompt_template(template_path)
            rendered = safe_format(template, **context)

            # Detect missing template variables: compare what the template
            # declares against what the caller provided.  We intentionally
            # avoid regex-scanning the rendered output because substituted
            # values (e.g. embedded prompt files) may contain {placeholders}
            # of their own that are meant to be seen verbatim by the LLM.
            template_vars = set(re.findall(r'\{(\w+)\}', template))
            missing = template_vars - set(context.keys())
            if missing:
                raise ValueError(
                    f"BaseAgent: {len(missing)} unresolved template variable(s) "
                    f"in {os.path.basename(template_path)}: {', '.join(sorted(missing))}"
                )

            return rendered
        except Exception as e:
            logger.error(f"failed to prepare prompt from {template_path} | error={e}")
            raise

    def _call_ai_provider(
        self,
        contents: list[Any],
        temperature: float,
        agent_name: str,
        tools: list[Any] | None,
        system_instruction: str | None,
    ) -> AIResponse:
        """Single AI inference call with retry and congestion pacing."""
        _NON_RETRYABLE = (ValueError, TypeError, KeyError, AttributeError,
                          AgentInferenceError)
        retryer = Retrying(
            stop=stop_after_attempt(self.retry_count),
            wait=wait_exponential(
                multiplier=self.retry_multiplier,
                min=self.retry_min, max=self.retry_max,
            ),
            retry=retry_if_exception(lambda e: not isinstance(e, _NON_RETRYABLE)),
        )
        use_json_mode = not tools

        if self.congestion_controller:
            self.congestion_controller.pace(agent_name=agent_name)

        response: AIResponse = retryer(
            self.client.generate_content,
            model=self.model,
            contents=contents,
            system_instruction=system_instruction,
            tools=tools,
            temperature=temperature,
            reasoning_effort=self.config.reasoning_effort,
            response_json=use_json_mode,
            http_timeout=self.api_timeout,
        )

        if response.usage:
            u = response.usage
            logger.info(
                "[%s] tokens | total=%d | in=%d | out=%d",
                agent_name, u.total_token_count, u.prompt_token_count,
                u.candidates_token_count,
            )
        return response

    def _execute_ai_cycle(
        self,
        payload: str | list[Any],
        temperature: float | None = None,
        agent_name: str = "Agent",
        tools: list[Any] | None = None,
        system_instruction: str | None = None,
    ) -> dict[str, Any]:
        """Autonomous iterative cycle: AI inference ↔ tool dispatch until convergence.

        Returns a parsed JSON dict.  See class docstring for raised exceptions.
        """
        try:
            temp = temperature if temperature is not None else self.temperature
            contents: list[Any] = payload if isinstance(payload, list) else [payload]

            response = self._call_ai_provider(
                contents, temp, agent_name, tools, system_instruction,
            )

            if not response.text or not response.text.strip():
                logger.error("%s returned empty response", agent_name)
                raise EmptyModelResponseError(agent_name=agent_name)

            return self._parse_and_validate_response(response.text, agent_name)

        except AgentInferenceError:
            raise
        except RetryError as e:
            actual_error = e.last_attempt.exception() if e.last_attempt and e.last_attempt.failed else e
            err_msg = str(actual_error)
            if hasattr(actual_error, "response") and hasattr(actual_error.response, "text"):
                err_msg = f"{err_msg} | Body: {actual_error.response.text}"
            logger.error("%s inference failure | error=%s", agent_name, err_msg)
            raise AIProviderError(details=err_msg, agent_name=agent_name) from actual_error
        except Exception as e:
            logger.error("%s inference failure | error=%s", agent_name, str(e))
            raise AIProviderError(details=str(e), agent_name=agent_name) from e

    def _parse_and_validate_response(self, text: str, agent_name: str) -> dict[str, Any]:
        """Extracts and validates structured JSON output from model candidates.

        Args:
            text: The raw text extracted from response parts.
            agent_name: Identity for error attribution.

        Returns:
            Extracted dictionary. Defaults to error object if malformed.
        """
        parsed = extract_json_from_text(text)
        if parsed is None:
            logger.error(
                "%s returned malformed JSON — raw response (%d chars):\n%s",
                agent_name, len(text), text,
            )
            raise MalformedJSONError(raw_text=text, agent_name=agent_name)
# Validate opinion enum — any non-standard value bypasses downstream safety gates
        if "opinion" in parsed:
            opinion = str(parsed["opinion"]).strip().upper()
            if opinion not in ("BULLISH", "BEARISH", "NEUTRAL"):
                logger.error(
                    "%s returned invalid opinion=%r — raw response (%d chars):\n%s",
                    agent_name, parsed.get("opinion"), len(text), text,
                )
                raise MalformedJSONError(raw_text=text, agent_name=agent_name)
            parsed["opinion"] = opinion
        return parsed
