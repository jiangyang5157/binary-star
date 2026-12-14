"""ExecutionLoop：决策→进场→ExitPolicy 管理的 tick 循环测试。"""
from src.execution.exit_policy import ExitPolicyConfig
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
        client=NullClient(), decide_every=1,
    )


def test_loop_enters_then_trails_then_exits():
    loop = _loop(_long_action())
    loop.tick(100.0)                      # 决策 -> 进场
    assert loop.position is not None
    assert loop.events[-1].event == "enter"

    loop.tick(115.0)                      # 3R 有利 -> trailing SL -> 110
    assert loop.position.sl == 110.0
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


def test_loop_does_not_decide_while_in_position():
    calls = {"n": 0}

    def decide():
        calls["n"] += 1
        return _long_action()

    loop = ExecutionLoop("XAUTUSDT", decide, ExitPolicyConfig(), NullClient(), decide_every=1)
    loop.tick(100.0)
    assert calls["n"] == 1
    loop.tick(101.0)                      # 持仓中 -> 不再决策
    assert calls["n"] == 1
