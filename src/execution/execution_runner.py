"""ExecutionRunner — generic one-symbol order manager for the new execution core.

Responsibilities: one symbol → at most one execution/position at a time (owner =
execution_ref); consume `DecisionSource`; size with the existing `Executor` math; place
via `Broker`; protect with `ExitPolicy`; record every submitted/fill/close in
`ExecutionLedger`; reconcile broker/ledger at start; never re-enter while pending/open.

Not a replacement for the legacy threaded `LiveRunner` yet: `on_bar`/`run_bars` are
deterministic and used for paper/replay; a live polling/thread wrapper will reuse this
core later. Keep this module free of decision-specific naming.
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
from src.execution.sizing import preview_sizing
from src.utils.run_log import log_event


class ExecutionRunner:
    def __init__(self, symbol: str, *, decision_source: DecisionSource, broker: Broker,
                 exit_policy: ExitPolicy, ledger: ExecutionLedger, mode: str = "paper",
                 balance_usdt: float = 1000.0, cap_usdt: Optional[float] = 100.0,
                 risk_pct_override: Optional[float] = None,
                 executor_cfg: Optional[ExecutorConfig] = None,
                 run_id: Optional[str] = None, flow_id: Optional[str] = None):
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
        self.run_id = run_id
        self.flow_id = flow_id
        self._last_seen_view_ts: Optional[int] = None
        self._last_skip_ref: Optional[str] = None
        self.reconcile_result: Optional[ReconcileResult] = None
        # startup reconciliation: never enter on top of broker truth/ledger mismatch
        self.reconcile()

    def _log(self, event: str, level: Optional[str] = None, **fields) -> None:
        fields = {**fields, "symbol": self.symbol, "run_id": self.run_id, "flow_id": self.flow_id}
        log_event("execution", event, level=level, **{k: v for k, v in fields.items() if v is not None})

    # ── reconciliation ───────────────────────────────────────────
    def reconcile(self) -> ReconcileResult:
        res = reconcile(self.symbol, self.ledger, self.broker)
        self.reconcile_result = res
        self._blocked_reason = "" if res.can_trade else res.status
        if res.execution_ref and res.status == "open":
            self._open = {"execution_ref": res.execution_ref}
        self._log("reconcile", level=(None if res.can_trade else "warn"), status=res.status,
                  can_trade=res.can_trade, execution_ref=res.execution_ref, detail=res.detail)
        return res

    # ── sizing ───────────────────────────────────────────────────
    def sizing(self, intent: OrderIntent):
        return preview_sizing(intent, self.executor_cfg, cap_usdt=self.cap_usdt,
                              balance_usdt=self.balance_usdt,
                              risk_pct_override=self.risk_pct_override)

    def risk_base_usdt(self) -> float:
        """Legacy-compatible sizing base: cap if set, otherwise account equity."""
        if self.cap_usdt is not None and self.cap_usdt > 0:
            return float(self.cap_usdt)
        return float(self.balance_usdt)

    def effective_risk_pct(self, intent: OrderIntent) -> float:
        return float(self.risk_pct_override) if self.risk_pct_override is not None else float(intent.risk_pct)

    def size(self, intent: OrderIntent) -> float:
        return self.sizing(intent).qty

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

    def _has_open_position(self) -> bool:
        return self._open is not None or self.broker.get_position(self.symbol) is not None

    def _cancel_pending(self, reason: str, ts: int) -> bool:
        p = self._pending
        if p is None:
            return True
        try:
            ok = bool(self.broker.cancel_all_symbol_orders(self.symbol))
        except Exception as exc:  # noqa: BLE001
            ok = False
            self._log("error", level="error", reason="cancel_pending_exception",
                      execution_ref=p["execution_ref"], error=str(exc)[:300])
        if not ok:
            self._log("order_cancel_failed", level="warn", execution_ref=p["execution_ref"],
                      reason=reason, error="broker.cancel_all_symbol_orders returned false")
            return False
        self.ledger.record_cancelled(p["execution_ref"], ts=int(ts or 0), reason=reason)
        self._log("order_cancelled", level="warn", execution_ref=p["execution_ref"],
                  decision_ref=(p.get("view").decision_ref if p.get("view") else None),
                  reason=reason, replacement="newer_selected")
        self._pending = None
        return True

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
        bar_ts = self._bar_ts(bar) or 0
        # 1) OPEN position: owner owns the symbol; no new order even on opposite signal.
        if self._has_open_position():
            if self._last_skip_ref != view.decision_ref:
                self._last_skip_ref = view.decision_ref
                self._log("decision_skipped", reason="busy", decision_ref=view.decision_ref,
                          decision_ts=view.ts, open=(self._open or {}).get("execution_ref"),
                          broker_has_position=self.broker.get_position(self.symbol) is not None)
            if self._watermark_ts is None or view.ts > self._watermark_ts:
                self._watermark_ts = view.ts
            return
        if self._blocked_reason:
            if self._last_skip_ref != view.decision_ref:
                self._last_skip_ref = view.decision_ref
                self._log("decision_skipped", level="warn", reason="blocked",
                          blocked=self._blocked_reason, decision_ref=view.decision_ref, decision_ts=view.ts)
            if self._watermark_ts is None or view.ts > self._watermark_ts:
                self._watermark_ts = view.ts
            return
        # 2) PENDING entry (not entered yet): a newer ENTER replaces the pending order;
        #    a HOLD leaves it alone (no new order); same decision is ignored.
        if self._pending is not None:
            if self._watermark_ts is not None and view.ts <= self._watermark_ts:
                return
            if view.intent is None:
                self._watermark_ts = view.ts
                self._last_skip_ref = view.decision_ref
                self._log("decision_skipped", reason="pending_hold", decision_ref=view.decision_ref,
                          decision_ts=view.ts, pending=(self._pending or {}).get("execution_ref"))
                return
            old = self._pending
            if not self._cancel_pending("superseded_by_newer_enter", bar_ts):
                return  # keep old pending; not safe to place another until cancel succeeds
            self._log("pending_replaced", reason="newer_enter", old_execution_ref=old["execution_ref"],
                      new_decision_ref=view.decision_ref, new_decision_ts=view.ts)
            # fall through to submit the new ENTER
        if self._watermark_ts is not None and view.ts <= self._watermark_ts:
            return
        self._last_skip_ref = None
        if view.intent is None:
            self._watermark_ts = view.ts
            self._log("decision_skipped", reason="hold", decision_ref=view.decision_ref, decision_ts=view.ts)
            return
        self._watermark_ts = view.ts
        intent = view.intent
        err = intent.validation_error()
        if err:
            self.last_error = "bad_intent: " + err
            self._log("order_skipped", level="warn", reason="bad_intent", error=err,
                      decision_ref=view.decision_ref, release=intent.release, side=intent.side)
            return
        sp = self.sizing(intent)
        if not sp.ok or sp.qty <= 0:
            self.last_error = "size_zero"
            self._log("order_skipped", level="warn", reason=sp.reason or "size_zero",
                      decision_ref=view.decision_ref, release=intent.release, priority=intent.priority,
                      side=intent.side, qty=0, risk_base_usdt=sp.risk_base_usdt,
                      risk_base_source=sp.risk_base_source, risk_pct=sp.risk_pct_effective,
                      risk_usdt=round(sp.risk_usdt, 8), cap_usdt=sp.notional_cap_usdt,
                      min_order_qty=sp.min_order_qty, entry_ref=intent.entry_ref, stop_loss=intent.stop_loss)
            return
        execution_ref = make_execution_ref(self.symbol, view.decision_ref)
        if self.ledger.has_execution(execution_ref) or self.ledger.has_decision(view.decision_ref):
            self._log("decision_skipped", reason="already_handled", decision_ref=view.decision_ref,
                      execution_ref=execution_ref)
            return
        self.ledger.record_submitted(execution_ref, view, intent, sp.qty, mode=self.mode)
        order_id = self.broker.place_market_order(
            self.symbol, "BUY" if intent.side == "LONG" else "SELL", sp.qty,
            stop_loss=intent.stop_loss, take_profit=intent.take_profit)
        if order_id is None:
            self.last_error = "broker_rejected"
            self._log("order_skipped", level="warn", reason="broker_rejected", execution_ref=execution_ref,
                      decision_ref=view.decision_ref, qty=sp.qty)
            return
        self._pending = {"execution_ref": execution_ref, "intent": intent, "qty": sp.qty,
                         "order_id": order_id, "view": view}
        self._log("order_submitted", execution_ref=execution_ref, decision_ref=view.decision_ref,
                  decision_ts=view.ts, release=intent.release, priority=intent.priority,
                  strategy=intent.strategy, side=intent.side, order_type=intent.order_type,
                  qty=sp.qty, entry_ref=intent.entry_ref, stop_loss=intent.stop_loss,
                  take_profit=intent.take_profit, risk_base_usdt=sp.risk_base_usdt,
                  risk_base_source=sp.risk_base_source, risk_pct=sp.risk_pct_effective,
                  risk_usdt=round(sp.risk_usdt, 8), notional_usdt=round(sp.notional_usdt, 4),
                  order_id=order_id, source_stage=view.source_stage)

    def _process_events(self, events) -> None:
        for ev in events:
            if ev.kind == "fill":
                p = self._pending
                if p is None:
                    self.last_error = "fill_without_pending"
                    self._log("error", level="error", reason="fill_without_pending", price=ev.price,
                              qty=ev.qty, order_id=ev.order_id, event_ts=ev.ts)
                    continue
                if ev.order_id and p.get("order_id") and str(ev.order_id) != str(p["order_id"]):
                    self.last_error = "fill_order_mismatch"
                    self._log("error", level="error", reason="fill_order_mismatch",
                              expected_order_id=p.get("order_id"), event_order_id=ev.order_id,
                              price=ev.price, qty=ev.qty, event_ts=ev.ts)
                    continue
                self.ledger.record_filled(p["execution_ref"], ts=ev.ts, price=ev.price,
                                          qty=ev.qty, order_id=ev.order_id or p.get("order_id"))
                self._open = {"execution_ref": p["execution_ref"], "intent": p["intent"]}
                self._pending = None
                self._log("fill", execution_ref=p["execution_ref"], price=ev.price, qty=ev.qty,
                          order_id=ev.order_id or p.get("order_id"), event_ts=ev.ts)
                pos = self.broker.get_position(self.symbol)
                if pos is not None:
                    # fixed SL/TP (paper already carries SL/TP; live places OCO here)
                    ok = self.exit_policy.protect(self.broker, pos)
                    self.ledger.record_protected(p["execution_ref"], ts=int(ev.ts), ok=bool(ok),
                                                 stop_loss=pos.stop_loss, take_profit=pos.take_profit)
                    self._log("protect", execution_ref=p["execution_ref"], ok=bool(ok),
                              stop_loss=pos.stop_loss, take_profit=pos.take_profit,
                              level=(None if ok else "warn"))
                    if not ok:
                        # live safety: never leave a filled position naked if OCO placement failed
                        try:
                            emergency = bool(self.broker.execute_market_close(self.symbol))
                        except Exception:  # noqa: BLE001
                            emergency = False
                        self.last_error = "protect_failed_emergency_close" if emergency else "protect_failed"
                        self._log("protect_failed_emergency_close" if emergency else "error",
                                  level="error" if not emergency else "warn",
                                  execution_ref=p["execution_ref"], emergency_close=emergency)
            elif ev.kind == "exit":
                ref = (self._open or {}).get("execution_ref") or (self._pending or {}).get("execution_ref")
                if not ref:
                    self.last_error = "exit_without_execution"
                    self._log("error", level="error", reason="exit_without_execution", price=ev.price,
                              qty=ev.qty, event_ts=ev.ts)
                    continue
                self.ledger.record_closed(ref, ts=ev.ts, price=ev.price, qty=ev.qty,
                                          reason=ev.reason, fee=ev.fee, gap_stop=ev.gap_stop,
                                          bars_held=ev.bars_held)
                self._open = None
                self._pending = None
                self._log("exit", execution_ref=ref, exit_reason=ev.reason, price=ev.price,
                          qty=ev.qty, fee=ev.fee, gap_stop=ev.gap_stop, bars_held=ev.bars_held,
                          event_ts=ev.ts)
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
