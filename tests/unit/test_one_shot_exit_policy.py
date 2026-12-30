"""Comprehensive unit tests for OneShotPartialBePolicy (15s fast heartbeat, Real Live + Paper Live)."""
from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
import pytest
import requests
from binance.error import ClientError, ServerError

from src.execution.binance_broker import AmbiguousOrderError, BinanceMarginBroker, make_client_order_id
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
from src.execution.live_loop import LiveLoop
from src.execution.paper_broker import PaperBroker
from src.infrastructure.binance.margin_client import BinanceMarginClient
from src.pipeline.data import load_system_config
from src.pipeline.execution_outcome_audit import build_actual_payload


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

    def __init__(self, *, ticker: float = 60.0, precisions=(2, 2, 0.0001), min_order_qty: float = 0.01):
        self.ticker = ticker
        self.net_qty = 0.0
        self.avg_entry = 0.0
        self.precisions = precisions
        self.min_order_qty = min_order_qty
        self.oco_calls = []
        self.partial_calls = []
        self.cancel_calls = 0
        self.emergency_closes = 0
        self.trades = []
        self.active_orders = []
        self.oco_should_fail_first = 0
        self.partial_should_fail = False
        self.cancel_should_fail = False
        self.cancel_triggers_full_close = False
        self.on_cancel_hook = None
        self.get_pos_hook = None
        self.order_lookup = {}
        self.limit_exc = None
        self.market_exc = None
        self.placed_orders = []
        self._last_order_response = None
        self._tid = 100
        self._oid = 5000

    def get_ticker_price(self, symbol: str) -> float:
        return self.ticker

    def get_symbol_position(self, symbol: str):
        if callable(self.get_pos_hook):
            res = self.get_pos_hook(self, symbol)
            if res is not None:
                return res
        if abs(self.net_qty) < 1e-9:
            return _FakePos(symbol, "SOL", "USDT", 0.0, 0.0, 0.0, 0.0)
        return _FakePos(
            symbol, "SOL", "USDT", self.net_qty,
            max(0.0, -self.net_qty), max(0.0, self.net_qty), 0.0,
        )

    def get_avg_entry_price(self, symbol: str, net_qty: float) -> float:
        return self.avg_entry

    def get_active_orders(self, symbol: str):
        return list(self.active_orders)

    def get_open_orders(self, symbol: str):
        return list(self.active_orders)

    def get_recent_trades(self, symbol: str, limit: int = 500):
        return list(self.trades)

    def get_my_trades(self, symbol: str, limit: int = 500):
        return list(self.trades)

    def _round_price(self, price: float, p_price: int, side: str) -> float:
        return BinanceMarginClient._round_price(float(price), int(p_price), str(side).upper())

    def _get_precisions(self, symbol: str):
        return self.precisions

    def _get_min_order_qty(self, symbol: str):
        return self.min_order_qty

    def query_margin_order_by_client_id(self, symbol: str, orig_client_order_id: str):
        return self.order_lookup.get(orig_client_order_id, ("unknown", None))

    def place_limit_order(self, symbol: str, side: str, qty: float, price: float, *,
                          client_order_id=None, raise_ambiguous=False):
        self.placed_orders.append({
            "type": "LIMIT", "symbol": symbol, "side": side, "qty": qty,
            "price": price, "client_order_id": client_order_id,
        })
        if self.limit_exc is not None:
            if raise_ambiguous:
                raise self.limit_exc
            return None
        self._oid += 1
        self._last_order_response = {"orderId": self._oid, "transactTime": 1_798_100_000_000}
        return self._oid

    def place_market_order(self, symbol: str, side: str, qty: float, *,
                           client_order_id=None, raise_ambiguous=False):
        self.placed_orders.append({
            "type": "MARKET", "symbol": symbol, "side": side, "qty": qty,
            "client_order_id": client_order_id,
        })
        if self.market_exc is not None:
            if raise_ambiguous:
                raise self.market_exc
            return None
        self._oid += 1
        self._last_order_response = {"orderId": self._oid, "transactTime": 1_798_100_000_000}
        return self._oid

    def place_oco_order(self, symbol: str, side: str, qty: float, price: float,
                        stop_price: float, stop_limit_price: float) -> bool:
        self.oco_calls.append({
            "symbol": symbol, "side": side, "qty": qty, "price": price,
            "stop_price": stop_price, "stop_limit_price": stop_limit_price,
        })
        if self.oco_should_fail_first > 0:
            self.oco_should_fail_first -= 1
            return False
        self.active_orders = [
            SimpleNamespace(side=str(side).upper(), status="NEW", orig_qty=float(qty)),
        ]
        return True

    def cancel_all_symbol_orders(self, symbol: str) -> bool:
        self.cancel_calls += 1
        if self.cancel_should_fail:
            return False
        self.active_orders = []
        if callable(self.on_cancel_hook):
            self.on_cancel_hook(self, symbol)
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
        self._oid += 1
        self._last_order_response = {"orderId": self._oid, "executedQty": str(qty)}
        self.trades.append({
            "id": self._tid,
            "orderId": self._oid,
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
        self.active_orders = []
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
                       entry: float = 60.0, sl: float = 59.0, tp: float = 61.5,
                       side: str = "LONG", seed_active_oco: bool = True):
    pol = OneShotPartialBePolicy(
        sl_slippage_buffer=0.05,
        one_shot_cfg=OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0),
    )
    broker = BinanceMarginBroker(client, "SOLUSDT", bar_ms=900_000)
    ledger = ExecutionLedger("SOLUSDT", root=tmp_path)
    ex_cfg = ExecutorConfig(
        symbol="SOLUSDT",
        precision_qty=client.precisions[0],
        precision_price=client.precisions[1],
        min_order_qty=client.min_order_qty,
        sl_slippage_buffer=0.05,
        taker_fee_rate=0.00075,
    )
    intent = OrderIntent("SOLUSDT", side, "limit", entry, sl, tp, 1.0, "dec_1", limit_price=entry)
    view = DecisionView("SOLUSDT", 1_798_100_000_000, "enter", "dec_1", "llm_strategy_run", "r", "m", None, intent)
    ref = "ex_sol_oneshot"
    ledger.record_submitted(ref, view, intent, qty, mode="live")
    ledger.record_filled(ref, ts=1_798_100_060_000, price=entry, qty=qty, order_id="ord_1")
    ledger.record_protected(ref, ts=1_798_100_061_000, ok=True, stop_loss=sl, take_profit=tp)
    client.net_qty = qty if side == "LONG" else -qty
    client.avg_entry = entry
    if seed_active_oco:
        exit_side = "SELL" if side == "LONG" else "BUY"
        client.active_orders = [SimpleNamespace(side=exit_side, status="NEW", orig_qty=float(qty))]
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
    r5, _, led5, _, _ = _setup_live_runner(tmp_path / "c5", c5)
    r5.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert c5.emergency_closes == 1 and c5.net_qty == 0.0
    assert (led5.open_state().get("protected") or {}).get("ok") is False


