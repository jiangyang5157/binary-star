"""Order preflight, submission, OCO protection, ambiguous recovery, and account helpers.

Extracted from `binance_broker.py` so `BinanceMarginBroker` focuses cleanly on
position/fill polling and event emission, while exchange order lifecycle calls
live in this dedicated submodule.
"""
from __future__ import annotations

import time
from typing import Any, Optional

import requests
from binance.error import ClientError, ServerError

from src.execution.timestamps import normalize_ts_ms

from src.execution.intents import OrderIntent
from src.execution.protocols import BinanceOrderHost, accepts_kwarg as _accepts_kwarg
from src.infrastructure.binance.price_filters import check_percent_price_by_side

_AMBIGUOUS_ERRORS = (ServerError, requests.exceptions.RequestException, TimeoutError, ConnectionError, OSError)
_AMBIGUOUS_BINANCE_CODES = frozenset({-1007, -1001})
_STOP_ORDER_TYPES = frozenset({"STOP_LOSS", "STOP_LOSS_LIMIT", "STOP_MARKET"})


def _is_ambiguous_client_error(exc: Exception) -> bool:
    return isinstance(exc, ClientError) and getattr(exc, "error_code", None) in _AMBIGUOUS_BINANCE_CODES


def check_market_bracket(broker: BinanceOrderHost, intent: OrderIntent, *, fx: float = 1.0) -> tuple[bool, str]:
    """For MARKET orders, verify live ticker sits strictly inside (stop_loss, take_profit)."""
    if str(intent.order_type or "market").lower() != "market":
        return True, ""
    get_ticker = getattr(broker.client, "get_ticker_price", None)
    if not callable(get_ticker):
        return True, ""
    try:
        ticker = float(get_ticker(broker.exec_symbol) or 0.0)
    except Exception as e:  # noqa: BLE001
        return False, f"ticker_price_error: {e}"
    if ticker <= 0:
        return False, "ticker_price_unavailable"
    position_side = str(intent.side or "").upper()
    sl = broker._to_exec_price(float(intent.stop_loss), fx)
    tp = broker._to_exec_price(float(intent.take_profit), fx)
    if position_side == "LONG":
        if not (sl < ticker < tp):
            return False, f"market_bracket_invalid: LONG requires sl ({sl}) < ticker ({ticker}) < tp ({tp})"
    else:
        if not (tp < ticker < sl):
            return False, f"market_bracket_invalid: SHORT requires tp ({tp}) < ticker ({ticker}) < sl ({sl})"
    return True, ""


def preflight_order(broker: BinanceOrderHost, intent: OrderIntent) -> tuple[bool, str]:
    """Validate stablecoin FX peg, Binance PERCENT_PRICE_BY_SIDE, and market bracket."""
    try:
        fx = broker._fx_rate(strict=True)
    except Exception as e:  # noqa: BLE001 - fail closed on stablecoin depeg / FX error
        return False, str(e)
    get_filters = getattr(broker.client, "get_price_filters", None)
    if not callable(get_filters):
        ok_m, why_m = check_market_bracket(broker, intent, fx=fx)
        if not ok_m:
            return False, why_m
        return True, "price_filters_unavailable"
    try:
        filters = get_filters(broker.exec_symbol)
    except Exception as e:  # noqa: BLE001
        return False, f"price_filters_error: {e}"
    if filters is None:
        return False, "price_filters_unavailable"
    get_avg = getattr(broker.client, "get_avg_price", None)
    if not callable(get_avg):
        return False, "avg_price_unavailable"
    try:
        avg = float(get_avg(broker.exec_symbol) or 0.0)
    except Exception as e:  # noqa: BLE001
        return False, f"avg_price_error: {e}"
    if avg <= 0:
        return False, "avg_price_unavailable"

    position_side = str(intent.side or "").upper()
    entry_side = "BUY" if position_side == "LONG" else "SELL"
    exit_side = broker._exit_side(position_side)
    checks = []
    if str(intent.order_type or "market").lower() == "limit":
        px = intent.limit_price if intent.limit_price is not None else intent.entry_ref
        checks.append((entry_side, broker._to_exec_price(float(px), fx), "entry_limit"))
    checks.append((exit_side, broker._to_exec_price(float(intent.take_profit), fx), "take_profit"))
    checks.append((exit_side, broker._to_exec_price(float(intent.stop_loss), fx), "stop_loss"))
    # Also validate buffered stop-limit price (wider than stop_loss trigger) against PERCENT_PRICE_BY_SIDE.
    try:
        from src.execution.audit_params import cost_model
        from src.execution.executor import buffered_sl
        slip = float((cost_model(broker.symbol) or {}).get("sl_slippage_buffer") or 0.0)
        if slip > 0:
            sl_lim = buffered_sl(float(intent.stop_loss), slip, position_side)
            if sl_lim > 0:
                checks.append((exit_side, broker._to_exec_price(sl_lim, fx), "stop_limit"))
    except Exception:  # noqa: BLE001
        pass
    for order_side, price, label in checks:
        ok, detail = check_percent_price_by_side(filters, order_side, price, avg)
        if not ok:
            return False, f"{label}: {detail}"
    ok_m, why_m = check_market_bracket(broker, intent, fx=fx)
    if not ok_m:
        return False, why_m
    return True, ""


