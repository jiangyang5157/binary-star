"""价值区反向策略（fade）：只在 RANGE 行情，于价值区边界反向挂限价单。

- 价格在价值区内（VAL < price < VAH）才做；
- LONG_LIMIT：入场在 VAL（下沿），目标 VAH（上沿），止损在 VAL 外侧；
- SHORT_LIMIT：入场在 VAH（上沿），目标 VAL（下沿），止损在 VAH 外侧；
- 追单（*_MARKET）不做——fade 只在边界等价格回来；
- 其他 macro / 结构不足 → HOLD。
"""
from __future__ import annotations

from typing import Any, Dict

from src.strategies.base import Action, LONG, SHORT, MarketContext, OrderPlan


class Strategy:
    id = "value_fade"

    def __init__(self, config: Dict[str, Any]):
        self.cfg = config or {}
        self.min_rr = float(self.cfg.get("min_rr", 1.2))
        self.max_entry_distance_atr = float(self.cfg.get("max_entry_distance_atr", 1.5))
        self.structural_buffer_atr = float(self.cfg.get("structural_buffer_atr", 0.75))
        self.min_sl_atr = float(self.cfg.get("min_sl_atr", 0.5))
        self.allowed_macro = list(self.cfg.get("allowed_macro") or ["RANGE"])

    def evaluate(self, ctx: MarketContext) -> Action:
        read = ctx.read
        if read.macro not in self.allowed_macro:
            return Action.hold(self.id, f"macro {read.macro} not in {self.allowed_macro}")
        if read.micro not in ("LONG_LIMIT", "SHORT_LIMIT"):
            return Action.hold(self.id, "value fade only takes passive limit entries")

        macro = ctx.features.macro or {}
        struct = macro.get("structure") or {}
        val, vah = struct.get("val"), struct.get("vah")
        if not val or not vah or vah <= val:
            return Action.hold(self.id, "missing/invalid value area")
        atr = float((macro.get("indicators") or {}).get("atr") or 0.0)
        if atr <= 0:
            return Action.hold(self.id, "no ATR")
        price = float(((ctx.features.micro or {}).get("last") or {}).get("close") or 0.0)
        if not (val < price < vah):
            return Action.hold(self.id, "price outside value area (range broken)")

        buffer = self.structural_buffer_atr * atr
        if read.micro == "LONG_LIMIT":
            order = OrderPlan(direction=LONG, kind="limit",
                              entry=round(val, 8), tp=round(vah, 8), sl=round(val - buffer, 8))
        else:
            order = OrderPlan(direction=SHORT, kind="limit",
                              entry=round(vah, 8), tp=round(val, 8), sl=round(vah + buffer, 8))

        if not self._validate(order, price, atr):
            return Action.hold(self.id, "order failed self-validation")
        return Action(strategy_id=self.id, direction=order.direction, order=order,
                      reference_price=price,
                      meta={"macro": read.macro, "micro": read.micro, "rr": round(order.rr, 3)})

    def _validate(self, order: OrderPlan, price: float, atr: float) -> bool:
        risk = abs(order.entry - order.sl)
        if risk <= 0 or risk / atr < self.min_sl_atr:
            return False
        if abs(order.entry - price) / atr > self.max_entry_distance_atr:
            return False
        if order.rr < self.min_rr:
            return False
        if order.direction == LONG and not (order.sl < order.entry < order.tp):
            return False
        if order.direction == SHORT and not (order.tp < order.entry < order.sl):
            return False
        return True
