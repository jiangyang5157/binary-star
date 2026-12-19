"""Canonical execution intent — the stable input contract for order management.

This module is deliberately independent of legacy strategy `Action`/`OrderPlan` and of
Strategy-decision artifacts. Decision sources map their artifacts into `OrderIntent`; the execution
core only sees this contract. Keep decision-specific naming out of this layer.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

SIDES = ("LONG", "SHORT")
ORDER_TYPES = ("market", "limit")


@dataclass(frozen=True)
class OrderIntent:
    """A request to open one order. It is not yet an execution; runner adds execution_ref/owner."""

    symbol: str
    side: str                 # LONG | SHORT
    order_type: str
    entry_ref: float
    stop_loss: float
    take_profit: float
    risk_pct: float
    decision_ref: str
    release: str = ""
    strategy: str = ""
    priority: Optional[int] = None
    source_stage: str = ""
    # Optional order-type-specific fields (additive; positional compatibility kept).
    limit_price: Optional[float] = None
    pending_timeout_min: int = 0

    def validation_error(self) -> Optional[str]:
        if self.side not in SIDES:
            return f"invalid side: {self.side!r}"
        if self.order_type not in ORDER_TYPES:
            return f"unsupported order_type: {self.order_type!r} (supported: {', '.join(ORDER_TYPES)})"
        if not all(isinstance(x, (int, float)) and x > 0 for x in (self.entry_ref, self.stop_loss, self.take_profit)):
            return "entry/stop_loss/take_profit must be > 0"
        price = self.entry_ref
        if self.order_type == "limit":
            lp = self.limit_price if self.limit_price is not None else self.entry_ref
            if not isinstance(lp, (int, float)) or lp <= 0:
                return "limit_price must be > 0 for limit orders"
            if int(self.pending_timeout_min or 0) <= 0:
                return "pending_timeout_min must be > 0 for limit orders"
            price = float(lp)
        if self.side == "LONG":
            if not (self.stop_loss < price < self.take_profit):
                return f"LONG order must satisfy SL < {'limit' if self.order_type == 'limit' else 'entry'} < TP (sl={self.stop_loss} entry={price} tp={self.take_profit})"
        else:
            if not (self.take_profit < price < self.stop_loss):
                return f"SHORT order must satisfy TP < {'limit' if self.order_type == 'limit' else 'entry'} < SL (tp={self.take_profit} entry={price} sl={self.stop_loss})"
        if self.risk_pct <= 0:
            return "risk_pct must be > 0"
        if not self.decision_ref:
            return "decision_ref required"
        return None
