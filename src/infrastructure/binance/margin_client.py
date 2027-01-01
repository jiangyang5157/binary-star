import os
import time
from typing import Any, List, Optional
import requests
from binance.spot import Spot
from binance.error import ClientError, ServerError
from src.utils.logger_utils import setup_logger
from src.infrastructure.binance.net_config import get_api_timeout_seconds
from src.infrastructure.exchange.models import (
    MarginAccountSummary,
    MarginAsset,
    MarginOrder,
    MarginPosition
)

logger = setup_logger(__name__)

class _ClockSyncedSpot(Spot):
    """Spot client with optional Binance server-time offset and widened recvWindow to avoid -1021."""

    def __init__(self, *args, time_offset_ms: int = 0, recv_window: int = 10_000, **kwargs):
        super().__init__(*args, **kwargs)
        self._time_offset_ms = int(time_offset_ms)
        self._recv_window = int(recv_window)

    def sign_request(self, http_method, url_path, payload=None):
        if payload is None:
            payload = {}
        payload["timestamp"] = int(time.time() * 1000) + int(self._time_offset_ms)
        if "recvWindow" not in payload and self._recv_window > 0:
            payload["recvWindow"] = self._recv_window
        query_string = self._prepare_params(payload)
        payload["signature"] = self._get_sign(query_string)
        return self.send_request(http_method, url_path, payload)


