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

import fcntl
import inspect
import math
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from src.execution.audit_params import cost_model
from src.execution.binance_broker import BinanceMarginBroker
from src.execution.brokers import Broker
from src.execution.decision_sources import DecisionSource, decision_source_for
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import FixedSlTpPolicy, load_exit_policy
from src.execution.executor import load_executor_config
from src.execution.ledger import ExecutionLedger
from src.execution.paper_broker import PaperBroker
from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.store.history import interval_ms, load_klines
from src.store.paths import data_root_for
from src.utils.run_log import current_context, log_event, log_scope, new_id

_STAGE = "live"
_PROCESS_LOCK_FD: Optional[int] = None
_PROCESS_LOCK_PATH: Optional[str] = None


def _accepts_kwarg(fn: Any, name: str) -> bool:
    try:
        sig = inspect.signature(fn)
        return name in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
    except (TypeError, ValueError):
        return False


def validate_risk_pct(value) -> Optional[float]:
    """Risk override: optional; if set must be > 0, <= 100, and one decimal place."""
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError("risk_pct must be a number with one decimal place (0.1–100)")
    if not math.isfinite(v) or v <= 0 or v > 100 or abs(v * 10 - round(v * 10)) > 1e-9:
        raise ValueError("risk_pct must be > 0, <= 100, with one decimal place (e.g. 0.1, 0.5, 1.0)")
    return round(v, 1)


def validate_cap_usdt(value) -> Optional[float]:
    """Optional cap: blank = no cap; if set must be finite and > 0."""
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError("cap_usdt must be a positive number or blank")
    if not math.isfinite(v) or v <= 0:
        raise ValueError("cap_usdt must be > 0 (or blank for no cap)")
    return round(v, 8)


def _acquire_process_lock(cfg: dict) -> None:
    """One server process may own live loops; a second process must not start another."""
    global _PROCESS_LOCK_FD, _PROCESS_LOCK_PATH
    if _PROCESS_LOCK_FD is not None:
        return
    try:
        root = data_root_for(cfg)
        root.mkdir(parents=True, exist_ok=True)
        path = str(root / "live.lock")
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            raise RuntimeError("another process is already running live sessions (data/live.lock); "
                               "do not start a second dashboard/server for the same DATA_ROOT")
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode())
        _PROCESS_LOCK_FD = fd
        _PROCESS_LOCK_PATH = path
    except RuntimeError:
        raise
    except Exception:  # noqa: BLE001 - lock is best-effort on unusual platforms
        return


class MinTsDecisionSource:
    """Only expose decisions at/after live-session start (never execute stale pre-start artifacts)."""

    def __init__(self, source: DecisionSource, min_ts: int):
        self.source = source
        self.min_ts = int(min_ts)

    def latest(self, symbol: str, *, as_of: Optional[int] = None):
        v = self.source.latest(symbol, as_of=as_of)
        if v is None or int(v.ts) < self.min_ts:
            return None
        return v


