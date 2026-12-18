"""新执行循环：决策（pipeline）→ 挂单 → 成交 → ExitPolicy 管理。

状态机：IDLE → PENDING（已挂单，等成交）→ OPEN（有持仓，跑 ExitPolicy）→ IDLE。

- dry_run=True（默认）：NullClient + 模拟成交（价格穿过限价即成交），不下真单；
- dry_run=False：进场走 M6b 的 submit()（MarginOrderExecutor.sync_with_opinion），
  成交检测与持仓管理走真实 client（get_symbol_position / OCO / 部分平仓）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, List, Optional

from src.execution.exit_policy import ExitPolicyConfig, ExitState, load_exit_policy
from src.execution.gate import ExecutionGate
from src.execution.guardian_adapter import ExecutorCfg, GuardianExitAdapter
from src.pipeline.symbol_config import executor_cfg
from src.pipeline.data import Candle


class NullClient:
    """dry-run client：记录操作、不真正下单、无真实仓位。"""

    def __init__(self):
        self.calls: List[tuple] = []

    def get_symbol_position(self, symbol):
        return None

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


@dataclass
class LoopPosition:
    status: str                 # "pending" | "open"
    direction: str
    entry: float
    sl: float
    tp: float
    kind: str = "limit"
    qty: float = 0.0
    state: Optional[ExitState] = None
    meta: dict = field(default_factory=dict)
    placed_ms: int = 0           # 挂单时刻（pending timeout 计时用）


class ExecutionLoop:
    """把 pipeline 决策、executor 挂单、ExitPolicy 管理串成逐 tick 循环。"""

    def __init__(self, symbol: str, decide_fn: Callable,
                 policy: Optional[ExitPolicyConfig] = None,
                 executor: Any = None, client: Any = None,
                 cfg: Optional[ExecutorCfg] = None,
                 dry_run: bool = True, gate: Optional[ExecutionGate] = None,
                 on_trade: Optional[Callable[[dict], None]] = None,
                 pending_timeout_ms: int = 0):
        self.symbol = symbol
        self.decide_fn = decide_fn
        self.policy = policy or load_exit_policy(symbol=symbol)
        self.executor = executor
        self.client = client if client is not None else (
            getattr(executor, "client", None) if executor is not None else None) or NullClient()
        self.cfg = cfg if cfg is not None else executor_cfg(symbol)
        self.dry_run = dry_run
        self.gate = gate if gate is not None else ExecutionGate()
        self.on_trade = on_trade
        self.pending_timeout_ms = int(pending_timeout_ms or 0)   # 0 = 不撤 pending 单
        self.ticks = 0
        self.position: Optional[LoopPosition] = None
        self.guardian: Optional[GuardianExitAdapter] = None
        self.events: List[LoopEvent] = []

    # ── main tick ──────────────────────────────────────────────────
    def tick(self, price: float, now_ms: Optional[int] = None) -> None:
        self.ticks += 1
        now_ms = now_ms if now_ms is not None else self.ticks * 60_000
        if self.position is not None:
            if self.position.status == "pending":
                if (self.pending_timeout_ms and self.position.placed_ms
                        and now_ms - self.position.placed_ms >= self.pending_timeout_ms):
                    self._timeout_pending(price)
                    return
                self._maybe_fill(price)
                if self.position is not None and self.position.status == "open":
                    self._manage(price)
            else:
                self._manage(price)
            return
        if not self.gate.should_decide(now_ms):
            return
        self.gate.mark_decided(now_ms)
        action = self.decide_fn()
        if action is None or action.is_hold or action.order is None:
            reason = action.meta.get("reason") if action else "no decision"
            self._event(price, "hold", {"reason": reason})
            return
        self._enter(action, price, now_ms)

    # ── entry ──────────────────────────────────────────────────────
    def _enter(self, action, price: float, now_ms: int = 0) -> None:
        order = action.order
        placed = None
        if not self.dry_run:
            executor = self.executor
            if executor is not None and hasattr(executor, "enter"):
                placed = executor.enter(action)
                if not placed:
                    self._event(price, "entry_rejected", {"reason": "executor rejected (size/order)"})
                    return
            else:
                from src.execution.adapter import submit
                preview = submit(action, self.symbol, executor=executor, dry_run=False)
                if not preview.ready or preview.status != "submitted":
                    self._event(price, "entry_rejected", {"reason": preview.reason or preview.status})
                    return
        self.position = LoopPosition(
            status="pending", direction=order.direction, entry=order.entry,
            sl=order.sl, tp=order.tp, kind=order.kind, qty=0.0,
            meta={"strategy_id": action.strategy_id,
                  "strategy_version": action.strategy_version,
                  "decision_key": (action.meta or {}).get("decision_key"),
                  "decision_ts": (action.meta or {}).get("decision_ts")},
            placed_ms=now_ms,
        )
        self._event(order.entry, "enter", {
            "direction": order.direction, "entry": order.entry, "tp": order.tp, "sl": order.sl,
            "strategy": action.strategy_id, "dry_run": self.dry_run, "status": "pending",
            "order_id": (placed or {}).get("order_id"),
        })

    # ── pending timeout ────────────────────────────────────────────
    def _timeout_pending(self, price: float) -> None:
        """限价单在 pending_timeout 内没成交 → 撤单（与回测 no_fill 对齐）。"""
        pos = self.position
        if not self.dry_run:
            try:
                self.client.cancel_all_symbol_orders(self.symbol)
            except Exception:  # noqa: BLE001 - keep the loop alive
                pass
        self._event(price, "entry_timeout", {
            "direction": pos.direction if pos else None,
            "entry": pos.entry if pos else None,
            "reason": "pending timeout",
        })
        self.position = None
        self.guardian = None

    # ── fill detection ─────────────────────────────────────────────
    def _maybe_fill(self, price: float) -> None:
        pos = self.position
        if self.dry_run:
            if pos.kind == "market":
                filled_qty = 1.0
            else:
                long_side = pos.direction == "LONG"
                touched = price <= pos.entry if long_side else price >= pos.entry
                if not touched:
                    return
                filled_qty = 1.0
        else:
            exchange_pos = self.client.get_symbol_position(self.symbol)
            net_qty = abs(float(getattr(exchange_pos, "net_qty", 0.0) or 0.0)) if exchange_pos else 0.0
            if net_qty <= 0:
                return
            filled_qty = net_qty

        pos.qty = filled_qty
        pos.status = "open"
        pos.state = ExitState(direction=pos.direction, entry=pos.entry,
                              risk=abs(pos.entry - pos.sl), sl=pos.sl, tp=pos.tp,
                              qty=filled_qty, initial_qty=filled_qty,
                              best=pos.entry, worst=pos.entry)
        self.guardian = GuardianExitAdapter(
            self.client, self.symbol, pos.direction, self.policy, self.cfg)
        if pos.kind == "market":
            # 市价单没有 TP/SL（限价用 OTOCO），成交后立即补挂保护 OCO
            self.guardian.protect(pos.state)
        self._event(price, "fill", {"qty": filled_qty, "entry": pos.entry})

    # ── management ─────────────────────────────────────────────────
    def _manage(self, price: float) -> None:
        pos = self.position
        qty_before = pos.state.qty if pos.state is not None else 0.0
        if not self.dry_run and pos.state is not None:
            exchange_pos = self.client.get_symbol_position(self.symbol)
            if exchange_pos is not None:
                pos.state.qty = abs(float(getattr(exchange_pos, "net_qty", 0.0) or 0.0))
        bar = Candle(open_time=0, open=price, high=price, low=price, close=price,
                     volume=0.0, close_time=1)
        res = self.guardian.on_bar(pos.state, bar)
        if res.moved_sl is not None:
            self._event(price, "move_sl", {"new_sl": res.moved_sl})
        if res.partial_qty > 0:
            self._event(price, "partial", {"qty": res.partial_qty, "price": res.partial_price})
        if res.exited:
            record = self._trade_record(pos, res, qty_before)
            self._event(price, "exit", {
                "reason": res.exit_reason, "price": res.exit_price,
                "pnl_r": (record or {}).get("pnl_r"), "qty": (record or {}).get("qty"),
            })
            self.position = None
            self.guardian = None
            if record is not None and self.on_trade is not None:
                try:
                    self.on_trade(record)
                except Exception:  # noqa: BLE001 - never break the loop on logging
                    pass

    def _trade_record(self, pos: LoopPosition, res, qty_before: float) -> Optional[dict]:
        """把平仓成交整理成一条交易记录（live 日志用）。

        live 下交易所的 OCO 可能先平仓（同步后 qty=0），因此用**平仓前**的
        remaining qty 计算最后一腿，避免 PnL 变成 0。
        """
        state = pos.state
        if state is None or res.exit_price is None:
            return None
        long_side = pos.direction == "LONG"
        final_qty = qty_before if qty_before > 0 else state.qty
        final = (res.exit_price - state.entry) if long_side else (state.entry - res.exit_price)
        total = state.realized_price_pnl + final * final_qty
        denom = state.risk * state.initial_qty
        pnl_r = round(total / denom, 4) if denom else None
        return {
            "symbol": self.symbol,
            "strategy_id": pos.meta.get("strategy_id"),
            "strategy_version": pos.meta.get("strategy_version"),
            "decision_key": pos.meta.get("decision_key"),
            "decision_ts": pos.meta.get("decision_ts"),
            "direction": pos.direction,
            "entry": round(pos.entry, 8),
            "exit_price": round(res.exit_price, 8),
            "sl": round(pos.sl, 8),
            "tp": round(pos.tp, 8),
            "qty": pos.qty,
            "pnl_r": pnl_r,
            "exit_reason": res.exit_reason,
            "dry_run": self.dry_run,
            "closed_at": datetime.now(timezone.utc).isoformat(),
        }

    def _event(self, price: float, name: str, detail: dict) -> None:
        self.events.append(LoopEvent(self.ticks, price, name, detail))
        try:
            from src.utils.run_log import log_event
            fields: dict = {"symbol": self.symbol, "tick": self.ticks, "px": price}
            fields.update(detail or {})
            log_event("live", name, **fields)
        except Exception:  # noqa: BLE001 - logging must never break the loop
            pass


def _latest_price(symbol: str, cfg: dict, client) -> float:
    bars = client.fetch_historical_klines(symbol, "1m", 1)
    return float(bars[-1].close) if bars else 0.0


def main(argv: Optional[List[str]] = None) -> None:
    """CLI：dry-run 跑有限个 tick（不下真单）。"""
    import argparse
    import time

    from dotenv import load_dotenv
    load_dotenv()
    from src.infrastructure.binance.client import BinanceFuturesClient
    from src.pipeline.data import load_system_config
    from src.stages.run import decide_action
    from src.utils.symbol_utils import resolve_symbol

    parser = argparse.ArgumentParser(description="新执行循环（dry-run）")
    parser.add_argument("symbol", help="如 XAUT")
    parser.add_argument("--strategy", default=None, help="P2 单策略（唯一）")
    parser.add_argument("--strategies", default=None, help="legacy alias（仅单值；多值拒绝）")
    parser.add_argument("--ticks", type=int, default=5)
    parser.add_argument("--interval", type=float, default=0.0, help="tick 间隔秒")
    parser.add_argument("--interval-minutes", type=float, default=None,
                        help="决策间隔分钟（默认由 profile/manifest 推导；legacy=manifest step×micro）")
    from src.utils.env_switch import add_switch_args, apply_switch_args
    add_switch_args(parser)
    args = parser.parse_args(argv)
    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        parser.error(f"timeframe/data-root 无效: {e}")

    sys_cfg = load_system_config()
    symbol = resolve_symbol(args.symbol, sys_cfg["data"].get("quote_currency"))
    raw_strategy = args.strategy or args.strategies
    if not raw_strategy:
        parser.error("需要 --strategy <name>")
    names = [raw_strategy.strip()]
    if "," in names[0]:
        parser.error("一次 run 只能选一个策略（--strategy）；多策略已移除")
    if args.interval_minutes is None:
        try:
            from src.pipeline import profile as _profile
            args.interval_minutes = _profile.decision_interval_minutes(symbol, sys_cfg)
        except Exception:  # noqa: BLE001
            args.interval_minutes = 15.0
    client = BinanceFuturesClient(network_config=(sys_cfg.get("network") or {}).get("binance"))

    def decide():
        action, _ = decide_action(symbol, names, sys_cfg)
        return action

    loop = ExecutionLoop(symbol, decide, dry_run=True,
                         gate=ExecutionGate(interval_minutes=args.interval_minutes))
    for _ in range(args.ticks):
        price = _latest_price(symbol, sys_cfg, client)
        loop.tick(price, now_ms=int(__import__("time").time() * 1000))
        if args.interval:
            time.sleep(args.interval)

    for event in loop.events:
        print(f"[tick {event.tick:>3}] {event.price:>10.2f}  {event.event:<8} {event.detail}")
    print(f"ticks={loop.ticks} events={len(loop.events)} position={'open' if loop.position else 'flat'}")


if __name__ == "__main__":
    main()
