"""Live loop A (user-operated, one symbol per session).

Each decision interval: history/update → observation → Step4 decision → selected →
ExecutionRunner. Real Binance Spot Margin (Cross) via BinanceMarginBroker; realtime
account equity is the risk base (no cap); risk_pct default comes from decision/override;
no daily-loss halt; open position is never replaced/reversed; pending entry can be
superseded by a newer ENTER. All real orders require the user to Start live explicitly.
"""
from __future__ import annotations

import math
import threading
import time
from typing import Callable, Dict, Optional

from src.execution.binance_broker import BinanceMarginBroker
from src.execution.brokers import Broker
from src.execution.decision_sources import DecisionSource, decision_source_for
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import FixedSlTpPolicy
from src.execution.ledger import ExecutionLedger
from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.pipeline.strategy_decision.config import cost_model
from src.store.history import interval_ms
from src.store.paths import data_root_for
from src.utils.run_log import log_event, new_id

_STAGE = "live"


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


def run_step4_cycle(symbol: str, cfg: dict, ts: int) -> dict:
    """Default live decision chain: ensure history → observation → Step4 decision (0 LLM)."""
    from src.stages import observation as obs_stage
    from src.stages import strategy_decision as dec_stage
    from src.stages.observation import load_observation_config
    from src.store.history import ensure_history

    ts = int(ts)
    now = int(time.time() * 1000)
    h = ensure_history(symbol, cfg, start_ms=now - 3 * 86_400_000, end_ms=now, log=True)
    o = obs_stage.run(symbol, [ts], cfg, load_observation_config(), write=True, log=True, workers=1)
    d = dec_stage.run(symbol, [ts], cfg, write=True, log=True)
    return {"ts": ts, "history": h, "observation": o, "decision": d}


