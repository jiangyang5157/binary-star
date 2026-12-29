"""Tests for USD-stablecoin execution symbol mapping (USDT data -> FDUSD/USDC execution).

Verifies:
- split_symbol() across USDT / FDUSD / USDC without global quote_currency coupling.
- validate_execution_symbol() enforces same base asset & supported USD stablecoin quotes.
- instrument_base() reverse-lookup when BinanceMarginClient queries specs by exec_symbol.
- BinanceMarginBroker symmetric FX conversion (outgoing ÷ fx, incoming × fx),
  exact exchange-side exit classification, commission conversion, and depeg circuit breaker.
- Zero overhead / zero FX call when execution_symbol == symbol (default USDT).
"""
from __future__ import annotations

from types import SimpleNamespace
import pytest

from src.execution.binance_broker import BinanceMarginBroker
from src.execution.intents import OrderIntent
from src.pipeline.symbol_config import instrument_base, validate_execution_symbol
from src.utils.symbol_utils import split_symbol


def test_split_symbol_and_validation():
    assert split_symbol("BTCUSDT") == ("BTC", "USDT")
    assert split_symbol("BTCFDUSD") == ("BTC", "FDUSD")
    assert split_symbol("ETHUSDC") == ("ETH", "USDC")
    assert split_symbol("ZECUSDT") == ("ZEC", "USDT")

    assert validate_execution_symbol("BTCUSDT", None) == "BTCUSDT"
    assert validate_execution_symbol("BTCUSDT", "BTCFDUSD") == "BTCFDUSD"
    assert validate_execution_symbol("ETHUSDT", "ETHUSDC") == "ETHUSDC"

    # Base mismatch rejected
    with pytest.raises(ValueError, match="base asset"):
        validate_execution_symbol("BTCUSDT", "ETHFDUSD")
    # Non-USD quote (e.g. BTC/BNB) rejected
    with pytest.raises(ValueError, match="unsupported execution_symbol quote"):
        validate_execution_symbol("ETHUSDT", "ETHBTC")

    # Reverse-lookup in instrument_base works for BTCFDUSD -> BTCUSDT specs
    base_spec = instrument_base("BTCUSDT")
    fd_spec = instrument_base("BTCFDUSD")
    assert fd_spec["precision_qty"] == base_spec["precision_qty"]
    assert fd_spec["precision_price"] == base_spec["precision_price"]
    assert fd_spec["sl_slippage_buffer"] == base_spec["sl_slippage_buffer"]


