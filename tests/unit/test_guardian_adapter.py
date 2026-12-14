"""GuardianExitAdapter：ExitPolicy 决策 → executor 操作的映射测试（假 client）。"""
from src.execution.exit_policy import ExitPolicyConfig
from src.execution.guardian_adapter import ExecutorCfg, GuardianExitAdapter
from src.pipeline.data import Candle


class FakeClient:
    def __init__(self):
        self.calls = []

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


def _bar(open_, high, low, close=0.0, t=0):
    return Candle(open_time=t, open=open_, high=high, low=low, close=close or close,
                  volume=1.0, close_time=t + 1)


def _adapter(policy):
    return GuardianExitAdapter(FakeClient(), "XAUTUSDT", "LONG", policy,
                               ExecutorCfg(precision_qty=3, min_order_qty=0.001))


def test_partial_tp_maps_to_cancel_partial_and_oco():
    policy = ExitPolicyConfig(breakeven_r=0.0, trail_start_r=0.0, trail_distance_r=0.0,
                              partial_tp=[(2.0, 0.5)])
    adapter = _adapter(policy)
    state = adapter.build_state(entry=100.0, sl=95.0, tp=200.0, qty=1.0)
    res = adapter.on_bar(state, _bar(100, 111, 100, 110))
    assert res.partial_qty > 0
    kinds = [c[0] for c in adapter.client.calls]
    assert kinds == ["cancel", "partial", "oco"]     # 先撤旧 OCO → 部分平 → 重挂剩余


def test_trailing_moves_sl_via_cancel_and_oco():
    policy = ExitPolicyConfig(breakeven_r=0.0, trail_start_r=1.0, trail_distance_r=1.0)
    adapter = _adapter(policy)
    state = adapter.build_state(entry=100.0, sl=95.0, tp=200.0, qty=1.0)
    res = adapter.on_bar(state, _bar(100, 115, 100, 115))
    assert res.moved_sl is not None
    kinds = [c[0] for c in adapter.client.calls]
    assert kinds == ["cancel", "oco"]
    oco = [c for c in adapter.client.calls if c[0] == "oco"][0]
    assert oco[5] == 110.0    # stop_price = best 115 - 1R(5)


def test_exit_only_cleans_orders():
    policy = ExitPolicyConfig(breakeven_r=0.0, trail_start_r=0.0, trail_distance_r=0.0)
    adapter = _adapter(policy)
    state = adapter.build_state(entry=100.0, sl=95.0, tp=200.0, qty=1.0)
    res = adapter.on_bar(state, _bar(96, 97, 94, 94))   # low 94 <= sl 95 -> exit
    assert res.exited and res.exit_reason == "sl"
    assert [c[0] for c in adapter.client.calls] == ["cancel"]
