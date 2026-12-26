"""Stablecoin cross-quote FX bridge, depeg circuit breaker, and trade-fee conversion.

When a symbol trades on an alternate USD-stablecoin execution pair (e.g. signal
data on BTCUSDT, real margin execution on BTCFDUSD), this module converts
between canonical data-quote prices and execution-quote prices using live
exchange FX tickers with a 5-second cache and configurable depeg circuit breaker.
When ``exec_symbol == market_symbol`` (default USDT), all conversions are zero-IO
1.0 identity transforms.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Optional

from src.utils.symbol_utils import split_symbol

logger = logging.getLogger(__name__)


def resolve_fx_rate(
    *,
    client: Any,
    market_symbol: str,
    exec_symbol: str,
    is_cross_quote: bool,
    max_depeg_pct: float,
    fx_cache: Optional[tuple[float, float]],
    strict: bool = False,
) -> tuple[float, Optional[tuple[float, float]]]:
    """Return ``(fx_rate, updated_fx_cache)`` converting 1 exec_quote -> data_quote.

    When ``strict=True`` (entry preflight/submit), fails closed if FX is unavailable
    or depegged beyond ``max_depeg_pct``.
    """
    if not is_cross_quote:
        return 1.0, fx_cache
    now_m = time.monotonic()
    if fx_cache is not None and (now_m - fx_cache[0]) < 5.0:
        fx = fx_cache[1]
        if fx > 0 and abs(fx - 1.0) * 100.0 <= max_depeg_pct:
            return fx, fx_cache

    _, data_q = split_symbol(market_symbol)
    _, exec_q = split_symbol(exec_symbol)
    pair = f"{exec_q}{data_q}"
    inv_pair = f"{data_q}{exec_q}"
    fx = 0.0
    last_exc: Optional[Exception] = None
    get_ticker = getattr(client, "get_ticker_price", None)
    if callable(get_ticker):
        try:
            fx = float(get_ticker(pair) or 0.0)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            fx = 0.0
        if fx <= 0:
            try:
                inv_px = float(get_ticker(inv_pair) or 0.0)
                if inv_px > 0:
                    fx = 1.0 / inv_px
                    last_exc = None
            except Exception as exc:  # noqa: BLE001
                if last_exc is None:
                    last_exc = exc
    if fx <= 0:
        if strict:
            if last_exc is not None:
                raise ValueError(f"stablecoin_fx_error ({pair}): {last_exc}") from last_exc
            raise ValueError(f"stablecoin_fx_unavailable ({pair})")
        fallback = fx_cache[1] if (fx_cache is not None and fx_cache[1] > 0) else 1.0
        logger.warning(
            "stablecoin FX unavailable for %s/%s; using fallback=%.6f",
            pair, inv_pair, fallback,
        )
        return fallback, fx_cache
    depeg_pct = abs(fx - 1.0) * 100.0
    if depeg_pct > max_depeg_pct:
        if strict:
            raise ValueError(
                f"stablecoin_depeg ({pair}={fx:.6f}, dev={depeg_pct:.3f}% > {max_depeg_pct:.3f}%)"
            )
        logger.warning("stablecoin depeg detected during non-entry call | pair=%s fx=%.6f", pair, fx)
    return fx, (now_m, fx)


def to_exec_price(price: float, fx: float, *, is_cross_quote: bool) -> float:
    return (float(price) / fx) if (is_cross_quote and fx > 0) else float(price)


def from_exec_price(price: float, fx: float, *, is_cross_quote: bool) -> float:
    return (float(price) * fx) if (is_cross_quote and fx > 0) else float(price)


def trade_fee_usdt(
    trade: dict,
    *,
    client: Any,
    market_symbol: str,
    exec_symbol: str,
    fx: float,
    price_cache: Optional[dict] = None,
) -> float:
    """Convert one Binance trade's commission to canonical USD/USDT based on commissionAsset."""
    comm = float(trade.get("commission") or 0.0)
    if comm <= 0:
        return 0.0
    asset = str(trade.get("commissionAsset") or "").strip().upper()
    base, quote = split_symbol(exec_symbol)
    _, data_quote = split_symbol(market_symbol)
    if not asset or asset == data_quote:
        return comm
    if asset == quote:
        return comm * fx
    if asset in ("USDT", "USDC", "FDUSD", "USD"):
        return comm
    if asset == base:
        px = float(trade.get("price") or 0.0)
        return comm * px * fx if px > 0 else comm
    cache = price_cache if price_cache is not None else {}
    if asset not in cache:
        px = 0.0
        fn = getattr(client, "get_ticker_price", None)
        if callable(fn):
            try:
                px = float(fn(f"{asset}{data_quote}") or 0.0)
            except Exception:  # noqa: BLE001
                px = 0.0
        cache[asset] = px
    px = cache[asset]
    if px > 0:
        return comm * px
    logger.warning(
        "fee conversion ticker unavailable for %s%s; recording 0.0 instead of raw %s qty=%s",
        asset, data_quote, asset, comm,
    )
    return 0.0
