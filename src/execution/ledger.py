"""Append-only execution ledger — actual fills/exits are the source for actual audit.

One JSONL record per event (`submitted` / `filled` / `closed`) under
`<data_root>/<SYMBOL>/execution/ledger.jsonl`. `execution_ref` is the stable owner id
for one decision → order → position → exit. Not to be confused with legacy
`live/trades.jsonl` (kept for the old dashboard until cutover).
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import threading
from typing import Dict, List, Optional

from src.execution.timestamps import normalize_ts_ms
from src.utils.path_utils import data_root


def make_execution_ref(symbol: str, decision_ref: str) -> str:
    raw = f"{symbol.upper()}|{decision_ref}".encode("utf-8")
    return "ex_" + hashlib.sha1(raw).hexdigest()[:16]


def ledger_path(symbol: str, root: Optional[Path | str] = None) -> Path:
    base = Path(root) if root is not None else data_root()
    return base / symbol.upper() / "execution" / "ledger.jsonl"


class ExecutionLedger:
    def __init__(self, symbol: str, root: Optional[Path | str] = None):
        self.symbol = symbol.upper()
        self.root = root
        self.path = ledger_path(self.symbol, root)
        self._lock = threading.RLock()
        self._cache_sig: Optional[tuple[int, int, int]] = None
        self._cache_events: List[dict] = []

    # ── raw append/read ──────────────────────────────────────────
    def append(self, event: dict) -> None:
        line = json.dumps(event, ensure_ascii=False) + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line)
                f.flush()
                os.fsync(f.fileno())
            self._cache_sig = None

    def events(self) -> List[dict]:
        with self._lock:
            try:
                st = self.path.stat()
            except OSError:
                self._cache_sig = None
                self._cache_events = []
                return []
            sig = (st.st_mtime_ns, st.st_size, st.st_ino)
            if self._cache_sig == sig:
                return [dict(e) for e in self._cache_events]
            out: List[dict] = []
            for line in self.path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
            self._cache_sig = sig
            self._cache_events = out
            return [dict(e) for e in out]

    # ── typed events ─────────────────────────────────────────────
    def record_submitted(self, execution_ref: str, view, intent, qty: float, *,
                         mode: str, order_id: Optional[str] = None) -> None:
        rec = {
            "type": "submitted", "execution_ref": execution_ref, "owner": execution_ref,
            "symbol": self.symbol, "ts": normalize_ts_ms(view.ts), "decision_ref": view.decision_ref,
            "source_stage": view.source_stage, "release": intent.release, "strategy": intent.strategy,
            "priority": intent.priority, "side": intent.side, "order_type": intent.order_type,
            "entry_ref": intent.entry_ref, "limit_price": getattr(intent, "limit_price", None),
            "pending_timeout_min": int(getattr(intent, "pending_timeout_min", 0) or 0),
            "stop_loss": intent.stop_loss,
            "take_profit": intent.take_profit, "risk_pct": intent.risk_pct,
            "qty": float(qty), "mode": str(mode),
        }
        if order_id is not None:
            rec["order_id"] = str(order_id)
        self.append(rec)

    def record_filled(self, execution_ref: str, *, ts: int, price: float, qty: float,
                      order_id: Optional[str] = None) -> None:
        self.append({"type": "filled", "execution_ref": execution_ref, "ts": normalize_ts_ms(ts),
                     "price": float(price), "qty": float(qty), "order_id": order_id})

    def record_closed(self, execution_ref: str, *, ts: int, price: float, qty: float,
                      reason: str, fee: float = 0.0, gap_stop: bool = False,
                      bars_held: Optional[int] = None) -> None:
        self.append({"type": "closed", "execution_ref": execution_ref, "ts": normalize_ts_ms(ts),
                     "price": float(price), "qty": float(qty), "reason": str(reason),
                     "fee": float(fee), "gap_stop": bool(gap_stop), "bars_held": bars_held})

    def record_protected(self, execution_ref: str, *, ts: int, ok: bool,
                         stop_loss: Optional[float] = None, take_profit: Optional[float] = None) -> None:
        """OCO protection result for the lifecycle rail; actual audit only reads fill/close."""
        self.append({"type": "protected", "execution_ref": execution_ref, "ts": normalize_ts_ms(ts),
                     "ok": bool(ok), "stop_loss": stop_loss, "take_profit": take_profit})

    def record_cancelled(self, execution_ref: str, *, ts: int, reason: str) -> None:
        """Pending entry was cancelled before fill (e.g. superseded by a newer ENTER)."""
        self.append({"type": "cancelled", "execution_ref": execution_ref, "ts": normalize_ts_ms(ts),
                     "reason": str(reason)})

    def record_partial_exit(self, execution_ref: str, *, ts: int, price: float,
                            partial_qty: float, remaining_qty: float,
                            new_sl: float, new_tp: float,
                            split_executed: bool, mode: str,
                            order_id: Optional[str] = None) -> None:
        """One-shot partial TP + breakeven protection event (prevents duplicate trigger on restart)."""
        self.append({
            "type": "partial_exit", "execution_ref": execution_ref, "ts": normalize_ts_ms(ts),
            "price": float(price), "partial_qty": float(partial_qty),
            "remaining_qty": float(remaining_qty),
            "new_sl": float(new_sl), "new_tp": float(new_tp),
            "split_executed": bool(split_executed), "mode": str(mode),
            "order_id": order_id,
        })

    # ── queries ──────────────────────────────────────────────────
    def _grouped(self) -> Dict[str, List[dict]]:
        out: Dict[str, List[dict]] = {}
        for e in self.events():
            out.setdefault(str(e.get("execution_ref") or ""), []).append(e)
        return out

    def _state(self, evs: List[dict]) -> dict:
        s: dict = {"execution_ref": evs[0].get("execution_ref") if evs else None}
        for e in evs:
            t = e.get("type")
            if t == "submitted":
                s["submitted"] = e
            elif t == "filled":
                s["filled"] = e
            elif t == "closed":
                s["closed"] = e
            elif t == "protected":
                s["protected"] = e
            elif t == "partial_exit":
                s["partial_exit"] = e
            elif t == "cancelled":
                s["cancelled"] = e
        return s

    def states(self) -> List[dict]:
        return [self._state(evs) for evs in self._grouped().values()]

    def closed_trades(self) -> List[dict]:
        out = []
        for evs in self._grouped().values():
            s = self._state(evs)
            if "closed" in s and "submitted" in s and "filled" in s:
                out.append(s)
        out.sort(key=lambda s: int((s.get("closed") or {}).get("ts") or 0))
        return out

    def unfilled_orders(self) -> List[dict]:
        """Submitted pending entries cancelled/expired before ever filling, sorted by cancel ts."""
        out = []
        for evs in self._grouped().values():
            s = self._state(evs)
            if "submitted" in s and "cancelled" in s and "filled" not in s:
                out.append(s)
        out.sort(key=lambda s: int((s.get("cancelled") or {}).get("ts") or 0))
        return out

    def open_state(self) -> Optional[dict]:
        for s in self.states():
            if "submitted" in s and "closed" not in s and "cancelled" not in s:
                return s
        return None

    def has_decision(self, decision_ref: str) -> bool:
        return any(e.get("type") == "submitted" and e.get("decision_ref") == decision_ref
                   for e in self.events())

    def has_execution(self, execution_ref: str) -> bool:
        return execution_ref in self._grouped()
