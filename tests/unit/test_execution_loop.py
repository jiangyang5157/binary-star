"""ExecutionLoop：决策→挂单→成交→ExitPolicy 管理 的 tick 循环测试。"""
from types import SimpleNamespace

from src.execution.exit_policy import ExitPolicyConfig
from src.execution.gate import ExecutionGate
from src.execution.loop import ExecutionLoop, NullClient
from src.strategies.base import LONG, Action, OrderPlan


def _long_action(entry=100.0, tp=120.0, sl=95.0):
    return Action(strategy_id="fake", direction=LONG,
                  order=OrderPlan(direction=LONG, kind="limit", entry=entry, tp=tp, sl=sl),
                  strategy_version="v1")


def _loop(action, policy=None):
    return ExecutionLoop(
        "XAUTUSDT", decide_fn=lambda: action,
        policy=policy or ExitPolicyConfig(breakeven_r=1.0, trail_start_r=1.0, trail_distance_r=1.0),
        client=NullClient(), dry_run=True, gate=ExecutionGate(interval_minutes=0),
    )


def test_dry_run_enter_fill_trail_exit():
    loop = _loop(_long_action())
    loop.tick(100.0)                      # 决策 -> 挂单(pending)
    assert loop.position.status == "pending"

    loop.tick(99.0)                       # 价格穿过限价 -> 成交(open)
    assert loop.position.status == "open"
    assert loop.events[-1].event == "fill"

    loop.tick(115.0)                      # 3R 有利 -> trailing SL=110
    assert loop.position.state.sl == 110.0
    assert loop.events[-1].event == "move_sl"
    assert any(c[0] == "oco" for c in loop.client.calls)

    loop.tick(94.0)                       # 击穿 SL -> 退出
    assert loop.position is None
    assert loop.events[-1].event == "exit"
    assert loop.events[-1].detail["reason"] == "sl"


def test_loop_holds_when_decision_is_hold():
    loop = _loop(Action.hold("fake", "no setup"))
    loop.tick(100.0)
    assert loop.position is None
    assert loop.events[-1].event == "hold"


def test_no_redecide_while_pending_or_open():
    calls = {"n": 0}

    def decide():
        calls["n"] += 1
        return _long_action()

    loop = ExecutionLoop("XAUTUSDT", decide, ExitPolicyConfig(), NullClient(),
                         gate=ExecutionGate(interval_minutes=0))
    loop.tick(100.0)                      # decide -> pending
    assert calls["n"] == 1
    loop.tick(101.0)                      # pending（未成交）-> 不决策
    assert calls["n"] == 1


class FakeExchange:
    def __init__(self):
        self.qty = 0.0
        self.calls = []

    def get_symbol_position(self, symbol):
        return SimpleNamespace(net_qty=self.qty)

    def cancel_all_symbol_orders(self, symbol):
        self.calls.append(("cancel", symbol)); return True

    def place_oco_order(self, symbol, side, qty, price, stop_price, stop_limit_price):
        self.calls.append(("oco", symbol, side, qty, price, stop_price, stop_limit_price)); return True

    def execute_partial_market_close(self, symbol, side, qty):
        self.calls.append(("partial", symbol, side, qty)); return qty

    def execute_market_close(self, symbol):
        self.calls.append(("close_all", symbol)); return True


class FakeExecutor:
    def __init__(self):
        self.calls = []
        self.client = None

    def sync_with_opinion(self, symbol, direction, entry_price, tp_price, sl_price):
        self.calls.append((symbol, direction, entry_price, tp_price, sl_price))
        return 42


def test_live_mode_submits_then_manages_real_client():
    exchange = FakeExchange()
    executor = FakeExecutor()
    loop = ExecutionLoop("XAUTUSDT", lambda: _long_action(), executor=executor,
                         client=exchange, dry_run=False, gate=ExecutionGate(interval_minutes=0))
    loop.tick(100.0)                      # 决策 -> submit(sync_with_opinion) -> pending
    assert loop.position.status == "pending"
    assert executor.calls == [("XAUTUSDT", LONG, 100.0, 120.0, 95.0)]

    exchange.qty = 1.0                    # 交易所显示已成交
    loop.tick(100.0)                      # 成交检测 -> open
    assert loop.position.status == "open"

    loop.tick(115.0)                      # trailing -> 真实 client 撤单/挂 OCO
    assert any(c[0] == "oco" for c in exchange.calls)


def test_pending_timeout_cancels_unfilled_order():
    """限价单在 pending timeout 内没成交 → 撤单（entry_timeout），与回测 no_fill 对齐。"""
    loop = ExecutionLoop(
        "XAUTUSDT", lambda: _long_action(entry=90.0),   # 限价 90，价格 100 → 不成交
        policy=ExitPolicyConfig(), client=NullClient(), dry_run=True,
        gate=ExecutionGate(interval_minutes=0), pending_timeout_ms=60_000 * 60,
    )
    loop.tick(100.0, now_ms=1_000)                     # 决策 -> pending
    assert loop.position is not None and loop.position.status == "pending"
    loop.tick(100.0, now_ms=30 * 60_000)               # 未超时 → 仍 pending
    assert loop.position is not None and loop.position.status == "pending"
    loop.tick(100.0, now_ms=61 * 60_000)               # 超过 60min → 撤单
    assert loop.position is None
    assert loop.events[-1].event == "entry_timeout"
    assert not any(c[0] == "cancel" for c in loop.client.calls)   # dry-run 不动交易所


def test_pending_timeout_live_cancels_on_exchange():
    """live 模式：pending 超时 → 调交易所撤单。"""
    exchange = FakeExchange()                          # qty=0 → 未成交
    executor = FakeExecutor()
    loop = ExecutionLoop(
        "XAUTUSDT", lambda: _long_action(entry=90.0), executor=executor,
        client=exchange, dry_run=False, gate=ExecutionGate(interval_minutes=0),
        pending_timeout_ms=60_000 * 60,
    )
    loop.tick(100.0, now_ms=1_000)                     # 决策 -> submit -> pending
    assert loop.position is not None and loop.position.status == "pending"
    loop.tick(100.0, now_ms=61 * 60_000)               # 超过 60min → 撤单
    assert loop.position is None
    assert loop.events[-1].event == "entry_timeout"
    assert any(c[0] == "cancel" for c in exchange.calls)


def test_live_decide_hold_carries_strategy_reasons(monkeypatch):
    """chosen=None 时返回带各策略原因的 HOLD action → 日志/事件里能看出为什么没下单。"""
    import src.pipeline.run as runmod
    from src.execution.live_runner import LiveRunner

    class _A:
        def __init__(self, sid, reason):
            self.strategy_id = sid
            self.meta = {"reason": reason}

    monkeypatch.setattr(runmod, "run", lambda *a, **k: {
        "chosen": None, "run_id": "20261214_000000",
        "actions": [_A("vp_trend", "order failed self-validation"),
                    _A("vp_range", "macro not RANGE")]})
    r = LiveRunner("XAUTUSDT", ["vp_trend", "vp_range"], {"data": {"root": "data/prod"}},
                   dry_run=True, data_root="data/prod")
    a = r._decide()
    assert a.is_hold
    assert "vp_trend: order failed self-validation" in a.meta["reason"]
    assert "vp_range: macro not RANGE" in a.meta["reason"]
