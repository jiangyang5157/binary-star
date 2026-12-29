"""Regression tests for Execution, Broker, Sizing, Reconciler, and LiveLoop fixes (P0/P1/P2)."""
from __future__ import annotations

import threading
import time
from types import SimpleNamespace

import pytest
import requests
from binance.error import ClientError, ServerError

from src.execution.binance_broker import (
    AmbiguousOrderError,
    BinanceMarginBroker,
    make_client_order_id,
)
from src.execution.brokers import Position
from src.execution.decision_sources import DecisionView
from src.execution.execution_runner import ExecutionRunner
from src.execution.executor import ExecutorConfig
from src.execution.exit_policies import FixedSlTpPolicy
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.execution.live_loop import LiveLoop, latest_closed_grid_ts, live_status, start_paper_live, stop_live
from src.execution.reconciler import reconcile
from src.execution.sizing import preview_sizing
from src.infrastructure.binance.client import BinanceFuturesClient
from src.infrastructure.binance.margin_client import BinanceMarginClient
from src.pipeline.data import load_system_config


class _SeqSource:
    def __init__(self, current=None):
        self.current = current

    def latest(self, symbol, *, as_of=None):
        return self.current


class _MockMarginClient:
    """Rich fake BinanceMarginClient supporting P0/P1/P2 broker behaviors."""

    def __init__(self, *, symbol="BTCUSDT"):
        self.symbol = symbol
        self.position = None
        self.avg_calls: list[float] = []
        self.avg = 0.0
        self.trades: list[dict] = []
        self.active_orders: list = []
        self.tickers: dict[str, float] = {symbol: 50000.0, "BTCUSDT": 50000.0, "BNBUSDT": 600.0}
        self.placed: list[dict] = []
        self.oco_calls: list[dict] = []
        self.cancel_calls: int = 0
        self.close_calls: int = 0
        self.call_log: list[str] = []
        self._last_order_response = None
        self.next_order_id = 1001
        self.next_transact_time = 1_700_000_000_000
        self.market_exc = None
        self.limit_exc = None
        self.order_lookup: dict[str, tuple[str, dict | None]] = {}
        self.order_by_id: dict[str, dict] = {}
        self.on_cancel_hook = None
        self.fail_oco = False

    def get_symbol_position(self, symbol):
        return self.position

    def get_avg_entry_price(self, symbol, net_qty):
        self.avg_calls.append(net_qty)
        return self.avg

    def get_ticker_price(self, symbol):
        return float(self.tickers.get(symbol, 0.0))

    def get_my_trades(self, symbol, limit=500):
        return list(self.trades)

    def get_active_orders(self, symbol=None):
        return list(self.active_orders)

    def get_margin_order(self, symbol, order_id=None, *, orig_client_order_id=None):
        if order_id is not None:
            return self.order_by_id.get(str(order_id))
        if orig_client_order_id and orig_client_order_id in self.order_lookup:
            return self.order_lookup[orig_client_order_id][1]
        return None

    def query_margin_order_by_client_id(self, symbol, orig_client_order_id):
        return self.order_lookup.get(orig_client_order_id, ("unknown", None))

    def place_market_order(self, symbol, side, qty, *, client_order_id=None, raise_ambiguous=False):
        self.placed.append({"type": "MARKET", "side": side, "qty": qty, "client_order_id": client_order_id})
        if self.market_exc is not None:
            exc = self.market_exc
            if isinstance(exc, ClientError):
                return None
            if raise_ambiguous:
                raise exc
            return None
        oid = self.next_order_id
        self.next_order_id += 1
        self._last_order_response = {"orderId": oid, "transactTime": self.next_transact_time}
        return oid

    def place_limit_order(self, symbol, side, qty, price, *, client_order_id=None, raise_ambiguous=False):
        self.placed.append({"type": "LIMIT", "side": side, "qty": qty, "price": price, "client_order_id": client_order_id})
        if self.limit_exc is not None:
            exc = self.limit_exc
            if isinstance(exc, ClientError):
                return None
            if raise_ambiguous:
                raise exc
            return None
        oid = self.next_order_id
        self.next_order_id += 1
        self._last_order_response = {"orderId": oid, "transactTime": self.next_transact_time}
        return oid

    def place_oco_order(self, symbol, side, qty, price, stop_price, stop_limit_price):
        self.call_log.append("oco")
        self.oco_calls.append({"side": side, "qty": qty, "price": price, "stop_price": stop_price})
        return not self.fail_oco

    def cancel_all_symbol_orders(self, symbol):
        self.call_log.append("cancel")
        self.cancel_calls += 1
        if callable(self.on_cancel_hook):
            self.on_cancel_hook()
        return True

    def execute_market_close(self, symbol):
        self.call_log.append("close")
        self.close_calls += 1
        return True

    def get_cross_margin_account(self):
        return SimpleNamespace(total_net_asset_of_btc=0.1, assets=[SimpleNamespace(asset="USDT", net_asset=5000.0)])


# ── P0-1: signed net_qty passed on SHORT fills & side mismatch check ────────

