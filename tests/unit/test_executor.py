"""新执行器：数量计算 + 限价 OTOCO + 市价进场（假 client）。"""
from types import SimpleNamespace

from src.execution.executor import Executor, ExecutorConfig, buffered_sl, entry_side, target_qty
from src.strategies.base import Action, OrderPlan, LONG, SHORT


class FakeClient:
    def __init__(self):
        self.calls = []

    def place_otoco_order(self, symbol, side, qty, entry_price, tp_price,
                          sl_trigger_price, sl_limit_price):
        self.calls.append(("otoco", symbol, side, qty, entry_price, tp_price,
                           sl_trigger_price, sl_limit_price))
        return 42

    def place_market_order(self, symbol, side, qty):
        self.calls.append(("market", symbol, side, qty))
        return 43


def _cfg(**kw):
    return ExecutorConfig(symbol="XAUTUSDT", precision_qty=3, precision_price=1,
                          min_order_qty=0.01, sl_slippage_buffer=1.0, **kw)


def _action(direction, kind, entry, tp, sl):
    return Action(strategy_id="fake", direction=direction,
                  order=OrderPlan(direction=direction, kind=kind, entry=entry, tp=tp, sl=sl))


def test_target_qty_risk_based():
    # risk 1 USDT / (5 价格距离 + 2*0.0004*100=0.08) = ~0.1969
    qty = target_qty(entry=100.0, sl=95.0, cap_usdt=100.0, risk_usdt=1.0, cfg=_cfg())
    assert 0.19 < qty < 0.20


def test_target_qty_capped_by_cap():
    # 距离很小会让 qty 很大，但 cap 100 / entry 100 = 1
    qty = target_qty(entry=100.0, sl=99.99, cap_usdt=100.0, risk_usdt=1000.0, cfg=_cfg())
    assert qty <= 1.0


def test_helpers():
    assert entry_side("LONG") == "BUY"
    assert entry_side("SHORT") == "SELL"
    assert buffered_sl(95.0, 1.0, "LONG") == 94.0
    assert buffered_sl(105.0, 1.0, "SHORT") == 106.0


def test_limit_entry_places_otoco():
    client = FakeClient()
    ex = Executor(client, "XAUTUSDT", cap_usdt=100.0, risk_usdt=1.0, cfg=_cfg())
    result = ex.enter(_action(LONG, "limit", 100.0, 110.0, 95.0))
    assert result and result["order_id"] == 42
    kind, symbol, side, qty, entry, tp, sl, buffered = client.calls[0]
    assert (kind, symbol, side) == ("otoco", "XAUTUSDT", "BUY")
    assert entry == 100.0 and tp == 110.0 and sl == 95.0
    assert buffered == 94.0


def test_market_entry_places_market():
    client = FakeClient()
    ex = Executor(client, "XAUTUSDT", cap_usdt=100.0, risk_usdt=1.0, cfg=_cfg())
    result = ex.enter(_action(SHORT, "market", 100.0, 90.0, 105.0))
    assert result and result["order_id"] == 43
    assert client.calls[0][0] == "market"
    assert client.calls[0][2] == "SELL"


def test_rejects_when_qty_below_min():
    client = FakeClient()
    ex = Executor(client, "XAUTUSDT", cap_usdt=100.0, risk_usdt=0.001, cfg=_cfg())
    assert ex.enter(_action(LONG, "limit", 100.0, 110.0, 95.0)) is None
    assert client.calls == []