def place_partial_close_order(
    broker: BinanceOrderHost,
    symbol: str,
    side: str,
    qty: float,
    *,
    client_order_id: Optional[str] = None,
) -> Optional[float]:
    """Execute a partial market close (AUTO_REPAY) on the exit side.

    Returns filled qty, None on definite rejection, or raises AmbiguousOrderError
    on timeout/5xx/-1007/-1001 so the caller resolves via client_order_id before retrying.
    """
    from src.execution.binance_broker import AmbiguousOrderError

    broker._last_partial_order_id = None
    if symbol.upper() != broker.symbol or qty <= 0:
        return None
    fn = getattr(broker.client, "execute_partial_market_close", None)
    if not callable(fn):
        return None
    kwargs: dict[str, Any] = {}
    if client_order_id and _accepts_kwarg(fn, "client_order_id"):
        kwargs["client_order_id"] = client_order_id
    if _accepts_kwarg(fn, "raise_ambiguous"):
        kwargs["raise_ambiguous"] = True
    try:
        filled = fn(broker.exec_symbol, str(side).upper(), float(qty), **kwargs)
    except ClientError as exc:
        if _is_ambiguous_client_error(exc):
            raise AmbiguousOrderError(
                f"ambiguous partial close ({exc.error_code}): {exc.error_message}",
                client_order_id=client_order_id,
            ) from exc
        return None
    except _AMBIGUOUS_ERRORS as exc:
        raise AmbiguousOrderError(
            f"ambiguous partial close ({type(exc).__name__}): {exc}",
            client_order_id=client_order_id,
        ) from exc
    except Exception:  # noqa: BLE001
        return None
    resp = getattr(broker.client, "_last_order_response", None)
    if isinstance(resp, dict) and resp.get("orderId") is not None:
        resp_coid = resp.get("clientOrderId")
        resp_side = resp.get("side")
        coid_ok = (not client_order_id) or (not resp_coid) or (str(resp_coid) == str(client_order_id)[:36])
        side_ok = (not resp_side) or (str(resp_side).upper() == str(side).upper())
        if coid_ok and side_ok:
            broker._last_partial_order_id = str(resp.get("orderId"))
    return filled


def resolve_submitted_order(broker: BinanceOrderHost, symbol: str, client_order_id: str) -> tuple[str, Optional[dict]]:
    """Query exchange for an ambiguous client_order_id: ('found'|'not_found'|'unknown', order)."""
    if symbol.upper() != broker.symbol or not client_order_id:
        return "unknown", None
    query_fn = getattr(broker.client, "query_margin_order_by_client_id", None)
    if callable(query_fn):
        try:
            return query_fn(broker.exec_symbol, client_order_id)
        except Exception:  # noqa: BLE001
            return "unknown", None
    get_order = getattr(broker.client, "get_margin_order", None)
    if callable(get_order) and _accepts_kwarg(get_order, "orig_client_order_id"):
        try:
            resp = get_order(broker.exec_symbol, orig_client_order_id=client_order_id)
            if isinstance(resp, dict) and resp.get("orderId") is not None:
                return "found", resp
        except ClientError as e:
            if e.error_code == -2013:
                return "not_found", None
        except Exception:  # noqa: BLE001
            pass
    return "unknown", None


