"""Compatibility facade for the old ``pipeline_utils`` grab-bag.

The contents were split into focused modules:

    versioning   -> get_file_hash / get_project_version / get_git_commit
    config_io    -> load_config / load_global_config / load_combined_config /
                    resolve_api_key / deep_merge / _load_yaml_file
    prompt_io    -> read_prompt_template / apply_prompt_logic_filters /
                    safe_format / SafeFormatter
    cli_utils    -> add_data_path_argument
    artifact_io  -> archive_strategy_result

New code should import directly from those modules.  This file only re-exports
so the existing call sites keep working; it contains no logic of its own.
"""
from src.utils.artifact_io import archive_strategy_result
from src.utils.cli_utils import add_data_path_argument
from src.utils.config_io import (
    _load_yaml_file,
    deep_merge,
    load_combined_config,
    load_config,
    load_global_config,
    resolve_api_key,
)
from src.utils.prompt_io import (
    SafeFormatter,
    apply_prompt_logic_filters,
    read_prompt_template,
    safe_format,
)
from src.utils.versioning import get_file_hash, get_git_commit, get_project_version

__all__ = [
    "archive_strategy_result",
    "add_data_path_argument",
    "deep_merge",
    "load_combined_config",
    "load_config",
    "load_global_config",
    "resolve_api_key",
    "SafeFormatter",
    "apply_prompt_logic_filters",
    "read_prompt_template",
    "safe_format",
    "get_file_hash",
    "get_git_commit",
    "get_project_version",
]
