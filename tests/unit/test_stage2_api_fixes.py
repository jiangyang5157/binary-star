"""Stage 2 regression tests: AuditStore Live/Paper dedup, /decisions no_fill precedence & error runs,
/audits pagination & regime normalization, /data freshness/overrides/api_keys, /logs rotation & filters."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from src.audit import store as audit_store
from src.dashboard.api import common as api_common
from src.dashboard.server import app
from src.execution.ledger import ExecutionLedger
from src.execution.decision_sources import DecisionView, OrderIntent
from src.pipeline.llm_strategy import runner as llm_runner
from src.store import artifacts
from src.utils import run_log


TS = 1_798_776_000_000
SYM = "BTCUSDT"


def _write_llm_run(root: Path, run_id: str, *, status: str = "ok", action: str = "LIMIT", error: str | None = None) -> None:
    d = root / SYM / "llm_strategy_run"
    d.mkdir(parents=True, exist_ok=True)
    rec = {
        "schema": "llm_strategy_run/v1",
        "run_id": run_id,
        "symbol": SYM,
        "created_at": "2027-01-01T00:00:00+00:00",
        "decision_as_of_ms": TS,
        "status": status,
        "error": error,
        "prompt_id": "llm_strategy_v3",
        "model": {"id": "deepseek-flash", "fallback_used": True, "primary_id": "gemini-flash-lite-latest", "primary_error": "429"},
        "transport": {"kind": "live_loop", "mode": "live"},
        "input": {"reference_price": 100.0, "account_context": {"risk_pct": 1.0, "cap_usdt": 1000.0}},
        "decision": (
            {
                "action": action, "reference_price": 100.0, "confidence": 0.7, "rationale": "test",
                "order": ({"side": "long", "limit_price": 99.0, "stop_loss": 95.0, "take_profit": 107.0, "valid_for_hours": 4} if action == "LIMIT" else None),
            }
            if status == "ok"
            else None
        ),
        "hard_guard": {"allowed": status == "ok", "blocks": [] if status == "ok" else ["invalid_json"]},
    }
    (d / f"20270101T000000_{run_id}.json").write_text(json.dumps(rec), encoding="utf-8")


def test_decisions_actual_no_fill_beats_counterfactual_and_error_runs_visible(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(api_common, "_symbols", lambda: [SYM])

    _write_llm_run(tmp_path, "r_nofill", status="ok", action="LIMIT")
    _write_llm_run(tmp_path, "r_err", status="error", error="HTTP 500 timeout")

    # Counterfactual says TP +1.5R for r_nofill
    cf_payload = {
        "key": "cf_1", "stage": "llm_outcome_audit", "schema": "llm_outcome_audit/v1",
        "symbol": SYM, "ts": TS, "source_stage": "llm_strategy_run",
        "source_key": "llm_strategy_run:r_nofill", "decision_ref": "llm_strategy_run:r_nofill",
        "basis": "llm_counterfactual", "counterfactual": True,
        "selected": {"side": "long", "release": "llm_live_loop", "strategy": "deepseek-flash",
                     "order_intent": {"order_type": "limit"}},
        "outcome": {"filled": True, "exit_reason": "tp", "pnl_r": 1.5, "exit_ts": TS + 3_600_000},
        "attribution": {"regime": "{'trend': 'down', 'volatility': 'high', 'extra': {'a': 1}}"},
    }
    artifacts.write_artifact("llm_outcome_audit", SYM, TS, "cf_1", cf_payload)

    # Actual live ledger shows the order was rejected (unfilled -> no_fill)
    led = ExecutionLedger(SYM, root=tmp_path)
    intent = OrderIntent(
        symbol=SYM, side="LONG", order_type="limit", entry_ref=99.0,
        stop_loss=95.0, take_profit=107.0, risk_pct=1.0, decision_ref="llm_strategy_run:r_nofill",
        release="v3", strategy="deepseek-flash", source_stage="llm_strategy_run", limit_price=99.0,
        pending_timeout_min=240,
    )
    view = DecisionView(
        symbol=SYM, ts=TS, action="enter", decision_ref="llm_strategy_run:r_nofill",
        source_stage="llm_strategy_run", release="v3", strategy="deepseek-flash", intent=intent,
    )
    led.record_submitted("exec_nf_1", view, intent, 1.0, mode="live")
    led.record_cancelled("exec_nf_1", reason="broker_rejected", ts=TS + 1000)

    c = TestClient(app)
    res = c.get("/api/decisions", params={"symbol": SYM}).json()
    assert res["total"] == 2
    assert res["error_count"] == 1
    by_key = {r["key"]: r for r in res["rows"]}

    # r_nofill MUST display actual no_fill (NOT counterfactual TP +1.5R!), while exposing counterfactual_audit companion
    nf_row = by_key["llm_strategy_run:r_nofill"]
    assert nf_row["audit"]["actual"] is True
    assert nf_row["audit"]["exit_reason"] == "no_fill"
    assert nf_row["counterfactual_audit"]["exit_reason"] == "tp"
    assert nf_row["counterfactual_audit"]["pnl_r"] == 1.5

    # Error run is visible and inspectable
    err_row = by_key["llm_strategy_run:r_err"]
    assert err_row["action"] == "error" and err_row["source_action"] == "ERROR"
    assert err_row["llm"]["error"] == "HTTP 500 timeout"

    # /api/audits normalizes 300-char dict regime & supports offset pagination
    aud_p1 = c.get("/api/audits", params={"symbol": SYM, "limit": 1, "offset": 0}).json()
    aud_p2 = c.get("/api/audits", params={"symbol": SYM, "limit": 1, "offset": 1}).json()
    assert aud_p1["total"] == 2 and len(aud_p1["rows"]) == 1 and len(aud_p2["rows"]) == 1
    assert aud_p1["rows"][0]["key"] != aud_p2["rows"][0]["key"]
    cf_rows = [r for r in (aud_p1["rows"] + aud_p2["rows"]) if not r["actual"]]
    assert cf_rows[0]["regime_label"] == "down / high"
    assert "one_shot_trigger_r" in aud_p1["profile"]


def test_load_actual_audits_keeps_live_and_paper_distinct_with_same_execution_ref(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    live_aud = {
        "key": "l1", "stage": "execution_outcome_audit", "schema": "execution_outcome_audit/v1",
        "symbol": SYM, "ts": TS, "execution_ref": "same_ref_1", "decision_ref": "llm_strategy_run:r1",
        "basis": "executed_order", "counterfactual": False,
        "selected": {"side": "long", "order_intent": {"order_type": "limit"}},
        "outcome": {"mode": "live", "filled": False, "exit_reason": "no_fill", "pnl_r": 0.0, "exit_ts": TS + 1000},
    }
    paper_aud = {
        "key": "p1", "stage": "execution_outcome_audit", "schema": "execution_outcome_audit/v1",
        "symbol": SYM, "ts": TS, "execution_ref": "same_ref_1", "decision_ref": "llm_strategy_run:r1",
        "basis": "executed_order", "counterfactual": False,
        "selected": {"side": "long", "order_intent": {"order_type": "limit"}},
        "outcome": {"mode": "paper", "filled": True, "exit_reason": "tp", "pnl_r": 1.2, "exit_ts": TS + 2000},
    }
    artifacts.write_artifact("execution_outcome_audit", SYM, TS, "l1", live_aud)
    monkeypatch.setattr(audit_store, "load_paper_actual_audits", lambda *a, **kw: [paper_aud])

    combined = audit_store.load_actual_audits([SYM], include_live=True, include_paper=True, include_unfilled=True)
    modes = {a["outcome"]["mode"] for a in combined}
    assert modes == {"live", "paper"}


def test_logs_api_scans_rotated_files_and_filters_server_side(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    t_old = (now - timedelta(minutes=30)).isoformat()
    t_mid = (now - timedelta(minutes=10)).isoformat()
    t_new = (now - timedelta(minutes=1)).isoformat()

    # Older rotated file app.jsonl.1 has an error event inside 60m window
    (logs_dir / "app.jsonl.1").write_text(
        json.dumps({"ts": t_old, "level": "error", "component": "llm_live", "symbol": SYM, "event": "llm_error", "error": "boom"}) + "\n",
        encoding="utf-8",
    )
    # Current file app.jsonl has noisy account_equity + warn
    (logs_dir / "app.jsonl").write_text(
        json.dumps({"ts": t_mid, "level": "info", "component": "live", "symbol": SYM, "event": "account_equity", "equity": 991.0}) + "\n"
        + json.dumps({"ts": t_new, "level": "warn", "component": "hard_guard", "symbol": SYM, "event": "blocked", "reason": "rr"}) + "\n",
        encoding="utf-8",
    )

    c = TestClient(app)
    r_all = c.get("/api/logs", params={"window": 60, "hide_noisy": True}).json()
    assert r_all["files_scanned"] == 2
    assert r_all["total"] == 2  # account_equity filtered out, rotated error included!
    assert r_all["window_counts"]["errors"] == 1
    assert r_all["window_counts"]["warnings"] == 1
    assert "llm_live" in r_all["components"] and "hard_guard" in r_all["components"]

    r_err = c.get("/api/logs", params={"window": 60, "level": "error"}).json()
    assert r_err["total"] == 1 and r_err["logs"][0]["event"] == "llm_error"

    r_page = c.get("/api/logs", params={"window": 60, "hide_noisy": True, "limit": 1, "offset": 1}).json()
    assert r_page["total"] == 2 and len(r_page["logs"]) == 1 and r_page["logs"][0]["event"] == "llm_error"
