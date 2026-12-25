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

import inspect
import time
from typing import Any, List, Optional

import requests
from binance.error import ClientError, ServerError

from src.execution.binance_broker import AmbiguousOrderError, make_client_order_id
from src.execution.brokers import Broker, Position
from src.execution.decision_sources import DecisionSource, DecisionView
from src.execution.exit_policies import ExitPolicy
from src.execution.executor import ExecutorConfig, load_executor_config, target_qty
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger, make_execution_ref
from src.execution.reconciler import ReconcileResult, reconcile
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


def _accepts_kwarg(fn: Any, name: str) -> bool:
    try:
        sig = inspect.signature(fn)
        return name in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
    except (TypeError, ValueError):
        return False


class ExecutionRunner:
    def __init__(self, symbol: str, *, decision_source: DecisionSource, broker: Broker,
                 exit_policy: ExitPolicy, ledger: ExecutionLedger, mode: str = "paper",
                 balance_usdt: float = 1000.0, cap_usdt: Optional[float] = 100.0,
                 risk_pct_override: Optional[float] = None,
                 executor_cfg: Optional[ExecutorConfig] = None,
                 run_id: Optional[str] = None, flow_id: Optional[str] = None,
                 quiet: bool = False, bar_ms: Optional[int] = None):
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
        self._last_seen_view_ts: Optional[int] = None
        self._last_skip_ref: Optional[str] = None
        self.reconcile_result: Optional[ReconcileResult] = None
        # startup reconciliation: never enter on top of broker truth/ledger mismatch
        self.reconcile()

    def _log(self, event: str, level: Optional[str] = None, **fields) -> None:
        if self.quiet:
            return
        fields = {**fields, "symbol": self.symbol, "run_id": self.run_id, "flow_id": self.flow_id}
        log_event("execution", event, level=level, **{k: v for k, v in fields.items() if v is not None})

    # ── reconciliation ───────────────────────────────────────────
    def reconcile(self) -> ReconcileResult:
        res = reconcile(self.symbol, self.ledger, self.broker)
        # Restart safety for unfilled entries (especially resting limit orders):
        # broker flat + ledger submitted/un-filled would otherwise block forever while
        # an exchange-side order may still be live. Cancel open orders, mark the owner
        # cancelled, then re-reconcile. Never auto-resume an old entry.
        if res.status == "pending":
            st = self.ledger.open_state() or {}
            if st.get("submitted") and not st.get("filled"):
                ref = st.get("execution_ref")
                try:
                    ok = bool(self.broker.cancel_all_symbol_orders(self.symbol))
                except Exception:  # noqa: BLE001
                    ok = False
                if ok:
                    try:
                        pos_after = self.broker.get_position(self.symbol)
                    except Exception:  # noqa: BLE001
                        pos_after = None
                        ok = False
                    if ok and pos_after is None:
                        clear_pending = getattr(self.broker, "clear_pending", None)
                        if callable(clear_pending):
                            clear_pending()
                        self.ledger.record_cancelled(ref, ts=int(time.time() * 1000),
                                                     reason="restart_pending_cleanup")
                        self._log("order_cancelled", level="warn", execution_ref=ref,
                                  reason="restart_pending_cleanup")
                    res = reconcile(self.symbol, self.ledger, self.broker)
                if not ok:
                    self._log("order_cancel_failed", level="warn", execution_ref=ref,
                              reason="restart_pending_cleanup")
        # A fill may happen while the loop is down: broker position exists but the
        # ledger only has `submitted`. Promote it to filled before hydrating ownership.
        if res.status == "open" and res.execution_ref and res.position is not None:
            st = self.ledger.open_state() or {}
            if st.get("submitted") and not st.get("filled"):
                sub = st.get("submitted") or {}
                fill_ts = self._infer_fill_ts(
                    res.position.side,
                    order_id=sub.get("order_id"),
                    since_ts=int(sub.get("ts") or 0),
                )
                self.ledger.record_filled(
                    res.execution_ref, ts=fill_ts,
                    price=float(res.position.entry_price), qty=float(res.position.qty),
                    order_id=sub.get("order_id"))
                self._log("reconcile_filled_owner", level="warn",
                          execution_ref=res.execution_ref, price=float(res.position.entry_price),
                          qty=float(res.position.qty))
        # Position + ledger owner both exist, but the position closed while the loop
        # was down. Rebuild the exit from broker trades so the trade is not lost and
        # the loop is not blocked by stale `missing_position` forever.
        if res.status == "missing_position":
            st = self.ledger.open_state() or {}
            sub = st.get("submitted") or {}
            filled = st.get("filled") or {}
            pe = st.get("partial_exit") or None
            ref = st.get("execution_ref") or res.execution_ref
            recover = getattr(self.broker, "recover_exit_event", None)
            if callable(recover) and ref and filled:
                try:
                    eff_sl = (pe.get("new_sl") if isinstance(pe, dict) else None) or sub.get("stop_loss")
                    eff_tp = (pe.get("new_tp") if isinstance(pe, dict) else None) or sub.get("take_profit")
                    pos = Position(self.symbol, str(sub.get("side") or "LONG"),
                                   float(filled.get("qty") or sub.get("qty") or 0.0),
                                   float(filled.get("price") or 0.0),
                                   eff_sl, eff_tp)
                    rec_kwargs: dict[str, Any] = {}
                    if _accepts_kwarg(recover, "partial_done"):
                        rec_kwargs["partial_done"] = isinstance(pe, dict)
                    if _accepts_kwarg(recover, "partial_order_id"):
                        rec_kwargs["partial_order_id"] = (pe.get("order_id") if isinstance(pe, dict) else None)
                    ev = recover(pos, int(filled.get("ts") or 0), **rec_kwargs)
                    if ev is not None:
                        self.ledger.record_closed(ref, ts=ev.ts, price=ev.price, qty=ev.qty,
                                                  reason=ev.reason, fee=ev.fee,
                                                  gap_stop=ev.gap_stop, bars_held=ev.bars_held)
                        self._log("reconcile_closed_from_trades", level="warn",
                                  execution_ref=ref, price=ev.price, qty=ev.qty,
                                  reason=ev.reason, fee=ev.fee)
                        res = reconcile(self.symbol, self.ledger, self.broker)
                except Exception as exc:  # noqa: BLE001 - keep blocked if reconstruction is uncertain
                    self._log("error", level="warn", reason="reconcile_recovery_failed",
                              execution_ref=ref, detail=str(exc)[:160])
        self.reconcile_result = res
        self._blocked_reason = "" if res.can_trade else res.status
        if res.execution_ref and res.status == "open":
            self._open = {"execution_ref": res.execution_ref}
            # Hydrate broker tracked state from ledger so restart exit reconciliation only reads
            # trades since the real fill (not all historical symbol trades), and preserve one-shot
            # partial_exit state so a restart never fires partial TP a second time.
            try:
                st = self.ledger.open_state() or {}
                filled = st.get("filled") or {}
                sub = st.get("submitted") or {}
                pe = st.get("partial_exit") or None
                tracker = getattr(self.broker, "track_existing", None)
                fill_ts = int(filled.get("ts") or sub.get("ts") or 0)
                eff_sl = (pe.get("new_sl") if isinstance(pe, dict) else None) or sub.get("stop_loss")
                eff_tp = (pe.get("new_tp") if isinstance(pe, dict) else None) or sub.get("take_profit")
                if isinstance(pe, dict):
                    self._open["partial_done"] = True
                if tracker is not None and res.position is not None:
                    tk_kwargs: dict[str, Any] = {"sl": eff_sl, "tp": eff_tp}
                    if _accepts_kwarg(tracker, "partial_done"):
                        tk_kwargs["partial_done"] = isinstance(pe, dict)
                        tk_kwargs["partial_ts"] = int((pe or {}).get("ts") or 0)
                    if _accepts_kwarg(tracker, "entry_order_id"):
                        tk_kwargs["entry_order_id"] = filled.get("order_id")
                    if _accepts_kwarg(tracker, "partial_order_id"):
                        tk_kwargs["partial_order_id"] = (pe.get("order_id") if isinstance(pe, dict) else None)
                    tracker(res.position, fill_ts, **tk_kwargs)
                needs_protect = not (st.get("protected") or {}).get("ok")
                if not needs_protect and self.mode == "live" and res.position is not None:
                    checker = getattr(self.broker, "has_active_exit_orders", None)
                    if callable(checker):
                        exit_side = "SELL" if str(res.position.side).upper() == "LONG" else "BUY"
                        try:
                            if not bool(checker(self.symbol, exit_side, float(res.position.qty))):
                                needs_protect = True
                                self._log("reconcile_missing_exit_orders", level="warn",
                                          execution_ref=res.execution_ref, side=res.position.side,
                                          qty=float(res.position.qty))
                        except Exception as exc:  # noqa: BLE001 - fail closed; _protect_open re-checks safely
                            needs_protect = True
                            self._log("reconcile_exit_orders_check_failed", level="warn",
                                      execution_ref=res.execution_ref, detail=str(exc)[:160])
                if needs_protect:
                    # Crash between fill and OCO / failed protect / missing exchange OCO: re-establish protection on next bar.
                    self._open["needs_protect"] = True
            except Exception:  # noqa: BLE001 - never block reconcile; will be retried/logged
                self._log("error", level="warn", reason="track_existing_failed")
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
        # Capture any paper-broker one-shot partial exit into the ledger before processing exit events
        # so Paper Live audits preserve two-leg partial TP details without altering drain_events().
        if self._open is not None:
            pop_pe = getattr(self.broker, "pop_partial_exit", None)
            if callable(pop_pe):
                pe = pop_pe()
                if isinstance(pe, dict):
                    self.ledger.record_partial_exit(
                        self._open["execution_ref"],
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
        self._process_events(events)
        self._expire_pending(self._bar_ts(bar))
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
                self._log("pending_timeout", level="warn",
                          execution_ref=p.get("execution_ref"), order_type=p.get("order_type"),
                          decision_ts=(p.get("view").ts if p.get("view") else None),
                          expires_ts=p.get("expires_ts"))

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
            self.ledger.record_filled(ref, ts=fill_ts,
                                      price=float(pos.entry_price), qty=float(pos.qty),
                                      order_id=p.get("order_id"))
            self._open = {"execution_ref": ref, "intent": intent, "needs_protect": True}
            self._pending = None
            self._log("order_cancel_race_position", level="warn", execution_ref=ref,
                      reason=reason, price=float(pos.entry_price), qty=float(pos.qty))
            tracker = getattr(self.broker, "track_existing", None)
            if tracker is not None:
                try:
                    tk_kwargs: dict[str, Any] = {
                        "sl": getattr(intent, "stop_loss", None),
                        "tp": getattr(intent, "take_profit", None),
                    }
                    if _accepts_kwarg(tracker, "entry_order_id"):
                        tk_kwargs["entry_order_id"] = p.get("order_id")
                    tracker(pos, fill_ts, **tk_kwargs)
                except Exception:  # noqa: BLE001
                    pass
            self._protect_open(ref, intent, fill_ts)
            return False
        # Flat confirmed: now safe to clear broker pending state (P1-4).
        clear_pending = getattr(self.broker, "clear_pending", None)
        if callable(clear_pending):
            try:
                clear_pending()
            except Exception:  # noqa: BLE001
                pass
        self.ledger.record_cancelled(p["execution_ref"], ts=int(ts or 0), reason=reason)
        self._log("order_cancelled", level="warn", execution_ref=p["execution_ref"],
                  decision_ref=(p.get("view").decision_ref if p.get("view") else None),
                  reason=reason, replacement="newer_selected")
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
        """Exchange accepted a submitted entry but fill event was not seen (timeout/restart).

        Only acts when the ledger has an un-filled submitted execution and the broker has a
        position; manual orphan positions (no ledger owner) are never auto-adopted.
        """
        if self._open is not None or self._pending is not None:
            return False
        st = self.ledger.open_state() or {}
        if not st or st.get("filled") or st.get("cancelled"):
            return False
        ref = st.get("execution_ref")
        if not ref:
            return False
        try:
            pos = self.broker.get_position(self.symbol)
        except Exception:  # noqa: BLE001 - unknown broker state; retry next tick
            return False
        sub = st.get("submitted") or {}
        if pos is None:
            # P0-4 recovery: if a previous ambiguous submission left ledger `submitted`,
            # query Binance by deterministic clientOrderId; only cancel once confirmed not found.
            resolver = getattr(self.broker, "resolve_submitted_order", None)
            coid = make_client_order_id(ref)
            if callable(resolver) and coid:
                try:
                    ostatus, order = resolver(self.symbol, coid)
                except Exception:  # noqa: BLE001
                    ostatus, order = "unknown", None
                if ostatus == "not_found":
                    self._record_entry_failure(ref, reason="ambiguous_confirmed_not_found")
                    self._log("order_cancelled", level="warn", execution_ref=ref,
                              reason="ambiguous_confirmed_not_found")
                elif ostatus == "found" and isinstance(order, dict):
                    st_str = str(order.get("status") or "").upper()
                    exec_qty = float(order.get("executedQty") or 0.0)
                    if st_str in ("CANCELED", "CANCELLED", "REJECTED", "EXPIRED") and exec_qty <= 0:
                        self._record_entry_failure(ref, reason="exchange_order_inactive")
                        self._log("order_cancelled", level="warn", execution_ref=ref,
                                  reason="exchange_order_inactive")
                    elif st_str in ("NEW", "PARTIALLY_FILLED"):
                        oid = order.get("orderId")
                        if oid is not None:
                            otype = str(sub.get("order_type") or order.get("type") or "limit").lower()
                            side = str(
                                sub.get("side")
                                or ("LONG" if str(order.get("side") or "").upper() == "BUY" else "SHORT")
                            ).upper()
                            qty = float(sub.get("qty") or order.get("origQty") or 0.0)
                            entry_ref = float(sub.get("entry_ref") or order.get("price") or 0.0)
                            sl = sub.get("stop_loss")
                            tp = sub.get("take_profit")
                            lp_raw = sub.get("limit_price")
                            limit_price = (
                                float(lp_raw) if lp_raw is not None
                                else (float(order.get("price") or entry_ref) if otype == "limit" else None)
                            )
                            timeout_min = int(sub.get("pending_timeout_min") or 0)
                            expires_ts = None
                            if otype == "limit" and timeout_min > 0 and sub.get("ts") is not None:
                                anchor_ts = int(sub.get("ts")) + (self.bar_ms if self.mode == "live" else 0)
                                expires_ts = anchor_ts + timeout_min * 60_000
                            placed_ts = int(
                                order.get("transactTime") or order.get("time") or order.get("updateTime")
                                or sub.get("ts") or 0
                            )
                            rehydrated_intent = None
                            if sl is not None and tp is not None and entry_ref > 0:
                                rehydrated_intent = OrderIntent(
                                    symbol=self.symbol,
                                    side=side,
                                    order_type=otype,
                                    entry_ref=entry_ref,
                                    stop_loss=float(sl),
                                    take_profit=float(tp),
                                    risk_pct=float(sub.get("risk_pct") or 0.5),
                                    decision_ref=str(sub.get("decision_ref") or ""),
                                    release=str(sub.get("release") or ""),
                                    strategy=str(sub.get("strategy") or ""),
                                    priority=sub.get("priority"),
                                    source_stage=str(sub.get("source_stage") or ""),
                                    limit_price=limit_price,
                                    pending_timeout_min=timeout_min,
                                )
                            self._pending = {
                                "execution_ref": ref,
                                "intent": rehydrated_intent,
                                "qty": qty,
                                "order_id": str(oid),
                                "view": None,
                                "order_type": otype,
                                "limit_price": limit_price,
                                "pending_timeout_min": timeout_min,
                                "expires_ts": expires_ts,
                                "client_order_id": coid,
                            }
                            adopt_fn = getattr(self.broker, "adopt_pending", None)
                            if callable(adopt_fn):
                                adopt_fn(
                                    side=side,
                                    qty=qty,
                                    order_id=str(oid),
                                    order_type=otype,
                                    sl=(float(sl) if sl is not None else None),
                                    tp=(float(tp) if tp is not None else None),
                                    entry_ref=entry_ref,
                                    limit_price=limit_price,
                                    expires_ts=expires_ts,
                                    placed_ts=placed_ts,
                                    client_order_id=coid,
                                )
                            self._log("adopted_submitted_pending", level="warn", execution_ref=ref,
                                      order_id=str(oid), order_status=st_str, order_type=otype,
                                      qty=qty, limit_price=limit_price, expires_ts=expires_ts)
                            return True
            return False
        ts = self._infer_fill_ts(
            pos.side,
            order_id=sub.get("order_id"),
            since_ts=int(sub.get("ts") or 0),
        )
        price = float(pos.entry_price or sub.get("entry_ref") or 0.0)
        self.ledger.record_filled(ref, ts=ts, price=price, qty=float(pos.qty),
                                  order_id=sub.get("order_id"))
        self._open = {"execution_ref": ref, "intent": None, "needs_protect": True}
        self._pending = None
        tracker = getattr(self.broker, "track_existing", None)
        if tracker is not None:
            try:
                tk_kwargs = {"sl": sub.get("stop_loss"), "tp": sub.get("take_profit")}
                if _accepts_kwarg(tracker, "entry_order_id"):
                    tk_kwargs["entry_order_id"] = sub.get("order_id")
                tracker(pos, ts, **tk_kwargs)
            except Exception:  # noqa: BLE001
                pass
        self._log("adopted_submitted_fill", level="warn", execution_ref=ref,
                  qty=pos.qty, price=price, reason="broker_position_under_submitted_ledger_owner")
        self._protect_open(ref, None, ts)
        return True

    def _maybe_enter(self, bar) -> None:
        if self._open is None and self._pending is None:
            self._adopt_submitted_position()
            if self._open is None and self._pending is None and self.ledger.open_state() is not None:
                self._log("decision_skipped", level="warn", reason="unresolved_submitted_owner",
                          execution_ref=(self.ledger.open_state() or {}).get("execution_ref"))
                return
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
        self._watermark_ts = view.ts
        intent = view.intent
        err = intent.validation_error()
        if err:
            self.last_error = "bad_intent: " + err
            self._log("order_skipped", level="warn", reason="bad_intent", error=err,
                      decision_ref=view.decision_ref, release=intent.release, side=intent.side,
                      kept_pending=(self._pending or {}).get("execution_ref"))
            return
        # Validate sizing, price-band preflight, and idempotency BEFORE cancelling any
        # existing pending order so an unexecutable new intent never destroys a good resting order.
        sp = self.sizing(intent)
        if not sp.ok or sp.qty <= 0:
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
        preflight = getattr(self.broker, "preflight_order", None)
        if callable(preflight):
            try:
                pf_ok, pf_reason = preflight(intent)
            except Exception as exc:  # noqa: BLE001 - unknown filter state -> do not enter
                pf_ok, pf_reason = False, f"price_band_preflight_error: {exc}"
            if not pf_ok:
                self.last_error = "price_band_preflight"
                self._log("order_skipped", level="warn", reason="price_band_preflight",
                          detail=str(pf_reason), decision_ref=view.decision_ref,
                          release=intent.release, side=intent.side, qty=sp.qty,
                          stop_loss=intent.stop_loss, take_profit=intent.take_profit,
                          limit_price=intent.limit_price, entry_ref=intent.entry_ref,
                          kept_pending=(self._pending or {}).get("execution_ref"))
                return
        execution_ref = make_execution_ref(self.symbol, view.decision_ref)
        if self.ledger.has_execution(execution_ref) or self.ledger.has_decision(view.decision_ref):
            self._log("decision_skipped", reason="already_handled", decision_ref=view.decision_ref,
                      execution_ref=execution_ref)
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
            except Exception as exc:  # noqa: BLE001 - fail closed when exchange open orders are unknown
                self.last_error = f"open_orders_check_failed: {exc}"
                self._log("order_skipped", level="warn", reason="open_orders_check_failed",
                          error=str(exc)[:200], decision_ref=view.decision_ref)
                return
            if ext_n > 0:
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
        self.ledger.record_submitted(execution_ref, view, intent, sp.qty, mode=self.mode)
        bside = "BUY" if intent.side == "LONG" else "SELL"
        client_order_id = make_client_order_id(execution_ref)
        expires_ts = None
        limit_price = None
        try:
            if intent.order_type == "limit":
                limit_price = float(intent.limit_price if intent.limit_price is not None else intent.entry_ref)
                # P1-3: Real Live compares against wall-clock `now`, so anchor expiry to bar cutoff
                # (view.ts + bar_ms); Paper compares bar open_time directly.
                anchor_ts = int(view.ts) + (self.bar_ms if self.mode == "live" else 0)
                expires_ts = anchor_ts + int(intent.pending_timeout_min) * 60_000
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
            self.last_error = "broker_rejected"
            self._record_entry_failure(execution_ref, reason="broker_rejected")
            self._log("order_skipped", level="warn", reason="broker_rejected", execution_ref=execution_ref,
                      decision_ref=view.decision_ref, qty=sp.qty, order_type=intent.order_type)
            return
        self._pending = {"execution_ref": execution_ref, "intent": intent, "qty": sp.qty,
                         "order_id": order_id, "view": view,
                         "order_type": intent.order_type, "limit_price": limit_price,
                         "pending_timeout_min": int(intent.pending_timeout_min or 0),
                         "expires_ts": expires_ts, "client_order_id": client_order_id}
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
        eval_fn = getattr(self.exit_policy, "evaluate_one_shot", None)
        if not callable(eval_fn) or not self._open:
            return
        ref = str(self._open.get("execution_ref") or "")
        if not ref:
            return
        st = self.ledger.open_state() or {}
        if st.get("execution_ref") != ref:
            return
        if st.get("partial_exit") is not None:
            self._open["partial_done"] = True
            return
        sub = st.get("submitted") or {}
        filled = st.get("filled") or {}
        orig_entry = float(filled.get("price") or sub.get("limit_price") or sub.get("entry_ref") or 0.0)
        orig_sl = float(sub.get("stop_loss") or 0.0)
        orig_tp = float(sub.get("take_profit") or 0.0)
        if orig_entry <= 0 or orig_sl <= 0 or orig_tp <= 0:
            return

        mark_fn = getattr(self.broker, "mark_price", None)
        if not callable(mark_fn):
            return
        try:
            current_price = float(mark_fn() or 0.0)
        except Exception:  # noqa: BLE001 - retry next 15s tick
            return
        if current_price <= 0:
            return

        try:
            pos = self.broker.get_position(self.symbol)
        except Exception:  # noqa: BLE001
            return
        if pos is None:
            return

        plan = eval_fn(
            pos,
            current_price,
            orig_entry=orig_entry,
            orig_sl=orig_sl,
            orig_tp=orig_tp,
            precision_qty=self.executor_cfg.precision_qty,
            min_order_qty=self.executor_cfg.min_order_qty,
            already_triggered=False,
        )
        if plan is None:
            return

        now_ms = int(self._bar_ts(bar) or time.time() * 1000)
        orig_side = str(pos.side or "").upper()

        # P0-2: Immediately BEFORE cancelling the existing OCO, mark protection as unconfirmed
        # in both ledger and in-memory state so ANY subsequent failure/crash forces _protect_open()
        # on the next tick (or after restart) instead of leaving a naked position.
        self.ledger.record_protected(ref, ts=now_ms, ok=False, stop_loss=orig_sl, take_profit=orig_tp)
        self._open["needs_protect"] = True

        # Step A: Cancel existing OCO to free locked balance; abort cleanly if cancel fails.
        try:
            cancelled = bool(self.broker.cancel_all_symbol_orders(self.symbol))
        except Exception as exc:  # noqa: BLE001
            self._log("one_shot_cancel_failed", level="warn", execution_ref=ref, detail=str(exc)[:160])
            return
        if not cancelled:
            self._log("one_shot_cancel_failed", level="warn", execution_ref=ref)
            return

        # Step B: Re-verify position still exists (cancel race: old OCO may have just filled!).
        try:
            pos = self.broker.get_position(self.symbol)
        except Exception as exc:  # noqa: BLE001
            # P0-2: Leave needs_protect=True so next tick's _protect_open() restores OCO even if price drops.
            self._log("one_shot_pos_check_failed", level="warn", execution_ref=ref, detail=str(exc)[:160])
            return
        if pos is None:
            self._open["needs_protect"] = False
            self._log("one_shot_already_closed", execution_ref=ref)
            return

        # P1-3: Verify side still matches and re-evaluate plan against Step B's fresh qty
        # so a cancel-race partial fill on the old OCO can NEVER over-close and flip position side.
        if str(pos.side or "").upper() != orig_side:
            self._log("one_shot_side_mismatch", level="error", execution_ref=ref,
                      expected_side=orig_side, actual_side=pos.side, qty=float(pos.qty))
            return
        plan = eval_fn(
            pos,
            current_price,
            orig_entry=orig_entry,
            orig_sl=orig_sl,
            orig_tp=orig_tp,
            precision_qty=self.executor_cfg.precision_qty,
            min_order_qty=self.executor_cfg.min_order_qty,
            already_triggered=False,
        )
        if plan is None:
            self._log("one_shot_plan_invalidated", level="warn", execution_ref=ref,
                      qty=float(pos.qty), current_price=current_price)
            return

        exit_side = "SELL" if pos.side == "LONG" else "BUY"
        split_executed = False
        partial_filled_qty = 0.0
        partial_order_id: Optional[str] = None

        # Step C: Execute partial market close (if split is feasible above min_order_qty / min_notional)
        if plan.can_split and plan.partial_qty > 0:
            partial_fn = getattr(self.broker, "place_partial_close_order", None)
            if callable(partial_fn):
                cid = make_client_order_id(ref + "_ptp")
                try:
                    if _accepts_kwarg(partial_fn, "client_order_id"):
                        filled_q = partial_fn(self.symbol, exit_side, plan.partial_qty, client_order_id=cid)
                    else:
                        filled_q = partial_fn(self.symbol, exit_side, plan.partial_qty)
                except Exception as exc:  # noqa: BLE001
                    filled_q = None
                    self._log("one_shot_partial_failed", level="warn", execution_ref=ref, detail=str(exc)[:160])
                if filled_q is not None and float(filled_q) > 0:
                    split_executed = True
                    partial_filled_qty = float(filled_q)
                    raw_poid = getattr(self.broker, "last_partial_order_id", None)
                    if raw_poid is None:
                        raw_poid = getattr(self.broker, "_last_partial_order_id", None)
                    if raw_poid is not None:
                        partial_order_id = str(raw_poid)
                else:
                    self._log("one_shot_partial_fallback_be", level="warn", execution_ref=ref,
                              requested_qty=plan.partial_qty)

        # Step D: Re-fetch actual remaining live position after partial close.
        # P0-1: NEVER treat a get_position() exception as pos_rem = None ("entire position closed").
        pos_rem = None
        pos_rem_err: Optional[Exception] = None
        for attempt in range(3):
            try:
                pos_rem = self.broker.get_position(self.symbol)
                pos_rem_err = None
                break
            except Exception as exc:  # noqa: BLE001
                pos_rem_err = exc
                if attempt < 2:
                    time.sleep(0.3)

        if pos_rem_err is not None:
            self._log("one_shot_rem_pos_error", level="error", execution_ref=ref,
                      detail=str(pos_rem_err)[:160], split_executed=split_executed)
            self._open["needs_protect"] = True
            self.ledger.record_protected(
                ref, ts=now_ms, ok=False,
                stop_loss=float(plan.new_sl), take_profit=float(plan.new_tp),
            )
            if split_executed:
                est_rem = max(0.0, float(pos.qty) - float(partial_filled_qty))
                self.ledger.record_partial_exit(
                    ref, ts=now_ms, price=current_price,
                    partial_qty=partial_filled_qty, remaining_qty=est_rem,
                    new_sl=float(plan.new_sl), new_tp=float(plan.new_tp),
                    split_executed=True, mode=self.mode,
                    order_id=partial_order_id,
                )
                marker = getattr(self.broker, "mark_partial_exit", None)
                if callable(marker):
                    mk_kwargs: dict[str, Any] = {
                        "sl": float(plan.new_sl), "tp": float(plan.new_tp),
                        "partial_ts": now_ms, "remaining_qty": est_rem,
                    }
                    if _accepts_kwarg(marker, "partial_order_id"):
                        mk_kwargs["partial_order_id"] = partial_order_id
                    marker(**mk_kwargs)
                self._open["partial_done"] = True
            return

        if pos_rem is None:
            # Entire position confirmed closed (or dust below tolerance): record partial_exit & clear needs_protect.
            self._open["needs_protect"] = False
            self.ledger.record_partial_exit(
                ref, ts=now_ms, price=current_price,
                partial_qty=partial_filled_qty, remaining_qty=0.0,
                new_sl=plan.new_sl, new_tp=plan.new_tp,
                split_executed=split_executed, mode=self.mode,
                order_id=partial_order_id,
            )
            if split_executed:
                marker = getattr(self.broker, "mark_partial_exit", None)
                if callable(marker):
                    mk_kwargs = {
                        "sl": float(plan.new_sl), "tp": float(plan.new_tp),
                        "partial_ts": now_ms, "remaining_qty": None,
                    }
                    if _accepts_kwarg(marker, "partial_order_id"):
                        mk_kwargs["partial_order_id"] = partial_order_id
                    marker(**mk_kwargs)
            self._open["partial_done"] = True
            self._log("one_shot_partial_closed_all", execution_ref=ref,
                      price=current_price, partial_qty=partial_filled_qty)
            return

        # Step E: Protect remaining position with new BE SL + runner TP OCO (zero naked path!).
        from dataclasses import replace as _replace
        pos_new = _replace(pos_rem, stop_loss=float(plan.new_sl), take_profit=float(plan.new_tp))
        ok_oco = bool(self.exit_policy.protect(self.broker, pos_new))
        eff_sl, eff_tp = float(plan.new_sl), float(plan.new_tp)
        em = False
        if not ok_oco:
            # Fallback 1: price may have wicked below new_sl during the 0.3s gap -> restore orig_sl OCO
            pos_fallback = _replace(pos_rem, stop_loss=orig_sl, take_profit=float(plan.new_tp))
            ok_oco = bool(self.exit_policy.protect(self.broker, pos_fallback))
            if ok_oco:
                eff_sl = orig_sl
                self._log("one_shot_oco_fallback_orig_sl", level="warn", execution_ref=ref,
                          stop_loss=orig_sl, take_profit=eff_tp)
            else:
                # Fallback 2: emergency market close so remaining position is NEVER left naked!
                try:
                    self.broker.cancel_all_symbol_orders(self.symbol)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    em = bool(self.broker.execute_market_close(self.symbol))
                except Exception:  # noqa: BLE001
                    em = False
                self.last_error = "one_shot_protect_failed_emergency_close" if em else "one_shot_protect_failed"
                self._log("one_shot_protect_failed", level="error", execution_ref=ref, emergency_close=em)

        # P0-2: Clear needs_protect ONLY when Step E confirms OCO placement or emergency close succeeded.
        self._open["needs_protect"] = bool(not ok_oco and not em)

        # Step F: Persist one-shot state to ledger + broker tracker (strictly once!)
        self.ledger.record_partial_exit(
            ref, ts=now_ms, price=current_price,
            partial_qty=partial_filled_qty, remaining_qty=float(pos_rem.qty),
            new_sl=eff_sl, new_tp=eff_tp,
            split_executed=split_executed, mode=self.mode,
            order_id=partial_order_id,
        )
        self.ledger.record_protected(ref, ts=now_ms, ok=bool(ok_oco), stop_loss=eff_sl, take_profit=eff_tp)
        marker = getattr(self.broker, "mark_partial_exit", None)
        if callable(marker):
            mk_kwargs = {
                "sl": eff_sl, "tp": eff_tp,
                "partial_ts": now_ms, "remaining_qty": float(pos_rem.qty),
            }
            if _accepts_kwarg(marker, "partial_order_id"):
                mk_kwargs["partial_order_id"] = partial_order_id
            marker(**mk_kwargs)
        self._open["partial_done"] = True
        self._log(
            "one_shot_partial_be",
            execution_ref=ref,
            trigger_price=plan.trigger_price,
            current_price=current_price,
            split_executed=split_executed,
            partial_qty=partial_filled_qty,
            remaining_qty=float(pos_rem.qty),
            new_sl=eff_sl,
            new_tp=eff_tp,
            oco_ok=ok_oco,
        )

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
