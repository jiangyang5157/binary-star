"""Dashboard Decisions adapter for LLMStrategyRun (fake artifacts, no real orders)."""
from __future__ import annotations

from urllib.parse import quote

from fastapi.testclient import TestClient

from src.dashboard.llm_decision_adapter import adapt_llm_run, llm_decision_key
from src.dashboard.server import app
from src.pipeline.data import load_system_config
from src.pipeline.llm_strategy import runner
from src.store import artifacts

SYMBOL = "XAUTUSDT"
TS = 1798088400000


def _rec(run_id: str, action: str = "LIMIT", *, ts: int = TS,
         created: str = "2026-12-24T06:45:00+00:00") -> dict:
    order = {"side": "long", "limit_price": 99.0, "stop_loss": 97.0,
             "take_profit": 103.0, "valid_for_hours": 24}
    decision = {"reference_price": 100.0, "action": action,
                "order": order if action == "LIMIT" else None, "rationale": "from the snapshot"}
    return {
        "schema": "llm_strategy_run/v1", "run_id": run_id, "symbol": SYMBOL,
        "decision_as_of_ms": ts, "created_at": created, "status": "ok",
        "model": {"id": "deepseek-flash"}, "decision": decision,
        "validation": {"valid": True, "errors": [], "validator_version": "x"},
        "sizing": {"qty": 1.382, "notional_usdt": 136.82, "estimated_max_loss_usdt": 2.764},
        "facts": {"applicable": True, "rr_gross": 2.0, "fee_r_estimate": 0.1},
        "input": {"reference_price": 100.0, "account_context": {
            "risk_budget_usdt": 25.0, "max_notional_usdt": 5000.0}},
        "request": {"params": {"reasoning_effort": "high"}},
        "response": {"usage": {"total_tokens": 23002}},
        "prompt_hash": "p", "input_hash": "i",
    }


def test_llm_adapter_maps_limit_hold_and_preserves_raw_action():
    row = adapt_llm_run(_rec("run_a"))
    assert row["source_stage"] == "llm_strategy_run"
    assert row["source_action"] == "LIMIT" and row["action"] == "enter"
    assert row["key"] == "llm_strategy_run:run_a" == llm_decision_key("run_a")
    oi = row["selected"]["order_intent"]
    assert oi["entry"] == oi["limit_price"] == 99.0
    assert oi["stop_loss"] == 97.0 and oi["take_profit"] == 103.0
    assert oi["risk_pct"] == 0.5 and oi["pending_timeout_min"] == 1440
    hold = adapt_llm_run(_rec("run_h", "HOLD"))
    assert hold["action"] == "hold" and hold["source_action"] == "HOLD"
    assert hold["selected"] is None and hold["side"] is None
    assert adapt_llm_run(_rec("run_x", "NOPE")) is None


def test_llm_adapter_keeps_warning_state_outside_the_action_filter():
    rec = _rec("run_warn")
    rec["validation"] = {"valid": False, "errors": ["synthetic warning"]}
    row = adapt_llm_run(rec)
    assert row["action"] == "enter" and row["llm"]["validation"]["valid"] is False


def test_chat_record_hides_configured_deepseek_model():
    rec = _rec("run_chat_model")
    rec["transport"] = {"kind": "chat_manual"}
    row = adapt_llm_run(rec)
    assert row["strategy"] == "chat_manual"
    assert row["selected"]["strategy"] == "chat_manual"
    assert row["llm"]["is_chat_manual"] is True
    # The historical record can still carry the configured API model; the
    # adapter must not present it as the chat channel's model.
    assert row["llm"]["model"]["id"] == "deepseek-flash"