def recover_ambiguous_submission(
    broker: BinanceOrderHost,
    *,
    ambiguous_error_cls: type[Exception],
    client_order_id: Optional[str],
    bside: str,
    qty: float,
    stop_loss: Optional[float],
    take_profit: Optional[float],
    order_type: str,
    limit_price: Optional[float] = None,
    expires_ts: Optional[int] = None,
    exc: Exception,
) -> Optional[str]:
    """On network/5xx timeout, verify via origClientOrderId/position before failing."""
    status, resp = (
        broker.resolve_submitted_order(broker.symbol, client_order_id)
        if client_order_id else ("unknown", None)
    )
    if status == "found" and isinstance(resp, dict):
        oid = resp.get("orderId")
        ostatus = str(resp.get("status") or "").upper()
        exec_qty = float(resp.get("executedQty") or 0.0)
        if ostatus in ("CANCELED", "CANCELLED", "REJECTED", "EXPIRED") and exec_qty <= 0:
            return None
        if oid is not None:
            server_ts = normalize_ts_ms(resp.get("transactTime") or resp.get("updateTime") or resp.get("time") or 0)
            now_ts = int(time.time() * 1000)
            broker._pending = {
                "side": bside, "qty": float(qty), "sl": stop_loss, "tp": take_profit,
                "order_id": str(oid),
                "ts": server_ts or now_ts,
                "transact_ts": server_ts,
                "entry_ref": float(limit_price or 0.0),
                "order_type": order_type,
                "client_order_id": client_order_id,
            }
            if order_type == "limit":
                broker._pending["limit_price"] = float(limit_price or 0.0)
                broker._pending["expires_ts"] = int(expires_ts) if expires_ts is not None else None
            return str(oid)
    if status == "not_found":
        try:
            if broker._fetch_signed_net_qty() == 0.0:
                return None
        except Exception:  # noqa: BLE001
            pass
    ambiguous_cls: Any = ambiguous_error_cls
    raise ambiguous_cls(
        f"ambiguous {order_type} order submission ({type(exc).__name__}): {exc}",
        client_order_id=client_order_id,
    ) from exc


def place_market_order(
    broker: BinanceOrderHost,
    symbol: str,
    side: str,
    qty: float,
    *,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
    client_order_id: Optional[str] = None,
) -> Optional[str]:
    if symbol.upper() != broker.symbol or qty <= 0:
        return None
    if broker._pending is not None:
        return None
    try:
        fx = broker._fx_rate(strict=True)
        already_open = broker._fetch_net_qty() > 0
    except Exception:  # noqa: BLE001 - depeg or unknown broker state: never place a new order
        return None
    if already_open:
        return None
    bside = "LONG" if side.upper() == "BUY" else "SHORT"
    exec_sl = broker._to_exec_price(float(stop_loss), fx) if stop_loss is not None else None
    exec_tp = broker._to_exec_price(float(take_profit), fx) if take_profit is not None else None
    fn = broker.client.place_market_order
    kwargs: dict[str, Any] = {}
    if client_order_id and _accepts_kwarg(fn, "client_order_id"):
        kwargs["client_order_id"] = client_order_id
    if _accepts_kwarg(fn, "raise_ambiguous"):
        kwargs["raise_ambiguous"] = True
    try:
        oid = fn(broker.exec_symbol, side, float(qty), **kwargs)
    except ClientError as exc:
        if _is_ambiguous_client_error(exc):
            return broker._recover_ambiguous_submission(
                client_order_id=client_order_id, bside=bside, qty=float(qty),
                stop_loss=exec_sl, take_profit=exec_tp, order_type="market", exc=exc,
            )
        return None
    except _AMBIGUOUS_ERRORS as exc:
        return broker._recover_ambiguous_submission(
            client_order_id=client_order_id, bside=bside, qty=float(qty),
            stop_loss=exec_sl, take_profit=exec_tp, order_type="market", exc=exc,
        )
    except Exception:  # noqa: BLE001
        return None
    if oid is None:
        return None
    resp = getattr(broker.client, "_last_order_response", None)
    transact_ts = 0
    sync_entry_price = 0.0
    if isinstance(resp, dict) and str(resp.get("orderId")) == str(oid):
        transact_ts = normalize_ts_ms(resp.get("transactTime") or 0)
        try:
            ex_q = float(resp.get("executedQty") or 0.0)
            cum_q = float(resp.get("cummulativeQuoteQty") or 0.0)
            if ex_q > 0 and cum_q > 0:
                sync_entry_price = cum_q / ex_q
        except (TypeError, ValueError):
            sync_entry_price = 0.0
    now_ts = int(time.time() * 1000)
    broker._pending = {
        "side": bside, "qty": float(qty), "sl": exec_sl, "tp": exec_tp,
        "order_id": str(oid), "ts": transact_ts or now_ts,
        "transact_ts": transact_ts, "entry_ref": 0.0,
        "sync_entry_price": sync_entry_price,
        "order_type": "market", "client_order_id": client_order_id,
    }
    return str(oid)


