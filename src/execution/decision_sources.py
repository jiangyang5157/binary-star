"""Decision sources: workflow artifacts → canonical OrderIntent.

Adapters live here, not in order management. A new decision artifact/provider only needs
to implement `DecisionSource` and can be injected into `ExecutionRunner`.
"""
from __future__ import annotations

import bisect
import time
from dataclasses import dataclass
from typing import Optional, Protocol

from src.execution.intents import OrderIntent
from src.pipeline.strategy_decision.config import load_decision_portfolio
from src.store import artifacts

STEP4_SOURCE_STAGES = ("portfolio_decision", "strategy_decision")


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


def _priority_for(symbol: str, release: str) -> Optional[int]:
    try:
        port = load_decision_portfolio(symbol)
        for x in port["strategies"]:
            if str(x.get("release")) == str(release):
                return x.get("priority")
    except Exception:  # noqa: BLE001 - priority is optional metadata, never block an order
        return None
    return None


def _intent_from_order(symbol: str, side_raw: str, order: dict, *, decision_ref: str,
                       release: str, strategy: str, priority: Optional[int],
                       source_stage: str) -> Optional[OrderIntent]:
    side = str(side_raw or "").upper()
    if side not in ("LONG", "SHORT"):
        return None
    try:
        order_type = str(order.get("order_type") or "market").lower()
        entry = float(order["entry"])
        limit_price = None
        if order_type == "limit":
            raw_lp = order.get("limit_price")
            limit_price = float(raw_lp) if raw_lp is not None else entry
        return OrderIntent(
            symbol=symbol, side=side,
            order_type=order_type,
            entry_ref=entry, stop_loss=float(order["stop_loss"]),
            take_profit=float(order["take_profit"]),
            risk_pct=float(order.get("risk_pct") or 0.5),
            decision_ref=decision_ref, release=str(release or ""), strategy=str(strategy or ""),
            priority=priority, source_stage=source_stage,
            limit_price=limit_price,
            pending_timeout_min=int(order.get("pending_timeout_min") or 0),
        )
    except (KeyError, TypeError, ValueError):
        return None


class _ArtifactSource:
    """Shared latest-artifact lookup + tiny TTL cache for replay/live polling."""

    stage = ""

    def __init__(self, cfg: Optional[dict] = None, cache_ttl: float = 0.5,
                 items_ttl: Optional[float] = None):
        self.cfg = cfg
        self.cache_ttl = float(cache_ttl)
        self.items_ttl = float(cache_ttl if items_ttl is None else items_ttl)
        self._cache: dict[str, tuple[float, Optional[DecisionView]]] = {}
        self._items: dict[str, tuple[float, list[dict]]] = {}
        self._keys: dict[str, list[tuple[int, str]]] = {}

    def _all_items(self, symbol: str) -> list[dict]:
        now = time.monotonic()
        c = self._items.get(symbol)
        if c is not None and now - c[0] < self.items_ttl:
            return c[1]
        items = artifacts.list_artifacts(self.stage, symbol, self.cfg)
        # Sort once per cache fill; replay calls latest(as_of) every bar -> bisect O(log n)
        # instead of max/filter O(n) per bar (69k bars x 69k artifacts = O(n^2)).
        items.sort(key=lambda d: (int(d.get("ts") or 0), str(d.get("created_at") or "")))
        self._items[symbol] = (now, items)
        self._keys[symbol] = [(int(d.get("ts") or 0), str(d.get("created_at") or "")) for d in items]
        return items

    def _latest_artifact(self, symbol: str, as_of: Optional[int] = None) -> Optional[dict]:
        items = self._all_items(symbol)
        if not items:
            return None
        if as_of is None:
            return items[-1]
        i = bisect.bisect_right(self._keys[symbol], (int(as_of), "\uffff")) - 1
        return items[i] if i >= 0 else None

    def latest(self, symbol: str, *, as_of: Optional[int] = None) -> Optional[DecisionView]:
        symbol = symbol.upper()
        now = time.monotonic()
        if as_of is None:
            cached = self._cache.get(symbol)
            if cached is not None and now - cached[0] < self.cache_ttl:
                return cached[1]
        payload = self._latest_artifact(symbol, as_of=as_of)
        view = self._to_view(symbol, payload) if payload else None
        if as_of is None:
            self._cache[symbol] = (now, view)
        return view

    def latest_selected(self, symbol: str, *, as_of: Optional[int] = None) -> Optional[DecisionView]:
        """Most recent decision with a valid ENTER intent (for sizing preflight UX)."""
        symbol = symbol.upper()
        items = self._all_items(symbol)
        if as_of is not None:
            i = bisect.bisect_right(self._keys[symbol], (int(as_of), "\uffff")) - 1
            if i < 0:
                return None
            items = items[:i + 1]
        for payload in reversed(items):
            view = self._to_view(symbol.upper(), payload)
            if view is not None and view.intent is not None:
                return view
        return None

    def _to_view(self, symbol: str, payload: dict) -> Optional[DecisionView]:
        raise NotImplementedError


