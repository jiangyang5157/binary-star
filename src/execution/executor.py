"""新执行器：下单原语（移植旧 order_executor 的 battle-tested 逻辑）+ 新配置。

- 进场：LIMIT → place_otoco_order（entry + TP/SL 一体）；
        MARKET → place_market_order（成交后由 ExitPolicy 逐步挂保护单）。
- 仓位管理（breakeven/trailing/partial TP）→ 交给 ExitPolicy + GuardianExitAdapter。
- 配置：config/instruments.yaml（精度/数量/滑点缓冲）+ per-strategy overrides.execution（经 symbol_config 合并）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional

from src.pipeline.symbol_config import load_symbol_config


@dataclass
class ExecutorConfig:
    symbol: str
    precision_qty: int = 3
    precision_price: int = 1
    min_order_qty: float = 0.001
    sl_slippage_buffer: float = 0.0
    taker_fee_rate: float = 0.001


def load_executor_config(symbol: str) -> ExecutorConfig:
    cfg = load_symbol_config(symbol)
    from src.execution.audit_params import taker_fee_rate
    return ExecutorConfig(
        symbol=symbol,
        precision_qty=int(cfg["precision_qty"]),
        precision_price=int(cfg["precision_price"]),
        min_order_qty=float(cfg["min_order_qty"]),
        sl_slippage_buffer=float(cfg["sl_slippage_buffer"]),
        taker_fee_rate=float(taker_fee_rate()),
    )


def entry_side(direction: str) -> str:
    """开仓方向 → 下单方向。"""
    return "BUY" if direction == "LONG" else "SELL"


def buffered_sl(sl: float, buffer: float, direction: str) -> float:
    """SL limit 偏移：LONG 触发下方，SHORT 触发上方（避免立即触发）。"""
    return sl + (buffer if direction == "SHORT" else -buffer)


def target_qty(entry: float, sl: float, cap_usdt: float, risk_usdt: float,
               cfg: ExecutorConfig, fee: Optional[float] = None) -> float:
    """仓位 = risk_usdt / (|entry-sl| + 往返手续费)；名义价值不超过 cap。"""
    fee = cfg.taker_fee_rate if fee is None else fee
    risk = abs(entry - sl)
    effective = risk + 2 * fee * entry
    if effective <= 0:
        return 0.0
    qty = risk_usdt / effective
    if entry > 0:
        qty = min(qty, cap_usdt / entry)
    factor = 10 ** cfg.precision_qty
    qty = math.floor(qty * factor) / factor
    return qty if qty >= cfg.min_order_qty else 0.0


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
