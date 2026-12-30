"""Tests for Wave 1–4 modernization:
- bar_simulator One-Shot ExitPolicy simulation
- BinanceMarginBroker P2-A pending MARKET exchange-inactive cleanup
- LiveLoop P2-B non-blocking async_cycle decoupling
- Rich execution_outcome_audit fields (partial_exit, fill_wait_bars, order_type)
- llm_outcome_audit stage (live_loop + Tools Single Run)
- Dashboard /api/data, /api/audits, /api/audits/run, /api/performance upgrades
"""
from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient

from src.dashboard.server import app
from src.execution.audit_params import cost_model
from src.execution.bar_simulator import simulate_selected
from src.execution.binance_broker import BinanceMarginBroker
from src.execution.decision_sources import DecisionView
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import FixedSlTpPolicy, OneShotExitConfig, OneShotPartialBePolicy
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.execution.live_loop import LiveLoop
from src.execution.paper_broker import PaperBroker
from src.pipeline.data import load_system_config
from src.pipeline.execution_outcome_audit import build_actual_payload
from src.pipeline.llm_strategy import runner as llm_runner
from src.stages.llm_outcome_audit import audit_symbol as audit_llm_symbol
from src.store.paths import klines_path


def test_bar_simulator_one_shot_partial_be_and_runner_tp():
    os_cfg = OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0)
    cost = {"taker_fee_rate": 0.00075, "sl_slippage_buffer": 0.0}
    sel = {
        "side": "long",
        "order_intent": {
            "order_type": "limit", "entry": 100.0, "limit_price": 100.0,
            "stop_loss": 98.0, "take_profit": 103.0, "pending_timeout_min": 240,
        },
    }
    t0 = 1_798_000_000_000
    M = 900_000
    # Bar 1: fills limit @ 100; Bar 2: hits +1.0R (102.0) -> 70% TP @ 102, SL->100.3, TP->max(103,104)=104;
    # Bar 3: pulls back to 100.2 -> hits BE SL @ 100.3!
    bars_be = [
        {"open_time": t0, "open": 101.0, "high": 101.2, "low": 100.5, "close": 101.0},
        {"open_time": t0 + M, "open": 100.5, "high": 100.8, "low": 99.8, "close": 100.4},
        {"open_time": t0 + 2 * M, "open": 100.4, "high": 102.3, "low": 100.2, "close": 101.8},
        {"open_time": t0 + 3 * M, "open": 101.5, "high": 101.6, "low": 100.1, "close": 100.4},
    ]
    res = simulate_selected("SOLUSDT", t0, sel, bars_be, cost, one_shot_cfg=os_cfg)
    assert res["status"] == "resolved"
    o = res["outcome"]
    assert o["exit_reason"] == "be"
    assert o["partial_done"] is True
    assert o["partial_exit"]["price"] == 102.0
    assert o["partial_exit"]["new_sl"] == 100.3
    assert o["partial_exit"]["new_tp"] == 104.0
    # Blended exit = 0.7 * 102.0 + 0.3 * 100.3 = 101.49 -> positive net R (~+0.67R)!
    assert abs(o["exit"] - 101.49) < 1e-6
    assert o["pnl_r"] > 0.60


