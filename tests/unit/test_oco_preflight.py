"""OCO price-band preflight and exit sideEffectType regression tests (no network)."""
from __future__ import annotations

from types import SimpleNamespace

from src.execution.binance_broker import BinanceMarginBroker
from src.execution.intents import OrderIntent
from src.infrastructure.binance.price_filters import check_percent_price_by_side
from src.infrastructure.binance.margin_client import BinanceMarginClient

XAUT_FILTERS = [{
    "filterType": "PERCENT_PRICE_BY_SIDE",
    "bidMultiplierUp": "1.1", "bidMultiplierDown": "0.8",
    "askMultiplierUp": "1.2", "askMultiplierDown": "0.9",
    "avgPriceMins": 5,
}]


def test_percent_price_by_side_uses_buy_bid_and_sell_ask_multipliers():
    # BUY: [0.8, 1.1] * 100
    assert check_percent_price_by_side(XAUT_FILTERS, "BUY", 90, 100)[0] is True
    assert check_percent_price_by_side(XAUT_FILTERS, "BUY", 79, 100)[0] is False
    assert check_percent_price_by_side(XAUT_FILTERS, "BUY", 111, 100)[0] is False
    # SELL: [0.9, 1.2] * 100
    assert check_percent_price_by_side(XAUT_FILTERS, "SELL", 110, 100)[0] is True
    assert check_percent_price_by_side(XAUT_FILTERS, "SELL", 89, 100)[0] is False
    assert check_percent_price_by_side(XAUT_FILTERS, "SELL", 121, 100)[0] is False


class _FilterClient:
    def __init__(self, filters=XAUT_FILTERS, avg=100.0):
        self.filters = filters
        self.avg = avg

    def get_price_filters(self, symbol):
        return self.filters

    def get_avg_price(self, symbol):
        return self.avg


def _intent(side, tp, sl, *, order_type="market", limit=None):
    return OrderIntent(symbol="XAUTUSDT", side=side, order_type=order_type,
                       entry_ref=100.0, limit_price=limit, stop_loss=sl, take_profit=tp,
                       risk_pct=0.5, decision_ref="d1", pending_timeout_min=(120 if order_type == "limit" else 0))


def test_xaut_oco_tp_outside_band_is_rejected_by_preflight():
    b = BinanceMarginBroker(_FilterClient(), "XAUTUSDT")
    # SHORT exits with BUY: TP must stay >= 0.8 * avg = 80. 79 fails.
    ok, why = b.preflight_order(_intent("SHORT", 79, 105, order_type="limit", limit=100))
    assert ok is False and "take_profit" in why and "BUY" in why
    # valid short: TP 90 >= 80, SL 105 <= 110
    assert b.preflight_order(_intent("SHORT", 90, 105, order_type="limit", limit=100))[0] is True
    # LONG exits with SELL: TP must stay <= 1.2 * avg = 120. 125 fails.
    ok, why = b.preflight_order(_intent("LONG", 125, 95))
    assert ok is False and "take_profit" in why and "SELL" in why
    assert b.preflight_order(_intent("LONG", 110, 95))[0] is True


def test_preflight_fails_closed_when_price_metadata_unavailable():
    b = BinanceMarginBroker(_FilterClient(filters=None), "XAUTUSDT")
    ok, why = b.preflight_order(_intent("LONG", 110, 95))
    assert ok is False and why == "price_filters_unavailable"
    b2 = BinanceMarginBroker(_FilterClient(avg=0.0), "XAUTUSDT")
    ok, why = b2.preflight_order(_intent("LONG", 110, 95))
    assert ok is False and why == "avg_price_unavailable"


class _FakeSpot:
    def __init__(self):
        self.calls = []

    def new_margin_oco_order(self, **kwargs):
        self.calls.append(("oco", kwargs))
        return {"orderListId": 1}

    def new_margin_order(self, **kwargs):
        self.calls.append(("order", kwargs))
        return {"orderId": 2}

    def margin_account(self):
        return {"userAssets": [{"asset": "XAUT", "free": "1", "locked": "0", "borrowed": "0",
                                "interest": "0", "netAsset": "1"}]}


def test_margin_exit_orders_use_auto_repay_while_entry_uses_margin_buy():
    c = BinanceMarginClient(api_key="k", api_secret="s")
    c.client = _FakeSpot()
    assert c.place_oco_order("XAUTUSDT", "SELL", 1.0, 110.0, 95.0, 94.9) is True
    assert c.place_market_order("XAUTUSDT", "BUY", 1.0) == 2
    kinds = [x[0] for x in c.client.calls]
    assert kinds == ["oco", "order"]
    assert c.client.calls[0][1]["sideEffectType"] == "AUTO_REPAY"
    assert c.client.calls[1][1]["sideEffectType"] == "MARGIN_BUY"


def test_margin_client_get_price_filters_parses_real_exchange_info_shape():
    c = BinanceMarginClient(api_key="k", api_secret="s")
    c.client = SimpleNamespace(
        exchange_info=lambda symbol: {
            "timezone": "UTC",
            "symbols": [{"symbol": symbol, "filters": XAUT_FILTERS}],
        }
    )
    filters = c.get_price_filters("XAUTUSDT")
    assert filters == XAUT_FILTERS
    # Real BinanceMarginBroker preflight rejects out-of-band TP using those parsed filters
    c.get_avg_price = lambda symbol: 100.0
    b = BinanceMarginBroker(c, "XAUTUSDT")
    ok, why = b.preflight_order(_intent("LONG", 125, 95))
    assert ok is False and "take_profit" in why

    # Missing/empty symbols fails closed (returns None instead of [])
    c2 = BinanceMarginClient(api_key="k", api_secret="s")
    c2.client = SimpleNamespace(exchange_info=lambda symbol: {"timezone": "UTC", "symbols": []})
    assert c2.get_price_filters("XAUTUSDT") is None
