"""Logging flow: correlation ids + execution events + dashboard action/client-error logs."""
from __future__ import annotations

from fastapi.testclient import TestClient

from src.dashboard.server import app
from src.execution.decision_sources import DecisionView, StaticDecisionSource
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import FixedSlTpPolicy
from src.execution.executor import ExecutorConfig
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.execution.paper_broker import PaperBroker
from src.pipeline.data import load_system_config
from src.store.io import write_json
from src.store.keys import ts_name
from src.utils import run_log

ROOT = "XAUTUSDT"
TS = 1_000_000
BARS = [
    {"open_time": TS, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
    {"open_time": TS + 900_000, "open": 100.0, "high": 111.0, "low": 99.0, "close": 110.0},
]


def _setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path / "logs")
    cfg = load_system_config()
    run_id = "run_log_test_1"
    rec = {
        "schema": "llm_strategy_run/v1", "run_id": run_id, "symbol": ROOT,
        "decision_as_of_ms": TS + 900_000, "created_at": "2026-12-26T00:00:00+00:00",
        "status": "ok", "prompt_id": "llm_strategy_v1",
        "model": {"id": "gemini-flash-lite-latest"},
        "transport": {"kind": "live_loop", "mode": "live"},
        "decision": {
            "reference_price": 101.0, "action": "LIMIT",
            "order": {"side": "long", "limit_price": 100.0, "stop_loss": 90.0,
                      "take_profit": 120.0, "valid_for_hours": 12},
            "confidence": 0.7, "rationale": "test",
        },
        "validation": {"valid": True, "errors": [], "validator_version": "llm_strategy_validator/v1"},
        "hard_guard": {"allowed": True, "blocks": []},
        "facts": {"applicable": True, "rr_gross": 2.0, "rr_net": 1.8, "fee_r_estimate": 0.05},
        "sizing": {"qty": 1.0, "notional_usdt": 100.0, "feasible": True},
        "input": {"reference_price": 101.0, "account_context": {"risk_pct": 0.5, "cap_usdt": 1000.0}},
    }
    write_json(tmp_path / ROOT / "llm_strategy_run" / f"{ts_name(TS + 900_000)}_{run_id}.json", rec)
    return cfg


def test_log_scope_and_query(tmp_path, monkeypatch):
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path / "logs")
    fid = run_log.new_id("flow")
    with run_log.log_scope(run_id="run1", flow_id=fid, symbol=ROOT):
        run_log.log_event("execution", "order_submitted", execution_ref="ex1", qty=0.1)
    rows = run_log.read_logs(flow_id=fid)
    assert len(rows) == 1 and rows[0]["run_id"] == "run1" and rows[0]["execution_ref"] == "ex1"
    assert run_log.read_logs(q="order_submitted")[0]["flow_id"] == fid
    assert run_log.read_logs(run_id="missing") == []


def test_execution_runner_emits_correlated_logs(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    pol = FixedSlTpPolicy(sl_slippage_buffer=1.0)
    br = PaperBroker(ROOT, pol, taker_fee_rate=0.001, sl_slippage_buffer=1.0)
    led = ExecutionLedger(ROOT, root=tmp_path)
    ec = ExecutorConfig(symbol=ROOT, precision_qty=3, min_order_qty=0.01,
                        sl_slippage_buffer=1.0, taker_fee_rate=0.001)
    intent = OrderIntent(ROOT, "LONG", "market", 100.0, 90.0, 110.0, 0.5, "d1",
                         "llm_strategy_v1", "gemini-flash-lite-latest", 10, "llm_strategy_run")
    src = StaticDecisionSource([DecisionView(ROOT, TS, "enter", "d1", "llm_strategy_run",
                                             release="llm_strategy_v1", intent=intent)])
    r = ExecutionRunner(ROOT, decision_source=src,
                        broker=br, exit_policy=pol, ledger=led, balance_usdt=1000.0,
                        cap_usdt=1000.0, executor_cfg=ec, run_id="paper-test")
    r.run_bars(BARS)
    rows = run_log.read_logs(component="execution", run_id="paper-test")
    events = [x["event"] for x in rows]
    assert "reconcile" in events and "order_submitted" in events and "fill" in events and "exit" in events
    sub = [x for x in rows if x["event"] == "order_submitted"][0]
    assert sub["execution_ref"] == rows[-1]["execution_ref"] if rows[-1].get("execution_ref") else True
    assert sub["decision_ref"] == "d1" and sub["qty"] > 0
    fill = [x for x in rows if x["event"] == "fill"][0]
    exit_ = [x for x in rows if x["event"] == "exit"][0]
    assert fill["price"] == 100.0 and exit_["exit_reason"] == "tp"
    assert exit_["execution_ref"] == sub["execution_ref"]
    assert not any(k in sub for k in ("api_key", "secret"))


def test_dashboard_request_action_and_client_error_logs(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    c = TestClient(app)
    # Fast 2xx read-only preflight returns X-Request-ID but does not spam app.jsonl (P1-14)
    resp = c.get("/api/live/preflight", params={"symbol": ROOT, "cap_usdt": 200,
                                                      "risk_pct": 0.5, "balance_usdt": 1000,
                                                      "strategy_mode": "llm"})
    assert resp.status_code == 200 and resp.json()["ok"] is True
    assert resp.headers.get("X-Request-ID")
    assert run_log.read_logs(component="dashboard", flow_id=resp.headers["X-Request-ID"]) == []
    # Mutating / error actions still log correlated request + action rows
    stop_resp = c.post("/api/live/stop", params={"symbol": ROOT})
    assert stop_resp.status_code == 200
    rid = stop_resp.headers.get("X-Request-ID")
    assert rid
    rows = run_log.read_logs(component="dashboard", flow_id=rid)
    assert {r["event"] for r in rows} >= {"request", "live_stop"}
    assert all(r.get("request_id") == rid for r in rows)
    # dashboard /api/logs can filter by flow_id
    api = TestClient(app).get("/api/logs", params={"flow_id": rid}).json()
    assert any(r["event"] == "live_stop" for r in api["logs"])
    # client error beacon
    c.post("/api/client-error", json={"page": "/live", "message": "boom", "stack": "at x"})
    ce = run_log.read_logs(component="dashboard", event="client_error")
    assert ce and ce[0]["message"] == "boom" and ce[0]["page"] == "/live"
