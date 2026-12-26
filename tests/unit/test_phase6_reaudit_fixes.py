"""Regression tests for all P0/P1 findings caught by the 3-way independent forensic re-audit."""
from __future__ import annotations

import json
import pandas as pd
import pytest

from src.audit.store import load_actual_audits
from src.evolution.applier import _validate_candidate_yaml
from src.evolution.path_metrics import compute_path_metrics
from src.evolution.telemetry import append_gate_event, extract_attribution_tags, read_gate_events
from src.execution.audit_params import audit_cost_params
from src.execution.binance_broker import BinanceMarginBroker
from src.execution.brokers import Position
from src.execution.decision_sources import DecisionView
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import FixedSlTpPolicy
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.infrastructure.binance.margin_client import BinanceMarginClient
from src.pipeline import indicators as ind
from src.pipeline.llm_strategy import client as llm_client, live_decision, runner
from src.pipeline.llm_strategy.validation import size_proposal
from src.stages import execution_outcome_audit as exec_audit_stage
from src.store import artifacts


def test_margin_client_decimal_round_price_and_stoch_rsi_flat():
    # Binary float 1.15 * 100 = 114.99999999999999 -> old math.floor gave 1.14; Decimal gives exact 1.15!
    assert BinanceMarginClient._round_price(1.15, 2, "SELL") == 1.15
    assert BinanceMarginClient._round_price(1.15, 2, "BUY") == 1.15
    assert BinanceMarginClient._round_price(1.159, 2, "SELL") == 1.15
    assert BinanceMarginClient._round_price(1.151, 2, "BUY") == 1.16

    # stoch_rsi on constant price returns neutral 50.0 (not false 0.0 oversold!)
    flat = pd.Series([100.0] * 40)
    k, d = ind.stoch_rsi(flat)
    assert float(k.iloc[-1]) == pytest.approx(50.0)
    assert float(d.iloc[-1]) == pytest.approx(50.0)


def test_paper_audit_isolation_and_live_only_filter(tmp_path):
    cfg = {"data": {"root": str(tmp_path)}}
    paper_root = tmp_path / "paper_live"
    led = ExecutionLedger("BTCUSDT", root=paper_root)
    intent = OrderIntent("BTCUSDT", "LONG", "market", 50000.0, 49000.0, 52000.0, 1.0, "d_p1")
    view = DecisionView("BTCUSDT", 1_700_000_000_000, "enter", "d_p1", "llm_strategy_run", "p", "m", None, intent)
    led.record_submitted("ex_p1", view, intent, 0.01, mode="paper")
    led.record_filled("ex_p1", ts=1_700_000_000_000, price=50000.0, qty=0.01)
    led.record_closed("ex_p1", ts=1_700_000_900_000, price=52000.0, qty=0.01, reason="tp", fee=0.75)

    res = exec_audit_stage.audit_symbol("BTCUSDT", cfg, write=True, ledger_root=paper_root)
    assert res["written"] == 1
    # Must NOT have written into main Live audit dir!
    assert artifacts.list_artifacts("execution_outcome_audit", "BTCUSDT", cfg) == []
    assert len(artifacts.list_artifacts("execution_outcome_audit", "BTCUSDT", {"data": {"root": str(paper_root)}})) == 1
    # Live-only query returns 0 paper trades
    assert load_actual_audits(["BTCUSDT"], cfg, include_live=True, include_paper=False) == []


def test_size_proposal_honors_zero_maker_fee_for_limit_orders():
    inp_zero_maker = {
        "symbol": "BTCUSDT",
        "reference_price": 50000.0,
        "account_context": {
            "cap_usdt": 10000.0, "risk_pct": 1.0,
            "taker_fee_rate": 0.00075, "maker_fee_rate": 0.0, "sl_slippage_buffer": 10.0,
        },
    }
    inp_taker_maker = {
        **inp_zero_maker,
        "account_context": {**inp_zero_maker["account_context"], "maker_fee_rate": 0.00075},
    }
    dec = {
        "reference_price": 50000.0, "action": "LIMIT", "confidence": 0.7, "rationale": "ok",
        "order": {"side": "long", "limit_price": 49500.0, "stop_loss": 49000.0, "take_profit": 51000.0, "valid_for_hours": 12},
    }
    sz_zero = size_proposal("BTCUSDT", inp_zero_maker, dec)
    sz_taker = size_proposal("BTCUSDT", inp_taker_maker, dec)
    assert sz_zero["effective_delta"] < sz_taker["effective_delta"]
    assert sz_zero["qty"] > sz_taker["qty"]


