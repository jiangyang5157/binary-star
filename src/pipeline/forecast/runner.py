"""Run a forecast model against a ForecastInputSnapshot and persist the result."""
from __future__ import annotations

from typing import Optional

import numpy as np

from src.pipeline.data import load_system_config
from src.store import keys
from src.store.io import read_json

from .contract import (
    FORECAST_SCHEMA,
    ForecastModelProfile,
    QUANTILE_LEVELS,
    forecast_key,
    forecast_model_hash,
)
from .input import forecast_input_arrays
from .storage import forecast_path, write_immutable


def validate_quantiles(q: np.ndarray, *, n_targets: int, horizon: int) -> np.ndarray:
    a = np.asarray(q, dtype=np.float32)
    if a.shape != (n_targets, horizon, len(QUANTILE_LEVELS)):
        raise ValueError(
            f"model quantiles shape {a.shape} != "
            f"({n_targets}, {horizon}, {len(QUANTILE_LEVELS)})"
        )
    if not np.isfinite(a).all():
        raise ValueError("model quantiles contain non-finite values")
    if (np.diff(a, axis=-1) < 0).any():
        raise ValueError("model quantiles must be nondecreasing")
    return a


def run_forecast(
    snapshot: dict,
    profile: ForecastModelProfile,
    *,
    backend=None,
    cfg: Optional[dict] = None,
    write: bool = True,
) -> tuple[dict, str]:
    """Return (forecast_artifact, built|reused) for an immutable input snapshot."""
    cfg = cfg or load_system_config()
    grid = snapshot.get("grid") or {}
    context_bars = int(grid.get("context_bars") or 0)
    horizon = int(grid.get("horizon_steps") or 0)
    if context_bars > profile.max_context:
        raise ValueError(
            f"context_bars={context_bars} exceeds model profile max_context={profile.max_context}"
        )
    input_key = str(snapshot.get("key") or "")
    if not input_key:
        raise ValueError("snapshot missing key")
    p_hash = forecast_model_hash(profile)
    key = forecast_key(input_key, p_hash)
    path = forecast_path(profile.id, int(snapshot["ts_ms"]), key, cfg)
    if write and path.exists():
        existing = read_json(path, default=None)
        if isinstance(existing, dict) and existing.get("key") == key and isinstance(existing.get("quantiles"), list):
            return existing, "reused"
    if backend is None:
        from .backends import make_backend

        backend = make_backend(profile)
    arrays = forecast_input_arrays(snapshot)
    q = validate_quantiles(
        backend.predict(arrays, horizon), n_targets=arrays.target_values.shape[0], horizon=horizon,
    )
    payload = {
        "schema": FORECAST_SCHEMA,
        "key": key,
        "input_key": input_key,
        "ts_ms": int(snapshot["ts_ms"]),
        "information_cutoff_ms": int(snapshot["information_cutoff_ms"]),
        "input_spec": {
            "id": str((snapshot.get("spec") or {}).get("id") or ""),
            "hash": str((snapshot.get("spec") or {}).get("hash") or ""),
        },
        "model_profile": {"id": profile.id, "hash": p_hash},
        "targets": [
            {"name": t.get("name"), "unit": t.get("unit")} for t in (snapshot.get("targets") or [])
        ],
        "horizon": {"steps": horizon, "step_ms": int(grid.get("step_ms") or 0)},
        "quantile_levels": list(QUANTILE_LEVELS),
        "quantiles": q.tolist(),
        "created_at": keys.now_iso(),
    }
    if write:
        payload, status = write_immutable(path, payload)
        return payload, status
    return payload, "built"