def test_p2_a_pending_market_inactive_on_exchange_clears_ledger(tmp_path):
    """If a submitted MARKET order stays net==0 for 2 polls and Binance reports EXPIRED, clear pending."""
    class FakeClient:
        def __init__(self):
            self.order_calls = 0

        def get_margin_account(self):
            return {"userAssets": [{"asset": "BTC", "free": "0", "locked": "0", "borrowed": "0", "interest": "0"}]}

        def get_symbol_position(self, symbol):
            return SimpleNamespace(net_qty=0.0, free=0.0, locked=0.0, borrowed=0.0, interest=0.0)

        def get_symbol_open_orders(self, symbol):
            return []

        def get_margin_order(self, symbol, order_id=None, orig_client_order_id=None):
            self.order_calls += 1
            return {"orderId": order_id, "status": "EXPIRED", "executedQty": "0", "updateTime": 1_798_000_050_000}

        def place_market_order(self, symbol, side, qty, new_client_order_id=None):
            return 99123

        def get_ticker_price(self, symbol):
            return 100.0

        def get_symbol_info(self, symbol):
            return {"filters": []}

    fc = FakeClient()
    broker = BinanceMarginBroker(fc, "BTCUSDT", execution_symbol="BTCUSDT", bar_ms=900_000)
    ledger = ExecutionLedger("BTCUSDT", root=tmp_path)

    class OneShotSource:
        def __init__(self):
            self.sent = False

        def latest(self, symbol, as_of=None):
            if self.sent:
                return None
            self.sent = True
            return DecisionView(
                symbol="BTCUSDT", ts=1_798_000_000_000, action="enter",
                decision_ref="dec_mkt_exp", source_stage="llm_strategy_run",
                release="llm_strategy_v1", strategy="gemini",
                intent=OrderIntent(
                    symbol="BTCUSDT", side="LONG", order_type="market",
                    entry_ref=100.0, stop_loss=98.0, take_profit=104.0,
                    risk_pct=1.0, decision_ref="dec_mkt_exp",
                ),
            )

    runner = ExecutionRunner(
        "BTCUSDT", decision_source=OneShotSource(), broker=broker,
        exit_policy=FixedSlTpPolicy(), ledger=ledger, mode="live",
        cap_usdt=1000.0, risk_pct_override=1.0,
    )
    bar = {"open_time": 1_798_000_010_000, "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0}
    runner.on_bar(bar)  # submits MARKET + immediate poll (zero_net_polls == 1)
    assert runner._pending is not None
    runner.on_bar(bar)  # 2nd zero-net poll -> queries get_margin_order -> EXPIRED -> cancels pending!
    assert fc.order_calls == 1
    assert runner._pending is None
    assert ledger.open_state() is None
    st = ledger.states()[-1]
    assert st["cancelled"]["reason"] == "exchange_market_expired"


def test_p2_b_live_loop_async_cycle_does_not_block_tick(tmp_path):
    """When async_cycle=True, a slow cycle_fn runs in a background thread and never stalls tick()."""
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    gate = threading.Event()
    started = threading.Event()

    def slow_cycle(sym, c, ts):
        started.set()
        gate.wait(timeout=3.0)
        return {"ts": ts}

    class DummySource:
        def latest(self, sym, as_of=None):
            return None

    class DummyBroker:
        bar_ms = 900_000
        def on_bar(self, bar): pass
        def drain_events(self): return []
        def get_position(self, sym): return None
        def get_account_equity_usdt(self): return 1000.0

    t0 = 1_798_124_400_000
    loop = LiveLoop(
        "BTCUSDT", cfg=cfg, broker=DummyBroker(), cycle_fn=slow_cycle,
        decision_source=DummySource(), min_decision_ts=t0 - 3_600_000,
        mode="live", ledger_root=tmp_path, async_cycle=True,
    )
    ts_start = time.monotonic()
    loop.tick(now_ms=t0 + 5_000)
    elapsed = time.monotonic() - ts_start
    assert elapsed < 0.5, f"tick blocked on slow cycle_fn ({elapsed:.2f}s)"
    assert started.wait(timeout=1.0)
    gate.set()
    loop._cycle_thread.join(timeout=2.0)
    loop.tick(now_ms=t0 + 20_000)
    assert loop.cycles == 1


def test_paper_broker_partial_exit_propagates_to_actual_audit(tmp_path):
    """PaperBroker one-shot partial TP records partial_exit in ExecutionLedger & actual audit payload."""
    ep = OneShotPartialBePolicy(one_shot_cfg=OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0))
    pb = PaperBroker("SOLUSDT", ep, taker_fee_rate=0.00075, precision_qty=2, min_order_qty=0.01)
    led = ExecutionLedger("SOLUSDT", root=tmp_path)

    t0 = 1_798_000_000_000
    M = 900_000

    class OneOrder:
        def __init__(self): self.done = False
        def latest(self, sym, as_of=None):
            if self.done:
                return None
            self.done = True
            return DecisionView(
                symbol="SOLUSDT", ts=t0, action="enter", decision_ref="d_os_paper",
                source_stage="llm_strategy_run", release="llm_strategy_v1", strategy="gemini",
                intent=OrderIntent(
                    symbol="SOLUSDT", side="LONG", order_type="limit",
                    entry_ref=100.0, limit_price=100.0, stop_loss=98.0, take_profit=103.0,
                    risk_pct=1.0, decision_ref="d_os_paper", pending_timeout_min=240,
                ),
            )

    runner = ExecutionRunner(
        "SOLUSDT", decision_source=OneOrder(), broker=pb, exit_policy=ep,
        ledger=led, mode="paper", balance_usdt=1000.0, cap_usdt=1000.0, risk_pct_override=1.0,
    )
    runner.on_bar({"open_time": t0, "open": 101.0, "high": 101.2, "low": 100.5, "close": 101.0})
    runner.on_bar({"open_time": t0 + M, "open": 100.8, "high": 101.0, "low": 100.3, "close": 100.6})
    runner.on_bar({"open_time": t0 + 2 * M, "open": 100.5, "high": 100.8, "low": 99.9, "close": 100.4})  # fills @ 100
    runner.on_bar({"open_time": t0 + 3 * M, "open": 100.4, "high": 102.2, "low": 100.3, "close": 101.9})  # triggers +1.0R partial
    runner.on_bar({"open_time": t0 + 4 * M, "open": 101.5, "high": 101.6, "low": 100.1, "close": 100.5})  # hits BE SL @ 100.3

    closed = led.closed_trades()
    assert len(closed) == 1
    assert closed[0].get("partial_exit") is not None
    payload = build_actual_payload("SOLUSDT", closed[0], cost_model("SOLUSDT"), "aph_test")
    o = payload["outcome"]
    assert o["exit_reason"] == "be"
    assert o["partial_done"] is True
    assert o["partial_exit"]["split_executed"] is True
    assert o["order_type"] == "limit"
    assert o["fill_wait_bars"] == 2
    assert o["pnl_r"] > 0.5


