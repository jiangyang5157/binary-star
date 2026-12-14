"""新执行循环：决策（pipeline）→ 进场 → 位置管理（ExitPolicy）。

- 决策节奏（decide_every ticks）跑一次 pipeline；
- 每个 tick 对持仓跑一次 ExitPolicy（trailing/breakeven/partial TP）；
- client 可注入：NullClient（dry-run，只记录）或真实 executor client。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional

from src.execution.exit_policy import ExitPolicyConfig, ExitState, load_exit_policy
from src.execution.guardian_adapter import ExecutorCfg, GuardianExitAdapter
from src.pipeline.data import Candle


class NullClient:
    """dry-run client：记录操作，不真正下单。"""

    def __init__(self):
        self.calls: List[tuple] = []

    def cancel_all_symbol_orders(self, symbol):
        self.calls.append(("cancel", symbol))
        return True

    def place_oco_order(self, symbol, side, qty, price, stop_price, stop_limit_price):
        self.calls.append(("oco", symbol, side, qty, price, stop_price, stop_limit_price))
        return True

    def execute_partial_market_close(self, symbol, side, qty):
        self.calls.append(("partial", symbol, side, qty))
        return qty

    def execute_market_close(self, symbol):
        self.calls.append(("close_all", symbol))
        return True


@dataclass
class LoopEvent:
    tick: int
    price: float
    event: str
    detail: dict = field(default_factory=dict)


class ExecutionLoop:
    """把 pipeline 决策与 ExitPolicy 位置管理串成一个逐 tick 循环。"""

    def __init__(self, symbol: str, decide_fn: Callable, policy: Optional[ExitPolicyConfig] = None,
                 client: Any = None, cfg: Optional[ExecutorCfg] = None,
                 dry_run: bool = True, decide_every: int = 1):
        self.symbol = symbol
        self.decide_fn = decide_fn
        self.policy = policy or load_exit_policy(symbol=symbol)
        self.client = client if client is not None else NullClient()
        self.cfg = cfg or ExecutorCfg()
        self.dry_run = dry_run
        self.decide_every = max(1, int(decide_every))
        self.ticks = 0
        self.position: Optional[ExitState] = None
        self.meta: dict = {}
        self.guardian: Optional[GuardianExitAdapter] = None
        self.events: List[LoopEvent] = []

    def tick(self, price: float) -> None:
        self.ticks += 1
        if self.position is not None:
            self._manage(price)
            return
        if self.ticks % self.decide_every != 0:
            return
        action = self.decide_fn()
        if action is None or action.is_hold or action.order is None:
            reason = action.meta.get("reason") if action else "no decision"
            self._event(price, "hold", {"reason": reason})
            return
        self._enter(action)

    def _enter(self, action) -> None:
        order = action.order
        self.position = ExitState(
            direction=order.direction, entry=order.entry,
            risk=abs(order.entry - order.sl), sl=order.sl, tp=order.tp,
            best=order.entry, worst=order.entry,
        )
        self.meta = {"strategy_id": action.strategy_id,
                     "strategy_version": action.strategy_version}
        self.guardian = GuardianExitAdapter(
            self.client, self.symbol, order.direction, self.policy, self.cfg)
        self._event(order.entry, "enter", {
            "direction": order.direction, "entry": order.entry, "tp": order.tp, "sl": order.sl,
            "strategy": action.strategy_id, "dry_run": self.dry_run,
        })

    def _manage(self, price: float) -> None:
        bar = Candle(open_time=0, open=price, high=price, low=price, close=price,
                     volume=0.0, close_time=1)
        res = self.guardian.on_bar(self.position, bar)
        if res.moved_sl is not None:
            self._event(price, "move_sl", {"new_sl": res.moved_sl})
        if res.partial_qty > 0:
            self._event(price, "partial", {"qty": res.partial_qty, "price": res.partial_price})
        if res.exited:
            self._event(price, "exit", {"reason": res.exit_reason, "price": res.exit_price})
            self.position = None
            self.meta = {}
            self.guardian = None

    def _event(self, price: float, name: str, detail: dict) -> None:
        self.events.append(LoopEvent(self.ticks, price, name, detail))


def _latest_price(symbol: str, cfg: dict, client) -> float:
    bars = client.fetch_historical_klines(symbol, "1m", 1)
    return float(bars[-1].close) if bars else 0.0


def main(argv: Optional[List[str]] = None) -> None:
    """CLI：把 pipeline 接成决策函数，dry-run 跑有限个 tick（不下真单）。"""
    import argparse
    import time

    from dotenv import load_dotenv
    load_dotenv()
    from src.infrastructure.binance.client import BinanceFuturesClient
    from src.pipeline.data import load_system_config
    from src.pipeline.run import run as pipeline_run
    from src.utils.symbol_utils import resolve_symbol

    parser = argparse.ArgumentParser(description="新执行循环（dry-run）")
    parser.add_argument("symbol", help="如 XAUT")
    parser.add_argument("--strategies", required=True)
    parser.add_argument("--ticks", type=int, default=5)
    parser.add_argument("--interval", type=float, default=0.0, help="tick 间隔秒")
    parser.add_argument("--decide-every", type=int, default=1,
                        help="每 N 个 tick 决策一次（管理每个 tick 都跑）")
    parser.add_argument("--data-root", default="storage/prod")
    args = parser.parse_args(argv)

    sys_cfg = load_system_config()
    names = [n.strip() for n in args.strategies.split(",") if n.strip()]
    symbol = resolve_symbol(args.symbol, sys_cfg["data"].get("quote_currency"))
    client = BinanceFuturesClient(network_config=(sys_cfg.get("network") or {}).get("binance"))

    def decide():
        result = pipeline_run(args.symbol, names, data_root=args.data_root)
        return result["chosen"]

    loop = ExecutionLoop(symbol, decide, dry_run=True, decide_every=args.decide_every)
    for _ in range(args.ticks):
        price = _latest_price(symbol, sys_cfg, client)
        loop.tick(price)
        if args.interval:
            time.sleep(args.interval)

    for event in loop.events:
        print(f"[tick {event.tick:>3}] {event.price:>10.2f}  {event.event:<8} {event.detail}")
    print(f"ticks={loop.ticks} events={len(loop.events)} position={'open' if loop.position else 'flat'}")


if __name__ == "__main__":
    main()