class BinanceMarginClient:
    """
    Client for Binance Spot Margin (Cross) operations.
    Focused on managing orders and monitoring account state (borrowing/risk).
    """

    def __init__(self, api_key: Optional[str] = None, api_secret: Optional[str] = None):
        key = api_key or os.environ.get("BINANCE_API_KEY")
        secret = api_secret or os.environ.get("BINANCE_API_SECRET")

        if not key or not secret:
            logger.error("API key or secret missing | margin operations require authentication")
            raise ValueError("Authenticated access required for Margin operations.")

        # binance.spot.Spot takes the HTTP timeout as a constructor kwarg (it is
        # forwarded as the request's "timeout"); the default is None, i.e. block
        # forever. There is no REQUEST_TIMEOUT attribute on this client — setting
        # one silently did nothing (observed as "read timeout=None" in the log).
        self.timeout = get_api_timeout_seconds()
        self.client = _ClockSyncedSpot(api_key=key, api_secret=secret, timeout=self.timeout, recv_window=10_000)
        self._sync_server_time_offset()
        logger.info(f"margin client HTTP timeout | {self.timeout}s")
        self._precisions_cache: dict = {}  # symbol → (p_qty, p_price, tolerance)
        self._entry_cache: dict = {}  # symbol → (net_qty, avg_entry, monotonic_ts)
        self._entry_cache_ttl_s: float = 60.0
        self._price_filters_cache: dict = {}  # symbol → exchangeInfo filters
        self._last_order_response: Optional[dict] = None
        logger.info("initialized for Spot Margin access")

    def _sync_server_time_offset(self) -> None:
        """Measure Binance server-time offset once at startup so clock skew never triggers -1021."""
        try:
            t0 = int(time.time() * 1000)
            res = self.client.time()
            t1 = int(time.time() * 1000)
            srv = int((res or {}).get("serverTime") or 0)
            if srv > 0:
                offset = srv - ((t0 + t1) // 2)
                self.client._time_offset_ms = offset
                if abs(offset) > 500:
                    logger.info(f"margin client server time offset synced | offset_ms={offset}")
        except Exception as e:
            logger.debug(f"margin client server time sync skipped | error={e}")

    def invalidate_entry_cache(self, symbol: Optional[str] = None) -> None:
        """Drop cached FIFO entry price (must be called on fill/exit so same-qty re-entries never reuse stale prices)."""
        if symbol is None:
            self._entry_cache.clear()
        else:
            self._entry_cache.pop(str(symbol).upper(), None)

    def close(self):
        """Release the underlying HTTP session to prevent connection leaks."""
        try:
            if hasattr(self.client, 'session'):
                self.client.session.close()
        except Exception as e:
            logger.warning("margin client close failed | error=%s", e)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def get_cross_margin_account(self) -> MarginAccountSummary:
        """
        Fetches Cross Margin account details.
        API: GET /sapi/v1/margin/account
        """
        try:
            resp = self.client.margin_account()
            
            assets = [
                MarginAsset(
                    asset=a['asset'],
                    free=float(a['free']),
                    locked=float(a['locked']),
                    borrowed=float(a['borrowed']),
                    interest=float(a['interest']),
                    net_asset=float(a['netAsset'])
                ) for a in resp.get('userAssets', [])
                if float(a['free']) > 0 or float(a['borrowed']) > 0 or float(a['locked']) > 0
            ]

            return MarginAccountSummary(
                total_asset_of_btc=float(resp.get('totalAssetOfBtc', 0)),
                total_liability_of_btc=float(resp.get('totalLiabilityOfBtc', 0)),
                total_net_asset_of_btc=float(resp.get('totalNetAssetOfBtc', 0)),
                margin_level=float(resp.get('marginLevel', 999.0)),
                status=resp.get('tradeEnabled', False) and 'NORMAL' or 'BLOCKED', # Simplified status
                assets=assets
            )
        except ClientError as e:
            logger.error(f"margin account fetch failed | error={e.error_message}")
            raise
        except ServerError as e:
            logger.error(f"margin account fetch failed (server) | status={e.status_code}")
            raise
        except Exception as e:
            logger.error(f"margin account fetch error | error={e}")
            raise

    def get_active_orders(self, symbol: Optional[str] = None) -> List[MarginOrder]:
        """
        Fetches open Margin orders.
        API: GET /sapi/v1/margin/openOrders
        """
        try:
            # Note: Binance SAPI openOrders for margin
            resp = self.client.margin_open_orders(symbol=symbol)
            
            orders = []
            for o in resp:
                try:
                    orders.append(MarginOrder(
                        symbol=o.get('symbol', 'UNKNOWN'),
                        order_id=str(o.get('orderId', '')),
                        client_order_id=o.get('clientOrderId', ''),
                        price=float(o.get('price', 0)),
                        orig_qty=float(o.get('origQty', o.get('qty', 0))),
                        executed_qty=float(o.get('executedQty', 0)),
                        status=o.get('status', 'UNKNOWN'),
                        time_in_force=o.get('timeInForce', 'GTC'),
                        type=o.get('type', 'LIMIT'),
                        side=o.get('side', 'BUY'),
                        update_time=o.get('updateTime', 0),
                        stop_price=float(o.get('stopPrice', 0))
                    ))
                except Exception as ex:
                    logger.error(f"order parse failed | order={o} | error={ex}")
            return orders
        except ClientError as e:
            logger.error(f"open orders fetch failed | error={e.error_message}")
            raise
        except ServerError as e:
            logger.error(f"open orders fetch failed (server) | status={e.status_code}")
            raise

    def get_open_orders(self, symbol: Optional[str] = None) -> list[dict]:
        """Fetches raw open Margin order dicts.
        API: GET /sapi/v1/margin/openOrders
        """
        try:
            resp = self.client.margin_open_orders(symbol=symbol)
            return [dict(o) for o in (resp or []) if isinstance(o, dict)]
        except ClientError as e:
            logger.error(f"open orders fetch failed | error={e.error_message}")
            raise
        except ServerError as e:
            logger.error(f"open orders fetch failed (server) | status={e.status_code}")
            raise

    def get_ticker_price(self, symbol: str) -> float:
        """
        Fetches the latest price for a symbol.
        API: GET /api/v3/ticker/price
        """
        try:
            resp = self.client.ticker_price(symbol=symbol)
            return float(resp.get('price', 0))
        except Exception as e:
            logger.error(f"ticker price fetch failed | symbol={symbol} | error={e}")
            return 0.0

    def get_price_filters(self, symbol: str) -> Optional[list[dict]]:
        """Cached exchangeInfo filters for spot/margin price-band preflight."""
        sym = str(symbol).upper()
        if sym in self._price_filters_cache:
            return self._price_filters_cache[sym]
        try:
            resp = self.client.exchange_info(symbol=sym)
            filters = None
            if isinstance(resp, dict):
                symbols = resp.get("symbols")
                if isinstance(symbols, list) and symbols:
                    match = next(
                        (s for s in symbols if isinstance(s, dict) and str(s.get("symbol") or "").upper() == sym),
                        symbols[0] if isinstance(symbols[0], dict) else None,
                    )
                    if isinstance(match, dict) and isinstance(match.get("filters"), list):
                        filters = list(match["filters"])
                elif isinstance(resp.get("filters"), list):
                    filters = list(resp["filters"])
            if not filters:
                logger.error(f"price filters missing in exchangeInfo | symbol={sym}")
                return None
            self._price_filters_cache[sym] = filters
            return filters
        except Exception as e:  # noqa: BLE001 - caller decides fail-closed behavior
            logger.error(f"price filters fetch failed | symbol={sym} | error={e}")
            return None

    def get_avg_price(self, symbol: str) -> float:
        """Average trade price over the exchange's avgPriceMins window (filter reference)."""
        try:
            resp = self.client.avg_price(symbol=symbol)
            return float((resp or {}).get("price") or 0)
        except Exception as e:  # noqa: BLE001
            logger.error(f"avg price fetch failed | symbol={symbol} | error={e}")
            return 0.0

    def get_symbol_position(self, symbol: str) -> Optional[MarginPosition]:
        """
        Derived helper to get the net position for a specific symbol.
        Calculates net quantity for the base asset.
        """
        # This is a bit complex in Spot Margin because it's asset-based, not symbol-based.
        # We look at the base asset corresponding to the symbol.
        summary = self.get_cross_margin_account()
        
        # Assumption: standard pairs. This is a simplified version.
        # We'll just look for the base asset of the symbol.
        from src.utils.symbol_utils import split_symbol
        base_asset, quote = split_symbol(symbol)

        target_asset = next((a for a in summary.assets if a.asset == base_asset), None)

        if not target_asset:
            return None

        return MarginPosition(
            symbol=symbol,
            base_asset=base_asset,
            quote_asset=quote,
            net_qty=target_asset.net_asset,
            borrowed=target_asset.borrowed,
            free=target_asset.free,
            locked=target_asset.locked
        )

    # --- Write Operations / Execution ---

    def cancel_all_symbol_orders(self, symbol: str) -> bool:
        """Cancels all active margin orders for a given symbol."""
        try:
            self.client.margin_open_orders_cancellation(symbol=symbol)
            logger.info(f"all orders cancelled | symbol={symbol}")
            return True
        except ClientError as e:
            # -2011 represents 'Unknown order sent', indicating no open orders were found.
            if e.error_code == -2011:
                return True
            logger.error(f"cancel orders failed | symbol={symbol} | error={e.error_message}")
            return False
        except ServerError as e:
            logger.error(f"cancel orders failed (server) | symbol={symbol} | status={e.status_code}")
            return False

    def _get_precisions(self, symbol: str):
        """Loads precisions and tolerances from config. Cached per symbol."""
        if symbol in self._precisions_cache:
            return self._precisions_cache[symbol]

        from src.pipeline.symbol_config import load_symbol_config

        sym_cfg = load_symbol_config(symbol)
        p_qty = int(sym_cfg["precision_qty"])
        p_price = int(sym_cfg["precision_price"])
        tolerance = float(sym_cfg.get("net_qty_tolerance", 0.0001))

        result = (p_qty, p_price, tolerance)
        self._precisions_cache[symbol] = result
        return result

    def _get_min_order_qty(self, symbol: str) -> float:
        try:
            from src.pipeline.symbol_config import load_symbol_config
            return float(load_symbol_config(symbol).get("min_order_qty", 0.0) or 0.0)
        except Exception:  # noqa: BLE001
            return 0.0

    def execute_market_close(self, symbol: str) -> bool:
        """Closes any open net position for the symbol with a Market order."""
        pos = self.get_symbol_position(symbol)
        p_qty, _, tolerance = self._get_precisions(symbol)
        
        if not pos or abs(pos.net_qty) < tolerance:
            return True # Nothing to close
        
        side = "BUY" if pos.net_qty < 0 else "SELL"
        raw_qty = abs(pos.net_qty)
        if side == "SELL":
            from src.execution.manual_margin import floor_qty
            free = float(getattr(pos, "free", 0.0) or 0.0)
            usable = min(raw_qty, free) if free > 0 else raw_qty
            qty = floor_qty(usable, p_qty)
        else:
            qty = round(raw_qty, p_qty)

        min_qty = self._get_min_order_qty(symbol)
        if qty <= 0 or (min_qty > 0 and qty < min_qty):
            logger.warning(
                f"market close skipped: qty below min_order_qty | symbol={symbol} | side={side} | qty={qty} | min_qty={min_qty}"
            )
            return False
        
        try:
            self.client.new_margin_order(
                symbol=symbol,
                side=side,
                type="MARKET",
                quantity=qty,
                sideEffectType="AUTO_REPAY"  # exit: repay borrowed asset after closing
            )
            logger.info(f"market closed | symbol={symbol} | qty={qty} | side={side}")
            return True
        except ClientError as e:
            logger.error(f"market close failed | symbol={symbol} | error={e.error_message}")
            return False
        except ServerError as e:
            logger.error(f"market close failed (server) | symbol={symbol} | status={e.status_code}")
            return False
        except requests.exceptions.RequestException as e:
            logger.error(f"market close failed (network) | symbol={symbol} | error={e}")
            return False

    def execute_partial_market_close(self, symbol: str, side: str, qty: float, *,
                                     client_order_id: Optional[str] = None,
                                     raise_ambiguous: bool = False) -> float | None:
        """Market-close a specific quantity on the given exit side. For one-shot partial TP.

        Uses directional floor_qty (never rounds up) and enforces min_order_qty.
        Returns actual executed qty, or None on definite failure; raises on ambiguous
        timeout/5xx/network errors when ``raise_ambiguous=True``.
        """
        from src.execution.manual_margin import floor_qty

        p_qty, _, _ = self._get_precisions(symbol)
        min_qty = self._get_min_order_qty(symbol)
        q = floor_qty(float(qty), p_qty)
        if q <= 0 or (min_qty > 0 and q < min_qty):
            logger.warning(
                f"partial market close skipped: qty below min_order_qty | symbol={symbol} | side={side} | qty={q} | min_qty={min_qty}"
            )
            return None
        kwargs = {
            "symbol": symbol,
            "side": str(side).upper(),
            "type": "MARKET",
            "quantity": q,
            "sideEffectType": "AUTO_REPAY",  # exit: repay borrowed asset after closing
        }
        if client_order_id:
            kwargs["newClientOrderId"] = str(client_order_id)[:36]
        self._last_order_response = None
        try:
            resp = self.client.new_margin_order(**kwargs)
            if isinstance(resp, dict):
                self._last_order_response = resp
            executed = (resp or {}).get('executedQty')
            if executed is None:
                logger.warning(f"partial market close: executedQty missing, assuming full fill | "
                               f"symbol={symbol} | requested={q}")
                filled = float(q)
            else:
                filled = float(executed)
            logger.info(f"partial market close | symbol={symbol} | "
                        f"requested={q} | filled={filled} | side={side}")
            return filled
        except ClientError as e:
            logger.error(f"partial market close failed | symbol={symbol} | code={e.error_code} | error={e.error_message}")
            if raise_ambiguous and e.error_code in (-1007, -1001):
                raise
            return None
        except (ServerError, requests.exceptions.RequestException, TimeoutError, OSError) as e:
            logger.error(f"partial market close ambiguous error | symbol={symbol} | coid={client_order_id} | error={e}")
            if raise_ambiguous:
                raise
            return None

    def place_market_order(self, symbol: str, side: str, qty: float, *,
                           client_order_id: Optional[str] = None,
                           raise_ambiguous: bool = False) -> Optional[int]:
        """Places a standard MARKET order on cross-margin (open a position)."""
        from src.execution.executor import floor_decimal_qty
        p_qty, _, _ = self._get_precisions(symbol)
        self._last_order_response = None
        params = dict(
            symbol=symbol,
            side=side,
            type="MARKET",
            quantity=floor_decimal_qty(qty, p_qty),
            sideEffectType="MARGIN_BUY",  # entry: auto-borrow to open long/short
        )
        if client_order_id:
            params["newClientOrderId"] = str(client_order_id)[:36]
        try:
            self._last_order_error = ""
            resp = self.client.new_margin_order(**params)
            self._last_order_response = resp if isinstance(resp, dict) else None
            order_id = resp.get("orderId") if isinstance(resp, dict) else None
            logger.info(f"market order placed | symbol={symbol} | side={side} | qty={qty} | order_id={order_id} | coid={client_order_id}")
            return order_id
        except ClientError as e:
            self._last_order_error = f"code={e.error_code} {e.error_message}"
            logger.error(f"market order failed | symbol={symbol} | code={e.error_code} | error={e.error_message}")
            if raise_ambiguous and e.error_code in (-1007, -1001):
                raise
            return None
        except (ServerError, requests.exceptions.RequestException, TimeoutError, OSError) as e:
            logger.error(f"market order ambiguous failure | symbol={symbol} | coid={client_order_id} | error={e}")
            if raise_ambiguous:
                raise
            return None

    def place_limit_order(self, symbol: str, side: str, qty: float, price: float, *,
                          client_order_id: Optional[str] = None,
                          raise_ambiguous: bool = False) -> Optional[int]:
        """Places a standard LIMIT order on cross-margin. Returns order_id or None on failure."""
        from src.execution.executor import floor_decimal_qty
        p_qty, p_price, _ = self._get_precisions(symbol)
        tag = str(client_order_id)[:36] if client_order_id else self._make_tag(symbol, "entry")
        self._last_order_response = None
        self._last_order_error = ""
        try:
            resp = self.client.new_margin_order(
                symbol=symbol,
                side=side,
                type="LIMIT",
                quantity=floor_decimal_qty(qty, p_qty),
                price=round(price, p_price),
                timeInForce="GTC",
                newClientOrderId=tag,
                sideEffectType="MARGIN_BUY"
            )
            self._last_order_response = resp if isinstance(resp, dict) else None
            order_id = resp.get('orderId') if isinstance(resp, dict) else None
            logger.info(f"order placed | tag={tag} | side={side} | symbol={symbol} | order_id={order_id} | price={price} | qty={qty}")
            return order_id
        except ClientError as e:
            self._last_order_error = f"code={e.error_code} {e.error_message}"
            logger.error(f"limit order failed | symbol={symbol} | code={e.error_code} | error={e.error_message}")
            if raise_ambiguous and e.error_code in (-1007, -1001):
                raise
            return None
        except (ServerError, requests.exceptions.RequestException, TimeoutError, OSError) as e:
            logger.error(f"limit order ambiguous failure | symbol={symbol} | tag={tag} | error={e}")
            if raise_ambiguous:
                raise
            return None

    def cancel_order(self, symbol: str, order_id: int) -> bool:
        """Cancels a specific margin order by ID."""
        try:
            self.client.cancel_margin_order(symbol=symbol, orderId=order_id)
            logger.info(f"order cancelled | order_id={order_id} | symbol={symbol}")
            return True
        except ClientError as e:
            if e.error_code == -2011:  # Unknown order (already filled/cancelled)
                logger.info(f"order already gone | order_id={order_id}")
                return True
            logger.error(f"cancel order failed | order_id={order_id} | error={e.error_message}")
            return False
        except ServerError as e:
            logger.error(f"cancel order failed (server) | order_id={order_id} | status={e.status_code}")
            return False

    @staticmethod
    def _round_price(value: float, decimals: int, side: str) -> float:
        """Directional exact Decimal round: SELL→floor, BUY→ceil (no IEEE-754 drift like 1.15*100->1.14)."""
        from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
        d = max(0, int(decimals))
        step = Decimal("1") if d == 0 else Decimal("1").scaleb(-d)
        q = Decimal(f"{float(value):.12f}")
        mode = ROUND_FLOOR if side == "SELL" else ROUND_CEILING
        return float(q.quantize(step, rounding=mode))

    @staticmethod
    def _make_tag(symbol: str, tag_type: str) -> str:
        """Build order tag for bot identification on exchange.

        Tag is set via newClientOrderId (entry) or listClientOrderId (OCO),
        so bot orders can be distinguished from user's manual orders.

        Format: bot_{symbol}_{type}_{ms_timestamp}
        """
        return f"bot_{symbol}_{tag_type}_{int(time.time() * 1000)}"

    @staticmethod
    def _fifo_avg_entry(trades: list, net_qty: float) -> float:
        """FIFO weighted average entry price from trade history.

        LONG (net_qty > 0): BUY opens, SELL closes → FIFO deduplicates buys.
        SHORT (net_qty < 0): SELL opens, BUY closes → FIFO deduplicates sells.
        Returns 0.0 if insufficient trade history to cover |net_qty|.
        """
        is_long = net_qty > 0
        abs_qty = abs(net_qty)
        open_side = "BUY" if is_long else "SELL"
        close_side = "SELL" if is_long else "BUY"

        # Sort by trade ID ascending (chronological)
        sorted_trades = sorted(trades, key=lambda t: t.get('id', 0))

        queue = []  # list of (price, qty) for open-side trades still "alive"
        for t in sorted_trades:
            is_buyer = t.get('isBuyer')
            side = "BUY" if is_buyer else "SELL"
            price = float(t.get('price', 0))
            qty = float(t.get('qty', 0))

            if side == open_side:
                queue.append((price, qty))
            elif side == close_side:
                remaining_close = qty
                while remaining_close > 0 and queue:
                    oldest_price, oldest_qty = queue[0]
                    if oldest_qty <= remaining_close:
                        remaining_close -= oldest_qty
                        queue.pop(0)
                    else:
                        queue[0] = (oldest_price, oldest_qty - remaining_close)
                        remaining_close = 0

        total_qty = sum(q for _, q in queue)

        # Trim excess from oldest end: when queue qty exceeds position qty,
        # older trades are residual from prior positions that were never fully
        # closed (e.g. manual partial exit).  Discard them so the weighted
        # average reflects only the current position's entry.
        while total_qty > abs_qty * 1.01 and queue:
            excess = total_qty - abs_qty
            oldest_price, oldest_qty = queue[0]
            if oldest_qty <= excess:
                total_qty -= oldest_qty
                queue.pop(0)
            else:
                queue[0] = (oldest_price, oldest_qty - excess)
                total_qty = abs_qty
                break

        if total_qty <= 0 or total_qty < abs_qty * 0.99:
            return 0.0  # Insufficient history

        return sum(p * q for p, q in queue) / total_qty

    def get_my_trades(self, symbol: str, limit: int = 500) -> list:
        """Recent margin trades for actual fill/exit/fee reconciliation (read-only).

        Raises on API failure: the broker must not fabricate a fill/exit from missing trades.
        """
        return self.client.margin_my_trades(symbol=symbol, limit=int(limit)) or []

    def get_avg_entry_price(self, symbol: str, net_qty: float) -> float:
        """Returns average entry price for current net position. Cached per symbol.

        Only calls margin_my_trades when net_qty changed from cached value.
        Paginates backward via endTime = min_time - 1 with trade-ID dedup and a
        strict page cap (max_pages=5) to prevent infinite loops on sparse IDs.
        Returns 0.0 if position is flat or trade history unavailable.
        """
        tolerance = 1e-8
        sym_u = str(symbol).upper()
        if abs(net_qty) < tolerance:
            self._entry_cache.pop(sym_u, None)
            return 0.0

        now_m = time.monotonic()
        cached = self._entry_cache.get(sym_u)
        cached_entry = 0.0
        if cached is not None:
            cached_qty, cached_entry, cached_ts = cached
            if abs(cached_qty - net_qty) < tolerance and (now_m - cached_ts) < float(getattr(self, "_entry_cache_ttl_s", 60.0)):
                return cached_entry

        # Net qty changed — fetch trade history backward and recompute
        all_trades = []
        seen_ids: set = set()
        end_time: Optional[int] = None
        max_pages = 5

        for _ in range(max_pages):
            kwargs = {'symbol': symbol, 'limit': 500}
            if end_time is not None:
                kwargs['endTime'] = end_time
            try:
                trades = self.client.margin_my_trades(**kwargs)
            except Exception as e:
                logger.error(f"myTrades fetch failed | symbol={symbol} | error={e}")
                return cached_entry if cached is not None else 0.0

            if not trades:
                break

            added = 0
            min_time: Optional[int] = None
            for idx, t in enumerate(trades):
                ttime = t.get('time')
                if ttime is not None:
                    tt = int(ttime)
                    if min_time is None or tt < min_time:
                        min_time = tt
                tid = t.get('id')
                key = tid if tid is not None else (ttime, t.get('price'), t.get('qty'), idx)
                if key in seen_ids:
                    continue
                seen_ids.add(key)
                all_trades.append(t)
                added += 1

            if added == 0:
                break

            # Check if we have enough coverage
            avg = self._fifo_avg_entry(all_trades, net_qty)
            if avg > 0:
                self._entry_cache[sym_u] = (net_qty, avg, time.monotonic())
                logger.info(f"avg_entry refreshed | symbol={sym_u} | entry={avg:.2f} | qty={net_qty}")
                return avg

            if len(trades) < 500:
                break

            if min_time is None or min_time <= 0:
                break
            end_time = min_time - 1

        # Exhausted pages, try one final calculation
        avg = self._fifo_avg_entry(all_trades, net_qty)
        if avg > 0:
            self._entry_cache[sym_u] = (net_qty, avg, time.monotonic())
            return avg

        logger.warning(f"avg_entry unavailable | symbol={sym_u} | qty={net_qty} | trades_scanned={len(all_trades)}")
        return cached_entry if cached is not None else 0.0

    def place_oco_order(self, symbol: str, side: str, qty: float, price: float, stop_price: float,
                        stop_limit_price: float, *, raise_ambiguous: bool = False) -> bool:
        """Places a standard OCO order to manage an existing position's exit.

        Prices are directionally rounded: TP toward current price (conservative fill),
        SL trigger away from current price (safe, earlier activation).
        SELL exit quantities are floored to precision_qty to avoid -2010 from base-fee dust.
        """
        p_qty, p_price, _ = self._get_precisions(symbol)
        side_u = str(side or "").upper()
        if side_u == "SELL":
            from src.execution.manual_margin import floor_qty
            exec_qty = floor_qty(float(qty), p_qty)
        else:
            exec_qty = round(float(qty), p_qty)
        min_qty = self._get_min_order_qty(symbol)
        if exec_qty <= 0 or (min_qty > 0 and exec_qty < min_qty):
            logger.error(
                f"OCO rejected locally: qty below min_order_qty | symbol={symbol} | side={side_u} | qty={exec_qty} | min_qty={min_qty}"
            )
            return False
        tag = self._make_tag(symbol, "oco")
        try:
            self.client.new_margin_oco_order(
                symbol=symbol,
                side=side_u,
                quantity=exec_qty,
                price=self._round_price(price, p_price, side_u),
                stopPrice=self._round_price(stop_price, p_price, side_u),
                stopLimitPrice=self._round_price(stop_limit_price, p_price, side_u),
                stopLimitTimeInForce="GTC",
                listClientOrderId=tag,
                sideEffectType="AUTO_REPAY",  # exit OCO: repay borrowed asset after closing
            )
            logger.info(f"OCO placed | tag={tag} | symbol={symbol} | side={side_u} | qty={exec_qty}")
            return True
        except ClientError as e:
            logger.error(f"OCO failed | symbol={symbol} | code={e.error_code} | error={e.error_message}")
            if raise_ambiguous and e.error_code in (-1007, -1001):
                raise
            return False
        except (ServerError, requests.exceptions.RequestException, TimeoutError, OSError) as e:
            logger.error(f"OCO failed (ambiguous) | symbol={symbol} | error={e}")
            if raise_ambiguous:
                raise
            return False
        except Exception as e:
            logger.error(f"OCO failed (network) | symbol={symbol} | error={e}")
            return False

    def place_otoco_order_response(self, symbol: str, side: str, qty: float, entry_price: float,
                                    tp_price: float, sl_trigger_price: float,
                                    sl_limit_price: float) -> Optional[dict]:
        """Places an OTOCO order specifying entry, and nested TP/SL.

        TP/SL prices are directionally rounded using the pending (exit) side:
        TP toward current price (conservative fill), SL trigger away (safe).
        """
        p_qty, p_price, _ = self._get_precisions(symbol)
        try:
            pending_side = "SELL" if side == "BUY" else "BUY"

            # Formulating parameters for SAPI OTOCO
            # Entry limit rounds conservatively (BUY -> floor, SELL -> ceil), which is the
            # opposite of exit rounding (_round_price(..., pending_side)).
            # AUTO_BORROW_REPAY borrows when needed on entry and auto-repays debt on fills.
            params = {
                "symbol": symbol,
                "workingType": "LIMIT",
                "workingSide": side,
                "workingPrice": self._round_price(entry_price, p_price, pending_side),
                "workingQuantity": round(qty, p_qty),
                "pendingQuantity": round(qty, p_qty),
                "workingTimeInForce": "GTC",
                "pendingSide": pending_side,
                "sideEffectType": "AUTO_BORROW_REPAY",
            }

            if side == "BUY":
                # Entry lower -> TP is higher(ABOVE), SL is lower(BELOW)
                params["pendingAboveType"] = "LIMIT_MAKER"
                params["pendingBelowType"] = "STOP_LOSS_LIMIT"
                params["pendingBelowTimeInForce"] = "GTC"

                params["pendingAbovePrice"] = self._round_price(tp_price, p_price, pending_side)
                params["pendingBelowStopPrice"] = self._round_price(sl_trigger_price, p_price, pending_side)
                params["pendingBelowPrice"] = self._round_price(sl_limit_price, p_price, pending_side)
            else:
                # Entry higher -> TP is lower(BELOW), SL is higher(ABOVE)
                params["pendingAboveType"] = "STOP_LOSS_LIMIT"
                params["pendingBelowType"] = "LIMIT_MAKER"
                params["pendingAboveTimeInForce"] = "GTC"

                params["pendingBelowPrice"] = self._round_price(tp_price, p_price, pending_side)
                params["pendingAboveStopPrice"] = self._round_price(sl_trigger_price, p_price, pending_side)
                params["pendingAbovePrice"] = self._round_price(sl_limit_price, p_price, pending_side)
            
            resp = self.client.sign_request("POST", "/sapi/v1/margin/order/otoco", params)
            order_list_id = resp.get("orderListId")
            logger.info(f"OTOCO placed | symbol={symbol} | order_list_id={order_list_id}")
            return resp if isinstance(resp, dict) and order_list_id is not None else None
        except Exception as e:
            logger.error(f"OTOCO failed | symbol={symbol} | error={e}")
            return None

    def place_otoco_order(self, symbol: str, side: str, qty: float, entry_price: float,
                          tp_price: float, sl_trigger_price: float,
                          sl_limit_price: float) -> Optional[int]:
        resp = self.place_otoco_order_response(
            symbol, side, qty, entry_price, tp_price, sl_trigger_price, sl_limit_price)
        return int(resp["orderListId"]) if resp and resp.get("orderListId") is not None else None

    def get_margin_order_list(self, order_list_id: int) -> Optional[dict]:
        """Read one margin OCO/OTOCO order list (read-only)."""
        try:
            resp = self.client.get_margin_oco_order(orderListId=int(order_list_id))
            return resp if isinstance(resp, dict) else None
        except Exception as e:  # noqa: BLE001
            logger.error(f"margin order list fetch failed | order_list_id={order_list_id} | error={e}")
            return None

    def get_margin_order(self, symbol: str, order_id=None, *,
                         orig_client_order_id: Optional[str] = None) -> Optional[dict]:
        """Read one margin order's fill status (read-only) by orderId or origClientOrderId."""
        try:
            kwargs: dict[str, Any] = {"symbol": symbol}
            if order_id is not None:
                kwargs["orderId"] = int(order_id)
            elif orig_client_order_id:
                kwargs["origClientOrderId"] = str(orig_client_order_id)
            else:
                return None
            resp = self.client.margin_order(**kwargs)
            return resp if isinstance(resp, dict) else None
        except Exception as e:  # noqa: BLE001
            logger.error(
                f"margin order fetch failed | symbol={symbol} | order_id={order_id} | orig_client_order_id={orig_client_order_id} | error={e}"
            )
            return None

    def query_margin_order_by_client_id(self, symbol: str, orig_client_order_id: str) -> tuple[str, Optional[dict]]:
        """Query an order by origClientOrderId, distinguishing not-found (-2013) from unknown errors.

        Returns ("found", order_dict), ("not_found", None), or ("unknown", None).
        """
        if not orig_client_order_id:
            return "unknown", None
        try:
            resp = self.client.margin_order(symbol=symbol, origClientOrderId=str(orig_client_order_id))
            if isinstance(resp, dict):
                return "found", resp
            return "unknown", None
        except ClientError as e:
            if e.error_code == -2013:
                return "not_found", None
            logger.error(
                f"margin order lookup client error | symbol={symbol} | orig_client_order_id={orig_client_order_id} | error={e.error_message}"
            )
            return "unknown", None
        except Exception as e:  # noqa: BLE001
            logger.error(
                f"margin order lookup failed | symbol={symbol} | orig_client_order_id={orig_client_order_id} | error={e}"
            )
            return "unknown", None

    def cancel_margin_order_list(self, symbol: str, order_list_id: int) -> bool:
        """Cancel an entire margin OCO/OTOCO order list."""
        try:
            self.client.cancel_margin_oco_order(symbol=symbol, orderListId=int(order_list_id))
            logger.info(f"margin order list cancelled | symbol={symbol} | order_list_id={order_list_id}")
            return True
        except ClientError as e:
            if e.error_code == -2011:  # unknown order list: already gone
                return True
            logger.error(f"margin order list cancel failed | order_list_id={order_list_id} | error={e.error_message}")
            return False
        except Exception as e:  # noqa: BLE001
            logger.error(f"margin order list cancel failed | order_list_id={order_list_id} | error={e}")
            return False
