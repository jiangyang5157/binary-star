"""Shared Binance Spot Cross Margin manual execution primitives.

Designed as the single source of truth for:
- ``scripts/manual_margin_order.py`` (operator / mobile-assisted CLI)
- Future workflow & Dashboard ``otoco_submit.py`` reuse (zero duplication)

All mutating operations are split into a read-only ``plan_*`` step (validation,
exact directional floor rounding, live ticker check, risk/reward preview) and an
explicit ``execute_*`` step.  Nothing here depends on ``LiveLoop``,
``ExecutionRunner``, or live loops.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_DOWN
import math
from typing import Any, Optional

from src.execution.executor import ExecutorConfig, buffered_sl, entry_side, load_executor_config, target_qty
from src.pipeline.symbol_config import execution_symbol_for, load_symbol_config
from src.utils.symbol_utils import get_quote_currency, resolve_symbol, split_symbol


class ManualOrderError(ValueError):
    """Validation or exchange precondition error for a manual margin action."""


def _resolve_exec_symbol(symbol: str) -> str:
    """Resolve a user symbol input to its real Binance execution symbol.

    Canonical / default-quote symbols (e.g. ``BTC``, ``BTCUSDT``) route through
    ``execution_symbol_for()`` (e.g. ``BTCFDUSD`` when configured in instruments.yaml),
    while explicit non-default stablecoin pairs (e.g. ``BTCFDUSD``, ``BTCUSDC``) are
    preserved verbatim.
    """
    sym = resolve_symbol(symbol)
    _, quote = split_symbol(sym)
    if quote != get_quote_currency().upper():
        return sym
    return execution_symbol_for(sym)


def _normalize_open_order(o: Any) -> dict:
    """Normalize either a raw Binance order dict or a MarginOrder dataclass."""
    if isinstance(o, dict):
        return {
            "orderId": o.get("orderId", o.get("order_id")),
            "orderListId": o.get("orderListId", o.get("order_list_id")),
            "side": o.get("side"),
            "type": o.get("type"),
            "price": o.get("price"),
            "stopPrice": o.get("stopPrice", o.get("stop_price")),
            "origQty": o.get("origQty", o.get("orig_qty")),
            "executedQty": o.get("executedQty", o.get("executed_qty")),
            "status": o.get("status"),
        }
    return {
        "orderId": getattr(o, "order_id", getattr(o, "orderId", None)),
        "orderListId": getattr(o, "order_list_id", getattr(o, "orderListId", None)),
        "side": getattr(o, "side", None),
        "type": getattr(o, "type", None),
        "price": getattr(o, "price", None),
        "stopPrice": getattr(o, "stop_price", getattr(o, "stopPrice", None)),
        "origQty": getattr(o, "orig_qty", getattr(o, "origQty", None)),
        "executedQty": getattr(o, "executed_qty", getattr(o, "executedQty", None)),
        "status": getattr(o, "status", None),
    }


def _close_quietly(client: Any) -> None:
    close = getattr(client, "close", None)
    if callable(close):
        try:
            close()
        except Exception:  # noqa: BLE001
            pass


def _make_client():
    from src.infrastructure.binance.margin_client import BinanceMarginClient
    return BinanceMarginClient()


def _positive(value: Any, label: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ManualOrderError(f"{label} must be a positive number")
    try:
        x = float(value)
    except (TypeError, ValueError) as exc:
        raise ManualOrderError(f"{label} must be a positive number") from exc
    if not math.isfinite(x) or x <= 0:
        raise ManualOrderError(f"{label} must be finite and > 0")
    return x


def normalize_side(side: str) -> str:
    s = str(side or "").strip().upper()
    if s in ("LONG", "BUY"):
        return "LONG"
    if s in ("SHORT", "SELL"):
        return "SHORT"
    raise ManualOrderError(f"side must be LONG or SHORT, got {side!r}")


def exit_side_for(side: str) -> str:
    return "SELL" if normalize_side(side) == "LONG" else "BUY"


def floor_qty(qty: float, precision_qty: int) -> float:
    """Exact decimal floor to ``precision_qty`` decimals (never rounds up)."""
    if not math.isfinite(qty) or qty <= 0:
        return 0.0
    p = max(0, int(precision_qty))
    quant = Decimal("1") if p == 0 else Decimal("1e-" + str(p))
    return float(Decimal(str(qty)).quantize(quant, rounding=ROUND_DOWN))


def compute_sl_limit_price(symbol: str, side: str, stop_loss: float,
                           cfg: Optional[ExecutorConfig] = None) -> float:
    """Compute buffered stop-limit price using instrument config (no Step4 dep)."""
    sym = _resolve_exec_symbol(symbol)
    ex = cfg or load_executor_config(sym)
    return float(buffered_sl(_positive(stop_loss, "stop_loss"), ex.sl_slippage_buffer, normalize_side(side)))


def validate_bracket(side: str, ref_price: float, stop_loss: float, take_profit: float, *,
                     ref_label: str = "entry") -> None:
    s = normalize_side(side)
    ref = _positive(ref_price, ref_label)
    sl = _positive(stop_loss, "stop_loss")
    tp = _positive(take_profit, "take_profit")
    if s == "LONG":
        if not (sl < ref < tp):
            raise ManualOrderError(
                f"LONG bracket invalid: require stop_loss ({sl}) < {ref_label} ({ref}) < take_profit ({tp})"
            )
    else:
        if not (tp < ref < sl):
            raise ManualOrderError(
                f"SHORT bracket invalid: require take_profit ({tp}) < {ref_label} ({ref}) < stop_loss ({sl})"
            )


def resolve_qty(symbol: str, *, qty: Optional[float] = None,
                cap_usdt: Optional[float] = None, risk_pct: Optional[float] = None,
                entry: Optional[float] = None, stop_loss: Optional[float] = None,
                cfg: Optional[ExecutorConfig] = None) -> tuple[float, dict]:
    """Resolve and floor executable qty from explicit qty OR (cap_usdt, risk_pct)."""
    sym = _resolve_exec_symbol(symbol)
    ex = cfg or load_executor_config(sym)
    if qty is not None and (cap_usdt is not None or risk_pct is not None):
        raise ManualOrderError("specify either qty or (cap_usdt + risk_pct), not both")
    if qty is not None:
        raw = _positive(qty, "qty")
        floored = floor_qty(raw, ex.precision_qty)
        if floored < ex.min_order_qty:
            raise ManualOrderError(
                f"qty {floored} (from {raw}) is below min_order_qty {ex.min_order_qty} for {sym}"
            )
        return floored, {"source": "explicit", "raw_qty": raw, "precision_qty": ex.precision_qty}

    if cap_usdt is None or risk_pct is None:
        raise ManualOrderError("must provide either qty or both cap_usdt and risk_pct")
    cap = _positive(cap_usdt, "cap_usdt")
    rpct = _positive(risk_pct, "risk_pct")
    if rpct > 100.0:
        raise ManualOrderError("risk_pct must be <= 100")
    ent = _positive(entry, "entry")
    sl = _positive(stop_loss, "stop_loss")
    risk_usdt = cap * rpct / 100.0
    sized = target_qty(ent, sl, cap, risk_usdt, ex)
    if sized <= 0:
        raise ManualOrderError(
            f"risk-sized qty is below min_order_qty {ex.min_order_qty} (cap={cap}, risk_pct={rpct}%)"
        )
    return sized, {
        "source": "risk_sized",
        "cap_usdt": cap,
        "risk_pct": rpct,
        "risk_usdt": round(risk_usdt, 4),
        "precision_qty": ex.precision_qty,
    }


def _symbol_tolerance(symbol: str) -> float:
    sym_cfg = load_symbol_config(symbol)
    return float(sym_cfg.get("net_qty_tolerance", 0.0001))


def get_symbol_status(symbol: str, *, client: Any = None) -> dict:
    """Read-only Binance Cross Margin snapshot for one symbol."""
    sym = _resolve_exec_symbol(symbol)
    ex = load_executor_config(sym)
    tol = _symbol_tolerance(sym)
    owns = client is None
    client = client or _make_client()
    try:
        ticker = float(client.get_ticker_price(sym) or 0.0)
        pos = client.get_symbol_position(sym)
        open_fn = getattr(client, "get_open_orders", None) or getattr(client, "get_active_orders", None)
        open_orders = (open_fn(sym) if callable(open_fn) else []) or []
        net_raw = float(pos.net_qty) if pos is not None else 0.0
        is_flat = abs(net_raw) < tol
        side = "FLAT" if is_flat else ("LONG" if net_raw > 0 else "SHORT")
        abs_net = 0.0 if is_flat else abs(net_raw)
        free = float(pos.free) if pos is not None else 0.0
        locked = float(pos.locked) if pos is not None else 0.0
        borrowed = float(pos.borrowed) if pos is not None else 0.0
        executable_qty = 0.0
        if side == "LONG":
            executable_qty = floor_qty(min(abs_net, free) if free > 0 else abs_net, ex.precision_qty)
        elif side == "SHORT":
            executable_qty = floor_qty(abs_net, ex.precision_qty)
        return {
            "symbol": sym,
            "ticker_price": ticker,
            "side": side,
            "net_qty_raw": net_raw,
            "abs_qty": abs_net,
            "executable_qty": executable_qty,
            "free": free,
            "locked": locked,
            "borrowed": borrowed,
            "net_qty_tolerance": tol,
            "precision_qty": ex.precision_qty,
            "precision_price": ex.precision_price,
            "min_order_qty": ex.min_order_qty,
            "open_orders_count": len(open_orders),
            "open_orders": [_normalize_open_order(o) for o in open_orders],
        }
    finally:
        if owns:
            _close_quietly(client)


def plan_otoco(symbol: str, side: str, *, entry: float, stop_loss: float, take_profit: float,
               qty: Optional[float] = None, cap_usdt: Optional[float] = None,
               risk_pct: Optional[float] = None, client: Any = None,
               fetch_ticker: bool = True) -> dict:
    """Validate and build a dry-run preview for an independent Margin OTOCO LIMIT ticket.

    Does NOT check whether the account already holds a position on ``symbol``.
    """
    sym = _resolve_exec_symbol(symbol)
    s = normalize_side(side)
    ent = _positive(entry, "entry")
    sl = _positive(stop_loss, "stop_loss")
    tp = _positive(take_profit, "take_profit")
    validate_bracket(s, ent, sl, tp, ref_label="entry")

    ex = load_executor_config(sym)
    final_qty, qty_meta = resolve_qty(
        sym, qty=qty, cap_usdt=cap_usdt, risk_pct=risk_pct,
        entry=ent, stop_loss=sl, cfg=ex,
    )
    sl_limit = compute_sl_limit_price(sym, s, sl, cfg=ex)

    ticker = None
    warnings: list[str] = []
    if fetch_ticker:
        owns = client is None
        c = client or _make_client()
        try:
            t = float(c.get_ticker_price(sym) or 0.0)
            ticker = t if t > 0 else None
        finally:
            if owns:
                _close_quietly(c)
        if ticker is not None:
            if s == "LONG" and ent >= ticker:
                warnings.append(f"LONG limit {ent} >= live ticker {ticker}: may fill immediately as taker")
            elif s == "SHORT" and ent <= ticker:
                warnings.append(f"SHORT limit {ent} <= live ticker {ticker}: may fill immediately as taker")

    sl_delta = abs(ent - sl)
    tp_delta = abs(tp - ent)
    fee_rt = 2.0 * ex.taker_fee_rate * ent
    notional = final_qty * ent
    max_loss = final_qty * (sl_delta + fee_rt)
    est_profit = final_qty * max(0.0, tp_delta - fee_rt)
    rr = tp_delta / sl_delta if sl_delta > 0 else 0.0

    return {
        "action": "otoco",
        "symbol": sym,
        "side": s,
        "order_side": entry_side(s),
        "qty": final_qty,
        "qty_meta": qty_meta,
        "entry_price": ent,
        "stop_loss": sl,
        "sl_limit_price": sl_limit,
        "take_profit": tp,
        "live_ticker": ticker,
        "notional_usdt": round(notional, 2),
        "est_max_loss_usdt": round(max_loss, 2),
        "est_net_profit_usdt": round(est_profit, 2),
        "rr": round(rr, 2),
        "taker_fee_rate": ex.taker_fee_rate,
        "side_effect_type": "AUTO_BORROW_REPAY",
        "ignores_existing_position": True,
        "warnings": warnings,
    }


def execute_otoco(plan: dict, *, client: Any = None) -> dict:
    """Submit a planned independent native Binance Cross Margin OTOCO."""
    if plan.get("action") != "otoco":
        raise ManualOrderError("plan is not an otoco plan")
    owns = client is None
    client = client or _make_client()
    try:
        resp = client.place_otoco_order_response(
            symbol=str(plan["symbol"]),
            side=str(plan["order_side"]),
            qty=float(plan["qty"]),
            entry_price=float(plan["entry_price"]),
            tp_price=float(plan["take_profit"]),
            sl_trigger_price=float(plan["stop_loss"]),
            sl_limit_price=float(plan["sl_limit_price"]),
        )
    finally:
        if owns:
            _close_quietly(client)
    if not resp or resp.get("orderListId") is None:
        raise ManualOrderError(
            "Binance did not return an OTOCO orderListId; check open orders on Binance before retrying"
        )
    order_ids = [
        r.get("orderId")
        for r in (resp.get("orderReports") or resp.get("orders") or [])
        if r.get("orderId") is not None
    ]
    return {
        "submitted": True,
        "action": "otoco",
        "symbol": plan["symbol"],
        "order_list_id": int(resp["orderListId"]),
        "list_order_status": resp.get("listOrderStatus"),
        "order_ids": order_ids,
        "plan": plan,
    }


def plan_attach_oco(symbol: str, *, stop_loss: float, take_profit: float,
                    qty: Optional[float] = None, side: Optional[str] = None,
                    client: Any = None) -> dict:
    """Validate and build a dry-run preview to attach OCO TP/SL to an existing Binance position."""
    sym = _resolve_exec_symbol(symbol)
    sl = _positive(stop_loss, "stop_loss")
    tp = _positive(take_profit, "take_profit")
    ex = load_executor_config(sym)

    owns = client is None
    c = client or _make_client()
    try:
        status = get_symbol_status(sym, client=c)
    finally:
        if owns:
            _close_quietly(c)

    ticker = float(status["ticker_price"] or 0.0)
    if ticker <= 0:
        raise ManualOrderError(f"cannot fetch live ticker price for {sym}")

    pos_side = status["side"]
    resolved_side = normalize_side(side) if side else pos_side
    if resolved_side == "FLAT":
        raise ManualOrderError(
            f"no open position detected on {sym} (net_qty={status['net_qty_raw']}, tol={status['net_qty_tolerance']})"
        )
    if side and pos_side != "FLAT" and resolved_side != pos_side:
        raise ManualOrderError(
            f"specified side {resolved_side} conflicts with live Binance position {pos_side} ({status['net_qty_raw']})"
        )

    validate_bracket(resolved_side, ticker, sl, tp, ref_label="live_ticker")

    warnings: list[str] = []
    if status["open_orders_count"] > 0:
        warnings.append(
            f"symbol already has {status['open_orders_count']} open order(s); verify free balance or cancel old OCO first"
        )

    if qty is not None:
        raw_qty = _positive(qty, "qty")
        final_qty = floor_qty(raw_qty, ex.precision_qty)
        qty_source = "explicit"
    else:
        raw_qty = float(status["abs_qty"])
        if resolved_side == "LONG":
            # Never exceed free balance on SELL OCO (prevents Binance -2010 Insufficient balance).
            usable = min(raw_qty, float(status["free"])) if float(status["free"]) > 0 else raw_qty
            final_qty = floor_qty(usable, ex.precision_qty)
            if float(status["locked"]) > 0:
                warnings.append(
                    f"locked base balance={status['locked']} excluded; OCO sized to free balance {final_qty}"
                )
        else:
            final_qty = floor_qty(raw_qty, ex.precision_qty)
        qty_source = "position_auto"

    if final_qty < ex.min_order_qty:
        raise ManualOrderError(
            f"OCO qty {final_qty} is below min_order_qty {ex.min_order_qty} for {sym}"
        )

    sl_limit = compute_sl_limit_price(sym, resolved_side, sl, cfg=ex)
    exit_side = exit_side_for(resolved_side)
    return {
        "action": "oco",
        "symbol": sym,
        "position_side": resolved_side,
        "exit_side": exit_side,
        "qty": final_qty,
        "qty_source": qty_source,
        "position_net_qty_raw": status["net_qty_raw"],
        "live_ticker": ticker,
        "stop_loss": sl,
        "sl_limit_price": sl_limit,
        "take_profit": tp,
        "notional_at_ticker_usdt": round(final_qty * ticker, 2),
        "dist_to_sl_pct": round(abs(ticker - sl) / ticker * 100.0, 2),
        "dist_to_tp_pct": round(abs(tp - ticker) / ticker * 100.0, 2),
        "side_effect_type": "AUTO_REPAY",
        "open_orders_count": status["open_orders_count"],
        "warnings": warnings,
    }


def execute_attach_oco(plan: dict, *, client: Any = None) -> dict:
    """Place an OCO TP/SL exit order for an existing Binance Cross Margin position."""
    if plan.get("action") != "oco":
        raise ManualOrderError("plan is not an oco plan")
    owns = client is None
    client = client or _make_client()
    try:
        ok = bool(client.place_oco_order(
            symbol=str(plan["symbol"]),
            side=str(plan["exit_side"]),
            qty=float(plan["qty"]),
            price=float(plan["take_profit"]),
            stop_price=float(plan["stop_loss"]),
            stop_limit_price=float(plan["sl_limit_price"]),
        ))
    finally:
        if owns:
            _close_quietly(client)
    if not ok:
        raise ManualOrderError(
            "Binance rejected OCO placement; inspect logs and open orders on Binance"
        )
    return {"submitted": True, "action": "oco", "symbol": plan["symbol"], "plan": plan}


def cancel_open_orders(symbol: str, *, order_list_id: Optional[int] = None,
                       client: Any = None) -> dict:
    """Cancel one OCO/OTOCO order list or all open margin orders for ``symbol``."""
    sym = _resolve_exec_symbol(symbol)
    owns = client is None
    client = client or _make_client()
    try:
        if order_list_id is not None:
            ok = bool(client.cancel_margin_order_list(sym, int(order_list_id)))
            scope = f"order_list:{int(order_list_id)}"
        else:
            ok = bool(client.cancel_all_symbol_orders(sym))
            scope = "all_symbol_orders"
    finally:
        if owns:
            _close_quietly(client)
    if not ok:
        raise ManualOrderError(f"cancel failed for {sym} ({scope})")
    return {"cancelled": True, "symbol": sym, "scope": scope}


def close_position_market(symbol: str, *, cancel_orders_first: bool = True,
                          client: Any = None) -> dict:
    """Cancel open orders (optional, default True) and market-close the symbol's net position."""
    sym = _resolve_exec_symbol(symbol)
    ex = load_executor_config(sym)
    owns = client is None
    client = client or _make_client()
    try:
        status = get_symbol_status(sym, client=client)
        if status["side"] == "FLAT":
            return {"closed": True, "symbol": sym, "note": "already_flat", "status": status}
        if cancel_orders_first and status["open_orders_count"] > 0:
            if not client.cancel_all_symbol_orders(sym):
                raise ManualOrderError(f"failed to cancel existing open orders before close on {sym}")
            status = get_symbol_status(sym, client=client)
        qty = floor_qty(float(status["abs_qty"]), ex.precision_qty)
        if qty < ex.min_order_qty:
            raise ManualOrderError(
                f"position qty {qty} is below min_order_qty {ex.min_order_qty}; cannot market-close"
            )
        exit_side = exit_side_for(status["side"])
        resp = client.client.new_margin_order(
            symbol=sym,
            side=exit_side,
            type="MARKET",
            quantity=qty,
            sideEffectType="AUTO_REPAY",
        )
        return {
            "closed": True,
            "symbol": sym,
            "closed_side": status["side"],
            "order_side": exit_side,
            "qty": qty,
            "order_id": (resp or {}).get("orderId"),
        }
    finally:
        if owns:
            _close_quietly(client)
