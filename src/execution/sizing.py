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
    import math

    equity = float(balance_usdt or 0.0)
    if cap_usdt is not None:
        cap_val = float(cap_usdt)
        if not math.isfinite(cap_val) or cap_val <= 0:
            pct_raw = float(risk_pct_override) if risk_pct_override is not None else float(intent.risk_pct)
            return SizingPreview(False, "invalid_cap_usdt", cap_val, "cap", pct_raw,
                                 0.0, 0.0, cap_val, 0.0, float(intent.entry_ref), intent.stop_loss,
                                 intent.take_profit, cfg.min_order_qty, intent.side, intent.release,
                                 intent.priority, intent.decision_ref)
        cap: Optional[float] = cap_val
    else:
        cap = None
    risk_base = cap if cap is not None else equity
    source = "cap" if cap is not None else "equity"
    pct = float(risk_pct_override) if risk_pct_override is not None else float(intent.risk_pct)
    notional_cap = cap if cap is not None else equity
    order_type = str(intent.order_type or "market").lower()
    entry = (
        float(intent.limit_price)
        if (order_type == "limit" and intent.limit_price is not None)
        else float(intent.entry_ref)
    )
    if not (math.isfinite(risk_base) and math.isfinite(pct)) or risk_base <= 0 or pct <= 0 or pct > 100.0:
        reason = "risk_pct_out_of_range" if (math.isfinite(pct) and pct > 100.0) else "risk_base_or_pct_nonpositive"
        return SizingPreview(False, reason, risk_base, source, pct,
                             0.0, 0.0, notional_cap, 0.0, entry, intent.stop_loss,
                             intent.take_profit, cfg.min_order_qty, intent.side, intent.release,
                             intent.priority, intent.decision_ref)
    risk_usdt = risk_base * pct / 100.0
    if not (math.isfinite(entry) and math.isfinite(intent.stop_loss)) or entry <= 0 or intent.stop_loss <= 0 or entry == intent.stop_loss:
        return SizingPreview(False, "invalid_prices", risk_base, source, pct, risk_usdt, 0.0,
                             notional_cap, 0.0, entry, intent.stop_loss, intent.take_profit,
                             cfg.min_order_qty, intent.side, intent.release, intent.priority,
                             intent.decision_ref)
    qty_no_notional = target_qty(entry, intent.stop_loss, notional_cap, risk_usdt, cfg,
                                 order_type=order_type, check_min_notional=False)
    if qty_no_notional <= 0:
        return SizingPreview(False, "below_min_qty", risk_base, source, pct, risk_usdt, 0.0,
                             notional_cap, 0.0, entry, intent.stop_loss, intent.take_profit,
                             cfg.min_order_qty, intent.side, intent.release, intent.priority,
                             intent.decision_ref)
    qty = target_qty(entry, intent.stop_loss, notional_cap, risk_usdt, cfg,
                     order_type=order_type, check_min_notional=True)
    if qty <= 0:
        return SizingPreview(False, "below_min_notional", risk_base, source, pct, risk_usdt, 0.0,
                             notional_cap, qty_no_notional * entry, entry, intent.stop_loss, intent.take_profit,
                             cfg.min_order_qty, intent.side, intent.release, intent.priority,
                             intent.decision_ref)
    return SizingPreview(True, "", risk_base, source, pct, risk_usdt, qty, notional_cap,
                         qty * entry, entry, intent.stop_loss, intent.take_profit,
                         cfg.min_order_qty, intent.side, intent.release, intent.priority,
                         intent.decision_ref)
