"""Binance Spot Margin (Cross) Broker adapter for the new execution core.

Reuses BinanceMarginClient for orders/OCO/position/avg-entry/trades; this adapter only
translates real exchange state into BrokerEvents (actual fill/exit/fee) and account equity.
No strategy logic here. Real orders only happen when a LiveLoop is started by the user.
"""
from __future__ import annotations

import time
from typing import Any, List, Optional

import logging

logger = logging.getLogger(__name__)

from src.execution.brokers import BrokerEvent, Position
from src.infrastructure.binance.price_filters import check_percent_price_by_side


class BinanceMarginBroker:
    def __init__(self, client: Any, symbol: str, *, bar_ms: int = 900_000):
        self.client = client
        self.symbol = symbol.upper()
        self.bar_ms = int(bar_ms)
        self._pending: Optional[dict] = None
        self._tracked: Optional[dict] = None
        self._events: List[BrokerEvent] = []
        self._last_price = 0.0
        self._cancel_remainder = False

    # ── helpers ──────────────────────────────────────────────────
    def _fetch_net_qty(self) -> float:
        """Exchange truth; raises on API error (callers must not treat unknown as flat)."""
        pos = self.client.get_symbol_position(self.symbol)
        return abs(float(getattr(pos, "net_qty", 0.0) or 0.0)) if pos else 0.0

    def _position_obj(self) -> Optional[Position]:
        # Do NOT swallow exchange errors: unknown position must never look flat.
        pos = self.client.get_symbol_position(self.symbol)
        if pos is None:
            return None
        net = float(getattr(pos, "net_qty", 0.0) or 0.0)
        if abs(net) <= 0:
            return None
        side = "LONG" if net > 0 else "SHORT"
        qty = abs(net)
        entry = 0.0
        try:
            entry = float(self.client.get_avg_entry_price(self.symbol, net) or 0.0)
        except Exception:  # noqa: BLE001
            entry = 0.0
        if entry <= 0 and self._tracked:
            entry = float(self._tracked.get("entry") or 0.0)
        sl = (self._tracked or {}).get("sl")
        tp = (self._tracked or {}).get("tp")
        return Position(self.symbol, side, qty, entry, sl, tp)

    def _trades(self) -> list:
        # Exchange truth; raise on API error (exit must not be recorded with fallback price/fee).
        fn = getattr(self.client, "get_my_trades", None)
        if fn is not None:
            return list(fn(self.symbol, 500) or [])
        raw = getattr(self.client, "client", None)
        if raw is not None:
            return list(raw.margin_my_trades(symbol=self.symbol, limit=500) or [])
        return []

    def _exit_side(self, side: str) -> str:
        return "SELL" if side == "LONG" else "BUY"

    def preflight_order(self, intent) -> tuple[bool, str]:
        """Validate entry/exit prices against Binance PERCENT_PRICE_BY_SIDE before entry.

        Exit side is the side of the OCO order: SELL for a long exit, BUY for a short
        exit.  BUY orders use bid multipliers, SELL orders use ask multipliers.
        Missing filter support on a test/fake client is tolerated; a real client's
        failed filter/avg-price fetch fails closed so we never enter an order whose
        OCO would predictably be rejected.
        """
        get_filters = getattr(self.client, "get_price_filters", None)
        if not callable(get_filters):
            return True, "price_filters_unavailable"
        try:
            filters = get_filters(self.symbol)
        except Exception as e:  # noqa: BLE001
            return False, f"price_filters_error: {e}"
        if filters is None:
            return False, "price_filters_unavailable"
        get_avg = getattr(self.client, "get_avg_price", None)
        if not callable(get_avg):
            return False, "avg_price_unavailable"
        try:
            avg = float(get_avg(self.symbol) or 0.0)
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
            checks.append((entry_side, float(px), "entry_limit"))
        checks.append((exit_side, float(intent.take_profit), "take_profit"))
        checks.append((exit_side, float(intent.stop_loss), "stop_loss"))
        for order_side, price, label in checks:
            ok, detail = check_percent_price_by_side(filters, order_side, price, avg)
            if not ok:
                return False, f"{label}: {detail}"
        return True, ""

    def _avg(self, qty: float) -> float:
        try:
            return float(self.client.get_avg_entry_price(self.symbol, qty) or 0.0)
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
            ok = bool(self.client.cancel_all_symbol_orders(self.symbol))
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            self._cancel_remainder = False
        return ok

    def _poll(self) -> None:
        if self._cancel_remainder:
            if not self._try_cancel_remainder():
                raise RuntimeError("partial limit fill: cancel remaining order failed; retry next tick")
        net = self._fetch_net_qty()
        # fill detection: accepted entry (market or limit touch) now has a position
        if self._pending is not None and net > 0:
            p = self._pending
            entry = self._avg(net)
            if entry <= 0:
                try:
                    entry = float(self.client.get_ticker_price(self.symbol) or 0.0)
                except Exception:  # noqa: BLE001
                    entry = 0.0
            if entry <= 0:
                raise RuntimeError("fill detected but entry price unavailable; retry next tick")
            self._tracked = {"side": p["side"], "qty": net, "entry": entry,
                             "fill_ts": int(p.get("ts") or 0), "sl": p.get("sl"), "tp": p.get("tp")}
            self._pending = None
            self._events.append(BrokerEvent("fill", self.symbol, int(self._tracked["fill_ts"]),
                                            float(entry), float(net), order_id=str(p.get("order_id") or "")))
            if p.get("order_type") == "limit" and float(net) + 1e-9 < float(p.get("qty") or 0.0):
                # Never leave the unfilled remainder resting: it could add to the position.
                self._cancel_remainder = True
                if not self._try_cancel_remainder():
                    logger.warning("partial limit fill: cancel remainder failed | symbol=%s qty_filled=%s ordered=%s",
                                   self.symbol, net, p.get("qty"))
                    raise RuntimeError("partial limit fill: cancel remaining order failed; retry next tick")
        # orphan/live-restart position: track it (no fill event; runner reconcile owns it)
        if self._tracked is None and self._pending is None and net > 0:
            pos = self._position_obj()
            if pos is not None:
                self._tracked = {"side": pos.side, "qty": pos.qty, "entry": pos.entry_price,
                                 "fill_ts": 0, "sl": pos.stop_loss, "tp": pos.take_profit}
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
            closing = self._exit_side(tr["side"])
            rows = []
            for t in self._trades():
                try:
                    ts = int(t.get("time") or t.get("updateTime") or 0)
                    is_buyer = bool(t.get("isBuyer", False))
                    if ts and ts > since and ((closing == "BUY") == is_buyer):
                        rows.append(t)
                except Exception:  # noqa: BLE001
                    continue
            if not rows:
                raise RuntimeError("exit detected but closing trades unavailable; retry next tick")
            qty_sum = sum(float(r.get("qty") or r.get("executedQty") or 0) for r in rows)
            px_sum = sum(float(r.get("price") or 0) * float(r.get("qty") or r.get("executedQty") or 0) for r in rows)
            if qty_sum <= 0:
                raise RuntimeError("exit detected but closing trade qty is zero; retry next tick")
            fee = sum(float(r.get("commission") or 0) for r in rows)
            exit_price = (px_sum / qty_sum) if qty_sum > 0 else (self._last_price or tr["entry"])
            exit_ts = max([int(r.get("time") or 0) for r in rows] or [0]) or 0
            if exit_ts <= 0:
                exit_ts = since + self.bar_ms
            sl = tr.get("sl"); tp = tr.get("tp"); reason = "manual"
            if sl is not None and tp is not None:
                if tr["side"] == "LONG":
                    reason = "sl" if exit_price <= float(sl) else ("tp" if exit_price >= float(tp) else "manual")
                else:
                    reason = "sl" if exit_price >= float(sl) else ("tp" if exit_price <= float(tp) else "manual")
            bars = max(1, int(round((exit_ts - since) / self.bar_ms))) if since else None
            self._events.append(BrokerEvent("exit", self.symbol, int(exit_ts), float(exit_price),
                                            float(tr["qty"]), reason=reason, fee=float(fee),
                                            gap_stop=False, bars_held=bars))
            self._tracked = None

    def track_existing(self, position: Position, fill_ts: int = 0, *,
                       sl=None, tp=None) -> None:
        """Hydrate tracked state for a ledger-owned open position after restart (no fill event)."""
        self._tracked = {"side": position.side, "qty": float(position.qty),
                         "entry": float(position.entry_price), "fill_ts": int(fill_ts or 0),
                         "sl": sl if sl is not None else position.stop_loss,
                         "tp": tp if tp is not None else position.take_profit}
        self._pending = None

    # ── Broker protocol ──────────────────────────────────────────
    def drain_events(self) -> List[BrokerEvent]:
        out, self._events = self._events, []
        return out

    def get_position(self, symbol: str) -> Optional[Position]:
        return self._position_obj() if symbol.upper() == self.symbol else None

    def get_avg_entry_price(self, symbol: str, qty: float) -> float:
        return self._avg(qty) if symbol.upper() == self.symbol else 0.0

    def place_market_order(self, symbol: str, side: str, qty: float, *,
                           stop_loss: Optional[float] = None,
                           take_profit: Optional[float] = None) -> Optional[str]:
        if symbol.upper() != self.symbol or qty <= 0:
            return None
        if self._pending is not None:
            return None
        try:
            already_open = self._fetch_net_qty() > 0
        except Exception:  # noqa: BLE001 - unknown broker state: never place a new order
            return None
        if already_open:
            return None
        try:
            oid = self.client.place_market_order(symbol, side, float(qty))
        except Exception:  # noqa: BLE001
            return None
        if oid is None:
            return None
        bside = "LONG" if side.upper() == "BUY" else "SHORT"
        self._pending = {"side": bside, "qty": float(qty), "sl": stop_loss, "tp": take_profit,
                         "order_id": str(oid), "ts": int(time.time() * 1000), "entry_ref": 0.0,
                         "order_type": "market"}
        return str(oid)

    def place_limit_order(self, symbol: str, side: str, qty: float, price: float, *,
                          stop_loss: Optional[float] = None,
                          take_profit: Optional[float] = None,
                          expires_ts: Optional[int] = None) -> Optional[str]:
        """Place a GTC limit entry; fills are detected by `_poll` (position appears)."""
        if symbol.upper() != self.symbol or qty <= 0 or price <= 0:
            return None
        if self._pending is not None or self._cancel_remainder:
            return None
        try:
            already_open = self._fetch_net_qty() > 0
        except Exception:  # noqa: BLE001 - unknown broker state: never place a new order
            return None
        if already_open:
            return None
        try:
            oid = self.client.place_limit_order(symbol, side, float(qty), float(price))
        except Exception:  # noqa: BLE001
            return None
        if oid is None:
            return None
        bside = "LONG" if side.upper() == "BUY" else "SHORT"
        self._pending = {"side": bside, "qty": float(qty), "sl": stop_loss, "tp": take_profit,
                         "order_id": str(oid), "ts": int(time.time() * 1000),
                         "entry_ref": float(price), "order_type": "limit",
                         "limit_price": float(price),
                         "expires_ts": int(expires_ts) if expires_ts is not None else None}
        return str(oid)

    def place_oco_order(self, symbol: str, side: str, qty: float, price: float,
                        stop_price: float, stop_limit_price: float) -> bool:
        if symbol.upper() != self.symbol:
            return False
        try:
            ok = bool(self.client.place_oco_order(symbol, side, qty, price, stop_price, stop_limit_price))
        except Exception:  # noqa: BLE001
            return False
        if ok and self._tracked is not None:
            self._tracked["sl"] = float(stop_price)
            self._tracked["tp"] = float(price)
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
        orders = fn(self.symbol) or []
        want = str(side).upper()
        need = float(qty or 0.0)
        for o in orders:
            try:
                if str(getattr(o, "side", "")).upper() != want:
                    continue
                if str(getattr(o, "status", "")).upper() in ("CANCELED", "CANCELLED", "FILLED", "EXPIRED", "REJECTED"):
                    continue
                orig = float(getattr(o, "orig_qty", 0.0) or 0.0)
                if orig > 0 and orig + 1e-9 >= need:
                    return True
            except (TypeError, ValueError):
                continue
        return False

    def recover_exit_event(self, position: Position, fill_ts: int):
        """Reconstruct a closing trade while the loop was down; None if not enough evidence."""
        side = "SELL" if position.side == "LONG" else "BUY"
        since = int(fill_ts or 0)
        rows = []
        for t in self._trades():
            try:
                ts = int(t.get("time") or t.get("updateTime") or 0)
                is_buyer = bool(t.get("isBuyer", False))
                if ts > since and ((side == "BUY") == is_buyer):
                    rows.append(t)
            except Exception:  # noqa: BLE001
                continue
        if not rows:
            return None
        qty_sum = sum(float(r.get("qty") or r.get("executedQty") or 0) for r in rows)
        if qty_sum <= 0 or qty_sum + 1e-9 < float(position.qty) * 0.99:
            return None
        px_sum = sum(float(r.get("price") or 0) * float(r.get("qty") or r.get("executedQty") or 0) for r in rows)
        exit_price = px_sum / qty_sum
        fee = sum(float(r.get("commission") or 0) for r in rows)
        exit_ts = max(int(r.get("time") or 0) for r in rows)
        sl = position.stop_loss
        tp = position.take_profit
        reason = "manual"
        if sl is not None and tp is not None:
            if position.side == "LONG":
                reason = "sl" if exit_price <= float(sl) else ("tp" if exit_price >= float(tp) else "manual")
            else:
                reason = "sl" if exit_price >= float(sl) else ("tp" if exit_price <= float(tp) else "manual")
        bars = None
        if since > 0:
            bars = max(1, int(round((exit_ts - since) / self.bar_ms)))
        return BrokerEvent("exit", self.symbol, int(exit_ts), float(exit_price),
                           float(position.qty), reason=reason, fee=float(fee),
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
        orders = fn(self.symbol)
        return len(list(orders or []))

    def cancel_all_symbol_orders(self, symbol: str) -> bool:
        if symbol.upper() != self.symbol:
            return False
        try:
            ok = bool(self.client.cancel_all_symbol_orders(symbol))
        except Exception:  # noqa: BLE001
            return False
        if ok:
            self._pending = None
            self._cancel_remainder = False
        return ok

    def execute_market_close(self, symbol: str) -> bool:
        if symbol.upper() != self.symbol:
            return False
        try:
            return bool(self.client.execute_market_close(symbol))
        except Exception:  # noqa: BLE001
            return False

    def mark_price(self) -> float:
        """Current ticker price for the optional position price lane (only called while a position is open)."""
        try:
            return float(self.client.get_ticker_price(self.symbol) or 0.0)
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
