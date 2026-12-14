"""纸面回放：假 exchange 模拟限价成交/TP-SL/OCO 更新，验证 live 执行链路。

链路：Executor（下单）→ 假 exchange 成交 → ExitPolicy（管理）→ GuardianExitAdapter（OCO 更新/平仓）。
"""
from types import SimpleNamespace

from src.execution.executor import Executor, ExecutorConfig
from src.execution.gate import ExecutionGate
from src.execution.loop import ExecutionLoop
from src.strategies.base import LONG, Action, OrderPlan


class PaperExchange:
    """极简模拟器：限价单成交、TP/SL 触发、OCO 更新、部分/全部平仓。"""

    def __init__(self):
        self.price = 0.0
        self.pending = None      # {direction, qty, entry, tp, sl, kind}
        self.position = None     # {direction, qty, entry, tp, sl}
        self.calls = []

    # ── 交易所视角 ──────────────────────────────────────────────
    def set_price(self, price: float) -> None:
        self.price = price
        if self.pending is not None:
            p = self.pending
            long_side = p["direction"] == "LONG"
            if p["kind"] == "market":
                self._open(p, price)
            elif (price <= p["entry"]) if long_side else (price >= p["entry"]):
                self._open(p, p["entry"])
        pos = self.position
        if pos is not None and pos["sl"] is not None and pos["tp"] is not None:
            long_side = pos["direction"] == "LONG"
            if (price <= pos["sl"]) if long_side else (price >= pos["sl"]):
                self.position = None   # SL 成交
            elif (price >= pos["tp"]) if long_side else (price <= pos["tp"]):
                self.position = None   # TP 成交

    def _open(self, p, fill_price: float) -> None:
        self.position = {"direction": p["direction"], "qty": p["qty"],
                         "entry": fill_price, "tp": p["tp"], "sl": p["sl"]}
        self.pending = None

    def get_symbol_position(self, symbol):
        if self.position is None:
            return SimpleNamespace(net_qty=0.0)
        sign = 1.0 if self.position["direction"] == "LONG" else -1.0
        return SimpleNamespace(net_qty=sign * self.position["qty"])

    # ── client 接口 ────────────────────────────────────────────
    def place_otoco_order(self, symbol, side, qty, entry_price, tp_price,
                          sl_trigger_price, sl_limit_price):
        direction = "LONG" if side == "BUY" else "SHORT"
        self.pending = {"direction": direction, "qty": qty, "entry": entry_price,
                        "tp": tp_price, "sl": sl_trigger_price, "kind": "limit"}
        self.calls.append(("otoco", direction, qty, entry_price))
        return 1

    def place_market_order(self, symbol, side, qty):
        direction = "LONG" if side == "BUY" else "SHORT"
        # 市价单本身不带 TP/SL：成交后由 protect() 挂 OCO（真实交易所也是异步成交）
        self.pending = {"direction": direction, "qty": qty, "entry": self.price,
                        "tp": None, "sl": None, "kind": "market"}
        self.calls.append(("market", direction, qty))
        return 2

    def place_oco_order(self, symbol, side, qty, price, stop_price, stop_limit_price):
        if self.position is not None:
            self.position["tp"] = price
            self.position["sl"] = stop_price
        self.calls.append(("oco", price, stop_price))
        return True

    def _protect(self, state):  # pragma: no cover - not used directly
        pass

    def cancel_all_symbol_orders(self, symbol):
        self.calls.append(("cancel",))
        return True

    def execute_partial_market_close(self, symbol, side, qty):
        if self.position is not None:
            self.position["qty"] = max(0.0, self.position["qty"] - qty)
            if self.position["qty"] <= 0:
                self.position = None
        self.calls.append(("partial_close", qty))
        return qty

    def execute_market_close(self, symbol):
        self.position = None
        self.calls.append(("close_all",))
        return True


def _candles_loop(exchange, executor, decisions, on_trade=None):
    return ExecutionLoop(
        "XAUTUSDT", lambda: next(decisions),
        executor=executor, client=exchange, dry_run=False,
        gate=ExecutionGate(interval_minutes=0),
        on_trade=on_trade,
    )


def _long_action(entry=100.0, tp=120.0, sl=95.0):
    return Action(strategy_id="fake", direction=LONG,
                  order=OrderPlan(direction=LONG, kind="limit", entry=entry, tp=tp, sl=sl))


def _hold():
    return Action.hold("fake", "no setup")


def test_paper_replay_limit_entry_trail_exit():
    ex = PaperExchange()
    ex.set_price(100.0)
    cfg = ExecutorConfig(symbol="XAUTUSDT", precision_qty=3, min_order_qty=0.001,
                         sl_slippage_buffer=0.5)
    executor = Executor(ex, "XAUTUSDT", cap_usdt=100.0, risk_usdt=1.0, cfg=cfg)
    decisions = iter([_long_action()] + [_hold()] * 20)
    loop = _candles_loop(ex, executor, decisions)

    path = [100.0, 99.0, 101.0, 110.0, 108.0, 94.0]
    for price in path:
        ex.set_price(price)
        loop.tick(price)

    events = [e.event for e in loop.events]
    assert "enter" in events and "fill" in events
    assert "move_sl" in events, f"expected trailing; events={events}"
    assert "exit" in events
    # 成交后确实下过 OCO（trailing 更新）
    assert any(c[0] == "oco" for c in ex.calls)
    assert loop.position is None


def test_paper_replay_market_entry():
    ex = PaperExchange()
    ex.set_price(100.0)
    cfg = ExecutorConfig(symbol="XAUTUSDT", precision_qty=3, min_order_qty=0.001)
    executor = Executor(ex, "XAUTUSDT", cap_usdt=100.0, risk_usdt=1.0, cfg=cfg)
    market = Action(strategy_id="fake", direction=LONG,
                    order=OrderPlan(direction=LONG, kind="market", entry=100.0, tp=120.0, sl=95.0))
    decisions = iter([market] + [_hold()] * 20)
    loop = _candles_loop(ex, executor, decisions)
    for price in [100.0, 101.0, 125.0]:
        ex.set_price(price)
        loop.tick(price)
    events = [e.event for e in loop.events]
    assert "enter" in events and "fill" in events
    assert any(c[0] == "market" for c in ex.calls)


def test_paper_replay_emits_trade_record():
    """平仓后 on_trade 收到一条完整交易记录（live 日志用）。"""
    ex = PaperExchange()
    ex.set_price(100.0)
    cfg = ExecutorConfig(symbol="XAUTUSDT", precision_qty=3, min_order_qty=0.001,
                         sl_slippage_buffer=0.5)
    executor = Executor(ex, "XAUTUSDT", cap_usdt=100.0, risk_usdt=1.0, cfg=cfg)
    decisions = iter([_long_action()] + [_hold()] * 20)
    records = []
    loop = _candles_loop(ex, executor, decisions, on_trade=records.append)
    for price in [100.0, 99.0, 101.0, 110.0, 94.0]:
        ex.set_price(price)
        loop.tick(price)
    assert len(records) == 1, records
    r = records[0]
    assert r["symbol"] == "XAUTUSDT"
    assert r["direction"] == "LONG"
    assert r["exit_reason"] == "sl"
    assert r["pnl_r"] is not None
    assert r["dry_run"] is False   # 纸面回放用 live 模式 + 假 exchange
    for key in ("entry", "exit_price", "sl", "tp", "qty", "closed_at"):
        assert key in r