def test_p0_1_short_fill_passes_signed_net_qty_and_rejects_side_mismatch():
    c = _MockMarginClient(symbol="BTCUSDT")
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    assert b.place_market_order("BTCUSDT", "SELL", 0.05, stop_loss=51000.0, take_profit=48000.0) == "1001"
    c.position = SimpleNamespace(net_qty=-0.05)
    c.avg = 50000.0
    b.on_bar({"close": 50000.0})
    evs = b.drain_events()
    assert len(evs) == 1 and evs[0].kind == "fill" and evs[0].qty == 0.05 and evs[0].price == 50000.0
    assert c.avg_calls == [-0.05]

    # Side mismatch: pending LONG but exchange shows SHORT -> must raise, not attribute
    c2 = _MockMarginClient(symbol="BTCUSDT")
    b2 = BinanceMarginBroker(c2, "BTCUSDT", execution_symbol="BTCUSDT")
    assert b2.place_market_order("BTCUSDT", "BUY", 0.05, stop_loss=48000.0, take_profit=52000.0) == "1001"
    c2.position = SimpleNamespace(net_qty=-0.05)
    with pytest.raises(RuntimeError, match="side mismatch"):
        b2.on_bar({"close": 50000.0})
    assert b2.drain_events() == []
    assert b2._pending is not None


# ── P0-2: get_avg_entry_price backward endTime pagination + dedup + cap ─────

def test_p0_2_get_avg_entry_price_backward_pagination_dedup_and_page_cap():
    c = BinanceMarginClient(api_key="k", api_secret="s")
    calls = []

    def fake_my_trades(**kwargs):
        calls.append(dict(kwargs))
        # Return 500 duplicate/sparse SELL trades so LONG coverage is never met -> must stop cleanly!
        end_t = kwargs.get("endTime")
        base_t = 10_000_000 if end_t is None else end_t - 500
        return [
            {"id": 9000 + i, "time": base_t + i, "isBuyer": False, "price": "100.0", "qty": "0.01"}
            for i in range(500)
        ]

    c.client = SimpleNamespace(margin_my_trades=fake_my_trades)
    avg = c.get_avg_entry_price("BTCUSDT", 0.5)
    assert avg == 0.0
    # Strictly capped at 2 calls here because page 2 returns identical trade IDs -> breaks immediately!
    assert len(calls) == 2
    assert "fromId" not in calls[1]
    assert calls[1]["endTime"] == 10_000_000 - 1

    # Now test distinct pages with no coverage -> caps at max_pages = 5
    calls2 = []
    page_no = {"n": 0}

    def fake_distinct_pages(**kwargs):
        calls2.append(dict(kwargs))
        p = page_no["n"]
        page_no["n"] += 1
        start_id = (10 - p) * 1000
        start_t = (10 - p) * 100_000
        return [
            {"id": start_id + i, "time": start_t + i, "isBuyer": False, "price": "100.0", "qty": "0.01"}
            for i in range(500)
        ]

    c.client = SimpleNamespace(margin_my_trades=fake_distinct_pages)
    assert c.get_avg_entry_price("ETHUSDT", 1.0) == 0.0
    assert len(calls2) == 5
    assert all("fromId" not in kw for kw in calls2)
    assert calls2[1]["endTime"] == 1_000_000 - 1


# ── P0-3: net_qty_tolerance treats dust & SHORT interest as flat ────────────

def test_p0_3_dust_and_short_interest_below_tolerance_treated_as_flat():
    c = _MockMarginClient(symbol="BTCUSDT")
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    # BTCUSDT net_qty_tolerance = 0.0001; residual SHORT interest = -0.00005
    c.position = SimpleNamespace(net_qty=-0.00005)
    assert b._fetch_signed_net_qty() == 0.0
    assert b._fetch_net_qty() == 0.0
    assert b.get_position("BTCUSDT") is None

    # Tracked SHORT position closes cleanly when only -0.00005 interest dust remains
    b.track_existing(Position("BTCUSDT", "SHORT", 0.02, 50000.0, 51000.0, 48000.0), fill_ts=1_700_000_000_000)
    c.trades = [{"id": 55, "time": 1_700_000_010_000, "isBuyer": True, "price": "48000.0", "qty": "0.02",
                 "commission": "0.5", "commissionAsset": "USDT"}]
    b.on_bar({"close": 48000.0})
    evs = b.drain_events()
    assert len(evs) == 1 and evs[0].kind == "exit" and evs[0].reason == "tp"
    assert b._tracked is None


# ── P0-4: deterministic newClientOrderId & ambiguous timeout recovery ───────

