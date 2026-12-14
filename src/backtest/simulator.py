"""纸面成交模拟（纯函数，Backtest 用）。

约定：
- `forward_bars` 是**决策 bar 之后**的 K 线（无未来函数）；
- 限价单在 `fill_window` 根内若价格触及 entry 视为成交；
- 市价单在决策价成交；
- 成交后按 SL 先于 TP 的保守顺序扫描（同一根同时触及时算 SL，避免高估）；
- `pnl_r` = 毛 R − 往返手续费折算的 R。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional

from src.strategies.base import OrderPlan


@dataclass
class TradeResult:
    filled: bool
    exit_reason: str = "no_fill"     # tp | sl | timeout | no_fill | no_data | bad_order
    entry_price: Optional[float] = None
    exit_price: Optional[float] = None
    pnl_r: Optional[float] = None
    bars_to_fill: Optional[int] = None
    bars_held: Optional[int] = None


def _finish(order: OrderPlan, entry: float, exit_price: float, risk: float,
            bars_held: Optional[int], bars_to_fill: Optional[int],
            reason: str, fee: float) -> TradeResult:
    long_side = order.direction == "LONG"
    gross_r = ((exit_price - entry) if long_side else (entry - exit_price)) / risk
    fee_r = (2 * fee * entry) / risk if fee else 0.0
    return TradeResult(
        filled=True, exit_reason=reason, entry_price=round(entry, 8),
        exit_price=round(exit_price, 8), pnl_r=round(gross_r - fee_r, 4),
        bars_to_fill=bars_to_fill, bars_held=bars_held,
    )


def simulate_order(order: OrderPlan, forward_bars: List[Any], taker_fee: float = 0.0,
                   fill_window: int = 8, max_bars: int = 48) -> TradeResult:
    """模拟一张订单的成交与结局。"""
    if not forward_bars:
        return TradeResult(filled=False, exit_reason="no_data")
    long_side = order.direction == "LONG"
    risk = abs(order.entry - order.sl)
    if risk <= 0:
        return TradeResult(filled=False, exit_reason="bad_order")

    # 1) fill
    entry: Optional[float] = None
    fill_idx: Optional[int] = None
    if order.kind == "market":
        entry, fill_idx = order.entry, 0
    else:
        for i, bar in enumerate(forward_bars[:fill_window]):
            if long_side:
                hit = bar.low <= order.entry
            else:
                hit = bar.high >= order.entry
            if hit:
                entry, fill_idx = order.entry, i
                break
    if entry is None or fill_idx is None:
        return TradeResult(filled=False, exit_reason="no_fill")

    # 2) exit scan (SL first — conservative)
    for j in range(fill_idx, min(len(forward_bars), fill_idx + max_bars)):
        bar = forward_bars[j]
        bars_held = j - fill_idx + 1
        if long_side:
            if bar.low <= order.sl:
                return _finish(order, entry, order.sl, risk, bars_held, fill_idx, "sl", taker_fee)
            if bar.high >= order.tp:
                return _finish(order, entry, order.tp, risk, bars_held, fill_idx, "tp", taker_fee)
        else:
            if bar.high >= order.sl:
                return _finish(order, entry, order.sl, risk, bars_held, fill_idx, "sl", taker_fee)
            if bar.low <= order.tp:
                return _finish(order, entry, order.tp, risk, bars_held, fill_idx, "tp", taker_fee)
    return TradeResult(filled=True, exit_reason="timeout", entry_price=round(entry, 8),
                       bars_to_fill=fill_idx,
                       bars_held=min(len(forward_bars) - fill_idx, max_bars))
