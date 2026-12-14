"""实盘 Guardian 适配器：把 ExitPolicy 的纯决策映射到 executor 操作。

C1：先写可测的适配层，**不接入旧 daemon**；等新执行循环就绪再接（C2）。
client 需实现：cancel_all_symbol_orders / place_oco_order /
execute_partial_market_close / execute_market_close。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional

from src.execution.exit_policy import ExitPolicyConfig, ExitState, StepResult, step


@dataclass
class ExecutorCfg:
    precision_qty: int = 3
    min_order_qty: float = 0.001
    sl_slippage_buffer: float = 0.0
    taker_fee_rate: float = 0.0004


def _exit_side(direction: str) -> str:
    return "SELL" if direction == "LONG" else "BUY"


def _round_qty(qty: float, precision: int) -> float:
    factor = 10 ** precision
    return math.floor(qty * factor) / factor


def _buffered_sl(sl: float, buffer: float, direction: str) -> float:
    return sl - buffer if direction == "LONG" else sl + buffer


class GuardianExitAdapter:
    """把 ExitPolicy 的决策映射到 MarginOrderExecutor 的 client 操作。"""

    def __init__(self, client: Any, symbol: str, direction: str,
                 policy: ExitPolicyConfig, cfg: Optional[ExecutorCfg] = None):
        self.client = client
        self.symbol = symbol
        self.direction = direction
        self.policy = policy
        self.cfg = cfg or ExecutorCfg()

    def build_state(self, entry: float, sl: float, tp: float, qty: float) -> ExitState:
        risk = abs(entry - sl)
        return ExitState(direction=self.direction, entry=entry, risk=risk, sl=sl, tp=tp,
                         qty=qty, initial_qty=qty, best=entry, worst=entry)

    def on_bar(self, state: ExitState, bar) -> StepResult:
        """推进一根 bar 并把决策落到 client。"""
        res = step(state, bar, self.policy, self.cfg.taker_fee_rate)
        self._apply(res, state)
        return res

    def protect(self, state: ExitState) -> bool:
        """给已成交仓位挂保护 OCO（市价进场后调用）。"""
        return self._place_oco(state)

    def _place_oco(self, state: ExitState) -> bool:
        remaining = _round_qty(state.qty, self.cfg.precision_qty)
        if remaining < self.cfg.min_order_qty:
            return self.client.execute_market_close(self.symbol)
        buffered = _buffered_sl(state.sl, self.cfg.sl_slippage_buffer, self.direction)
        return self.client.place_oco_order(
            self.symbol, _exit_side(self.direction), remaining,
            price=state.tp, stop_price=state.sl, stop_limit_price=buffered)

    def _apply(self, res: StepResult, state: ExitState) -> None:
        if res.exited:
            # 仓位应已由 OCO(TP/SL) 平掉；这里只清理残余挂单
            self.client.cancel_all_symbol_orders(self.symbol)
            return

        if res.partial_qty > 0:
            if not self.client.cancel_all_symbol_orders(self.symbol):
                return
            qty = _round_qty(res.partial_qty, self.cfg.precision_qty)
            if qty < self.cfg.min_order_qty:
                return
            filled = self.client.execute_partial_market_close(
                self.symbol, _exit_side(self.direction), qty)
            if filled is None:
                self.client.execute_market_close(self.symbol)   # 应急平仓
                return
            state.qty += (res.partial_qty - filled)             # 用实际成交修正剩余
            self._place_oco(state)
            return

        if res.moved_sl is not None:
            if not self.client.cancel_all_symbol_orders(self.symbol):
                return
            self._place_oco(state)
