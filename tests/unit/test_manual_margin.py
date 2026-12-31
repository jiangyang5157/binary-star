"""Unit tests for shared manual Cross-Margin primitives (zero live network calls)."""
from __future__ import annotations

from dataclasses import dataclass
import json
import pytest

from scripts import manual_margin_order as cli
from src.execution.manual_margin import (
    ManualOrderError,
    cancel_open_orders,
    close_position_market,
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


class _FakeSpotClient:
    def __init__(self):
        self.margin_orders = []

    def new_margin_order(self, **kwargs):
        self.margin_orders.append(kwargs)
        return {"orderId": 555111}


class _FakeMarginClient:
    def __init__(self, *, ticker=49000.0, pos=None, open_orders=None):
        self.ticker = ticker
        self.pos = pos
        self.open_orders = list(open_orders or [])
        self.otoco_calls = []
        self.oco_calls = []
        self.cancel_all_calls = []
        self.cancel_list_calls = []
        self.cancel_all_ok = True
        self.otoco_response = {
            "orderListId": 998877,
            "listOrderStatus": "EXECUTING",
            "orderReports": [{"orderId": 101}, {"orderId": 102}, {"orderId": 103}],
        }
        self.client = _FakeSpotClient()

    def get_ticker_price(self, symbol):
        return self.ticker

    def get_symbol_position(self, symbol):
        return self.pos

    def get_open_orders(self, symbol):
        return list(self.open_orders)

    def place_otoco_order_response(self, **kwargs):
        self.otoco_calls.append(kwargs)
        return self.otoco_response

    def place_oco_order(self, **kwargs):
        self.oco_calls.append(kwargs)
        return True

    def cancel_all_symbol_orders(self, symbol):
        self.cancel_all_calls.append(symbol)
        if not self.cancel_all_ok:
            return False
        self.open_orders = []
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
    from src.pipeline.symbol_config import execution_symbol_for
    exp_btc = execution_symbol_for("BTCUSDT")
    client = _FakeMarginClient(ticker=49040.8)
    plan = plan_otoco(
        "BTCUSDT", "long",
        entry=48500.0, stop_loss=47900.0, take_profit=50000.0,
        cap_usdt=800.0, risk_pct=1.0, client=client,
    )
    # BTCUSDT routes through execution_symbol_for()
    assert plan["symbol"] == exp_btc
    assert plan["side"] == "LONG"
    assert plan["order_side"] == "BUY"
    # effective risk/unit = 600 + 10 slip + 72.75 fee = 682.75 → floor(8/682.75, 4) = 0.0117
    assert plan["qty"] == 0.0117
    assert plan["rr"] == 2.5
    assert plan["sl_limit_price"] < 47900.0
    assert plan["ignores_existing_position"] is True
    assert plan["warnings"] == []

    res = execute_otoco(plan, client=client)
    assert res["submitted"] is True
    assert res["symbol"] == exp_btc
    assert res["order_list_id"] == 998877
    assert client.otoco_calls[0]["symbol"] == exp_btc
    assert client.otoco_calls[0]["qty"] == 0.0117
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
    from src.pipeline.symbol_config import execution_symbol_for
    exp_btc = execution_symbol_for("BTCUSDT")
    client = _FakeMarginClient()
    r1 = cancel_open_orders("BTCUSDT", order_list_id=12345, client=client)
    assert r1["scope"] == "order_list:12345"
    assert r1["symbol"] == exp_btc
    assert client.cancel_list_calls == [(exp_btc, 12345)]

    r2 = cancel_open_orders("BTCFDUSD", client=client)
    assert r2["scope"] == "all_symbol_orders"
    assert r2["symbol"] == "BTCFDUSD"
    assert client.cancel_all_calls == ["BTCFDUSD"]

    r3 = cancel_open_orders("ETHUSDT", client=client)
    assert r3["symbol"] == "ETHUSDT"
    assert client.cancel_all_calls[-1] == "ETHUSDT"


def test_plan_otoco_short_and_execute_otoco_missing_order_list_id():
    # SHORT limit entry <= ticker triggers taker warning, sl_limit_price > stop_loss, order_side == SELL
    client = _FakeMarginClient(ticker=49000.0)
    plan = plan_otoco(
        "BTCUSDT", "short",
        entry=48800.0, stop_loss=49800.0, take_profit=46800.0,
        qty=0.01567, client=client,
    )
    assert plan["side"] == "SHORT"
    assert plan["order_side"] == "SELL"
    assert plan["qty"] == 0.0156
    assert plan["sl_limit_price"] > 49800.0
    assert any("fill immediately as taker" in w for w in plan["warnings"])

    res = execute_otoco(plan, client=client)
    assert res["submitted"] is True
    assert client.otoco_calls[0]["side"] == "SELL"
    assert client.otoco_calls[0]["qty"] == 0.0156

    # Missing orderListId from Binance must raise ManualOrderError
    client.otoco_response = {"listOrderStatus": "REJECTED"}
    with pytest.raises(ManualOrderError, match="orderListId"):
        execute_otoco(plan, client=client)
    client.otoco_response = None
    with pytest.raises(ManualOrderError, match="orderListId"):
        execute_otoco(plan, client=client)


def test_close_position_market_long_short_flat_and_errors():
    from src.pipeline.symbol_config import execution_symbol_for
    exp_btc = execution_symbol_for("BTCUSDT")
    # 1) LONG with open orders: cancels orders first, floors qty, sends SELL MARKET AUTO_REPAY
    pos_l = _FakePos("BTCUSDT", "BTC", "USDT", net_qty=0.01239, borrowed=0.0, free=0.01239, locked=0.0)
    c1 = _FakeMarginClient(ticker=49000.0, pos=pos_l, open_orders=[{"orderId": 1}])
    r1 = close_position_market("BTCUSDT", cancel_orders_first=True, client=c1)
    assert r1["closed"] is True
    assert r1["closed_side"] == "LONG"
    assert r1["order_side"] == "SELL"
    assert r1["qty"] == 0.0123
    assert r1["order_id"] == 555111
    assert r1["symbol"] == exp_btc
    assert c1.cancel_all_calls == [exp_btc]
    assert c1.client.margin_orders[0]["symbol"] == exp_btc
    assert c1.client.margin_orders[0]["side"] == "SELL"
    assert c1.client.margin_orders[0]["sideEffectType"] == "AUTO_REPAY"

    # 2) SHORT market close -> BUY MARKET AUTO_REPAY
    pos_s = _FakePos("BTCUSDT", "BTC", "USDT", net_qty=-0.01567, borrowed=0.01567, free=0.0, locked=0.0)
    c2 = _FakeMarginClient(ticker=49000.0, pos=pos_s)
    r2 = close_position_market("BTCUSDT", client=c2)
    assert r2["closed"] is True and r2["closed_side"] == "SHORT" and r2["order_side"] == "BUY"
    assert r2["qty"] == 0.0156

    # 3) Already flat -> returns already_flat without placing order
    c3 = _FakeMarginClient(ticker=49000.0, pos=None)
    r3 = close_position_market("BTCUSDT", client=c3)
    assert r3["closed"] is True and r3["note"] == "already_flat"
    assert c3.client.margin_orders == []

    # 4) Cancel failure raises ManualOrderError before placing market close
    c4 = _FakeMarginClient(ticker=49000.0, pos=pos_l, open_orders=[{"orderId": 2}])
    c4.cancel_all_ok = False
    with pytest.raises(ManualOrderError, match="failed to cancel"):
        close_position_market("BTCUSDT", cancel_orders_first=True, client=c4)
    assert c4.client.margin_orders == []


def test_manual_margin_order_cli_status_and_dry_runs(monkeypatch, capsys):
    pos = _FakePos("BTCUSDT", "BTC", "USDT", net_qty=0.0123, borrowed=0.0, free=0.0123, locked=0.0)
    fake_client = _FakeMarginClient(ticker=49000.0, pos=pos, open_orders=[{"orderId": 10}])
    monkeypatch.setattr("src.execution.manual_margin._make_client", lambda: fake_client)

    # 1) status (read-only)
    rc = cli.main(["status", "BTCUSDT"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["mode"] == "read_only"
    assert out["status"]["side"] == "LONG"
    assert out["status"]["open_orders_count"] == 1

    # 2) otoco dry-run (no live order sent!)
    rc = cli.main([
        "otoco", "BTCUSDT", "long",
        "--entry", "48500", "--sl", "47900", "--tp", "50000", "--qty", "0.01",
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["mode"] == "dry_run"
    assert out["plan"]["action"] == "otoco"
    assert out["plan"]["side"] == "LONG"
    assert fake_client.otoco_calls == []

    # 3) oco dry-run (no live OCO placed!)
    rc = cli.main(["oco", "BTCUSDT", "--sl", "47900", "--tp", "50000"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["mode"] == "dry_run"
    assert out["plan"]["action"] == "oco"
    assert out["plan"]["exit_side"] == "SELL"
    assert fake_client.oco_calls == []

    # 4) cancel dry-run (no live cancel!)
    rc = cli.main(["cancel", "BTCUSDT"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["mode"] == "dry_run"
    assert out["current_status"]["open_orders_count"] == 1
    assert fake_client.cancel_all_calls == []


def test_get_symbol_status_normalizes_margin_order_and_real_client_get_open_orders():
    from types import SimpleNamespace
    from src.infrastructure.binance.margin_client import BinanceMarginClient
    from src.infrastructure.exchange.models import MarginOrder

    # 1) Real BinanceMarginClient exposes get_open_orders wrapping margin_open_orders
    mc = BinanceMarginClient(api_key="k", api_secret="s")
    seen = []

    def _fake_open_orders(**kw):
        seen.append(kw)
        return [{"orderId": 42, "orderListId": 7, "symbol": "BTCFDUSD", "side": "SELL", "type": "LIMIT_MAKER",
                 "price": "51000", "stopPrice": "0", "origQty": "0.01", "executedQty": "0", "status": "NEW"}]

    mc.client = SimpleNamespace(margin_open_orders=_fake_open_orders)
    orders = mc.get_open_orders("BTCFDUSD")
    assert seen == [{"symbol": "BTCFDUSD"}]
    assert len(orders) == 1 and orders[0]["orderId"] == 42

    # 2) get_symbol_status normalizes both raw dicts and MarginOrder objects + honors BTCFDUSD directly
    mo = MarginOrder(
        symbol="BTCFDUSD", order_id="99", client_order_id="c1", price=52000.0,
        orig_qty=0.01, executed_qty=0.0, status="NEW", time_in_force="GTC",
        type="LIMIT_MAKER", side="SELL", update_time=1000, stop_price=0.0,
    )
    pos = _FakePos("BTCFDUSD", "BTC", "FDUSD", net_qty=0.01, borrowed=0.0, free=0.01, locked=0.0)
    client = _FakeMarginClient(
        ticker=50000.0, pos=pos,
        open_orders=[{"orderId": 42, "side": "SELL", "type": "STOP_LOSS_LIMIT", "origQty": "0.01", "status": "NEW"}, mo],
    )
    st = get_symbol_status("BTCFDUSD", client=client)
    assert st["symbol"] == "BTCFDUSD"
    assert st["open_orders_count"] == 2
    assert st["open_orders"][0]["orderId"] == 42
    assert st["open_orders"][1]["orderId"] == "99"
    assert st["open_orders"][1]["origQty"] == 0.01
    assert st["open_orders"][1]["side"] == "SELL"