def test_p0_4_ambiguous_timeout_preserves_submitted_and_adopts_or_recovers(tmp_path):
    c = _MockMarginClient(symbol="BTCUSDT")
    c.market_exc = requests.exceptions.ReadTimeout("read timed out")
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    led = ExecutionLedger("BTCUSDT", root=tmp_path)
    intent = OrderIntent("BTCUSDT", "LONG", "market", 50000.0, 49000.0, 52000.0, 1.0, "d_ambig")
    view = DecisionView("BTCUSDT", 1_700_000_000_000, "enter", "d_ambig", "llm_strategy_run", "r1", "m1", None, intent)
    runner = ExecutionRunner(
        "BTCUSDT", decision_source=_SeqSource(view), broker=b,
        exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
        balance_usdt=1000.0, cap_usdt=1000.0,
        executor_cfg=ExecutorConfig("BTCUSDT", precision_qty=4, min_order_qty=0.001),
    )

    # Tick 1: ReadTimeout with unknown lookup -> ledger MUST stay submitted (NOT cancelled!)
    runner.on_bar({"open_time": 1_700_000_000_000})
    assert runner.last_error == "broker_ambiguous_error"
    assert len(c.placed) == 1
    assert c.placed[0]["client_order_id"] == make_client_order_id(led.open_state()["execution_ref"])
    assert led.open_state() is not None
    assert not any(e["type"] == "cancelled" for e in led.events())

    # Tick 2: Exchange actually filled the timed-out order -> _adopt_submitted_position adopts & places OCO!
    c.position = SimpleNamespace(net_qty=0.009)
    c.avg = 50010.0
    runner.on_bar({"open_time": 1_700_000_015_000})
    assert runner.status()["open"] is not None
    st = led.open_state()
    assert st.get("filled") is not None and st["filled"]["price"] == 50010.0
    assert st.get("protected", {}).get("ok") is True
    assert len(c.oco_calls) == 1


def test_p0_4_ambiguous_timeout_cancels_once_exchange_confirms_not_found(tmp_path):
    c = _MockMarginClient(symbol="BTCUSDT")
    c.limit_exc = ServerError(502, "bad gateway")
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    led = ExecutionLedger("BTCUSDT", root=tmp_path)
    intent = OrderIntent("BTCUSDT", "LONG", "limit", 50000.0, 49000.0, 52000.0, 1.0, "d_502",
                         limit_price=49500.0, pending_timeout_min=60)
    view = DecisionView("BTCUSDT", 1_700_000_000_000, "enter", "d_502", "llm_strategy_run", "r1", "m1", None, intent)
    runner = ExecutionRunner(
        "BTCUSDT", decision_source=_SeqSource(view), broker=b,
        exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
        balance_usdt=1000.0, cap_usdt=1000.0,
        executor_cfg=ExecutorConfig("BTCUSDT", precision_qty=4, min_order_qty=0.001),
    )

    # Tick 1: 502 + lookup unknown -> remains submitted
    runner.on_bar({"open_time": 1_700_000_000_000})
    ref = led.open_state()["execution_ref"]
    coid = make_client_order_id(ref)
    assert ref is not None

    # Tick 2: Exchange responds -2013 (not_found) + flat -> safely cancels and unblocks
    c.order_lookup[coid] = ("not_found", None)
    runner.on_bar({"open_time": 1_700_000_015_000})
    assert led.open_state() is None
    assert any(e["type"] == "cancelled" and e["reason"] == "ambiguous_confirmed_not_found" for e in led.events())


def test_p0_4_definite_client_error_records_cancelled(tmp_path):
    c = _MockMarginClient(symbol="BTCUSDT")
    c.market_exc = ClientError(400, -2010, "Account has insufficient balance", {})
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    led = ExecutionLedger("BTCUSDT", root=tmp_path)
    intent = OrderIntent("BTCUSDT", "LONG", "market", 50000.0, 49000.0, 52000.0, 1.0, "d_rej")
    view = DecisionView("BTCUSDT", 1_700_000_000_000, "enter", "d_rej", "llm_strategy_run", "r1", "m1", None, intent)
    runner = ExecutionRunner(
        "BTCUSDT", decision_source=_SeqSource(view), broker=b,
        exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
        balance_usdt=1000.0, cap_usdt=1000.0,
        executor_cfg=ExecutorConfig("BTCUSDT", precision_qty=4, min_order_qty=0.001),
    )
    runner.on_bar({"open_time": 1_700_000_000_000})
    assert led.open_state() is None
    assert any(e["type"] == "cancelled" and e["reason"] == "broker_rejected" for e in led.events())


# ── P0-5: SELL OCO and market close floor qty + min_order_qty guard ─────────

def test_p0_5_sell_oco_and_market_close_floor_qty_and_check_min_qty():
    c = BinanceMarginClient(api_key="k", api_secret="s")
    sent = []

    class _Spot:
        def new_margin_oco_order(self, **kw):
            sent.append(("oco", kw))
            return {"orderListId": 1}

        def new_margin_order(self, **kw):
            sent.append(("order", kw))
            return {"orderId": 2}

        def margin_account(self):
            return {
                "userAssets": [
                    {"asset": "BTC", "free": "0.00999", "locked": "0", "borrowed": "0", "interest": "0", "netAsset": "0.00999"},
                ]
            }

    c.client = _Spot()
    # Non-BNB base fee left 0.00999 BTC: must floor to 0.0099, NOT round to 0.0100
    assert c.place_oco_order("BTCUSDT", "SELL", 0.00999, 52000.0, 49000.0, 48990.0) is True
    assert sent[-1][1]["quantity"] == 0.0099

    assert c.execute_market_close("BTCUSDT") is True
    assert sent[-1][1]["quantity"] == 0.0099

    # Below min_order_qty (0.001 for BTCUSDT) -> refused locally without API call
    count_before = len(sent)
    assert c.place_oco_order("BTCUSDT", "SELL", 0.0009, 52000.0, 49000.0, 48990.0) is False
    assert len(sent) == count_before