# ── P0-1: Step D get_position() exception must NEVER mark flat ───────────────
def test_p0_1_step_d_get_position_exception_retries_and_keeps_needs_protect(tmp_path, monkeypatch):
    monkeypatch.setattr("src.execution.execution_runner.time.sleep", lambda _s: None)
    client = _FakeBinanceClient(ticker=61.10)
    runner, broker, ledger, _, _ = _setup_live_runner(tmp_path, client)

    # Allow initial check + Step B check, then fail all 3 Step D attempts after partial close
    step_d_calls = {"n": 0}
    def hook(c, sym):
        if len(c.partial_calls) == 1 and step_d_calls["n"] < 3:
            step_d_calls["n"] += 1
            raise RuntimeError("binance 502 timeout")
        return None
    client.get_pos_hook = hook

    runner.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert step_d_calls["n"] == 3  # initial + 2 retries
    assert len(client.partial_calls) == 1
    assert runner._open["needs_protect"] is True
    assert runner._open["partial_done"] is True
    st = ledger.open_state()
    assert (st.get("protected") or {}).get("ok") is False
    assert st["partial_exit"]["split_executed"] is True
    assert st["partial_exit"]["remaining_qty"] == pytest.approx(3.0)  # conservative, NOT 0.0!
    assert len(client.oco_calls) == 0

    # Next 15s tick: get_position recovers -> _protect_open() places BE OCO on remaining 3.0 without re-splitting!
    runner.on_bar({"open_time": 1_798_150_030_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert len(client.partial_calls) == 1  # never re-split
    assert len(client.oco_calls) == 1
    assert client.oco_calls[0]["qty"] == pytest.approx(3.0)
    assert client.oco_calls[0]["stop_price"] == pytest.approx(60.15)
    assert client.oco_calls[0]["price"] == pytest.approx(62.00)
    assert runner._open["needs_protect"] is False
    assert (ledger.open_state().get("protected") or {}).get("ok") is True


# ── P0-2: Step B exception leaves needs_protect=True; reconcile checks active orders ──
def test_p0_2_step_b_exception_restores_oco_even_below_1r_and_reconcile_checks_active_orders(tmp_path):
    # Part A: Step B get_position() raises after cancel -> needs_protect=True, next tick below +1R restores OCO!
    client = _FakeBinanceClient(ticker=61.10)
    runner, _, ledger, _, _ = _setup_live_runner(tmp_path / "a", client)
    fail_once = {"flag": True}
    def hook(c, sym):
        if c.cancel_calls >= 1 and fail_once["flag"]:
            fail_once["flag"] = False
            raise RuntimeError("transient read error after cancel")
        return None
    client.get_pos_hook = hook

    runner.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert client.cancel_calls == 1
    assert client.partial_calls == []
    assert runner._open["needs_protect"] is True
    assert (ledger.open_state().get("protected") or {}).get("ok") is False

    # Price drops back below +1.0R -> next tick MUST still restore OCO via _protect_open()!
    client.ticker = 60.20
    runner.on_bar({"open_time": 1_798_150_030_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert len(client.oco_calls) == 1
    assert client.oco_calls[0]["qty"] == pytest.approx(10.0)
    assert runner._open["needs_protect"] is False
    assert (ledger.open_state().get("protected") or {}).get("ok") is True

    # Part B: reconcile() when status=="open" & ledger protected.ok==True BUT exchange has NO active exit orders!
    client2 = _FakeBinanceClient(ticker=60.50)
    runner2, _, ledger2, _, _ = _setup_live_runner(tmp_path / "b", client2, seed_active_oco=False)
    assert (ledger2.open_state().get("protected") or {}).get("ok") is True
    assert runner2._open["needs_protect"] is True
    runner2.on_bar({"open_time": 1_798_150_045_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert len(client2.oco_calls) == 1
    assert runner2._open["needs_protect"] is False


# ── P0-3: AmbiguousOrderError re-hydrates resting NEW LIMIT & blocks when unknown ──
def test_p0_3_ambiguous_order_rehydrates_resting_limit_and_blocks_unknown(tmp_path):
    # Case A: Ambiguous timeout, exchange actually accepted resting LIMIT order -> re-hydrated into _pending!
    c1 = _FakeBinanceClient(ticker=60.0)
    c1.limit_exc = requests.exceptions.ReadTimeout("timed out")
    broker1 = BinanceMarginBroker(c1, "SOLUSDT", bar_ms=900_000)
    ledger1 = ExecutionLedger("SOLUSDT", root=tmp_path / "a")
    ex_cfg = ExecutorConfig("SOLUSDT", precision_qty=2, precision_price=2, min_order_qty=0.01, sl_slippage_buffer=0.05, taker_fee_rate=0.00075)
    intent1 = OrderIntent("SOLUSDT", "LONG", "limit", 59.5, 58.5, 61.5, 1.0, "dec_amb_1",
                          limit_price=59.5, pending_timeout_min=15)
    view1 = DecisionView("SOLUSDT", 1_798_100_000_000, "enter", "dec_amb_1", "llm_strategy_run", "r", "m", None, intent1)
    src1 = _StaticSource(view1)
    runner1 = ExecutionRunner("SOLUSDT", decision_source=src1, broker=broker1, exit_policy=FixedSlTpPolicy(),
                              ledger=ledger1, mode="live", balance_usdt=1000.0, cap_usdt=None,
                              executor_cfg=ex_cfg, quiet=True)
    # First tick: resolve returns unknown -> stays unresolved in ledger
    runner1.on_bar({"open_time": 1_798_100_100_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert runner1._pending is None
    assert ledger1.open_state() is not None
    ref1 = ledger1.open_state()["execution_ref"]
    coid1 = make_client_order_id(ref1)

    # Second tick with a NEWER decision while status is STILL "unknown": MUST fail closed (no 2nd order!)
    c1.limit_exc = None
    intent2 = OrderIntent("SOLUSDT", "LONG", "limit", 59.6, 58.6, 61.6, 1.0, "dec_amb_2",
                          limit_price=59.6, pending_timeout_min=15)
    src1.view = DecisionView("SOLUSDT", 1_798_100_200_000, "enter", "dec_amb_2", "llm_strategy_run", "r", "m", None, intent2)
    runner1.on_bar({"open_time": 1_798_100_200_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert len(c1.placed_orders) == 1  # strictly blocked!

    # Third tick: exchange lookup now finds the resting NEW LIMIT order -> re-hydrated into runner._pending & broker._pending!
    c1.order_lookup[coid1] = (
        "found",
        {"orderId": 888999, "status": "NEW", "executedQty": "0", "origQty": "10.0",
         "price": "59.5", "side": "BUY", "type": "LIMIT", "time": 1_798_100_050_000},
    )
    src1.view = DecisionView("SOLUSDT", 1_798_100_250_000, "hold", "dec_hold", "llm_strategy_run")
    runner1.on_bar({"open_time": 1_798_100_250_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert runner1._pending is not None
    assert runner1._pending["order_id"] == "888999"
    assert broker1._pending is not None and broker1._pending["order_id"] == "888999"

    # Timeout expiry now cancels the re-hydrated resting LIMIT cleanly!
    expires_ts = runner1._pending["expires_ts"]
    assert expires_ts is not None
    runner1.on_bar({"open_time": expires_ts + 1000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert runner1._pending is None
    assert broker1._pending is None
    assert c1.cancel_calls == 1
    assert ledger1.open_state() is None


# ── P1-1: Unrounded new_tp / new_sl rounded inside mark_partial_exit & track_existing ──
def test_p1_1_unrounded_levels_rounded_in_mark_partial_exit_and_track_existing(tmp_path):
    client = _FakeBinanceClient(ticker=61.10, precisions=(2, 2, 0.0001))
    # entry=60.004, sl=59.000 -> risk=1.004 -> 2R runner TP = 62.012 -> SELL floor rounds to 62.01!
    runner, broker, ledger, pol, ex_cfg = _setup_live_runner(
        tmp_path, client, qty=10.0, entry=60.004, sl=59.000, tp=61.500,
    )
    runner.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert broker._tracked["tp"] == pytest.approx(62.01)  # rounded, NOT 62.012!
    assert broker._tracked["sl"] == pytest.approx(60.15)  # 60.004 + 0.15*1.004 = 60.1546 -> 60.15!

    # Simulate restart -> track_existing() must ALSO round tp/sl and preserve entry_order_id!
    broker2 = BinanceMarginBroker(client, "SOLUSDT", bar_ms=900_000)
    runner2 = ExecutionRunner(
        "SOLUSDT", decision_source=_StaticSource(), broker=broker2, exit_policy=pol,
        ledger=ledger, mode="live", balance_usdt=1000.0, cap_usdt=None,
        executor_cfg=ex_cfg, quiet=True,
    )
    assert broker2._tracked["tp"] == pytest.approx(62.01)
    assert broker2._tracked["sl"] == pytest.approx(60.15)
    assert broker2._tracked["entry_order_id"] == "ord_1"

    # Runner TP fills cleanly at 62.01 -> MUST classify as "tp" (NOT "manual"!)
    client.net_qty = 0.0
    client.trades.append({
        "id": 300, "orderId": 9999, "time": 1_798_205_000_000,
        "price": "62.01", "qty": "3.0", "commission": "0.14",
        "commissionAsset": "USDT", "isBuyer": False,
    })
    runner2.on_bar({"open_time": 1_798_205_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    closed = ledger.closed_trades()
    assert len(closed) == 1
    assert closed[0]["closed"]["reason"] == "tp"


# ── P1-2: Restart missing_position -> recover_exit_event after partial_exit + base-fee dust ──
def test_p1_2_reconcile_missing_position_recovers_partial_be_and_dust(tmp_path):
    # Part A: Position closed at BE while loop was down after partial_exit -> classifies as "be"
    c1 = _FakeBinanceClient(ticker=61.10, precisions=(2, 2, 0.0001))
    r1, _, led1, pol, ex_cfg = _setup_live_runner(tmp_path / "a", c1)
    r1.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    # Loop goes down; remaining 3.0 closes at BE SL (60.15) just 0.5s after partial TP!
    c1.net_qty = 0.0
    c1.trades.append({
        "id": 205, "orderId": 8888, "time": 1_798_200_000_500,
        "price": "60.15", "qty": "3.0", "commission": "0.135",
        "commissionAsset": "USDT", "isBuyer": False,
    })
    # Restart: reconcile() hits missing_position and calls recover_exit_event()
    b_restart = BinanceMarginBroker(c1, "SOLUSDT", bar_ms=900_000)
    r_restart = ExecutionRunner(
        "SOLUSDT", decision_source=_StaticSource(), broker=b_restart, exit_policy=pol,
        ledger=led1, mode="live", balance_usdt=1000.0, cap_usdt=None,
        executor_cfg=ex_cfg, quiet=True,
    )
    assert r_restart.status()["blocked"] == ""
    closed = led1.closed_trades()
    assert len(closed) == 1
    assert closed[0]["closed"]["reason"] == "be"
    assert closed[0]["closed"]["qty"] == pytest.approx(10.0)

    # Part B: Small base-fee dust (0.0049 closed out of 0.0050 with prec=4, lot_step=0.0001)
    c2 = _FakeBinanceClient(ticker=50000.0, precisions=(4, 2, 0.0001), min_order_qty=0.0001)
    c2.trades = [
        {"id": 10, "orderId": 100, "time": 1_798_100_060_000, "price": "50000.0", "qty": "0.0050",
         "commission": "0.000005", "commissionAsset": "BTC", "isBuyer": True},
        {"id": 11, "orderId": 101, "time": 1_798_105_000_000, "price": "51000.0", "qty": "0.0049",
         "commission": "0.18", "commissionAsset": "USDT", "isBuyer": False},
    ]
    b2 = BinanceMarginBroker(c2, "BTCUSDT", bar_ms=900_000)
    pos = Position("BTCUSDT", "LONG", 0.0050, 50000.0, 49000.0, 51000.0)
    ev = b2.recover_exit_event(pos, 1_798_100_060_000)
    assert ev is not None
    assert ev.reason == "tp"
    assert ev.qty == pytest.approx(0.0049)


# ── P1-3: SHORT cancel-race partial fill re-evaluates partial_qty (never flips to LONG!) ──
def test_p1_3_short_cancel_race_partial_fill_never_flips_to_long(tmp_path):
    # SHORT 10.0 @ 60.0, SL=61.0, TP=58.5 (risk=1.0, +1.0R trigger=59.0)
    c1 = _FakeBinanceClient(ticker=58.95)
    # During Step A cancel, old OCO partially fills 6.0 BUY, leaving SHORT -4.0!
    def cancel_race(c, sym):
        c.net_qty = -4.0
    c1.on_cancel_hook = cancel_race
    r1, _, led1, _, _ = _setup_live_runner(
        tmp_path / "a", c1, qty=10.0, entry=60.0, sl=61.0, tp=58.5, side="SHORT",
    )
    r1.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert len(c1.partial_calls) == 1
    assert c1.partial_calls[0]["side"] == "BUY"
    assert c1.partial_calls[0]["qty"] == pytest.approx(2.8)  # 70% of 4.0, NOT 7.0!
    assert c1.net_qty == pytest.approx(-1.2)  # STILL SHORT! Never flipped to LONG!
    assert len(c1.oco_calls) == 1
    assert c1.oco_calls[0]["side"] == "BUY"
    assert c1.oco_calls[0]["qty"] == pytest.approx(1.2)

    # Also test side-mismatch abort in Step B (leaves needs_protect=True, NO partial close!)
    c2 = _FakeBinanceClient(ticker=58.95)
    def flip_hook(c, sym):
        c.net_qty = 2.0  # unexpected LONG
    c2.on_cancel_hook = flip_hook
    r2, _, _, _, _ = _setup_live_runner(
        tmp_path / "b", c2, qty=10.0, entry=60.0, sl=61.0, tp=58.5, side="SHORT",
    )
    r2.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert c2.partial_calls == []
    assert r2._open["needs_protect"] is False
    assert r2._blocked_reason == "side_mismatch"
    # Subsequent tick must NOT emergency-close the opposite-side position
    r2.on_bar({"open_time": 1_798_150_030_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert c2.oco_calls == [] and c2.emergency_closes == 0


# ── P1-4: Decimal precision (0.030 * 0.70 -> exact 0.021 + 0.009) ────────────
def test_p1_4_decimal_precision_never_drops_lot_step():
    pol = OneShotPartialBePolicy(
        sl_slippage_buffer=0.0,
        one_shot_cfg=OneShotExitConfig(
            enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15,
            min_runner_tp_r=2.0, min_notional_usdt=10.0,
        ),
    )
    pos = Position("ETHUSDT", "LONG", 0.030, 3000.0, 2900.0, 3150.0)
    plan = pol.evaluate_one_shot(
        pos, 3100.0, orig_entry=3000.0, orig_sl=2900.0, orig_tp=3150.0,
        precision_qty=3, min_order_qty=0.005,
    )
    assert plan is not None
    assert plan.can_split is True
    assert plan.partial_qty == 0.021
    assert plan.remaining_qty == 0.009


# ── Full SHORT Real-Live one-shot path (BE stop AND 2.0R runner TP) ──────────
def test_real_live_short_one_shot_be_and_runner_tp_and_fallback_orig_sl_label(tmp_path):
    # Path 1: SHORT -> partial BUY 7.0 -> runner hits BE SL (59.85) -> reason="be"
    c1 = _FakeBinanceClient(ticker=58.95)
    r1, _, led1, _, _ = _setup_live_runner(
        tmp_path / "be", c1, qty=10.0, entry=60.0, sl=61.0, tp=58.5, side="SHORT",
    )
    r1.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert len(c1.partial_calls) == 1 and c1.partial_calls[0]["side"] == "BUY" and c1.partial_calls[0]["qty"] == 7.0
    assert c1.net_qty == pytest.approx(-3.0)
    assert len(c1.oco_calls) == 1
    assert c1.oco_calls[0]["side"] == "BUY"
    assert c1.oco_calls[0]["qty"] == pytest.approx(3.0)
    assert c1.oco_calls[0]["stop_price"] == pytest.approx(59.85)  # 60 - 0.15*1
    assert c1.oco_calls[0]["price"] == pytest.approx(58.00)  # 60 - 2.0*1

    c1.net_qty = 0.0
    c1.trades.append({
        "id": 210, "orderId": 7777, "time": 1_798_200_000_400,  # within 2s of partial TP -> orderId exclusion!
        "price": "59.85", "qty": "3.0", "commission": "0.13",
        "commissionAsset": "USDT", "isBuyer": True,
    })
    r1.on_bar({"open_time": 1_798_200_515_000, "open": 0, "high": 0, "low": 0, "close": 0})
    closed1 = led1.closed_trades()
    assert len(closed1) == 1 and closed1[0]["closed"]["reason"] == "be"

    # Path 2: SHORT -> partial BUY 7.0 -> runner hits 2.0R TP (58.00) -> reason="tp"
    c2 = _FakeBinanceClient(ticker=58.95)
    r2, _, led2, _, _ = _setup_live_runner(
        tmp_path / "tp", c2, qty=10.0, entry=60.0, sl=61.0, tp=58.5, side="SHORT",
    )
    r2.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    c2.net_qty = 0.0
    c2.trades.append({
        "id": 220, "orderId": 7778, "time": 1_798_201_000_000,
        "price": "58.00", "qty": "3.0", "commission": "0.13",
        "commissionAsset": "USDT", "isBuyer": True,
    })
    r2.on_bar({"open_time": 1_798_201_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    closed2 = led2.closed_trades()
    assert len(closed2) == 1 and closed2[0]["closed"]["reason"] == "tp"

    # Path 3 (P2-1): Step E fell back to losing orig_sl (61.0) -> subsequent SL exit MUST be "sl", NOT "be"!
    c3 = _FakeBinanceClient(ticker=58.95)
    c3.oco_should_fail_first = 1  # BE OCO fails -> fallback to orig_sl=61.0
    r3, _, led3, _, _ = _setup_live_runner(
        tmp_path / "orig_sl", c3, qty=10.0, entry=60.0, sl=61.0, tp=58.5, side="SHORT",
    )
    r3.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    assert c3.oco_calls[1]["stop_price"] == pytest.approx(61.0)
    c3.net_qty = 0.0
    c3.trades.append({
        "id": 230, "orderId": 7779, "time": 1_798_202_000_000,
        "price": "61.05", "qty": "3.0", "commission": "0.13",
        "commissionAsset": "USDT", "isBuyer": True,
    })
    r3.on_bar({"open_time": 1_798_202_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    closed3 = led3.closed_trades()
    assert len(closed3) == 1 and closed3[0]["closed"]["reason"] == "sl"


# ── PaperBroker SHORT one-shot + non-zero taker_fee_rate + same-bar partial+TP hit ──
def test_paper_broker_short_one_shot_fees_and_same_bar_partial_plus_tp():
    pol = OneShotPartialBePolicy(
        sl_slippage_buffer=0.0,
        one_shot_cfg=OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0),
    )
    # Part A: SHORT partial + BE with non-zero taker_fee_rate=0.001
    b1 = PaperBroker("SOLUSDT", pol, taker_fee_rate=0.001, precision_qty=2, min_order_qty=0.01)
    b1.on_bar({"open_time": 1000, "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0})
    b1.place_market_order("SOLUSDT", "SELL", 10.0, stop_loss=102.0, take_profit=97.0)
    b1.on_bar({"open_time": 2000, "open": 100.0, "high": 101.0, "low": 98.5, "close": 99.0})
    b1.drain_events()
    # Bar 2 hits 97.8 (<= 98.0 = +1.0R) -> closes 7.0 @ 98.0, moves remaining 3.0 SL -> 99.70, TP -> 96.0
    b1.on_bar({"open_time": 3000, "open": 99.0, "high": 99.5, "low": 97.8, "close": 98.2})
    assert b1.drain_events() == []
    pos = b1.get_position("SOLUSDT")
    assert pos is not None and pos.side == "SHORT" and pos.qty == 3.0
    assert pos.stop_loss == pytest.approx(99.70) and pos.take_profit == pytest.approx(96.00)
    # Bar 3 bounces to 99.9 -> hits SHORT BE SL 99.70
    b1.on_bar({"open_time": 4000, "open": 98.5, "high": 99.9, "low": 98.5, "close": 99.8})
    evs1 = b1.drain_events()
    assert len(evs1) == 1 and evs1[0].kind == "exit" and evs1[0].reason == "be"
    expected_px = (7.0 * 98.0 + 3.0 * 99.70) / 10.0
    expected_fee = 0.001 * ((100.0 + 98.0) * 7.0 + (100.0 + 99.70) * 3.0)
    assert evs1[0].price == pytest.approx(expected_px)
    assert evs1[0].fee == pytest.approx(expected_fee)
    assert evs1[0].qty == pytest.approx(10.0)

    # Part B: Same-bar partial (+1.0R = 98.0) AND runner TP (+2.0R = 96.0) hit on one candle!
    b2 = PaperBroker("SOLUSDT", pol, taker_fee_rate=0.001, precision_qty=2, min_order_qty=0.01)
    b2.on_bar({"open_time": 1000, "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0})
    b2.place_market_order("SOLUSDT", "SELL", 10.0, stop_loss=102.0, take_profit=97.0)
    b2.on_bar({"open_time": 2000, "open": 100.0, "high": 100.5, "low": 95.5, "close": 96.0})
    evs2 = b2.drain_events()
    assert [e.kind for e in evs2] == ["fill", "exit"]
    assert evs2[1].reason == "tp"
    assert evs2[1].qty == pytest.approx(10.0)
    assert evs2[1].price == pytest.approx((7.0 * 98.0 + 3.0 * 96.0) / 10.0)
    assert evs2[1].fee == pytest.approx(0.001 * ((100.0 + 98.0) * 7.0 + (100.0 + 96.0) * 3.0))


# ── Direct tests of real BinanceMarginClient methods ─────────────────────────
def test_binance_margin_client_partial_close_query_and_raise_ambiguous():
    mc = BinanceMarginClient.__new__(BinanceMarginClient)
    mc._precisions_cache = {"BTCUSDT": (4, 2, 0.0001)}
    mc._last_order_response = None
    mc._get_min_order_qty = lambda _sym: 0.001

    calls = []
    class _SpotStub:
        def __init__(self):
            self.mode = "ok"
        def new_margin_order(self, **kwargs):
            calls.append(kwargs)
            if self.mode == "client_err":
                raise ClientError(400, -2010, "Insufficient balance", {})
            if self.mode == "server_err":
                raise ServerError(502, "Bad Gateway")
            if self.mode == "net_err":
                raise requests.exceptions.ReadTimeout("timeout")
            return {"orderId": 4242, "executedQty": str(kwargs["quantity"])}
        def margin_order(self, **kwargs):
            if self.mode == "not_found":
                raise ClientError(400, -2013, "Order does not exist.", {})
            if self.mode == "other_err":
                raise RuntimeError("boom")
            return {"orderId": 777, "status": "NEW", "origClientOrderId": kwargs.get("origClientOrderId")}

    stub = _SpotStub()
    mc.client = stub

    # 1) execute_partial_market_close: floors qty (0.01239 -> 0.0123), AUTO_REPAY, stores _last_order_response
    filled = mc.execute_partial_market_close("BTCUSDT", "SELL", 0.01239, client_order_id="bs_ptp_1")
    assert filled == pytest.approx(0.0123)
    assert calls[-1]["quantity"] == 0.0123
    assert calls[-1]["sideEffectType"] == "AUTO_REPAY"
    assert calls[-1]["newClientOrderId"] == "bs_ptp_1"
    assert mc._last_order_response["orderId"] == 4242

    # Below min_order_qty -> returns None without hitting exchange
    n_before = len(calls)
    assert mc.execute_partial_market_close("BTCUSDT", "SELL", 0.0005) is None
    assert len(calls) == n_before

    # ClientError / ServerError -> returns None cleanly
    stub.mode = "client_err"
    assert mc.execute_partial_market_close("BTCUSDT", "SELL", 0.01) is None
    stub.mode = "server_err"
    assert mc.execute_partial_market_close("BTCUSDT", "SELL", 0.01) is None

    # 2) query_margin_order_by_client_id: found / not_found (-2013) / unknown
    stub.mode = "ok"
    st_f, ord_f = mc.query_margin_order_by_client_id("BTCUSDT", "bs_coid_1")
    assert st_f == "found" and ord_f["orderId"] == 777
    stub.mode = "not_found"
    assert mc.query_margin_order_by_client_id("BTCUSDT", "bs_coid_1") == ("not_found", None)
    stub.mode = "other_err"
    assert mc.query_margin_order_by_client_id("BTCUSDT", "bs_coid_1") == ("unknown", None)

    # 3) place_market_order(..., raise_ambiguous=True)
    stub.mode = "server_err"
    with pytest.raises(ServerError):
        mc.place_market_order("BTCUSDT", "BUY", 0.01, client_order_id="bs_m1", raise_ambiguous=True)
    assert mc.place_market_order("BTCUSDT", "BUY", 0.01, client_order_id="bs_m1", raise_ambiguous=False) is None
    stub.mode = "net_err"
    with pytest.raises(requests.exceptions.ReadTimeout):
        mc.place_market_order("BTCUSDT", "BUY", 0.01, client_order_id="bs_m2", raise_ambiguous=True)
    stub.mode = "client_err"
    assert mc.place_market_order("BTCUSDT", "BUY", 0.01, client_order_id="bs_m3", raise_ambiguous=True) is None


# ── End-to-end execution_outcome_audit.build_actual_payload on 70% partial + 30% BE ──
def test_execution_outcome_audit_build_actual_payload_partial_plus_be(tmp_path):
    client = _FakeBinanceClient(ticker=61.00)
    runner, _, ledger, _, _ = _setup_live_runner(tmp_path, client, qty=10.0, entry=60.0, sl=59.0, tp=61.5)
    # Trigger 70% partial close @ 61.00 (+1.0R) and BE SL @ 60.15 (+0.15R)
    runner.on_bar({"open_time": 1_798_150_015_000, "open": 0, "high": 0, "low": 0, "close": 0})
    # Remaining 3.0 closes @ 60.15
    client.net_qty = 0.0
    client.trades.append({
        "id": 301, "orderId": 9001, "time": 1_798_200_500_000,
        "price": "60.15", "qty": "3.0", "commission": "0.135338",
        "commissionAsset": "USDT", "isBuyer": False,
    })
    runner.on_bar({"open_time": 1_798_200_515_000, "open": 0, "high": 0, "low": 0, "close": 0})
    closed = ledger.closed_trades()
    assert len(closed) == 1
    payload = build_actual_payload(
        "SOLUSDT",
        closed[0],
        {"sl_slippage_buffer": 0.05, "taker_fee_rate": 0.00075},
        "audit_hash_test",
    )
    assert payload["resolved"] is True
    out = payload["outcome"]
    assert out["exit_reason"] == "be"
    assert out["qty"] == pytest.approx(10.0)
    # Weighted exit = (7*61.0 + 3*60.15)/10 = 60.745 -> gross = +0.745/SOL (> 0!)
    assert out["exit"] == pytest.approx(60.745)
    assert out["gross"] == pytest.approx(0.745)
    assert out["pnl_r"] > 0.5  # strong positive R despite BE stop!


# ── P2-2 & P2-3: LiveLoop _open_risk + position.orig_sl + DecisionView.rationale ──
def test_p2_2_live_loop_open_risk_and_orig_sl_after_partial_exit_and_decision_rationale(tmp_path, monkeypatch):
    # DecisionView rationale optional default and explicit value
    dv_default = DecisionView("SOLUSDT", 1000, "hold", "d1", "strategy_decision")
    assert dv_default.rationale == ""
    dv_rat = DecisionView("SOLUSDT", 1000, "hold", "d2", "llm_strategy_run", rationale="RSI overbought")
    assert dv_rat.rationale == "RSI overbought"

    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    client = _FakeBinanceClient(ticker=61.10)
    broker = BinanceMarginBroker(client, "SOLUSDT", bar_ms=900_000)
    ledger = ExecutionLedger("SOLUSDT", root=tmp_path)
    intent = OrderIntent("SOLUSDT", "LONG", "limit", 60.0, 59.0, 61.5, 1.0, "dec_ll", limit_price=60.0)
    view = DecisionView("SOLUSDT", 1_798_100_000_000, "enter", "dec_ll", "llm_strategy_run", "r", "m", None, intent)
    ref = "ex_sol_ll"
    ledger.record_submitted(ref, view, intent, 10.0, mode="live")
    ledger.record_filled(ref, ts=1_798_100_060_000, price=60.0, qty=10.0, order_id="ord_ll")
    ledger.record_protected(ref, ts=1_798_100_061_000, ok=True, stop_loss=59.0, take_profit=61.5)
    client.net_qty = 10.0
    client.avg_entry = 60.0
    client.active_orders = [SimpleNamespace(side="SELL", status="NEW", orig_qty=10.0)]

    loop = LiveLoop(
        "SOLUSDT", cfg=cfg, broker=broker, decision_source=_StaticSource(),
        cycle_fn=lambda *a: {}, min_decision_ts=1_798_900_000_000, ledger_root=tmp_path,
    )
    # Trigger one-shot partial TP (70% closed, remaining 3.0, new_sl=60.15 > entry=60.0)
    loop.tick(1_798_150_015_000)
    snap = loop.status()
    assert snap["open_risk_usdt"] == pytest.approx(0.0)  # BE SL above entry -> 0 downside risk!
    assert snap["notional_usdt"] == pytest.approx(180.0)  # 3.0 * 60.0
    assert snap["position"] is not None
    assert snap["position"]["orig_sl"] == pytest.approx(59.0)
    assert snap["position"]["stop_loss"] == pytest.approx(60.15)
