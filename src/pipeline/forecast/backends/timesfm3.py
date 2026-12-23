"""Local TimesFM 3.0 inference adapter (the only module that imports timesfm3)."""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from src.utils.path_utils import resolve_project_root

from ..contract import ForecastModelProfile
from ..input import ForecastInputArrays


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _resolve_checkpoint(profile: ForecastModelProfile, checkpoint: str | None = None) -> Path:
    if checkpoint:
        path = Path(checkpoint).expanduser()
    else:
        path = Path(profile.checkpoint_dir).expanduser()
    if not path.is_absolute():
        path = Path(resolve_project_root()) / path
    return path.resolve()


def verify_checkpoint(profile: ForecastModelProfile, checkpoint: str | None = None) -> Path:
    path = _resolve_checkpoint(profile, checkpoint)
    weights = path / "model.safetensors"
    if not weights.is_file():
        raise FileNotFoundError(f"TimesFM checkpoint weights not found: {weights}")
    actual = _sha256_file(weights)
    if actual != profile.weights_sha256:
        raise ValueError(
            f"TimesFM checkpoint digest mismatch: {actual} != {profile.weights_sha256}"
        )
    return path


class TimesFM3Backend:
    def __init__(self, profile: ForecastModelProfile, *, checkpoint: str | None = None):
        self.profile = profile
        path = verify_checkpoint(profile, checkpoint)
        # Import lazily so the trading environment does not require the ML runtime.
        from timesfm3.mlx import TimesFM3Forecaster

        self._forecaster = TimesFM3Forecaster.from_pretrained(str(path))

    def predict(self, arrays: ForecastInputArrays, horizon_steps: int) -> np.ndarray:
        out = self._forecaster.predict(
            arrays.target_values,
            horizon=horizon_steps,
            past_only_covariates=arrays.past_only_covariates,
            past_future_covariates=arrays.past_future_covariates,
            return_quantiles=True,
        )
        return np.asarray(out.quantiles, dtype=np.float32)
