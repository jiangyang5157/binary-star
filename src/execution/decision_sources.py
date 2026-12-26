"""Canonical decision view & protocol for the execution core.

Adapters (such as `LLMDecisionSource`) implement `DecisionSource` and convert
strategy artifacts into `DecisionView` + `OrderIntent`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional, Protocol

from src.execution.intents import OrderIntent


@dataclass(frozen=True)
class DecisionView:
    symbol: str
    ts: int
    action: str                 # enter | hold
    decision_ref: str
    source_stage: str
    release: str = ""
    strategy: str = ""
    priority: Optional[int] = None
    intent: Optional[OrderIntent] = None
    reason_codes: tuple = ()
    checks: tuple = ()
    rationale: str = ""


class DecisionSource(Protocol):
    def latest(self, symbol: str, *, as_of: Optional[int] = None) -> Optional[DecisionView]: ...


class StaticDecisionSource:
    """In-memory chronological DecisionSource (for deterministic tests & replay fixtures)."""

    def __init__(self, views: Iterable[DecisionView] = ()):
        self._views: list[DecisionView] = sorted(
            views, key=lambda v: (int(v.ts), str(v.decision_ref))
        )

    def add(self, view: DecisionView) -> None:
        self._views.append(view)
        self._views.sort(key=lambda v: (int(v.ts), str(v.decision_ref)))

    def latest(self, symbol: str, *, as_of: Optional[int] = None) -> Optional[DecisionView]:
        sym = str(symbol).upper()
        matched = [
            v for v in self._views
            if str(v.symbol).upper() == sym and (as_of is None or int(v.ts) <= int(as_of))
        ]
        return matched[-1] if matched else None

    def latest_selected(self, symbol: str, *, as_of: Optional[int] = None) -> Optional[DecisionView]:
        sym = str(symbol).upper()
        for v in reversed(self._views):
            if str(v.symbol).upper() != sym:
                continue
            if as_of is not None and int(v.ts) > int(as_of):
                continue
            if v.intent is not None:
                return v
        return None
