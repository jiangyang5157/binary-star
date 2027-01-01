"""Deterministic paper broker (OHLC bars; next-micro-open market fill; Fixed or One-Shot ExitPolicy).

Bars are passed by the runner via `on_bar(bar)`. A market order placed on one bar fills
at the NEXT bar's open; entry and exit can both happen on that same fill bar (SL-first).
Supports both FixedSlTpPolicy and OneShotPartialBePolicy (recording combined weighted
exit_price, total_qty, and total_fee on final close so ledger & audit math stays exact).
"""
from __future__ import annotations

from dataclasses import replace
from typing import List, Optional

from src.execution.brokers import BrokerEvent, Position
from src.execution.exit_policies import ExitPolicy


def _v(bar, key: str) -> float:
    return float(bar[key]) if isinstance(bar, dict) else float(getattr(bar, key))


def _ts(bar) -> int:
    return int(bar["open_time"] if isinstance(bar, dict) else bar.open_time)


class PaperBroker:
    def __init__(self, symbol: str, exit_policy: ExitPolicy, *,
                 taker_fee_rate: float = 0.001, sl_slippage_buffer: float = 0.0,
                 precision_qty: int = 4, min_order_qty: float = 0.0):
        self.symbol = symbol.upper()
        self.exit_policy = exit_policy
        self.taker_fee_rate = float(taker_fee_rate)
        self.sl_slippage_buffer = float(sl_slippage_buffer)
        self.precision_qty = int(precision_qty)
        self.min_order_qty = float(min_order_qty)
        self._pending: Optional[dict] = None
        self._position: Optional[Position] = None
        self._orig_entry: float = 0.0
        self._orig_sl: float = 0.0
        self._orig_tp: float = 0.0
        self._partial_done: bool = False
        self._partial_legs: List[tuple[float, float, float]] = []  # (qty, price, fee)
        self._pending_partial_ledger: Optional[dict] = None
        self._last_bar: Optional[dict] = None
        self._bar_no = 0
        self._fill_bar_no = 0
        self._events: List[BrokerEvent] = []
        self._seq = 0

    def _open_position(self, side: str, qty: float, entry: float, sl, tp, ts: int, order_id) -> None:
        self._position = Position(symbol=self.symbol, side=side, qty=float(qty),
                                  entry_price=float(entry), stop_loss=sl, take_profit=tp)
        self._orig_entry = float(entry)
        self._orig_sl = float(sl) if sl is not None else 0.0
        self._orig_tp = float(tp) if tp is not None else 0.0
        self._partial_done = False
        self._partial_legs = []
        self._pending_partial_ledger = None
        self._fill_bar_no = self._bar_no
        self._events.append(BrokerEvent(kind="fill", symbol=self.symbol, ts=ts,
                                        price=float(entry), qty=float(qty), order_id=order_id))

    def on_bar(self, bar) -> None:
        self._bar_no += 1
        o, h, l, c, ts = (_v(bar, "open"), _v(bar, "high"), _v(bar, "low"),
                          _v(bar, "close"), _ts(bar))
        self._last_bar = {"open": o, "high": h, "low": l, "close": c, "open_time": ts}
        # 1) pending order fills: market at next bar open; limit only on touch
        #    (bar open_time <= expires_ts; no lookahead; fill price = limit, conservative).
        if self._pending is not None:
            p = self._pending
            if p.get("order_type") == "limit":
                expires = p.get("expires_ts")
                if expires is not None and ts > int(expires):
                    self._pending = None
                else:
                    px = float(p["limit_price"])
                    touched = (l <= px) if p["side"] == "LONG" else (h >= px)
                    if touched:
                        self._pending = None
                        self._open_position(p["side"], p["qty"], px,
                                            p.get("stop_loss"), p.get("take_profit"),
                                            ts, p.get("order_id"))
            else:
                self._pending = None
                self._open_position(p["side"], p["qty"], o,
                                    p.get("stop_loss"), p.get("take_profit"),
                                    ts, p.get("order_id"))
        # 2) Exit evaluation (SL-first conservative ordering; supports OneShotPartialBePolicy)
        if self._position is not None:
            pos = self._position
            # 2a) Check current SL first (never skip an intrabar SL)
            sl = pos.stop_loss
            if sl is not None:
                sl_hit = (l <= sl) if pos.side == "LONG" else (h >= sl)
                if sl_hit:
                    buf = self.sl_slippage_buffer
                    gap = (o < sl) if pos.side == "LONG" else (o > sl)
                    exit_px = ((o - buf) if gap else (sl - buf)) if pos.side == "LONG" else ((o + buf) if gap else (sl + buf))
                    is_be = self._partial_done and ((sl >= self._orig_entry) if pos.side == "LONG" else (sl <= self._orig_entry))
                    reason = "be" if is_be else "sl"
                    self._close(exit_px, reason, ts, gap_stop=gap)
                    return

            # 2b) One-shot partial TP + BE check (at most once per position)
            # Skip One-Shot if resting orig_tp is already at or closer than the One-Shot trigger
            # (e.g. 1h_4h RR=1.3 < trigger_r=1.5), matching exchange OCO behavior where orig_tp fills 100%.
            eval_fn = getattr(self.exit_policy, "evaluate_one_shot", None)
            os_cfg = getattr(self.exit_policy, "one_shot_cfg", None)
            tp_before_one_shot = False
            if os_cfg is not None and getattr(os_cfg, "enabled", False) and self._orig_tp and self._orig_sl:
                risk_u = abs(self._orig_entry - self._orig_sl)
                if risk_u > 0:
                    trig_px = (
                        self._orig_entry + float(os_cfg.trigger_r) * risk_u
                        if pos.side == "LONG"
                        else self._orig_entry - float(os_cfg.trigger_r) * risk_u
                    )
                    tp_before_one_shot = (
                        (self._orig_tp <= trig_px) if pos.side == "LONG" else (self._orig_tp >= trig_px)
                    )
            if callable(eval_fn) and not self._partial_done and not tp_before_one_shot:
                fav_px = h if pos.side == "LONG" else l
                plan = eval_fn(
                    pos, fav_px,
                    orig_entry=self._orig_entry,
                    orig_sl=self._orig_sl,
                    orig_tp=self._orig_tp,
                    precision_qty=self.precision_qty,
                    min_order_qty=self.min_order_qty,
                    already_triggered=False,
                    allow_past_tp=True,
                )
                if plan is not None:
                    self._partial_done = True
                    if plan.can_split and plan.partial_qty > 0:
                        part_fee = self.taker_fee_rate * (self._orig_entry + plan.trigger_price) * plan.partial_qty
                        self._partial_legs.append((float(plan.partial_qty), float(plan.trigger_price), float(part_fee)))
                        self._position = replace(pos, qty=float(plan.remaining_qty),
                                                 stop_loss=float(plan.new_sl),
                                                 take_profit=float(plan.new_tp))
                    else:
                        self._position = replace(pos, stop_loss=float(plan.new_sl),
                                                 take_profit=float(plan.new_tp))
                    self._pending_partial_ledger = {
                        "ts": int(ts),
                        "price": float(plan.trigger_price),
                        "qty": float(plan.partial_qty) if plan.can_split else 0.0,
                        "remaining_qty": float(self._position.qty),
                        "new_sl": float(plan.new_sl),
                        "new_tp": float(plan.new_tp),
                        "split_executed": bool(plan.can_split),
                        "order_id": None,
                    }
                    # Check if same bar reaches new runner TP OR closes back through BE SL
                    pos_after = self._position
                    if pos_after is not None:
                        if pos_after.take_profit is not None:
                            tp_now = (h >= pos_after.take_profit) if pos_after.side == "LONG" else (l <= pos_after.take_profit)
                            if tp_now:
                                self._close(float(pos_after.take_profit), "tp", ts)
                                return
                        if pos_after.stop_loss is not None:
                            # Close always occurs after bar high/low; close past new_sl proves reversal after trigger.
                            be_rev = (c <= pos_after.stop_loss) if pos_after.side == "LONG" else (c >= pos_after.stop_loss)
                            if be_rev:
                                buf = self.sl_slippage_buffer
                                sl_px = float(pos_after.stop_loss)
                                exit_px = (sl_px - buf) if pos_after.side == "LONG" else (sl_px + buf)
                                self._close(exit_px, "be", ts)
                    return

            # 2c) Normal TP check
            dec = self.exit_policy.on_bar(self._position, bar)
            if dec is not None:
                reason = "be" if (self._partial_done and dec.reason == "sl") else dec.reason
                self._close(dec.price, reason, dec.ts, gap_stop=dec.gap_stop)

    def _close(self, price: float, reason: str, ts: int, *, gap_stop: bool = False) -> None:
        pos = self._position
        if pos is None:
            return
        rem_fee = self.taker_fee_rate * (self._orig_entry + price) * pos.qty
        legs = list(self._partial_legs) + [(float(pos.qty), float(price), float(rem_fee))]
        total_qty = sum(q for q, _, _ in legs)
        weighted_px = (sum(q * px for q, px, _ in legs) / total_qty) if total_qty > 0 else float(price)
        total_fee = sum(f for _, _, f in legs)
        bars = max(1, self._bar_no - self._fill_bar_no + 1)
        self._events.append(BrokerEvent(kind="exit", symbol=self.symbol, ts=ts, price=float(weighted_px),
                                        qty=float(total_qty), reason=reason, fee=float(total_fee),
                                        gap_stop=gap_stop, bars_held=bars))
        self._position = None
        self._partial_done = False
        self._partial_legs = []

    def drain_events(self) -> List[BrokerEvent]:
        out, self._events = self._events, []
        return out

    def pop_partial_exit(self) -> Optional[dict]:
        out, self._pending_partial_ledger = self._pending_partial_ledger, None
        return out

    def track_existing(
        self,
        position: Position,
        fill_ts: int = 0,
        *,
        sl: Optional[float] = None,
        tp: Optional[float] = None,
        orig_entry: Optional[float] = None,
        orig_sl: Optional[float] = None,
        orig_tp: Optional[float] = None,
        partial_done: bool = False,
        partial_ts: int = 0,
        partial_exit: Optional[dict] = None,
        entry_order_id: Optional[str] = None,
        partial_order_id: Optional[str] = None,
    ) -> None:
        """Re-hydrate an open paper position across restarts (no fill event emitted)."""
        _ = (fill_ts, partial_ts, entry_order_id, partial_order_id)
        eff_sl = sl if sl is not None else position.stop_loss
        eff_tp = tp if tp is not None else position.take_profit
        self._position = Position(
            symbol=self.symbol,
            side=str(position.side).upper(),
            qty=float(position.qty),
            entry_price=float(position.entry_price),
            stop_loss=(float(eff_sl) if eff_sl is not None else None),
            take_profit=(float(eff_tp) if eff_tp is not None else None),
        )
        self._orig_entry = float(orig_entry if orig_entry is not None else position.entry_price)
        if orig_sl is not None:
            self._orig_sl = float(orig_sl)
        elif self._orig_sl <= 0:
            self._orig_sl = float(eff_sl) if eff_sl is not None else 0.0
        if orig_tp is not None:
            self._orig_tp = float(orig_tp)
        elif self._orig_tp <= 0:
            self._orig_tp = float(eff_tp) if eff_tp is not None else 0.0
        self._partial_done = bool(partial_done or isinstance(partial_exit, dict))
        if isinstance(partial_exit, dict):
            pe_qty = float(partial_exit.get("partial_qty") or partial_exit.get("qty") or 0.0)
            pe_px = float(partial_exit.get("price") or 0.0)
            if partial_exit.get("split_executed") and pe_qty > 0 and pe_px > 0:
                part_fee = self.taker_fee_rate * (self._orig_entry + pe_px) * pe_qty
                self._partial_legs = [(pe_qty, pe_px, float(part_fee))]
            else:
                self._partial_legs = []
        elif not self._partial_done:
            self._partial_legs = []
        self._pending = None
        self._pending_partial_ledger = None
        self._fill_bar_no = self._bar_no

    def mark_price(self) -> float:
        """Latest known paper mark (last fed bar close); live-like lane mark only."""
        return float(self._last_bar["close"]) if self._last_bar else 0.0

    def get_position(self, symbol: str) -> Optional[Position]:
        return self._position if symbol.upper() == self.symbol else None

    def get_avg_entry_price(self, symbol: str, qty: float) -> float:
        pos = self.get_position(symbol)
        return float(pos.entry_price) if pos is not None else 0.0

    def place_market_order(self, symbol: str, side: str, qty: float, *,
                           stop_loss: Optional[float] = None,
                           take_profit: Optional[float] = None) -> Optional[str]:
        if symbol.upper() != self.symbol or self._position is not None or self._pending is not None or qty <= 0:
            return None
        if self._last_bar is None:
            return None
        side = "LONG" if side.upper() == "BUY" else "SHORT" if side.upper() == "SELL" else side.upper()
        self._seq += 1
        oid = f"paper-{self._seq}"
        self._pending = {"side": side, "qty": float(qty), "order_id": oid,
                         "order_type": "market",
                         "placed_ts": int(self._last_bar["open_time"]),
                         "stop_loss": stop_loss, "take_profit": take_profit}
        return oid

    def place_limit_order(self, symbol: str, side: str, qty: float, price: float, *,
                          stop_loss: Optional[float] = None,
                          take_profit: Optional[float] = None,
                          expires_ts: Optional[int] = None) -> Optional[str]:
        if symbol.upper() != self.symbol or self._position is not None or self._pending is not None or qty <= 0 or price <= 0:
            return None
        if self._last_bar is None:
            return None
        side = "LONG" if side.upper() == "BUY" else "SHORT" if side.upper() == "SELL" else side.upper()
        if side not in ("LONG", "SHORT"):
            return None
        self._seq += 1
        oid = f"paper-l-{self._seq}"
        self._pending = {"side": side, "qty": float(qty), "order_id": oid,
                         "order_type": "limit", "limit_price": float(price),
                         "expires_ts": (int(expires_ts) if expires_ts is not None else None),
                         "placed_ts": int(self._last_bar["open_time"]),
                         "stop_loss": stop_loss, "take_profit": take_profit}
        return oid

    def place_oco_order(self, symbol: str, side: str, qty: float, price: float,
                        stop_price: float, stop_limit_price: float) -> bool:
        pos = self.get_position(symbol)
        if pos is None:
            return False
        self._position = replace(pos, stop_loss=float(stop_price), take_profit=float(price))
        return True

    def cancel_all_symbol_orders(self, symbol: str) -> bool:
        if symbol.upper() != self.symbol:
            return False
        self._pending = None
        return True

    def execute_market_close(self, symbol: str) -> bool:
        pos = self.get_position(symbol)
        if pos is None or self._last_bar is None:
            return False
        self._close(float(self._last_bar["close"]), "manual", int(self._last_bar["open_time"]))
        return True