# ── P0-6: server fill_ts & clock-skew tolerance on exit detection ───────────

def test_p0_6_server_transact_time_and_clock_skew_exit_detection():
    c = _MockMarginClient(symbol="BTCUSDT")
    server_fill_ts = 1_700_000_000_000
    c.next_transact_time = server_fill_ts
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    assert b.place_market_order("BTCUSDT", "BUY", 0.01, stop_loss=49000.0, take_profit=52000.0) == "1001"
    c.position = SimpleNamespace(net_qty=0.01)
    c.avg = 50000.0
    b.on_bar({"close": 50000.0})
    fill_ev = b.drain_events()[0]
    assert fill_ev.ts == server_fill_ts

    # Simulate 2-second host clock skew: tracked fill_ts is 2s ahead of Binance exit trade time
    b._tracked["fill_ts"] = server_fill_ts + 2000
    c.position = None
    c.trades = [
        {"id": 100, "time": server_fill_ts + 500, "isBuyer": False, "price": "52000.0", "qty": "0.01",
         "commission": "0.52", "commissionAsset": "USDT"},
    ]
    b.on_bar({"close": 52000.0})
    exit_evs = b.drain_events()
    assert len(exit_evs) == 1 and exit_evs[0].kind == "exit" and exit_evs[0].price == 52000.0


# ── P0-8: LIMIT sizing uses limit_price + _open_risk uses fill / limit ──────

def test_p0_8_limit_sizing_uses_limit_price_and_open_risk_uses_fill_or_limit(tmp_path, monkeypatch):
    # Confirmed live BTCUSDT 15:00Z regression: ref=49040.8, limit=48500, sl=47900, risk=$10
    intent = OrderIntent(
        symbol="BTCUSDT", side="LONG", order_type="limit",
        entry_ref=49040.8, limit_price=48500.0, stop_loss=47900.0, take_profit=50500.0,
        risk_pct=1.0, decision_ref="d_lim", pending_timeout_min=60,
    )
    cfg_exec = ExecutorConfig("BTCUSDT", precision_qty=4, precision_price=1,
                              min_order_qty=0.001, sl_slippage_buffer=10.0, taker_fee_rate=0.00075)
    sp = preview_sizing(intent, cfg_exec, cap_usdt=1000.0)
    assert sp.ok is True
    # effective risk/unit = (48500-47900) + 10.0 slip + 2*0.00075*48500 = 682.75 → floor(10/682.75, 4) = 0.0146
    assert sp.qty == pytest.approx(0.0146, abs=1e-4)
    assert sp.notional_usdt == pytest.approx(sp.qty * 48500.0, rel=1e-6)

    # LiveLoop._open_risk: pending limit uses limit_price; filled open uses filled price/qty
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    loop = LiveLoop("BTCUSDT", cfg=cfg, mode="paper", equity_usdt=1000.0,
                    decision_source=_SeqSource(), cycle_fn=lambda *a: {}, min_decision_ts=0)
    view = DecisionView("BTCUSDT", 1_700_000_000_000, "enter", "d_lim", "llm_strategy_run", "r", "m", None, intent)
    loop.ledger.record_submitted("ex_1", view, intent, 0.0148, mode="paper")
    loop.runner._pending = {"execution_ref": "ex_1"}
    open_r, notional, pend_r = loop._open_risk()
    assert open_r == 0.0 and notional == 0.0
    assert pend_r == pytest.approx(0.0148 * (48500.0 - 47900.0), abs=1e-3)

    loop.ledger.record_filled("ex_1", ts=1_700_000_060_000, price=48450.0, qty=0.0140)
    loop.runner._pending = None
    loop.runner._open = {"execution_ref": "ex_1"}
    open_r2, notional2, pend_r2 = loop._open_risk()
    assert open_r2 == pytest.approx(0.0140 * (48450.0 - 47900.0), abs=1e-3)
    assert notional2 == pytest.approx(0.0140 * 48450.0, abs=1e-2)
    assert pend_r2 == 0.0


# ── P1-1: Entry + Exit fee with commissionAsset conversion to USDT ──────────

def test_p1_1_live_fee_converts_base_bnb_usdt_and_sums_entry_plus_exit():
    c = _MockMarginClient(symbol="BTCUSDT")
    c.tickers["BNBUSDT"] = 600.0
    c.next_transact_time = 1_700_000_000_000
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    oid = b.place_market_order("BTCUSDT", "BUY", 0.01, stop_loss=49000.0, take_profit=52000.0)
    c.position = SimpleNamespace(net_qty=0.01)
    c.avg = 50000.0
    # Entry fee paid in BTC (base): 0.00001 BTC * 50000 = 0.50 USDT
    c.trades = [
        {"id": 10, "orderId": int(oid), "time": 1_700_000_000_000, "isBuyer": True,
         "price": "50000.0", "qty": "0.01", "commission": "0.00001", "commissionAsset": "BTC"},
    ]
    b.on_bar({"close": 50000.0})
    b.drain_events()
    assert b.place_oco_order("BTCUSDT", "SELL", 0.01, 52000.0, 49000.0, 48990.0)

    # Exit fee paid in BNB: 0.001 BNB * 600 = 0.60 USDT -> Total = 1.10 USDT
    c.position = None
    c.trades.append(
        {"id": 11, "orderId": 2002, "time": 1_700_000_900_000, "isBuyer": False,
         "price": "52000.0", "qty": "0.01", "commission": "0.001", "commissionAsset": "BNB"},
    )
    b.on_bar({"close": 52000.0})
    evs = b.drain_events()
    assert len(evs) == 1 and evs[0].kind == "exit"
    assert evs[0].fee == pytest.approx(1.10)