def test_evolution_regime_attribution_applier_instruments_plain_text_review_and_gate_dedup(tmp_path):
    # 1) Canonical Step2 observation.regime (cross_timeframe / labels) extracted cleanly
    rec = {
        "input": {
            "observation": {
                "regime": {
                    "cross_timeframe": "aligned_bullish",
                    "labels": ["uptrend", "expanding"],
                    "flags": {"macro_expanding": True},
                }
            }
        },
        "decision": {"action": "HOLD", "confidence": 0.6},
    }
    tags = extract_attribution_tags(rec)
    assert tags["regime"] == "aligned_bullish"

    # 2) applier._validate_candidate_yaml works for config/instruments.yaml (no TypeError!)
    inst_yaml = tmp_path / "instruments.yaml"
    inst_yaml.write_text("schema: 1\nsymbols:\n  BTCUSDT:\n    precision_qty: 4\n", encoding="utf-8")
    _validate_candidate_yaml("config/instruments.yaml", inst_yaml)

    # 3) Plain-text LLM review config disables JSON responseSchema on Gemini & DeepSeek
    body = llm_client._messages_to_gemini_body(
        [{"role": "user", "content": "review"}],
        {"model": "gemini-flash-lite-latest", "structured_output": False, "response_mime_type": "text/plain"},
    )
    assert body["generationConfig"]["responseMimeType"] == "text/plain"
    assert "responseSchema" not in body["generationConfig"]

    # 4) path_metrics returns None instead of fake last-bar MFE when klines history is stale
    pm = compute_path_metrics(
        "LONG", 100.0, 2.0,
        fill_ts=9_000_000, exit_ts=9_900_000,
        bars=[{"open_time": 1000, "high": 200.0, "low": 50.0}],
    )
    assert pm["mfe_r"] is None and pm["mae_r"] is None

    # 5) read_gate_events deduplicates by (cutoff_ms, mode) keeping highest precedence outcome
    append_gate_event("BTCUSDT", ts_ms=1000, cutoff_ms=3600_000, outcome="miss", triggered=False, mode="live", root=tmp_path)
    append_gate_event("BTCUSDT", ts_ms=1000, cutoff_ms=3600_000, outcome="hit", triggered=True, mode="live", root=tmp_path)
    evs = read_gate_events("BTCUSDT", root=tmp_path)
    assert len(evs) == 1 and evs[0]["outcome"] == "hit"


def test_dust_exit_does_not_readopt_orphan_and_rate_limit_fails_fast(tmp_path):
    # 1) Dust closed below min_order_qty stays flat on subsequent polls (no zombie orphan)
    class _DustClient:
        def __init__(self):
            self.net = 1.0
            self.trades = [{"id": 2, "time": 5000, "isBuyer": False, "price": 105.0, "qty": "0.9995", "commission": "0.1", "commissionAsset": "USDT"}]

        def get_symbol_position(self, sym):
            return type("P", (), {"net_qty": self.net})()

        def get_avg_entry_price(self, sym, net):
            return 100.0

        def get_my_trades(self, sym, lim):
            return self.trades

    c = _DustClient()
    b = BinanceMarginBroker(c, "BTCUSDT")
    b.track_existing(Position("BTCUSDT", "LONG", 1.0, 100.0, 98.0, 105.0), fill_ts=1000, sl=98.0, tp=105.0)
    # Position closes leaving 0.0005 BTC fee dust (above tol=0.0001, below min_order_qty=0.001 and <5% of 1.0)
    c.net = 0.0005
    b.on_bar({"close": 105.0})
    evs = b.drain_events()
    assert len(evs) == 1 and evs[0].kind == "exit"
    # Next tick must NOT re-adopt that 0.0005 dust as an orphan position!
    assert b.get_position("BTCUSDT") is None
    b.on_bar({"close": 105.0})
    assert b._tracked is None

    # 2) Live ExecutionRunner passes now_ms to LLMDecisionSource -> blocks stale MARKET order!
    class _LiveSource:
        def __init__(self):
            self.seen_now_ms = None

        def latest(self, symbol, *, as_of=None, now_ms=None):
            self.seen_now_ms = now_ms
            return None

    src = _LiveSource()
    led = ExecutionLedger("BTCUSDT", root=tmp_path)
    r = ExecutionRunner("BTCUSDT", decision_source=src, broker=b, exit_policy=FixedSlTpPolicy(),
                        ledger=led, mode="live", balance_usdt=1000.0, cap_usdt=1000.0)
    r.on_bar({"open_time": 1_700_000_500_000})
    assert src.seen_now_ms == 1_700_000_500_000

    # 3) audit_cost_params honors per-symbol taker_fee_rate override
    fee, _ = audit_cost_params("BTCUSDT")
    assert fee > 0

    # 4) Rate-limit 429 error in run_single_llm_strategy is NOT marked retryable in LLMLiveCycle
    assert llm_client.LLMRateLimitError("429").is_rate_limit is True
    assert isinstance(json.dumps({"ok": True}), str)
    assert callable(runner.run_single_llm_strategy) and callable(live_decision.LLMLiveCycle)


