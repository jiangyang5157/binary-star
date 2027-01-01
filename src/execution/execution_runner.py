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

from dataclasses import replace as _replace
import time
from typing import Any, List, Optional

import requests
from binance.error import ServerError

from src.execution.binance_broker import AmbiguousOrderError, make_client_order_id
from src.execution.brokers import Broker
from src.execution.decision_sources import DecisionSource, DecisionView
from src.execution.exit_policies import ExitPolicy, load_cancel_pending_on_tp_hit
from src.execution.executor import ExecutorConfig, load_executor_config
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger, make_execution_ref
from src.execution.reconciler import ReconcileResult
from src.execution.sizing import preview_sizing
from src.utils.run_log import log_event

_AMBIGUOUS_ORDER_EXC = (
    AmbiguousOrderError,
    ServerError,
    requests.exceptions.RequestException,
    TimeoutError,
    ConnectionError,
    OSError,
)


from src.execution.protocols import accepts_kwarg as _accepts_kwarg


class ExecutionRunner:
    def __init__(self, symbol: str, *, decision_source: DecisionSource, broker: Broker,
                 exit_policy: ExitPolicy, ledger: ExecutionLedger, mode: str = "paper",
                 balance_usdt: float = 1000.0, cap_usdt: Optional[float] = 100.0,
                 risk_pct_override: Optional[float] = None,
                 executor_cfg: Optional[ExecutorConfig] = None,
                 run_id: Optional[str] = None, flow_id: Optional[str] = None,
                 quiet: bool = False, bar_ms: Optional[int] = None,
                 notify_lifecycle: bool = False,
                 cancel_pending_on_tp_hit: Optional[bool] = None,
                 claim_lease_fn=None,
                 has_sibling_peers_fn=None,
                 skip_initial_reconcile: bool = False):
        self.symbol = symbol.upper()
        self.decision_source = decision_source
        self.broker = broker
        self.exit_policy = exit_policy
        self.ledger = ledger
        self.mode = str(mode)
        self.bar_ms = int(bar_ms or getattr(broker, "bar_ms", 0) or 900_000)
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
        # Deterministic replay is dominated by per-bar skip logs; keep audit/ledger writes,
        # but let the callers suppress the execution log stream for speed.
        self.quiet = bool(quiet)
        self.notify_lifecycle = bool(notify_lifecycle)
        self.cancel_pending_on_tp_hit = (
            bool(cancel_pending_on_tp_hit)
            if cancel_pending_on_tp_hit is not None
            else load_cancel_pending_on_tp_hit()
        )
        self._last_seen_view_ts: Optional[int] = None
        self._last_skip_ref: Optional[str] = None
        self.claim_lease_fn = claim_lease_fn
        self.has_sibling_peers_fn = has_sibling_peers_fn
        self.reconcile_result: Optional[ReconcileResult] = None
        # startup reconciliation: never enter on top of broker truth/ledger mismatch
        if not skip_initial_reconcile:
            self.reconcile()

    def _log(self, event: str, level: Optional[str] = None, **fields) -> None:
        if self.quiet:
            return
        fields = {**fields, "symbol": self.symbol, "run_id": self.run_id, "flow_id": self.flow_id}
        log_event("execution", event, level=level, **{k: v for k, v in fields.items() if v is not None})

    # ── reconciliation (delegated to src.execution.runner_reconcile) ──
    def reconcile(self) -> ReconcileResult:
        from src.execution.runner_reconcile import reconcile_runner

        return reconcile_runner(self)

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

    def _flush_paper_partial_exit(self) -> None:
        """Capture any PaperBroker one-shot partial exit into the ledger for the active open owner."""
        if self._open is None:
            return
        pop_pe = getattr(self.broker, "pop_partial_exit", None)
        if not callable(pop_pe):
            return
        pe = pop_pe()
        if isinstance(pe, dict):
            ref = self._open["execution_ref"]
            self.ledger.record_partial_exit(
                ref,
                ts=int(pe.get("ts") or 0),
                price=float(pe.get("price") or 0.0),
                partial_qty=float(pe.get("partial_qty") or pe.get("qty") or 0.0),
                remaining_qty=float(pe.get("remaining_qty") or 0.0),
                new_sl=float(pe.get("new_sl") or 0.0),
                new_tp=float(pe.get("new_tp") or 0.0),
                split_executed=bool(pe.get("split_executed")),
                mode=self.mode,
                order_id=pe.get("order_id"),
            )
            self._open["partial_done"] = True
            self._notify_one_shot(
                ref,
                exec_price=float(pe.get("price") or 0.0),
                partial_qty=float(pe.get("partial_qty") or pe.get("qty") or 0.0),
                remaining_qty=float(pe.get("remaining_qty") or 0.0),
                new_sl=float(pe.get("new_sl") or 0.0),
                new_tp=float(pe.get("new_tp") or 0.0),
                split_executed=bool(pe.get("split_executed")),
                oco_ok=True,
                ts=int(pe.get("ts") or 0),
            )

    def _ledger_state_for(self, execution_ref: str) -> dict:
        try:
            for st in reversed(self.ledger.states()):
                if st.get("execution_ref") == execution_ref:
                    return st
        except Exception:  # noqa: BLE001
            pass
        return {}

    def _notify_fill(self, execution_ref: str, intent, *, price: float, qty: float,
                     fill_ts: Optional[int] = None, protected_ok: bool = True) -> None:
        if not self.notify_lifecycle or self.mode not in ("live", "paper"):
            return
        try:
            from src.notifications.trade_lifecycle_email import notify_order_filled
            sub = self._ledger_state_for(execution_ref).get("submitted") or {}
            side = str(getattr(intent, "side", None) or sub.get("side") or "").upper()
            otype = str(getattr(intent, "order_type", None) or sub.get("order_type") or "")
            intended = (getattr(intent, "limit_price", None) if otype == "limit" else None) or getattr(intent, "entry_ref", None) or sub.get("limit_price") or sub.get("entry_ref")
            sl = getattr(intent, "stop_loss", None) if intent is not None else sub.get("stop_loss")
            tp = getattr(intent, "take_profit", None) if intent is not None else sub.get("take_profit")
            notify_order_filled(
                symbol=self.symbol, mode=self.mode, execution_ref=execution_ref,
                side=side, fill_price=float(price), qty=float(qty), fill_ts=fill_ts,
                intended_entry=float(intended) if intended is not None else None,
                stop_loss=float(sl) if sl is not None else None,
                take_profit=float(tp) if tp is not None else None,
                order_type=otype, protected_ok=protected_ok,
            )
        except Exception as exc:  # noqa: BLE001 - email must never disrupt execution
            self._log("lifecycle_email_error", level="warn", kind="fill",
                      execution_ref=execution_ref, error=str(exc)[:200])

    def _notify_one_shot(self, execution_ref: str, *, exec_price: float, partial_qty: float,
                         remaining_qty: float, new_sl: float, new_tp: float,
                         split_executed: bool, oco_ok: bool = True, ts: Optional[int] = None) -> None:
        if not self.notify_lifecycle or self.mode not in ("live", "paper"):
            return
        try:
            from src.notifications.trade_lifecycle_email import notify_one_shot_triggered
            st = self._ledger_state_for(execution_ref)
            sub = st.get("submitted") or {}
            filled = st.get("filled") or {}
            side = str(sub.get("side") or "").upper()
            entry_px = float(filled.get("price") or sub.get("limit_price") or sub.get("entry_ref") or 0.0)
            if entry_px <= 0 or not side:
                return
            notify_one_shot_triggered(
                symbol=self.symbol, mode=self.mode, execution_ref=execution_ref,
                side=side, entry_price=entry_px, exec_price=float(exec_price),
                partial_qty=float(partial_qty), remaining_qty=float(remaining_qty),
                new_sl=float(new_sl), new_tp=float(new_tp),
                split_executed=bool(split_executed), oco_ok=bool(oco_ok), ts=ts,
            )
        except Exception as exc:  # noqa: BLE001 - email must never disrupt execution
            self._log("lifecycle_email_error", level="warn", kind="one_shot",
                      execution_ref=execution_ref, error=str(exc)[:200])

    def _notify_exit(self, execution_ref: str, *, exit_price: float, exit_qty: float,
                     exit_reason: str, fee: float = 0.0, close_ts: Optional[int] = None,
                     bars_held: Optional[int] = None) -> None:
        if not self.notify_lifecycle or self.mode not in ("live", "paper"):
            return
        try:
            from src.notifications.trade_lifecycle_email import notify_trade_closed
            st = self._ledger_state_for(execution_ref)
            sub = st.get("submitted") or {}
            filled = st.get("filled") or {}
            side = str(sub.get("side") or "").upper()
            entry_px = float(filled.get("price") or sub.get("limit_price") or sub.get("entry_ref") or 0.0)
            sl = sub.get("stop_loss")
            if entry_px <= 0 or not side:
                return
            notify_trade_closed(
                symbol=self.symbol, mode=self.mode, execution_ref=execution_ref,
                side=side, entry_price=entry_px, exit_price=float(exit_price),
                exit_qty=float(exit_qty), exit_reason=str(exit_reason or "closed"),
                fee_usd=float(fee or 0.0),
                stop_loss=float(sl) if sl is not None else None,
                fill_ts=int(filled.get("ts") or 0) or None,
                close_ts=close_ts, bars_held=bars_held,
                partial_exit=st.get("partial_exit"),
            )
        except Exception as exc:  # noqa: BLE001 - email must never disrupt execution
            self._log("lifecycle_email_error", level="warn", kind="closed",
                      execution_ref=execution_ref, error=str(exc)[:200])

    # ── bar/tick processing ──────────────────────────────────────
    def on_bar(self, bar) -> List[Any]:
        self.broker.on_bar(bar)
        events = self.broker.drain_events()
        self._process_events(events)
        self._flush_paper_partial_exit()
        self._expire_pending(self._bar_ts(bar))
        self._invalidate_pending_on_tp(bar)
        # Retry protection if a fill could not be protected immediately (e.g. position/API lag).
        if self._open and self._open.get("needs_protect"):
            self._protect_open(self._open["execution_ref"], self._open.get("intent"), 0)
        # 15s fast-heartbeat one-shot partial TP + breakeven management (Real Live only;
        # Paper Live handles the exact same policy deterministically inside PaperBroker.on_bar).
        if self.mode == "live" and self._open and not self._open.get("needs_protect") and not self._open.get("partial_done"):
            self._manage_open_one_shot(bar)
        self._maybe_enter(bar)
        return events

    def run_bars(self, bars) -> int:
        n = 0
        for bar in bars:
            self.on_bar(bar)
            n += 1
        return n

    def _expire_pending(self, bar_ts: Optional[int]) -> None:
        p = self._pending
        if p is None or p.get("expires_ts") is None or bar_ts is None:
            return
        if int(bar_ts) > int(p["expires_ts"]):
            ok = self._cancel_pending("pending_timeout", int(bar_ts))
            if ok:
                view = p.get("view")
                self._log("pending_timeout", level="warn",
                          execution_ref=p.get("execution_ref"), order_type=p.get("order_type"),
                          decision_ts=(view.ts if view is not None else None),
                          expires_ts=p.get("expires_ts"))

    def _observed_pending_price(self, bar, side: str) -> Optional[float]:
        if self.mode == "live":
            mark_fn = getattr(self.broker, "mark_price", None)
            if callable(mark_fn):
                try:
                    m = float(mark_fn() or 0.0)
                    return m if m > 0 else None
                except Exception:  # noqa: BLE001
                    return None
            return None
        try:
            key = "high" if side == "LONG" else "low"
            v = float(bar[key] if isinstance(bar, dict) else getattr(bar, key))
            return v if v > 0 else None
        except Exception:  # noqa: BLE001
            return None

    def _invalidate_pending_on_tp(self, bar) -> None:
        """Cancel an unfilled LIMIT order if price reaches take_profit before entry fills."""
        if not self.cancel_pending_on_tp_hit:
            return
        p = self._pending
        if p is None or str(p.get("order_type") or "").lower() != "limit":
            return
        if not p.get("tp_invalidation_armed", True):
            return
        intent = p.get("intent")
        if intent is None:
            return
        side = str(getattr(intent, "side", "") or "").upper()
        if side not in ("LONG", "SHORT"):
            return
        try:
            tp = float(getattr(intent, "take_profit"))
        except (TypeError, ValueError):
            return
        if tp <= 0:
            return

        obs_px = self._observed_pending_price(bar, side)
        if obs_px is None or obs_px <= 0:
            return
        hit = (obs_px >= tp) if side == "LONG" else (obs_px <= tp)
        if not hit:
            return
        bar_ts = int(self._bar_ts(bar) or time.time() * 1000)
        ok = self._cancel_pending("pending_tp_invalidated", bar_ts)
        if ok:
            view = p.get("view")
            self._log(
                "pending_tp_invalidated", level="warn",
                execution_ref=p.get("execution_ref"),
                decision_ref=(view.decision_ref if view is not None else None),
                side=side, limit_price=p.get("limit_price"),
                take_profit=tp, observed_price=obs_px,
            )

    def _infer_fill_ts(self, side: str, *, order_id: Optional[str] = None,
                       since_ts: int = 0, fallback_ts: Optional[int] = None) -> int:
        infer = getattr(self.broker, "infer_fill_ts", None)
        if callable(infer):
            try:
                ts = int(infer(self.symbol, side, order_id=order_id, since_ts=since_ts) or 0)
                if ts > 0:
                    return ts
            except Exception:  # noqa: BLE001
                pass
        return int(fallback_ts or time.time() * 1000)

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
        # Cancel/fill race: cancel may have succeeded after the exchange already filled.
        # Never record cancelled when a position exists; adopt it and protect it.
        try:
            pos = self.broker.get_position(self.symbol)
        except Exception as exc:  # noqa: BLE001 - unknown broker state; keep pending for next poll
            self._log("order_cancel_position_check_failed", level="warn",
                      execution_ref=p["execution_ref"], reason=reason, error=str(exc)[:300])
            return False
        if pos is not None:
            ref = p["execution_ref"]; intent = p.get("intent")
            view = p.get("view")
            fill_ts = self._infer_fill_ts(
                pos.side,
                order_id=p.get("order_id"),
                since_ts=int(getattr(view, "ts", 0) or 0),
                fallback_ts=(int(ts) if ts else None),
            )
            sub = (self._ledger_state_for(ref) or {}).get("submitted") or {}
            fill_price = float(
                pos.entry_price
                or p.get("limit_price")
                or getattr(intent, "limit_price", None)
                or getattr(intent, "entry_ref", None)
                or sub.get("limit_price")
                or sub.get("entry_ref")
                or 0.0
            )
            self.ledger.record_filled(ref, ts=fill_ts,
                                      price=fill_price, qty=float(pos.qty),
                                      order_id=p.get("order_id"))
            self._open = {"execution_ref": ref, "intent": intent, "needs_protect": True}
            self._pending = None
            self._log("order_cancel_race_position", level="warn", execution_ref=ref,
                      reason=reason, price=fill_price, qty=float(pos.qty))
            tracker = getattr(self.broker, "track_existing", None)
            if tracker is not None:
                try:
                    pos_for_track = pos if float(pos.entry_price or 0.0) > 0 else (_replace(pos, entry_price=fill_price) if fill_price > 0 else pos)
                    tk_kwargs: dict[str, Any] = {
                        "sl": getattr(intent, "stop_loss", None),
                        "tp": getattr(intent, "take_profit", None),
                    }
                    if _accepts_kwarg(tracker, "entry_order_id"):
                        tk_kwargs["entry_order_id"] = p.get("order_id")
                    tracker(pos_for_track, fill_ts, **tk_kwargs)
                except Exception:  # noqa: BLE001
                    pass
            self._protect_open(ref, intent, fill_ts)
            self._notify_fill(ref, intent, price=fill_price, qty=float(pos.qty),
                              fill_ts=fill_ts, protected_ok=not bool((self._open or {}).get("needs_protect")))
            return False
        # Verify exchange order has executedQty == 0 before recording cancelled (guards fee-trimmed
        # min_order_qty BUY fills that get_position() treats as sub-min dust before tracking).
        coid = p.get("client_order_id")
        resolve_fn = getattr(self.broker, "resolve_submitted_order", None)
        if coid and callable(resolve_fn):
            try:
                ord_status, ord_info = resolve_fn(self.symbol, str(coid))
                if ord_status == "found" and isinstance(ord_info, dict):
                    ex_qty = float(ord_info.get("executedQty") or 0.0)
                    if ex_qty > 0:
                        self._log(
                            "order_cancel_race_executed", level="warn",
                            execution_ref=p["execution_ref"], reason=reason,
                            client_order_id=str(coid), executed_qty=ex_qty,
                            order_status=str(ord_info.get("status") or ""),
                        )
                        return False
            except Exception:  # noqa: BLE001 - fall through when order lookup unavailable
                pass
        # Flat confirmed: now safe to clear broker pending state (P1-4).
        clear_pending = getattr(self.broker, "clear_pending", None)
        if callable(clear_pending):
            try:
                clear_pending()
            except Exception:  # noqa: BLE001
                pass
        view_p = p.get("view")
        self.ledger.record_cancelled(p["execution_ref"], ts=int(ts or 0), reason=reason)
        self._log("order_cancelled", level="warn", execution_ref=p["execution_ref"],
                  decision_ref=(view_p.decision_ref if view_p is not None else None),
                  reason=reason,
                  replacement=("newer_selected" if reason == "superseded_by_newer_enter" else None))
        self._pending = None
        return True

    def cancel_pending_for_stop(self) -> bool:
        """Cancel an unfilled entry after the loop thread is quiescent (Stop path)."""
        return self._cancel_pending("loop_stopped_pending_cancel", int(time.time() * 1000))

    def _bar_ts(self, bar) -> Optional[int]:
        try:
            return int(bar["open_time"] if isinstance(bar, dict) else getattr(bar, "open_time"))
        except Exception:  # noqa: BLE001
            return None

    def _adopt_submitted_position(self) -> bool:
        from src.execution.runner_reconcile import adopt_submitted_position

        return adopt_submitted_position(self)

    def _maybe_enter(self, bar) -> None:
        if self._open is None and self._pending is None:
            self._adopt_submitted_position()
            if self._open is None and self._pending is None and self.ledger.open_state() is not None:
                self._log("decision_skipped", level="warn", reason="unresolved_submitted_owner",
                          execution_ref=(self.ledger.open_state() or {}).get("execution_ref"))
                return
        lat_kw: dict[str, Any] = {"as_of": self._bar_ts(bar)}
        if self.mode == "live" and _accepts_kwarg(self.decision_source.latest, "now_ms"):
            lat_kw["now_ms"] = int(self._bar_ts(bar) or time.time() * 1000)
        view: Optional[DecisionView] = self.decision_source.latest(self.symbol, **lat_kw)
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
        # 2) Gate freshness + HOLD check before touching any resting pending order.
        if self._watermark_ts is not None and view.ts <= self._watermark_ts:
            return
        if view.intent is None:
            self._watermark_ts = view.ts
            if self._pending is not None:
                self._last_skip_ref = view.decision_ref
                self._log("decision_skipped", reason="pending_hold", decision_ref=view.decision_ref,
                          decision_ts=view.ts, pending=(self._pending or {}).get("execution_ref"))
            else:
                self._last_skip_ref = None
                self._log("decision_skipped", reason="hold", decision_ref=view.decision_ref, decision_ts=view.ts)
            return
        self._last_skip_ref = None
        intent = view.intent
        err = intent.validation_error()
        if err:
            self._watermark_ts = view.ts
            self.last_error = "bad_intent: " + err
            self._log("order_skipped", level="warn", reason="bad_intent", error=err,
                      decision_ref=view.decision_ref, release=intent.release, side=intent.side,
                      kept_pending=(self._pending or {}).get("execution_ref"))
            return
        expires_ts = None
        limit_price = None
        if intent.order_type == "limit":
            limit_price = float(intent.limit_price if intent.limit_price is not None else intent.entry_ref)
            # P1-3: Real Live compares against wall-clock `now`, so anchor expiry to bar cutoff
            # (view.ts + bar_ms); Paper compares bar open_time directly.
            anchor_ts = int(view.ts) + (self.bar_ms if self.mode == "live" else 0)
            expires_ts = anchor_ts + int(intent.pending_timeout_min) * 60_000
            if self.mode == "live" and bar_ts > 0 and bar_ts >= expires_ts:
                self._watermark_ts = view.ts
                self.last_error = "limit_expired"
                self._log("order_skipped", level="warn", reason="limit_expired",
                          decision_ref=view.decision_ref, decision_ts=view.ts,
                          expires_ts=expires_ts, bar_ts=bar_ts,
                          kept_pending=(self._pending or {}).get("execution_ref"))
                return
        # Validate sizing, price-band preflight, and idempotency BEFORE cancelling any
        # existing pending order so an unexecutable new intent never destroys a good resting order.
        sp = self.sizing(intent)
        if not sp.ok or sp.qty <= 0:
            self._watermark_ts = view.ts
            self.last_error = "size_zero"
            self._log("order_skipped", level="warn", reason=sp.reason or "size_zero",
                      decision_ref=view.decision_ref, release=intent.release, priority=intent.priority,
                      side=intent.side, qty=0, risk_base_usdt=sp.risk_base_usdt,
                      risk_base_source=sp.risk_base_source, risk_pct=sp.risk_pct_effective,
                      risk_usdt=round(sp.risk_usdt, 8), cap_usdt=sp.notional_cap_usdt,
                      min_order_qty=sp.min_order_qty, entry_ref=intent.entry_ref, stop_loss=intent.stop_loss,
                      kept_pending=(self._pending or {}).get("execution_ref"))
            return
        # Fail-closed price-band preflight (Binance PERCENT_PRICE_BY_SIDE): catch a
        # predictably rejected OCO *before* cancelling an existing pending order or entering.
        # Transient preflight errors must NOT advance _watermark_ts so next tick can retry.
        preflight = getattr(self.broker, "preflight_order", None)
        if callable(preflight):
            pf_transient = False
            try:
                pf_ok, pf_reason = preflight(intent)
            except Exception as exc:  # noqa: BLE001 - transient error -> retry next tick
                pf_ok, pf_reason, pf_transient = False, f"price_band_preflight_error: {exc}", True
            if not pf_ok:
                rs = str(pf_reason)
                if not pf_transient and not any(tok in rs for tok in ("_error", "unavailable")):
                    self._watermark_ts = view.ts
                self.last_error = "price_band_preflight"
                self._log("order_skipped", level="warn", reason="price_band_preflight",
                          detail=rs, decision_ref=view.decision_ref,
                          release=intent.release, side=intent.side, qty=sp.qty,
                          stop_loss=intent.stop_loss, take_profit=intent.take_profit,
                          limit_price=intent.limit_price, entry_ref=intent.entry_ref,
                          kept_pending=(self._pending or {}).get("execution_ref"))
                return
        execution_ref = make_execution_ref(self.symbol, view.decision_ref)
        if self.ledger.has_execution(execution_ref) or self.ledger.has_decision(view.decision_ref):
            self._watermark_ts = view.ts
            self._log("decision_skipped", reason="already_handled", decision_ref=view.decision_ref,
                      execution_ref=execution_ref)
            return
        # 2b) Multi-timeframe dynamic lease claim: atomically win the active trade slot
        #     BEFORE touching any exchange orders or writing to ledger.
        if callable(self.claim_lease_fn):
            lease_ok, lease_holder = self.claim_lease_fn()
            if not lease_ok:
                self._watermark_ts = view.ts
                self.last_error = f"lease_held_by_other_profile:{lease_holder or 'other'}"
                self._log("order_skipped", level="warn", reason="lease_held_by_other_profile",
                          holder=lease_holder, decision_ref=view.decision_ref, decision_ts=view.ts)
                return
        # 3) Safe pending-order replacement (own resting pending + external exchange open orders):
        #    only cancel now that the new intent is validated, sized, and preflight-approved.
        replaced_any = False
        if self._pending is not None:
            old = self._pending
            if not self._cancel_pending("superseded_by_newer_enter", bar_ts):
                return  # keep old pending; not safe to place another until cancel succeeds
            replaced_any = True
            self._log("pending_replaced", reason="newer_enter", old_execution_ref=old["execution_ref"],
                      old_order_type=old.get("order_type"),
                      new_decision_ref=view.decision_ref, new_decision_ts=view.ts)
        open_count_fn = getattr(self.broker, "open_order_count", None)
        if callable(open_count_fn):
            try:
                ext_n = int(open_count_fn(self.symbol) or 0)
            except Exception as exc:  # noqa: BLE001 - fail closed without advancing watermark
                self.last_error = f"open_orders_check_failed: {exc}"
                self._log("order_skipped", level="warn", reason="open_orders_check_failed",
                          error=str(exc)[:200], decision_ref=view.decision_ref)
                return
            if ext_n > 0:
                if self._pending is None and callable(self.has_sibling_peers_fn) and self.has_sibling_peers_fn():
                    # Fail closed when another timeframe profile is active on this symbol:
                    # never cancel resting orders that may belong to a sibling process.
                    self.last_error = "external_orders_while_peer_active"
                    self._log("order_skipped", level="warn", reason="external_orders_while_peer_active",
                              external_orders=ext_n, decision_ref=view.decision_ref)
                    return
                if not bool(self.broker.cancel_all_symbol_orders(self.symbol)):
                    self.last_error = "external_pending_cancel_failed"
                    self._log("order_skipped", level="warn", reason="external_pending_cancel_failed",
                              external_orders=ext_n, decision_ref=view.decision_ref)
                    return
                replaced_any = True
                self._log("external_pending_replaced", level="warn", external_orders=ext_n,
                          decision_ref=view.decision_ref, decision_ts=view.ts)
        if replaced_any:
            # Atomic post-cancel re-check: abort if the old order filled during the cancel window
            # or if open orders remain on the exchange.
            if self._has_open_position():
                self._watermark_ts = view.ts
                self.last_error = "filled_during_cancel_race"
                self._log("order_skipped", level="warn", reason="filled_during_cancel_race",
                          decision_ref=view.decision_ref, decision_ts=view.ts)
                return
            if callable(open_count_fn):
                try:
                    rem = int(open_count_fn(self.symbol) or 0)
                except Exception as exc:  # noqa: BLE001
                    self.last_error = f"post_cancel_open_orders_failed: {exc}"
                    self._log("order_skipped", level="warn", reason="post_cancel_open_orders_failed",
                              error=str(exc)[:200], decision_ref=view.decision_ref)
                    return
                if rem > 0:
                    self.last_error = "open_orders_remain_after_cancel"
                    self._log("order_skipped", level="warn", reason="open_orders_remain_after_cancel",
                              remaining_orders=rem, decision_ref=view.decision_ref)
                    return
        self._watermark_ts = view.ts
        self.ledger.record_submitted(execution_ref, view, intent, sp.qty, mode=self.mode)
        bside = "BUY" if intent.side == "LONG" else "SELL"
        client_order_id = make_client_order_id(execution_ref)
        try:
            if intent.order_type == "limit":
                assert limit_price is not None
                limit_kwargs: dict[str, Any] = {
                    "stop_loss": intent.stop_loss,
                    "take_profit": intent.take_profit,
                    "expires_ts": expires_ts,
                }
                if client_order_id and _accepts_kwarg(self.broker.place_limit_order, "client_order_id"):
                    limit_kwargs["client_order_id"] = client_order_id
                order_id = self.broker.place_limit_order(
                    self.symbol, bside, sp.qty, limit_price, **limit_kwargs)
            else:
                mkt_kwargs: dict[str, Any] = {
                    "stop_loss": intent.stop_loss,
                    "take_profit": intent.take_profit,
                }
                if client_order_id and _accepts_kwarg(self.broker.place_market_order, "client_order_id"):
                    mkt_kwargs["client_order_id"] = client_order_id
                order_id = self.broker.place_market_order(
                    self.symbol, bside, sp.qty, **mkt_kwargs)
        except _AMBIGUOUS_ORDER_EXC as exc:
            # P0-4: Do NOT mark ledger cancelled on ambiguous network/5xx timeout!
            # The exchange may have accepted/filled the order; adopt immediately if open,
            # otherwise leave ledger `submitted` for _adopt_submitted_position() / reconcile().
            self.last_error = "broker_ambiguous_error"
            self._log("order_submission_ambiguous", level="error", reason="broker_ambiguous_error",
                      execution_ref=execution_ref, decision_ref=view.decision_ref,
                      client_order_id=client_order_id, qty=sp.qty, order_type=intent.order_type,
                      detail=str(exc)[:160])
            self._adopt_submitted_position()
            return
        except Exception as exc:  # noqa: BLE001 - definite local/client error: close ledger entry
            self.last_error = "broker_error"
            self._record_entry_failure(execution_ref, reason="broker_error")
            self._log("order_skipped", level="warn", reason="broker_error", execution_ref=execution_ref,
                      decision_ref=view.decision_ref, qty=sp.qty, order_type=intent.order_type,
                      detail=str(exc)[:160])
            return
        if order_id is None:
            broker_client = getattr(self.broker, "client", None)
            err_detail = str(getattr(broker_client, "_last_order_error", "") or "").strip()
            self.last_error = f"broker_rejected: {err_detail}"[:200] if err_detail else "broker_rejected"
            self._record_entry_failure(execution_ref, reason="broker_rejected")
            self._log("order_skipped", level="warn", reason="broker_rejected", execution_ref=execution_ref,
                      decision_ref=view.decision_ref, qty=sp.qty, order_type=intent.order_type,
                      detail=err_detail[:160])
            if self.notify_lifecycle:
                try:
                    from src.notifications.trade_lifecycle_email import notify_order_rejected
                    notify_order_rejected(
                        symbol=self.symbol,
                        mode=self.mode,
                        execution_ref=execution_ref,
                        side=intent.side,
                        order_type=intent.order_type,
                        qty=float(sp.qty),
                        price=float(intent.limit_price if intent.order_type == "limit" and intent.limit_price else intent.entry_ref),
                        stop_loss=float(intent.stop_loss) if intent.stop_loss is not None else None,
                        take_profit=float(intent.take_profit) if intent.take_profit is not None else None,
                        exec_symbol=str(getattr(self.broker, "exec_symbol", self.symbol) or self.symbol),
                        error_detail=err_detail or "broker_rejected",
                        ts_ms=int(time.time() * 1000),
                    )
                except Exception as exc:  # noqa: BLE001 - best-effort notification
                    self._log("lifecycle_email_error", level="warn", kind="rejected",
                              execution_ref=execution_ref, error=str(exc)[:160])
            return
        # Only arm pre-fill TP invalidation if current market price is NOT already past TP at submission
        # (protects deep-pullback bounce orders like ref=100, limit=80, tp=90 from immediate self-cancel).
        tp_invalidation_armed = False
        if intent.order_type == "limit" and self.cancel_pending_on_tp_hit:
            if self.mode == "live":
                init_px = self._observed_pending_price(bar, intent.side)
            else:
                try:
                    c_v = float(bar["close"] if isinstance(bar, dict) else getattr(bar, "close"))
                    init_px = c_v if c_v > 0 else None
                except Exception:  # noqa: BLE001
                    init_px = None
            if init_px is None or init_px <= 0:
                init_px = float(intent.entry_ref)
            tp_v = float(intent.take_profit)
            tp_invalidation_armed = (init_px < tp_v) if intent.side == "LONG" else (init_px > tp_v)
        self._pending = {"execution_ref": execution_ref, "intent": intent, "qty": sp.qty,
                         "order_id": order_id, "view": view,
                         "order_type": intent.order_type, "limit_price": limit_price,
                         "pending_timeout_min": int(intent.pending_timeout_min or 0),
                         "expires_ts": expires_ts, "client_order_id": client_order_id,
                         "tp_invalidation_armed": tp_invalidation_armed}
        self._log("order_submitted", execution_ref=execution_ref, decision_ref=view.decision_ref,
                  decision_ts=view.ts, release=intent.release, priority=intent.priority,
                  strategy=intent.strategy, side=intent.side, order_type=intent.order_type,
                  qty=sp.qty, entry_ref=intent.entry_ref, limit_price=limit_price,
                  pending_timeout_min=int(intent.pending_timeout_min or 0), expires_ts=expires_ts,
                  stop_loss=intent.stop_loss,
                  take_profit=intent.take_profit, risk_base_usdt=sp.risk_base_usdt,
                  risk_base_source=sp.risk_base_source, risk_pct=sp.risk_pct_effective,
                  risk_usdt=round(sp.risk_usdt, 8), notional_usdt=round(sp.notional_usdt, 4),
                  order_id=order_id, client_order_id=client_order_id, source_stage=view.source_stage)
        # P1-2: Live MARKET orders fill immediately on Binance; poll fill + place OCO right away
        # instead of leaving the position unprotected until the next 15s tick.
        if intent.order_type == "market" and self.mode == "live":
            try:
                self.broker.on_bar(bar)
                immediate_events = self.broker.drain_events()
                if immediate_events:
                    self._process_events(immediate_events)
            except Exception as exc:  # noqa: BLE001 - retry cleanly on next tick
                self._log("market_immediate_poll_warn", level="warn", execution_ref=execution_ref,
                          order_id=order_id, detail=str(exc)[:160])

    def _record_entry_failure(self, execution_ref: str, *, reason: str) -> None:
        """Close a submitted-but-never-accepted entry so it cannot become a zombie ledger owner."""
        try:
            self.ledger.record_cancelled(execution_ref, ts=int(time.time() * 1000), reason=reason)
        except Exception as exc:  # noqa: BLE001 - never mask the original broker failure
            self._log("error", level="error", reason="entry_failure_record_failed",
                      execution_ref=execution_ref, detail=str(exc)[:160])

    def _protect_open(self, ref: str, intent, event_ts: Optional[int] = None) -> None:
        """Place OCO for an open fill; on failure emergency-close and record every attempt."""
        try:
            pos = self.broker.get_position(self.symbol)
        except Exception:  # noqa: BLE001 - exchange state unknown; retry next tick
            return
        if pos is None:
            return
        st_open = self.ledger.open_state() or {}
        sub_open = st_open.get("submitted") or {}
        expected_side = str(
            (getattr(intent, "side", None) if intent is not None else None)
            or sub_open.get("side")
            or ""
        ).upper()
        if expected_side and str(pos.side or "").upper() != expected_side:
            self._blocked_reason = "side_mismatch"
            self.last_error = "side_mismatch"
            self._log("protect_side_mismatch", level="error", execution_ref=ref,
                      expected_side=expected_side, actual_side=pos.side, qty=float(pos.qty))
            if self._open and self._open.get("execution_ref") == ref:
                self._open["needs_protect"] = False
            return
        # Honor intent / ledger bracket fallback if broker Position lost stop_loss/take_profit.
        if pos.stop_loss is None or pos.take_profit is None:
            fb_sl = getattr(intent, "stop_loss", None) if intent is not None else None
            fb_tp = getattr(intent, "take_profit", None) if intent is not None else None
            if fb_sl is None or fb_tp is None:
                pe_open = st_open.get("partial_exit") if isinstance(st_open.get("partial_exit"), dict) else None
                if fb_sl is None:
                    fb_sl = (pe_open.get("new_sl") if pe_open else None) or sub_open.get("stop_loss")
                if fb_tp is None:
                    fb_tp = (pe_open.get("new_tp") if pe_open else None) or sub_open.get("take_profit")
            if pos.stop_loss is None and fb_sl is not None:
                pos = _replace(pos, stop_loss=float(fb_sl))
            if pos.take_profit is None and fb_tp is not None:
                pos = _replace(pos, take_profit=float(fb_tp))
        ts = int(event_ts or time.time() * 1000)
        checker = getattr(self.broker, "has_active_exit_orders", None)
        if callable(checker):
            try:
                existing = bool(checker(self.symbol, "SELL" if pos.side == "LONG" else "BUY", pos.qty))
            except Exception as exc:  # noqa: BLE001 - cannot verify; do not risk a duplicate OCO
                self.last_error = "protect_check_failed"
                self._log("error", level="warn", reason="protect_check_failed",
                          execution_ref=ref, detail=str(exc)[:160])
                if self._open and self._open.get("execution_ref") == ref:
                    self._open["needs_protect"] = True
                return
            if existing:
                # OCO already accepted on the exchange; just repair local evidence.
                self.ledger.record_protected(ref, ts=ts, ok=True,
                                              stop_loss=pos.stop_loss, take_profit=pos.take_profit)
                self._log("protect_existing", execution_ref=ref,
                          stop_loss=pos.stop_loss, take_profit=pos.take_profit)
                if self._open and self._open.get("execution_ref") == ref:
                    self._open["needs_protect"] = False
                return
        ok = bool(self.exit_policy.protect(self.broker, pos))
        self.ledger.record_protected(ref, ts=ts, ok=ok, stop_loss=pos.stop_loss, take_profit=pos.take_profit)
        self._log("protect", execution_ref=ref, ok=ok, stop_loss=pos.stop_loss, take_profit=pos.take_profit,
                  level=(None if ok else "warn"))
        emergency = False
        if not ok:
            # P1-5: Cancel any open/resting orders FIRST to free locked balance before emergency close.
            try:
                self.broker.cancel_all_symbol_orders(self.symbol)
            except Exception:  # noqa: BLE001
                pass
            try:
                emergency = bool(self.broker.execute_market_close(self.symbol))
            except Exception:  # noqa: BLE001
                emergency = False
            self.last_error = "protect_failed_emergency_close" if emergency else "protect_failed"
            self._log("protect_failed_emergency_close" if emergency else "error",
                      level="error" if not emergency else "warn",
                      execution_ref=ref, emergency_close=emergency)
        if self._open and self._open.get("execution_ref") == ref:
            # Retry only when both OCO and emergency close failed; otherwise wait for exit poll.
            self._open["needs_protect"] = bool(not ok and not emergency)

    def _manage_open_one_shot(self, bar) -> None:
        """Real Live 15s fast-heartbeat one-shot partial TP + breakeven + runner OCO."""
        from src.execution.one_shot_manager import manage_open_one_shot

        manage_open_one_shot(self, bar)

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
                self._open = {"execution_ref": p["execution_ref"], "intent": p["intent"],
                              "needs_protect": True}
                self._pending = None
                self._log("fill", execution_ref=p["execution_ref"], price=ev.price, qty=ev.qty,
                          order_id=ev.order_id or p.get("order_id"), event_ts=ev.ts)
                # fixed SL/TP (paper already carries SL/TP; live places OCO here).
                # _protect_open retries on subsequent ticks if position/API is not ready yet.
                self._protect_open(p["execution_ref"], p["intent"], ev.ts)
                self._notify_fill(
                    p["execution_ref"], p["intent"], price=float(ev.price), qty=float(ev.qty),
                    fill_ts=ev.ts, protected_ok=not bool((self._open or {}).get("needs_protect")),
                )
            elif ev.kind == "exit":
                self._flush_paper_partial_exit()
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
                self._notify_exit(
                    ref, exit_price=float(ev.price), exit_qty=float(ev.qty),
                    exit_reason=str(ev.reason or "closed"), fee=float(ev.fee or 0.0),
                    close_ts=ev.ts, bars_held=ev.bars_held,
                )
                if self._blocked_reason in ("open",):
                    self._blocked_reason = ""
            elif ev.kind == "cancelled":
                p = self._pending
                if p is None:
                    continue
                if ev.order_id and p.get("order_id") and str(ev.order_id) != str(p["order_id"]):
                    continue
                ref = p["execution_ref"]
                self.ledger.record_cancelled(ref, ts=int(ev.ts or time.time() * 1000),
                                             reason=ev.reason or "exchange_cancelled")
                self._pending = None
                self._log("order_cancelled", level="warn", execution_ref=ref,
                          order_id=ev.order_id or p.get("order_id"),
                          reason=ev.reason or "exchange_cancelled")

    def status(self) -> dict:
        return {"symbol": self.symbol, "mode": self.mode, "blocked": self._blocked_reason,
                "pending": (self._pending or {}).get("execution_ref"),
                "open": (self._open or {}).get("execution_ref"),
                "watermark_ts": self._watermark_ts, "last_error": self.last_error,
                "balance_usdt": self.balance_usdt, "cap_usdt": self.cap_usdt,
                "risk_base_usdt": self.risk_base_usdt(),
                "risk_pct_override": self.risk_pct_override}