class PortfolioDecisionSource(_ArtifactSource):
    """Read `portfolio_decision.selected` (multi-strategy, stateless strategy-decision output)."""

    stage = "portfolio_decision"

    def _to_view(self, symbol: str, payload: dict) -> Optional[DecisionView]:
        key = str(payload.get("key") or "")
        ts = int(payload.get("ts") or 0)
        selected = payload.get("selected")
        checks = tuple({"release": c.get("release"), "decision": c.get("decision") or {}}
                       for c in (payload.get("candidates") or []))
        if not selected:
            return DecisionView(symbol=symbol, ts=ts, action="hold", decision_ref=key,
                                 source_stage=self.stage,
                                 reason_codes=tuple(payload.get("reason_codes") or ()), checks=checks)
        side = selected.get("side")
        order = selected.get("order_intent") or {}
        release = str(selected.get("release") or "")
        pri = selected.get("priority")
        if pri is None:
            pri = _priority_for(symbol, release)
        intent = _intent_from_order(symbol, side, order, decision_ref=key, release=release,
                                    strategy=str(selected.get("strategy") or ""), priority=pri,
                                    source_stage=self.stage)
        action = "enter" if intent is not None else "hold"
        return DecisionView(symbol=symbol, ts=ts, action=action, decision_ref=key,
                            source_stage=self.stage, release=release,
                            strategy=str(selected.get("strategy") or ""), priority=pri, intent=intent,
                            reason_codes=tuple(selected.get("reason_codes") or ()), checks=checks)


class StrategyDecisionSource(_ArtifactSource):
    """Read single `strategy_decision` (enter iff action=enter with a valid order_intent)."""

    stage = "strategy_decision"

    def _to_view(self, symbol: str, payload: dict) -> Optional[DecisionView]:
        key = str(payload.get("key") or "")
        ts = int(payload.get("ts") or 0)
        dec = payload.get("decision") or {}
        action = str(dec.get("action") or "hold")
        release = str(payload.get("release") or "")
        pri = _priority_for(symbol, release)
        intent = None
        if action == "enter":
            order = dec.get("order_intent") or payload.get("order_intent") or {}
            intent = _intent_from_order(symbol, dec.get("side"), order, decision_ref=key,
                                        release=release, strategy=str(payload.get("strategy_id") or ""),
                                        priority=pri, source_stage=self.stage)
        return DecisionView(symbol=symbol, ts=ts, action=("enter" if intent is not None else "hold"),
                            decision_ref=key, source_stage=self.stage, release=release,
                            strategy=str(payload.get("strategy_id") or ""), priority=pri, intent=intent,
                            reason_codes=tuple(dec.get("reason_codes") or ()),
                            checks=({"release": release, "decision": dec},))


class AutoDecisionSource:
    """Read the freshest available Python decision across portfolio/single stages.

    Avoids stale legacy `portfolio_decision` artifacts shadowing newer
    `strategy_decision` outputs when a symbol moves from multi- to single-strategy
    binding (and vice versa).
    """

    def __init__(self, cfg: Optional[dict] = None, cache_ttl: float = 0.5,
                 items_ttl: Optional[float] = None):
        self._portfolio = PortfolioDecisionSource(cfg=cfg, cache_ttl=cache_ttl, items_ttl=items_ttl)
        self._strategy = StrategyDecisionSource(cfg=cfg, cache_ttl=cache_ttl, items_ttl=items_ttl)

    @staticmethod
    def _prefer_portfolio(symbol: str) -> bool:
        try:
            port = load_decision_portfolio(symbol)
            return len(port.get("strategies") or []) > 1
        except Exception:  # noqa: BLE001
            return True

    def _pick(self, symbol: str, p: Optional[DecisionView],
              s: Optional[DecisionView]) -> Optional[DecisionView]:
        if p is None:
            return s
        if s is None:
            return p
        if int(s.ts) > int(p.ts):
            return s
        if int(p.ts) > int(s.ts):
            return p
        return p if self._prefer_portfolio(symbol) else s

    def latest(self, symbol: str, *, as_of: Optional[int] = None) -> Optional[DecisionView]:
        sym = symbol.upper()
        return self._pick(
            sym,
            self._portfolio.latest(sym, as_of=as_of),
            self._strategy.latest(sym, as_of=as_of),
        )

    def latest_selected(self, symbol: str, *, as_of: Optional[int] = None) -> Optional[DecisionView]:
        sym = symbol.upper()
        return self._pick(
            sym,
            self._portfolio.latest_selected(sym, as_of=as_of),
            self._strategy.latest_selected(sym, as_of=as_of),
        )


def decision_source_for(symbol: str, cfg: Optional[dict] = None, *,
                        cache_ttl: float = 0.5, items_ttl: Optional[float] = None) -> DecisionSource:
    """Auto source: dynamically select the newest stage between portfolio and single strategy."""
    return AutoDecisionSource(cfg=cfg, cache_ttl=cache_ttl, items_ttl=items_ttl)
