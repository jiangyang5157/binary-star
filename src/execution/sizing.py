"""Pure sizing preview — shared by ExecutionRunner and dashboard preflight.

Semantics (aligned with the old live config):
- cap_usdt set (>0): risk base = cap; notional cap = cap.
- cap_usdt not set: risk base = account/paper equity; notional cap = equity.
- risk_usdt = risk base × effective risk_pct%.
- qty via existing Executor.target_qty; below min qty → 0 (never round up).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.execution.executor import ExecutorConfig, target_qty
from src.execution.intents import OrderIntent


@dataclass(frozen=True)
class SizingPreview:
    ok: bool
    reason: str
    risk_base_usdt: float
    risk_base_source: str      # cap | equity
    risk_pct_effective: float
    risk_usdt: float
    qty: float
    notional_cap_usdt: float
    notional_usdt: float
    entry_ref: float
    stop_loss: float
    take_profit: float
    min_order_qty: float
    side: str
    release: str
    priority: Optional[int]
    decision_ref: str


def preview_sizing(intent: OrderIntent, cfg: ExecutorConfig, *,
                   cap_usdt: Optional[float] = None, balance_usdt: float = 1000.0,
                   risk_pct_override: Optional[float] = None) -> SizingPreview:
    cap = float(cap_usdt) if cap_usdt not in (None, 0, 0.0) else None
    if cap is not None and cap < 0:
        cap = None
    equity = float(balance_usdt or 0.0)
    risk_base = cap if cap is not None else equity
    source = "cap" if cap is not None else "equity"
    pct = float(risk_pct_override) if risk_pct_override is not None else float(intent.risk_pct)
    risk_usdt = risk_base * pct / 100.0
    notional_cap = cap if cap is not None else equity
    entry = (
        float(intent.limit_price)
        if (str(intent.order_type or "").lower() == "limit" and intent.limit_price is not None)
        else float(intent.entry_ref)
    )
    qty = target_qty(entry, intent.stop_loss, notional_cap, risk_usdt, cfg)
    if risk_base <= 0 or pct <= 0:
        return SizingPreview(False, "risk_base_or_pct_nonpositive", risk_base, source, pct,
                             risk_usdt, 0.0, notional_cap, 0.0, entry, intent.stop_loss,
                             intent.take_profit, cfg.min_order_qty, intent.side, intent.release,
                             intent.priority, intent.decision_ref)
    if qty <= 0:
        return SizingPreview(False, "below_min_qty", risk_base, source, pct, risk_usdt, 0.0,
                             notional_cap, 0.0, entry, intent.stop_loss, intent.take_profit,
                             cfg.min_order_qty, intent.side, intent.release, intent.priority,
                             intent.decision_ref)
    return SizingPreview(True, "", risk_base, source, pct, risk_usdt, qty, notional_cap,
                         qty * entry, entry, intent.stop_loss, intent.take_profit,
                         cfg.min_order_qty, intent.side, intent.release, intent.priority,
                         intent.decision_ref)
