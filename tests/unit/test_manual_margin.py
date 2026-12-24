"""Unit tests for shared manual Cross-Margin primitives (zero live network calls)."""
from __future__ import annotations

from dataclasses import dataclass
import pytest

from src.execution.manual_margin import (
    ManualOrderError,
    cancel_open_orders,
    execute_attach_oco,
    execute_otoco,
    floor_qty,
    get_symbol_status,
    plan_attach_oco,
    plan_otoco,
)


@dataclass
class _FakePos:
    symbol: str
    base_asset: str
    quote_asset: str
    net_qty: float
    borrowed: float
    free: float
    locked: float


class _FakeMarginClient:
    def __init__(self, *, ticker=49000.0, pos=None, open_orders=None):
        self.ticker = ticker
        self.pos = pos
        self.open_orders = list(open_orders or [])
        self.otoco_calls = []
        self.oco_calls = []
        self.cancel_all_calls = []
        self.cancel_list_calls = []

    def get_ticker_price(self, symbol):
        return self.ticker

    def get_symbol_position(self, symbol):
        return self.pos

    def get_open_orders(self, symbol):
        return list(self.open_orders)

    def place_otoco_order_response(self, **kwargs):
        self.otoco_calls.append(kwargs)
        return {
            "orderListId": 998877,
            "listOrderStatus": "EXECUTING",
            "orderReports": [{"orderId": 101}, {"orderId": 102}, {"orderId": 103}],
        }

    def place_oco_order(self, **kwargs):
        self.oco_calls.append(kwargs)
        return True

    def cancel_all_symbol_orders(self, symbol):
        self.cancel_all_calls.append(symbol)
        return True

    def cancel_margin_order_list(self, symbol, order_list_id):
        self.cancel_list_calls.append((symbol, order_list_id))
        return True


def test_floor_qty_never_rounds_up():
    # Crucial for Binance Cross Margin SELL exits when base fee leaves 0.00999
    assert floor_qty(0.00999, 4) == 0.0099
    assert floor_qty(0.0118915, 4) == 0.0118
    assert floor_qty(1.999, 2) == 1.99
    assert floor_qty(-0.1, 4) == 0.0


def test_plan_otoco_risk_sized_and_explicit_qty():
    client = _FakeMarginClient(ticker=49040.8)
    plan = plan_otoco(
        "BTCUSDT", "long",
        entry=48500.0, stop_loss=47900.0, take_profit=50000.0,
        cap_usdt=800.0, risk_pct=1.0, client=client,
    )
    assert plan["symbol"] == "BTCUSDT"
    assert plan["side"] == "LONG"
    assert plan["order_side"] == "BUY"
    assert plan["qty"] == 0.0118
    assert plan["rr"] == 2.5
    assert plan["sl_limit_price"] < 47900.0
    assert plan["ignores_existing_position"] is True
    assert plan["warnings"] == []

    res = execute_otoco(plan, client=client)
    assert res["submitted"] is True
    assert res["order_list_id"] == 998877
    assert client.otoco_calls[0]["qty"] == 0.0118
    assert client.otoco_calls[0]["side"] == "BUY"


def test_plan_otoco_rejects_invalid_bracket():
    client = _FakeMarginClient(ticker=49000.0)
    with pytest.raises(ManualOrderError, match="LONG bracket invalid"):
        plan_otoco("BTCUSDT", "long", entry=48500.0, stop_loss=49000.0, take_profit=50000.0,
                   qty=0.01, client=client)


def test_plan_attach_oco_floors_long_free_balance_and_executes():
    # Simulate non-BNB fee dust: net=0.00999, free=0.00999 -> must floor to 0.0099 (not 0.0100!)
    pos = _FakePos("BTCUSDT", "BTC", "USDT", net_qty=0.00999, borrowed=0.0, free=0.00999, locked=0.0)
    client = _FakeMarginClient(ticker=49000.0, pos=pos)
    plan = plan_attach_oco("BTCUSDT", stop_loss=47900.0, take_profit=50000.0, client=client)
    assert plan["position_side"] == "LONG"
    assert plan["exit_side"] == "SELL"
    assert plan["qty"] == 0.0099
    assert plan["qty_source"] == "position_auto"

    res = execute_attach_oco(plan, client=client)
    assert res["submitted"] is True
    assert client.oco_calls[0]["side"] == "SELL"
    assert client.oco_calls[0]["qty"] == 0.0099


def test_plan_attach_oco_auto_short_and_dust_flat():
    pos_short = _FakePos("BTCUSDT", "BTC", "USDT", net_qty=-0.01567, borrowed=0.01567, free=0.0, locked=0.0)
    client = _FakeMarginClient(ticker=49000.0, pos=pos_short)
    plan = plan_attach_oco("BTCUSDT", stop_loss=50500.0, take_profit=47000.0, client=client)
    assert plan["position_side"] == "SHORT"
    assert plan["exit_side"] == "BUY"
    assert plan["qty"] == 0.0156

    # Dust below net_qty_tolerance (0.0001) must be treated as FLAT
    pos_dust = _FakePos("BTCUSDT", "BTC", "USDT", net_qty=-0.000005, borrowed=0.000005, free=0.0, locked=0.0)
    client_dust = _FakeMarginClient(ticker=49000.0, pos=pos_dust)
    assert get_symbol_status("BTCUSDT", client=client_dust)["side"] == "FLAT"
    with pytest.raises(ManualOrderError, match="no open position"):
        plan_attach_oco("BTCUSDT", stop_loss=50500.0, take_profit=47000.0, client=client_dust)


def test_plan_attach_oco_rejects_live_price_outside_bracket():
    pos = _FakePos("BTCUSDT", "BTC", "USDT", net_qty=0.01, borrowed=0.0, free=0.01, locked=0.0)
    client = _FakeMarginClient(ticker=47800.0, pos=pos)
    with pytest.raises(ManualOrderError, match="LONG bracket invalid"):
        plan_attach_oco("BTCUSDT", stop_loss=47900.0, take_profit=50000.0, client=client)


def test_cancel_open_orders_routes_scope():
    client = _FakeMarginClient()
    r1 = cancel_open_orders("BTCUSDT", order_list_id=12345, client=client)
    assert r1["scope"] == "order_list:12345"
    assert client.cancel_list_calls == [("BTCUSDT", 12345)]

    r2 = cancel_open_orders("BTCUSDT", client=client)
    assert r2["scope"] == "all_symbol_orders"
    assert client.cancel_all_calls == ["BTCUSDT"]
