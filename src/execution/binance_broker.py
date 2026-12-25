"""Binance Spot Margin (Cross) Broker adapter for the new execution core.

Reuses BinanceMarginClient for orders/OCO/position/avg-entry/trades; this adapter only
translates real exchange state into BrokerEvents (actual fill/exit/fee) and account equity.
No strategy logic here. Real orders only happen when a LiveLoop is started by the user.
"""
from __future__ import annotations

import inspect
import logging
import time
from typing import Any, List, Optional

import requests
from binance.error import ClientError, ServerError

from src.execution.brokers import BrokerEvent, Position
from src.infrastructure.binance.price_filters import check_percent_price_by_side

logger = logging.getLogger(__name__)

CLOCK_SKEW_MS = 5_000
_AMBIGUOUS_ERRORS = (ServerError, requests.exceptions.RequestException, TimeoutError, ConnectionError, OSError)


def make_client_order_id(execution_ref: Optional[str]) -> Optional[str]:
    """Deterministic Binance newClientOrderId derived from execution_ref (<=36 chars)."""
    if not execution_ref:
        return None
    cleaned = "".join(ch for ch in str(execution_ref) if ch.isalnum() or ch in ("-", "_"))
    return f"bs_{cleaned}"[:36] if cleaned else None


def _accepts_kwarg(fn: Any, name: str) -> bool:
    try:
        sig = inspect.signature(fn)
        return name in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
    except (TypeError, ValueError):
        return False


class AmbiguousOrderError(RuntimeError):
    """Raised when order submission outcome is unknown (timeout / 5xx / network error).

    The exchange may have accepted or filled the order; callers MUST NOT mark
    the ledger execution cancelled without confirming the order does not exist
    and the symbol is flat.
    """

    def __init__(self, message: str, *, client_order_id: Optional[str] = None):
        super().__init__(message)
        self.client_order_id = client_order_id


