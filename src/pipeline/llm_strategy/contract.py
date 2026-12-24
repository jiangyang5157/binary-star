"""Constants and config loading for the LLM single-run research layer."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.utils.path_utils import resolve_project_root

INPUT_SCHEMA = "llm_strategy_input/v1"
RUN_SCHEMA = "llm_strategy_run/v1"
FACTS_SCHEMA = "llm_strategy_facts/v1"
VALIDATOR_VERSION = "llm_strategy_validator/v1"
PROMPT_ID = "llm_strategy_v1"
MAX_VALID_FOR_HOURS = 72
RECENT_1H_BARS = 48
RECENT_15M_BARS = 32
OBSERVATION_SLICES = (
    "context", "timeframes", "levels", "positioning",
    "liquidation_estimates", "cross_asset", "regime", "quality",
)


def load_llm_strategy_config(path: str = "config/llm_strategy.yaml") -> dict[str, Any]:
    p = Path(resolve_project_root()) / path
    cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return cfg
