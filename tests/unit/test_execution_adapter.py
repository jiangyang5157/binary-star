"""执行适配器测试（dry-run，不碰交易所）。"""
from src.execution.adapter import preview_execution, submit
from src.strategies.base import LONG, Action, OrderPlan


def _action(entry=100.0, tp=110.0, sl=95.0, direction=LONG):
    order = OrderPlan(direction=direction, kind="limit", entry=entry, tp=tp, sl=sl)
    return Action(strategy_id="vp_structure", direction=direction, order=order,
                  strategy_version="abc123")


def test_preview_hold_rejected():
    preview = preview_execution(Action.hold("vp_structure"), "XAUTUSDT")
    assert not preview.ready
    assert preview.status == "rejected"


def test_preview_ready_with_qty():
    preview = preview_execution(_action(), "XAUTUSDT",
                                balance=1000, risk_per_trade=0.01, taker_fee=0.0004)
    assert preview.ready and preview.status == "dry_run"
    assert preview.direction == LONG
    assert preview.rr > 0
    assert preview.qty is not None and preview.qty > 0
    assert preview.strategy_version == "abc123"


class _BoomExecutor:
    def sync_with_opinion(self, *args, **kwargs):
        raise AssertionError("executor must not be called in dry-run")


def test_submit_dry_run_does_not_call_executor():
    preview = submit(_action(), "XAUTUSDT", executor=_BoomExecutor(), dry_run=True)
    assert preview.status == "dry_run"


def test_submit_calls_executor_when_not_dry_run():
    calls = {}

    class FakeExecutor:
        def sync_with_opinion(self, symbol, direction, entry, tp, sl):
            calls.update(symbol=symbol, direction=direction, entry=entry, tp=tp, sl=sl)
            return 42

    preview = submit(_action(), "XAUTUSDT", executor=FakeExecutor(), dry_run=False)
    assert preview.status == "submitted"
    assert preview.order_id == 42
    assert calls == {"symbol": "XAUTUSDT", "direction": LONG, "entry": 100.0, "tp": 110.0, "sl": 95.0}
