"""Deterministic synthetic backend used to test orchestration without an ML runtime."""
from __future__ import annotations

import numpy as np

from ..contract import QUANTILE_LEVELS
from ..input import ForecastInputArrays


class FakeBackend:
    def predict(self, arrays: ForecastInputArrays, horizon_steps: int) -> np.ndarray:
        target = arrays.target_values.astype(np.float32)
        n, context = target.shape
        last = target[:, -1:]
        sigma = np.std(np.diff(target, axis=1), axis=1, keepdims=True)
        sigma = np.maximum(sigma, np.float32(1e-6))
        steps = np.sqrt(np.arange(1, horizon_steps + 1, dtype=np.float32))[None, :, None]
        z = np.asarray([0.0] * len(QUANTILE_LEVELS), dtype=np.float32)
        # Symmetric, deterministic bands; q50 equals last log close.
        for i, q in enumerate(QUANTILE_LEVELS):
            # Linear ramps are sufficient for a deterministic shape test.
            z[i] = (q - 0.5) * 2.0
        out = last[:, :, None] + sigma[:, :, None] * steps * z[None, None, :]
        return out.astype(np.float32)