def test_decisions_preserve_same_bar_llm_runs_and_source_filter(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    limit = _rec("run_limit")
    hold = _rec("run_hold", "HOLD", ts=TS - 3_600_000, created="2026-12-24T05:45:00+00:00")
    earlier = _rec("run_live_same_bar", created="2026-12-24T06:40:00+00:00")
    earlier["transport"] = {"kind": "live_loop"}
    monkeypatch.setattr(runner, "list_runs", lambda s: [limit, earlier, hold] if s == SYMBOL else [])
    c = TestClient(app)
    d = c.get("/api/decisions", params={"symbol": SYMBOL}).json()
    keys = [r["key"] for r in d["rows"]]
    assert keys == ["llm_strategy_run:run_limit", "llm_strategy_run:run_live_same_bar", "llm_strategy_run:run_hold"]
    assert d["counts"] == {"all": 3, "enter": 2, "hold": 1}
    assert d["source_counts"]["llm"] == 3
    assert c.get("/api/decisions", params={"source": "llm"}).json()["total"] == 3
    assert c.get("/api/decisions", params={"source": "portfolio"}).json()["total"] == 0
    assert c.get("/api/decisions", params={"source": "strategy"}).json()["total"] == 0
    assert c.get("/api/decisions", params={"source": "nope"}).status_code == 422
    assert [r["key"] for r in c.get("/api/decisions", params={"source": "llm", "action": "hold"}).json()["rows"]] == [
        "llm_strategy_run:run_hold"]


def test_llm_decision_detail_and_actual_audit_link(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    rec = _rec("run_detail")
    monkeypatch.setattr(runner, "list_runs", lambda s: [rec] if s == SYMBOL else [])
    monkeypatch.setattr(runner, "read_run", lambda s, rid: rec if rid == "run_detail" else None)
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    key = rec_key = llm_decision_key("run_detail")
    audit = {
        "key": "a_llm_actual", "stage": "execution_outcome_audit",
        "schema": "execution_outcome_audit/v1", "symbol": SYMBOL, "ts": TS + 900_000,
        "source_stage": "llm_strategy_run", "source_key": key, "decision_key": key,
        "decision_ref": key, "basis": "executed_order", "execution_ref": "ex_test",
        "counterfactual": False,
        "selected": {"release": "llm_single_run", "strategy": "deepseek-flash",
                     "priority": None, "side": "long", "order_intent": {
                         "entry": 99.0, "stop_loss": 97.0, "take_profit": 103.0, "order_type": "limit"}},
        "outcome": {"exit_reason": "tp", "pnl_r": 1.7, "gross_r": 2.0, "fee_r": 0.3,
                    "exit_ts": TS + 1_800_000, "entry": 99.0, "exit": 103.0},
    }
    artifacts.write_artifact("execution_outcome_audit", SYMBOL, TS + 900_000, "a_llm_actual", audit, cfg)
    c = TestClient(app)
    rows = c.get("/api/decisions", params={"symbol": SYMBOL}).json()["rows"]
    assert rows and rows[0]["audit"]["exit_reason"] == "tp"
    assert rows[0]["audit"]["actual"] is True
    d = c.get("/api/decisions/%s/%s" % (SYMBOL, quote(rec_key, safe=""))).json()
    assert d["source_stage"] == "llm_strategy_run"
    assert d["llm"]["rationale"] == "from the snapshot"
    assert d["llm"]["facts"]["rr_gross"] == 2.0
    assert d["audit"]["pnl_r"] == 1.7
    a = c.get("/api/audits", params={"symbol": SYMBOL, "basis": "actual"}).json()
    assert any(r["source_stage"] == "llm_strategy_run" for r in a["rows"])


def test_decisions_merge_newer_strategy_with_legacy_portfolio(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    old_pf = {"stage": "portfolio_decision", "schema": "portfolio_decision/v1", "key": "oldpf",
              "symbol": SYMBOL, "ts": 1000, "selected": None, "candidates": [],
              "suppressed_by_priority": [], "created_at": "2026-12-19T00:00:00Z"}
    new_sd = {"stage": "strategy_decision", "schema": "strategy_decision/v1", "key": "newsd",
              "symbol": SYMBOL, "ts": 2000, "strategy_id": "btc_pdva", "release": "r1",
              "branch": "x", "read_mode": "none",
              "decision": {"action": "hold", "side": "none", "order_intent": None},
              "created_at": "2026-12-24T00:00:00Z"}
    artifacts.write_artifact("portfolio_decision", SYMBOL, 1000, "oldpf", old_pf, cfg)
    artifacts.write_artifact("strategy_decision", SYMBOL, 2000, "newsd", new_sd, cfg)
    monkeypatch.setattr(runner, "list_runs", lambda s: [])
    c = TestClient(app)
    d = c.get("/api/decisions", params={"symbol": SYMBOL}).json()
    assert d["total"] == 2 and d["source_counts"]["portfolio"] == 1 and d["source_counts"]["strategy"] == 1
    assert d["rows"][0]["source_stage"] == "strategy_decision"
    assert c.get("/api/decisions", params={"symbol": SYMBOL, "source": "strategy"}).json()["total"] == 1
    ov = c.get("/api/overview").json()["per_symbol"][SYMBOL]["latest_decision"]
    assert ov["source_stage"] == "strategy_decision" and ov["ts"] == 2000