def test_llm_outcome_audit_and_modernized_dashboard_apis(tmp_path, monkeypatch):
    """End-to-end Wave 3 + Wave 4: LLM Counterfactual Audit (Single Run + Live) + Dashboard APIs."""
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)

    t0 = 1_798_124_400_000  # exact 1h cutoff
    M = 900_000
    bars = [
        {"open_time": t0 - M, "open": 100.5, "high": 101.0, "low": 100.2, "close": 100.5, "volume": 10.0},
        {"open_time": t0, "open": 100.5, "high": 100.8, "low": 99.8, "close": 100.4, "volume": 10.0},       # fills limit @ 100
        {"open_time": t0 + M, "open": 100.4, "high": 102.3, "low": 100.2, "close": 101.8, "volume": 10.0},  # triggers One-Shot @ 102
        {"open_time": t0 + 2 * M, "open": 101.8, "high": 101.9, "low": 100.2, "close": 100.6, "volume": 10.0},  # hits BE @ 100.3
    ]
    kp = klines_path("SOLUSDT", "15m", cfg)
    kp.parent.mkdir(parents=True, exist_ok=True)
    kp.write_text("\n".join(json.dumps(b) for b in bars) + "\n", encoding="utf-8")

    # Write a Tools Single Run (chat_manual) LLM decision
    rec = {
        "schema": llm_runner.RUN_SCHEMA,
        "run_id": "single_chat_01",
        "created_at": "2026-12-25T10:00:00Z",
        "symbol": "SOLUSDT",
        "decision_as_of_ms": t0,
        "observation_bar_open_ms": t0 - M,
        "model": {"id": "gemini-flash-lite-latest"},
        "prompt_id": "llm_strategy_v1",
        "transport": {"kind": "chat_manual"},
        "input": {"reference_price": 100.5, "account_context": {"risk_pct": 1.0, "round_trip_fee_pct": 0.15}},
    }
    dec = {
        "reference_price": 100.5,
        "action": "LIMIT",
        "order": {"side": "long", "limit_price": 100.0, "stop_loss": 98.0, "take_profit": 103.0, "valid_for_hours": 12},
        "confidence": 0.72,
        "rationale": "Single run test setup.",
    }
    llm_runner.finalize_model_response("SOLUSDT", rec, json.dumps(dec))
    p = llm_runner._run_dir("SOLUSDT", cfg) / "20261225T100000Z_single_chat_01.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec), encoding="utf-8")

    # Run LLM Counterfactual Audit via Dashboard POST /api/audits/run
    c = TestClient(app)
    r_run = c.post("/api/audits/run", params={"symbol": "SOLUSDT"}).json()
    assert r_run["resolved"] == 1 and r_run["written"] == 1

    # Inspect /api/audits?basis=llm
    aud = c.get("/api/audits", params={"basis": "llm", "symbol": "SOLUSDT"}).json()
    assert aud["total"] == 1
    row = aud["rows"][0]
    assert row["basis"] == "llm_counterfactual"
    assert row["exit_reason"] == "be"
    assert row["partial_done"] is True
    assert row["partial_exit"]["price"] == 102.0
    assert row["transport"]["kind"] == "chat_manual"
    assert row["order_type"] == "limit"
    assert "manual_n" in aud["counts"]

    # Inspect /api/performance?basis=llm: live_loop-only by default, include_single=true includes chat_manual
    perf_live_only = c.get("/api/performance", params={"basis": "llm"}).json()
    assert perf_live_only["n"] == 0 and perf_live_only["include_single"] is False
    perf = c.get("/api/performance", params={"basis": "llm", "include_single": "true"}).json()
    assert perf["n"] == 1 and perf["be_n"] == 1 and perf["partial_n"] == 1
    assert perf["one_shot_rate"] == 1.0
    assert "SOLUSDT" in perf["by_symbol"] and perf["by_symbol"]["SOLUSDT"]["be_n"] == 1
    assert "limit" in perf["by_order_type"]

    # Inspect /api/data (Runtime Brain + Instruments + Pipeline Health)
    from src.pipeline.llm_strategy.contract import load_llm_strategy_config
    data = c.get("/api/data").json()
    assert data["runtime"]["llm"]["prompt_id"] == load_llm_strategy_config()["prompt_id"]
    assert data["runtime"]["light_gate"]["cooldown_macro_bars"] == 2.0
    assert data["runtime"]["exit_policy"]["one_shot"]["partial_frac"] == 0.70
    assert "ZECUSDT" in data["instruments"]
    assert data["symbols"]["SOLUSDT"]["decisions"]["llm_outcome_audit"] == 1
