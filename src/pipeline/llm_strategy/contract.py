"""Constants and config loading for the LLM single-run research layer."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import yaml

from src.utils.config_utils import deep_merge
from src.utils.path_utils import resolve_project_root

INPUT_SCHEMA = "llm_strategy_input/v1"
RUN_SCHEMA = "llm_strategy_run/v1"
FACTS_SCHEMA = "llm_strategy_facts/v1"
VALIDATOR_VERSION = "llm_strategy_validator/v1"
PROMPT_ID = "llm_strategy_v3"
DECISION_POSTURES = ("balanced", "strict")
DEFAULT_DECISION_POSTURE = "balanced"
MAX_VALID_FOR_HOURS = 72
RECENT_MACRO_BARS = 48
RECENT_MICRO_BARS = 32
RECENT_1H_BARS = RECENT_MACRO_BARS   # backwards-compatible alias
RECENT_15M_BARS = RECENT_MICRO_BARS  # backwards-compatible alias
OBSERVATION_SLICES = (
    "context", "timeframes", "levels", "positioning",
    "liquidation_estimates", "cross_asset", "regime", "quality",
)


def normalize_decision_posture(value: Any) -> str:
    """Validate and normalize ``llm_strategy.yaml -> decision_posture``."""
    if value is None or str(value).strip() == "":
        return DEFAULT_DECISION_POSTURE
    posture = str(value).strip().lower()
    if posture not in DECISION_POSTURES:
        raise ValueError(f"decision_posture must be one of {list(DECISION_POSTURES)}, got {value!r}")
    return posture


def llm_strategy_config_path(path: Optional[str] = None) -> Path:
    """Resolve explicit or default llm_strategy.yaml path."""
    raw = path if path is not None else (os.environ.get("LLM_STRATEGY_CONFIG") or "config/llm_strategy.yaml")
    p = Path(raw)
    return p if p.is_absolute() else (Path(resolve_project_root()) / p)


def load_llm_strategy_config(
    path: Optional[str] = None,
    *,
    profile_id: Optional[str] = None,
) -> dict[str, Any]:
    """Load llm_strategy.yaml with optional ``config/timeframes/<profile>/llm_strategy.yaml`` override.

    Precedence:
      1. Explicit ``path`` argument or ``LLM_STRATEGY_CONFIG`` env var -> load that file directly.
      2. Otherwise: ``config/llm_strategy.yaml`` deep-merged with optional
         ``config/timeframes/<active_profile>/llm_strategy.yaml`` (matching ``observation.yaml``).
    """
    if path is not None or os.environ.get("LLM_STRATEGY_CONFIG"):
        p = llm_strategy_config_path(path)
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}

    root = Path(resolve_project_root())
    base_path = root / "config" / "llm_strategy.yaml"
    cfg: dict[str, Any] = yaml.safe_load(base_path.read_text(encoding="utf-8")) or {}
    pid = str(profile_id).strip() if profile_id else ""
    if not pid:
        from src.pipeline import profile as _profile
        pid = _profile.profile_id_of()
    ov_path = root / "config" / "timeframes" / pid / "llm_strategy.yaml"
    if ov_path.is_file():
        ov = yaml.safe_load(ov_path.read_text(encoding="utf-8")) or {}
        if not isinstance(ov, dict):
            raise ValueError(f"{ov_path}: llm_strategy override must be a mapping")
        cfg = deep_merge(cfg, ov)
    return cfg
