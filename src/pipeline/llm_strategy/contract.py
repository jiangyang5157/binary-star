"""Constants and config loading for the LLM single-run research layer."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import yaml

from src.utils.path_utils import resolve_project_root

INPUT_SCHEMA = "llm_strategy_input/v1"
RUN_SCHEMA = "llm_strategy_run/v1"
FACTS_SCHEMA = "llm_strategy_facts/v1"
VALIDATOR_VERSION = "llm_strategy_validator/v1"
PROMPT_ID = "llm_strategy_v2"
MAX_VALID_FOR_HOURS = 72
RECENT_MACRO_BARS = 48
RECENT_MICRO_BARS = 32
RECENT_1H_BARS = RECENT_MACRO_BARS   # backwards-compatible alias
RECENT_15M_BARS = RECENT_MICRO_BARS  # backwards-compatible alias
OBSERVATION_SLICES = (
    "context", "timeframes", "levels", "positioning",
    "liquidation_estimates", "cross_asset", "regime", "quality",
)


def llm_strategy_config_path(path: Optional[str] = None) -> Path:
    """Resolve llm_strategy.yaml path (explicit arg > env LLM_STRATEGY_CONFIG > default)."""
    raw = path if path is not None else (os.environ.get("LLM_STRATEGY_CONFIG") or "config/llm_strategy.yaml")
    p = Path(raw)
    return p if p.is_absolute() else (Path(resolve_project_root()) / p)


def load_llm_strategy_config(path: Optional[str] = None) -> dict[str, Any]:
    p = llm_strategy_config_path(path)
    cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return cfg