class LiveLoop:
    def __init__(self, symbol: str, *, cfg: Optional[dict] = None, broker: Optional[Broker] = None,
                 cycle_fn: Optional[Callable[[str, dict, int], dict]] = None,
                 decision_source: Optional[DecisionSource] = None,
                 risk_pct_override: Optional[float] = None, cap_usdt: Optional[float] = None,
                 min_decision_ts: Optional[int] = None,
                 tick_seconds: float = 15.0, run_id: Optional[str] = None):
        self.symbol = symbol.upper()
        self.cfg = cfg or load_system_config()
        self.run_id = run_id or new_id("live")
        self.tick_seconds = max(1.0, float(tick_seconds))
        self.cap_usdt = None if cap_usdt is None else float(cap_usdt)
        risk_pct_override = validate_risk_pct(risk_pct_override)
        self.broker = broker or BinanceMarginBroker(self._make_client(), self.symbol,
                                                     bar_ms=interval_ms(str(_profile.active_profile(self.cfg)["micro"])))
        self._raw_source = decision_source or decision_source_for(self.symbol, self.cfg, cache_ttl=0.0, items_ttl=0.0)
        self.min_decision_ts = int(min_decision_ts if min_decision_ts is not None else time.time() * 1000)
        self.source = MinTsDecisionSource(self._raw_source, self.min_decision_ts)
        self.cycle_fn = cycle_fn or run_step4_cycle
        cost = cost_model(self.symbol)
        self.policy = FixedSlTpPolicy(sl_slippage_buffer=float(cost.get("sl_slippage_buffer") or 0.0))
        self.ledger = ExecutionLedger(self.symbol, root=data_root_for(self.cfg))
        self.runner = ExecutionRunner(
            self.symbol, decision_source=self.source, broker=self.broker, exit_policy=self.policy,
            ledger=self.ledger, mode="live", balance_usdt=0.0, cap_usdt=self.cap_usdt,
            risk_pct_override=risk_pct_override, run_id=self.run_id)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.started_ts = 0
        self.last_cycle_ts = 0
        self.last_cycle_at = 0
        self.last_equity = 0.0
        self.last_error = ""
        self.cycles = 0
        self.last_audit_count = 0

    def _make_client(self):
        from src.infrastructure.binance.margin_client import BinanceMarginClient
        return BinanceMarginClient()

    # ── status ───────────────────────────────────────────────────
    def status(self) -> dict:
        pos = None
        try:
            p = self.broker.get_position(self.symbol)
            if p is not None:
                pos = {"side": p.side, "qty": p.qty, "entry": p.entry_price}
        except Exception:  # noqa: BLE001
            pos = None
        st = self.runner.status()
        return {"symbol": self.symbol, "running": self._thread is not None and self._thread.is_alive(),
                "run_id": self.run_id, "mode": "live", "started_ts": self.started_ts,
                "last_cycle_ts": self.last_cycle_ts, "last_cycle_at": self.last_cycle_at,
                "cycles": self.cycles, "equity_usdt": round(self.last_equity, 4),
                "position": pos, "pending": st.get("pending"), "owner": st.get("open"),
                "last_error": self.last_error or st.get("last_error") or "",
                "risk_pct_override": self.runner.risk_pct_override,
                "cap_usdt": self.cap_usdt,
                "blocked": st.get("blocked", ""), "ledger_closed": len(self.ledger.closed_trades())}

    # ── tick / loop ──────────────────────────────────────────────
    def tick(self, now_ms: Optional[int] = None) -> None:
        now = int(now_ms if now_ms is not None else time.time() * 1000)
        try:
            eq = 0.0
            if hasattr(self.broker, "account_equity_usdt"):
                eq = float(self.broker.account_equity_usdt() or 0.0)
            if eq > 0:
                self.last_equity = eq
                self.runner.balance_usdt = eq
                log_event("risk", "account_equity", symbol=self.symbol, run_id=self.run_id,
                          equity=round(eq, 4), source="binance_cross")
            else:
                self.runner.balance_usdt = 0.0
                log_event("risk", "equity_error", level="warn", symbol=self.symbol, run_id=self.run_id,
                          error="realtime equity unavailable/zero; new entries blocked")
            bar = {"open_time": now, "open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0}
            self.runner.on_bar(bar)  # poll fills/exits + manage existing owner
            ts = latest_closed_grid_ts(now, self.cfg)
            if ts >= self.min_decision_ts and ts != self.last_cycle_ts:
                self.last_cycle_ts = ts
                self.last_cycle_at = now
                try:
                    self.cycle_fn(self.symbol, self.cfg, ts)
                    self.cycles += 1
                    log_event(_STAGE, "decision_cycle_done", symbol=self.symbol, run_id=self.run_id,
                              decision_ts=ts, cycles=self.cycles, equity=round(eq, 4))
                except Exception as exc:  # noqa: BLE001
                    self.last_error = "cycle: " + str(exc)[:300]
                    log_event(_STAGE, "decision_cycle_error", level="error", symbol=self.symbol,
                              run_id=self.run_id, decision_ts=ts, error=str(exc)[:300])
                self.runner.on_bar(bar)
            # actual audit for newly closed fills (also on non-cycle ticks, e.g. TP/SL between decisions)
            closed = len(self.ledger.closed_trades())
            if closed != self.last_audit_count:
                try:
                    from src.stages.execution_outcome_audit import audit_symbol as audit_actual
                    audit_actual(self.symbol, self.cfg, write=True, run_id=self.run_id)
                    self.last_audit_count = closed
                except Exception as exc:  # noqa: BLE001
                    log_event(_STAGE, "actual_audit_error", level="error", symbol=self.symbol,
                              run_id=self.run_id, error=str(exc)[:300])
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)[:300]
            log_event(_STAGE, "error", level="error", symbol=self.symbol, run_id=self.run_id,
                      error=str(exc)[:300])

    def _run(self) -> None:
        while not self._stop.is_set():
            self.tick()
            self._stop.wait(self.tick_seconds)
        log_event(_STAGE, "stop", symbol=self.symbol, run_id=self.run_id, cycles=self.cycles,
                  owner=(self.runner.status() or {}).get("open"))

    def start(self) -> dict:
        if self._thread is not None and self._thread.is_alive():
            return self.status()
        self.started_ts = int(time.time() * 1000)
        self._stop.clear()
        log_event(_STAGE, "session_start", symbol=self.symbol, run_id=self.run_id,
                  mode="live", cap_usdt=self.cap_usdt, risk_pct_override=self.runner.risk_pct_override,
                  min_decision_ts=self.min_decision_ts, broker=type(self.broker).__name__)
        self._thread = threading.Thread(target=self._run, name=f"live-{self.symbol}", daemon=True)
        self._thread.start()
        return self.status()

    def stop(self) -> dict:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.tick_seconds + 5)
        self._thread = None
        log_event(_STAGE, "stop", symbol=self.symbol, run_id=self.run_id, cycles=self.cycles,
                  owner=(self.runner.status() or {}).get("open"))
        return self.status()


_LIVE: Dict[str, LiveLoop] = {}
_LOCK = threading.Lock()


def live_enabled() -> bool:
    import os
    return str(os.environ.get("ENABLE_REAL_LIVE") or "").strip() in ("1", "true", "yes", "on")


def start_live(symbol: str, *, risk_pct_override: Optional[float] = None,
               cap_usdt: Optional[float] = None,
               min_decision_ts: Optional[int] = None, broker: Optional[Broker] = None,
               cycle_fn=None, decision_source=None, tick_seconds: float = 15.0) -> LiveLoop:
    symbol = symbol.upper()
    with _LOCK:
        cur = _LIVE.get(symbol)
        if cur is not None and cur.status().get("running"):
            raise RuntimeError(f"live session already running for {symbol}")
        loop = LiveLoop(symbol, risk_pct_override=risk_pct_override,
                        cap_usdt=cap_usdt, min_decision_ts=min_decision_ts, broker=broker, cycle_fn=cycle_fn,
                        decision_source=decision_source, tick_seconds=tick_seconds)
        _LIVE[symbol] = loop
        loop.start()
        return loop


def stop_live(symbol: str) -> Optional[dict]:
    with _LOCK:
        loop = _LIVE.get(symbol.upper())
    return loop.stop() if loop is not None else None


def live_status() -> dict:
    with _LOCK:
        return {s: loop.status() for s, loop in _LIVE.items()}


def get_live(symbol: str) -> Optional[LiveLoop]:
    with _LOCK:
        return _LIVE.get(symbol.upper())
