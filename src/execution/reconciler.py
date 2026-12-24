"""Startup/periodic reconciliation: broker truth ↔ ledger ↔ runner state.

Never auto-enter while a broker position exists without a ledger owner. An orphan
position must be protected/closed by an operator; a ledger-open execution with no
broker position must be investigated before trading again. The runner calls this at
start (and can call periodically); it only returns a decision, it does not trade.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.execution.brokers import Position


@dataclass(frozen=True)
class ReconcileResult:
    status: str               # flat | pending | open | orphan_position | missing_position
    can_trade: bool
    execution_ref: Optional[str] = None
    position: Optional[Position] = None
    detail: str = ""


def reconcile(symbol: str, ledger, broker) -> ReconcileResult:
    """Compare the ledger's active execution with the broker's current position."""
    open_state = ledger.open_state()
    pos = broker.get_position(symbol)
    ref = (open_state or {}).get("execution_ref")
    filled = bool(open_state and open_state.get("filled"))

    if pos is not None and open_state is None:
        return ReconcileResult("orphan_position", False, None, pos,
                               "broker has a position with no ledger owner; protect/close before trading")
    if pos is None and open_state is not None:
        status = "pending" if not filled else "missing_position"
        return ReconcileResult(status, False, ref, None,
                               "ledger has an open execution but broker is flat; investigate and do not re-enter")
    if pos is not None and open_state is not None:
        sub_side = str((open_state.get("submitted") or {}).get("side") or "").upper()
        pos_side = str(getattr(pos, "side", "") or "").upper()
        if sub_side and pos_side and sub_side != pos_side:
            return ReconcileResult(
                "side_mismatch", False, ref, pos,
                f"ledger owner side ({sub_side}) mismatches broker position side ({pos_side}); "
                "resolve manually before trading",
            )
        return ReconcileResult("open", False, ref, pos,
                               "ledger owner and broker position match; continue managing this owner only")
    return ReconcileResult("flat", True, None, None, "")
