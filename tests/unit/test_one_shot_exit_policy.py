"""Comprehensive unit tests for OneShotPartialBePolicy (15s fast heartbeat, Real Live + Paper Live)."""
from __future__ import annotations

from dataclasses import dataclass
import pytest

from src.execution.binance_broker import BinanceMarginBroker
from src.execution.brokers import Position
from src.execution.decision_sources import DecisionView
from src.execution.execution_runner import ExecutionRunner
from src.execution.executor import ExecutorConfig
from src.execution.exit_policies import (
    FixedSlTpPolicy,
    OneShotExitConfig,
    OneShotPartialBePolicy,
    load_exit_policy,
    load_one_shot_exit_config,
)
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.execution.paper_broker import PaperBroker


class _StaticSource:
    def __init__(self, view=None):
        self.view = view

    def latest(self, symbol: str, *, as_of=None):
        return self.view


@dataclass
class _FakePos:
    symbol: str
    base_asset: str
    quote_asset: str
    net_qty: float
    borrowed: float = 0.0
    free: float = 0.0
    locked: float = 0.0


class _FakeBinanceClient:
    """Simulated Binance Cross Margin client for real-money one-shot lifecycle testing."""

    def __init__(self, *, ticker: float = 60.0):
        self.ticker = ticker
        self.net_qty = 0.0
        self.avg_entry = 0.0
        self.oco_calls = []
        self.partial_calls = []
        self.cancel_calls = 0
        self.emergency_closes = 0
        self.trades = []
        self.oco_should_fail_first = 0
        self.partial_should_fail = False
        self.cancel_should_fail = False
        self.cancel_triggers_full_close = False
        self._tid = 100

    def get_ticker_price(self, symbol: str) -> float:
        return self.ticker

    def get_symbol_position(self, symbol: str):
        if abs(self.net_qty) < 1e-9:
            return _FakePos(symbol, "SOL", "USDT", 0.0, 0.0, 0.0, 0.0)
        return _FakePos(symbol, "SOL", "USDT", self.net_qty, 0.0, max(0.0, self.net_qty), 0.0)

    def get_avg_entry_price(self, symbol: str, net_qty: float) -> float:
        return self.avg_entry

    def get_active_orders(self, symbol: str):
        return []

    def get_open_orders(self, symbol: str):
        return []

    def get_recent_trades(self, symbol: str, limit: int = 500):
        return list(self.trades)

    def get_my_trades(self, symbol: str, limit: int = 500):
        return list(self.trades)

    def _round_price(self, price: float, p_price: int, side: str) -> float:
        return round(float(price), int(p_price))

    def _get_precisions(self, symbol: str):
        return (2, 2, 0.0001)

    def _get_min_order_qty(self, symbol: str):
        return 0.01

    def place_oco_order(self, symbol: str, side: str, qty: float, price: float,
                        stop_price: float, stop_limit_price: float) -> bool:
        self.oco_calls.append({
            "symbol": symbol, "side": side, "qty": qty, "price": price,
            "stop_price": stop_price, "stop_limit_price": stop_limit_price,
        })
        if self.oco_should_fail_first > 0:
            self.oco_should_fail_first -= 1
            return False
        return True

    def cancel_all_symbol_orders(self, symbol: str) -> bool:
        self.cancel_calls += 1
        if self.cancel_should_fail:
            return False
        if self.cancel_triggers_full_close:
            self.net_qty = 0.0
        return True

    def execute_partial_market_close(self, symbol: str, side: str, qty: float, *, client_order_id=None):
        self.partial_calls.append({"symbol": symbol, "side": side, "qty": qty, "cid": client_order_id})
        if self.partial_should_fail:
            return None
        if side == "SELL":
            self.net_qty = round(self.net_qty - qty, 8)
            is_buyer = False
        else:
            self.net_qty = round(self.net_qty + qty, 8)
            is_buyer = True
        self._tid += 1
        self.trades.append({
            "id": self._tid,
            "time": 1_798_200_000_000,
            "price": str(self.ticker),
            "qty": str(qty),
            "commission": str(round(qty * self.ticker * 0.00075, 6)),
            "commissionAsset": "USDT",
            "isBuyer": is_buyer,
        })
        return float(qty)

    def execute_market_close(self, symbol: str) -> bool:
        self.emergency_closes += 1
        self.net_qty = 0.0
        return True


