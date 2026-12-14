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
        self.edge_zone_atr = float(self.cfg.get("edge_zone_atr", 0.5))
        self.require_rejection = bool(self.cfg.get("require_rejection", True))
        self.min_va_atr = float(self.cfg.get("min_va_atr", 2.0))
        self.quality_lookback_bars = int(self.cfg.get("quality_lookback_bars", 32))
        self.quality_tolerance_atr = float(self.cfg.get("quality_tolerance_atr", 0.25))

    def evaluate(self, ctx: MarketContext) -> Action:
        # 结构驱动：macro=RANGE 定域，价格靠近价值区边缘时反向挂限价单。
        # 不依赖 read.micro（fade 是反动量，micro 是动量信号）。
        read = ctx.read
        if read.macro not in self.allowed_macro:
            return Action.hold(self.id, f"macro {read.macro} not in {self.allowed_macro}")

        macro = ctx.features.macro or {}
        struct = macro.get("structure") or {}
        val, vah = struct.get("val"), struct.get("vah")
        if not val or not vah or vah <= val:
            return Action.hold(self.id, "missing/invalid value area")
        atr = float((macro.get("indicators") or {}).get("atr") or 0.0)
        if atr <= 0:
            return Action.hold(self.id, "no ATR")
        if read.macro_confidence == "low":
            return Action.hold(self.id, "low-confidence macro read")
        price = float(((ctx.features.micro or {}).get("last") or {}).get("close") or 0.0)
        if not (val < price < vah):
            return Action.hold(self.id, "price outside value area (range broken)")

        # 区间质量：VA 太窄 / 最近被破 -> 不可 fade
        if (vah - val) < self.min_va_atr * atr:
            return Action.hold(self.id, "value area too narrow to fade")
        if ctx.raw is not None:
            bars = (ctx.raw.micro or [])[-self.quality_lookback_bars:]
            if bars:
                tol = self.quality_tolerance_atr * atr
                if max(b.high for b in bars) > vah + tol or min(b.low for b in bars) < val - tol:
                    return Action.hold(self.id, "value area broken recently (not fadeable)")

        edge_zone = self.edge_zone_atr * atr
        buffer = self.structural_buffer_atr * atr
        last = (ctx.features.micro or {}).get("last") or {}
        bar_low = float(last.get("low") or price)
        bar_high = float(last.get("high") or price)
        bar_open = float(last.get("open") or price)
        bar_close = float(last.get("close") or price)

        # 反转确认：K 线触及边缘区 + 收盘不反向（拒绝破位）
        long_touch = bar_low <= val + edge_zone
        long_reject = (bar_close >= bar_open) if self.require_rejection else True
        short_touch = bar_high >= vah - edge_zone
        short_reject = (bar_close <= bar_open) if self.require_rejection else True

        if long_touch and long_reject:        # 下沿被拒绝 -> 做多
            order = OrderPlan(direction=LONG, kind="limit",
                              entry=round(val, 8), tp=round(vah, 8), sl=round(val - buffer, 8))
        elif short_touch and short_reject:    # 上沿被拒绝 -> 做空
            order = OrderPlan(direction=SHORT, kind="limit",
                              entry=round(vah, 8), tp=round(val, 8), sl=round(vah + buffer, 8))
        else:
            return Action.hold(self.id, "no rejection at a value-area edge")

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
