"""Global forecast artifact storage (outside the per-symbol artifact namespace)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from src.store import keys
from src.store.io import write_json
from src.store.paths import data_root_for


def forecast_input_path(spec_id: str, ts_ms: int, key: str, cfg: Optional[dict] = None) -> Path:
    return data_root_for(cfg) / "forecast_input" / spec_id / f"{keys.ts_name(ts_ms)}_{key}.json"


def forecast_path(profile_id: str, ts_ms: int, key: str, cfg: Optional[dict] = None) -> Path:
    return data_root_for(cfg) / "forecast" / profile_id / f"{keys.ts_name(ts_ms)}_{key}.json"


def write_immutable(path: Path, payload: dict) -> tuple[dict, str]:
    """Write once; reuse an existing artifact and refuse mismatched identities."""
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ValueError(f"unreadable immutable artifact: {path}") from exc
        if not isinstance(existing, dict) or existing.get("key") != payload.get("key"):
            raise ValueError(f"immutable artifact key mismatch: {path}")
        return existing, "reused"
    write_json(path, payload)
    return payload, "built"
