"""VP 结构策略（首个标准策略插件）。

锚点口径（owner 确认）：
- **入场锚点用 micro（15m）结构**——这是 15m 级别的交易；
- **目标（TP）用 macro（1h）结构的大目标**，找不到再退回 micro；
- 止损 = 入场 ∓ `structural_buffer_atr × micro ATR`；
- 校验（入场距离/止损宽度）也用 micro ATR。

行为：
- 趋势行情（TREND_UP/DOWN）→ 等回调到最近的 micro 结构位（limit）；
- 追单（*_MARKET）→ 现价入场、目标最近的 macro 结构位；
- RANGE 交给 value_fade；CHAOS/COILING/冲突/无结构 → HOLD。
"""
from __future__ import annotations

from typing import Any, Dict, List

from src.strategies.base import (
    Action,
    LONG,
    SHORT,
    MarketContext,
    OrderPlan,
)


def _levels(structure: Dict[str, Any]) -> List[float]:
    """一个周期的结构位（POC/VAH/VAL/HVN/LVN），去重升序。"""
    levels: List[float] = []
    for key in ("poc", "vah", "val"):
        if structure.get(key):
            levels.append(float(structure[key]))
    for node in (structure.get("hvn") or []) + (structure.get("lvn") or []):
        if node.get("price"):
            levels.append(float(node["price"]))
    return sorted({round(p, 8) for p in levels if p > 0})


class Strategy:
    id = "vp_structure"

    def __init__(self, config: Dict[str, Any]):
        self.cfg = config or {}
        self.min_rr = float(self.cfg.get("min_rr", 1.2))
        self.max_entry_distance_atr = float(self.cfg.get("max_entry_distance_atr", 1.0))
        self.structural_buffer_atr = float(self.cfg.get("structural_buffer_atr", 0.75))
        self.min_sl_atr = float(self.cfg.get("min_sl_atr", 0.5))
        self.allow_market = bool(self.cfg.get("allow_market", True))
        self.target_source = str(self.cfg.get("target_source", "macro")).lower()
        self.allowed_macro = list(self.cfg.get("allowed_macro") or ["TREND_UP", "TREND_DOWN"])

    @staticmethod
    def _context(ctx: MarketContext):
        micro = ctx.features.micro or {}
        macro = ctx.features.macro or {}
        price = float((micro.get("last") or {}).get("close") or 0.0)
        atr = float(((micro.get("indicators") or {}).get("atr")) or 0.0)
        micro_levels = _levels(micro.get("structure") or {})
        macro_levels = _levels(macro.get("structure") or {})
        return price, atr, micro_levels, macro_levels

    def evaluate(self, ctx: MarketContext) -> Action:
        read = ctx.read
        if read.micro == "HOLD":
            return Action.hold(self.id, "LLM micro=HOLD")
        direction = LONG if read.micro.startswith("LONG") else SHORT
        kind = "market" if read.micro.endswith("MARKET") else "limit"

        if kind == "market" and not self.allow_market:
            return Action.hold(self.id, "market entries disabled")
        if read.macro not in self.allowed_macro:
            return Action.hold(self.id, f"macro {read.macro} not in {self.allowed_macro}")
        if read.macro == "TREND_UP" and direction == SHORT:
            return Action.hold(self.id, "macro TREND_UP vs SHORT")
        if read.macro == "TREND_DOWN" and direction == LONG:
            return Action.hold(self.id, "macro TREND_DOWN vs LONG")

        price, atr, micro_levels, macro_levels = self._context(ctx)
        if atr <= 0:
            return Action.hold(self.id, "no ATR")

        supports = [p for p in micro_levels if p < price]
        resistances = [p for p in micro_levels if p > price]
        buffer = self.structural_buffer_atr * atr

        if direction == LONG:
            entry = price if kind == "market" else (supports[-1] if supports else None)
        else:
            entry = price if kind == "market" else (resistances[0] if resistances else None)
        if entry is None:
            return Action.hold(self.id, "no micro entry anchor")

        # TP：target_source=macro（大目标）或 micro（近目标）
        if direction == LONG:
            macro_targets = [p for p in macro_levels if p > entry]
            micro_targets = [p for p in micro_levels if p > entry]
            if self.target_source == "micro":
                tp = micro_targets[0] if micro_targets else None
            else:
                tp = macro_targets[0] if macro_targets else (micro_targets[0] if micro_targets else None)
            sl = entry - buffer
        else:
            macro_targets = [p for p in macro_levels if p < entry]
            micro_targets = [p for p in micro_levels if p < entry]
            if self.target_source == "micro":
                tp = micro_targets[-1] if micro_targets else None
            else:
                tp = macro_targets[-1] if macro_targets else (micro_targets[-1] if micro_targets else None)
            sl = entry + buffer
        if tp is None:
            return Action.hold(self.id, "no target anchor")

        order = OrderPlan(
            direction=direction, kind=kind,
            entry=round(entry, 8), tp=round(tp, 8), sl=round(sl, 8),
        )
        if not self._validate(order, price, atr):
            return Action.hold(self.id, "order failed self-validation")

        return Action(
            strategy_id=self.id,
            direction=direction,
            order=order,
            reference_price=price,
            meta={"macro": read.macro, "micro": read.micro, "rr": round(order.rr, 3)},
        )

    def _validate(self, order: OrderPlan, price: float, atr: float) -> bool:
        risk = abs(order.entry - order.sl)
        if risk <= 0:
            return False
        if risk / atr < self.min_sl_atr:
            return False
        if order.kind == "limit" and abs(order.entry - price) / atr > self.max_entry_distance_atr:
            return False
        if order.rr < self.min_rr:
            return False
        if order.direction == LONG and not (order.sl < order.entry < order.tp):
            return False
        if order.direction == SHORT and not (order.tp < order.entry < order.sl):
            return False
        return True
