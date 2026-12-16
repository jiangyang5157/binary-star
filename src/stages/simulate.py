"""纸面成交模拟（纯函数，audit / 回放用）——Stage 6 的核心。

约定：
- `forward_bars` 是**决策 bar 之后**的 K 线（无未来函数）；
- 限价单在 `fill_window` 根内若价格触及 entry 视为成交；
- 市价单在决策价成交；
- 成交后按 SL 先于 TP 的保守顺序扫描（同一根同时触及时算 SL，避免高估）；
- `pnl_r` = 毛 R − 往返手续费折算的 R（`taker_fee` 为**每边**费率，内部按 2× 扣）；
- `sl_slippage_buffer`：SL 成交价再差 buffer（live executor 的 stop-limit 缓冲；gap 同样再差；
  partial TP 后按剩余 qty；不改变触发时点；静态路径同样计入）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional

from src.strategies.base import OrderPlan
from src.execution.exit_policy import ExitPolicyConfig, ExitState, step


@dataclass
class TradeResult:
    filled: bool
    exit_reason: str = "no_fill"     # tp | sl | timeout | no_fill | no_data | bad_order
    entry_price: Optional[float] = None
    exit_price: Optional[float] = None
    pnl_r: Optional[float] = None
    bars_to_fill: Optional[int] = None
    bars_held: Optional[int] = None
    mae_r: Optional[float] = None              # 最大不利偏移（R）
    mfe_r: Optional[float] = None              # 最大有利偏移（R）
    unfilled_proximity_r: Optional[float] = None  # 未成交时限价单离成交多近（R）


def _finish(order: OrderPlan, entry: float, exit_price: float, risk: float,
            bars_held: Optional[int], bars_to_fill: Optional[int],
            reason: str, fee: float, mae: float = 0.0, mfe: float = 0.0) -> TradeResult:
    long_side = order.direction == "LONG"
    gross_r = ((exit_price - entry) if long_side else (entry - exit_price)) / risk
    fee_r = (2 * fee * entry) / risk if fee else 0.0
    return TradeResult(
        filled=True, exit_reason=reason, entry_price=round(entry, 8),
        exit_price=round(exit_price, 8), pnl_r=round(gross_r - fee_r, 4),
        bars_to_fill=bars_to_fill, bars_held=bars_held,
        mae_r=round(mae / risk, 4), mfe_r=round(mfe / risk, 4),
    )


def simulate_order(order: OrderPlan, forward_bars: List[Any], taker_fee: float = 0.0,
                   fill_window: int = 8,
                   exit_policy: Optional[ExitPolicyConfig] = None,
                   sl_slippage_buffer: float = 0.0) -> TradeResult:
    """模拟一张订单的成交与结局。

    - **pending timeout = ``fill_window``**：限价单最多等这么多根 bar，没等到 → ``no_fill``；
    - **成交后不设超时**：由 SL/TP + ExitPolicy 结束；数据走完仍未出场 → ``open``（未决）。
    """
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
        best: Optional[float] = None
        for bar in forward_bars[:fill_window]:
            dist = (bar.low - order.entry) if long_side else (order.entry - bar.high)
            dist = max(0.0, dist)
            best = dist if best is None else min(best, dist)
        return TradeResult(filled=False, exit_reason="no_fill",
                           unfilled_proximity_r=round(best / risk, 4) if best is not None else None)

    if exit_policy is not None:
        return _simulate_managed(order, entry, fill_idx, forward_bars, risk, taker_fee, exit_policy,
                                 sl_slippage_buffer)

    # 2) static exit scan (SL first — conservative), 同时跟踪 MAE/MFE；不设 post-fill 超时
    mae = mfe = 0.0
    for j in range(fill_idx, len(forward_bars)):
        bar = forward_bars[j]
        bars_held = j - fill_idx + 1
        if long_side:
            mae = max(mae, entry - bar.low)
            mfe = max(mfe, bar.high - entry)
            if bar.low <= order.sl:
                return _finish(order, entry, order.sl - sl_slippage_buffer, risk, bars_held, fill_idx,
                               "sl", taker_fee, mae, mfe)
            if bar.high >= order.tp:
                return _finish(order, entry, order.tp, risk, bars_held, fill_idx, "tp", taker_fee, mae, mfe)
        else:
            mae = max(mae, bar.high - entry)
            mfe = max(mfe, entry - bar.low)
            if bar.high >= order.sl:
                return _finish(order, entry, order.sl + sl_slippage_buffer, risk, bars_held, fill_idx,
                               "sl", taker_fee, mae, mfe)
            if bar.low <= order.tp:
                return _finish(order, entry, order.tp, risk, bars_held, fill_idx, "tp", taker_fee, mae, mfe)
    return TradeResult(filled=True, exit_reason="open", entry_price=round(entry, 8),
                       bars_to_fill=fill_idx, bars_held=len(forward_bars) - fill_idx,
                       mae_r=round(mae / risk, 4), mfe_r=round(mfe / risk, 4))


def _simulate_managed(order: OrderPlan, entry: float, fill_idx: int, bars: List[Any],
                      risk: float, fee: float,
                      policy: ExitPolicyConfig,
                      sl_slippage_buffer: float = 0.0) -> TradeResult:
    """按 ExitPolicy 管理仓位（breakeven / trailing / partial TP），返回加权 R；不设 post-fill 超时。"""
    long_side = order.direction == "LONG"
    state = ExitState(direction=order.direction, entry=entry, risk=risk,
                      sl=order.sl, tp=order.tp, best=entry, worst=entry)
    for j in range(fill_idx, len(bars)):
        bar = bars[j]
        res = step(state, bar, policy, fee)
        if res.exited:
            exit_price = res.exit_price
            if res.exit_reason == "sl" and sl_slippage_buffer:
                exit_price = (exit_price - sl_slippage_buffer) if long_side else (exit_price + sl_slippage_buffer)
            state.realized_price_pnl += (
                (exit_price - entry) if long_side else (entry - exit_price)) * state.qty
            return _managed_result(order, entry, exit_price, state, risk, fee,
                                   j - fill_idx + 1, fill_idx, res.exit_reason)

    # 数据走完仍未出场 → open（未决，不计入已平仓统计）
    return _managed_result(order, entry, None, state, risk, fee,
                           len(bars) - fill_idx, fill_idx, "open")


def _managed_result(order: OrderPlan, entry: float, exit_price: Optional[float], state: ExitState,
                    risk: float, fee: float, bars_held: int, bars_to_fill: int,
                    reason: str) -> TradeResult:
    long_side = order.direction == "LONG"
    mae = (entry - state.worst) if long_side else (state.worst - entry)
    mfe = (state.best - entry) if long_side else (entry - state.best)
    if exit_price is None or reason == "open":
        return TradeResult(
            filled=True, exit_reason="open", entry_price=round(entry, 8),
            exit_price=None, pnl_r=None,
            bars_to_fill=bars_to_fill, bars_held=bars_held,
            mae_r=round(mae / risk, 4), mfe_r=round(mfe / risk, 4),
        )
    pnl_r = state.realized_price_pnl / (risk * state.initial_qty) - (2 * fee * entry) / risk
    return TradeResult(
        filled=True, exit_reason=reason, entry_price=round(entry, 8),
        exit_price=round(exit_price, 8), pnl_r=round(pnl_r, 4),
        bars_to_fill=bars_to_fill, bars_held=bars_held,
        mae_r=round(mae / risk, 4), mfe_r=round(mfe / risk, 4),
    )