def test_config_loads_enabled_70pct_2r_defaults():
    cfg = load_one_shot_exit_config()
    assert cfg.enabled is True
    assert cfg.trigger_r == 1.0
    assert cfg.partial_frac == 0.70
    assert cfg.be_offset_r == 0.15
    assert cfg.min_runner_tp_r == 2.0
    pol = load_exit_policy(sl_slippage_buffer=0.05)
    assert isinstance(pol, OneShotPartialBePolicy)
    pol_off = load_exit_policy(one_shot_cfg=OneShotExitConfig(enabled=False))
    assert type(pol_off) is FixedSlTpPolicy


def test_evaluate_one_shot_long_and_short_math_and_min_runner_tp():
    pol = OneShotPartialBePolicy(
        sl_slippage_buffer=0.0,
        one_shot_cfg=OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0),
    )
    # LONG: entry=100, sl=98 (risk=2), orig_tp=103 (1.5R < 2.0R -> expands to 104 = 2.0R)
    pos_l = Position("SOLUSDT", "LONG", 10.0, 100.0, 98.0, 103.0)
    assert pol.evaluate_one_shot(pos_l, 101.99, orig_entry=100.0, orig_sl=98.0, orig_tp=103.0,
                                 precision_qty=2, min_order_qty=0.01) is None
    plan = pol.evaluate_one_shot(pos_l, 102.0, orig_entry=100.0, orig_sl=98.0, orig_tp=103.0,
                                 precision_qty=2, min_order_qty=0.01)
    assert plan is not None
    assert plan.can_split is True
    assert plan.partial_qty == 7.0
    assert plan.remaining_qty == 3.0
    assert plan.new_sl == pytest.approx(100.30)  # +0.15R
    assert plan.new_tp == pytest.approx(104.00)  # max(1.5R, 2.0R) = 2.0R

    # LONG when orig_tp is ALREADY > 2.0R (e.g. 2.5R = 105): preserve orig_tp (no geometric blowup!)
    plan_wide = pol.evaluate_one_shot(pos_l, 102.0, orig_entry=100.0, orig_sl=98.0, orig_tp=105.0,
                                      precision_qty=2, min_order_qty=0.01)
    assert plan_wide is not None and plan_wide.new_tp == pytest.approx(105.0)

    # SHORT: entry=100, sl=102 (risk=2), orig_tp=97 (1.5R -> 96 = 2.0R)
    pos_s = Position("SOLUSDT", "SHORT", 10.0, 100.0, 102.0, 97.0)
    plan_s = pol.evaluate_one_shot(pos_s, 98.0, orig_entry=100.0, orig_sl=102.0, orig_tp=97.0,
                                   precision_qty=2, min_order_qty=0.01)
    assert plan_s is not None
    assert plan_s.can_split is True and plan_s.partial_qty == 7.0 and plan_s.remaining_qty == 3.0
    assert plan_s.new_sl == pytest.approx(99.70)
    assert plan_s.new_tp == pytest.approx(96.00)

    # Small qty below min_order_qty split -> cleanly falls back to pure breakeven (can_split=False)
    pos_tiny = Position("BTCUSDT", "LONG", 0.0015, 50000.0, 49000.0, 52000.0)
    plan_tiny = pol.evaluate_one_shot(pos_tiny, 51000.0, orig_entry=50000.0, orig_sl=49000.0, orig_tp=52000.0,
                                      precision_qty=4, min_order_qty=0.001)
    assert plan_tiny is not None
    assert plan_tiny.can_split is False
    assert plan_tiny.partial_qty == 0.0
    assert plan_tiny.remaining_qty == 0.0015
    assert plan_tiny.new_sl == pytest.approx(50150.0)


