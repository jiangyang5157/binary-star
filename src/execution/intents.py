"""Canonical execution intent — the stable input contract for order management.

This module is deliberately independent of legacy strategy `Action`/`OrderPlan` and of
Strategy-decision artifacts. Decision sources map their artifacts into `OrderIntent`; the execution
core only sees this contract. Keep decision-specific naming out of this layer.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

SIDES = ("LONG", "SHORT")
ORDER_TYPES = ("market",)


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

    def validation_error(self) -> Optional[str]:
        if self.side not in SIDES:
            return f"invalid side: {self.side!r}"
        if self.order_type not in ORDER_TYPES:
            return f"unsupported order_type: {self.order_type!r} (v1 only market)"
        if not all(isinstance(x, (int, float)) and x > 0 for x in (self.entry_ref, self.stop_loss, self.take_profit)):
            return "entry/stop_loss/take_profit must be > 0"
        if self.side == "LONG":
            if not (self.stop_loss < self.entry_ref < self.take_profit):
                return f"LONG order must satisfy SL < entry < TP (sl={self.stop_loss} entry={self.entry_ref} tp={self.take_profit})"
        else:
            if not (self.take_profit < self.entry_ref < self.stop_loss):
                return f"SHORT order must satisfy TP < entry < SL (tp={self.take_profit} entry={self.entry_ref} sl={self.stop_loss})"
        if self.risk_pct <= 0:
            return "risk_pct must be > 0"
        if not self.decision_ref:
            return "decision_ref required"
        return None
