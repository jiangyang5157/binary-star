"""Logging flow: correlation ids + execution events + dashboard action/client-error logs."""
from __future__ import annotations

from fastapi.testclient import TestClient

from src.dashboard.server import app
from src.execution.decision_sources import StrategyDecisionSource
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import FixedSlTpPolicy
from src.execution.executor import ExecutorConfig
from src.execution.ledger import ExecutionLedger
from src.execution.paper_broker import PaperBroker
from src.pipeline.data import load_system_config
from src.store import artifacts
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
    p = {"stage": "strategy_decision", "key": "d1", "ts": TS, "symbol": ROOT,
         "release": "ema_macro_trend_xaut_v1", "strategy_id": "ema_trend",
         "decision": {"action": "enter", "side": "long",
                      "order_intent": {"order_type": "market", "entry": 100.0, "stop_loss": 90.0,
                                       "take_profit": 110.0, "risk_pct": 0.5}}}
    artifacts.write_artifact("strategy_decision", ROOT, TS, "d1", p, cfg)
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
    cfg = _setup(tmp_path, monkeypatch)
    pol = FixedSlTpPolicy(sl_slippage_buffer=1.0)
    br = PaperBroker(ROOT, pol, taker_fee_rate=0.001, sl_slippage_buffer=1.0)
    led = ExecutionLedger(ROOT, root=tmp_path)
    ec = ExecutorConfig(symbol=ROOT, precision_qty=3, min_order_qty=0.01,
                        sl_slippage_buffer=1.0, taker_fee_rate=0.001)
    r = ExecutionRunner(ROOT, decision_source=StrategyDecisionSource(cfg=cfg, cache_ttl=0),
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
    resp = c.get("/api/live/preflight", params={"symbol": ROOT, "cap_usdt": 100,
                                                      "risk_pct": 0.5, "balance_usdt": 1000,
                                                      "strategy_mode": "python"})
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
