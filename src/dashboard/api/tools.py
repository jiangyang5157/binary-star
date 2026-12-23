"""Public, stateless dashboard utility endpoints (calculators).

These do NOT place orders and require no authentication. The sizing math mirrors
the live executor (``effective_entry_delta``: SL distance + round-trip fees),
so the quantity shown is the quantity the bot would actually size.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/tools", tags=["Tools"])

# Pure-math display precision when no exchange symbol is supplied.
_DISPLAY_PRECISION = 6


class QtyRequest(BaseModel):
    entry: float
    sl: float
    direction: str = "LONG"  # LONG | SHORT (also accepts BULLISH | BEARISH)
    tp: float | None = None
    # Primary input: absolute amount you are willing to lose (USDT).
    risk_usdt: float | None = None
    # Optional alternative: equity + risk fraction (decimal). Used only when
    # risk_usdt is not supplied.
    equity: float | None = None
    risk_pct: float | None = None
    # Optional exchange symbol; only affects qty rounding / min-order floor.
    symbol: str | None = None


def _normalize_direction(raw: str) -> str:
    d = (raw or "").strip().upper()
    if d in ("LONG", "BULLISH", "BUY"):
        return "LONG"
    if d in ("SHORT", "BEARISH", "SELL"):
        return "SHORT"
    raise HTTPException(status_code=422, detail="direction must be LONG or SHORT")


def _resolve_symbol_params(raw: str | None) -> tuple[str | None, int, float, bool]:
    """Return (full_symbol, precision_qty, min_order_qty, is_configured)."""
    if not raw or not raw.strip():
        return None, _DISPLAY_PRECISION, 0.0, False

    from src.pipeline.symbol_config import load_instruments, load_symbol_config, symbol_config_path
    from src.utils.symbol_utils import resolve_symbol

    try:
        full = resolve_symbol(raw)
    except ValueError:
        return raw.strip().upper(), _DISPLAY_PRECISION, 0.0, False

    configured = symbol_config_path(full).exists() or full in load_instruments()
    if not configured:
        return full, _DISPLAY_PRECISION, 0.0, False
    params = load_symbol_config(full)
    return full, int(params["precision_qty"]), float(params.get("min_order_qty", 0.0)), True


@router.post("/qty")
def calculate_qty(req: QtyRequest) -> dict[str, Any]:
    """Risk-based position size (entry, stop, optional target, risk amount)."""
    import yaml
    from src.utils.math_utils import effective_entry_delta
    from src.utils.path_utils import resolve_project_root

    direction = _normalize_direction(req.direction)

    if req.entry <= 0 or req.sl <= 0:
        raise HTTPException(status_code=422, detail="entry and sl must be > 0")
    if abs(req.entry - req.sl) < 1e-12:
        raise HTTPException(status_code=422, detail="entry equals sl — stop distance is zero")
    if req.tp is not None and req.tp <= 0:
        raise HTTPException(status_code=422, detail="tp must be > 0")

    # Direction consistency: the stop must be on the losing side, the target on
    # the winning side.
    if direction == "LONG" and req.sl >= req.entry:
        raise HTTPException(status_code=422, detail="long: stop loss must be below entry")
    if direction == "SHORT" and req.sl <= req.entry:
        raise HTTPException(status_code=422, detail="short: stop loss must be above entry")
    if req.tp is not None:
        if direction == "LONG" and req.tp <= req.entry:
            raise HTTPException(status_code=422, detail="long: target must be above entry")
        if direction == "SHORT" and req.tp >= req.entry:
            raise HTTPException(status_code=422, detail="short: target must be below entry")

    exec_path = Path(resolve_project_root()) / "config" / "execution.yaml"
    exec_cfg = yaml.safe_load(exec_path.read_text(encoding="utf-8")) if exec_path.exists() else {}
    trade_mgmt = {"taker_fee_rate": (exec_cfg or {}).get("taker_fee_rate", 0.001),
                  "risk_per_trade": 0.01}
    taker_fee_rate = float(trade_mgmt.get("taker_fee_rate", 0.001) or 0.0)

    if req.risk_usdt is not None:
        if req.risk_usdt <= 0:
            raise HTTPException(status_code=422, detail="risk_usdt must be > 0")
        max_loss = float(req.risk_usdt)
        equity_used = None
        risk_pct_used = None
    else:
        equity = float(req.equity) if req.equity is not None else 1000.0
        risk_pct = (
            float(req.risk_pct) if req.risk_pct is not None
            else float(trade_mgmt.get("risk_per_trade", 0.005))
        )
        if equity <= 0:
            raise HTTPException(status_code=422, detail="equity must be > 0")
        if risk_pct <= 0 or risk_pct > 1:
            raise HTTPException(status_code=422, detail="risk_pct must be in (0, 1] (decimal)")
        max_loss = equity * risk_pct
        equity_used, risk_pct_used = equity, risk_pct

    symbol, precision, min_qty, configured = _resolve_symbol_params(req.symbol)

    sl_delta = abs(req.entry - req.sl)
    eff_delta = effective_entry_delta(req.entry, req.sl, taker_fee_rate)
    raw_qty = max_loss / eff_delta
    qty = max(round(raw_qty, precision), min_qty)
    notional = qty * req.entry

    reward = abs(req.tp - req.entry) if req.tp is not None else None
    rr = (reward / sl_delta) if (reward is not None and sl_delta > 0) else None
    # Net USDT profit if TP is hit: price move minus round-trip fees on both legs.
    profit = None
    if reward is not None:
        profit = qty * reward - qty * taker_fee_rate * (req.entry + req.tp)

    notes: list[str] = []
    if min_qty and qty == min_qty > raw_qty:
        notes.append(
            f"min order qty ({min_qty}) exceeds risk sizing — actual loss would be "
            f"${min_qty * eff_delta:,.4f}"
        )

    return {
        "direction": direction,
        "qty": qty,
        "raw_qty": raw_qty,
        "notional": notional,
        "max_loss": max_loss,
        "entry": req.entry,
        "sl": req.sl,
        "tp": req.tp,
        "sl_delta": sl_delta,
        "sl_delta_pct": (sl_delta / req.entry * 100.0) if req.entry else 0.0,
        "taker_fee_rate": taker_fee_rate,
        "fee_per_unit": eff_delta - sl_delta,
        "effective_delta": eff_delta,
        "rr": rr,
        "profit": profit,
        "symbol": symbol,
        "symbol_configured": configured,
        "precision_qty": precision,
        "min_order_qty": min_qty,
        "equity": equity_used,
        "risk_pct": risk_pct_used,
        "leverage": (notional / equity_used) if equity_used else None,
        "notes": notes,
    }


@router.get("/forecast")
def forecast_view(symbol: str = "XAUTUSDT") -> dict[str, Any]:
    """Latest stored Step2F forecast view (read-only; never order/decision side effects)."""
    from src.pipeline.forecast.view import build_forecast_tool_view, supported_symbols
    from src.utils.symbol_utils import resolve_symbol

    try:
        sym = resolve_symbol(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if sym not in supported_symbols():
        raise HTTPException(
            status_code=404,
            detail=f"no TimesFM forecast view for {sym}; available: {', '.join(supported_symbols())}",
        )
    try:
        return build_forecast_tool_view(sym)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
