"""Protocol for forecast inference backends (arrays in, quantiles out)."""
from __future__ import annotations

from typing import Protocol

import numpy as np

from ..input import ForecastInputArrays


class ForecastBackend(Protocol):
    def predict(self, arrays: ForecastInputArrays, horizon_steps: int) -> np.ndarray:
        """Return float32 quantiles of shape (n_targets, horizon, 9)."""
        ...
