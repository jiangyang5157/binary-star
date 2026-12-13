"""YAML configuration loading and merging.

Extracted from the former ``pipeline_utils`` grab-bag.
"""
import copy
import logging
import os
from typing import Any, Dict, Optional

import yaml

logger = logging.getLogger(__name__)


def _load_yaml_file(filepath: str, on_error: str = "raise") -> Dict[str, Any]:
    """Internal YAML loader with configurable error handling.

    Args:
        filepath: Relative or absolute path to a YAML file.
        on_error: ``"raise"`` (propagate), ``"empty"`` (return ``{}``),
                  or ``"warn"`` (log warning + return ``{}``).
    """
    from src.utils.path_utils import resolve_project_root

    absolute = filepath if os.path.isabs(filepath) else os.path.join(
        resolve_project_root(), filepath)

    try:
        with open(absolute, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
        return data if data is not None else {}
    except Exception as e:
        if on_error == "raise":
            raise
        if on_error == "warn":
            logger.warning("failed to load %s | error=%s — using empty config", filepath, e)
        return {}


def load_config(config_filepath: str = "config/strategy_config.yaml") -> Dict[str, Any]:
    """Load a YAML configuration file.  Raises on any error."""
    return _load_yaml_file(config_filepath, on_error="raise")


def load_global_config(config_filepath: str = "config/global_config.yaml") -> Dict[str, Any]:
    """Load the global system config.  Logs a warning + returns ``{}`` on error (safe for daemons)."""
    return _load_yaml_file(config_filepath, on_error="warn")


def resolve_api_key() -> Optional[str]:
    """Reads active_provider from global_config and returns the corresponding API key
    from environment variables. Returns None if not found."""
    _ENV_MAP = {
        'gemini':   'GEMINI_API_KEY',
        'deepseek': 'DEEPSEEK_API_KEY',
    }
    global_cfg = load_global_config()
    active_provider = global_cfg.get('llm', {}).get('active_provider')
    if not active_provider or active_provider not in _ENV_MAP:
        raise ValueError(f"Unknown or missing active_provider: {active_provider}. Supported: {list(_ENV_MAP.keys())}")
    env_var = _ENV_MAP[active_provider]
    return os.environ.get(env_var)


def deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    """
    Recursively merges two dictionaries.
    Keys in 'overlay' take precedence over 'base'.

    Note: lists are replaced (not merged). If a config key holds a list,
    the overlay value fully replaces the base list.
    """
    merged = copy.deepcopy(base)
    for key, value in overlay.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_combined_config(global_path: str = "config/global_config.yaml", strategy_path: str = "config/strategy_config.yaml") -> Dict[str, Any]:
    """
    Loads and merges global and strategy configurations.
    Priority: Strategy config values override Global config values if there's a conflict.
    Uses deep_merge to ensure nested structures coexist correctly.
    """
    global_cfg = load_global_config(global_path)
    strategy_cfg = load_config(strategy_path)

    # deep_merge ensures nested keys (like regime_parameters) from both files are preserved.
    return deep_merge(global_cfg, strategy_cfg)
