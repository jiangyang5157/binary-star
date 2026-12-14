"""ExecutionGate：决策门控的时间边界测试。"""
from src.execution.gate import ExecutionGate

MIN = 60_000


def _at(minute: int) -> int:
    return minute * MIN


def test_gate_first_call_decides():
    gate = ExecutionGate(interval_minutes=15, min_interval_minutes=5)
    assert gate.should_decide(_at(0))


def test_gate_waits_for_new_candle():
    gate = ExecutionGate(interval_minutes=15, min_interval_minutes=5)
    gate.mark_decided(_at(0))
    assert not gate.should_decide(_at(1))      # 同一根 15m 内不决策
    assert not gate.should_decide(_at(14))
    assert gate.should_decide(_at(15))         # 跨过 15m 边界 -> 决策


def test_gate_respects_min_interval():
    gate = ExecutionGate(interval_minutes=15, min_interval_minutes=10)
    gate.mark_decided(_at(15))
    assert not gate.should_decide(_at(16))     # 距上次 < 10 分钟
    assert gate.should_decide(_at(30))         # 新边界 + 超过最短间隔