# ── P1-2: Market preflight bracket check & immediate fill+OCO poll ──────────

def test_p1_2_market_preflight_bracket_and_immediate_fill_protect(tmp_path):
    c = _MockMarginClient(symbol="BTCUSDT")
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    # LONG: ticker=52500 >= TP=52000 -> must reject
    c.tickers["BTCUSDT"] = 52500.0
    long_intent = OrderIntent("BTCUSDT", "LONG", "market", 50000.0, 49000.0, 52000.0, 1.0, "d_m1")
    ok, why = b.preflight_order(long_intent)
    assert ok is False and "market_bracket_invalid" in why

    # SHORT: ticker=47500 <= TP=48000 -> must reject
    c.tickers["BTCUSDT"] = 47500.0
    short_intent = OrderIntent("BTCUSDT", "SHORT", "market", 50000.0, 51000.0, 48000.0, 1.0, "d_m2")
    ok_s, why_s = b.preflight_order(short_intent)
    assert ok_s is False and "market_bracket_invalid" in why_s

    # Valid ticker=50000 -> passes preflight AND immediate poll places OCO in same on_bar!
    c.tickers["BTCUSDT"] = 50000.0
    assert b.preflight_order(long_intent)[0] is True

    # Simulate exchange filling market order immediately upon place_market_order
    orig_place = c.place_market_order

    def instant_fill(symbol, side, qty, **kw):
        oid = orig_place(symbol, side, qty, **kw)
        c.position = SimpleNamespace(net_qty=qty)
        c.avg = 50005.0
        return oid

    c.place_market_order = instant_fill
    led = ExecutionLedger("BTCUSDT", root=tmp_path)
    view = DecisionView("BTCUSDT", 1_700_000_000_000, "enter", "d_m1", "llm_strategy_run", "r1", "m1", None, long_intent)
    runner = ExecutionRunner(
        "BTCUSDT", decision_source=_SeqSource(view), broker=b,
        exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
        balance_usdt=1000.0, cap_usdt=1000.0,
        executor_cfg=ExecutorConfig("BTCUSDT", precision_qty=4, min_order_qty=0.001),
    )
    runner.on_bar({"open_time": 1_700_000_000_000})
    # Immediately filled AND OCO protected on the very first on_bar (zero 15s gap!)
    assert runner.status()["open"] is not None
    assert runner.status()["pending"] is None
    assert len(c.oco_calls) == 1
    assert led.open_state()["protected"]["ok"] is True


# ── P1-4: cancel_all_symbol_orders keeps _pending until flat confirmed ──────

def test_p1_4_cancel_preserves_broker_pending_until_flat_confirmed(tmp_path):
    c = _MockMarginClient(symbol="BTCUSDT")
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    led = ExecutionLedger("BTCUSDT", root=tmp_path)
    intent = OrderIntent("BTCUSDT", "LONG", "limit", 50000.0, 49000.0, 52000.0, 1.0, "d_c1",
                         limit_price=49500.0, pending_timeout_min=60)
    view = DecisionView("BTCUSDT", 1_700_000_000_000, "enter", "d_c1", "llm_strategy_run", "r1", "m1", None, intent)
    runner = ExecutionRunner(
        "BTCUSDT", decision_source=_SeqSource(view), broker=b,
        exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
        balance_usdt=1000.0, cap_usdt=1000.0,
        executor_cfg=ExecutorConfig("BTCUSDT", precision_qty=4, min_order_qty=0.001),
    )
    runner.on_bar({"open_time": 1_700_000_000_000})
    assert b._pending is not None

    # Direct cancel_all_symbol_orders must NOT clear b._pending
    assert b.cancel_all_symbol_orders("BTCUSDT") is True
    assert b._pending is not None

    # If get_position raises during _cancel_pending, b._pending MUST survive!
    orig_get_pos = c.get_symbol_position
    c.get_symbol_position = lambda sym: (_ for _ in ()).throw(RuntimeError("api blip"))
    assert runner._cancel_pending("test_cancel", 1_700_000_001_000) is False
    assert b._pending is not None and runner._pending is not None

    # Once get_position confirms flat, both runner._pending and b._pending are cleared
    c.get_symbol_position = orig_get_pos
    c.position = None
    assert runner._cancel_pending("test_cancel", 1_700_000_002_000) is True
    assert b._pending is None and runner._pending is None


