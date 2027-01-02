"""Binance Spot Margin (Cross) Broker adapter for the new execution core.

Reuses BinanceMarginClient for orders/OCO/position/avg-entry/trades; this adapter only
translates real exchange state into BrokerEvents (actual fill/exit/fee) and account equity.
No strategy logic here. Real orders only happen when a LiveLoop is started by the user.
"""
from __future__ import annotations

import logging
import time
from typing import Any, List, Optional

from src.execution import binance_orders as _orders
from src.execution.brokers import BrokerEvent, Position
from src.execution.exit_classifier import (
    classify_exit_reason as _classify_exit_reason_fn,
    exit_side_for as _exit_side_for,
    match_entry_trades as _match_entry_trades_fn,
    select_closing_trades as _select_closing_trades_fn,
)
from src.execution.stablecoin_fx import (
    from_exec_price as _fx_from_exec_price,
    resolve_fx_rate as _resolve_fx_rate,
    to_exec_price as _fx_to_exec_price,
    trade_fee_usdt as _fx_trade_fee_usdt,
)
from src.execution.timestamps import normalize_ts_ms

logger = logging.getLogger(__name__)

CLOCK_SKEW_MS = 5_000


def make_client_order_id(execution_ref: Optional[str]) -> Optional[str]:
    """Deterministic Binance newClientOrderId derived from execution_ref (<=36 chars)."""
    if not execution_ref:
        return None
    cleaned = "".join(ch for ch in str(execution_ref) if ch.isalnum() or ch in ("-", "_"))
    return f"bs_{cleaned}"[:36] if cleaned else None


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
        self._closed_dust_cap: float = 0.0
        self._specs_cache: Optional[tuple[int, int, float, float]] = None

    def _fx_rate(self, *, strict: bool = False) -> float:
        """Live FX rate converting 1 unit of exec_quote into data_quote (e.g. FDUSDUSDT ≈ 1.0)."""
        fx, self._fx_cache = _resolve_fx_rate(
            client=self.client,
            market_symbol=self.symbol,
            exec_symbol=self.exec_symbol,
            is_cross_quote=self._is_cross_quote,
            max_depeg_pct=self._max_depeg_pct,
            fx_cache=self._fx_cache,
            strict=strict,
        )
        return fx

    def _fx_enabled(self) -> bool:
        return bool(self._is_cross_quote)

    def _to_exec_price(self, price: float, fx: float) -> float:
        return _fx_to_exec_price(price, fx, is_cross_quote=self._is_cross_quote)

    def _from_exec_price(self, price: float, fx: float) -> float:
        return _fx_from_exec_price(price, fx, is_cross_quote=self._is_cross_quote)

    def normalize_exec_price(self, px: float) -> float:
        """Convert an exchange execution-symbol price (e.g. BTCFDUSD) to canonical quote (e.g. BTCUSDT)."""
        val = float(px or 0.0)
        if val <= 0 or not self._fx_enabled():
            return val
        return float(self._from_exec_price(val, self._fx_rate(strict=False)))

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

    def _is_untradeable_dust(self, net: float) -> bool:
        """True when |net| is below tolerance, closed-dust cap, or un-closeable min_order_qty.

        Preserves an actively tracked sub-min_order_qty position (e.g. partial limit fill)
        while preventing fee/rounding dust from wedging exits or causing orphan_position
        lockouts across restarts.
        """
        abs_net = abs(float(net))
        _, _, tol, min_qty = self._instrument_specs()
        if abs_net < tol:
            return True
        if self._closed_dust_cap > 0 and abs_net <= self._closed_dust_cap + 1e-12:
            return True
        if min_qty > 0 and abs_net < min_qty:
            tracking_sub_min = (
                self._tracked is not None
                and 0.0 < float(self._tracked.get("qty") or 0.0) < min_qty
            )
            if not tracking_sub_min:
                return True
        return False

    def _fetch_signed_net_qty_raw(self) -> float:
        """Exchange truth filtered only by tolerance & closed-dust cap (keeps sub-min_qty fills visible)."""
        pos = self.client.get_symbol_position(self.exec_symbol)
        if not pos:
            return 0.0
        net = float(getattr(pos, "net_qty", 0.0) or 0.0)
        abs_net = abs(net)
        _, _, tol, _ = self._instrument_specs()
        if abs_net < tol:
            return 0.0
        if self._closed_dust_cap > 0 and abs_net <= self._closed_dust_cap + 1e-12:
            return 0.0
        return net

    def _fetch_signed_net_qty(self) -> float:
        """Exchange truth (signed net qty; dust < tolerance or un-closeable min_qty treated as 0.0).

        Raises on API error (callers must not treat unknown as flat).
        """
        pos = self.client.get_symbol_position(self.exec_symbol)
        if not pos:
            return 0.0
        net = float(getattr(pos, "net_qty", 0.0) or 0.0)
        return 0.0 if self._is_untradeable_dust(net) else net

    def _fetch_net_qty(self) -> float:
        """Unsigned net qty (0.0 when flat or below net_qty_tolerance)."""
        return abs(self._fetch_signed_net_qty())

    def _position_obj(self) -> Optional[Position]:
        # Do NOT swallow exchange errors: unknown position must never look flat.
        pos = self.client.get_symbol_position(self.exec_symbol)
        if pos is None:
            return None
        net = float(getattr(pos, "net_qty", 0.0) or 0.0)
        if self._is_untradeable_dust(net):
            return None
        side = "LONG" if net > 0 else "SHORT"
        qty = abs(net)
        fx = self._fx_rate(strict=False)
        entry = 0.0
        tr = self._tracked
        if tr and int(tr.get("fill_ts") or 0) > 0 and float(tr.get("entry") or 0.0) > 0:
            _, _, tol, _ = self._instrument_specs()
            if abs(float(tr.get("qty") or 0.0) - qty) <= max(float(tol or 0.0), 1e-8):
                entry = float(tr["entry"])
        if entry <= 0:
            try:
                entry = float(self.client.get_avg_entry_price(self.exec_symbol, net) or 0.0)
            except Exception:  # noqa: BLE001
                entry = 0.0
        if entry <= 0 and tr:
            entry = float(tr.get("entry") or 0.0)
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
        return _exit_side_for(side)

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
        return _classify_exit_reason_fn(
            rows,
            side=side,
            entry=entry,
            sl=sl,
            tp=tp,
            exit_price=exit_price,
            round_exit_price_fn=self._round_exit_price,
            partial_done=partial_done,
            partial_order_id=partial_order_id,
        )

    def _base_quote(self) -> tuple[str, str]:
        from src.utils.symbol_utils import split_symbol
        return split_symbol(self.exec_symbol)

    def _trade_fee_usdt(self, trade: dict, price_cache: Optional[dict] = None) -> float:
        """Convert one Binance trade's commission to canonical USD/USDT based on commissionAsset."""
        return _fx_trade_fee_usdt(
            trade,
            client=self.client,
            market_symbol=self.symbol,
            exec_symbol=self.exec_symbol,
            fx=self._fx_rate(strict=False),
            price_cache=price_cache,
        )

    def _check_market_bracket(self, intent, *, fx: float = 1.0) -> tuple[bool, str]:
        return _orders.check_market_bracket(self, intent, fx=fx)

    def preflight_order(self, intent) -> tuple[bool, str]:
        return _orders.preflight_order(self, intent)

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

    def _query_order_fill_price(self, order_id: Optional[str]) -> float:
        """Read exact weighted fill price directly from the margin order endpoint (immune to myTrades lag)."""
        if not order_id:
            return 0.0
        fn = getattr(self.client, "get_margin_order", None)
        if not callable(fn):
            return 0.0
        try:
            resp = fn(self.exec_symbol, order_id)
        except Exception:  # noqa: BLE001
            return 0.0
        if not isinstance(resp, dict):
            return 0.0
        try:
            ex_q = float(resp.get("executedQty") or 0.0)
            cum_q = float(resp.get("cummulativeQuoteQty") or 0.0)
            if ex_q > 0 and cum_q > 0:
                return float(cum_q / ex_q)
            px = float(resp.get("price") or 0.0)
            return px if (ex_q > 0 and px > 0) else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            return 0.0

    def _query_order_update_ts(self, order_id: Optional[str]) -> int:
        if not order_id:
            return 0
        fn = getattr(self.client, "get_margin_order", None)
        if not callable(fn):
            return 0
        try:
            resp = fn(self.exec_symbol, order_id)
            if isinstance(resp, dict):
                return normalize_ts_ms(resp.get("updateTime") or resp.get("transactTime") or resp.get("time") or 0)
        except Exception:  # noqa: BLE001
            pass
        return 0

    def _match_entry_trades(self, trades: list, *, side: str, order_id: Optional[str] = None,
                            since_ts: int = 0, until_ts: Optional[int] = None,
                            target_qty: Optional[float] = None) -> list:
        """Find opening-side trades belonging to this execution."""
        return _match_entry_trades_fn(
            trades,
            side=side,
            order_id=order_id,
            since_ts=since_ts,
            until_ts=until_ts,
            target_qty=target_qty,
            clock_skew_ms=CLOCK_SKEW_MS,
        )

    def _resolve_fill_meta(self, pending: dict, filled_qty: float) -> tuple[int, int, Optional[float]]:
        """Derive Binance server fill_ts, entry_last_trade_id, and entry_fee_usdt."""
        placed_ts = normalize_ts_ms(pending.get("ts") or 0)
        transact_ts = normalize_ts_ms(pending.get("transact_ts") or 0)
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
            trade_fill_ts = max(normalize_ts_ms(t.get("time") or t.get("updateTime") or 0) for t in entry_trades)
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
                trade_ts = max(normalize_ts_ms(t.get("time") or t.get("updateTime") or 0) for t in entry_trades)
        except Exception:  # noqa: BLE001
            trade_ts = 0
        return int(trade_ts or order_ts or time.time() * 1000)

    def _select_closing_trades(self, trades: list, *, side: str, since: int,
                               entry_last_trade_id: int = 0) -> list:
        """Select closing-side trades after entry, tolerating trade-ID order and clock skew."""
        return _select_closing_trades_fn(
            trades,
            side=side,
            since=since,
            entry_last_trade_id=entry_last_trade_id,
            clock_skew_ms=CLOCK_SKEW_MS,
        )

    def _poll(self) -> None:
        if self._cancel_remainder:
            if not self._try_cancel_remainder():
                raise RuntimeError("partial limit fill: cancel remaining order failed; retry next tick")
        signed_net = self._fetch_signed_net_qty()
        net = abs(signed_net)
        # P2-A + resting LIMIT cancellation detection: verify exchange order status when net == 0
        # so expired / STP-cancelled / externally cancelled orders cannot linger forever.
        if self._pending is not None and net <= 0:
            otype_p = str(self._pending.get("order_type") or "").lower()
            polls = int(self._pending.get("zero_net_polls") or 0) + 1
            self._pending["zero_net_polls"] = polls
            should_check = (otype_p == "market" and polls >= 2) or (otype_p == "limit" and polls >= 2 and polls % 4 == 2)
            if should_check:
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
                        ev_ts = normalize_ts_ms(order_info.get("updateTime") or 0) or int(time.time() * 1000)
                        self._pending = None
                        self._events.append(BrokerEvent(
                            "cancelled", self.symbol, ev_ts, 0.0, 0.0,
                            reason=f"exchange_{otype_p or 'order'}_{st_str.lower()}",
                            order_id=oid_str or None,
                        ))
                        logger.warning(
                            "pending %s order inactive on exchange; cleared | symbol=%s order_id=%s status=%s",
                            otype_p, self.symbol, oid_str, st_str,
                        )
                    elif exec_qty > 0 and st_str in ("FILLED", "PARTIALLY_FILLED", "CANCELED", "CANCELLED", "EXPIRED"):
                        # Fee-trimmed min_order_qty BUY or sub-min partial fill: _is_untradeable_dust
                        # hides < min_order_qty when _tracked is None, so re-check raw tolerance balance.
                        raw_signed = self._fetch_signed_net_qty_raw()
                        if abs(raw_signed) > 0:
                            signed_net = raw_signed
                            net = abs(raw_signed)
                        elif st_str == "FILLED":
                            # Do not drop immediately on transient account-vs-order endpoint lag:
                            # require >=30s elapsed since updateTime and >=3 consecutive checks,
                            # and recover any closed exit trades before clearing _pending.
                            ev_ts = normalize_ts_ms(order_info.get("updateTime") or 0) or int(time.time() * 1000)
                            now_ms = int(time.time() * 1000)
                            flat_checks = int(self._pending.get("filled_flat_checks") or 0) + 1
                            self._pending["filled_flat_checks"] = flat_checks
                            if flat_checks >= 3 and (now_ms - ev_ts) >= 30_000:
                                oid_str = str(self._pending.get("order_id") or "")
                                self._pending = None
                                self._events.append(BrokerEvent(
                                    "cancelled", self.symbol, ev_ts, 0.0, 0.0,
                                    reason="exchange_filled_but_flat",
                                    order_id=oid_str or None,
                                ))
                                logger.warning(
                                    "pending %s order filled on exchange but net position stayed flat >=30s; cleared | symbol=%s order_id=%s",
                                    otype_p, self.symbol, oid_str,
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
                signed_net = self._fetch_signed_net_qty_raw()
                net = abs(signed_net)
                if net <= 0:
                    return
                _, _, _, min_qty = self._instrument_specs()
                if min_qty > 0 and net < min_qty:
                    logger.warning(
                        "partial limit fill below min_order_qty | symbol=%s qty=%s min_order_qty=%s",
                        self.symbol, net, min_qty,
                    )
            # P0-1: Always invalidate entry cache on a new fill so same-qty re-entries never reuse a prior trade's entry.
            inv = getattr(self.client, "invalidate_entry_cache", None)
            if callable(inv):
                inv(self.exec_symbol)
            entry = float(p.get("sync_entry_price") or 0.0) if p.get("order_type") == "market" else 0.0
            if entry <= 0 and p.get("order_id"):
                entry = self._query_order_fill_price(p.get("order_id"))
            if entry <= 0:
                entry = self._avg(signed_net)
            if entry <= 0 and float(p.get("sync_entry_price") or 0.0) > 0:
                entry = float(p["sync_entry_price"])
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
            self._closed_dust_cap = 0.0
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
        # exit detection: tracked position gone (including un-closeable fee dust or side-flip)
        is_effectively_closed = False
        side_flipped_non_dust = False
        if self._tracked is not None:
            if net <= 0:
                is_effectively_closed = True
            else:
                _, _, tol, min_qty = self._instrument_specs()
                tracked_long = str(self._tracked.get("side") or "").upper() == "LONG"
                tracked_qty = float(self._tracked.get("qty") or 0.0)
                dust_bound = max(tol, min_qty)
                if min_qty > 0 and net < min_qty and tracked_qty >= min_qty:
                    is_effectively_closed = True
                elif (signed_net > 0) != tracked_long:
                    is_effectively_closed = True
                    if dust_bound <= 0 or net >= dust_bound:
                        side_flipped_non_dust = True
        if self._tracked is not None and is_effectively_closed:
            if net > 0 and not side_flipped_non_dust:
                # Remember closed un-closeable dust cap so next tick doesn't re-adopt it as an orphan!
                self._closed_dust_cap = max(self._closed_dust_cap, float(net))
            else:
                self._closed_dust_cap = 0.0
            if side_flipped_non_dust:
                logger.error(
                    "tracked position flipped to opposite non-dust side; closing tracked trade "
                    "and leaving opposite position visible for orphan guard | symbol=%s tracked_side=%s net_qty=%s",
                    self.symbol, self._tracked.get("side"), signed_net,
                )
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
                if side_flipped_non_dust:
                    # Opposite-side position with no closing trade evidence: leave to runner side_mismatch guard.
                    return
                raise RuntimeError("exit detected but closing trades unavailable; retry next tick")
            qty_sum = sum(float(r.get("qty") or r.get("executedQty") or 0) for r in rows)
            px_sum = sum(float(r.get("price") or 0) * float(r.get("qty") or r.get("executedQty") or 0) for r in rows)
            if qty_sum <= 0:
                raise RuntimeError("exit detected but closing trade qty is zero; retry next tick")
            price_cache: dict = {}
            exit_fee = sum(self._trade_fee_usdt(r, price_cache) for r in rows)
            exit_price = (px_sum / qty_sum) if qty_sum > 0 else (self._last_price or tr["entry"])
            exit_ts = max([normalize_ts_ms(r.get("time") or r.get("updateTime") or 0) for r in rows] or [0]) or 0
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
            inv = getattr(self.client, "invalidate_entry_cache", None)
            if callable(inv):
                inv(self.exec_symbol)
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
        self._closed_dust_cap = 0.0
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
        return _orders.place_partial_close_order(self, symbol, side, qty, client_order_id=client_order_id)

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
        fx = self._fx_rate(strict=False)
        exec_sl = self._to_exec_price(float(sl), fx) if sl is not None else None
        exec_tp = self._to_exec_price(float(tp), fx) if tp is not None else None
        exec_entry_ref = self._to_exec_price(float(entry_ref), fx) if float(entry_ref or 0.0) > 0 else 0.0
        pending: dict[str, Any] = {
            "side": side_u,
            "qty": float(qty),
            "sl": exec_sl,
            "tp": exec_tp,
            "order_id": str(order_id),
            "ts": ts_val,
            "transact_ts": int(placed_ts or 0),
            "entry_ref": exec_entry_ref,
            "order_type": otype,
            "client_order_id": client_order_id,
        }
        if otype == "limit":
            raw_lp = float(limit_price if limit_price is not None else entry_ref or 0.0)
            pending["limit_price"] = self._to_exec_price(raw_lp, fx) if raw_lp > 0 else 0.0
            pending["expires_ts"] = int(expires_ts) if expires_ts is not None else None
        self._pending = pending

    def clear_pending(self) -> None:
        """Clear pending state only after caller has confirmed the exchange is flat."""
        self._pending = None
        self._cancel_remainder = False

    def resolve_submitted_order(self, symbol: str, client_order_id: str) -> tuple[str, Optional[dict]]:
        return _orders.resolve_submitted_order(self, symbol, client_order_id)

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
        return _orders.recover_ambiguous_submission(
            self,
            ambiguous_error_cls=AmbiguousOrderError,
            client_order_id=client_order_id,
            bside=bside,
            qty=qty,
            stop_loss=stop_loss,
            take_profit=take_profit,
            order_type=order_type,
            limit_price=limit_price,
            expires_ts=expires_ts,
            exc=exc,
        )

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
        return _orders.place_market_order(
            self, symbol, side, qty,
            stop_loss=stop_loss, take_profit=take_profit, client_order_id=client_order_id,
        )

    def place_limit_order(self, symbol: str, side: str, qty: float, price: float, *,
                          stop_loss: Optional[float] = None,
                          take_profit: Optional[float] = None,
                          expires_ts: Optional[int] = None,
                          client_order_id: Optional[str] = None) -> Optional[str]:
        return _orders.place_limit_order(
            self, symbol, side, qty, price,
            stop_loss=stop_loss, take_profit=take_profit,
            expires_ts=expires_ts, client_order_id=client_order_id,
        )

    def place_oco_order(self, symbol: str, side: str, qty: float, price: float,
                        stop_price: float, stop_limit_price: float) -> bool:
        return _orders.place_oco_order(self, symbol, side, qty, price, stop_price, stop_limit_price)

    def has_active_exit_orders(self, symbol: str, side: str, qty: float) -> bool:
        return _orders.has_active_exit_orders(self, symbol, side, qty)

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
        exit_ts = max(normalize_ts_ms(r.get("time") or r.get("updateTime") or 0) for r in rows)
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
        return _orders.account_equity_usdt(self)

    def close(self) -> None:
        close_fn = getattr(self.client, "close", None)
        if callable(close_fn):
            try:
                close_fn()
            except Exception:  # noqa: BLE001
                pass
