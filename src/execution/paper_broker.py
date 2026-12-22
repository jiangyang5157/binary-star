"""Deterministic paper broker (OHLC bars; next-micro-open market fill; fixed SL/TP).

Bars are passed by the runner via `on_bar(bar)`. A market order placed on one bar fills
at the NEXT bar's open; entry and exit can both happen on that same fill bar (SL-first).
Fees are recorded as actual paper fills (total quote fee on exit).
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, List, Optional

from src.execution.brokers import BrokerEvent, Position
from src.execution.exit_policies import ExitPolicy


def _v(bar, key: str) -> float:
    return float(bar[key]) if isinstance(bar, dict) else float(getattr(bar, key))


def _ts(bar) -> int:
    return int(bar["open_time"] if isinstance(bar, dict) else bar.open_time)


class PaperBroker:
    def __init__(self, symbol: str, exit_policy: ExitPolicy, *,
                 taker_fee_rate: float = 0.001, sl_slippage_buffer: float = 0.0):
        self.symbol = symbol.upper()
        self.exit_policy = exit_policy
        self.taker_fee_rate = float(taker_fee_rate)
        self.sl_slippage_buffer = float(sl_slippage_buffer)
        self._pending: Optional[dict] = None
        self._position: Optional[Position] = None
        self._last_bar: Optional[dict] = None
        self._bar_no = 0
        self._fill_bar_no = 0
        self._events: List[BrokerEvent] = []
        self._seq = 0

    def on_bar(self, bar) -> None:
        self._bar_no += 1
        o, h, l, c, ts = (_v(bar, "open"), _v(bar, "high"), _v(bar, "low"),
                          _v(bar, "close"), _ts(bar))
        self._last_bar = {"open": o, "high": h, "low": l, "close": c, "open_time": ts}
        # 1) pending order fills: market at next bar open; limit only on touch
        #    (bar open_time <= expires_ts; no lookahead; fill price = limit, conservative).
        if self._pending is not None:
            p = self._pending
            if p.get("order_type") == "limit":
                expires = p.get("expires_ts")
                if expires is not None and ts > int(expires):
                    self._pending = None
                else:
                    px = float(p["limit_price"])
                    touched = (l <= px) if p["side"] == "LONG" else (h >= px)
                    if touched:
                        self._pending = None
                        self._position = Position(symbol=self.symbol, side=p["side"], qty=p["qty"],
                                                  entry_price=px, stop_loss=p.get("stop_loss"),
                                                  take_profit=p.get("take_profit"))
                        self._fill_bar_no = self._bar_no
                        self._events.append(BrokerEvent(kind="fill", symbol=self.symbol, ts=ts,
                                                        price=px, qty=float(p["qty"]), order_id=p.get("order_id")))
            else:
                self._pending = None
                self._position = Position(symbol=self.symbol, side=p["side"], qty=p["qty"],
                                          entry_price=o, stop_loss=p.get("stop_loss"),
                                          take_profit=p.get("take_profit"))
                self._fill_bar_no = self._bar_no
                self._events.append(BrokerEvent(kind="fill", symbol=self.symbol, ts=ts,
                                                price=o, qty=float(p["qty"]), order_id=p.get("order_id")))
        # 2) fixed SL/TP (SL-first, gap-through) on this bar (fill bar included)
        if self._position is not None:
            dec = self.exit_policy.on_bar(self._position, bar)
            if dec is not None:
                self._close(dec.price, dec.reason, dec.ts, gap_stop=dec.gap_stop)

    def _close(self, price: float, reason: str, ts: int, *, gap_stop: bool = False) -> None:
        pos = self._position
        if pos is None:
            return
        fee = self.taker_fee_rate * (pos.entry_price + price) * pos.qty
        bars = max(1, self._bar_no - self._fill_bar_no + 1)
        self._events.append(BrokerEvent(kind="exit", symbol=self.symbol, ts=ts, price=price,
                                        qty=pos.qty, reason=reason, fee=fee,
                                        gap_stop=gap_stop, bars_held=bars))
        self._position = None

    def drain_events(self) -> List[BrokerEvent]:
        out, self._events = self._events, []
        return out

    def mark_price(self) -> float:
        """Latest known paper mark (last fed bar close); live-like lane mark only."""
        return float(self._last_bar["close"]) if self._last_bar else 0.0

    def get_position(self, symbol: str) -> Optional[Position]:
        return self._position if symbol.upper() == self.symbol else None

    def get_avg_entry_price(self, symbol: str, qty: float) -> float:
        pos = self.get_position(symbol)
        return float(pos.entry_price) if pos is not None else 0.0

    def place_market_order(self, symbol: str, side: str, qty: float, *,
                           stop_loss: Optional[float] = None,
                           take_profit: Optional[float] = None) -> Optional[str]:
        if symbol.upper() != self.symbol or self._position is not None or self._pending is not None or qty <= 0:
            return None
        if self._last_bar is None:
            return None
        side = "LONG" if side.upper() == "BUY" else "SHORT" if side.upper() == "SELL" else side.upper()
        self._seq += 1
        oid = f"paper-{self._seq}"
        self._pending = {"side": side, "qty": float(qty), "order_id": oid,
                         "order_type": "market",
                         "placed_ts": int(self._last_bar["open_time"]),
                         "stop_loss": stop_loss, "take_profit": take_profit}
        return oid

    def place_limit_order(self, symbol: str, side: str, qty: float, price: float, *,
                          stop_loss: Optional[float] = None,
                          take_profit: Optional[float] = None,
                          expires_ts: Optional[int] = None) -> Optional[str]:
        if symbol.upper() != self.symbol or self._position is not None or self._pending is not None or qty <= 0 or price <= 0:
            return None
        if self._last_bar is None:
            return None
        side = "LONG" if side.upper() == "BUY" else "SHORT" if side.upper() == "SELL" else side.upper()
        if side not in ("LONG", "SHORT"):
            return None
        self._seq += 1
        oid = f"paper-l-{self._seq}"
        self._pending = {"side": side, "qty": float(qty), "order_id": oid,
                         "order_type": "limit", "limit_price": float(price),
                         "expires_ts": (int(expires_ts) if expires_ts is not None else None),
                         "placed_ts": int(self._last_bar["open_time"]),
                         "stop_loss": stop_loss, "take_profit": take_profit}
        return oid

    def place_oco_order(self, symbol: str, side: str, qty: float, price: float,
                        stop_price: float, stop_limit_price: float) -> bool:
        pos = self.get_position(symbol)
        if pos is None:
            return False
        self._position = replace(pos, stop_loss=float(stop_price), take_profit=float(price))
        return True

    def cancel_all_symbol_orders(self, symbol: str) -> bool:
        if symbol.upper() != self.symbol:
            return False
        self._pending = None
        return True

    def execute_market_close(self, symbol: str) -> bool:
        pos = self.get_position(symbol)
        if pos is None:
            return False
        bar = self._last_bar or {"close": pos.entry_price, "open_time": 0}
        self._close(float(bar["close"]), "manual", int(bar["open_time"]))
        return True
