"""Exit policies for the execution core.

v1: FixedSlTpPolicy — fixed SL/TP only (SL-first, gap-through). It deliberately does
NOT carry legacy BE/trailing/partial defaults. Future policies can implement the same
Protocol and be injected into PaperBroker/runner without touching order plumbing.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol

from src.execution.brokers import Position


@dataclass(frozen=True)
class ExitDecision:
    price: float
    reason: str               # tp | sl | timeout | manual
    ts: int
    gap_stop: bool = False


def _v(bar, key: str) -> float:
    return float(bar[key]) if isinstance(bar, dict) else float(getattr(bar, key))


def _ts(bar) -> int:
    return int(bar["open_time"] if isinstance(bar, dict) else bar.open_time)


class ExitPolicy(Protocol):
    def protect(self, broker, position: Position) -> bool: ...
    def on_bar(self, position: Position, bar) -> Optional[ExitDecision]: ...


class FixedSlTpPolicy:
    """Fixed SL/TP, SL-first, gap-through (no BE / trailing / partial)."""

    def __init__(self, sl_slippage_buffer: float = 0.0):
        self.sl_slippage_buffer = float(sl_slippage_buffer or 0.0)

    def protect(self, broker, position: Position) -> bool:
        if position.stop_loss is None or position.take_profit is None:
            return False
        exit_side = "SELL" if position.side == "LONG" else "BUY"
        stop_limit = (position.stop_loss - self.sl_slippage_buffer if position.side == "LONG"
                      else position.stop_loss + self.sl_slippage_buffer)
        return bool(broker.place_oco_order(
            position.symbol, exit_side, position.qty, price=position.take_profit,
            stop_price=position.stop_loss, stop_limit_price=stop_limit))

    def on_bar(self, position: Position, bar) -> Optional[ExitDecision]:
        sl, tp = position.stop_loss, position.take_profit
        if sl is None or tp is None:
            return None
        o, h, l, ts = _v(bar, "open"), _v(bar, "high"), _v(bar, "low"), _ts(bar)
        buf = self.sl_slippage_buffer
        if position.side == "LONG":
            if l <= sl:
                gap = o < sl
                return ExitDecision(price=((o - buf) if gap else (sl - buf)), reason="sl", ts=ts, gap_stop=gap)
            if h >= tp:
                return ExitDecision(price=tp, reason="tp", ts=ts)
        else:
            if h >= sl:
                gap = o > sl
                return ExitDecision(price=((o + buf) if gap else (sl + buf)), reason="sl", ts=ts, gap_stop=gap)
            if l <= tp:
                return ExitDecision(price=tp, reason="tp", ts=ts)
        return None
