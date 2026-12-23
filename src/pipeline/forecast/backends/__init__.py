"""Forecast backend factory. ML frameworks are imported lazily."""
from __future__ import annotations

from .base import ForecastBackend
from .fake import FakeBackend


def make_backend(profile, *, checkpoint: str | None = None):
    """Create the inference backend named by a model profile.

    The optional ``checkpoint`` is an operator override for local experiments only;
    the profile remains the identity recorded in artifacts.
    """
    if profile.provider == "local_timesfm":
        from .timesfm3 import TimesFM3Backend

        return TimesFM3Backend(profile, checkpoint=checkpoint)
    raise ValueError(f"unsupported forecast provider: {profile.provider}")


__all__ = ["ForecastBackend", "FakeBackend", "make_backend"]