def place_limit_order(
    broker: BinanceOrderHost,
    symbol: str,
    side: str,
    qty: float,
    price: float,
    *,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
    expires_ts: Optional[int] = None,
    client_order_id: Optional[str] = None,
) -> Optional[str]:
    """Place a GTC limit entry; fills are detected by `_poll` (position appears)."""
    if symbol.upper() != broker.symbol or qty <= 0 or price <= 0:
        return None
    if broker._pending is not None or broker._cancel_remainder:
        return None
    try:
        fx = broker._fx_rate(strict=True)
        already_open = broker._fetch_net_qty() > 0
    except Exception:  # noqa: BLE001 - depeg or unknown broker state: never place a new order
        return None
    if already_open:
        return None
    bside = "LONG" if side.upper() == "BUY" else "SHORT"
    exec_price = broker._to_exec_price(float(price), fx)
    exec_sl = broker._to_exec_price(float(stop_loss), fx) if stop_loss is not None else None
    exec_tp = broker._to_exec_price(float(take_profit), fx) if take_profit is not None else None
    fn = broker.client.place_limit_order
    kwargs: dict[str, Any] = {}
    if client_order_id and _accepts_kwarg(fn, "client_order_id"):
        kwargs["client_order_id"] = client_order_id
    if _accepts_kwarg(fn, "raise_ambiguous"):
        kwargs["raise_ambiguous"] = True
    try:
        oid = fn(broker.exec_symbol, side, float(qty), float(exec_price), **kwargs)
    except ClientError as exc:
        if _is_ambiguous_client_error(exc):
            return broker._recover_ambiguous_submission(
                client_order_id=client_order_id, bside=bside, qty=float(qty),
                stop_loss=exec_sl, take_profit=exec_tp, order_type="limit",
                limit_price=float(exec_price), expires_ts=expires_ts, exc=exc,
            )
        return None
    except _AMBIGUOUS_ERRORS as exc:
        return broker._recover_ambiguous_submission(
            client_order_id=client_order_id, bside=bside, qty=float(qty),
            stop_loss=exec_sl, take_profit=exec_tp, order_type="limit",
            limit_price=float(exec_price), expires_ts=expires_ts, exc=exc,
        )
    except Exception:  # noqa: BLE001
        return None
    if oid is None:
        return None
    resp = getattr(broker.client, "_last_order_response", None)
    placed_ts = 0
    if isinstance(resp, dict) and str(resp.get("orderId")) == str(oid):
        placed_ts = normalize_ts_ms(resp.get("transactTime") or 0)
    broker._pending = {
        "side": bside, "qty": float(qty), "sl": exec_sl, "tp": exec_tp,
        "order_id": str(oid), "ts": placed_ts or int(time.time() * 1000),
        "entry_ref": float(exec_price), "order_type": "limit",
        "limit_price": float(exec_price),
        "expires_ts": int(expires_ts) if expires_ts is not None else None,
        "client_order_id": client_order_id,
    }
    return str(oid)