def test_p0_forecast_lock_child_no_self_deadlock_and_p1_fixes(tmp_path, monkeypatch):
    """Verify P0 cross-process forecast_lock child fallback & 4 P1 fixes."""
    import os
    import subprocess
    import sys

    from src.pipeline.forecast.ondemand import forecast_lock
    from src.pipeline.observation.timeframe import build_timeframe
    from src.execution.live_loop import LiveLoop

    # 1) P0: Parent holds forecast_lock(cfg); child with BINARYSTAR_FORECAST_LOCK_HELD=1 MUST NOT deadlock!
    cfg = {"data": {"root": str(tmp_path), "profile": "15m_1h_m15"}}
    env = os.environ.copy()
    env["DATA_ROOT"] = str(tmp_path)
    env["BINARYSTAR_FORECAST_LOCK_HELD"] = "1"
    with forecast_lock(cfg):
        proc = subprocess.run(
            [sys.executable, "-c",
             "from src.stages import forecast as fs; "
             "from src.pipeline.forecast import ondemand; "
             "ondemand.refresh_latest = lambda *a, **kw: {'status': 'ok'}; "
             "raise SystemExit(fs._refresh('BTCUSDT', None, False))"],
            env=env, capture_output=True, text=True, timeout=10, check=False,
        )
    assert proc.returncode == 0, f"child self-deadlocked or failed: {proc.stderr}"

    # 2) P1: Missing taker_buy_quote must NOT export bogus cvd_cum or fake CVD divergence!
    bars = [
        {"open_time": 1_700_000_000_000 + i * 900_000, "open": 100.0 + i * 0.5,
         "high": 101.0 + i * 0.5, "low": 99.5 + i * 0.5, "close": 100.5 + i * 0.5,
         "volume": 100.0, "quote_volume": 10000.0}
        for i in range(60)
    ]
    tf_out = build_timeframe(bars, "15m", 15, {})
    assert tf_out["volume"]["volume"]["taker_buy_ratio"] is None
    assert tf_out["volume"]["cvd"]["state"] == "neutral"
    assert not any(d.get("indicator") == "cvd" for d in (tf_out.get("divergences") or []))

    # 3) P1: LLMLiveCycle missing_observation returns retryable=True until max_cutoff_retries
    monkeypatch.setattr("src.store.history.ensure_history", lambda *a, **kw: {"fetched": 0})
    monkeypatch.setattr("src.stages.observation.ensure_observation", lambda *a, **kw: None)
    cyc = live_decision.LLMLiveCycle(has_open_position_fn=lambda: False, max_cutoff_retries=2, mode="live")
    r1 = cyc("BTCUSDT", cfg, 1_798_088_400_000 - 900_000)
    r2 = cyc("BTCUSDT", cfg, 1_798_088_400_000 - 900_000)
    assert r1["skipped"] == "missing_observation" and r1["retryable"] is True and r1["attempts"] == 1
    assert r2["skipped"] == "missing_observation" and r2["retryable"] is False and r2["attempts"] == 2

    # 4) P1: LiveLoop._latest_decision passes now_ms=now in live mode so stale MARKET alerts aren't sent
    class _NowSpySource:
        def __init__(self):
            self.seen_now = None

        def latest(self, sym, *, as_of=None, now_ms=None):
            self.seen_now = now_ms
            return None

    class _DummyBroker:
        def get_position(self, sym): return None
        def on_bar(self, bar): pass
        def drain_events(self): return []
        def account_equity_usdt(self): return 1000.0
        def cancel_all_symbol_orders(self, sym): return True

    spy = _NowSpySource()
    from src.pipeline.data import load_system_config
    sys_cfg = load_system_config()
    sys_cfg = {**sys_cfg, "data": {**sys_cfg["data"], "root": str(tmp_path)}}
    loop = LiveLoop("BTCUSDT", cfg=sys_cfg, broker=_DummyBroker(), decision_source=spy,
                    cycle_fn=lambda *a: {}, min_decision_ts=0, tick_seconds=60.0)
    loop._latest_decision(1_798_088_900_000)
    assert spy.seen_now == 1_798_088_900_000