# ── P1-5: has_active_exit_orders lot-step tolerance & cancel-before-close ───

def test_p1_5_has_active_exit_orders_floored_qty_and_cancel_before_emergency_close(tmp_path):
    c = _MockMarginClient(symbol="BTCUSDT")
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    # Position qty is 0.00999; active SELL OCO has floored orig_qty 0.0099 -> must match!
    c.active_orders = [SimpleNamespace(side="SELL", status="NEW", orig_qty=0.0099)]
    assert b.has_active_exit_orders("BTCUSDT", "SELL", 0.00999) is True
    # Tiny unrelated dust order 0.001 for 0.05 position -> must NOT match
    c.active_orders = [SimpleNamespace(side="SELL", status="NEW", orig_qty=0.001)]
    assert b.has_active_exit_orders("BTCUSDT", "SELL", 0.05) is False

    # Emergency close when OCO fails: MUST call cancel_all_symbol_orders BEFORE execute_market_close
    c.active_orders = []
    c.fail_oco = True
    c.position = SimpleNamespace(net_qty=0.01)
    c.avg = 50000.0
    led = ExecutionLedger("BTCUSDT", root=tmp_path)
    intent = OrderIntent("BTCUSDT", "LONG", "market", 50000.0, 49000.0, 52000.0, 1.0, "d_em")
    view = DecisionView("BTCUSDT", 1_700_000_000_000, "enter", "d_em", "llm_strategy_run", "r1", "m1", None, intent)
    led.record_submitted("ex_em", view, intent, 0.01, mode="live")
    led.record_filled("ex_em", ts=1_700_000_000_000, price=50000.0, qty=0.01)
    runner = ExecutionRunner(
        "BTCUSDT", decision_source=_SeqSource(), broker=b,
        exit_policy=FixedSlTpPolicy(), ledger=led, mode="live",
        balance_usdt=1000.0, cap_usdt=1000.0,
    )
    c.call_log.clear()
    runner._protect_open("ex_em", intent, 1_700_000_000_000)
    assert c.call_log == ["oco", "cancel", "close"]


# ── P1-6: _run() finally cancels pending even if stop() join times out ──────

