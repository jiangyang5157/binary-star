"""Public, stateless dashboard utility endpoints (calculators).

These do NOT place orders and require no permission — they mirror the live
executor's sizing math so the number shown is what the bot would actually size.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/tools", tags=["Tools"])

# Fallback when the symbol is not configured in symbol_config.yaml.
_DEFAULT_PRECISION_QTY = 3
_DEFAULT_MIN_QTY = 0.0


class QtyRequest(BaseModel):
    symbol: str | None = None
    entry: float
    sl: float
    tp: float | None = None
    equity: float = 1000.0
    risk_pct: float | None = None  # decimal, e.g. 0.005 = 0.5%


def _resolve_symbol_params(raw: str | None) -> tuple[str | None, int, float, bool]:
    """Return (full_symbol, precision_qty, min_order_qty, is_configured)."""
    if not raw or not raw.strip():
        return None, _DEFAULT_PRECISION_QTY, _DEFAULT_MIN_QTY, False

    from src.utils.symbol_utils import resolve_symbol
    from src.config.symbol_resolver import get_symbol_trade_params

    try:
        full = resolve_symbol(raw)
    except ValueError:
        return raw.strip().upper(), _DEFAULT_PRECISION_QTY, _DEFAULT_MIN_QTY, False

    try:
        params = get_symbol_trade_params(full)
        return (
            full,
            int(params["precision_qty"]),
            float(params.get("min_order_qty", 0.0)),
            True,
        )
    except KeyError:
        return full, _DEFAULT_PRECISION_QTY, _DEFAULT_MIN_QTY, False


@router.post("/qty")
def calculate_qty(req: QtyRequest) -> dict[str, Any]:
    """Risk-based position size, mirroring OrderExecutor's sizing math."""
    from src.utils.pipeline_utils import load_global_config
    from src.utils.math_utils import effective_entry_delta

    if req.entry <= 0 or req.sl <= 0:
        raise HTTPException(status_code=422, detail="entry and sl must be > 0")
    if abs(req.entry - req.sl) < 1e-12:
        raise HTTPException(status_code=422, detail="entry equals sl — stop distance is zero")
    if req.equity <= 0:
        raise HTTPException(status_code=422, detail="equity must be > 0")

    cfg = load_global_config()
    trade_mgmt = cfg.get("trade_management", {}) or {}
    taker_fee_rate = float(trade_mgmt.get("taker_fee_rate", 0.0) or 0.0)
    risk_pct = (
        float(req.risk_pct) if req.risk_pct is not None
        else float(trade_mgmt.get("risk_per_trade", 0.005))
    )
    if risk_pct <= 0 or risk_pct > 1:
        raise HTTPException(status_code=422, detail="risk must be in (0, 1] (decimal, e.g. 0.005)")

    symbol, precision, min_qty, configured = _resolve_symbol_params(req.symbol)

    max_loss = req.equity * risk_pct
    sl_delta = abs(req.entry - req.sl)
    eff_delta = effective_entry_delta(req.entry, req.sl, taker_fee_rate)
    raw_qty = max_loss / eff_delta
    qty = max(round(raw_qty, precision), min_qty)
    notional = qty * req.entry

    reward = abs(req.tp - req.entry) if req.tp is not None else None
    rr = (reward / sl_delta) if (reward is not None and sl_delta > 0) else None

    return {
        "symbol": symbol,
        "symbol_configured": configured,
        "precision_qty": precision,
        "min_order_qty": min_qty,
        "entry": req.entry,
        "sl": req.sl,
        "tp": req.tp,
        "equity": req.equity,
        "risk_pct": risk_pct,
        "max_loss": max_loss,
        "sl_delta": sl_delta,
        "sl_delta_pct": (sl_delta / req.entry * 100.0) if req.entry else 0.0,
        "taker_fee_rate": taker_fee_rate,
        "fee_per_unit": eff_delta - sl_delta,
        "effective_delta": eff_delta,
        "raw_qty": raw_qty,
        "qty": qty,
        "notional": notional,
        "leverage": (notional / req.equity) if req.equity else 0.0,
        "rr": rr,
        "below_min_qty": qty < min_qty if min_qty else False,
        "min_qty_forced_loss": (min_qty * eff_delta) if (min_qty and qty == min_qty) else None,
    }
