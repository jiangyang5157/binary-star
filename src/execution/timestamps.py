"""Canonical Unix epoch millisecond timestamp normalization.

Binance Cross Margin endpoints (notably ``POST /sapi/v1/margin/order``) can return
``transactTime`` in 16-digit microseconds while ``myTrades`` / ``get_order`` return
13-digit milliseconds. Mixing units breaks closing-trade matching and anchors
cooldowns thousands of years in the future.
"""
from __future__ import annotations

from typing import Any


def normalize_ts_ms(val: Any) -> int:
    """Normalize an epoch timestamp (s / ms / us / ns) to integer Unix milliseconds.

    - ``>= 10**17`` (19+ digits, nanoseconds) -> ``// 1_000_000``
    - ``>= 10**14`` (16 digits, microseconds) -> ``// 1_000``
    - ``10**9 <= v < 10**10`` (10 digits, seconds, years 2001-2286) -> ``* 1_000``
    - Small synthetic test timestamps (``0 <= v < 10**9``) and normal 13-digit ms
      timestamps pass through unchanged.
    """
    if val is None or val == "":
        return 0
    try:
        v = int(float(val))
    except (TypeError, ValueError):
        return 0
    if v <= 0:
        return 0
    if v >= 10**17:
        return v // 1_000_000
    if v >= 10**14:
        return v // 1_000
    if 10**9 <= v < 10**10:
        return v * 1_000
    return v