class BinanceMarginBroker:
    def __init__(self, client: Any, symbol: str, *, bar_ms: int = 900_000,
                 execution_symbol: Optional[str] = None,
                 max_depeg_pct: Optional[float] = None):
        from src.pipeline.symbol_config import (
            execution_symbol_for,
            max_stablecoin_depeg_pct_for,
            validate_execution_symbol,
        )
        self.client = client
        self.symbol = symbol.upper()
        self.exec_symbol = (
            validate_execution_symbol(self.symbol, execution_symbol)
            if execution_symbol is not None
            else execution_symbol_for(self.symbol)
        )
        self._is_cross_quote = (self.exec_symbol != self.symbol)
        self._max_depeg_pct = float(
            max_depeg_pct if max_depeg_pct is not None else max_stablecoin_depeg_pct_for(self.symbol)
        )
        self._fx_cache: Optional[tuple[float, float]] = None  # (monotonic_ts, fx_exec_to_data)
        self.bar_ms = int(bar_ms)
        self._pending: Optional[dict] = None
        self._tracked: Optional[dict] = None
        self._events: List[BrokerEvent] = []
        self._last_price = 0.0
        self._cancel_remainder = False
        self._last_partial_order_id: Optional[str] = None
        self._specs_cache: Optional[tuple[int, int, float, float]] = None

    def _fx_rate(self, *, strict: bool = False) -> float:
        """Live FX rate converting 1 unit of exec_quote into data_quote (e.g. FDUSDUSDT ≈ 1.0).

        When exec_symbol == symbol (default USDT), returns 1.0 with zero network calls.
        When strict=True (entry preflight/submit), fails closed if FX unavailable or depegged.
        """
        if not self._is_cross_quote:
            return 1.0
        now_m = time.monotonic()
        if self._fx_cache is not None and (now_m - self._fx_cache[0]) < 5.0:
            fx = self._fx_cache[1]
            if fx > 0 and abs(fx - 1.0) * 100.0 <= self._max_depeg_pct:
                return fx
        from src.utils.symbol_utils import split_symbol
        _, data_q = split_symbol(self.symbol)
        _, exec_q = split_symbol(self.exec_symbol)
        pair = f"{exec_q}{data_q}"
        fx = 0.0
        get_ticker = getattr(self.client, "get_ticker_price", None)
        if callable(get_ticker):
            try:
                fx = float(get_ticker(pair) or 0.0)
            except Exception as exc:  # noqa: BLE001
                if strict:
                    raise ValueError(f"stablecoin_fx_error ({pair}): {exc}") from exc
                fx = 0.0
        if fx <= 0:
            if strict:
                raise ValueError(f"stablecoin_fx_unavailable ({pair})")
            return self._fx_cache[1] if (self._fx_cache is not None and self._fx_cache[1] > 0) else 1.0
        depeg_pct = abs(fx - 1.0) * 100.0
        if depeg_pct > self._max_depeg_pct:
            if strict:
                raise ValueError(
                    f"stablecoin_depeg ({pair}={fx:.6f}, dev={depeg_pct:.3f}% > {self._max_depeg_pct:.3f}%)"
                )
            logger.warning("stablecoin depeg detected during non-entry call | pair=%s fx=%.6f", pair, fx)
        self._fx_cache = (now_m, fx)
        return fx

    def _to_exec_price(self, price: float, fx: float) -> float:
        return (float(price) / fx) if (self._is_cross_quote and fx > 0) else float(price)

    def _from_exec_price(self, price: float, fx: float) -> float:
        return (float(price) * fx) if (self._is_cross_quote and fx > 0) else float(price)

    # ── helpers ──────────────────────────────────────────────────
    def _instrument_specs(self) -> tuple[int, int, float, float]:
        """Return (precision_qty, precision_price, net_qty_tolerance, min_order_qty)."""
        if self._specs_cache is not None:
            return self._specs_cache
        p_qty, p_price, tol, min_qty = 4, 2, 0.0001, 0.0
        get_prec = getattr(self.client, "_get_precisions", None)
        got_prec = False
        if callable(get_prec):
            try:
                p_qty, p_price, tol = get_prec(self.symbol)
                got_prec = True
            except Exception:  # noqa: BLE001
                got_prec = False
        try:
            from src.pipeline.symbol_config import load_symbol_config
            sym_cfg = load_symbol_config(self.symbol)
            if not got_prec:
                p_qty = int(sym_cfg.get("precision_qty", p_qty))
                p_price = int(sym_cfg.get("precision_price", p_price))
                tol = float(sym_cfg.get("net_qty_tolerance", tol))
            min_qty = float(sym_cfg.get("min_order_qty", min_qty))
        except Exception:  # noqa: BLE001
            pass
        self._specs_cache = (int(p_qty), int(p_price), float(tol), float(min_qty))
        return self._specs_cache

    def _fetch_signed_net_qty(self) -> float:
        """Exchange truth (signed net qty; dust < net_qty_tolerance treated as 0.0).

        Raises on API error (callers must not treat unknown as flat).
        """
        pos = self.client.get_symbol_position(self.exec_symbol)
        if not pos:
            return 0.0
        net = float(getattr(pos, "net_qty", 0.0) or 0.0)
        _, _, tol, _ = self._instrument_specs()
        return 0.0 if abs(net) < tol else net

    def _fetch_net_qty(self) -> float:
        """Unsigned net qty (0.0 when flat or below net_qty_tolerance)."""
        return abs(self._fetch_signed_net_qty())

    def _position_obj(self) -> Optional[Position]:
        # Do NOT swallow exchange errors: unknown position must never look flat.
        pos = self.client.get_symbol_position(self.exec_symbol)
        if pos is None:
            return None
        net = float(getattr(pos, "net_qty", 0.0) or 0.0)
        _, _, tol, _ = self._instrument_specs()
        if abs(net) < tol:
            return None
        side = "LONG" if net > 0 else "SHORT"
        qty = abs(net)
        fx = self._fx_rate(strict=False)
        entry = 0.0
        try:
            entry = float(self.client.get_avg_entry_price(self.exec_symbol, net) or 0.0)
        except Exception:  # noqa: BLE001
            entry = 0.0
        if entry <= 0 and self._tracked:
            entry = float(self._tracked.get("entry") or 0.0)
        sl = (self._tracked or {}).get("sl")
        tp = (self._tracked or {}).get("tp")
        return Position(
            self.symbol,
            side,
            qty,
            self._from_exec_price(entry, fx) if entry > 0 else 0.0,
            (self._from_exec_price(float(sl), fx) if sl is not None else None),
            (self._from_exec_price(float(tp), fx) if tp is not None else None),
        )

    def _trades(self) -> list:
        # Exchange truth; raise on API error (exit must not be recorded with fallback price/fee).
        fn = getattr(self.client, "get_my_trades", None)
        if fn is not None:
            return list(fn(self.exec_symbol, 500) or [])
        raw = getattr(self.client, "client", None)
        if raw is not None:
            return list(raw.margin_my_trades(symbol=self.exec_symbol, limit=500) or [])
        return []

    def _exit_side(self, side: str) -> str:
        return "SELL" if str(side or "").upper() == "LONG" else "BUY"

    def _round_exit_price(self, value: Optional[float], exit_side: str) -> Optional[float]:
        """Directionally round an exit SL/TP level using exchange price precision."""
        if value is None:
            return None
        _, p_price, _, _ = self._instrument_specs()
        side_u = str(exit_side or "").upper()
        round_fn = getattr(self.client, "_round_price", None)
        if not callable(round_fn):
            from src.infrastructure.binance.margin_client import BinanceMarginClient
            round_fn = BinanceMarginClient._round_price
        return float(round_fn(float(value), p_price, side_u))

    def _classify_exit_reason(
        self,
        rows: list,
        *,
        side: str,
        entry: float,
        sl: Optional[float],
        tp: Optional[float],
        exit_price: float,
        partial_done: bool = False,
        partial_order_id: Optional[str] = None,
    ) -> str:
        """Classify closing exit reason from exchange trades (shared by _poll and recover_exit_event)."""
        if sl is None or tp is None:
            return "manual"
        side_u = str(side or "").upper()
        exit_side = self._exit_side(side_u)
        eff_sl = self._round_exit_price(float(sl), exit_side)
        eff_tp = self._round_exit_price(float(tp), exit_side)
        if eff_sl is None or eff_tp is None:
            return "manual"

        reason_px = float(exit_price)
        if partial_done and rows:
            # Prefer excluding the explicit partial-TP orderId when known so the 70% partial fill
            # never skews classification of the remaining 30% leg (even when both occur within 2s).
            candidates = rows
            if partial_order_id is not None and str(partial_order_id):
                poid = str(partial_order_id)
                non_partial = [
                    r for r in rows
                    if r.get("orderId") is None or str(r.get("orderId")) != poid
                ]
                if non_partial:
                    candidates = non_partial
            max_row_ts = max(int(r.get("time") or r.get("updateTime") or 0) for r in candidates)
            tail_rows = [
                r for r in candidates
                if int(r.get("time") or r.get("updateTime") or 0) >= max_row_ts - 2000
            ]
            if tail_rows:
                tq = sum(float(r.get("qty") or r.get("executedQty") or 0) for r in tail_rows)
                tp_sum = sum(
                    float(r.get("price") or 0) * float(r.get("qty") or r.get("executedQty") or 0)
                    for r in tail_rows
                )
                if tq > 0:
                    reason_px = tp_sum / tq

        # P2-1: Only label SL exit as "be" when SL is actually at/better than entry (not when Step E
        # fell back to losing orig_sl).
        entry_f = float(entry or 0.0)
        is_be_sl = False
        if partial_done and entry_f > 0:
            is_be_sl = (eff_sl >= entry_f) if side_u == "LONG" else (eff_sl <= entry_f)
        sl_label = "be" if is_be_sl else "sl"

        if side_u == "LONG":
            return sl_label if reason_px <= eff_sl else ("tp" if reason_px >= eff_tp else "manual")
        return sl_label if reason_px >= eff_sl else ("tp" if reason_px <= eff_tp else "manual")

    def _base_quote(self) -> tuple[str, str]:
        from src.utils.symbol_utils import split_symbol
        return split_symbol(self.exec_symbol)

    def _trade_fee_usdt(self, trade: dict, price_cache: Optional[dict] = None) -> float:
        """Convert one Binance trade's commission to canonical USD/USDT based on commissionAsset."""
        comm = float(trade.get("commission") or 0.0)
        if comm <= 0:
            return 0.0
        asset = str(trade.get("commissionAsset") or "").strip().upper()
        base, quote = self._base_quote()
        from src.utils.symbol_utils import split_symbol
        _, data_quote = split_symbol(self.symbol)
        fx = self._fx_rate(strict=False)
        if not asset or asset == data_quote:
            return comm
        if asset == quote:
            return comm * fx
        if asset in ("USDT", "USDC", "FDUSD", "BUSD", "USD"):
            return comm
        if asset == base:
            px = float(trade.get("price") or 0.0)
            return comm * px * fx if px > 0 else comm
        cache = price_cache if price_cache is not None else {}
        if asset not in cache:
            px = 0.0
            fn = getattr(self.client, "get_ticker_price", None)
            if callable(fn):
                try:
                    px = float(fn(f"{asset}{data_quote}") or 0.0)
                except Exception:  # noqa: BLE001
                    px = 0.0
            cache[asset] = px
        px = cache[asset]
        return comm * px if px > 0 else comm

    def _check_market_bracket(self, intent, *, fx: float = 1.0) -> tuple[bool, str]:
        """For MARKET orders, verify live ticker sits strictly inside (stop_loss, take_profit)."""
        if str(intent.order_type or "market").lower() != "market":
            return True, ""
        get_ticker = getattr(self.client, "get_ticker_price", None)
        if not callable(get_ticker):
            return True, ""
        try:
            ticker = float(get_ticker(self.exec_symbol) or 0.0)
        except Exception as e:  # noqa: BLE001
            return False, f"ticker_price_error: {e}"
        if ticker <= 0:
            return False, "ticker_price_unavailable"
        position_side = str(intent.side or "").upper()
        sl = self._to_exec_price(float(intent.stop_loss), fx)
        tp = self._to_exec_price(float(intent.take_profit), fx)
        if position_side == "LONG":
            if not (sl < ticker < tp):
                return False, f"market_bracket_invalid: LONG requires sl ({sl}) < ticker ({ticker}) < tp ({tp})"
        else:
            if not (tp < ticker < sl):
                return False, f"market_bracket_invalid: SHORT requires tp ({tp}) < ticker ({ticker}) < sl ({sl})"
        return True, ""

    def preflight_order(self, intent) -> tuple[bool, str]:
        """Validate stablecoin FX peg, Binance PERCENT_PRICE_BY_SIDE, and market bracket."""
        try:
            fx = self._fx_rate(strict=True)
        except Exception as e:  # noqa: BLE001 - fail closed on stablecoin depeg / FX error
            return False, str(e)
        get_filters = getattr(self.client, "get_price_filters", None)
        if not callable(get_filters):
            ok_m, why_m = self._check_market_bracket(intent, fx=fx)
            if not ok_m:
                return False, why_m
            return True, "price_filters_unavailable"
        try:
            filters = get_filters(self.exec_symbol)
        except Exception as e:  # noqa: BLE001
            return False, f"price_filters_error: {e}"
        if filters is None:
            return False, "price_filters_unavailable"
        get_avg = getattr(self.client, "get_avg_price", None)
        if not callable(get_avg):
            return False, "avg_price_unavailable"
        try:
            avg = float(get_avg(self.exec_symbol) or 0.0)
        except Exception as e:  # noqa: BLE001
            return False, f"avg_price_error: {e}"
        if avg <= 0:
            return False, "avg_price_unavailable"

        position_side = str(intent.side or "").upper()
        entry_side = "BUY" if position_side == "LONG" else "SELL"
        exit_side = self._exit_side(position_side)
        checks = []
        if str(intent.order_type or "market").lower() == "limit":
            px = intent.limit_price if intent.limit_price is not None else intent.entry_ref
            checks.append((entry_side, self._to_exec_price(float(px), fx), "entry_limit"))
        checks.append((exit_side, self._to_exec_price(float(intent.take_profit), fx), "take_profit"))
        checks.append((exit_side, self._to_exec_price(float(intent.stop_loss), fx), "stop_loss"))
        for order_side, price, label in checks:
            ok, detail = check_percent_price_by_side(filters, order_side, price, avg)
            if not ok:
                return False, f"{label}: {detail}"
        ok_m, why_m = self._check_market_bracket(intent, fx=fx)
        if not ok_m:
            return False, why_m
        return True, ""

    def _avg(self, qty: float) -> float:
        try:
            return float(self.client.get_avg_entry_price(self.exec_symbol, qty) or 0.0)
        except Exception:  # noqa: BLE001
            return 0.0

    def on_bar(self, bar) -> None:
        if isinstance(bar, dict):
            self._last_price = float(bar.get("close") or bar.get("open") or self._last_price)
        self._poll()

    def _try_cancel_remainder(self) -> bool:
        """After a partial limit fill, cancel the unfilled remainder (one-owner safety)."""
        if not self._cancel_remainder:
            return True
        try:
            ok = bool(self.client.cancel_all_symbol_orders(self.exec_symbol))
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            self._cancel_remainder = False
        return ok

    def _query_order_update_ts(self, order_id: Optional[str]) -> int:
        if not order_id:
            return 0
        fn = getattr(self.client, "get_margin_order", None)
        if not callable(fn):
            return 0
        try:
            resp = fn(self.exec_symbol, order_id)
            if isinstance(resp, dict):
                return int(resp.get("updateTime") or resp.get("transactTime") or resp.get("time") or 0)
        except Exception:  # noqa: BLE001
            pass
        return 0

    def _match_entry_trades(self, trades: list, *, side: str, order_id: Optional[str] = None,
                            since_ts: int = 0, until_ts: Optional[int] = None,
                            target_qty: Optional[float] = None) -> list:
        """Find opening-side trades belonging to this execution."""
        want_buyer = str(side).upper() == "LONG"
        by_oid = []
        if order_id:
            oid_s = str(order_id)
            for t in trades:
                if t.get("orderId") is not None and str(t.get("orderId")) == oid_s:
                    by_oid.append(t)
        if by_oid:
            return by_oid

        # Fallback when trades lack orderId (or mocks): match open side within [since - skew, until]
        candidates = []
        for t in trades:
            try:
                is_buyer = bool(t.get("isBuyer", False))
                if is_buyer != want_buyer:
                    continue
                ts = int(t.get("time") or t.get("updateTime") or 0)
                if since_ts > 0 and ts < since_ts - CLOCK_SKEW_MS:
                    continue
                if until_ts is not None and until_ts > 0 and ts > until_ts:
                    continue
                candidates.append(t)
            except Exception:  # noqa: BLE001
                continue
        if not candidates or target_qty is None or target_qty <= 0:
            return candidates
        # Walk newest-first up to target_qty so ancient positions are never included
        candidates.sort(key=lambda r: (int(r.get("time") or 0), int(r.get("id") or 0)), reverse=True)
        picked = []
        acc = 0.0
        for r in candidates:
            q = float(r.get("qty") or r.get("executedQty") or 0.0)
            if q <= 0:
                continue
            picked.append(r)
            acc += q
            if acc + 1e-9 >= target_qty:
                break
        return picked

    def _resolve_fill_meta(self, pending: dict, filled_qty: float) -> tuple[int, int, Optional[float]]:
        """Derive Binance server fill_ts, entry_last_trade_id, and entry_fee_usdt."""
        placed_ts = int(pending.get("ts") or 0)
        transact_ts = int(pending.get("transact_ts") or 0)
        order_id = pending.get("order_id")
        order_type = str(pending.get("order_type") or "market").lower()
        side = str(pending.get("side") or "LONG").upper()

        trades = []
        try:
            trades = self._trades()
        except Exception:  # noqa: BLE001
            trades = []

        entry_trades = self._match_entry_trades(
            trades, side=side, order_id=order_id, since_ts=placed_ts, target_qty=filled_qty,
        )
        trade_fill_ts = 0
        entry_last_tid = 0
        entry_fee_usdt: Optional[float] = None
        if entry_trades:
            trade_fill_ts = max(int(t.get("time") or t.get("updateTime") or 0) for t in entry_trades)
            entry_last_tid = max(int(t.get("id") or 0) for t in entry_trades)
            price_cache: dict = {}
            entry_fee_usdt = sum(self._trade_fee_usdt(t, price_cache) for t in entry_trades)

        order_update_ts = 0
        if order_type == "limit" and trade_fill_ts <= 0:
            order_update_ts = self._query_order_update_ts(order_id)

        if order_type == "market":
            fill_ts = transact_ts or trade_fill_ts or order_update_ts or placed_ts or int(time.time() * 1000)
        else:
            fill_ts = trade_fill_ts or order_update_ts or placed_ts or int(time.time() * 1000)
        return int(fill_ts), int(entry_last_tid), entry_fee_usdt

    def infer_fill_ts(self, symbol: str, side: str, *, order_id: Optional[str] = None,
                      since_ts: int = 0) -> int:
        """Best-effort server fill timestamp for reconcile / adopt / cancel-race fills."""
        if symbol.upper() != self.symbol:
            return int(time.time() * 1000)
        order_ts = self._query_order_update_ts(order_id)
        trade_ts = 0
        try:
            trades = self._trades()
            entry_trades = self._match_entry_trades(
                trades, side=side, order_id=order_id, since_ts=int(since_ts or 0),
            )
            if entry_trades:
                trade_ts = max(int(t.get("time") or t.get("updateTime") or 0) for t in entry_trades)
        except Exception:  # noqa: BLE001
            trade_ts = 0
        return int(trade_ts or order_ts or time.time() * 1000)

    def _select_closing_trades(self, trades: list, *, side: str, since: int,
                               entry_last_trade_id: int = 0) -> list:
        """Select closing-side trades after entry, tolerating trade-ID order and clock skew."""
        closing = self._exit_side(side)
        want_buyer = (closing == "BUY")
        strict_rows = []
        skew_rows = []
        for t in trades:
            try:
                is_buyer = bool(t.get("isBuyer", False))
                if is_buyer != want_buyer:
                    continue
                ts = int(t.get("time") or t.get("updateTime") or 0)
                tid = int(t.get("id") or 0)
                if entry_last_trade_id > 0 and tid > 0:
                    if tid > entry_last_trade_id:
                        strict_rows.append(t)
                    continue
                if ts and ts > since:
                    strict_rows.append(t)
                elif ts and since >= CLOCK_SKEW_MS and (since - CLOCK_SKEW_MS) <= ts <= since:
                    skew_rows.append(t)
            except Exception:  # noqa: BLE001
                continue
        return strict_rows if strict_rows else skew_rows

    def _poll(self) -> None:
        if self._cancel_remainder:
            if not self._try_cancel_remainder():
                raise RuntimeError("partial limit fill: cancel remaining order failed; retry next tick")
        signed_net = self._fetch_signed_net_qty()
        net = abs(signed_net)
        # P2-A: Pending MARKET order with net == 0 across 2 polls — verify exchange status so an
        # expired / STP-cancelled / rejected MARKET order cannot linger forever.
        if self._pending is not None and net <= 0 and str(self._pending.get("order_type") or "").lower() == "market":
            self._pending["zero_net_polls"] = int(self._pending.get("zero_net_polls") or 0) + 1
            if self._pending["zero_net_polls"] >= 2:
                order_info = None
                try:
                    getter = getattr(self.client, "get_margin_order", None)
                    oid = self._pending.get("order_id")
                    coid = self._pending.get("client_order_id")
                    if callable(getter):
                        if oid is not None and str(oid).isdigit():
                            order_info = getter(self.exec_symbol, order_id=int(oid))
                        elif coid:
                            order_info = getter(self.exec_symbol, orig_client_order_id=str(coid))
                except Exception:  # noqa: BLE001 - retry on next poll
                    order_info = None
                if isinstance(order_info, dict):
                    st_str = str(order_info.get("status") or "").upper()
                    exec_qty = float(order_info.get("executedQty") or 0.0)
                    if st_str in ("CANCELED", "CANCELLED", "EXPIRED", "REJECTED") and exec_qty <= 0:
                        oid_str = str(self._pending.get("order_id") or "")
                        ev_ts = int(order_info.get("updateTime") or time.time() * 1000)
                        self._pending = None
                        self._events.append(BrokerEvent(
                            "cancelled", self.symbol, ev_ts, 0.0, 0.0,
                            reason=f"exchange_market_{st_str.lower()}",
                            order_id=oid_str or None,
                        ))
                        logger.warning(
                            "pending market order inactive on exchange; cleared | symbol=%s order_id=%s status=%s",
                            self.symbol, oid_str, st_str,
                        )
        # fill detection: accepted entry (market or limit touch) now has a position
        if self._pending is not None and net > 0:
            p = self._pending
            expected_long = str(p.get("side") or "").upper() == "LONG"
            if (signed_net > 0) != expected_long:
                logger.error(
                    "pending fill side mismatch | symbol=%s expected=%s net_qty=%s",
                    self.symbol, p.get("side"), signed_net,
                )
                raise RuntimeError(
                    f"pending fill side mismatch: expected {p.get('side')} but exchange net_qty={signed_net}"
                )
            if p.get("order_type") == "limit" and float(net) + 1e-9 < float(p.get("qty") or 0.0):
                # P1-8: Cancel the unfilled remainder FIRST, then re-fetch final net_qty & avg entry
                # so the fill event and OCO sizing reflect the true settled position.
                self._cancel_remainder = True
                if not self._try_cancel_remainder():
                    logger.warning("partial limit fill: cancel remainder failed | symbol=%s qty_filled=%s ordered=%s",
                                   self.symbol, net, p.get("qty"))
                    raise RuntimeError("partial limit fill: cancel remaining order failed; retry next tick")
                signed_net = self._fetch_signed_net_qty()
                net = abs(signed_net)
                if net <= 0:
                    return
                _, _, _, min_qty = self._instrument_specs()
                if min_qty > 0 and net < min_qty:
                    logger.warning(
                        "partial limit fill below min_order_qty | symbol=%s qty=%s min_order_qty=%s",
                        self.symbol, net, min_qty,
                    )
            entry = self._avg(signed_net)
            if entry <= 0:
                try:
                    entry = float(self.client.get_ticker_price(self.exec_symbol) or 0.0)
                except Exception:  # noqa: BLE001
                    entry = 0.0
            if entry <= 0:
                raise RuntimeError("fill detected but entry price unavailable; retry next tick")
            fill_ts, entry_last_tid, entry_fee_usdt = self._resolve_fill_meta(p, net)
            fx = self._fx_rate(strict=False)
            self._tracked = {
                "side": p["side"], "qty": net, "entry": entry,
                "fill_ts": int(fill_ts),
                "entry_last_trade_id": int(entry_last_tid),
                "entry_fee_usdt": entry_fee_usdt,
                "entry_order_id": p.get("order_id"),
                "sl": p.get("sl"), "tp": p.get("tp"),
            }
            self._pending = None
            self._events.append(BrokerEvent("fill", self.symbol, int(fill_ts),
                                            float(self._from_exec_price(entry, fx)), float(net),
                                            order_id=str(p.get("order_id") or "")))
        # orphan/live-restart position: track it (no fill event; runner reconcile owns it)
        if self._tracked is None and self._pending is None and net > 0:
            pos = self._position_obj()
            if pos is not None:
                fx_o = self._fx_rate(strict=False)
                self._tracked = {"side": pos.side, "qty": pos.qty,
                                 "entry": self._to_exec_price(pos.entry_price, fx_o),
                                 "fill_ts": 0, "entry_last_trade_id": 0, "entry_fee_usdt": None,
                                 "entry_order_id": None,
                                 "sl": (self._to_exec_price(pos.stop_loss, fx_o) if pos.stop_loss is not None else None),
                                 "tp": (self._to_exec_price(pos.take_profit, fx_o) if pos.take_profit is not None else None)}
        # exit detection: tracked position gone
        if self._tracked is not None and net <= 0:
            tr = self._tracked
            since = int(tr.get("fill_ts") or 0)
            if since <= 0:
                # Orphan/manual position (not opened by this live loop, or adopted after a
                # restart without a fill timestamp): there is no owner/execution_ref to
                # attribute, so do NOT emit an exit event or aggregate trades.  Clear the
                # tracking state and continue: otherwise every tick raises forever and
                # blocks future live decision cycles on this symbol.
                logger.warning(
                    "orphan position closed without fill timestamp; clearing tracking "
                    "(no trade attribution) | symbol=%s side=%s qty=%s",
                    self.symbol, tr.get("side"), tr.get("qty"))
                self._tracked = None
                return
            all_trades = self._trades()
            rows = self._select_closing_trades(
                all_trades,
                side=tr["side"],
                since=since,
                entry_last_trade_id=int(tr.get("entry_last_trade_id") or 0),
            )
            if not rows:
                raise RuntimeError("exit detected but closing trades unavailable; retry next tick")
            qty_sum = sum(float(r.get("qty") or r.get("executedQty") or 0) for r in rows)
            px_sum = sum(float(r.get("price") or 0) * float(r.get("qty") or r.get("executedQty") or 0) for r in rows)
            if qty_sum <= 0:
                raise RuntimeError("exit detected but closing trade qty is zero; retry next tick")
            price_cache: dict = {}
            exit_fee = sum(self._trade_fee_usdt(r, price_cache) for r in rows)
            exit_price = (px_sum / qty_sum) if qty_sum > 0 else (self._last_price or tr["entry"])
            exit_ts = max([int(r.get("time") or 0) for r in rows] or [0]) or 0
            if exit_ts <= 0:
                exit_ts = since + self.bar_ms
            entry_fee = tr.get("entry_fee_usdt")
            if entry_fee is None:
                entry_rows = self._match_entry_trades(
                    all_trades,
                    side=tr["side"],
                    order_id=tr.get("entry_order_id"),
                    since_ts=since,
                    until_ts=exit_ts,
                    target_qty=qty_sum,
                )
                entry_fee = sum(self._trade_fee_usdt(r, price_cache) for r in entry_rows)
            total_fee = float(entry_fee or 0.0) + float(exit_fee)
            reason = self._classify_exit_reason(
                rows,
                side=tr["side"],
                entry=float(tr.get("entry") or 0.0),
                sl=tr.get("sl"),
                tp=tr.get("tp"),
                exit_price=exit_price,
                partial_done=bool(tr.get("partial_done")),
                partial_order_id=tr.get("partial_order_id"),
            )
            bars = max(1, int(round((exit_ts - since) / self.bar_ms))) if since else None
            fx_ex = self._fx_rate(strict=False)
            self._events.append(BrokerEvent("exit", self.symbol, int(exit_ts),
                                            float(self._from_exec_price(exit_price, fx_ex)),
                                            float(qty_sum), reason=reason, fee=float(total_fee),
                                            gap_stop=False, bars_held=bars))
            self._tracked = None

    def track_existing(self, position: Position, fill_ts: int = 0, *,
                       sl=None, tp=None, partial_done: bool = False, partial_ts: int = 0,
                       entry_order_id: Optional[str] = None,
                       partial_order_id: Optional[str] = None) -> None:
        """Hydrate tracked state for a ledger-owned open position after restart (no fill event)."""
        exit_side = self._exit_side(position.side)
        fx = self._fx_rate(strict=False)
        raw_sl = sl if sl is not None else position.stop_loss
        raw_tp = tp if tp is not None else position.take_profit
        exec_sl = self._to_exec_price(float(raw_sl), fx) if raw_sl is not None else None
        exec_tp = self._to_exec_price(float(raw_tp), fx) if raw_tp is not None else None
        self._tracked = {"side": position.side, "qty": float(position.qty),
                         "entry": self._to_exec_price(float(position.entry_price), fx), "fill_ts": int(fill_ts or 0),
                         "entry_last_trade_id": 0, "entry_fee_usdt": None,
                         "entry_order_id": (str(entry_order_id) if entry_order_id is not None else None),
                         "sl": self._round_exit_price(exec_sl, exit_side),
                         "tp": self._round_exit_price(exec_tp, exit_side),
                         "partial_done": bool(partial_done),
                         "partial_ts": int(partial_ts or 0),
                         "partial_order_id": (str(partial_order_id) if partial_order_id is not None else None)}
        self._pending = None

    def mark_partial_exit(self, *, sl: float, tp: float, partial_ts: int,
                          remaining_qty: Optional[float] = None,
                          partial_order_id: Optional[str] = None) -> None:
        """Update tracked levels after one-shot partial TP + BE so exit classification & position views stay synced."""
        if self._tracked is not None:
            exit_side = self._exit_side(self._tracked["side"])
            fx = self._fx_rate(strict=False)
            self._tracked["sl"] = self._round_exit_price(self._to_exec_price(float(sl), fx), exit_side)
            self._tracked["tp"] = self._round_exit_price(self._to_exec_price(float(tp), fx), exit_side)
            self._tracked["partial_done"] = True
            self._tracked["partial_ts"] = int(partial_ts)
            if partial_order_id is not None:
                self._tracked["partial_order_id"] = str(partial_order_id)
            elif self._last_partial_order_id is not None:
                self._tracked["partial_order_id"] = self._last_partial_order_id
            if remaining_qty is not None and remaining_qty > 0:
                self._tracked["qty"] = float(remaining_qty)

    @property
    def last_partial_order_id(self) -> Optional[str]:
        return self._last_partial_order_id

    def place_partial_close_order(self, symbol: str, side: str, qty: float, *,
                                  client_order_id: Optional[str] = None) -> Optional[float]:
        """Execute a partial market close (AUTO_REPAY) on the exit side. Returns filled qty or None."""
        self._last_partial_order_id = None
        if symbol.upper() != self.symbol or qty <= 0:
            return None
        fn = getattr(self.client, "execute_partial_market_close", None)
        if not callable(fn):
            return None
        try:
            if client_order_id and _accepts_kwarg(fn, "client_order_id"):
                filled = fn(self.exec_symbol, str(side).upper(), float(qty), client_order_id=client_order_id)
            else:
                filled = fn(self.exec_symbol, str(side).upper(), float(qty))
        except Exception:  # noqa: BLE001
            return None
        resp = getattr(self.client, "_last_order_response", None)
        if isinstance(resp, dict) and resp.get("orderId") is not None:
            self._last_partial_order_id = str(resp.get("orderId"))
        return filled

    def adopt_pending(
        self,
        *,
        side: str,
        qty: float,
        order_id: str,
        order_type: str,
        sl: Optional[float],
        tp: Optional[float],
        entry_ref: float,
        limit_price: Optional[float] = None,
        expires_ts: Optional[int] = None,
        placed_ts: int = 0,
        client_order_id: Optional[str] = None,
    ) -> None:
        """Re-hydrate pending order tracking for an exchange-side resting order (e.g. after AmbiguousOrderError)."""
        otype = str(order_type or "market").lower()
        side_u = str(side or "").upper()
        if side_u == "BUY":
            side_u = "LONG"
        elif side_u == "SELL":
            side_u = "SHORT"
        ts_val = int(placed_ts or 0) or int(time.time() * 1000)
        pending: dict[str, Any] = {
            "side": side_u,
            "qty": float(qty),
            "sl": sl,
            "tp": tp,
            "order_id": str(order_id),
            "ts": ts_val,
            "transact_ts": int(placed_ts or 0),
            "entry_ref": float(entry_ref or 0.0),
            "order_type": otype,
            "client_order_id": client_order_id,
        }
        if otype == "limit":
            pending["limit_price"] = float(limit_price if limit_price is not None else entry_ref or 0.0)
            pending["expires_ts"] = int(expires_ts) if expires_ts is not None else None
        self._pending = pending

    def clear_pending(self) -> None:
        """Clear pending state only after caller has confirmed the exchange is flat."""
        self._pending = None
        self._cancel_remainder = False

    def resolve_submitted_order(self, symbol: str, client_order_id: str) -> tuple[str, Optional[dict]]:
        """Query exchange for an ambiguous client_order_id: ('found'|'not_found'|'unknown', order)."""
        if symbol.upper() != self.symbol or not client_order_id:
            return "unknown", None
        query_fn = getattr(self.client, "query_margin_order_by_client_id", None)
        if callable(query_fn):
            try:
                return query_fn(self.exec_symbol, client_order_id)
            except Exception:  # noqa: BLE001
                return "unknown", None
        get_order = getattr(self.client, "get_margin_order", None)
        if callable(get_order) and _accepts_kwarg(get_order, "orig_client_order_id"):
            try:
                resp = get_order(self.exec_symbol, orig_client_order_id=client_order_id)
                if isinstance(resp, dict) and resp.get("orderId") is not None:
                    return "found", resp
            except ClientError as e:
                if e.error_code == -2013:
                    return "not_found", None
            except Exception:  # noqa: BLE001
                pass
        return "unknown", None

    def _recover_ambiguous_submission(
        self,
        *,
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
            self.resolve_submitted_order(self.symbol, client_order_id)
            if client_order_id else ("unknown", None)
        )
        if status == "found" and isinstance(resp, dict):
            oid = resp.get("orderId")
            ostatus = str(resp.get("status") or "").upper()
            exec_qty = float(resp.get("executedQty") or 0.0)
            if ostatus in ("CANCELED", "CANCELLED", "REJECTED", "EXPIRED") and exec_qty <= 0:
                return None
            if oid is not None:
                server_ts = int(resp.get("transactTime") or resp.get("updateTime") or resp.get("time") or 0)
                now_ts = int(time.time() * 1000)
                self._pending = {
                    "side": bside, "qty": float(qty), "sl": stop_loss, "tp": take_profit,
                    "order_id": str(oid),
                    "ts": server_ts or now_ts,
                    "transact_ts": server_ts,
                    "entry_ref": float(limit_price or 0.0),
                    "order_type": order_type,
                    "client_order_id": client_order_id,
                }
                if order_type == "limit":
                    self._pending["limit_price"] = float(limit_price or 0.0)
                    self._pending["expires_ts"] = int(expires_ts) if expires_ts is not None else None
                return str(oid)
        if status == "not_found":
            try:
                if self._fetch_signed_net_qty() == 0.0:
                    return None
            except Exception:  # noqa: BLE001
                pass
        raise AmbiguousOrderError(
            f"ambiguous {order_type} order submission ({type(exc).__name__}): {exc}",
            client_order_id=client_order_id,
        ) from exc

    # ── Broker protocol ──────────────────────────────────────────
    def drain_events(self) -> List[BrokerEvent]:
        out, self._events = self._events, []
        return out

    def get_position(self, symbol: str) -> Optional[Position]:
        return self._position_obj() if symbol.upper() == self.symbol else None

    def get_avg_entry_price(self, symbol: str, qty: float) -> float:
        if symbol.upper() != self.symbol:
            return 0.0
        px = self._avg(qty)
        return self._from_exec_price(px, self._fx_rate(strict=False)) if px > 0 else 0.0

    def place_market_order(self, symbol: str, side: str, qty: float, *,
                           stop_loss: Optional[float] = None,
                           take_profit: Optional[float] = None,
                           client_order_id: Optional[str] = None) -> Optional[str]:
        if symbol.upper() != self.symbol or qty <= 0:
            return None
        if self._pending is not None:
            return None
        try:
            fx = self._fx_rate(strict=True)
            already_open = self._fetch_net_qty() > 0
        except Exception:  # noqa: BLE001 - depeg or unknown broker state: never place a new order
            return None
        if already_open:
            return None
        bside = "LONG" if side.upper() == "BUY" else "SHORT"
        exec_sl = self._to_exec_price(float(stop_loss), fx) if stop_loss is not None else None
        exec_tp = self._to_exec_price(float(take_profit), fx) if take_profit is not None else None
        fn = self.client.place_market_order
        kwargs: dict[str, Any] = {}
        if client_order_id and _accepts_kwarg(fn, "client_order_id"):
            kwargs["client_order_id"] = client_order_id
        if _accepts_kwarg(fn, "raise_ambiguous"):
            kwargs["raise_ambiguous"] = True
        try:
            oid = fn(self.exec_symbol, side, float(qty), **kwargs)
        except ClientError:
            return None
        except _AMBIGUOUS_ERRORS as exc:
            return self._recover_ambiguous_submission(
                client_order_id=client_order_id, bside=bside, qty=float(qty),
                stop_loss=exec_sl, take_profit=exec_tp, order_type="market", exc=exc,
            )
        except Exception:  # noqa: BLE001
            return None
        if oid is None:
            return None
        resp = getattr(self.client, "_last_order_response", None)
        transact_ts = 0
        if isinstance(resp, dict) and str(resp.get("orderId")) == str(oid):
            transact_ts = int(resp.get("transactTime") or 0)
        now_ts = int(time.time() * 1000)
        self._pending = {"side": bside, "qty": float(qty), "sl": exec_sl, "tp": exec_tp,
                         "order_id": str(oid), "ts": transact_ts or now_ts,
                         "transact_ts": transact_ts, "entry_ref": 0.0,
                         "order_type": "market", "client_order_id": client_order_id}
        return str(oid)

    def place_limit_order(self, symbol: str, side: str, qty: float, price: float, *,
                          stop_loss: Optional[float] = None,
                          take_profit: Optional[float] = None,
                          expires_ts: Optional[int] = None,
                          client_order_id: Optional[str] = None) -> Optional[str]:
        """Place a GTC limit entry; fills are detected by `_poll` (position appears)."""
        if symbol.upper() != self.symbol or qty <= 0 or price <= 0:
            return None
        if self._pending is not None or self._cancel_remainder:
            return None
        try:
            fx = self._fx_rate(strict=True)
            already_open = self._fetch_net_qty() > 0
        except Exception:  # noqa: BLE001 - depeg or unknown broker state: never place a new order
            return None
        if already_open:
            return None
        bside = "LONG" if side.upper() == "BUY" else "SHORT"
        exec_price = self._to_exec_price(float(price), fx)
        exec_sl = self._to_exec_price(float(stop_loss), fx) if stop_loss is not None else None
        exec_tp = self._to_exec_price(float(take_profit), fx) if take_profit is not None else None
        fn = self.client.place_limit_order
        kwargs: dict[str, Any] = {}
        if client_order_id and _accepts_kwarg(fn, "client_order_id"):
            kwargs["client_order_id"] = client_order_id
        if _accepts_kwarg(fn, "raise_ambiguous"):
            kwargs["raise_ambiguous"] = True
        try:
            oid = fn(self.exec_symbol, side, float(qty), float(exec_price), **kwargs)
        except ClientError:
            return None
        except _AMBIGUOUS_ERRORS as exc:
            return self._recover_ambiguous_submission(
                client_order_id=client_order_id, bside=bside, qty=float(qty),
                stop_loss=exec_sl, take_profit=exec_tp, order_type="limit",
                limit_price=float(exec_price), expires_ts=expires_ts, exc=exc,
            )
        except Exception:  # noqa: BLE001
            return None
        if oid is None:
            return None
        resp = getattr(self.client, "_last_order_response", None)
        placed_ts = 0
        if isinstance(resp, dict) and str(resp.get("orderId")) == str(oid):
            placed_ts = int(resp.get("transactTime") or 0)
        self._pending = {"side": bside, "qty": float(qty), "sl": exec_sl, "tp": exec_tp,
                         "order_id": str(oid), "ts": placed_ts or int(time.time() * 1000),
                         "entry_ref": float(exec_price), "order_type": "limit",
                         "limit_price": float(exec_price),
                         "expires_ts": int(expires_ts) if expires_ts is not None else None,
                         "client_order_id": client_order_id}
        return str(oid)

    def place_oco_order(self, symbol: str, side: str, qty: float, price: float,
                        stop_price: float, stop_limit_price: float) -> bool:
        if symbol.upper() != self.symbol:
            return False
        fx = self._fx_rate(strict=False)
        exec_tp = self._to_exec_price(float(price), fx)
        exec_sl = self._to_exec_price(float(stop_price), fx)
        exec_sl_lim = self._to_exec_price(float(stop_limit_price), fx)
        try:
            ok = bool(self.client.place_oco_order(self.exec_symbol, side, qty, exec_tp, exec_sl, exec_sl_lim))
        except Exception:  # noqa: BLE001
            return False
        if ok and self._tracked is not None:
            side_u = str(side or "").upper()
            self._tracked["sl"] = self._round_exit_price(float(exec_sl), side_u)
            self._tracked["tp"] = self._round_exit_price(float(exec_tp), side_u)
        return ok

    def has_active_exit_orders(self, symbol: str, side: str, qty: float) -> bool:
        """True when an active opposite-side exit order already exists for this position.

        Used before placing an OCO: after a crash between exchange acceptance and the
        local protected.ok write, reconciliation must recover protection instead of
        placing a second OCO (which could open an unintended opposite position).
        """
        if symbol.upper() != self.symbol:
            return False
        fn = getattr(self.client, "get_active_orders", None)
        if fn is None:
            return False
        orders = fn(self.exec_symbol) or []
        want = str(side).upper()
        need = float(qty or 0.0)
        p_qty, _, tol, _ = self._instrument_specs()
        from src.execution.manual_margin import floor_qty
        lot_step = 10 ** (-p_qty) if p_qty >= 0 else 0.0
        expected = floor_qty(need, p_qty) if want == "SELL" else round(need, p_qty)
        margin = max(1e-9, lot_step, tol)
        min_acceptable = max(expected * 0.5, expected - margin) if expected > 0 else 0.0
        for o in orders:
            try:
                if str(getattr(o, "side", "")).upper() != want:
                    continue
                if str(getattr(o, "status", "")).upper() in ("CANCELED", "CANCELLED", "FILLED", "EXPIRED", "REJECTED"):
                    continue
                orig = float(getattr(o, "orig_qty", 0.0) or 0.0)
                if orig > 0 and orig + 1e-9 >= min_acceptable:
                    return True
            except (TypeError, ValueError):
                continue
        return False

    def recover_exit_event(
        self,
        position: Position,
        fill_ts: int,
        *,
        partial_done: bool = False,
        partial_order_id: Optional[str] = None,
    ):
        """Reconstruct a closing trade while the loop was down; None if not enough evidence."""
        since = int(fill_ts or 0)
        all_trades = self._trades()
        rows = self._select_closing_trades(all_trades, side=position.side, since=since)
        if not rows:
            return None
        qty_sum = sum(float(r.get("qty") or r.get("executedQty") or 0) for r in rows)
        p_qty, _, tol, _ = self._instrument_specs()
        lot_step = 10 ** (-p_qty) if p_qty >= 0 else 0.0
        allowed_dust = max(float(tol), float(lot_step)) + float(position.qty) * 0.01
        if qty_sum <= 0 or (qty_sum + allowed_dust + 1e-9) < float(position.qty):
            return None
        px_sum = sum(float(r.get("price") or 0) * float(r.get("qty") or r.get("executedQty") or 0) for r in rows)
        exit_price = px_sum / qty_sum
        exit_ts = max(int(r.get("time") or 0) for r in rows)
        price_cache: dict = {}
        exit_fee = sum(self._trade_fee_usdt(r, price_cache) for r in rows)
        entry_rows = self._match_entry_trades(
            all_trades, side=position.side, since_ts=since, until_ts=exit_ts, target_qty=qty_sum,
        )
        entry_fee = sum(self._trade_fee_usdt(r, price_cache) for r in entry_rows)
        fee = float(entry_fee) + float(exit_fee)
        fx_rec = self._fx_rate(strict=False)
        reason = self._classify_exit_reason(
            rows,
            side=position.side,
            entry=self._to_exec_price(float(position.entry_price or 0.0), fx_rec),
            sl=(self._to_exec_price(float(position.stop_loss), fx_rec) if position.stop_loss is not None else None),
            tp=(self._to_exec_price(float(position.take_profit), fx_rec) if position.take_profit is not None else None),
            exit_price=exit_price,
            partial_done=bool(partial_done),
            partial_order_id=partial_order_id,
        )
        bars = None
        if since > 0:
            bars = max(1, int(round((exit_ts - since) / self.bar_ms)))
        return BrokerEvent("exit", self.symbol, int(exit_ts),
                           float(self._from_exec_price(exit_price, fx_rec)),
                           float(qty_sum), reason=reason, fee=float(fee),
                           gap_stop=False, bars_held=bars)

    def open_order_count(self, symbol: str) -> int:
        """Count active open margin orders for symbol (includes Limit-only and OTOCO legs).

        Raises on exchange API error so callers fail closed and never assume empty.
        """
        if symbol.upper() != self.symbol:
            return 0
        fn = getattr(self.client, "get_active_orders", None)
        if not callable(fn):
            return 0
        orders = fn(self.exec_symbol)
        return len(list(orders or []))

    def cancel_all_symbol_orders(self, symbol: str) -> bool:
        """Cancel open exchange orders without clearing _pending prematurely (P1-4).

        Callers must verify flat via get_position() and then call clear_pending().
        """
        if symbol.upper() != self.symbol:
            return False
        try:
            return bool(self.client.cancel_all_symbol_orders(self.exec_symbol))
        except Exception:  # noqa: BLE001
            return False

    def execute_market_close(self, symbol: str) -> bool:
        if symbol.upper() != self.symbol:
            return False
        try:
            return bool(self.client.execute_market_close(self.exec_symbol))
        except Exception:  # noqa: BLE001
            return False

    def mark_price(self) -> float:
        """Current ticker price for the optional position price lane (only called while a position is open)."""
        try:
            px = float(self.client.get_ticker_price(self.exec_symbol) or 0.0)
            return self._from_exec_price(px, self._fx_rate(strict=False)) if px > 0 else 0.0
        except Exception:  # noqa: BLE001
            return 0.0

    def account_equity_usdt(self) -> float:
        """Realtime cross-margin account net equity in USDT terms (via BTC net asset)."""
        try:
            acct = self.client.get_cross_margin_account()
            btc = float(getattr(acct, "total_net_asset_of_btc", 0.0) or 0.0)
            px = float(self.client.get_ticker_price("BTCUSDT") or 0.0)
            if btc > 0 and px > 0:
                return btc * px
            # fallback: USDT net asset + other assets marked at ticker
            total = 0.0
            for a in getattr(acct, "assets", []) or []:
                net = float(getattr(a, "net_asset", 0.0) or 0.0)
                asset = str(getattr(a, "asset", ""))
                if asset == "USDT":
                    total += net
                elif asset and net:
                    p = float(self.client.get_ticker_price(asset + "USDT") or 0.0)
                    total += net * p
            return total
        except Exception:  # noqa: BLE001
            return 0.0