def latest_closed_grid_ts(now_ms: int, cfg: dict) -> int:
    """Latest decision grid ts whose micro bar has closed (decision_ts = bar open_time)."""
    prof = _profile.active_profile(cfg)
    micro_ms = interval_ms(str(prof["micro"]))
    grid_ms = micro_ms * int(prof["grid_step"])
    last_open = (int(now_ms) // micro_ms - 1) * micro_ms
    return int((last_open // grid_ms) * grid_ms)


def run_decision_cycle(symbol: str, cfg: dict, ts: int, run_id: Optional[str] = None) -> dict:
    """Default live decision chain: ensure history → observation → strategy decision (0 LLM)."""
    from src.stages import observation as obs_stage
    from src.stages import strategy_decision as dec_stage
    from src.stages.observation import load_observation_config
    from src.store.history import ensure_history

    ts = int(ts)
    now = int(time.time() * 1000)
    run_id = run_id or current_context().get("run_id")
    h = ensure_history(symbol, cfg, start_ms=now - 3 * 86_400_000, end_ms=now, log=True, run_id=run_id)
    o = obs_stage.run(symbol, [ts], cfg, load_observation_config(), write=True, log=True,
                      workers=1, run_id=run_id)
    d = dec_stage.run(symbol, [ts], cfg, write=True, log=True, run_id=run_id)
    if int((d or {}).get("failed") or 0) > 0:
        raise RuntimeError(f"strategy_decision failed for ts={ts}: {d}")
    if int((d or {}).get("built") or 0) + int((d or {}).get("reused") or 0) == 0:
        raise RuntimeError(f"strategy_decision produced no decision for ts={ts}: {d}")
    return {"ts": ts, "history": h, "observation": o, "decision": d}


class LiveLoop:
    def __init__(self, symbol: str, *, cfg: Optional[dict] = None, broker: Optional[Broker] = None,
                 cycle_fn: Optional[Callable[[str, dict, int], dict]] = None,
                 decision_source: Optional[DecisionSource] = None,
                 risk_pct_override: Optional[float] = None, cap_usdt: Optional[float] = None,
                 min_decision_ts: Optional[int] = None,
                 tick_seconds: float = 15.0, run_id: Optional[str] = None,
                 mode: str = "live", equity_usdt: Optional[float] = None,
                 ledger_root: Optional[Path] = None,
                 strategy_mode: str = "llm",
                 async_cycle: bool = False):
        self.symbol = symbol.upper()
        self.cfg = cfg or load_system_config()
        self.mode = "paper" if str(mode).lower() == "paper" else "live"
        self.strategy_mode = "llm" if str(strategy_mode).lower() == "llm" else "python"
        self.run_id = run_id or new_id("paper" if self.mode == "paper" else "live")
        self.tick_seconds = max(1.0, float(tick_seconds))
        self.cap_usdt = validate_cap_usdt(cap_usdt)
        risk_pct_override = validate_risk_pct(risk_pct_override)
        self.starting_equity = float(equity_usdt or 0.0)
        cost = cost_model(self.symbol)
        ex_cfg = load_executor_config(self.symbol)
        self.policy = load_exit_policy(sl_slippage_buffer=float(cost.get("sl_slippage_buffer") or 0.0))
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
            src_kwargs = {"mode": self.mode} if _accepts_kwarg(LLMDecisionSource, "mode") else {}
            self._raw_source = LLMDecisionSource(self.cfg, **src_kwargs)
        else:
            self._raw_source = decision_source_for(self.symbol, self.cfg, cache_ttl=0.0, items_ttl=0.0)
        self.min_decision_ts = int(min_decision_ts if min_decision_ts is not None else time.time() * 1000)
        self.source = MinTsDecisionSource(self._raw_source, self.min_decision_ts)
        self.ledger = ExecutionLedger(self.symbol, root=(ledger_root or data_root_for(self.cfg)))
        self._bar_ms = interval_ms(str(_profile.active_profile(self.cfg)["micro"]))
        self.runner = ExecutionRunner(
            self.symbol, decision_source=self.source, broker=self.broker, exit_policy=self.policy,
            ledger=self.ledger, mode=self.mode, balance_usdt=(self.starting_equity if self.mode == "paper" else 0.0), cap_usdt=self.cap_usdt,
            risk_pct_override=risk_pct_override, run_id=self.run_id, bar_ms=self._bar_ms)
        self._owns_default_cycle = (cycle_fn is None)
        if cycle_fn is not None:
            self.cycle_fn = cycle_fn
        elif self.strategy_mode == "llm":
            from src.pipeline.llm_strategy.live_decision import LLMLiveCycle
            cyc_kwargs = {"mode": self.mode} if _accepts_kwarg(LLMLiveCycle, "mode") else {}
            self.cycle_fn = LLMLiveCycle(
                has_open_position_fn=self.runner._has_open_position,
                risk_pct_fn=lambda: float(self.runner.risk_pct_override if self.runner.risk_pct_override is not None else 1.0),
                cap_usdt_fn=lambda: float(self.runner.risk_base_usdt() or self.cap_usdt or 500.0),
                **cyc_kwargs,
            )
        else:
            self.cycle_fn = run_decision_cycle
        self._last_paper_bar_ts = 0
        self._cycle_fail_ts: Optional[int] = None
        self._cycle_fail_count: int = 0
        self._cycle_next_retry_at: int = 0
        self._cycle_max_retries: int = 4
        self._async_cycle: bool = bool(async_cycle)
        self._cycle_lock = threading.Lock()
        self._cycle_thread: Optional[threading.Thread] = None
        self._cycle_in_flight_ts: Optional[int] = None
        self._cycle_pending_result: Optional[dict] = None
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._state_lock = threading.RLock()
        self._snapshot: dict = {}
        self._position_cache = None
        self._last_decision: Optional[dict] = None
        self._last_notified_ref: Optional[str] = None
        self.started_ts = 0
        self.last_cycle_ts = 0
        self.last_cycle_at = 0
        self.last_equity = 0.0
        self.last_equity_ts = 0
        self.last_mark_price = 0.0
        self.last_mark_ts = 0
        self.equity_error = ""
        self._equity_initialized = False
        self.last_error = ""
        self.cycles = 0
        self.last_audit_count = 0
        self._capture_snapshot()

    def _make_client(self):
        from src.infrastructure.binance.margin_client import BinanceMarginClient
        return BinanceMarginClient()

    # ── lifecycle snapshot ───────────────────────────────────────
    def _build_lifecycle(self, st: dict) -> Optional[dict]:
        """Derive the Selected → Pending → Entered → Protected → Closed rail from ledger + runner."""
        pending_ref = st.get("pending")
        open_ref = st.get("open")
        states = self.ledger.states()
        by_ref = {s.get("execution_ref"): s for s in states}
        session_start = int(self.started_ts or self.min_decision_ts)
        ref = open_ref or pending_ref
        if not ref and states:
            # Only show a closed rail from THIS live session; old paper/actual ledger rows are historical.
            recent = [s for s in states
                      if int(((s.get("closed") or {}).get("ts") or 0)) >= session_start
                      and s.get("closed")]
            if recent:
                def _latest_ts(s):
                    return max(int((s.get(k) or {}).get("ts") or 0) for k in ("submitted", "filled", "closed", "cancelled"))
                ref = max(recent, key=_latest_ts).get("execution_ref")
        s = by_ref.get(ref) if ref else None
        dec = self._last_decision
        if s is not None:
            sub = s.get("submitted") or {}
            dec = {"ts": int(sub.get("ts") or 0), "action": "enter",
                   "decision_ref": sub.get("decision_ref"), "release": sub.get("release"),
                   "side": sub.get("side"), "reason_codes": []}
        if s is None and dec is None:
            return None
        submitted = bool(s and s.get("submitted"))
        filled = bool(s and s.get("filled"))
        protected = (s or {}).get("protected") or {}
        closed = (s or {}).get("closed") or None
        cancelled = (s or {}).get("cancelled") or None
        hold = bool(dec and dec.get("action") == "hold" and not (pending_ref or open_ref))
        nodes = {}
        def node(state, ts=None, detail=""):
            return {"state": state, "ts": int(ts) if ts else None, "detail": detail}
        # selected
        if dec and dec.get("action") == "enter":
            nodes["selected"] = node("done", dec.get("ts"), "ENTER " + str(dec.get("release") or ""))
        elif dec:
            nodes["selected"] = node("hold", dec.get("ts"), "HOLD " + ("· " + ", ".join(dec.get("reason_codes") or []) if dec.get("reason_codes") else ""))
        else:
            nodes["selected"] = node("pending")
        # pending/order
        if submitted:
            ts = (s.get("submitted") or {}).get("ts")
            if cancelled:
                nodes["pending"] = node("fail", (cancelled or {}).get("ts"), "cancelled " + str(cancelled.get("reason") or ""))
            elif pending_ref == ref and not filled:
                nodes["pending"] = node("active", ts, "order submitted")
            else:
                nodes["pending"] = node("done", ts, "order submitted")
        else:
            nodes["pending"] = node("pending")
        # entered
        if filled:
            f = s.get("filled") or {}
            nodes["entered"] = node("done", f.get("ts"), f"{f.get('qty')} @ {f.get('price')}")
        else:
            nodes["entered"] = node("pending")
        # protected
        if protected:
            nodes["protected"] = node("done" if protected.get("ok") else "fail", protected.get("ts"),
                                      "OCO " + ("ok" if protected.get("ok") else "failed"))
        elif closed:
            nodes["protected"] = node("done", (s.get("submitted") or {}).get("ts"), "closed (no protect record)")
        else:
            nodes["protected"] = node("pending")
        # closed
        if closed:
            nodes["closed"] = node("done", closed.get("ts"), str(closed.get("reason") or "closed"))
        else:
            nodes["closed"] = node("pending")
        if hold:
            state = "hold"
        elif cancelled and not (pending_ref or open_ref):
            state = "cancelled"
        elif open_ref is not None and open_ref == ref:
            state = "open"
        elif pending_ref is not None and pending_ref == ref:
            state = "pending"
        elif closed:
            state = "closed"
        elif submitted:
            state = "idle"
        else:
            state = "idle"
        return {"ref": ref, "state": state, "nodes": nodes, "active": bool(pending_ref or open_ref)}

    def _open_risk(self) -> tuple:
        """(open_risk_usdt, notional_usdt, pending_risk_usdt) from the execution state."""
        states = self.ledger.states()
        by_ref = {s.get("execution_ref"): s for s in states}
        st = self.runner.status()
        open_ref = st.get("open"); pending_ref = st.get("pending")
        out = [0.0, 0.0, 0.0]
        for idx, ref in ((0, open_ref), (2, pending_ref)):
            s = by_ref.get(ref)
            if not s:
                continue
            sub = s.get("submitted") or {}
            filled = s.get("filled") or {}
            pe = s.get("partial_exit") if idx == 0 else None
            try:
                side = str(sub.get("side") or "").upper()
                sl = float(sub.get("stop_loss") or 0)
                if idx == 0 and filled:
                    qty = float(filled.get("qty") or sub.get("qty") or 0)
                    entry = float(filled.get("price") or sub.get("limit_price") or sub.get("entry_ref") or 0)
                    if isinstance(pe, dict):
                        if pe.get("remaining_qty") is not None:
                            qty = max(0.0, float(pe.get("remaining_qty")))
                        if pe.get("new_sl") is not None:
                            sl = float(pe.get("new_sl"))
                else:
                    qty = float(sub.get("qty") or 0)
                    otype = str(sub.get("order_type") or "").lower()
                    if otype == "limit" and sub.get("limit_price") is not None:
                        entry = float(sub.get("limit_price"))
                    else:
                        entry = float(sub.get("entry_ref") or 0)
                if side == "LONG":
                    risk_per_unit = max(0.0, entry - sl)
                elif side == "SHORT":
                    risk_per_unit = max(0.0, sl - entry)
                else:
                    risk_per_unit = abs(entry - sl)
                out[idx] = round(qty * risk_per_unit, 4)
                if idx == 0:
                    out[1] = round(qty * entry, 4)
            except (TypeError, ValueError):
                pass
        return out[0], out[1], out[2]

    def _pending_order_snapshot(self, pending_ref) -> Optional[dict]:
        if not pending_ref:
            return None
        runner_p = self.runner._pending
        for st in self.ledger.states():
            if st.get("execution_ref") != pending_ref:
                continue
            sub = st.get("submitted") or {}
            if not sub:
                return None
            otype = str(sub.get("order_type") or "market").lower()
            timeout = int(sub.get("pending_timeout_min") or 0)
            exp = None
            if runner_p and runner_p.get("execution_ref") == pending_ref and runner_p.get("expires_ts") is not None:
                exp = int(runner_p["expires_ts"])
            elif otype == "limit" and timeout > 0 and sub.get("ts") is not None:
                anchor = int(sub.get("ts")) + (self._bar_ms if self.mode == "live" else 0)
                exp = anchor + timeout * 60_000
            return {"execution_ref": pending_ref, "side": sub.get("side"), "qty": sub.get("qty"),
                    "entry_ref": sub.get("entry_ref"), "stop_loss": sub.get("stop_loss"),
                    "take_profit": sub.get("take_profit"), "release": sub.get("release"),
                    "decision_ref": sub.get("decision_ref"),
                    "order_type": otype,
                    "limit_price": sub.get("limit_price") if otype == "limit" else None,
                    "pending_timeout_min": timeout, "expires_ts": exp}
        return None

    def _last_closed_snapshot(self, all_closed: list, session_start: int) -> Optional[dict]:
        recent = [s for s in all_closed if int(((s.get("closed") or {}).get("ts") or 0)) >= session_start]
        if not recent:
            return None
        st = max(recent, key=lambda s: int((s.get("closed") or {}).get("ts") or 0))
        sub = st.get("submitted") or {}; fill = st.get("filled") or {}; close = st.get("closed") or {}
        try:
            side = str(sub.get("side") or "").upper()
            entry = float(fill.get("price") or 0.0); exit_price = float(close.get("price") or 0.0)
            qty = float(fill.get("qty") or sub.get("qty") or 0.0)
            sl = float(sub.get("stop_loss") or 0.0); tp = float(sub.get("take_profit") or 0.0)
            fee_total = float(close.get("fee") or 0.0)
            if entry <= 0 or exit_price <= 0 or qty <= 0 or sl <= 0:
                return None
            risk_unit = abs(entry - sl) + float(self.policy.sl_slippage_buffer or 0.0)
            if risk_unit <= 0:
                return None
            gross = (exit_price - entry) if side == "LONG" else (entry - exit_price)
            net = gross - (fee_total / qty)
            return {"execution_ref": st.get("execution_ref"), "side": side, "qty": qty,
                    "entry": entry, "exit": exit_price, "stop_loss": sl, "take_profit": tp,
                    "exit_reason": str(close.get("reason") or ""), "exit_ts": int(close.get("ts") or 0),
                    "pnl_r": round(net / risk_unit, 4), "qty": qty, "fee_total": fee_total}
        except (TypeError, ValueError, ZeroDivisionError):
            return None

    def _capture_snapshot(self) -> None:
        """Called by the loop thread (or before start); never performs network I/O."""
        st = self.runner.status()
        try:
            open_risk, notional, pending_risk = self._open_risk()
            life = self._build_lifecycle(st)
        except Exception:  # noqa: BLE001
            open_risk = notional = pending_risk = 0.0; life = None
        session_start = int(self.started_ts or self.min_decision_ts)
        all_closed = self.ledger.closed_trades()
        session_closed = sum(1 for s in all_closed
                             if int(((s.get("closed") or {}).get("ts") or 0)) >= session_start)
        pos = None
        p = self._position_cache
        if p is not None:
            orig_sl = None
            open_ref = st.get("open")
            if open_ref:
                open_st = self.ledger.open_state()
                if open_st and open_st.get("execution_ref") == open_ref:
                    orig_sl = (open_st.get("submitted") or {}).get("stop_loss")
            pos = {"side": p.side, "qty": p.qty, "entry": p.entry_price,
                   "stop_loss": p.stop_loss, "orig_sl": orig_sl, "take_profit": p.take_profit,
                   "mark_price": round(self.last_mark_price, 8) if self.last_mark_price > 0 else None,
                   "mark_ts": self.last_mark_ts}
        dec = None
        if self._last_decision:
            dec = dict(self._last_decision)
        risk_pct = self.runner.risk_pct_override
        if risk_pct is None and self._last_decision:
            risk_pct = self._last_decision.get("risk_pct")
        pending_ref = st.get("pending")
        snap = {
            "symbol": self.symbol, "run_id": self.run_id, "mode": self.mode,
            "strategy_mode": self.strategy_mode, "started_ts": self.started_ts,
            "last_cycle_ts": self.last_cycle_ts, "last_cycle_at": self.last_cycle_at,
            "cycles": self.cycles, "equity_usdt": round(self.last_equity, 4),
            "equity_ts": self.last_equity_ts, "equity_error": self.equity_error,
            "mark_price": round(self.last_mark_price, 8) if self.last_mark_price > 0 else None,
            "mark_ts": self.last_mark_ts,
            "position": pos, "pending": pending_ref, "pending_order": self._pending_order_snapshot(pending_ref),
            "owner": st.get("open"), "last_closed": self._last_closed_snapshot(all_closed, session_start),
            "last_error": self.last_error or st.get("last_error") or "", "blocked": st.get("blocked", ""),
            "risk_pct_override": self.runner.risk_pct_override, "cap_usdt": self.cap_usdt,
            "risk_pct_effective": risk_pct, "risk_base_usdt": round(self.runner.risk_base_usdt(), 4),
            "open_risk_usdt": open_risk, "notional_usdt": notional, "pending_risk_usdt": pending_risk,
            "ledger_closed": session_closed, "ledger_total_closed": len(all_closed),
            "last_decision": dec, "lifecycle": life,
        }
        with self._state_lock:
            self._snapshot = snap

    # ── status (HTTP-safe; no Binance calls) ─────────────────────
    def status(self) -> dict:
        with self._state_lock:
            snap = dict(self._snapshot) if self._snapshot else {"symbol": self.symbol, "run_id": self.run_id}
        alive = self._thread is not None and self._thread.is_alive()
        snap["running"] = bool(alive and not self._stop.is_set())
        snap["stopping"] = bool(alive and self._stop.is_set())
        return snap

    # ── tick / loop ──────────────────────────────────────────────
    def _refresh_equity(self, reason: str, now: int) -> None:
        """Fetch Binance cross equity. Called at Start and at each decision cycle only.

        With cap set it is display-only; with cap blank it is the risk base and must be
        refreshed before any new entry. Failure never stops the loop or skips exit polling.
        """
        if self.mode == "paper":
            eq = float(self.starting_equity or 0.0)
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
            self.last_equity = eq
            self.runner.balance_usdt = eq
            self.equity_error = ""
            log_event("risk", "account_equity", symbol=self.symbol, run_id=self.run_id,
                      equity=round(eq, 4), source="binance_cross", refresh=reason)
        else:
            self.last_equity = 0.0
            self.runner.balance_usdt = 0.0
            self.equity_error = "equity_unavailable" + (": " + eq_exc if eq_exc else "")
            self.last_error = self.equity_error
            log_event("risk", "equity_error", level="warn", symbol=self.symbol, run_id=self.run_id,
                      refresh=reason,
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
            current_price = (
                float(self.last_mark_price) if float(self.last_mark_price or 0.0) > 0
                else (float(getattr(v.intent, "entry_ref", 0) or 0) or None)
            )
            notify_order_intent(symbol=self.symbol, mode=self.mode, view=v, sizing=sizing,
                                runner_status=runner_st, current_price=current_price)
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
            bars = load_klines(self.symbol, micro_tf, self.cfg)
            last_bar = self._replay_unseen_paper_bars(bars, ts)

            cycle_ran = False
            if cycle_due and self._cycle_backoff_allows(ts, now):
                self.last_cycle_at = now
                try:
                    with log_scope(run_id=self.run_id, symbol=self.symbol):
                        self.cycle_fn(self.symbol, self.cfg, ts)
                    self._record_cycle_success()
                    self.last_cycle_ts = ts
                    self.cycles += 1
                    cycle_ran = True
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
                    self._record_cycle_failure(ts, now, "paper")
                    self.last_error = "cycle: " + str(exc)[:300]
                    log_event(_STAGE, "decision_cycle_error", level="error", symbol=self.symbol,
                              run_id=self.run_id, decision_ts=ts, error=str(exc)[:300],
                              retries=self._cycle_fail_count, mode="paper")
            # Reload after cycle_fn: it may have fetched missing bars or written a new decision.
            if cycle_ran:
                bars_after = load_klines(self.symbol, micro_tf, self.cfg)
                prev_bar_ts = self._last_paper_bar_ts
                last_bar_after = self._replay_unseen_paper_bars(bars_after, ts)
                # If the bar at ts was already fed to broker.on_bar() before cycle_fn, trigger
                # _maybe_enter() directly so the new decision enters without double-advancing PaperBroker.
                if last_bar_after is not None and self._last_paper_bar_ts == prev_bar_ts:
                    self.runner._maybe_enter(last_bar_after)
            self.last_mark_ts = now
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

    def _apply_completed_async_cycle(self, now: int) -> bool:
        """Apply a finished background cycle_fn result on the main loop thread."""
        with self._cycle_lock:
            res = self._cycle_pending_result
            self._cycle_pending_result = None
        if not res:
            return False
        ts = int(res["ts"])
        if res.get("ok"):
            self._record_cycle_success()
            self.last_cycle_ts = ts
            self.cycles += 1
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
                      async_cycle=True)
            return True
        self._record_cycle_failure(ts, now, "live")
        err = str(res.get("error") or "unknown")[:300]
        self.last_error = "cycle: " + err
        log_event(_STAGE, "decision_cycle_error", level="error", symbol=self.symbol,
                  run_id=self.run_id, decision_ts=ts, error=err,
                  retries=self._cycle_fail_count, async_cycle=True)
        return False

    def _spawn_async_cycle(self, ts: int, now: int) -> bool:
        """Run slow cycle_fn (TimesFM + LLM) in a single-slot daemon thread so 15s fill/OCO/one-shot never blocks."""
        with self._cycle_lock:
            if self._cycle_thread is not None and self._cycle_thread.is_alive():
                return False
            self._cycle_in_flight_ts = int(ts)
            self.last_cycle_at = now

            def _worker() -> None:
                try:
                    with log_scope(run_id=self.run_id, symbol=self.symbol):
                        self.cycle_fn(self.symbol, self.cfg, ts)
                    out = {"ok": True, "ts": int(ts)}
                except Exception as exc:  # noqa: BLE001
                    out = {"ok": False, "ts": int(ts), "error": str(exc)[:300]}
                with self._cycle_lock:
                    self._cycle_pending_result = out
                    self._cycle_in_flight_ts = None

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
        try:
            async_completed = self._apply_completed_async_cycle(now)
            ts = latest_closed_grid_ts(now, self.cfg)
            cycle_due = ts >= self.min_decision_ts and ts != self.last_cycle_ts
            # Equity refresh is intentionally NOT per-tick: Start + each decision cycle only.
            # A cycle refresh happens BEFORE runner.on_bar so cap-blank sizing sees fresh equity.
            if (not self._equity_initialized) or cycle_due:
                self._refresh_equity("start" if not self._equity_initialized else "cycle", now)
            bar = {"open_time": now, "open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0}
            self.runner.on_bar(bar)  # poll fills/exits + manage existing owner; API errors propagate to outer catch (no false flat)
            # A manual LLM ticket can be consumed by runner.on_bar outside the
            # normal 15m strategy cycle; keep the live snapshot/notifications
            # aligned with the decision actually consumed.
            v_now = self.source.latest(self.symbol, as_of=now)
            if v_now is not None and (self._last_decision or {}).get("decision_ref") != v_now.decision_ref:
                self._last_decision = {"ts": int(v_now.ts), "action": v_now.action,
                                       "decision_ref": v_now.decision_ref, "release": v_now.release,
                                       "side": (v_now.intent.side if v_now.intent is not None else None),
                                       "reason_codes": list(v_now.reason_codes or ()),
                                       "checks": list(v_now.checks or ()),
                                       "rationale": str(getattr(v_now, "rationale", "") or ""),
                                       "risk_pct": (v_now.intent.risk_pct if v_now.intent is not None else None)}
                self._notify_order_intent(v_now)
            if cycle_due and self._cycle_backoff_allows(ts, now):
                if self._async_cycle:
                    self._spawn_async_cycle(ts, now)
                else:
                    self.last_cycle_at = now
                    try:
                        with log_scope(run_id=self.run_id, symbol=self.symbol):
                            self.cycle_fn(self.symbol, self.cfg, ts)
                        self._record_cycle_success()
                        self.last_cycle_ts = ts
                        self.cycles += 1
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
                                  decision_ts=ts, cycles=self.cycles, equity=round(self.last_equity, 4))
                    except Exception as exc:  # noqa: BLE001
                        self._record_cycle_failure(ts, now, "live")
                        self.last_error = "cycle: " + str(exc)[:300]
                        log_event(_STAGE, "decision_cycle_error", level="error", symbol=self.symbol,
                                  run_id=self.run_id, decision_ts=ts, error=str(exc)[:300],
                                  retries=self._cycle_fail_count)
                    self.runner.on_bar(bar)
            elif async_completed:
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
            try:
                self._position_cache = self.broker.get_position(self.symbol)
            except Exception:  # noqa: BLE001
                pass
            # Mark price is only needed while a position is open (optional price lane).
            # Flat ticks make no extra ticker call; while open, one ticker call per tick.
            if self._position_cache is not None or self.runner.status().get("pending"):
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
                self._stop.wait(self.tick_seconds)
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
                try:
                    self._position_cache = self.broker.get_position(self.symbol)
                except Exception:  # noqa: BLE001
                    pass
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
            # The loop is quiescent. A still-unfilled pending entry must not be left
            # resting on the exchange after Stop (it could fill with no loop/OCO).
            try:
                if (self.runner.status() or {}).get("pending"):
                    self.runner.cancel_pending_for_stop()
            except Exception as exc:  # noqa: BLE001 - retain pending + stopped state for UI
                log_event(_STAGE, "stop_pending_cancel_error", level="warn", symbol=self.symbol,
                          run_id=self.run_id, error=str(exc)[:200])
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


_LIVE: Dict[str, LiveLoop] = {}
_PAPER: Dict[str, LiveLoop] = {}
_STARTING_LIVE: set[str] = set()
_STARTING_PAPER: set[str] = set()
_LOCK = threading.Lock()
_ARMED: bool = False  # in-memory, per server process; resets on restart


def _running_loop(symbol: str) -> Optional[LiveLoop]:
    for registry in (_LIVE, _PAPER):
        loop = registry.get(symbol.upper())
        if loop is not None and (loop.status().get("running") or loop.status().get("stopping")):
            return loop
    return None


def _unresolved(loop: LiveLoop) -> bool:
    """True while a loop needs operator attention: live worker, pending entry, or position."""
    st = loop.status()
    return bool(st.get("running") or st.get("stopping") or st.get("pending") or st.get("position"))


def live_available() -> bool:
    """Binance Spot Margin Cross credentials are configured (does NOT arm trading)."""
    return bool(os.environ.get("BINANCE_API_KEY") and os.environ.get("BINANCE_API_SECRET"))


def live_armed() -> bool:
    """True only after explicit UI/API Arm in this server process; resets on restart."""
    return _ARMED


def arm_live() -> dict:
    """Unlock per-symbol Start for this server process; does not start loops or place orders."""
    global _ARMED
    if not live_available():
        raise RuntimeError("Binance Spot Margin Cross credentials not configured")
    with _LOCK:
        _ARMED = True
    log_event(_STAGE, "arm", mode="live", available=True)
    return {"armed": True}


def disarm_live() -> dict:
    """Stop all running loops (do NOT close positions) and return to unarmed."""
    global _ARMED
    with _LOCK:
        _ARMED = False  # close Start admission BEFORE stopping; no concurrent Start can slip through
        loops = dict(_LIVE)
    for sym, loop in loops.items():
        try:
            loop.stop()
        except Exception:  # noqa: BLE001
            pass
    log_event(_STAGE, "disarm", mode="live", stopped=sorted(loops))
    return {"armed": False, "stopped": sorted(loops)}


def start_live(symbol: str, *, risk_pct_override: Optional[float] = None,
               cap_usdt: Optional[float] = None,
               min_decision_ts: Optional[int] = None, broker: Optional[Broker] = None,
               cycle_fn=None, decision_source=None, tick_seconds: float = 15.0,
               strategy_mode: str = "llm") -> LiveLoop:
    symbol = symbol.upper()
    cfg = load_system_config()
    if not live_available():
        raise RuntimeError("Binance Spot Margin Cross credentials not configured")
    if str(strategy_mode).lower() == "llm":
        from src.pipeline.symbol_config import load_symbol_config
        try:
            load_symbol_config(symbol)
        except Exception as exc:  # noqa: BLE001 - unregistered symbol must never start live
            raise RuntimeError(f"live disabled for {symbol}: {exc}") from exc
    else:
        from src.pipeline.strategy_decision.config import load_decision_portfolio
        try:
            port = load_decision_portfolio(symbol)
        except Exception as exc:  # noqa: BLE001 - unbound/broken binding must never start live
            raise RuntimeError(f"live disabled for {symbol}: {exc}") from exc
        if not bool((port.get("portfolio") or {}).get("live_enabled", True)):
            raise RuntimeError(f"live disabled for {symbol} in config/strategy_decision.yaml")
    _acquire_process_lock(cfg)
    with _LOCK:
        cur = _LIVE.get(symbol)
        if cur is not None and _unresolved(cur):
            raise RuntimeError(f"live session already running or unresolved for {symbol}; "
                               "resolve pending/position before starting again")
        if symbol in _STARTING_LIVE:
            raise RuntimeError(f"live session is already starting for {symbol}")
        paper_running = [s for s, lp in _PAPER.items() if _unresolved(lp)] + sorted(_STARTING_PAPER)
        if paper_running:
            raise RuntimeError("Paper Live session(s) running/unresolved (" + ", ".join(sorted(set(paper_running))) +
                               ") — stop all sessions before switching to Live")
        _STARTING_LIVE.add(symbol)
    loop: Optional[LiveLoop] = None
    try:
        # P1-7: Run reconcile() and initial tick() outside _LOCK so Dashboard status/start never freezes.
        loop = LiveLoop(symbol, cfg=cfg, risk_pct_override=risk_pct_override,
                        cap_usdt=cap_usdt, min_decision_ts=min_decision_ts, broker=broker,
                        cycle_fn=cycle_fn, decision_source=decision_source, tick_seconds=tick_seconds,
                        strategy_mode=strategy_mode, async_cycle=(cycle_fn is None))
        loop.start()
        if loop.cap_usdt is None and float(loop.status().get("equity_usdt") or 0.0) <= 0:
            loop.stop()
            raise RuntimeError("realtime equity unavailable/invalid and no cap set — Start refused; retry or set Cap")
        with _LOCK:
            _LIVE[symbol] = loop
            _STARTING_LIVE.discard(symbol)
        return loop
    except Exception:
        if loop is not None:
            try:
                loop.stop()
            except Exception:  # noqa: BLE001
                pass
        with _LOCK:
            _STARTING_LIVE.discard(symbol)
        raise


def start_paper_live(symbol: str, *, risk_pct_override: Optional[float] = None,
                     cap_usdt: Optional[float] = None, equity_usdt: float = 1000.0,
                     min_decision_ts: Optional[int] = None, broker: Optional[Broker] = None,
                     cycle_fn=None, decision_source=None, tick_seconds: float = 15.0,
                     strategy_mode: str = "llm") -> LiveLoop:
    """Start a Paper Live session: same live clock/decision/risk path, PaperBroker fills,
    separate paper ledger, no Binance credentials/arm/orders."""
    symbol = symbol.upper()
    cfg = load_system_config()
    if str(strategy_mode).lower() == "llm":
        from src.pipeline.symbol_config import load_symbol_config
        try:
            load_symbol_config(symbol)
        except Exception as exc:  # noqa: BLE001 - unregistered symbol must never start
            raise RuntimeError(f"paper live disabled for {symbol}: {exc}") from exc
    else:
        from src.pipeline.strategy_decision.config import load_decision_portfolio
        try:
            port = load_decision_portfolio(symbol)
        except Exception as exc:  # noqa: BLE001 - unbound symbol must never start
            raise RuntimeError(f"paper live disabled for {symbol}: {exc}") from exc
        if not port.get("strategies"):
            raise RuntimeError(f"paper live disabled for {symbol}: no strategy binding")
    try:
        eq = float(equity_usdt)
    except (TypeError, ValueError):
        raise ValueError("equity_usdt must be a positive number")
    if not math.isfinite(eq) or eq <= 0:
        raise ValueError("equity_usdt must be > 0")
    risk_pct_override = validate_risk_pct(risk_pct_override)
    cap_usdt = validate_cap_usdt(cap_usdt)
    if min_decision_ts is None:
        # Paper Live should show a decision immediately: start from the latest closed
        # grid bar rather than waiting for the next 15m close (live still uses now).
        min_decision_ts = latest_closed_grid_ts(int(time.time() * 1000), cfg)
    _acquire_process_lock(cfg)
    with _LOCK:
        live_running = [s for s, lp in _LIVE.items() if _unresolved(lp)] + sorted(_STARTING_LIVE)
        if live_running:
            raise RuntimeError("Live session(s) running/unresolved (" + ", ".join(sorted(set(live_running))) +
                               ") — stop all sessions before switching to Paper Live")
        cur = _PAPER.get(symbol)
        if cur is not None and _unresolved(cur):
            raise RuntimeError(f"paper session already running or unresolved for {symbol}; "
                               "resolve pending/position before starting again")
        if symbol in _STARTING_PAPER:
            raise RuntimeError(f"paper session is already starting for {symbol}")
        _STARTING_PAPER.add(symbol)
    loop: Optional[LiveLoop] = None
    try:
        ledger_root = paper_live_root(cfg)
        loop = LiveLoop(symbol, cfg=cfg, risk_pct_override=risk_pct_override,
                        cap_usdt=cap_usdt, min_decision_ts=min_decision_ts, broker=broker,
                        cycle_fn=cycle_fn, decision_source=decision_source,
                        tick_seconds=tick_seconds, mode="paper", equity_usdt=eq,
                        ledger_root=ledger_root, strategy_mode=strategy_mode)
        loop.start()
        with _LOCK:
            _PAPER[symbol] = loop
            _STARTING_PAPER.discard(symbol)
        return loop
    except Exception:
        if loop is not None:
            try:
                loop.stop()
            except Exception:  # noqa: BLE001
                pass
        with _LOCK:
            _STARTING_PAPER.discard(symbol)
        raise


def paper_live_root(cfg: Optional[dict] = None) -> Path:
    """Root of the separate Paper Live ledger (never mixed with real live ledger)."""
    return Path(data_root_for(cfg)) / "paper_live"


def paper_status() -> dict:
    with _LOCK:
        loops = dict(_PAPER)
    return {s: loop.status() for s, loop in loops.items()}


def stop_live(symbol: str) -> Optional[dict]:
    """Stop the *running/stopping* session for symbol (live or paper; never both).

    A stopped loop may remain in the registry for UI history, so never select it by
    dictionary order: after stop-live -> paper-start, the stale live loop must not
    shadow the running paper loop.
    """
    sym = symbol.upper()
    with _LOCK:
        loop = None
        for registry in (_LIVE, _PAPER):
            lp = registry.get(sym)
            if lp is not None and (lp.status().get("running") or lp.status().get("stopping")):
                loop = lp
                break
        if loop is None:
            return None
    out = loop.stop()
    st = loop.status()
    unresolved = bool(st.get("stopping") or st.get("pending") or st.get("position"))
    with _LOCK:
        # Clean only a fully-flat stopped loop. Keep a stopped loop with an open
        # position / pending entry so the UI warning, mode lock and evidence remain.
        if not unresolved:
            _LIVE.pop(sym, None)
            _PAPER.pop(sym, None)
    return out


def live_status() -> dict:
    with _LOCK:
        loops = dict(_LIVE)
    return {s: loop.status() for s, loop in loops.items()}


def get_live(symbol: str) -> Optional[LiveLoop]:
    with _LOCK:
        return _LIVE.get(symbol.upper())
