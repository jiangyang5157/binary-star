"""Narrow Protocol contracts and shared signature helpers for `src.execution`.

Eliminates duplicated `_accepts_kwarg` helpers across execution modules and
replaces untyped runner/broker/loop delegation with explicit structural interfaces.
"""
from __future__ import annotations

import inspect
from typing import Any, Optional, Protocol

from src.execution.brokers import Broker, Position
from src.execution.intents import OrderIntent


def accepts_kwarg(fn: Any, name: str) -> bool:
    """Return True if callable ``fn`` accepts keyword argument ``name`` (or ``**kwargs``)."""
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    return name in sig.parameters or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )


class BinanceOrderHost(Protocol):
    """Minimal contract required by `src.execution.binance_orders`."""

    client: Any
    symbol: str
    exec_symbol: str
    _pending: Optional[dict[str, Any]]
    _tracked: Optional[dict[str, Any]]
    _cancel_remainder: bool
    _last_partial_order_id: Optional[str]

    def _fx_rate(self, *, strict: bool = False) -> float: ...
    def _to_exec_price(self, price: float, fx: float) -> float: ...
    def _exit_side(self, side: str) -> str: ...
    def _instrument_specs(self) -> tuple[int, int, float, float]: ...
    def _round_exit_price(self, value: Optional[float], exit_side: str) -> Optional[float]: ...
    def _fetch_net_qty(self) -> float: ...
    def _fetch_signed_net_qty(self) -> float: ...
    def resolve_submitted_order(self, symbol: str, client_order_id: str) -> tuple[str, Optional[dict]]: ...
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
    ) -> Optional[str]: ...


class OneShotRunnerHost(Protocol):
    """Minimal contract required by `src.execution.one_shot_manager`."""

    symbol: str
    mode: str
    ledger: Any
    broker: Broker
    exit_policy: Any
    executor_cfg: Any
    last_error: str
    _open: Optional[dict[str, Any]]

    def _protect_open(self, ref: str, intent: Optional[OrderIntent], event_ts: Optional[int] = None) -> None: ...
    def _bar_ts(self, bar: Any) -> Optional[int]: ...
    def _log(self, event: str, *, level: Optional[str] = None, **fields: Any) -> None: ...


class ReconcileRunnerHost(Protocol):
    """Minimal contract required by `src.execution.runner_reconcile`."""

    symbol: str
    mode: str
    bar_ms: int
    ledger: Any
    broker: Broker
    reconcile_result: Any
    _blocked_reason: str
    _open: Optional[dict[str, Any]]
    _pending: Optional[dict[str, Any]]

    def _infer_fill_ts(
        self, side: str, *, order_id: Optional[str] = None, since_ts: int = 0
    ) -> int: ...
    def _record_entry_failure(self, ref: str, *, reason: str) -> None: ...
    def _protect_open(self, ref: str, intent: Optional[OrderIntent], event_ts: Optional[int] = None) -> None: ...
    def _log(self, event: str, *, level: Optional[str] = None, **fields: Any) -> None: ...


class SnapshotRunnerView(Protocol):
    """Minimal read-only runner state exposed to `live_snapshot`."""

    broker: Broker
    reconcile_result: Any
    _blocked_reason: str
    _open: Optional[dict[str, Any]]
    _pending: Optional[dict[str, Any]]
    risk_pct_override: Optional[float]

    def status(self) -> dict: ...
    def risk_base_usdt(self) -> float: ...


class LiveLoopSnapshotHost(Protocol):
    """Minimal read-only contract required by `src.execution.live_snapshot`."""

    symbol: str
    run_id: str
    mode: str
    strategy_mode: str
    started_ts: int
    min_decision_ts: int
    last_cycle_ts: int
    last_cycle_at: int
    cycles: int
    last_equity: float
    last_equity_ts: int
    equity_error: str
    last_mark_price: float
    last_mark_ts: int
    last_error: str
    cap_usdt: Optional[float]
    ledger: Any
    runner: Any
    policy: Any
    _bar_ms: int
    _position_cache: Optional[Position]
    _last_decision: Optional[dict[str, Any]]

    def _open_risk(self) -> tuple[float, float, float]: ...
    def _build_lifecycle(self, st: dict) -> Optional[dict]: ...
    def _pending_order_snapshot(self, pending_ref: Any) -> Optional[dict]: ...
    def _last_closed_snapshot(self, all_closed: list, session_start: int) -> Optional[dict]: ...


class LiveLoopHandle(Protocol):
    """Minimal session handle stored in `src.execution.live_registry`."""

    _position_cache: Optional[Position]

    def status(self) -> dict: ...
    def stop(self) -> dict: ...
