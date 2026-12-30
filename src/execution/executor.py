"""新执行器：下单原语（移植旧 order_executor 的 battle-tested 逻辑）+ 新配置。

- 进场：LIMIT → place_otoco_order（entry + TP/SL 一体）；
        MARKET → place_market_order（成交后由 ExitPolicy 逐步挂保护单）。
- 仓位管理（breakeven/trailing/partial TP）→ 交给 ExitPolicy + GuardianExitAdapter。
- 配置：config/instruments.yaml（精度/数量/滑点缓冲）+ per-strategy overrides.execution（经 symbol_config 合并）。
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
import math
from typing import Any, Optional

from src.pipeline.symbol_config import load_symbol_config


@dataclass
class ExecutorConfig:
    symbol: str
    precision_qty: int = 3
    precision_price: int = 1
    min_order_qty: float = 0.001
    sl_slippage_buffer: float = 0.0
    taker_fee_rate: float = 0.00075
    maker_fee_rate: Optional[float] = None
    min_notional_usdt: float = 5.0


def load_executor_config(symbol: str) -> ExecutorConfig:
    cfg = load_symbol_config(symbol)
    from src.execution.audit_params import cost_model
    cm = cost_model(symbol)
    min_notional = float(cfg.get("min_notional_usdt", 5.0))
    return ExecutorConfig(
        symbol=symbol,
        precision_qty=int(cfg["precision_qty"]),
        precision_price=int(cfg["precision_price"]),
        min_order_qty=float(cfg["min_order_qty"]),
        sl_slippage_buffer=float(cm.get("sl_slippage_buffer", cfg["sl_slippage_buffer"])),
        taker_fee_rate=float(cm["taker_fee_rate"]),
        maker_fee_rate=float(cm["maker_fee_rate"]),
        min_notional_usdt=max(0.0, min_notional),
    )


def entry_side(direction: str) -> str:
    """开仓方向 → 下单方向。"""
    return "BUY" if direction == "LONG" else "SELL"


def buffered_sl(sl: float, buffer: float, direction: str) -> float:
    """SL limit 偏移：LONG 触发下方，SHORT 触发上方（避免立即触发）。"""
    return sl + (buffer if direction == "SHORT" else -buffer)


def floor_decimal_qty(qty: float, precision_qty: int) -> float:
    """Exact Decimal ROUND_DOWN lot flooring (prevents IEEE-754 drift like 0.29*100 -> 28.9999 -> 0.28)."""
    if not math.isfinite(qty) or qty <= 0:
        return 0.0
    prec = max(0, int(precision_qty))
    q = Decimal(f"{qty:.12f}")
    step = Decimal("1") if prec == 0 else Decimal("1").scaleb(-prec)
    return float(q.quantize(step, rounding=ROUND_DOWN))


def round_trip_fee_per_unit(entry: float, cfg: ExecutorConfig, *,
                            fee: Optional[float] = None, maker_fee: Optional[float] = None,
                            order_type: str = "market") -> float:
    """Per-unit round-trip fee in quote currency (limit pays maker+taker; market pays 2*taker)."""
    taker = float(cfg.taker_fee_rate if fee is None else fee)
    if str(order_type or "market").lower() == "limit":
        if maker_fee is not None:
            maker = float(maker_fee)
        elif fee is None and cfg.maker_fee_rate is not None:
            maker = float(cfg.maker_fee_rate)
        else:
            maker = taker
        return (maker + taker) * entry
    return 2.0 * taker * entry


def effective_risk_per_unit(entry: float, sl: float, cfg: ExecutorConfig, *,
                            fee: Optional[float] = None, maker_fee: Optional[float] = None,
                            order_type: str = "market") -> float:
    """Per-unit worst-case risk = |entry - sl| + sl_slippage_buffer + round-trip fee."""
    return abs(entry - sl) + max(0.0, float(cfg.sl_slippage_buffer or 0.0)) + round_trip_fee_per_unit(
        entry, cfg, fee=fee, maker_fee=maker_fee, order_type=order_type
    )


def target_qty(entry: float, sl: float, cap_usdt: float, risk_usdt: float,
               cfg: ExecutorConfig, fee: Optional[float] = None,
               *, maker_fee: Optional[float] = None, order_type: str = "market",
               check_min_notional: bool = True) -> float:
    """仓位 = risk_usdt / (|entry-sl| + sl_slippage_buffer + 往返手续费)；名义价值不超过 cap，校验 min_qty 与 MIN_NOTIONAL。"""
    if not (math.isfinite(entry) and math.isfinite(sl) and math.isfinite(cap_usdt) and math.isfinite(risk_usdt)):
        return 0.0
    if entry <= 0 or sl <= 0 or cap_usdt <= 0 or risk_usdt <= 0 or abs(entry - sl) <= 0:
        return 0.0
    effective = effective_risk_per_unit(entry, sl, cfg, fee=fee, maker_fee=maker_fee, order_type=order_type)
    if effective <= 0:
        return 0.0
    qty = min(risk_usdt / effective, cap_usdt / entry)
    qty = floor_decimal_qty(qty, cfg.precision_qty)
    if qty < cfg.min_order_qty:
        return 0.0
    min_notional = float(getattr(cfg, "min_notional_usdt", 0.0) or 0.0)
    if check_min_notional and min_notional > 0 and (qty * entry) < min_notional:
        return 0.0
    return qty


class Executor:
    """把策略的 OrderPlan 落到交易所（管理交给 ExitPolicy）。"""

    def __init__(self, client: Any, symbol: str, cap_usdt: float = 100.0,
                 risk_usdt: float = 1.0, cfg: Optional[ExecutorConfig] = None):
        self.client = client
        self.symbol = symbol
        self.cap_usdt = cap_usdt
        self.risk_usdt = risk_usdt
        self.cfg = cfg or load_executor_config(symbol)

    def enter(self, action) -> Optional[dict]:
        """下单；返回 {order_id, qty, kind, direction} 或 None（被拒/数量不足）。"""
        order = getattr(action, "order", None)
        if order is None:
            return None
        qty = target_qty(order.entry, order.sl, self.cap_usdt, self.risk_usdt, self.cfg)
        if qty <= 0:
            return None
        side = entry_side(order.direction)
        if order.kind == "market":
            order_id = self._market_entry(side, qty)
        else:
            buffered = buffered_sl(order.sl, self.cfg.sl_slippage_buffer, order.direction)
            order_id = self.client.place_otoco_order(
                symbol=self.symbol, side=side, qty=qty,
                entry_price=order.entry, tp_price=order.tp,
                sl_trigger_price=order.sl, sl_limit_price=buffered,
            )
        if order_id is None:
            return None
        return {"order_id": order_id, "qty": qty, "kind": order.kind,
                "direction": order.direction}

    def _market_entry(self, side: str, qty: float) -> Optional[int]:
        place = getattr(self.client, "place_market_order", None)
        if place is None:
            return None
        return place(self.symbol, side, qty)
