"""Archival / persistence helpers for pipeline artifacts.

Extracted from the former ``pipeline_utils`` grab-bag.
"""
import os
from typing import Any


def archive_strategy_result(symbol: str, timestamp, result: Any, data_root: str, target_dir: str) -> str:
    """
    Standardized archival for all pipeline results.
    Moved from legacy strategist.py to core utilities.
    """
    from src.utils.path_utils import resolve_project_root
    from src.utils.datetime_utils import sanitize_timestamp
    from src.utils.json_utils import save_json

    project_root = resolve_project_root()
    output_dir = os.path.join(project_root, data_root, target_dir)
    os.makedirs(output_dir, exist_ok=True)

    ts_str = timestamp.isoformat() if hasattr(timestamp, 'isoformat') else str(timestamp)
    ts_suffix = sanitize_timestamp(ts_str)

    # PHYSICAL HARDENING: Final micro-alignment of professional prefixes
    prefix_map = {"sessions": "session", "audits": "audit", "market": "market"}
    file_prefix = prefix_map.get(target_dir, target_dir)

    filename = f"{symbol}_{file_prefix}_{ts_suffix}.json"
    output_file = os.path.join(output_dir, filename)

    save_json(result, output_file)
    return output_file