def test_binance_broker_fdusd_fx_bridge_preflight_entry_oco_exit_and_depeg():
    """End-to-end mocked BTCUSDT (data) -> BTCFDUSD (execution) flow with FX=0.9990."""
    fx = 0.9990

    class FakeClient:
        def __init__(self):
            self.fx = fx
            self.net_qty = 0.0
            self.avg_entry_exec = 0.0
            self.placed_limits = []
            self.placed_ocos = []
            self.trades = []
            self.ticker_calls = []

        def get_ticker_price(self, sym):
            self.ticker_calls.append(sym)
            if sym == "FDUSDUSDT":
                return self.fx
            if sym == "BTCFDUSD":
                return 90_000.0 / self.fx
            if sym == "BNBUSDT":
                return 600.0
            return 0.0

        def get_price_filters(self, sym):
            assert sym == "BTCFDUSD"
            return [{"filterType": "PERCENT_PRICE_BY_SIDE", "bidMultiplierUp": "5.0", "bidMultiplierDown": "0.2", "askMultiplierUp": "5.0", "askMultiplierDown": "0.2"}]

        def get_avg_price(self, sym):
            assert sym == "BTCFDUSD"
            return 90_000.0 / self.fx

        def get_symbol_position(self, sym):
            assert sym == "BTCFDUSD"
            return SimpleNamespace(net_qty=self.net_qty, free=self.net_qty, locked=0.0, borrowed=0.0, interest=0.0)

        def get_avg_entry_price(self, sym, qty):
            assert sym == "BTCFDUSD"
            return self.avg_entry_exec

        def place_limit_order(self, sym, side, qty, price, **kw):
            self.placed_limits.append((sym, side, qty, price))
            return 555

        def place_oco_order(self, sym, side, qty, price, stop_price, stop_limit_price):
            self.placed_ocos.append((sym, side, qty, price, stop_price, stop_limit_price))
            return True

        def get_my_trades(self, sym, limit=500):
            assert sym == "BTCFDUSD"
            return list(self.trades)

        def cancel_all_symbol_orders(self, sym):
            assert sym == "BTCFDUSD"
            return True

    fc = FakeClient()
    broker = BinanceMarginBroker(fc, "BTCUSDT", execution_symbol="BTCFDUSD", max_depeg_pct=0.5)

    # 1) Normal FX (0.9990, 0.1% dev <= 0.5%): preflight passes
    intent = OrderIntent(
        symbol="BTCUSDT", side="LONG", order_type="limit",
        entry_ref=89_500.0, limit_price=89_500.0, stop_loss=88_500.0, take_profit=91_500.0,
        risk_pct=1.0, decision_ref="dec_fd1", pending_timeout_min=240,
    )
    ok, reason = broker.preflight_order(intent)
    assert ok is True, reason

    # 2) Depeg circuit breaker: FX=0.9800 (2% dev > 0.5%) -> preflight fails closed AND place_limit_order returns None!
    fc.fx = 0.9800
    broker._fx_cache = None
    ok_d, why_d = broker.preflight_order(intent)
    assert ok_d is False and "stablecoin_depeg" in why_d
    assert broker.place_limit_order("BTCUSDT", "BUY", 0.01, 89_500.0, stop_loss=88_500.0, take_profit=91_500.0) is None

    # 3) Restore healthy FX (0.9990): submit LIMIT -> placed on BTCFDUSD at price / 0.9990!
    fc.fx = 0.9990
    broker._fx_cache = None
    oid = broker.place_limit_order("BTCUSDT", "BUY", 0.01, 89_500.0, stop_loss=88_500.0, take_profit=91_500.0)
    assert oid == "555"
    assert len(fc.placed_limits) == 1
    sym_sent, side_sent, qty_sent, px_sent = fc.placed_limits[0]
    assert sym_sent == "BTCFDUSD" and side_sent == "BUY" and qty_sent == 0.01
    assert abs(px_sent - (89_500.0 / 0.9990)) < 1e-4

    # 4) Fill detected on BTCFDUSD -> BrokerEvent("fill") normalized back to canonical USD price (~89,500)!
    fc.net_qty = 0.01
    fc.avg_entry_exec = 89_500.0 / 0.9990
    fc.trades = [
        {"id": 10, "orderId": 555, "isBuyer": True, "qty": "0.01", "price": str(fc.avg_entry_exec),
         "commission": "0.0", "commissionAsset": "FDUSD", "time": 1_798_000_010_000},
    ]
    broker.on_bar({"open_time": 1_798_000_020_000, "close": 89_600.0})
    evs = broker.drain_events()
    assert len(evs) == 1 and evs[0].kind == "fill" and evs[0].symbol == "BTCUSDT"
    assert abs(evs[0].price - 89_500.0) < 1e-4

    # 5) Place OCO -> sent to BTCFDUSD at TP/SL ÷ fx
    assert broker.place_oco_order("BTCUSDT", "SELL", 0.01, 91_500.0, 88_500.0, 88_490.0) is True
    assert fc.placed_ocos[0][0] == "BTCFDUSD"
    assert abs(fc.placed_ocos[0][3] - (91_500.0 / 0.9990)) < 1e-4

    # 6) mark_price() returns canonical USD (~90,000)
    assert abs(broker.mark_price() - 90_000.0) < 1e-4

    # 7) TP exit on BTCFDUSD (0% maker fee!) -> BrokerEvent("exit") classified as "tp", price normalized to ~91,500, fee=0.0
    fc.net_qty = 0.0
    fc.trades.append(
        {"id": 11, "orderId": 556, "isBuyer": False, "qty": "0.01", "price": str(91_500.0 / 0.9990),
         "commission": "0.0", "commissionAsset": "FDUSD", "time": 1_798_000_900_000},
    )
    broker.on_bar({"open_time": 1_798_000_910_000, "close": 91_500.0})
    evs2 = broker.drain_events()
    assert len(evs2) == 1 and evs2[0].kind == "exit" and evs2[0].symbol == "BTCUSDT"
    assert evs2[0].reason == "tp"
    assert abs(evs2[0].price - 91_500.0) < 1e-3
    assert evs2[0].fee == 0.0


def test_default_usdt_broker_makes_zero_fx_calls():
    """When execution_symbol == symbol (default USDT), _fx_rate makes zero ticker calls."""
    calls = []

    class SpyClient:
        def get_ticker_price(self, sym):
            calls.append(sym)
            return 100.0

    b = BinanceMarginBroker(SpyClient(), "XAUTUSDT")
    assert b.exec_symbol == "XAUTUSDT" and b._is_cross_quote is False
    assert b._fx_rate(strict=True) == 1.0
    assert calls == []

    b2 = BinanceMarginBroker(SpyClient(), "BTCUSDT", execution_symbol="BTCUSDT")
    assert b2.exec_symbol == "BTCUSDT" and b2._is_cross_quote is False
    assert b2._fx_rate(strict=True) == 1.0
    assert calls == []
