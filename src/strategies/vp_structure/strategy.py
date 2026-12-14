"""VP 结构策略（首个标准策略插件）。

逻辑：用 macro 周期的 VP 结构（POC/VAH/VAL/HVN/LVN）找"价值区"支撑/阻力，
结合 Step 3 的宏观/微观读盘决定方向与挂单方式（限价 vs 市价），产出 1 个订单。
- 趋势行情（TREND_UP/DOWN）→ 等回调到最近的同侧结构位（limit）；
- 震荡行情（RANGE）→ 价值区边界反向（limit）；
- 追单（*_MARKET）→ 现价入场、目标最近结构位；
- CHAOS / COILING / 宏观微观冲突 / 无结构 → HOLD。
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


class Strategy:
    id = "vp_structure"

    def __init__(self, config: Dict[str, Any]):
        self.cfg = config or {}
        self.min_rr = float(self.cfg.get("min_rr", 1.2))
        self.max_entry_distance_atr = float(self.cfg.get("max_entry_distance_atr", 1.0))
        self.structural_buffer_atr = float(self.cfg.get("structural_buffer_atr", 0.75))
        self.min_sl_atr = float(self.cfg.get("min_sl_atr", 0.5))
        self.allow_market = bool(self.cfg.get("allow_market", True))
        self.skip_chaos = bool(self.cfg.get("skip_chaos", True))
        self.skip_coiling = bool(self.cfg.get("skip_coiling", True))

    # ── structure helpers ───────────────────────────────────────────────

    @staticmethod
    def _anchors(ctx: MarketContext):
        macro = ctx.features.macro or {}
        struct = macro.get("structure") or {}
        micro = ctx.features.micro or {}
        price = float((micro.get("last") or {}).get("close") or 0.0)

        levels: List[float] = []
        for key in ("poc", "vah", "val"):
            if struct.get(key):
                levels.append(float(struct[key]))
        for node in (struct.get("hvn") or []) + (struct.get("lvn") or []):
            if node.get("price"):
                levels.append(float(node["price"]))

        deduped = sorted({round(p, 8) for p in levels if p > 0})
        supports = [p for p in deduped if p < price]
        resistances = [p for p in deduped if p > price]
        return price, supports, resistances

    # ── main entry ──────────────────────────────────────────────────────

    def evaluate(self, ctx: MarketContext) -> Action:
        read = ctx.read
        if read.micro == "HOLD":
            return Action.hold(self.id, "LLM micro=HOLD")
        direction = LONG if read.micro.startswith("LONG") else SHORT
        kind = "market" if read.micro.endswith("MARKET") else "limit"

        if kind == "market" and not self.allow_market:
            return Action.hold(self.id, "market entries disabled")
        if self.skip_chaos and read.macro == "CHAOS":
            return Action.hold(self.id, "CHAOS — VP strategy skips")
        if self.skip_coiling and read.macro == "COILING":
            return Action.hold(self.id, "COILING — wait for breakout")
        if read.macro == "TREND_UP" and direction == SHORT:
            return Action.hold(self.id, "macro TREND_UP vs SHORT")
        if read.macro == "TREND_DOWN" and direction == LONG:
            return Action.hold(self.id, "macro TREND_DOWN vs LONG")

        price, supports, resistances = self._anchors(ctx)
        atr = float(((ctx.features.macro or {}).get("indicators") or {}).get("atr") or 0.0)
        if atr <= 0:
            return Action.hold(self.id, "no ATR")
        if not supports or not resistances:
            return Action.hold(self.id, "insufficient structure anchors")

        buffer = self.structural_buffer_atr * atr
        if direction == LONG:
            entry = price if kind == "market" else supports[-1]   # nearest support
            tp = resistances[0]                                   # nearest resistance
            sl = entry - buffer
        else:
            entry = price if kind == "market" else resistances[0]  # nearest resistance
            tp = supports[-1]                                      # nearest support
            sl = entry + buffer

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
            meta={"macro": read.macro, "micro": read.micro, "rr": round(order.rr, 3)},
        )

    # ── self-validation ─────────────────────────────────────────────────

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