def place_oco_order(
    broker: BinanceOrderHost,
    symbol: str,
    side: str,
    qty: float,
    price: float,
    stop_price: float,
    stop_limit_price: float,
) -> bool:
    if symbol.upper() != broker.symbol:
        return False
    fx = broker._fx_rate(strict=False)
    exec_tp = broker._to_exec_price(float(price), fx)
    exec_sl = broker._to_exec_price(float(stop_price), fx)
    exec_sl_lim = broker._to_exec_price(float(stop_limit_price), fx)
    ok = False
    fn = broker.client.place_oco_order
    oco_kw: dict[str, Any] = {"raise_ambiguous": True} if _accepts_kwarg(fn, "raise_ambiguous") else {}
    for attempt in range(2):
        try:
            ok = bool(fn(broker.exec_symbol, side, qty, exec_tp, exec_sl, exec_sl_lim, **oco_kw))
            break
        except Exception as exc:  # noqa: BLE001
            if attempt == 0 and (isinstance(exc, _AMBIGUOUS_ERRORS) or _is_ambiguous_client_error(exc)):
                # Before retrying an ambiguous OCO timeout, verify if exchange already accepted it!
                try:
                    if has_active_exit_orders(broker, symbol, side, qty):
                        ok = True
                        break
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(0.5)
                continue
            return False
    if ok and broker._tracked is not None:
        side_u = str(side or "").upper()
        broker._tracked["sl"] = broker._round_exit_price(float(exec_sl), side_u)
        broker._tracked["tp"] = broker._round_exit_price(float(exec_tp), side_u)
    return ok


def has_active_exit_orders(broker: BinanceOrderHost, symbol: str, side: str, qty: float) -> bool:
    """True when an active opposite-side stop-loss exit order covers >=90% of this position."""
    if symbol.upper() != broker.symbol:
        return False
    fn = getattr(broker.client, "get_active_orders", None)
    if fn is None:
        return False
    orders = fn(broker.exec_symbol) or []
    want = str(side).upper()
    need = float(qty or 0.0)
    p_qty, _, tol, _ = broker._instrument_specs()
    from src.execution.manual_margin import floor_qty
    lot_step = 10 ** (-p_qty) if p_qty >= 0 else 0.0
    expected = floor_qty(need, p_qty) if want == "SELL" else round(need, p_qty)
    margin = max(1e-9, lot_step, tol)
    min_acceptable = max(expected * 0.9, expected - margin) if expected > 0 else 0.0
    for o in orders:
        try:
            if str(getattr(o, "side", "")).upper() != want:
                continue
            if str(getattr(o, "status", "")).upper() in ("CANCELED", "CANCELLED", "FILLED", "EXPIRED", "REJECTED"):
                continue
            # When order objects carry a Binance order type, require an actual STOP_LOSS leg
            # (a lone LIMIT_MAKER TP without a stop-loss leaves downside completely unprotected!).
            otype = str(getattr(o, "order_type", None) or getattr(o, "type", None) or "").strip().upper()
            if otype and otype not in _STOP_ORDER_TYPES:
                continue
            orig = float(getattr(o, "orig_qty", 0.0) or 0.0)
            if orig > 0 and orig + 1e-9 >= min_acceptable:
                return True
        except (TypeError, ValueError):
            continue
    return False


def account_equity_usdt(broker: BinanceOrderHost) -> float:
    """Realtime cross-margin account net equity in USDT terms (via BTC net asset)."""
    try:
        acct = broker.client.get_cross_margin_account()
        btc = float(getattr(acct, "total_net_asset_of_btc", 0.0) or 0.0)
        px = float(broker.client.get_ticker_price("BTCUSDT") or 0.0)
        if btc > 0 and px > 0:
            return btc * px
        total = 0.0
        for a in getattr(acct, "assets", []) or []:
            net = float(getattr(a, "net_asset", 0.0) or 0.0)
            asset = str(getattr(a, "asset", ""))
            if asset == "USDT":
                total += net
            elif asset and net:
                p = float(broker.client.get_ticker_price(asset + "USDT") or 0.0)
                total += net * p
        return total
    except Exception:  # noqa: BLE001
        return 0.0
