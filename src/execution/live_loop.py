"""Live loop A (user-operated; one loop per symbol, multiple symbols per server).

Each decision interval: history/update → observation → strategy decision → selected →
ExecutionRunner. Real Binance Spot Margin (Cross) via BinanceMarginBroker; realtime
account equity is the risk base (no cap) or the optional cap; risk_pct default comes
from decision/override; no daily-loss halt; open position is never replaced/reversed;
pending entry can be superseded by a newer ENTER. All real orders require the user to
Start live explicitly.

Threading model:
- one worker thread per symbol; only that thread touches broker/runner/ledger;
- status() reads a cached snapshot and never calls Binance (HTTP-safe);
- LiveRegistry (start/stop) is guarded; one process only (flock on data/live.lock).
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional, cast

from src.execution.audit_params import cost_model
from src.execution.binance_broker import BinanceMarginBroker
from src.execution.brokers import Broker, Position
from src.execution.decision_sources import DecisionSource
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import load_exit_policy
from src.execution.executor import load_executor_config
from src.execution.ledger import ExecutionLedger
from src.execution.live_snapshot import build_cycle_trace
from src.execution.paper_broker import PaperBroker
from src.execution.symbol_lease import SymbolLeaseCoordinator
from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.store.history import interval_ms, load_klines
from src.store.paths import data_root_for
from src.utils.run_log import log_event, log_scope, new_id

_STAGE = "live"
_PROCESS_LOCK_FD: Optional[int] = None
_PROCESS_LOCK_PATH: Optional[str] = None


from src.execution.protocols import accepts_kwarg as _accepts_kwarg


from src.execution.live_registry import (
    _LIVE, _LOCK, _PAPER, _STARTING_LIVE, _STARTING_PAPER,
    _acquire_process_lock, _running_loop, _unresolved,
    arm_live, disarm_live, get_live, hydrate_paper_broker_from_ledger,
    live_armed, live_available, live_status, paper_live_root, paper_status,
    start_live, start_paper_live, stop_live, validate_cap_usdt, validate_risk_pct,
)

__all__ = [
    "LiveLoop", "MinTsDecisionSource", "latest_closed_grid_ts", "run_decision_cycle",
    "_LIVE", "_LOCK", "_PAPER", "_STARTING_LIVE", "_STARTING_PAPER",
    "_acquire_process_lock", "_running_loop", "_unresolved",
    "arm_live", "disarm_live", "get_live", "hydrate_paper_broker_from_ledger",
    "live_armed", "live_available", "live_status", "paper_live_root", "paper_status",
    "start_live", "start_paper_live", "stop_live", "validate_cap_usdt", "validate_risk_pct",
]


class MinTsDecisionSource:
    """Only expose decisions at/after live-session start (never execute stale pre-start artifacts)."""

    def __init__(self, source: DecisionSource, min_ts: int):
        self.source = source
        self.min_ts = int(min_ts)

    def latest(self, symbol: str, *, as_of: Optional[int] = None, now_ms: Optional[int] = None):
        if now_ms is not None and _accepts_kwarg(self.source.latest, "now_ms"):
            v = cast(Any, self.source).latest(symbol, as_of=as_of, now_ms=now_ms)
        else:
            v = self.source.latest(symbol, as_of=as_of)
        if v is None or int(v.ts) < self.min_ts:
            return None
        return v


def latest_closed_grid_ts(now_ms: int, cfg: dict) -> int:
    """Latest decision grid ts whose micro bar has closed (decision_ts = bar open_time).

    Aligns on grid close time ``(now_ms // grid_ms) * grid_ms`` minus ``micro_ms`` so
    multi-micro grids (e.g. ``1h_4h`` with ``grid_step=4``) land on the last micro bar of
    each macro candle (``03:00/07:00/...`` -> cutoff ``04:00/08:00/...``). For ``grid_step == 1``
    (``15m_1h``), this is identical to ``(now_ms // micro_ms - 1) * micro_ms``.
    """
    prof = _profile.active_profile(cfg)
    micro_ms = interval_ms(str(prof["micro"]))
    grid_ms = micro_ms * int(prof["grid_step"])
    aligned_close = (int(now_ms) // grid_ms) * grid_ms
    return int(aligned_close - micro_ms)


def next_unclosed_grid_ts(now_ms: int, cfg: dict) -> int:
    """Grid open_time of the currently forming micro bar (first bar closing strictly after now_ms).

    Using this as the default ``min_decision_ts`` prevents executing stale pre-start decisions
    while guaranteeing a restart during ``:45-:59`` still fires on the upcoming ``:00`` macro close.
    """
    prof = _profile.active_profile(cfg)
    grid_ms = interval_ms(str(prof["micro"])) * int(prof["grid_step"])
    return int(latest_closed_grid_ts(now_ms, cfg) + grid_ms)


def run_decision_cycle(symbol: str, cfg: dict, ts: int, run_id: Optional[str] = None) -> dict:
    """Retired legacy Python rules cycle (replaced by LLMLiveCycle)."""
    raise RuntimeError(
        "legacy Python decision cycle has been retired; use strategy_mode='llm'"
    )


class LiveLoop:
    def __init__(self, symbol: str, *, cfg: Optional[dict] = None, broker: Optional[Broker] = None,
                 cycle_fn: Optional[Callable[[str, dict, int], dict]] = None,
                 decision_source: Optional[DecisionSource] = None,
                 risk_pct_override: Optional[float] = None, cap_usdt: Optional[float] = None,
                 min_decision_ts: Optional[int] = None,
                 tick_seconds: Optional[float] = None,
                 active_tick_seconds: Optional[float] = None,
                 run_id: Optional[str] = None,
                 mode: str = "live", equity_usdt: Optional[float] = None,
                 ledger_root: Optional[Path] = None,
                 strategy_mode: str = "llm",
                 async_cycle: bool = False,
                 lease_coordinator: Optional[SymbolLeaseCoordinator] = None):
        self.symbol = symbol.upper()
        self.cfg = cfg or load_system_config()
        self.mode = "paper" if str(mode).lower() == "paper" else "live"
        self.strategy_mode = "llm" if str(strategy_mode).lower() == "llm" else "python"
        self.run_id = run_id or new_id("paper" if self.mode == "paper" else "live")
        from src.execution.exit_policies import load_heartbeat_config
        prof_id = _profile.profile_id_of(self.cfg)
        hb_cfg = load_heartbeat_config(profile_id=prof_id)
        idle_s = hb_cfg.idle_tick_seconds if tick_seconds is None else float(tick_seconds)
        active_s = hb_cfg.active_tick_seconds if active_tick_seconds is None else float(active_tick_seconds)
        self.tick_seconds = max(1.0, idle_s)
        self.active_tick_seconds = max(1.0, min(self.tick_seconds, active_s))
        self.cap_usdt = validate_cap_usdt(cap_usdt)
        risk_pct_override = validate_risk_pct(risk_pct_override)
        self.starting_equity = float(equity_usdt or 0.0)
        cost = cost_model(self.symbol)
        ex_cfg = load_executor_config(self.symbol)
        self.policy = load_exit_policy(
            sl_slippage_buffer=float(cost.get("sl_slippage_buffer") or 0.0),
            profile_id=prof_id,
        )
        if self.mode == "paper":
            self.broker = broker or PaperBroker(
                self.symbol, self.policy, taker_fee_rate=float(cost.get("taker_fee_rate") or 0.0),
                sl_slippage_buffer=float(cost.get("sl_slippage_buffer") or 0.0),
                precision_qty=ex_cfg.precision_qty, min_order_qty=ex_cfg.min_order_qty)
        else:
            self.broker = broker or BinanceMarginBroker(self._make_client(), self.symbol,
                                                         bar_ms=interval_ms(str(_profile.active_profile(self.cfg)["micro"])))
        if decision_source is not None:
            self._raw_source = decision_source
        elif self.strategy_mode == "llm":
            from src.pipeline.llm_strategy.live_decision import LLMDecisionSource
            self._raw_source = LLMDecisionSource(self.cfg, mode=self.mode)
        else:
            raise ValueError("legacy Python strategy mode has been retired; use strategy_mode='llm'")
        self.min_decision_ts = int(
            min_decision_ts if min_decision_ts is not None
            else next_unclosed_grid_ts(int(time.time() * 1000), self.cfg)
        )
        self.source = MinTsDecisionSource(self._raw_source, self.min_decision_ts)
        self.ledger = ExecutionLedger(self.symbol, root=(ledger_root or data_root_for(self.cfg)))
        prof = _profile.active_profile(self.cfg)
        self._bar_ms = interval_ms(str(prof["micro"]))
        self._macro_ms = interval_ms(str(prof["macro"]))
        self._profile_id = str(prof.get("id") or prof_id)
        self._lease = lease_coordinator if lease_coordinator is not None else SymbolLeaseCoordinator(
            self.symbol, self._profile_id, self._macro_ms, str(data_root_for(self.cfg)),
            enabled=(self.mode == "live" and broker is None),
        )
        self._lease_status: dict[str, Any] = self._lease.status_dict()
        hydrated_paper_ts = 0
        if self.mode == "paper":
            hydrated_paper_ts = hydrate_paper_broker_from_ledger(self.broker, self.ledger, self.symbol)
        self.runner = ExecutionRunner(
            self.symbol, decision_source=self.source, broker=self.broker, exit_policy=self.policy,
            ledger=self.ledger, mode=self.mode, balance_usdt=(self.starting_equity if self.mode == "paper" else 0.0), cap_usdt=self.cap_usdt,
            risk_pct_override=risk_pct_override, executor_cfg=ex_cfg, run_id=self.run_id, bar_ms=self._bar_ms,
            notify_lifecycle=(self.mode in ("live", "paper")),
            claim_lease_fn=(self._lease.claim_for_entry if self._lease.enabled else None),
            has_sibling_peers_fn=(self._lease.has_sibling_peers if self._lease.enabled else None),
            skip_initial_reconcile=self._lease.should_skip_initial_reconcile())
        self._stop = threading.Event()
        self._owns_default_cycle = (cycle_fn is None)
        if cycle_fn is not None:
            self.cycle_fn = cycle_fn
        elif self.strategy_mode == "llm":
            from src.pipeline.llm_strategy.live_decision import LLMLiveCycle
            cyc_kwargs: dict[str, Any] = {}
            if _accepts_kwarg(LLMLiveCycle, "mode"):
                cyc_kwargs["mode"] = self.mode
            if _accepts_kwarg(LLMLiveCycle, "last_execution_ts_fn"):
                cyc_kwargs["last_execution_ts_fn"] = self._last_execution_ts
            if _accepts_kwarg(LLMLiveCycle, "open_orders_fn"):
                cyc_kwargs["open_orders_fn"] = self._open_orders_count_cached
            if _accepts_kwarg(LLMLiveCycle, "on_stage"):
                cyc_kwargs["on_stage"] = self._set_cycle_stage
            if self._lease.enabled and _accepts_kwarg(LLMLiveCycle, "wait_peer_barrier_fn"):
                cyc_kwargs["wait_peer_barrier_fn"] = lambda s, c: self._lease.wait_barrier(
                    s, c, on_stage=self._set_cycle_stage, stop_event=self._stop
                )
            if self._lease.enabled and _accepts_kwarg(LLMLiveCycle, "publish_peer_barrier_fn"):
                cyc_kwargs["publish_peer_barrier_fn"] = self._lease.publish_barrier
            self.cycle_fn = LLMLiveCycle(
                has_open_position_fn=self._has_open_position_cached,
                risk_pct_fn=lambda: float(self.runner.risk_pct_override if self.runner.risk_pct_override is not None else 1.0),
                cap_usdt_fn=lambda: float(self.runner.risk_base_usdt() or self.cap_usdt or 0.0),
                **cyc_kwargs,
            )
        else:
            self.cycle_fn = run_decision_cycle
        self._last_paper_bar_ts = int(hydrated_paper_ts or 0)
        self._cycle_fail_ts: Optional[int] = None
        self._cycle_fail_count: int = 0
        self._cycle_next_retry_at: int = 0
        self._cycle_max_retries: int = 4
        self._async_cycle: bool = bool(async_cycle)
        self._cycle_lock = threading.Lock()
        self._cycle_thread: Optional[threading.Thread] = None
        self._cycle_in_flight_ts: Optional[int] = None
        self._cycle_stage: Optional[str] = None
        self._cycle_pending_result: Optional[dict] = None
        self._cycle_pending_trace: Optional[dict] = None
        self._thread: Optional[threading.Thread] = None
        self._state_lock = threading.RLock()
        self._snapshot: dict = {}
        self._position_cache: Optional[Position] = (
            self.broker.get_position(self.symbol) if self.mode == "paper" else None
        )
        self._last_decision: Optional[dict] = None
        self._last_cycle_trace: Optional[dict] = None
        self._last_gate_trace: Optional[dict] = None
        self._last_llm_trace: Optional[dict] = None
        self._last_notified_ref: Optional[str] = None
        self.started_ts = 0
        self.last_cycle_ts = 0
        self.last_cycle_at = 0
        self.last_equity = 0.0
        self.last_equity_ts = 0
        self._equity_fail_streak = 0
        self.last_mark_price = 0.0
        self.last_mark_ts = 0
        self.equity_error = ""
        self._equity_initialized = False
        self.last_error = ""
        self.cycles = 0
        self.last_audit_count = 0
        self._capture_snapshot()

    def _has_open_position_cached(self) -> bool:
        """Thread-safe open-position check for background async cycle_thread (zero cross-thread HTTP)."""
        with self._state_lock:
            return self._position_cache is not None or self.runner._open is not None

    def _open_orders_count_cached(self) -> int:
        with self._state_lock:
            return 1 if self.runner._pending is not None else 0

    def _last_execution_ts(self) -> Optional[int]:
        """Latest ledger fill/close timestamp (used to anchor post-order cooldown after SL/TP exit)."""
        from src.execution.timestamps import normalize_ts_ms
        try:
            latest = 0
            for e in self.ledger.events():
                if e.get("type") in ("filled", "closed"):
                    t = normalize_ts_ms(e.get("ts") or 0)
                    if t > latest:
                        latest = t
            return latest if latest > 0 else None
        except Exception:  # noqa: BLE001
            return None

    def _paper_equity_usdt(self) -> float:
        """Compound Paper Live equity from starting_equity + realized PnL of closed ledger trades."""
        base = float(self.starting_equity or 0.0)
        if base <= 0:
            return 0.0
        pnl = 0.0
        try:
            for tr in self.ledger.closed_trades():
                sub = tr.get("submitted") or {}
                fl = tr.get("filled") or {}
                cl = tr.get("closed") or {}
                entry = float(fl.get("price") or 0.0)
                exit_px = float(cl.get("price") or 0.0)
                qty = float(cl.get("qty") or fl.get("qty") or 0.0)
                fee = float(cl.get("fee") or 0.0)
                side = str(sub.get("side") or "LONG").upper()
                if entry > 0 and exit_px > 0 and qty > 0:
                    gross = (exit_px - entry) * qty if side == "LONG" else (entry - exit_px) * qty
                    pnl += (gross - fee)
        except Exception:  # noqa: BLE001
            pass
        return max(0.0, base + pnl)

    def _make_client(self):
        from src.infrastructure.binance.margin_client import BinanceMarginClient
        return BinanceMarginClient()

    # ── lifecycle snapshot (delegated to src.execution.live_snapshot) ──
    def _build_lifecycle(self, st: dict) -> Optional[dict]:
        from src.execution.live_snapshot import build_lifecycle

        return build_lifecycle(self, st)

    def _open_risk(self) -> tuple:
        from src.execution.live_snapshot import build_open_risk

        return build_open_risk(self)

    def _pending_order_snapshot(self, pending_ref) -> Optional[dict]:
        from src.execution.live_snapshot import build_pending_order_snapshot

        return build_pending_order_snapshot(self, pending_ref)

    def _last_closed_snapshot(self, all_closed: list, session_start: int) -> Optional[dict]:
        from src.execution.live_snapshot import build_last_closed_snapshot

        return build_last_closed_snapshot(self, all_closed, session_start)

    def _capture_snapshot(self) -> None:
        """Called by the loop thread (or before start); never performs network I/O."""
        from src.execution.live_snapshot import capture_live_snapshot

        snap = capture_live_snapshot(self)
        with self._state_lock:
            self._snapshot = snap

    def _remember_cycle_trace(self, trace: Optional[dict]) -> None:
        """Keep the latest cycle result plus the last evaluated gate/LLM."""
        if not isinstance(trace, dict):
            return
        self._last_cycle_trace = dict(trace)
        gate = trace.get("gate")
        if isinstance(gate, dict):
            self._last_gate_trace = dict(gate)
        llm = trace.get("llm")
        if isinstance(llm, dict):
            self._last_llm_trace = dict(llm)

    def _next_wait_seconds(self) -> float:
        """Adaptive heartbeat: faster cadence while a pending entry or open position is active."""
        try:
            st = self.runner.status() or {}
        except Exception:  # noqa: BLE001
            st = {}
        is_active = bool(st.get("open") or st.get("pending") or self._position_cache is not None)
        return self.active_tick_seconds if is_active else self.tick_seconds

    # ── status (HTTP-safe; no Binance calls) ─────────────────────
    def status(self) -> dict:
        with self._state_lock:
            snap = dict(self._snapshot) if self._snapshot else {"symbol": self.symbol, "run_id": self.run_id}
        alive = self._thread is not None and self._thread.is_alive()
        snap["running"] = bool(alive and not self._stop.is_set())
        snap["stopping"] = bool(alive and self._stop.is_set())
        snap["tick_seconds"] = self.tick_seconds
        snap["active_tick_seconds"] = self.active_tick_seconds
        snap["current_tick_seconds"] = self._next_wait_seconds()
        pt = snap.get("pipeline_trace")
        if isinstance(pt, dict):
            with self._cycle_lock:
                in_flight = self._cycle_in_flight_ts is not None
                stage = self._cycle_stage if in_flight else None
            pt = dict(pt)
            pt["in_flight"] = in_flight
            pt["active_stage"] = stage
            snap["pipeline_trace"] = pt
        return snap

    # ── tick / loop ──────────────────────────────────────────────
    def _refresh_equity(self, reason: str, now: int) -> None:
        """Fetch Binance cross equity. Called at Start and at each decision cycle only.

        With cap set it is display-only; with cap blank it is the risk base and must be
        refreshed before any new entry. Failure never stops the loop or skips exit polling.
        """
        if self.mode == "paper":
            eq = self._paper_equity_usdt()
            self.last_equity_ts = int(now)
            self.last_equity = eq
            self.runner.balance_usdt = eq
            self.equity_error = "" if eq > 0 else "paper_equity_unavailable"
            self._equity_initialized = True
            log_event("risk", "paper_equity", symbol=self.symbol, run_id=self.run_id,
                      equity=round(eq, 4), refresh=reason)
            return
        eq = 0.0
        eq_exc = ""
        try:
            if hasattr(self.broker, "account_equity_usdt"):
                eq = float(self.broker.account_equity_usdt() or 0.0)
        except Exception as exc:  # noqa: BLE001
            eq = 0.0
            eq_exc = str(exc)[:200]
        self.last_equity_ts = int(now)
        if eq > 0:
            self._equity_fail_streak = 0
            self.last_equity = eq
            self.runner.balance_usdt = eq
            self.equity_error = ""
            log_event("risk", "account_equity", symbol=self.symbol, run_id=self.run_id,
                      equity=round(eq, 4), source="binance_cross", refresh=reason)
        else:
            self._equity_fail_streak += 1
            self.equity_error = "equity_unavailable" + (": " + eq_exc if eq_exc else "")
            self.last_error = self.equity_error
            # Preserve last known positive equity across brief transient glitches (<3 failures)
            # instead of immediately wiping to 0.0; startup or 3+ consecutive failures fail closed.
            if (not self._equity_initialized) or self.last_equity <= 0 or self._equity_fail_streak >= 3:
                self.last_equity = 0.0
                self.runner.balance_usdt = 0.0
            log_event("risk", "equity_error", level="warn", symbol=self.symbol, run_id=self.run_id,
                      refresh=reason, fail_streak=self._equity_fail_streak,
                      preserved_equity=round(self.last_equity, 4),
                      error=("realtime equity fetch failed: " + eq_exc if eq_exc else "realtime equity unavailable/zero; new entries blocked") + ("" if self.cap_usdt is None else " (cap set: risk base = cap)"))
        self._equity_initialized = True

    def _notify_order_intent(self, v) -> None:
        """Email on an actionable Live or Paper Live ENTER intent only (never busy/blocked/infeasible)."""
        try:
            if self.mode not in ("live", "paper"):
                return
            if v is None or getattr(v, "action", None) != "enter" or getattr(v, "intent", None) is None:
                return
            dec_ref = str(getattr(v, "decision_ref", "") or "")
            if dec_ref and getattr(self, "_last_notified_ref", None) == dec_ref:
                return
            runner_st = self.runner.status() or {}
            if runner_st.get("open") or runner_st.get("blocked"):
                return
            from src.notifications.order_email import notify_order_intent
            sizing = None
            try:
                sizing = self.runner.sizing(v.intent)
            except Exception:  # noqa: BLE001 - sizing is supplementary; still alert the intent
                sizing = None
            if sizing is not None and not getattr(sizing, "ok", False):
                return
            current_price = float(self.last_mark_price) if float(self.last_mark_price or 0.0) > 0 else None
            policy = getattr(self, "policy", None)
            one_shot_cfg = getattr(policy, "one_shot_cfg", None)
            cfg = getattr(self, "cfg", None)
            notify_order_intent(symbol=self.symbol, mode=self.mode, view=v, sizing=sizing,
                                runner_status=runner_st, current_price=current_price,
                                one_shot_cfg=one_shot_cfg, cfg=cfg)
            if dec_ref:
                self._last_notified_ref = dec_ref
        except Exception as exc:  # noqa: BLE001 - email must never break trading
            log_event("email", "order_intent_notify_error", level="warn",
                      symbol=self.symbol, run_id=self.run_id, error=str(exc)[:300])

    def _cycle_backoff_allows(self, ts: int, now: int) -> bool:
        """Bounded retry + exponential backoff on repeated cycle_fn failures for the same bar."""
        if self._cycle_fail_ts != ts:
            self._cycle_fail_ts = None
            self._cycle_fail_count = 0
            self._cycle_next_retry_at = 0
            return True
        if self._cycle_fail_count >= self._cycle_max_retries:
            return False
        return now >= self._cycle_next_retry_at

    def _record_cycle_success(self) -> None:
        self._cycle_fail_ts = None
        self._cycle_fail_count = 0
        self._cycle_next_retry_at = 0

    def _record_cycle_failure(self, ts: int, now: int, mode: str) -> None:
        if self._cycle_fail_ts != ts:
            self._cycle_fail_ts = ts
            self._cycle_fail_count = 0
        self._cycle_fail_count += 1
        backoff_ms = min(300_000, int(self.tick_seconds * 1000 * (2 ** self._cycle_fail_count)))
        self._cycle_next_retry_at = now + backoff_ms
        if self._cycle_fail_count >= self._cycle_max_retries:
            self.last_cycle_ts = ts
            log_event(_STAGE, "decision_cycle_retries_exhausted", level="warn", symbol=self.symbol,
                      run_id=self.run_id, decision_ts=ts, retries=self._cycle_fail_count, mode=mode)

    def _replay_unseen_paper_bars(self, bars: list, ts: int) -> Optional[dict]:
        """Replay unseen closed micro bars in chronological order up to ts; returns last fed bar."""
        closed = [b for b in bars if int(b.get("open_time") or 0) <= ts]
        if not closed:
            return None
        closed.sort(key=lambda b: int(b.get("open_time") or 0))
        if self._last_paper_bar_ts <= 0:
            to_feed = [closed[-1]]
        else:
            to_feed = [b for b in closed if int(b.get("open_time") or 0) > self._last_paper_bar_ts]
        last_fed = None
        for b in to_feed:
            self.runner.on_bar(b)
            self._last_paper_bar_ts = int(b.get("open_time") or 0)
            last_fed = b
        return last_fed or closed[-1]

    def _load_recent_paper_klines(self, micro_tf: str, ts: int) -> list:
        """Load recent micro klines with bounded start_ms for O(1) tail-seek on Paper Live ticks."""
        if _accepts_kwarg(load_klines, "start_ms"):
            if self._last_paper_bar_ts > 0:
                start_ms = int(self._last_paper_bar_ts)
            else:
                lookback_ms = max(3 * 86_400_000, 4 * self._bar_ms)
                start_ms = max(0, int(ts) - lookback_ms)
            rows = load_klines(self.symbol, micro_tf, self.cfg, start_ms=start_ms)
            if rows or self._last_paper_bar_ts > 0:
                return rows
            return load_klines(self.symbol, micro_tf, self.cfg)
        return load_klines(self.symbol, micro_tf, self.cfg)

    def _paper_tick(self, now: int) -> None:
        """Paper-live tick: refresh history, replay all unseen closed bars (so exits resolve
        before LLMLiveCycle checks has_open_position_fn), run decision cycle, and submit entries."""
        self.last_error = ""
        self.runner.last_error = ""
        try:
            prof = _profile.active_profile(self.cfg)
            micro_tf = str(prof["micro"])
            ts = latest_closed_grid_ts(now, self.cfg)
            cycle_due = ts >= self.min_decision_ts and ts != self.last_cycle_ts
            if (not self._equity_initialized) or cycle_due:
                self._refresh_equity("start" if not self._equity_initialized else "cycle", now)
            # P1-9: Refresh history and replay all unseen closed bars BEFORE cycle_fn so
            # TP/SL exits on the just-closed bar clear has_open_position_fn() before Light Gate/LLM.
            if self._owns_default_cycle and cycle_due and self._cycle_backoff_allows(ts, now):
                try:
                    from src.store.history import ensure_history
                    ensure_history(self.symbol, self.cfg, start_ms=now - 3 * 86_400_000,
                                   end_ms=now, log=True, run_id=self.run_id)
                except Exception as exc:  # noqa: BLE001 - cycle_fn will also log/retry
                    log_event(_STAGE, "paper_history_refresh_warn", level="warn",
                              symbol=self.symbol, run_id=self.run_id, decision_ts=ts,
                              error=str(exc)[:200], mode="paper")
            # Replay up to the latest closed micro bar (not only macro grid_ts) so multi-micro
            # profiles like 1h_4h still evaluate SL/TP/One-Shot on every closed 1h bar.
            last_closed_micro_ts = max(ts, (int(now) // self._bar_ms - 1) * self._bar_ms)
            bars = self._load_recent_paper_klines(micro_tf, last_closed_micro_ts)
            self._replay_unseen_paper_bars(bars, last_closed_micro_ts)

            cycle_ran = False
            if cycle_due and self._cycle_backoff_allows(ts, now):
                self.last_cycle_at = now
                cycle_started_ms = int(time.time() * 1000)
                with self._cycle_lock:
                    self._cycle_in_flight_ts = int(ts)
                    self._cycle_stage = "feed"
                try:
                    with log_scope(run_id=self.run_id, symbol=self.symbol):
                        cyc_res = self.cycle_fn(self.symbol, self.cfg, ts)
                    self._remember_cycle_trace(build_cycle_trace(
                        cyc_res, ts=ts, started_at_ms=cycle_started_ms,
                        finished_at_ms=int(time.time() * 1000),
                    ))
                    if isinstance(cyc_res, dict) and cyc_res.get("retryable"):
                        self._record_cycle_failure(ts, now, "paper")
                        self.last_error = "cycle_retryable: " + str(cyc_res.get("error") or cyc_res.get("skipped") or "")[:200]
                        log_event(_STAGE, "decision_cycle_retryable", level="warn", symbol=self.symbol,
                                  run_id=self.run_id, decision_ts=ts, retries=self._cycle_fail_count,
                                  reason=cyc_res.get("skipped"), mode="paper")
                    else:
                        self._record_cycle_success()
                        self.last_cycle_ts = ts
                        self.cycles += 1
                        cycle_ran = True
                        self._sync_counterfactual_audit()
                        v = self.source.latest(self.symbol, as_of=now)
                        if v is not None:
                            self._last_decision = {"ts": int(v.ts), "action": v.action,
                                                   "decision_ref": v.decision_ref, "release": v.release,
                                                   "side": (v.intent.side if v.intent is not None else None),
                                                   "reason_codes": list(v.reason_codes or ()),
                                                   "checks": list(v.checks or ()),
                                                   "rationale": str(getattr(v, "rationale", "") or ""),
                                                   "risk_pct": (v.intent.risk_pct if v.intent is not None else None)}
                            self._notify_order_intent(v)
                        log_event(_STAGE, "decision_cycle_done", symbol=self.symbol, run_id=self.run_id,
                                  decision_ts=ts, cycles=self.cycles, equity=round(self.last_equity, 4),
                                  mode="paper")
                except Exception as exc:  # noqa: BLE001
                    trace = build_cycle_trace(
                        None, ts=ts, started_at_ms=cycle_started_ms,
                        finished_at_ms=int(time.time() * 1000),
                    )
                    trace["state"] = "error"
                    trace["error"] = str(exc)[:300]
                    self._remember_cycle_trace(trace)
                    self._record_cycle_failure(ts, now, "paper")
                    self.last_error = "cycle: " + str(exc)[:300]
                    log_event(_STAGE, "decision_cycle_error", level="error", symbol=self.symbol,
                              run_id=self.run_id, decision_ts=ts, error=str(exc)[:300],
                              retries=self._cycle_fail_count, mode="paper")
                finally:
                    with self._cycle_lock:
                        self._cycle_in_flight_ts = None
                        self._cycle_stage = None
            # Reload after cycle_fn: it may have fetched missing bars or written a new decision.
            if cycle_ran:
                bars_after = self._load_recent_paper_klines(micro_tf, ts)
                prev_bar_ts = self._last_paper_bar_ts
                last_bar_after = self._replay_unseen_paper_bars(bars_after, ts)
                # If the bar at ts was already fed to broker.on_bar() before cycle_fn, trigger
                # _maybe_enter() directly so the new decision enters without double-advancing PaperBroker.
                if last_bar_after is not None and self._last_paper_bar_ts == prev_bar_ts:
                    self.runner._maybe_enter(last_bar_after)
            # Compound paper equity & run actual audit when a paper trade closes
            closed_n = len(self.ledger.closed_trades())
            if closed_n != self.last_audit_count:
                self.last_equity = self._paper_equity_usdt()
                self.runner.balance_usdt = self.last_equity
                try:
                    from src.stages.execution_outcome_audit import audit_symbol as audit_actual
                    counts = audit_actual(self.symbol, self.cfg, write=True, run_id=self.run_id,
                                          ledger_root=self.ledger.root)
                    if int((counts or {}).get("failed") or 0) == 0:
                        self.last_audit_count = closed_n
                except Exception as exc:  # noqa: BLE001
                    log_event(_STAGE, "actual_audit_error", level="error", symbol=self.symbol,
                              run_id=self.run_id, error=str(exc)[:300], mode="paper")
            self.last_mark_ts = now
            with self._state_lock:
                self._position_cache = self.broker.get_position(self.symbol)
            mark_fn = getattr(self.broker, "mark_price", None)
            if mark_fn is not None and (self._position_cache is not None or self.runner.status().get("pending")):
                px = float(mark_fn() or 0.0)
                if px > 0:
                    self.last_mark_price = px
            else:
                self.last_mark_price = 0.0
            self._capture_snapshot()
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)[:300]
            log_event(_STAGE, "error", level="error", symbol=self.symbol, run_id=self.run_id,
                      error=str(exc)[:300], mode="paper")
            self._capture_snapshot()

    def _latest_decision(self, now: int):
        if self.mode == "live" and _accepts_kwarg(self.source.latest, "now_ms"):
            return self.source.latest(self.symbol, as_of=now, now_ms=now)
        return self.source.latest(self.symbol, as_of=now)

    def _apply_completed_async_cycle(self, now: int) -> bool:
        """Apply a finished background cycle_fn result on the main loop thread."""
        with self._cycle_lock:
            res = self._cycle_pending_result
            self._cycle_pending_result = None
            trace = getattr(self, "_cycle_pending_trace", None)
            self._cycle_pending_trace = None
        if not res:
            return False
        ts = int(res["ts"])
        self._remember_cycle_trace(trace)
        if res.get("ok"):
            self._record_cycle_success()
            self.last_cycle_ts = ts
            self.cycles += 1
            # Leave self._last_decision update to tick() right after _refresh_equity
            # so _notify_order_intent() fires with fresh equity instead of being skipped.
            log_event(_STAGE, "decision_cycle_done", symbol=self.symbol, run_id=self.run_id,
                      decision_ts=ts, cycles=self.cycles, equity=round(self.last_equity, 4),
                      async_cycle=True)
            return True
        self._record_cycle_failure(ts, now, "live")
        err = str(res.get("error") or "unknown")[:300]
        self.last_error = "cycle: " + err
        log_event(_STAGE, "decision_cycle_error", level="error", symbol=self.symbol,
                  run_id=self.run_id, decision_ts=ts, error=err,
                  retries=self._cycle_fail_count, async_cycle=True)
        return False

    def _sync_counterfactual_audit(self) -> None:
        """Fail-open refresh of counterfactual `llm_outcome_audit` (called once per macro cycle)."""
        try:
            from src.stages.llm_outcome_audit import audit_symbol as audit_llm_symbol
            audit_llm_symbol(self.symbol, self.cfg, write=True, log=False, run_id=self.run_id)
        except Exception as exc:  # noqa: BLE001 - counterfactual audit must never disrupt trading
            log_event(_STAGE, "llm_audit_sync_error", level="warn", symbol=self.symbol,
                      run_id=self.run_id, error=str(exc)[:200])

    def _set_cycle_stage(self, stage: Optional[str]) -> None:
        with self._cycle_lock:
            self._cycle_stage = str(stage) if stage else None

    def _spawn_async_cycle(self, ts: int, now: int) -> bool:
        """Run slow cycle_fn (TimesFM + LLM) in a single-slot daemon thread so 15s fill/OCO/one-shot never blocks."""
        with self._cycle_lock:
            if self._cycle_thread is not None and self._cycle_thread.is_alive():
                return False
            self._cycle_in_flight_ts = int(ts)
            self._cycle_stage = "feed"
            self.last_cycle_at = now

            def _worker() -> None:
                cycle_started_ms = int(time.time() * 1000)
                try:
                    with log_scope(run_id=self.run_id, symbol=self.symbol):
                        cyc_res = self.cycle_fn(self.symbol, self.cfg, ts)
                    trace = build_cycle_trace(
                        cyc_res, ts=ts, started_at_ms=cycle_started_ms,
                        finished_at_ms=int(time.time() * 1000),
                    )
                    if isinstance(cyc_res, dict) and cyc_res.get("retryable"):
                        out = {"ok": False, "ts": int(ts),
                               "error": str(cyc_res.get("error") or cyc_res.get("skipped") or "retryable")[:300]}
                    else:
                        out = {"ok": True, "ts": int(ts)}
                except Exception as exc:  # noqa: BLE001
                    out = {"ok": False, "ts": int(ts), "error": str(exc)[:300]}
                    trace = build_cycle_trace(
                        None, ts=ts, started_at_ms=cycle_started_ms,
                        finished_at_ms=int(time.time() * 1000),
                    )
                    trace["state"] = "error"
                    trace["error"] = str(exc)[:300]
                with self._cycle_lock:
                    self._cycle_pending_result = out
                    self._cycle_pending_trace = trace
                    self._cycle_in_flight_ts = None
                    self._cycle_stage = None
                if out.get("ok"):
                    self._sync_counterfactual_audit()

            t = threading.Thread(target=_worker, name=f"cycle-{self.symbol}", daemon=True)
            self._cycle_thread = t
            t.start()
            return True

    def tick(self, now_ms: Optional[int] = None) -> None:
        now = int(now_ms if now_ms is not None else time.time() * 1000)
        if self.mode == "paper":
            self._paper_tick(now)
            return
        self.last_error = ""
        self.runner.last_error = ""
        lease_blocked = False
        try:
            can_trade, lease_reason = self._lease.before_tick(self.broker, self.runner)
            self._lease_status = self._lease.status_dict()
            if not can_trade:
                lease_blocked = True
                if not self._equity_initialized:
                    self._refresh_equity("start", now)
                if lease_reason and lease_reason.startswith("unclean_peer_exit:"):
                    self.last_error = lease_reason
                return
            async_completed = self._apply_completed_async_cycle(now)
            ts = latest_closed_grid_ts(now, self.cfg)
            cycle_due = ts >= self.min_decision_ts and ts != self.last_cycle_ts
            with self._cycle_lock:
                cycle_in_flight = self._cycle_thread is not None and self._cycle_thread.is_alive()
            cycle_runnable = cycle_due and (not cycle_in_flight) and self._cycle_backoff_allows(ts, now)
            # Equity refresh is intentionally NOT per-tick: Start + when a decision cycle actually launches
            # (or after an async cycle completes so cap-blank sizing sees fresh equity before entry).
            if (not self._equity_initialized) or cycle_runnable or async_completed:
                self._refresh_equity("start" if not self._equity_initialized else "cycle", now)
            # Notify actionable new decision BEFORE runner.on_bar consumes an immediate MARKET entry
            # (and AFTER _refresh_equity so cap-blank sizing & email see fresh equity).
            v_pre = self._latest_decision(now)
            if v_pre is not None and (self._last_decision or {}).get("decision_ref") != v_pre.decision_ref:
                self._last_decision = {"ts": int(v_pre.ts), "action": v_pre.action,
                                       "decision_ref": v_pre.decision_ref, "release": v_pre.release,
                                       "side": (v_pre.intent.side if v_pre.intent is not None else None),
                                       "reason_codes": list(v_pre.reason_codes or ()),
                                       "checks": list(v_pre.checks or ()),
                                       "rationale": str(getattr(v_pre, "rationale", "") or ""),
                                       "risk_pct": (v_pre.intent.risk_pct if v_pre.intent is not None else None)}
                self._notify_order_intent(v_pre)
            bar = {"open_time": now, "open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0}
            self.runner.on_bar(bar)  # poll fills/exits + manage existing owner; API errors propagate to outer catch (no false flat)
            if cycle_due and self._cycle_backoff_allows(ts, now):
                if self._async_cycle:
                    self._spawn_async_cycle(ts, now)
                else:
                    self.last_cycle_at = now
                    cycle_started_ms = int(time.time() * 1000)
                    with self._cycle_lock:
                        self._cycle_in_flight_ts = int(ts)
                        self._cycle_stage = "feed"
                    try:
                        with log_scope(run_id=self.run_id, symbol=self.symbol):
                            cyc_res = self.cycle_fn(self.symbol, self.cfg, ts)
                        self._remember_cycle_trace(build_cycle_trace(
                            cyc_res, ts=ts, started_at_ms=cycle_started_ms,
                            finished_at_ms=int(time.time() * 1000),
                        ))
                        if isinstance(cyc_res, dict) and cyc_res.get("retryable"):
                            self._record_cycle_failure(ts, now, "live")
                            self.last_error = "cycle_retryable: " + str(cyc_res.get("error") or cyc_res.get("skipped") or "")[:200]
                            log_event(_STAGE, "decision_cycle_retryable", level="warn", symbol=self.symbol,
                                      run_id=self.run_id, decision_ts=ts, retries=self._cycle_fail_count,
                                      reason=cyc_res.get("skipped"))
                        else:
                            self._record_cycle_success()
                            self.last_cycle_ts = ts
                            self.cycles += 1
                            self._sync_counterfactual_audit()
                            v = self._latest_decision(now)
                            if v is not None:
                                self._last_decision = {"ts": int(v.ts), "action": v.action,
                                                       "decision_ref": v.decision_ref, "release": v.release,
                                                       "side": (v.intent.side if v.intent is not None else None),
                                                       "reason_codes": list(v.reason_codes or ()),
                                                       "checks": list(v.checks or ()),
                                                       "rationale": str(getattr(v, "rationale", "") or ""),
                                                       "risk_pct": (v.intent.risk_pct if v.intent is not None else None)}
                                self._notify_order_intent(v)
                            log_event(_STAGE, "decision_cycle_done", symbol=self.symbol, run_id=self.run_id,
                                      decision_ts=ts, cycles=self.cycles, equity=round(self.last_equity, 4))
                    except Exception as exc:  # noqa: BLE001
                        trace = build_cycle_trace(
                            None, ts=ts, started_at_ms=cycle_started_ms,
                            finished_at_ms=int(time.time() * 1000),
                        )
                        trace["state"] = "error"
                        trace["error"] = str(exc)[:300]
                        self._remember_cycle_trace(trace)
                        self._record_cycle_failure(ts, now, "live")
                        self.last_error = "cycle: " + str(exc)[:300]
                        log_event(_STAGE, "decision_cycle_error", level="error", symbol=self.symbol,
                                  run_id=self.run_id, decision_ts=ts, error=str(exc)[:300],
                                  retries=self._cycle_fail_count)
                    finally:
                        with self._cycle_lock:
                            self._cycle_in_flight_ts = None
                            self._cycle_stage = None
                    self.runner.on_bar(bar)
            # actual audit for newly closed fills (also on non-cycle ticks)
            closed = len(self.ledger.closed_trades())
            if closed != self.last_audit_count:
                try:
                    from src.stages.execution_outcome_audit import audit_symbol as audit_actual
                    counts = audit_actual(self.symbol, self.cfg, write=True, run_id=self.run_id)
                    if int((counts or {}).get("failed") or 0) == 0:
                        self.last_audit_count = closed
                except Exception as exc:  # noqa: BLE001
                    log_event(_STAGE, "actual_audit_error", level="error", symbol=self.symbol,
                              run_id=self.run_id, error=str(exc)[:300])
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)[:300]
            log_event(_STAGE, "error", level="error", symbol=self.symbol, run_id=self.run_id,
                      error=str(exc)[:300])
        finally:
            if lease_blocked:
                with self._state_lock:
                    self._position_cache = None
                self.last_mark_price = 0.0
                self.last_mark_ts = 0
            else:
                try:
                    pos_now = self.broker.get_position(self.symbol)
                    with self._state_lock:
                        self._position_cache = pos_now
                except Exception:  # noqa: BLE001
                    pass
                st_now = self.runner.status() or {}
                has_active = bool(self._position_cache is not None or st_now.get("pending") or st_now.get("open"))
                self._lease.after_tick(has_active)
                self._lease_status = self._lease.status_dict()
                # Mark price is only needed while a position is open (optional price lane).
                # Flat ticks make no extra ticker call; while open, one ticker call per tick.
                if self._position_cache is not None or st_now.get("pending"):
                    try:
                        mark_fn = getattr(self.broker, "mark_price", None)
                        if mark_fn is not None:
                            px = float(mark_fn() or 0.0)
                            if px > 0:
                                self.last_mark_price = px
                                self.last_mark_ts = int(time.time() * 1000)
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    self.last_mark_price = 0.0
                    self.last_mark_ts = 0
            self._capture_snapshot()

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                self.tick()
                self._stop.wait(self._next_wait_seconds())
        finally:
            # P1-6: Always cancel unfilled pending entries on thread exit when stopping so a
            # slow LLM tick exceeding stop()'s join timeout never leaves resting orders live.
            if self._stop.is_set():
                try:
                    if (self.runner.status() or {}).get("pending"):
                        self.runner.cancel_pending_for_stop()
                except Exception as exc:  # noqa: BLE001
                    log_event(_STAGE, "stop_pending_cancel_error", level="warn", symbol=self.symbol,
                              run_id=self.run_id, error=str(exc)[:200])
                if self._lease_status.get("status") not in ("held_by_other", "unclean_other"):
                    try:
                        pos_now = self.broker.get_position(self.symbol)
                        with self._state_lock:
                            self._position_cache = pos_now
                    except Exception:  # noqa: BLE001
                        pass
                    st_stop = self.runner.status() or {}
                    if self._position_cache is None and not st_stop.get("pending") and not st_stop.get("open"):
                        self._lease.after_tick(False)
                        self._lease_status = self._lease.status_dict()
            self._capture_snapshot()

    def start(self) -> dict:
        if self._thread is not None and self._thread.is_alive():
            return self.status()
        self.started_ts = int(time.time() * 1000)
        self._equity_initialized = False
        self._stop.clear()
        log_event(_STAGE, "session_start", symbol=self.symbol, run_id=self.run_id,
                  mode=self.mode, cap_usdt=self.cap_usdt, risk_pct_override=self.runner.risk_pct_override,
                  min_decision_ts=self.min_decision_ts, broker=type(self.broker).__name__,
                  equity_usdt=(self.starting_equity if self.mode == "paper" else None))
        # Initial synchronous tick: fetch equity + snapshot before Start returns (no decision due min_ts).
        self.tick()
        self._thread = threading.Thread(target=self._run, name=f"{self.mode}-{self.symbol}", daemon=True)
        self._thread.start()
        return self.status()

    def stop(self) -> dict:
        t = self._thread
        if t is None and not self._stop.is_set() and not (self.runner.status() or {}).get("pending"):
            return self.status()
        self._stop.set()
        if t is not None:
            t.join(timeout=self.tick_seconds + 5)
        alive = t is not None and t.is_alive()
        if not alive:
            self._thread = None
            # Wait briefly for any in-flight background LLM/TimesFM thread to wind down.
            with self._cycle_lock:
                ct = self._cycle_thread
            if ct is not None and ct.is_alive():
                ct.join(timeout=5.0)
            # The loop is quiescent. A still-unfilled pending entry must not be left
            # resting on the exchange after Stop (it could fill with no loop/OCO).
            try:
                if (self.runner.status() or {}).get("pending"):
                    self.runner.cancel_pending_for_stop()
            except Exception as exc:  # noqa: BLE001 - retain pending + stopped state for UI
                log_event(_STAGE, "stop_pending_cancel_error", level="warn", symbol=self.symbol,
                          run_id=self.run_id, error=str(exc)[:200])
            # Re-check exchange position once before closing broker HTTP session (captures snapshot).
            try:
                pos_now = self.broker.get_position(self.symbol)
                with self._state_lock:
                    self._position_cache = pos_now
            except Exception:  # noqa: BLE001
                pass
            self._capture_snapshot()
            close_fn = getattr(self.broker, "close", None)
            has_pending = bool((self.runner.status() or {}).get("pending") or getattr(self.runner, "_pending", None))
            if callable(close_fn) and self._position_cache is None and not has_pending:
                try:
                    close_fn()
                except Exception:  # noqa: BLE001
                    pass
        else:
            self._capture_snapshot()
        log_event(_STAGE, "stop", symbol=self.symbol, run_id=self.run_id, cycles=self.cycles,
                  owner=(self.runner.status() or {}).get("open"), thread_alive=alive)
        return self.status()

    def try_stop(self) -> None:
        """Internal helper for tests: synchronous stop without waiting tick_seconds."""
        self._stop.set()
        t = self._thread
        if t is not None:
            t.join(timeout=5)
        if t is not None and not t.is_alive():
            self._thread = None
        self._capture_snapshot()
