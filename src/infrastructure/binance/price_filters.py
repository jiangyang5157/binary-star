"""Binance spot/margin price-band helpers.

PERCENT_PRICE_BY_SIDE uses different multipliers by order side:

* BUY  -> bidMultiplierUp / bidMultiplierDown
* SELL -> askMultiplierUp / askMultiplierDown

The reference is the average trade price over ``avgPriceMins`` (the public
`/api/v3/avgPrice` endpoint).  Missing filters are treated as no restriction;
the caller decides how to handle unavailable exchange metadata.
"""
from __future__ import annotations

from typing import Any, Optional, Tuple


def percent_price_by_side(filters: Optional[list[dict]]) -> Optional[dict]:
    for f in filters or []:
        if str(f.get("filterType") or "") == "PERCENT_PRICE_BY_SIDE":
            return f
    return None


def multipliers(filters: Optional[list[dict]], order_side: str) -> Optional[Tuple[float, float]]:
    """Return (up, down) for a BUY/SELL order side, or None if no such filter."""
    f = percent_price_by_side(filters)
    if f is None:
        return None
    side = str(order_side or "").upper()
    if side == "BUY":
        up, down = f.get("bidMultiplierUp"), f.get("bidMultiplierDown")
    elif side == "SELL":
        up, down = f.get("askMultiplierUp"), f.get("askMultiplierDown")
    else:
        raise ValueError(f"unsupported order side: {order_side!r}")
    if up is None or down is None:
        return None
    return float(up), float(down)


def check_percent_price_by_side(filters: Optional[list[dict]], order_side: str,
                                price: float, avg_price: float) -> Tuple[bool, str]:
    """Validate one order price against PERCENT_PRICE_BY_SIDE.

    Returns (ok, detail).  If the filter is absent, ok=True.  A non-positive
    reference price cannot be validated and is rejected by this helper (the
    broker decides whether missing filters are acceptable).
    """
    m = multipliers(filters, order_side)
    if m is None:
        return True, "no_percent_price_by_side"
    if avg_price is None or not (float(avg_price) > 0):
        return False, f"{order_side} avg price unavailable"
    up, down = m
    avg = float(avg_price)
    lo, hi = avg * down, avg * up
    p = float(price)
    if p < lo or p > hi:
        return False, (
            f"{order_side} price {p:.8f} outside PERCENT_PRICE_BY_SIDE "
            f"[{lo:.8f}, {hi:.8f}] (avg {avg:.8f}, multipliers {down:g}-{up:g})"
        )
    return True, ""
