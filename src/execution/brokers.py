"""Broker boundary for the new execution core.

The runner only talks to a `Broker`; exchange-specific transports stay behind this
boundary (PaperBroker for deterministic replay/paper, Binance adapter later). This is a
Protocol-style contract, not a base class — implementations are independent.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol


@dataclass(frozen=True)
class Position:
    symbol: str
    side: str                 # LONG | SHORT
    qty: float
    entry_price: float
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None


@dataclass(frozen=True)
class BrokerEvent:
    """Immutable execution fact observed from the broker (actual fill / actual exit)."""

    kind: str                 # fill | exit
    symbol: str
    ts: int
    price: float
    qty: float
    reason: str = ""          # exit reason: tp | sl | timeout | manual | ...
    fee: float = 0.0          # total fee for this execution event (quote currency)
    order_id: Optional[str] = None
    gap_stop: bool = False
    bars_held: Optional[int] = None


class Broker(Protocol):
    def on_bar(self, bar) -> None: ...
    def drain_events(self) -> list[BrokerEvent]: ...
    def get_position(self, symbol: str) -> Optional[Position]: ...
    def get_avg_entry_price(self, symbol: str, qty: float) -> float: ...
    def place_market_order(self, symbol: str, side: str, qty: float, *,
                           stop_loss: Optional[float] = None,
                           take_profit: Optional[float] = None) -> Optional[str]: ...
    def place_limit_order(self, symbol: str, side: str, qty: float, price: float, *,
                          stop_loss: Optional[float] = None,
                          take_profit: Optional[float] = None,
                          expires_ts: Optional[int] = None) -> Optional[str]: ...
    def place_oco_order(self, symbol: str, side: str, qty: float, price: float,
                        stop_price: float, stop_limit_price: float) -> bool: ...
    def cancel_all_symbol_orders(self, symbol: str) -> bool: ...
    def execute_market_close(self, symbol: str) -> bool: ...
