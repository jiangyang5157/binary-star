"""ExecutionRunner — generic one-symbol order manager for the new execution core.

Responsibilities: one symbol → at most one execution/position at a time (owner =
execution_ref); consume `DecisionSource`; size with the existing `Executor` math; place
via `Broker`; protect with `ExitPolicy`; record every submitted/fill/close in
`ExecutionLedger`; reconcile broker/ledger at start; never re-enter while pending/open.

Not a replacement for the legacy threaded `LiveRunner` yet: `on_bar`/`run_bars` are
deterministic and used for paper/replay; a live polling/thread wrapper will reuse this
core later. Keep this module free of Step4-specific naming.
"""
from __future__ import annotations

from typing import Any, List, Optional

from src.execution.brokers import Broker
from src.execution.decision_sources import DecisionSource, DecisionView
from src.execution.exit_policies import ExitPolicy
from src.execution.executor import ExecutorConfig, load_executor_config, target_qty
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger, make_execution_ref
from src.execution.reconciler import ReconcileResult, reconcile


class ExecutionRunner:
    def __init__(self, symbol: str, *, decision_source: DecisionSource, broker: Broker,
                 exit_policy: ExitPolicy, ledger: ExecutionLedger, mode: str = "paper",
                 balance_usdt: float = 1000.0, cap_usdt: Optional[float] = 100.0,
                 risk_pct_override: Optional[float] = None,
                 executor_cfg: Optional[ExecutorConfig] = None):
        self.symbol = symbol.upper()
        self.decision_source = decision_source
        self.broker = broker
        self.exit_policy = exit_policy
        self.ledger = ledger
        self.mode = str(mode)
        self.balance_usdt = float(balance_usdt)          # paper: simulated equity; live: account equity
        self.cap_usdt = float(cap_usdt) if cap_usdt is not None else None
        self.risk_pct_override = (float(risk_pct_override) if risk_pct_override is not None else None)
        self.executor_cfg = executor_cfg or load_executor_config(self.symbol)
        self._watermark_ts: Optional[int] = None
        self._pending: Optional[dict] = None
        self._open: Optional[dict] = None
        self._blocked_reason = ""
        self.last_error = ""
        self.reconcile_result: Optional[ReconcileResult] = None
        # startup reconciliation: never enter on top of broker truth/ledger mismatch
        self.reconcile()

    # ── reconciliation ───────────────────────────────────────────
    def reconcile(self) -> ReconcileResult:
        res = reconcile(self.symbol, self.ledger, self.broker)
        self.reconcile_result = res
        self._blocked_reason = "" if res.can_trade else res.status
        if res.execution_ref and res.status == "open":
            self._open = {"execution_ref": res.execution_ref}
        return res

    # ── sizing ───────────────────────────────────────────────────
    def risk_base_usdt(self) -> float:
        """Legacy-compatible sizing base: cap if set, otherwise account equity.

        cap is the risk base (and notional cap) when provided; if cap is None/0 the
        account equity is the risk base and the notional cap (no implicit leverage).
        """
        if self.cap_usdt is not None and self.cap_usdt > 0:
            return float(self.cap_usdt)
        return float(self.balance_usdt)

    def effective_risk_pct(self, intent: OrderIntent) -> float:
        return float(self.risk_pct_override) if self.risk_pct_override is not None else float(intent.risk_pct)

    def size(self, intent: OrderIntent) -> float:
        risk_usdt = self.risk_base_usdt() * self.effective_risk_pct(intent) / 100.0
        notional_cap = self.cap_usdt if (self.cap_usdt is not None and self.cap_usdt > 0) else self.balance_usdt
        return target_qty(intent.entry_ref, intent.stop_loss, notional_cap, risk_usdt,
                          self.executor_cfg)

    # ── bar/tick processing ──────────────────────────────────────
    def on_bar(self, bar) -> List[Any]:
        self.broker.on_bar(bar)
        events = self.broker.drain_events()
        self._process_events(events)
        self._maybe_enter(bar)
        return events

    def run_bars(self, bars) -> int:
        n = 0
        for bar in bars:
            self.on_bar(bar)
            n += 1
        return n

    def _busy(self) -> bool:
        return (self._pending is not None or self._open is not None
                or self.broker.get_position(self.symbol) is not None)

    def _bar_ts(self, bar) -> Optional[int]:
        try:
            return int(bar["open_time"] if isinstance(bar, dict) else getattr(bar, "open_time"))
        except Exception:  # noqa: BLE001
            return None

    def _maybe_enter(self, bar) -> None:
        view: Optional[DecisionView] = self.decision_source.latest(
            self.symbol, as_of=self._bar_ts(bar))
        if view is None:
            return
        busy = self._busy()
        if busy:
            # A selected decision that arrives while busy is intentionally ignored;
            # never execute it later as a stale order.
            if self._watermark_ts is None or view.ts > self._watermark_ts:
                self._watermark_ts = view.ts
            return
        if self._blocked_reason:
            return
        if self._watermark_ts is not None and view.ts <= self._watermark_ts:
            return
        if view.intent is None:
            self._watermark_ts = view.ts
            return
        self._watermark_ts = view.ts
        intent = view.intent
        err = intent.validation_error()
        if err:
            self.last_error = "bad_intent: " + err
            return
        qty = self.size(intent)
        if qty <= 0:
            self.last_error = "size_zero"
            return
        execution_ref = make_execution_ref(self.symbol, view.decision_ref)
        if self.ledger.has_execution(execution_ref) or self.ledger.has_decision(view.decision_ref):
            return
        self.ledger.record_submitted(execution_ref, view, intent, qty, mode=self.mode)
        order_id = self.broker.place_market_order(
            self.symbol, "BUY" if intent.side == "LONG" else "SELL", qty,
            stop_loss=intent.stop_loss, take_profit=intent.take_profit)
        if order_id is None:
            self.last_error = "broker_rejected"
            return
        self._pending = {"execution_ref": execution_ref, "intent": intent, "qty": qty,
                         "order_id": order_id, "view": view}

    def _process_events(self, events) -> None:
        for ev in events:
            if ev.kind == "fill":
                p = self._pending
                if p is None:
                    self.last_error = "fill_without_pending"
                    continue
                self.ledger.record_filled(p["execution_ref"], ts=ev.ts, price=ev.price,
                                          qty=ev.qty, order_id=ev.order_id or p.get("order_id"))
                self._open = {"execution_ref": p["execution_ref"], "intent": p["intent"]}
                self._pending = None
                pos = self.broker.get_position(self.symbol)
                if pos is not None:
                    # fixed SL/TP (paper already carries SL/TP; live places OCO here)
                    self.exit_policy.protect(self.broker, pos)
            elif ev.kind == "exit":
                ref = (self._open or {}).get("execution_ref") or (self._pending or {}).get("execution_ref")
                if not ref:
                    self.last_error = "exit_without_execution"
                    continue
                self.ledger.record_closed(ref, ts=ev.ts, price=ev.price, qty=ev.qty,
                                          reason=ev.reason, fee=ev.fee, gap_stop=ev.gap_stop,
                                          bars_held=ev.bars_held)
                self._open = None
                self._pending = None
                if self._blocked_reason in ("open",):
                    self._blocked_reason = ""

    def status(self) -> dict:
        return {"symbol": self.symbol, "mode": self.mode, "blocked": self._blocked_reason,
                "pending": (self._pending or {}).get("execution_ref"),
                "open": (self._open or {}).get("execution_ref"),
                "watermark_ts": self._watermark_ts, "last_error": self.last_error,
                "balance_usdt": self.balance_usdt, "cap_usdt": self.cap_usdt,
                "risk_base_usdt": self.risk_base_usdt(),
                "risk_pct_override": self.risk_pct_override}