def test_paper_broker_one_shot_partial_tp_and_be_weighted_exit():
    pol = OneShotPartialBePolicy(
        sl_slippage_buffer=0.0,
        one_shot_cfg=OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0),
    )
    broker = PaperBroker("SOLUSDT", pol, taker_fee_rate=0.0, precision_qty=2, min_order_qty=0.01)
    # Bar 0 primes last_bar
    broker.on_bar({"open_time": 1000, "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0})
    broker.place_market_order("SOLUSDT", "BUY", 10.0, stop_loss=98.0, take_profit=103.0)
    # Bar 1 fills at 100.0 (risk=2.0, 1.0R trigger = 102.0)
    broker.on_bar({"open_time": 2000, "open": 100.0, "high": 101.5, "low": 99.5, "close": 101.0})
    evs = broker.drain_events()
    assert len(evs) == 1 and evs[0].kind == "fill"

    # Bar 2 hits 102.2 (>= 102.0 = +1.0R) -> closes 7.0 @ 102.0, moves remaining 3.0 SL -> 100.30, TP -> 104.0
    broker.on_bar({"open_time": 3000, "open": 101.0, "high": 102.2, "low": 100.8, "close": 101.8})
    assert broker.drain_events() == []
    pos = broker.get_position("SOLUSDT")
    assert pos is not None and pos.qty == 3.0
    assert pos.stop_loss == pytest.approx(100.30)
    assert pos.take_profit == pytest.approx(104.00)

    # Bar 3 drops back to 100.2 (hits BE SL 100.30) -> combined exit reason="be", weighted price = (7*102 + 3*100.3)/10 = 101.49
    broker.on_bar({"open_time": 4000, "open": 101.5, "high": 101.5, "low": 100.2, "close": 100.2})
    evs = broker.drain_events()
    assert len(evs) == 1 and evs[0].kind == "exit"
    assert evs[0].reason == "be"
    assert evs[0].qty == pytest.approx(10.0)
    assert evs[0].price == pytest.approx(101.49)


def _setup_live_runner(tmp_path, client: _FakeBinanceClient, *, qty: float = 10.0,
                       entry: float = 60.0, sl: float = 59.0, tp: float = 61.5):
    pol = OneShotPartialBePolicy(
        sl_slippage_buffer=0.05,
        one_shot_cfg=OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0),
    )
    broker = BinanceMarginBroker(client, "SOLUSDT", bar_ms=900_000)
    ledger = ExecutionLedger("SOLUSDT", root=tmp_path)
    ex_cfg = ExecutorConfig(symbol="SOLUSDT", precision_qty=2, precision_price=2, min_order_qty=0.01, sl_slippage_buffer=0.05, taker_fee_rate=0.00075)
    intent = OrderIntent("SOLUSDT", "LONG", "limit", entry, sl, tp, 1.0, "dec_1", limit_price=entry)
    view = DecisionView("SOLUSDT", 1_798_100_000_000, "enter", "dec_1", "llm_strategy_run", "r", "m", None, intent)
    ref = "ex_sol_oneshot"
    ledger.record_submitted(ref, view, intent, qty, mode="live")
    ledger.record_filled(ref, ts=1_798_100_060_000, price=entry, qty=qty, order_id="ord_1")
    ledger.record_protected(ref, ts=1_798_100_061_000, ok=True, stop_loss=sl, take_profit=tp)
    client.net_qty = qty
    client.avg_entry = entry
    runner = ExecutionRunner(
        "SOLUSDT", decision_source=_StaticSource(), broker=broker, exit_policy=pol,
        ledger=ledger, mode="live", balance_usdt=1000.0, cap_usdt=None,
        executor_cfg=ex_cfg, quiet=True,
    )
    return runner, broker, ledger, pol, ex_cfg


def test_real_live_one_shot_happy_path_and_restart_idempotency(tmp_path):
    client = _FakeBinanceClient(ticker=60.5)  # +0.5R -> should NOT trigger yet
    runner, broker, ledger, pol, ex_cfg = _setup_live_runner(tmp_path, client)
    runner.on_bar({"open_time": 1_798_150_000_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert client.partial_calls == [] and client.oco_calls == []

    # 15s tick: price hits 61.05 (>= 61.0 = +1.0R) -> cancel old OCO, close 7.0 SOL, place new OCO on 3.0 SOL (SL 60.15, TP 62.0)
    client.ticker = 61.05
    runner.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert client.cancel_calls == 1
    assert len(client.partial_calls) == 1 and client.partial_calls[0]["qty"] == 7.0
    assert client.partial_calls[0]["side"] == "SELL"
    assert len(client.oco_calls) == 1
    assert client.oco_calls[0]["qty"] == pytest.approx(3.0)
    assert client.oco_calls[0]["stop_price"] == pytest.approx(60.15)
    assert client.oco_calls[0]["price"] == pytest.approx(62.00)  # max(61.5, 60 + 2*1) = 62.0
    assert client.net_qty == pytest.approx(3.0)

    # Next 15s tick at 61.50 -> must NEVER trigger a second time!
    client.ticker = 61.50
    runner.on_bar({"open_time": 1_798_150_030_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert len(client.partial_calls) == 1

    # Simulate process restart: brand new Broker + ExecutionRunner reading same ledger
    broker2 = BinanceMarginBroker(client, "SOLUSDT", bar_ms=900_000)
    runner2 = ExecutionRunner(
        "SOLUSDT", decision_source=_StaticSource(), broker=broker2, exit_policy=pol,
        ledger=ledger, mode="live", balance_usdt=1000.0, cap_usdt=None,
        executor_cfg=ex_cfg, quiet=True,
    )
    assert runner2._open["partial_done"] is True
    runner2.on_bar({"open_time": 1_798_150_045_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert len(client.partial_calls) == 1  # Still never triggered twice!

    # Now remaining 3.0 SOL closes at BE SL (60.15) -> broker emits combined exit with reason="be", qty=10.0!
    client.net_qty = 0.0
    client.trades.append({
        "id": 200, "time": 1_798_200_500_000, "price": "60.15", "qty": "3.0",
        "commission": "0.135", "commissionAsset": "USDT", "isBuyer": False,
    })
    runner2.on_bar({"open_time": 1_798_200_515_000, "open": 0, "high": 0, "low": 0, "close": 0})
    closed = ledger.closed_trades()
    assert len(closed) == 1
    assert closed[0]["closed"]["reason"] == "be"
    assert closed[0]["closed"]["qty"] == pytest.approx(10.0)


def test_real_live_one_shot_failure_guards_never_leave_naked_position(tmp_path):
    # Case 1: cancel fails -> abort cleanly, do NOT place partial market close
    c1 = _FakeBinanceClient(ticker=61.10)
    c1.cancel_should_fail = True
    r1, _, _, _, _ = _setup_live_runner(tmp_path / "c1", c1)
    r1.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert c1.partial_calls == [] and c1.oco_calls == []

    # Case 2: cancel race (old OCO filled right before cancel) -> position gone, do NOT place orphan partial close!
    c2 = _FakeBinanceClient(ticker=61.10)
    c2.cancel_triggers_full_close = True
    r2, _, _, _, _ = _setup_live_runner(tmp_path / "c2", c2)
    r2.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert c2.partial_calls == [] and c2.oco_calls == []

    # Case 3: partial market close rejected -> immediately re-protects full 10.0 SOL with new BE OCO (zero naked exposure!)
    c3 = _FakeBinanceClient(ticker=61.10)
    c3.partial_should_fail = True
    r3, _, led3, _, _ = _setup_live_runner(tmp_path / "c3", c3)
    r3.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert len(c3.oco_calls) == 1 and c3.oco_calls[0]["qty"] == pytest.approx(10.0)
    assert c3.oco_calls[0]["stop_price"] == pytest.approx(60.15)
    assert led3.open_state()["partial_exit"]["split_executed"] is False

    # Case 4: new BE OCO rejected (wicked below BE) -> falls back to restoring orig SL OCO!
    c4 = _FakeBinanceClient(ticker=61.10)
    c4.oco_should_fail_first = 1
    r4, _, _, _, _ = _setup_live_runner(tmp_path / "c4", c4)
    r4.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert len(c4.oco_calls) == 2
    assert c4.oco_calls[0]["stop_price"] == pytest.approx(60.15)
    assert c4.oco_calls[1]["stop_price"] == pytest.approx(59.0)  # orig SL fallback succeeded!
    assert c4.emergency_closes == 0

    # Case 5: BOTH new BE OCO and orig SL OCO fail -> emergency market close so position NEVER stays naked!
    c5 = _FakeBinanceClient(ticker=61.10)
    c5.oco_should_fail_first = 5
    r5, _, _, _, _ = _setup_live_runner(tmp_path / "c5", c5)
    r5.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert c5.emergency_closes == 1 and c5.net_qty == 0.0