def test_p1_6_run_finally_cancels_pending_after_slow_tick(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    entered_tick = threading.Event()
    release_tick = threading.Event()

    c = _MockMarginClient(symbol="XAUTUSDT")
    b = BinanceMarginBroker(c, "XAUTUSDT")
    src = _SeqSource()
    now = 1797390000000
    ts = latest_closed_grid_ts(now, cfg)
    intent = OrderIntent("XAUTUSDT", "LONG", "limit", 100.0, 90.0, 110.0, 0.5, "d_slow",
                         limit_price=99.0, pending_timeout_min=60)
    view = DecisionView("XAUTUSDT", ts, "enter", "d_slow", "llm_strategy_run", "r", "m", None, intent)

    calls = {"n": 0}

    def slow_cycle(symbol, cfg_, ts_):
        calls["n"] += 1
        src.current = view
        if calls["n"] == 1:
            return {}
        entered_tick.set()
        release_tick.wait(timeout=5.0)
        return {}

    loop = LiveLoop("XAUTUSDT", cfg=cfg, broker=b, decision_source=src,
                    cycle_fn=slow_cycle, min_decision_ts=0, tick_seconds=1.0)
    # Initial tick places the resting pending limit
    loop.tick(now)
    assert loop.status()["pending"] is not None
    # Start thread; second tick blocks inside slow_cycle while stop() triggers
    loop.last_cycle_ts = 0  # force cycle_due on thread tick
    t = threading.Thread(target=loop._run, daemon=True)
    loop._thread = t
    t.start()
    assert entered_tick.wait(timeout=3.0)
    loop._stop.set()
    release_tick.set()
    t.join(timeout=3.0)
    assert not t.is_alive()
    assert loop.status()["pending"] is None
    assert c.cancel_calls >= 1


# ── P1-7: start_paper_live releases _LOCK during slow tick & forwards mode ──

def test_p1_7_lock_released_during_start_and_mode_forwarded(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    import src.execution.live_loop as ll

    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    monkeypatch.setattr(ll, "load_system_config", lambda: cfg)

    in_cycle = threading.Event()
    proceed = threading.Event()
    status_returned = threading.Event()

    def slow_cycle(symbol, cfg_, ts_):
        in_cycle.set()
        proceed.wait(timeout=5.0)
        return {}

    def starter():
        start_paper_live("BTCUSDT", equity_usdt=1000.0, strategy_mode="llm",
                         cycle_fn=slow_cycle, decision_source=_SeqSource(), tick_seconds=60.0)

    th = threading.Thread(target=starter, daemon=True)
    th.start()
    assert in_cycle.wait(timeout=3.0)
    # Must NOT deadlock on _LOCK while start_paper_live is inside initial tick!
    def check_status():
        live_status()
        status_returned.set()

    st_th = threading.Thread(target=check_status, daemon=True)
    st_th.start()
    assert status_returned.wait(timeout=1.5), "_LOCK was held during start_paper_live initial tick!"
    proceed.set()
    th.join(timeout=3.0)
    stop_live("BTCUSDT")

    # Verify mode kwarg is safely forwarded when constructor accepts it
    captured = {}

    class _FakeLLMDecSource:
        def __init__(self, cfg=None, *, mode=None):
            captured["src_mode"] = mode

        def latest(self, symbol, *, as_of=None):
            return None

    class _FakeLLMCycle:
        def __init__(self, **kwargs):
            captured["cyc_mode"] = kwargs.get("mode")

        def __call__(self, *a, **k):
            return {}

    import src.pipeline.llm_strategy.live_decision as ld
    monkeypatch.setattr(ld, "LLMDecisionSource", _FakeLLMDecSource)
    monkeypatch.setattr(ld, "LLMLiveCycle", _FakeLLMCycle)
    LiveLoop("BTCUSDT", cfg=cfg, mode="paper", strategy_mode="llm", equity_usdt=1000.0)
    assert captured == {"src_mode": "paper", "cyc_mode": "paper"}


# ── P1-8: Partial LIMIT cancels remainder first, re-fetches final qty; exit uses qty_sum ──

def test_p1_8_partial_limit_cancels_first_refetches_qty_and_exit_uses_qty_sum():
    c = _MockMarginClient(symbol="BTCUSDT")
    b = BinanceMarginBroker(c, "BTCUSDT", execution_symbol="BTCUSDT")
    oid = b.place_limit_order("BTCUSDT", "BUY", 1.0, 49500.0, stop_loss=49000.0, take_profit=52000.0)
    # Initial poll sees 0.4 filled; during cancel_all_symbol_orders another 0.2 fills -> final 0.6!
    c.position = SimpleNamespace(net_qty=0.4)
    c.avg = 49500.0

    def fill_more_during_cancel():
        c.position = SimpleNamespace(net_qty=0.6)
        c.avg = 49510.0

    c.on_cancel_hook = fill_more_during_cancel
    b.on_bar({"close": 49500.0})
    evs = b.drain_events()
    assert c.cancel_calls == 1
    assert len(evs) == 1 and evs[0].kind == "fill"
    assert evs[0].qty == 0.6 and evs[0].price == 49510.0
    assert b._tracked["qty"] == 0.6

    # Exit: closing trades sum to 0.599 (e.g. after base fee) -> report qty_sum 0.599, not stale 0.6
    b.place_oco_order("BTCUSDT", "SELL", 0.6, 52000.0, 49000.0, 48990.0)
    c.position = None
    c.trades = [
        {"id": 99, "time": int(b._tracked["fill_ts"]) + 10_000, "isBuyer": False,
         "price": "52000.0", "qty": "0.599", "commission": "0.3", "commissionAsset": "USDT"},
    ]
    b.on_bar({"close": 52000.0})
    exit_evs = b.drain_events()
    assert len(exit_evs) == 1 and exit_evs[0].kind == "exit"
    assert exit_evs[0].qty == pytest.approx(0.599)


# ── P1-9: _paper_tick replays all unseen bars before cycle_fn & sets mark on pending ──

def test_p1_9_paper_tick_replays_all_unseen_bars_before_cycle_and_marks_pending(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)

    # Create 4 sequential 15m bars; bar 2 hits TP=110 while we are delayed until bar 3!
    base_ts = 1_797_390_000_000
    t0 = latest_closed_grid_ts(base_ts, cfg)
    bars_store = [
        {"open_time": t0, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
    ]
    monkeypatch.setattr("src.execution.live_loop.load_klines", lambda sym, tf, cfg_: list(bars_store))

    src = _SeqSource()
    seen_open_during_cycle = []

    def cycle(symbol, cfg_, ts_):
        seen_open_during_cycle.append((ts_, loop.runner._has_open_position()))
        if ts_ == t0:
            intent = OrderIntent("XAUTUSDT", "LONG", "market", 100.0, 90.0, 110.0, 0.5, "p_enter")
            src.current = DecisionView("XAUTUSDT", ts_, "enter", "p_enter", "llm_strategy_run", "r", "m", None, intent)
        elif ts_ == t0 + 3 * 900_000:
            # New limit order after previous position exited on intermediate bar!
            intent = OrderIntent("XAUTUSDT", "LONG", "limit", 105.0, 95.0, 120.0, 0.5, "p_lim",
                                 limit_price=102.0, pending_timeout_min=60)
            src.current = DecisionView("XAUTUSDT", ts_, "enter", "p_lim", "llm_strategy_run", "r", "m", None, intent)

    loop = LiveLoop("XAUTUSDT", cfg=cfg, mode="paper", equity_usdt=1000.0,
                    decision_source=src, cycle_fn=cycle, min_decision_ts=0)

    # Tick at t0: feeds bar0, cycle submits market order (pending) -> mark_price populated even while pending!
    loop.tick(t0 + 900_000 + 1000)
    assert loop.status()["pending"] is not None
    assert loop.status()["mark_price"] == 100.0

    # Delay across 3 bars: bar1 fills at 100, bar2 clears TP (incl. 2.0R runner=120) and exits, bar3 is flat at 105!
    bars_store.extend([
        {"open_time": t0 + 900_000, "open": 100.0, "high": 102.0, "low": 99.0, "close": 101.0},
        {"open_time": t0 + 2 * 900_000, "open": 101.0, "high": 122.0, "low": 100.0, "close": 111.0},
        {"open_time": t0 + 3 * 900_000, "open": 106.0, "high": 107.0, "low": 104.0, "close": 105.0},
    ])
    loop.tick(t0 + 4 * 900_000 + 1000)
    # Bar1+Bar2+Bar3 replayed in order BEFORE cycle_fn ran at t0+3*900k -> has_open_position was False!
    assert seen_open_during_cycle[-1] == (t0 + 3 * 900_000, False)
    assert len(loop.ledger.closed_trades()) == 1
    assert loop.ledger.closed_trades()[0]["closed"]["reason"] == "tp"
    # New limit order submitted immediately after cycle_fn, and mark_price is set to 105.0!
    assert loop.status()["pending"] is not None
    assert loop.status()["mark_price"] == 105.0


# ── P2 wins: backoff, rounded OCO tp/sl, reconciler side_mismatch, ServerError retry ──

def test_p2_cycle_backoff_stops_retry_storm(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    monkeypatch.setattr("src.execution.live_loop.load_klines", lambda *a, **k: [])

    attempts = {"n": 0}

    def boom(symbol, cfg_, ts_):
        attempts["n"] += 1
        raise RuntimeError("timesfm down")

    loop = LiveLoop("XAUTUSDT", cfg=cfg, mode="paper", equity_usdt=1000.0,
                    decision_source=_SeqSource(), cycle_fn=boom, min_decision_ts=0, tick_seconds=15.0)
    now = 1_797_390_000_000
    # Tick 1 fails -> backoff 30s
    loop.tick(now)
    assert attempts["n"] == 1
    # 15s later -> still in backoff, must NOT call boom again
    loop.tick(now + 15_000)
    assert attempts["n"] == 1
    # Exhaust remaining 3 retries with sufficient time gaps -> stops at max_retries=4
    loop.tick(now + 35_000)
    loop.tick(now + 100_000)
    loop.tick(now + 300_000)
    assert attempts["n"] == 4
    # Even 10 minutes later on same bar -> does NOT spin anymore
    loop.tick(now + 700_000)
    assert attempts["n"] == 4


def test_p2_oco_stores_rounded_tp_sl_for_accurate_exit_classification():
    c = _MockMarginClient(symbol="XAUTUSDT")
    b = BinanceMarginBroker(c, "XAUTUSDT")
    b.track_existing(Position("XAUTUSDT", "LONG", 0.1, 3000.0), fill_ts=1_700_000_000_000)
    # XAUTUSDT precision_price=1; SELL floor rounds 3100.07 -> 3100.0
    assert b.place_oco_order("XAUTUSDT", "SELL", 0.1, 3100.07, 2950.07, 2949.07) is True
    assert b._tracked["tp"] == 3100.0
    assert b._tracked["sl"] == 2950.0
    # Fill at Binance's rounded TP 3100.0 -> classified as "tp", NOT "manual"
    c.position = None
    c.trades = [{"id": 1, "time": 1_700_000_100_000, "isBuyer": False, "price": "3100.0", "qty": "0.1", "commission": "0.1"}]
    b.on_bar({"close": 3100.0})
    evs = b.drain_events()
    assert len(evs) == 1 and evs[0].reason == "tp"


def test_p2_reconciler_detects_side_mismatch(tmp_path):
    led = ExecutionLedger("BTCUSDT", root=tmp_path)
    led.append({"type": "submitted", "execution_ref": "ex_side", "symbol": "BTCUSDT", "ts": 1, "side": "LONG"})
    led.append({"type": "filled", "execution_ref": "ex_side", "ts": 2, "price": 50000.0, "qty": 0.01})

    class _B:
        def get_position(self, symbol):
            return Position("BTCUSDT", "SHORT", 0.01, 50000.0)

    res = reconcile("BTCUSDT", led, _B())
    assert res.status == "side_mismatch"
    assert res.can_trade is False


def test_p2_futures_client_retries_and_catches_server_error_and_request_exc():
    fc = BinanceFuturesClient(network_config={"api_timeout_seconds": 5, "retry_count": 2})
    calls = {"n": 0}

    def flaky_funding(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ServerError(503, "service unavailable")
        return [{"fundingRate": "0.0001", "fundingTime": 1_700_000_000_000}]

    fc.client = SimpleNamespace(
        funding_rate=flaky_funding,
        depth=lambda **kw: (_ for _ in ()).throw(ServerError(502, "bad gateway")),
        long_short_account_ratio=lambda **kw: (_ for _ in ()).throw(requests.exceptions.Timeout("timeout")),
    )
    res = fc.fetch_funding_rate("BTCUSDT")
    assert calls["n"] == 2 and len(res) == 1 and res[0].funding_rate == 0.0001
    # ServerError and RequestException are caught cleanly without crashing
    ob = fc.fetch_order_book("BTCUSDT")
    assert ob.bids == [] and ob.asks == []
    assert fc.fetch_long_short_ratio("BTCUSDT", "1h") == []
