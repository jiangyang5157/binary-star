"""Regression tests for Dashboard, Notifications, and Logging P0/P1/P2 fixes."""
from __future__ import annotations

import asyncio
import contextlib
from datetime import datetime, timezone
import inspect
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.dashboard.api import dashboard as dashboard_api
from src.dashboard.api import tools as tools_api
from src.dashboard.llm_decision_adapter import adapt_llm_run, llm_decision_key
from src.dashboard.server import app
from src.execution.decision_sources import DecisionView
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.notifications import order_email as oe
from src.pipeline.data import load_system_config
from src.pipeline.llm_strategy import runner
from src.store import artifacts
from src.utils import run_log

SYMBOL = "XAUTUSDT"
TS = 1798088400000
ROOT_DIR = Path(__file__).resolve().parents[2]


def _llm_rec(
    run_id: str,
    action: str = "LIMIT",
    *,
    ts: int = TS,
    transport_kind: str = "api",
    created: str = "2026-12-24T06:45:00+00:00",
    side: str = "long",
    limit_price: float = 99.0,
    stop_loss: float = 97.0,
    take_profit: float = 103.0,
    ref_price: float = 100.0,
) -> dict:
    order = None
    if action == "LIMIT":
        order = {
            "side": side,
            "limit_price": limit_price,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "valid_for_hours": 12,
        }
    elif action == "MARKET":
        order = {
            "side": side,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
        }
    return {
        "schema": "llm_strategy_run/v1",
        "run_id": run_id,
        "symbol": SYMBOL,
        "decision_as_of_ms": ts,
        "created_at": created,
        "status": "ok",
        "model": {"id": "gemini-flash-lite-latest"},
        "prompt_id": "llm_strategy_v1",
        "transport": {"kind": transport_kind},
        "decision": {
            "reference_price": ref_price,
            "action": action,
            "order": order,
            "rationale": "clean structure setup",
        },
        "validation": {"valid": True, "errors": [], "validator_version": "x"},
        "sizing": {
            "feasible": True,
            "qty": 0.5,
            "notional_usdt": 49.5,
            "estimated_max_loss_usdt": 1.0,
        },
        "facts": {"applicable": True, "rr_gross": 2.0, "fee_r_estimate": 0.1},
        "input": {
            "reference_price": ref_price,
            "account_context": {
                "risk_pct": 1.0,
                "cap_usdt": 1000.0,
                "risk_budget_usdt": 10.0,
                "max_notional_usdt": 1000.0,
            },
        },
        "request": {"params": {"reasoning_effort": "high"}},
        "response": {"usage": {"total_tokens": 1234}},
        "prompt_hash": "p",
        "input_hash": "i",
    }


# ── P0-7: Tools latest skips live_loop + forecast_lock integration ───────────

def test_tools_llm_latest_skips_live_loop_runs(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    manual = _llm_rec("run_manual_1", ts=TS - 3_600_000, transport_kind="api")
    live1 = _llm_rec("run_live_1", ts=TS, transport_kind="live_loop")
    live2 = _llm_rec("run_live_2", ts=TS + 3_600_000, transport_kind="live_loop_paper")
    monkeypatch.setattr(runner, "list_runs", lambda s: [manual, live1, live2] if s == SYMBOL else [])

    c = TestClient(app)
    res = c.get("/api/tools/llm-strategy/latest", params={"symbol": SYMBOL})
    assert res.status_code == 200
    assert res.json()["record"]["run_id"] == "run_manual_1"

    # When ONLY live_loop runs exist -> record is None
    monkeypatch.setattr(runner, "list_runs", lambda s: [live1, live2] if s == SYMBOL else [])
    res2 = c.get("/api/tools/llm-strategy/latest", params={"symbol": SYMBOL})
    assert res2.status_code == 200
    assert res2.json()["record"] is None


def test_tools_submit_live_rejects_live_loop_run(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    live_rec = _llm_rec("run_live_block", transport_kind="live_loop")
    monkeypatch.setattr(runner, "read_run", lambda s, rid: live_rec if rid == "run_live_block" else None)

    c = TestClient(app)
    res = c.post(
        "/api/tools/llm-strategy/submit-live",
        json={"symbol": SYMBOL, "run_id": "run_live_block", "confirm": True},
    )
    assert res.status_code == 409
    assert "live_loop" in res.json()["detail"]


def test_refresh_forecast_view_uses_ondemand_forecast_lock_when_present(tmp_path, monkeypatch):
    from src.pipeline.forecast import ondemand
    from src.pipeline.forecast import view as fv

    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    events: list[str] = []

    @contextlib.contextmanager
    def fake_lock():
        events.append("enter")
        try:
            yield
        finally:
            events.append("exit")

    calls = {"n": 0}

    def fake_view(sym):
        calls["n"] += 1
        # Not current before refresh, current after subprocess runs
        return {"freshness": {"is_latest": calls["n"] >= 3, "latest_1h_bar_ts_ms": 0}}

    def fake_run(cmd, **kw):
        events.append("subprocess")
        return SimpleNamespace(returncode=0, stdout=b'{"status":"ok"}\n', stderr=b"")

    monkeypatch.setattr(ondemand, "forecast_lock", fake_lock, raising=False)
    monkeypatch.setattr(ondemand, "forecast_python", lambda: "/usr/bin/python3")
    monkeypatch.setattr(fv, "build_forecast_tool_view", fake_view)
    monkeypatch.setattr(tools_api.subprocess, "run", fake_run)

    out = asyncio.run(tools_api.refresh_forecast_view(SYMBOL, fetch=False))
    assert out["status"] == "refreshed"
    assert events == ["enter", "subprocess", "exit"]


# ── P1-6: Server lifespan stops both live and paper loops ────────────────────

def test_lifespan_stops_live_and_paper_loops(monkeypatch):
    from src.execution import live_loop

    stopped: list[str] = []
    monkeypatch.setattr(
        live_loop,
        "live_status",
        lambda: {
            "BTCUSDT": {"running": True, "stopping": False},
            "ETHUSDT": {"running": False, "stopping": False},
        },
    )
    monkeypatch.setattr(
        live_loop,
        "paper_status",
        lambda: {
            "SOLUSDT": {"running": True, "stopping": False},
            "XAUTUSDT": {"running": False, "stopping": True},
        },
    )
    monkeypatch.setattr(live_loop, "stop_live", lambda sym: stopped.append(sym))

    with TestClient(app) as c:
        assert c.get("/api/meta").status_code == 200
    assert set(stopped) == {"BTCUSDT", "SOLUSDT", "XAUTUSDT"}
    assert "ETHUSDT" not in stopped


def test_meta_and_html_include_readonly_timeframe_badge(monkeypatch):
    c = TestClient(app)
    for prof, expected_label in (("15m_1h", "15m/1h"), ("1h_4h", "1h/4h")):
        monkeypatch.setenv("TIMEFRAME_PROFILE", prof)
        meta = c.get("/api/meta").json()
        assert meta["profile"] == prof
        assert meta["timeframe"] == expected_label
        html = c.get("/overview").text
        assert f"<title>[{expected_label}] Overview — BinaryStar</title>" in html
        assert f'id="app-tf" data-profile="{prof}"' in html
        assert f">{expected_label}</span>" in html


# ── P1-14: Quiet high-frequency GETs + 10-file log rotation ──────────────────

def test_log_api_flow_skips_fast_2xx_quiet_gets_but_logs_errors_and_slow(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path / "logs")
    c = TestClient(app)

    for path in ("/api/meta", "/api/bindings", "/api/live", "/api/audits", "/api/performance"):
        r = c.get(path)
        assert r.status_code == 200
        assert r.headers.get("X-Request-ID")
    # Fast 2xx quiet GETs should produce zero dashboard/request rows
    assert run_log.read_logs(component="dashboard", event="request") == []

    # 4xx on a quiet path MUST still be logged
    bad = c.get("/api/live/preflight", params={"symbol": SYMBOL, "risk_pct": "0.55"})
    assert bad.status_code == 400
    req_rows = run_log.read_logs(component="dashboard", event="request")
    assert any(r.get("path") == "/api/live/preflight" and r.get("status") == 400 for r in req_rows)

    # Slow 2xx on a quiet path (>= 2000ms) MUST still be logged
    import src.dashboard.server as srv

    monkeypatch.setattr(srv, "_SLOW_REQUEST_MS", 0)
    r_slow = c.get("/api/meta")
    assert r_slow.status_code == 200
    req_rows2 = run_log.read_logs(component="dashboard", event="request")
    assert any(r.get("path") == "/api/meta" and r.get("status") == 200 for r in req_rows2)


def test_run_log_rotates_up_to_10_backups(tmp_path, monkeypatch):
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path)
    monkeypatch.setattr(run_log, "_MAX_BYTES", 50)
    monkeypatch.setattr(run_log, "_BACKUP_COUNT", 10)

    for i in range(15):
        run_log.log_event("live", "tick", seq=i, pad="x" * 60)

    assert (tmp_path / "app.jsonl").exists()
    for idx in range(1, 11):
        assert (tmp_path / f"app.jsonl.{idx}").exists(), f"missing backup .{idx}"
    assert not (tmp_path / "app.jsonl.11").exists()


# ── P1-15: MARKET rendering (backend + adapter) ──────────────────────────────

def test_llm_market_decision_detail_and_404_text(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    mkt = _llm_rec("run_mkt_1", action="MARKET", transport_kind="live_loop")
    bad = _llm_rec("run_bad_1", action="UNKNOWN")
    monkeypatch.setattr(
        runner,
        "read_run",
        lambda s, rid: mkt if rid == "run_mkt_1" else (bad if rid == "run_bad_1" else None),
    )

    c = TestClient(app)
    r_ok = c.get(f"/api/decisions/{SYMBOL}/llm_strategy_run:run_mkt_1")
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["source_action"] == "MARKET"
    assert body["action"] == "enter"
    assert body["release"] == "llm_live_loop"
    assert body["llm"]["is_live_loop"] is True
    assert body["selected"]["order_intent"]["order_type"] == "market"

    r_bad = c.get(f"/api/decisions/{SYMBOL}/llm_strategy_run:run_bad_1")
    assert r_bad.status_code == 404
    assert "HOLD/LIMIT/MARKET" in r_bad.json()["detail"]


# ── P1-16: Order-intent email LIMIT vs MARKET + LLM footer ──────────────────

def test_order_email_limit_uses_limit_price_rr_and_renders_fields():
    intent = OrderIntent(
        symbol="BTCUSDT",
        side="LONG",
        order_type="limit",
        entry_ref=49040.8,
        stop_loss=47900.0,
        take_profit=50300.0,
        risk_pct=1.0,
        decision_ref="llm_strategy_run:run_1",
        release="llm_strategy_v1",
        strategy="gemini-flash-lite-latest",
        source_stage="llm_strategy_run",
        limit_price=48500.0,
        pending_timeout_min=360,
    )
    view = DecisionView(
        symbol="BTCUSDT",
        ts=TS,
        action="enter",
        decision_ref="llm_strategy_run:run_1",
        source_stage="llm_strategy_run",
        release="llm_strategy_v1",
        strategy="gemini-flash-lite-latest",
        intent=intent,
        reason_codes=("llm_limit_hard_guard_ok",),
    )
    # Effective entry = 48500 -> risk = 600, reward = 1800 -> R:R = 3.00 (not 1.10 from entry_ref!)
    assert oe._reward_risk(intent) == pytest.approx(3.0)

    _, body = oe.render_order_email(symbol="BTCUSDT", mode="paper", view=view, current_price=49040.8)
    assert "Order type: LIMIT" in body
    assert "Limit price: 48500" in body
    assert "Current price: 49040.8" in body
    assert "Reward / risk: 3R" in body
    assert "Pending timeout: 360 min" in body

    html = oe.render_order_email_html(symbol="BTCUSDT", mode="paper", view=view, current_price=49040.8)
    assert "LIMIT" in html
    assert "Limit price" in html and "48500" in html
    assert "Current price" in html and "49040.8" in html
    assert "Pending timeout" in html and "360 min" in html
    assert "3R" in html
    assert "deterministic order-intent alert" not in html
    assert "LLM order-intent alert" in html


def test_order_email_market_omits_pending_timeout():
    intent = OrderIntent(
        symbol="BTCUSDT",
        side="SHORT",
        order_type="market",
        entry_ref=50000.0,
        stop_loss=50500.0,
        take_profit=48500.0,
        risk_pct=1.0,
        decision_ref="llm_strategy_run:run_m",
        release="llm_strategy_v1",
        strategy="gemini-flash-lite-latest",
        source_stage="llm_strategy_run",
        limit_price=None,
        pending_timeout_min=0,
    )
    view = DecisionView(
        symbol="BTCUSDT",
        ts=TS,
        action="enter",
        decision_ref="llm_strategy_run:run_m",
        source_stage="llm_strategy_run",
        release="llm_strategy_v1",
        strategy="gemini-flash-lite-latest",
        intent=intent,
        reason_codes=("llm_market_hard_guard_ok",),
    )
    _, body = oe.render_order_email(symbol="BTCUSDT", mode="paper", view=view, current_price=49990.0)
    assert "Order type: MARKET" in body
    assert "Pending timeout" not in body
    assert "Limit price" not in body

    html = oe.render_order_email_html(symbol="BTCUSDT", mode="paper", view=view, current_price=49990.0)
    assert "MARKET" in html
    assert "Pending timeout" not in html
    assert "deterministic order-intent alert" not in html


def test_order_email_renders_rationale_and_dedups_limit_entry_reference():
    intent = OrderIntent(
        symbol="BTCUSDT",
        side="LONG",
        order_type="limit",
        entry_ref=48500.0,
        stop_loss=47900.0,
        take_profit=50300.0,
        risk_pct=1.0,
        decision_ref="llm_strategy_run:run_rat",
        release="llm_strategy_v1",
        strategy="gemini-flash-lite-latest",
        source_stage="llm_strategy_run",
        limit_price=48500.0,
        pending_timeout_min=360,
    )
    rationale = "Pullback to prior-day VAL; <4h> trend remains bullish."
    view_kwargs = dict(
        symbol="BTCUSDT",
        ts=TS,
        action="enter",
        decision_ref="llm_strategy_run:run_rat",
        source_stage="llm_strategy_run",
        release="llm_strategy_v1",
        strategy="gemini-flash-lite-latest",
        intent=intent,
        reason_codes=("llm_limit_hard_guard_ok",),
    )
    if "rationale" in inspect.signature(DecisionView).parameters:
        view = DecisionView(**view_kwargs, rationale=rationale)
    else:
        view = DecisionView(**view_kwargs)
        object.__setattr__(view, "rationale", rationale)

    _, body = oe.render_order_email(symbol="BTCUSDT", mode="live", view=view, current_price=49040.8)
    assert "Limit price: 48500" in body
    assert "Entry reference:" not in body
    assert f"Rationale: {rationale}" in body

    html = oe.render_order_email_html(symbol="BTCUSDT", mode="live", view=view, current_price=49040.8)
    assert "Rationale" in html
    assert "Pullback to prior-day VAL; &lt;4h&gt; trend remains bullish." in html


# ── P1-17: Preflight strategy_mode + paper_live audits in _audit_map & /data ─

def _canonical_ts_name(ts_ms: int, run_id: str) -> str:
    prefix = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}_{run_id}.json"


def test_live_preflight_respects_llm_strategy_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    live_rec = _llm_rec(
        "run_live_pre",
        action="LIMIT",
        ts=TS - 3_600_000,
        transport_kind="live_loop",
        ref_price=3600.0,
        limit_price=3580.0,
        stop_loss=3550.0,
        take_profit=3670.0,
    )
    live_rec["transport"] = {"kind": "live_loop", "mode": "live"}
    hold_rec = _llm_rec(
        "run_live_hold",
        action="HOLD",
        ts=TS,
        transport_kind="live_loop",
        ref_price=3605.0,
    )
    hold_rec["transport"] = {"kind": "live_loop", "mode": "live"}
    paper_rec = _llm_rec(
        "run_paper_pre",
        action="LIMIT",
        ts=TS,
        transport_kind="live_loop",
        ref_price=3540.0,
        limit_price=3520.0,
        stop_loss=3490.0,
        take_profit=3610.0,
    )
    paper_rec["transport"] = {"kind": "live_loop", "mode": "paper"}

    run_dir = tmp_path / SYMBOL / "llm_strategy_run"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / _canonical_ts_name(TS - 3_600_000, "run_live_pre")).write_text(json.dumps(live_rec), encoding="utf-8")
    (run_dir / _canonical_ts_name(TS, "run_live_hold")).write_text(json.dumps(hold_rec), encoding="utf-8")
    (run_dir / _canonical_ts_name(TS, "run_paper_pre")).write_text(json.dumps(paper_rec), encoding="utf-8")

    # Symbol with ONLY a paper run -> mode="live" must NOT leak the paper decision
    btc_paper = _llm_rec(
        "run_btc_paper",
        action="LIMIT",
        ts=TS,
        transport_kind="live_loop",
        ref_price=60000.0,
        limit_price=59500.0,
        stop_loss=59000.0,
        take_profit=61000.0,
    )
    btc_paper["symbol"] = "BTCUSDT"
    btc_paper["transport"] = {"kind": "live_loop", "mode": "paper"}
    btc_dir = tmp_path / "BTCUSDT" / "llm_strategy_run"
    btc_dir.mkdir(parents=True, exist_ok=True)
    (btc_dir / _canonical_ts_name(TS, "run_btc_paper")).write_text(json.dumps(btc_paper), encoding="utf-8")

    c = TestClient(app)
    res_live = c.get(
        "/api/live/preflight",
        params={"symbol": SYMBOL, "mode": "live", "strategy_mode": "llm", "risk_pct": 1.0, "balance_usdt": 1000},
    )
    assert res_live.status_code == 200
    body_live = res_live.json()
    assert body_live["ok"] is True, body_live
    assert body_live["mode"] == "live"
    assert body_live["strategy_mode"] == "llm"
    assert body_live["decision_ref"] == "llm_strategy_run:run_live_pre"
    assert body_live["current_action"] == "hold"
    assert body_live["order_type"] == "limit"
    assert body_live["limit_price"] == 3580.0

    res_paper = c.get(
        "/api/live/preflight",
        params={"symbol": SYMBOL, "mode": "paper", "strategy_mode": "llm", "risk_pct": 1.0, "balance_usdt": 1000},
    )
    assert res_paper.status_code == 200
    body_paper = res_paper.json()
    assert body_paper["ok"] is True, body_paper
    assert body_paper["mode"] == "paper"
    assert body_paper["decision_ref"] == "llm_strategy_run:run_paper_pre"
    assert body_paper["current_action"] == "enter"
    assert body_paper["limit_price"] == 3520.0

    # Strict mode isolation: BTCUSDT has only paper run, so live preflight sees no selected decision
    res_iso = c.get(
        "/api/live/preflight",
        params={"symbol": "BTCUSDT", "mode": "live", "strategy_mode": "llm", "risk_pct": 1.0, "balance_usdt": 1000},
    )
    assert res_iso.status_code == 200
    assert res_iso.json()["ok"] is False
    assert res_iso.json()["reason"] == "no_selected_decision"


def test_be_outcome_audit_filter_performance_counts_and_actual_payload(tmp_path, monkeypatch):
    from src.pipeline.execution_outcome_audit import build_actual_payload

    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)
    paper_root = dashboard_api.paper_live_root(cfg)
    led = ExecutionLedger(SYMBOL, root=paper_root)
    key_be = llm_decision_key("run_be_1")
    led.append({
        "type": "submitted",
        "execution_ref": "ex_be_1",
        "ts": TS,
        "decision_ref": key_be,
        "source_stage": "llm_strategy_run",
        "release": "llm_live_loop",
        "strategy": "gemini",
        "side": "LONG",
        "order_type": "limit",
        "entry_ref": 3600.0,
        "stop_loss": 3580.0,
        "take_profit": 3660.0,
        "qty": 0.5,
        "risk_pct": 1.0,
        "mode": "paper",
    })
    led.append({"type": "filled", "execution_ref": "ex_be_1", "ts": TS + 900_000, "price": 3600.0, "qty": 0.5})
    # Breakeven exit at entry + 0.15R = 3603.0
    led.append({"type": "closed", "execution_ref": "ex_be_1", "ts": TS + 2_700_000, "price": 3603.0, "reason": "be", "fee": 0.5, "bars_held": 2})

    closed = led.closed_trades()
    assert len(closed) == 1
    payload = build_actual_payload(SYMBOL, closed[0], {"sl_slippage_buffer": 0.0}, "aph_test")
    assert payload["outcome"]["exit_reason"] == "be"
    assert payload["outcome"]["pnl_r"] == pytest.approx(0.1, abs=1e-4)

    c = TestClient(app)
    a_be = c.get("/api/audits", params={"symbol": SYMBOL, "basis": "actual", "outcome": "be"})
    assert a_be.status_code == 200
    ab = a_be.json()
    assert ab["total"] == 1
    assert ab["rows"][0]["exit_reason"] == "be"
    assert ab["counts"]["be_n"] == 1
    assert ab["counts"]["tp_n"] == 0

    perf = c.get("/api/performance", params={"symbol": SYMBOL, "basis": "actual"})
    assert perf.status_code == 200
    pb = perf.json()
    assert pb["n"] == 1
    assert pb["be_n"] == 1
    assert pb["tp_n"] == 0 and pb["sl_n"] == 0 and pb["timeout_n"] == 0
    assert "be" in pb["by_outcome"] and pb["by_outcome"]["be"]["n"] == 1

    audits_page = c.get("/audits")
    assert audits_page.status_code == 200
    assert '<option value="be">BE</option>' in audits_page.text


def test_paper_live_audits_merge_into_audit_map_with_precedence_and_per_trade_resilience(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path / "logs")
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)

    # Write a paper_live ledger with 1 valid closed trade and 1 malformed closed trade (qty=0 -> ValueError)
    paper_root = dashboard_api.paper_live_root(cfg)
    led = ExecutionLedger(SYMBOL, root=paper_root)
    key_ok = llm_decision_key("run_paper_ok")
    led.append({
        "type": "submitted",
        "execution_ref": "ex_paper_ok",
        "ts": TS,
        "decision_ref": key_ok,
        "source_stage": "llm_strategy_run",
        "release": "llm_live_loop",
        "strategy": "gemini",
        "side": "LONG",
        "order_type": "limit",
        "entry_ref": 3600.0,
        "stop_loss": 3580.0,
        "take_profit": 3640.0,
        "qty": 0.5,
        "risk_pct": 1.0,
        "mode": "paper",
    })
    led.append({"type": "filled", "execution_ref": "ex_paper_ok", "ts": TS + 900_000, "price": 3600.0, "qty": 0.5})
    led.append({"type": "closed", "execution_ref": "ex_paper_ok", "ts": TS + 1_800_000, "price": 3640.0, "reason": "tp", "fee": 0.5, "bars_held": 1})

    # Malformed trade (sl == entry -> nonpositive risk_unit) must be skipped/logged without dropping ex_paper_ok
    led.append({
        "type": "submitted",
        "execution_ref": "ex_paper_bad",
        "ts": TS + 3_600_000,
        "decision_ref": llm_decision_key("run_paper_bad"),
        "source_stage": "llm_strategy_run",
        "side": "LONG",
        "order_type": "market",
        "entry_ref": 3600.0,
        "stop_loss": 3600.0,
        "take_profit": 3640.0,
        "qty": 0.0,
        "mode": "paper",
    })
    led.append({"type": "filled", "execution_ref": "ex_paper_bad", "ts": TS + 4_500_000, "price": 3600.0, "qty": 0.0})
    led.append({"type": "closed", "execution_ref": "ex_paper_bad", "ts": TS + 5_400_000, "price": 3610.0, "reason": "tp", "fee": 0.0})

    # Write an LLM counterfactual audit on the same key -> paper_live must beat counterfactual
    cf_audit = {
        "key": "a_cf",
        "stage": "llm_outcome_audit",
        "schema": "llm_outcome_audit/v1",
        "symbol": SYMBOL,
        "ts": TS,
        "source_stage": "llm_strategy_run",
        "source_key": key_ok,
        "decision_key": key_ok,
        "decision_ref": key_ok,
        "basis": "llm_counterfactual",
        "counterfactual": True,
        "execution_ref": None,
        "selected": {"release": "llm_live_loop", "strategy": "gemini", "side": "LONG"},
        "outcome": {"exit_reason": "sl", "pnl_r": -1.0, "exit_ts": TS + 1_800_000},
    }
    artifacts.write_artifact("llm_outcome_audit", SYMBOL, TS, "a_cf", cf_audit, cfg)

    amap = dashboard_api._audit_map()
    assert (SYMBOL, key_ok) in amap
    assert amap[(SYMBOL, key_ok)]["execution_ref"] == "ex_paper_ok"
    assert amap[(SYMBOL, key_ok)]["outcome"]["exit_reason"] == "tp"
    assert any(r["event"] == "paper_live_audit_error" for r in run_log.read_logs(component="dashboard"))

    # Live execution_outcome_audit must beat paper_live
    live_audit = {
        "key": "a_live",
        "stage": "execution_outcome_audit",
        "schema": "execution_outcome_audit/v1",
        "symbol": SYMBOL,
        "ts": TS,
        "source_stage": "llm_strategy_run",
        "source_key": key_ok,
        "decision_key": key_ok,
        "basis": "executed_order",
        "counterfactual": False,
        "execution_ref": "ex_live_real",
        "selected": {"release": "llm_live_loop", "strategy": "gemini", "side": "LONG"},
        "outcome": {"exit_reason": "tp", "pnl_r": 2.5, "exit_ts": TS + 1_800_000, "mode": "live"},
    }
    artifacts.write_artifact("execution_outcome_audit", SYMBOL, TS, "a_live", live_audit, cfg)
    amap2 = dashboard_api._audit_map()
    assert amap2[(SYMBOL, key_ok)]["execution_ref"] == "ex_live_real"

    # /api/data and /api/overview expose llm_strategy_run & paper_closed counts
    c = TestClient(app)
    data = c.get("/api/data").json()
    assert "llm_strategy_run" in data["symbols"][SYMBOL]["decisions"]
    assert data["symbols"][SYMBOL]["ledger"]["paper_closed"] == 2
    ov = c.get("/api/overview").json()
    assert "llm_runs_count" in ov["per_symbol"][SYMBOL]
    assert ov["per_symbol"][SYMBOL]["paper_closed_count"] == 1


# ── P1-18 & P2 JS behavior checks via Node ───────────────────────────────────

NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_forecast_chart_esc_escapes_html_without_bsv2():
    js_path = ROOT_DIR / "src/dashboard/static/forecast_chart.js"
    script = f"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync({str(js_path)!r}, 'utf8');
const sandbox = {{
  window: {{ addEventListener: () => {{}} }},
  document: {{}},
}};
sandbox.window.window = sandbox.window;
vm.runInNewContext(code, sandbox);
const host = {{ innerHTML: '' }};
sandbox.window.BSv2ForecastChart.clear(host, '<img src=x onerror="alert(1)"> & \\'ok\\'');
if (host.innerHTML.includes('<img')) {{
  console.error('XSS not escaped:', host.innerHTML);
  process.exit(1);
}}
if (!host.innerHTML.includes('&lt;img') || !host.innerHTML.includes('&quot;') || !host.innerHTML.includes('&#39;')) {{
  console.error('Incomplete escaping:', host.innerHTML);
  process.exit(1);
}}
"""
    proc = subprocess.run([NODE, "-e", script], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_llm_strategy_js_disables_live_loop_and_renders_market():
    js_path = ROOT_DIR / "src/dashboard/static/llm_strategy.js"
    script = f"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync({str(js_path)!r}, 'utf8');
const els = {{}};
function makeEl(id) {{
  return {{
    id, value: 'BTCUSDT', innerHTML: '', textContent: '', disabled: false,
    options: [], appendChild: () => {{}}, addEventListener: () => {{}},
    focus: () => {{}}, scrollIntoView: () => {{}},
  }};
}}
['ls-symbol','ls-channel','ls-risk','ls-cap','ls-run','ls-notice','ls-result','ls-chat'].forEach(id => els[id] = makeEl(id));
const sandbox = {{
  window: {{ setTimeout, setInterval, clearInterval }},
  document: {{ getElementById: (id) => els[id] || null }},
  fetch: () => Promise.resolve({{ ok: false, status: 500, text: () => Promise.resolve('Internal Server Error') }}),
  console,
}};
vm.runInNewContext(code, sandbox);

// 1. live_loop LIMIT run must NOT render #ls-live-submit button and must render live_loop badge
const liveRec = {{
  schema: 'llm_strategy_run/v1', symbol: 'BTCUSDT', run_id: 'r_live', status: 'ok',
  decision_as_of_ms: 1798088400000, transport: {{ kind: 'live_loop' }},
  model: {{ id: 'gemini' }},
  input: {{ reference_price: 50000, account_context: {{ risk_pct: 1, cap_usdt: 1000 }} }},
  decision: {{ action: 'LIMIT', reference_price: 50000, order: {{ side: 'long', limit_price: 49500, stop_loss: 49000, take_profit: 51000, valid_for_hours: 12 }} }},
}};
sandbox.window.BSv2LLMStrategy.render(liveRec);
if (els['ls-result'].innerHTML.includes('ls-live-submit')) {{
  console.error('live_loop run should not render submit button');
  process.exit(1);
}}
if (!els['ls-result'].innerHTML.includes('live loop')) {{
  console.error('live_loop badge missing');
  process.exit(1);
}}

// 2. MARKET run renders MARKET LONG + Ref entry + LIMIT-only notice
const mktRec = {{
  schema: 'llm_strategy_run/v1', symbol: 'BTCUSDT', run_id: 'r_mkt', status: 'ok',
  decision_as_of_ms: 1798088400000, transport: {{ kind: 'api' }},
  model: {{ id: 'gemini' }},
  input: {{ reference_price: 50000, account_context: {{ risk_pct: 1, cap_usdt: 1000 }} }},
  decision: {{ action: 'MARKET', reference_price: 50000, order: {{ side: 'long', stop_loss: 49000, take_profit: 52000 }} }},
}};
sandbox.window.BSv2LLMStrategy.render(mktRec);
const mktHtml = els['ls-result'].innerHTML;
if (!mktHtml.includes('MARKET LONG') || !mktHtml.includes('Ref entry') || !mktHtml.includes('LIMIT')) {{
  console.error('MARKET rendering incomplete:', mktHtml);
  process.exit(1);
}}
if (mktHtml.includes('ls-live-submit')) {{
  console.error('MARKET run should not render submit button');
  process.exit(1);
}}
"""
    proc = subprocess.run([NODE, "-e", script], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_dashboard_js_be_badge_position_lane_orig_sl_preflight_mode_and_input_guard():
    js_dir = ROOT_DIR / "src/dashboard/static"
    js_files = [
        str(js_dir / name)
        for name in ("dash_core.js", "dash_views.js", "dash_analytics.js", "dash_live.js", "dashboard.js")
    ]
    script = f"""
const fs = require('fs');
const vm = require('vm');
const jsFiles = {js_files!r};
const codes = jsFiles.map(p => fs.readFileSync(p, 'utf8'));

function runPage(pathname, apiHandlers, afterLoad) {{
  const els = {{}};
  const listeners = {{}};
  const fetchedUrls = [];
  function makeEl(id) {{
    const elListeners = {{}};
    return {{
      id,
      value: '',
      innerHTML: '',
      textContent: '',
      title: '',
      disabled: false,
      options: [],
      appendChild(o) {{ this.options.push(o); }},
      addEventListener(type, fn) {{ (elListeners[type] = elListeners[type] || []).push(fn); }},
      dispatch(type, ev) {{ (elListeners[type] || []).forEach(fn => fn(ev)); }},
      querySelectorAll: () => [],
      getAttribute: () => null,
    }};
  }}
  [
    'v2-banner', 'live-mode-bar', 'live-mode-note', 'live-updated',
    'live-sections', 'live-account', 'live2-actual',
    'd2-symbol', 'd2-action', 'd2-source', 'd2-refresh', 'd2-count', 'd2-body', 'd2-pager', 'd2-detail',
  ].forEach(id => els[id] = makeEl(id));

  const queryMap = {{}};
  const doc = {{
    hidden: false,
    activeElement: null,
    getElementById: (id) => els[id] || null,
    createElement: (tag) => ({{ tagName: tag.toUpperCase(), value: '', textContent: '' }}),
    querySelector: (sel) => queryMap[sel] || null,
    querySelectorAll: (sel) => {{
      if (queryMap[sel + '__all']) return queryMap[sel + '__all'];
      return [];
    }},
    addEventListener: (type, fn) => {{ (listeners[type] = listeners[type] || []).push(fn); }},
  }};
  const win = {{
    addEventListener: () => {{}},
    confirm: () => true,
    setInterval: () => 1,
    clearInterval: () => {{}},
    setTimeout,
    clearTimeout,
  }};
  const sandbox = {{
    window: win,
    document: doc,
    location: {{ pathname }},
    localStorage: {{ getItem: () => null, setItem: () => {{}} }},
    fetch: (url) => {{
      fetchedUrls.push(String(url));
      const payload = apiHandlers(String(url));
      return Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify(payload)) }});
    }},
    setTimeout,
    clearTimeout,
    setInterval: () => 1,
    clearInterval: () => {{}},
    alert: () => {{}},
    console,
  }};
  const ctx = vm.createContext(sandbox);
  codes.forEach(c => vm.runInContext(c, ctx));
  (listeners['DOMContentLoaded'] || []).forEach(fn => fn());
  return new Promise((resolve, reject) => {{
    setTimeout(() => {{
      try {{
        resolve(afterLoad({{ els, queryMap, fetchedUrls, win, doc }}));
      }} catch (err) {{
        reject(err);
      }}
    }}, 40);
  }});
}}

(async () => {{
  // 1. /live page: BE badge, orig_sl unrealized R after BE move, entry dot inside bounds,
  //    mode passed in /api/live/preflight, and input listener keeps Start disabled when position open.
  await runPage('/live', (url) => {{
    if (url === '/api/live') {{
      const liveSess = {{
        BTCUSDT: {{
          running: true, stopping: false, mode: 'live', strategy_mode: 'llm',
          equity_usdt: 1000, risk_pct_override: 1.0,
          mark_price: 110.0,
          pipeline_trace: {{
            state: 'skipped', cutoff_ms: 1798088400000, elapsed_ms: 123,
            skip_reason: 'light_gate', in_flight: false, retry_count: 0,
            gate: {{ triggered: false, reasons: [], blocked_reason: 'low_volatility',
                     cutoff_ms: 1798088400000, metrics: {{ micro_atr_pct: 22.1 }} }},
            llm: {{ cutoff_ms: 1798088400000, run_id: 'r1', status: 'ok',
                    raw_action: 'LIMIT', confidence: 0.62 }},
            guard: {{ evaluated: true, allowed: false, blocks: ['fee_r_above_max'] }},
          }},
          position: {{
            side: 'LONG', qty: 1.0, entry: 100.0,
            orig_sl: 90.0, stop_loss: 101.5, take_profit: 120.0, mark_price: 110.0,
          }},
          lifecycle: {{ nodes: {{ protected: {{ state: 'done' }} }} }},
        }},
      }};
      return {{
        available: true,
        symbols: ['BTCUSDT'],
        sessions: liveSess,
        live_sessions: liveSess,
        paper_sessions: {{}},
        account: {{ running: 1, live_running: 1, paper_running: 0, open_positions: 1, live_equity_usdt: 1000 }},
      }};
    }}
    if (url.startsWith('/api/audits')) {{
      return {{
        rows: [{{
          ts: 1798088400000, exit_ts: 1798092000000, symbol: 'BTCUSDT',
          release: 'llm_live_loop', side: 'LONG', exit_reason: 'be', pnl_r: 0.12,
          actual: true, mode: 'live',
        }}],
      }};
    }}
    if (url.startsWith('/api/live/preflight')) {{
      return {{ ok: true, risk_base_usdt: 1000, risk_pct_effective: 1.0, risk_usdt: 10, qty: 0.1, notional_usdt: 100, entry_ref: 100, stop_loss: 90, take_profit: 120, equity_source: 'snapshot' }};
    }}
    return {{}};
  }}, ({{ els, queryMap, fetchedUrls, win }}) => {{
    const secHtml = els['live-sections'].innerHTML;
    const beHtml = win.BSDash.outcomeBadge('be');

    // BE outcome badge uses teal styling (distinct from TP green and MANUAL gold)
    if (!beHtml.includes('<span class="badge teal">BE</span>')) {{
      throw new Error('BE badge missing or wrong class: ' + beHtml);
    }}
    if (fetchedUrls.some((u) => u.startsWith('/api/audits'))) {{
      throw new Error('/live should not poll /api/audits after removing Recent Actual Audits');
    }}
    // Unrealized R must use orig_sl (90 -> risk=10 -> +1.00R), NOT moved SL (101.5 -> risk=1.5 -> +6.67R)
    if (!secHtml.includes('+1.00R unrl') || secHtml.includes('+6.67R')) {{
      throw new Error('Unrealized R wrong after BE move: ' + secHtml);
    }}
    // Entry dot & BE lock tick & PnL bar stay anchored on orig_sl (90) -> TP (120) scale
    if (!secHtml.includes('class="lane-dot entry" style="left:33.33%"')) {{
      throw new Error('Entry dot missing or not anchored on orig_sl->TP scale: ' + secHtml);
    }}
    if (!secHtml.includes('class="lane-dot be" style="left:38.33%"')) {{
      throw new Error('Protected BE tick missing at moved SL position: ' + secHtml);
    }}
    if (!secHtml.includes('class="lane-seg ok be-locked"')) {{
      throw new Error('BE-locked teal PnL segment missing after BE move: ' + secHtml);
    }}
    // Labels still report actual SL (101.50) and TP (120.00), not lo=100.00
    if (!secHtml.includes('SL 101.50') || !secHtml.includes('TP 120.00')) {{
      throw new Error('SL/TP labels wrong: ' + secHtml);
    }}
    if (!secHtml.includes('guard blocked') || !secHtml.includes('Fee r above max') ||
        !secHtml.includes('Gate · Low volatility') || !secHtml.includes('LLM LIMIT (0.62)')) {{
      throw new Error('pipeline_trace text status missing: ' + secHtml);
    }}

    // Check input listener disables Start when stopped loop still has open position or pending order
    win.__liveSessions.BTCUSDT.running = false;
    win.__liveSessions.BTCUSDT.stopping = false;
    const fakeStartBtn = {{ disabled: false }};
    queryMap['[data-live-action="start"][data-symbol="BTCUSDT"]'] = fakeStartBtn;
    const riskInputEv = {{
      target: {{
        value: '1.0',
        getAttribute: (k) => (k === 'data-live-input' ? 'risk' : k === 'data-symbol' ? 'BTCUSDT' : null),
      }},
    }};
    els['live-sections'].dispatch('input', riskInputEv);
    if (fakeStartBtn.disabled !== true) {{
      throw new Error('Start button was re-enabled despite open position!');
    }}
    win.__liveSessions.BTCUSDT.position = null;
    win.__liveSessions.BTCUSDT.pending = 'ex_pend_1';
    fakeStartBtn.disabled = false;
    els['live-sections'].dispatch('input', riskInputEv);
    if (fakeStartBtn.disabled !== true) {{
      throw new Error('Start button was re-enabled despite pending order!');
    }}
  }});

  // 2. Verify /live no longer triggers noisy /api/live/preflight polling on load
  for (const wantMode of ['paper', 'live']) {{
    const els = {{}};
    const listeners = {{}};
    const fetchedUrls = [];
    function mk(id) {{
      return {{ id, value: '', innerHTML: '', textContent: '', title: '', options: [], addEventListener: () => {{}} }};
    }}
    ['v2-banner','live-mode-bar','live-mode-note','live-updated','live-sections','live-account','live2-actual'].forEach(id => els[id] = mk(id));
    const sandbox = {{
      window: {{ addEventListener: () => {{}}, setInterval: () => 1, clearInterval: () => {{}}, setTimeout, clearTimeout }},
      document: {{
        hidden: false,
        getElementById: (id) => els[id] || null,
        querySelector: () => null,
        querySelectorAll: () => [],
        addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
      }},
      location: {{ pathname: '/live' }},
      localStorage: {{ getItem: () => wantMode, setItem: () => {{}} }},
      fetch: (url) => {{
        fetchedUrls.push(String(url));
        const body = url === '/api/live'
          ? {{ available: true, symbols: ['BTCUSDT'], sessions: {{}}, live_sessions: {{}}, paper_sessions: {{}}, account: {{}} }}
          : {{ rows: [] }};
        return Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify(body)) }});
      }},
      setTimeout, clearTimeout, setInterval: () => 1, clearInterval: () => {{}}, console,
    }};
    const ctx = vm.createContext(sandbox);
    codes.forEach(c => vm.runInContext(c, ctx));
    (listeners['DOMContentLoaded'] || []).forEach(fn => fn());
    await new Promise(r => setTimeout(r, 40));
    const preUrl = fetchedUrls.find(u => u.startsWith('/api/live/preflight'));
    if (preUrl) {{
      throw new Error('Unexpected /api/live/preflight call on /live load: ' + preUrl);
    }}
  }}

  // 3. /decisions page: outcome banner for "be" is NOT styled as "warn"
  {{
    const els = {{}};
    const listeners = {{}};
    const fakeTr = {{ getAttribute: () => 'BTCUSDT|llm_strategy_run:r_be', onclick: null }};
    function mk(id) {{
      return {{ id, value: '', innerHTML: '', textContent: '', options: [], appendChild(o) {{ this.options.push(o); }} }};
    }}
    ['d2-symbol','d2-action','d2-source','d2-refresh','d2-count','d2-body','d2-pager','d2-detail',
     'd2-first','d2-prev','d2-next','d2-last','d2-pagesize'].forEach(id => els[id] = mk(id));
    const sandbox = {{
      window: {{ addEventListener: () => {{}}, setTimeout, clearTimeout }},
      document: {{
        getElementById: (id) => els[id] || null,
        createElement: () => ({{ value: '', textContent: '' }}),
        querySelectorAll: (sel) => (sel === '#d2-body tr[data-dec]' ? [fakeTr] : []),
        addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
      }},
      location: {{ pathname: '/decisions' }},
      fetch: (url) => {{
        let body = {{}};
        if (String(url).startsWith('/api/decisions?')) {{
          body = {{ total: 1, rows: [{{ symbol: 'BTCUSDT', key: 'llm_strategy_run:r_be', action: 'enter', source_stage: 'llm_strategy_run' }}], symbols: ['BTCUSDT'], counts: {{ all: 1, enter: 1, hold: 0 }} }};
        }} else {{
          body = {{
            symbol: 'BTCUSDT', key: 'llm_strategy_run:r_be', ts: 1798088400000,
            source_stage: 'llm_strategy_run', source_action: 'LIMIT', action: 'enter', side: 'LONG',
            selected: {{ order_intent: {{ limit_price: 100, stop_loss: 90, take_profit: 120 }} }},
            llm: {{ run_id: 'r_be', source_action: 'LIMIT', status: 'ok', reference_price: 100 }},
            audit: {{ exit_reason: 'be', pnl_r: 0.12, basis: 'executed_order' }},
          }};
        }}
        return Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify(body)) }});
      }},
      setTimeout, clearTimeout, console,
    }};
    const ctx = vm.createContext(sandbox);
  codes.forEach(c => vm.runInContext(c, ctx));
    (listeners['DOMContentLoaded'] || []).forEach(fn => fn());
    await new Promise(r => setTimeout(r, 30));
    fakeTr.onclick();
    await new Promise(r => setTimeout(r, 30));
    const detHtml = els['d2-detail'].innerHTML;
    if (!detHtml.includes('<span class="badge teal">BE</span>')) {{
      throw new Error('Decision detail missing BE teal badge: ' + detHtml);
    }}
    if (detHtml.includes('notice warn"><span class="badge teal">BE</span>')) {{
      throw new Error('BE outcome banner should NOT have warn class: ' + detHtml);
    }}
  }}
}})().catch(err => {{ console.error(err); process.exit(1); }});
"""
    proc = subprocess.run([NODE, "-e", script], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_tools_js_sel_onchange_does_not_pass_event_as_done_message():
    js_path = ROOT_DIR / "src/dashboard/static/tools.js"
    script = f"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync({str(js_path)!r}, 'utf8');

const els = {{}};
function mk(id) {{
  return {{
    id, value: '', innerHTML: '', textContent: '', disabled: false, selectedIndex: 0,
    options: [],
    appendChild(o) {{ this.options.push(o); if (!this.value) this.value = o.value; }},
    classList: {{ toggle: () => {{}} }},
    getAttribute: () => null,
  }};
}}
['q-symbol','q-entry','q-sl','q-tp','q-risk','q-notice','q-result','q-calc','q-prefill','q-prefill-note',
 'fv-symbol','fv-refresh','fv-notice','fv-body','fv-chart'].forEach(id => els[id] = mk(id));

const sandbox = {{
  window: {{
    BSv2: {{
      getJSON: (url) => {{
        if (url === '/api/bindings') return Promise.resolve({{ symbols: ['BTCUSDT', 'ETHUSDT'] }});
        if (url.startsWith('/api/tools/forecast/chart')) return Promise.resolve({{ bars: [] }});
        if (url.startsWith('/api/tools/forecast')) return Promise.resolve({{ symbol: els['fv-symbol'].value, freshness: {{ is_latest: true }}, targets: [], notices: [] }});
        return Promise.resolve({{}});
      }},
    }},
    BSv2ForecastChart: {{ clear: () => {{}}, render: () => {{}} }},
  }},
  document: {{
    getElementById: (id) => els[id] || null,
    querySelectorAll: () => [],
    createElement: () => ({{ value: '', textContent: '' }}),
  }},
  fetch: () => Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve('{{}}') }}),
  console,
  setTimeout,
}};
vm.runInNewContext(code, sandbox);

setTimeout(() => {{
  els['fv-symbol'].value = 'ETHUSDT';
  // Simulate browser invoking onchange(Event)
  els['fv-symbol'].onchange({{ type: 'change', toString: () => '[object Event]' }});
  setTimeout(() => {{
    if (els['fv-notice'].textContent !== '') {{
      console.error('Expected empty fv-notice after sel.onchange(Event), got:', JSON.stringify(els['fv-notice'].textContent));
      process.exit(1);
    }}
  }}, 30);
}}, 30);
"""
    proc = subprocess.run([NODE, "-e", script], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout


# ── Track 3: Static mtime cache-busting, API fixes, UX/CSS/JS regressions ────

def test_static_url_mtime_cache_busting_and_table_wrap_across_pages(tmp_path, monkeypatch):
    import re

    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    c = TestClient(app)
    routes = ("/overview", "/live", "/decisions", "/audits", "/performance", "/data", "/logs", "/tools")
    for route in routes:
        res = c.get(route)
        assert res.status_code == 200, route
        html = res.text
        # Every /static/*.css or /static/*.js reference must carry a numeric ?v=<mtime>
        refs = re.findall(r'(?:href|src)="(/static/[^"]+\.(?:css|js)[^"]*)"', html)
        assert refs, f"{route}: expected static asset references"
        for ref in refs:
            assert re.search(r"\?v=\d{9,}$", ref), f"{route}: static ref missing mtime cache-buster: {ref}"
        assert "v=2026" not in html, f"{route}: stale hardcoded version query still present"

    # Logs page reflects server data_root
    logs_html = c.get("/logs").text
    assert f"{tmp_path}/logs/app.jsonl" in logs_html

    # All 6+ overflow:hidden table cards wrap <table> inside <div class="table-wrap">
    for route in ("/audits", "/performance", "/data", "/logs"):
        html = c.get(route).text
        assert '<div class="table-wrap"><table class="table">' in html, route
        assert re.search(r'overflow:hidden[^>]*>\s*<table\b', html) is None, f"{route}: unwrapped <table> inside overflow:hidden"


def test_dashboard_css_has_no_undefined_custom_properties():
    import re

    app_css = (ROOT_DIR / "src/dashboard/static/app.css").read_text(encoding="utf-8")
    dash_css = (ROOT_DIR / "src/dashboard/static/dashboard.css").read_text(encoding="utf-8")
    defined = set(re.findall(r"(--[a-zA-Z0-9_-]+)\s*:", app_css + "\n" + dash_css))
    missing = []
    for idx, line in enumerate(dash_css.splitlines(), 1):
        for m in re.finditer(r"var\((--[a-zA-Z0-9_-]+)", line):
            if m.group(1) not in defined:
                missing.append((idx, m.group(1)))
    assert missing == [], f"Undefined CSS vars in dashboard.css: {missing}"


def test_performance_include_single_server_side_and_audit_dedup(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    cfg["data"]["root"] = str(tmp_path)

    # 1. LLM audits: 1 live_loop winning fill, 1 live_loop no_fill, 1 single-run loss, plus duplicate aph copy
    live_win_old = {
        "key": "k_lw_old", "stage": "llm_outcome_audit", "schema": "llm_outcome_audit/v1",
        "symbol": SYMBOL, "ts": TS, "decision_ref": "llm_strategy_run:r_live_1",
        "source_key": "llm_strategy_run:r_live_1", "decision_key": "llm_strategy_run:r_live_1",
        "basis": "llm_counterfactual", "counterfactual": True, "audit_params_hash": "old_aph",
        "transport": {"kind": "live_loop", "mode": "live"},
        "selected": {"release": "llm_live_loop", "strategy": "gemini", "side": "LONG", "order_intent": {"order_type": "limit"}},
        "outcome": {"filled": True, "exit_reason": "tp", "pnl_r": 2.0, "gross_r": 2.1, "fee_r": 0.1, "exit_ts": TS + 900_000},
        "created_at": "2026-12-24T01:00:00Z",
    }
    live_win_new = {
        **live_win_old, "key": "k_lw_new", "audit_params_hash": "new_aph",
        "created_at": "2026-12-25T01:00:00Z",
    }
    live_nofill = {
        "key": "k_lnf", "stage": "llm_outcome_audit", "schema": "llm_outcome_audit/v1",
        "symbol": SYMBOL, "ts": TS + 3_600_000, "decision_ref": "llm_strategy_run:r_live_nf",
        "source_key": "llm_strategy_run:r_live_nf", "decision_key": "llm_strategy_run:r_live_nf",
        "basis": "llm_counterfactual", "counterfactual": True,
        "transport": {"kind": "live_loop", "mode": "live"},
        "selected": {"release": "llm_live_loop", "strategy": "gemini", "side": "LONG", "order_intent": {"order_type": "limit"}},
        "outcome": {"filled": False, "exit_reason": "no_fill", "pnl_r": 0.0, "exit_ts": TS + 7_200_000},
        "created_at": "2026-12-25T02:00:00Z",
    }
    single_loss = {
        "key": "k_single", "stage": "llm_outcome_audit", "schema": "llm_outcome_audit/v1",
        "symbol": SYMBOL, "ts": TS + 7_200_000, "decision_ref": "llm_strategy_run:r_single_1",
        "source_key": "llm_strategy_run:r_single_1", "decision_key": "llm_strategy_run:r_single_1",
        "basis": "llm_counterfactual", "counterfactual": True,
        "transport": {"kind": "api"},
        "selected": {"release": "llm_strategy_v1", "strategy": "gemini", "side": "SHORT", "order_intent": {"order_type": "limit"}},
        "outcome": {"filled": True, "exit_reason": "sl", "pnl_r": -1.0, "gross_r": -0.9, "fee_r": 0.1, "exit_ts": TS + 9_000_000},
        "created_at": "2026-12-25T03:00:00Z",
    }
    artifacts.write_artifact("llm_outcome_audit", SYMBOL, TS, "k_lw_old", live_win_old, cfg)
    artifacts.write_artifact("llm_outcome_audit", SYMBOL, TS, "k_lw_new", live_win_new, cfg)
    artifacts.write_artifact("llm_outcome_audit", SYMBOL, TS + 3_600_000, "k_lnf", live_nofill, cfg)
    artifacts.write_artifact("llm_outcome_audit", SYMBOL, TS + 7_200_000, "k_single", single_loss, cfg)

    # 2. Duplicate actual execution_outcome_audit for same execution_ref (multi-aph)
    for idx, created in enumerate(("2026-12-24T01:00:00Z", "2026-12-25T01:00:00Z")):
        act = {
            "key": f"act_dup_{idx}", "stage": "execution_outcome_audit", "schema": "execution_outcome_audit/v1",
            "symbol": SYMBOL, "ts": TS, "decision_ref": "llm_strategy_run:r_live_1",
            "source_key": "llm_strategy_run:r_live_1", "basis": "executed_order",
            "counterfactual": False, "execution_ref": "ex_dup_1", "owner": "ex_dup_1",
            "selected": {"release": "llm_live_loop", "strategy": "gemini", "side": "LONG"},
            "outcome": {
                "filled": True, "exit_reason": "tp", "pnl_r": 1.5, "gross_r": 1.6, "fee_r": 0.1,
                "qty": 1.0, "net": 15.0, "risk_unit": 10.0, "fee_total": 1.0,
                "exit_ts": TS + 1_800_000, "mode": "live",
            },
            "created_at": created,
        }
        artifacts.write_artifact("execution_outcome_audit", SYMBOL, TS, f"act_dup_{idx}", act, cfg)

    c = TestClient(app)

    # Default basis=llm -> live_loop only (include_single=False): 1 filled win, 1 no_fill, pf=None (NOT 99!)
    p_loop = c.get("/api/performance", params={"basis": "llm", "symbol": SYMBOL}).json()
    assert p_loop["include_single"] is False
    assert p_loop["n"] == 1
    assert p_loop["no_fill_n"] == 1
    assert p_loop["limit_fill_rate"] == 0.5
    assert p_loop["pf"] is None
    assert p_loop["net_r"] == pytest.approx(2.0)

    # include_single=true includes single_loss -> n=2, pf=2.0
    p_all = c.get("/api/performance", params={"basis": "llm", "symbol": SYMBOL, "include_single": "true"}).json()
    assert p_all["include_single"] is True
    assert p_all["n"] == 2
    assert p_all["no_fill_n"] == 1
    assert p_all["pf"] == pytest.approx(2.0)
    assert p_all["net_r"] == pytest.approx(1.0)

    # Actual performance exposes uncapped by_mode_symbol with wins + fee_total
    p_act = c.get("/api/performance", params={"basis": "actual"}).json()
    assert p_act["n"] == 1
    assert p_act["by_mode_symbol"]["live"][SYMBOL]["n"] == 1
    assert p_act["by_mode_symbol"]["live"][SYMBOL]["wins"] == 1
    assert p_act["by_mode_symbol"]["live"][SYMBOL]["net_usdt"] == pytest.approx(15.0)
    assert p_act["by_mode_symbol"]["live"][SYMBOL]["fee_total"] == pytest.approx(1.0)

    # Dedup applied in /api/data, /api/overview, and _live_symbol
    data = c.get("/api/data").json()
    assert data["symbols"][SYMBOL]["decisions"]["llm_outcome_audit"] == 3  # 4 files -> 3 logical keys
    assert data["symbols"][SYMBOL]["decisions"]["execution_outcome_audit"] == 1  # 2 files -> 1 execution_ref
    ov = c.get("/api/overview").json()
    assert ov["per_symbol"][SYMBOL]["actual_count"] == 1
    ls = dashboard_api._live_symbol(SYMBOL, tmp_path)
    assert ls["actual_count"] == 1

    # /api/live/preflight rejects strategy_mode=python
    bad_sm = c.get("/api/live/preflight", params={"symbol": SYMBOL, "strategy_mode": "python"})
    assert bad_sm.status_code == 422


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_track3_frontend_ux_fixes_via_node():
    js_dir = ROOT_DIR / "src/dashboard/static"
    script = f"""
const fs = require('fs');
const vm = require('vm');
const jsDir = {str(js_dir)!r};

function read(name) {{ return fs.readFileSync(jsDir + '/' + name, 'utf8'); }}

function makeEl(id) {{
  const listeners = {{}};
  return {{
    id, value: '', innerHTML: '', textContent: '', title: '', disabled: false, checked: false, hidden: false,
    className: '', options: [], selectedIndex: 0,
    classList: {{ add() {{}}, remove() {{}}, toggle() {{}}, contains() {{ return false; }} }},
    appendChild(o) {{ this.options.push(o); if (o.selected) this.value = o.value; }},
    addEventListener(t, fn) {{ (listeners[t] = listeners[t] || []).push(fn); }},
    querySelectorAll: () => [],
    getAttribute: () => null,
    setAttribute: () => {{}},
  }};
}}

(async () => {{
  // 1. dash_core.js fmtFileTs appends UTC
  {{
    const win = {{ addEventListener: () => {{}} }};
    const ctx = vm.createContext({{ window: win, location: {{ pathname: '/data' }}, fetch: () => Promise.resolve({{ ok: true, text: () => Promise.resolve('{{}}') }}) }});
    vm.runInContext(read('dash_core.js'), ctx);
    const out = win.BSDash.fmtFileTs('20261229T060000Z');
    if (out !== '2026-12-29 06:00 UTC') throw new Error('fmtFileTs expected UTC suffix, got: ' + out);
  }}

  // 2. dash_overview.js: TIMESFM 3.0, dynamic provider/model, mixed-mode ribbon isolation, uncapped by_mode_symbol, 60s/closed-count perf throttle
  {{
    const els = {{}};
    ['v2-banner', 'ov-ribbon', 'ov-flow-stage', 'ov-flow-dock', 'ov-hb-txt', 'ov-hb-dot'].forEach(id => els[id] = makeEl(id));
    const listeners = {{}};
    let pollCb = null;
    const calls = [];
    let closedCnt = 250;
    const win = {{ addEventListener: () => {{}}, setTimeout, clearTimeout, setInterval: (fn, ms) => {{ if (ms === 15000) pollCb = fn; return 1; }}, clearInterval: () => {{}} }};
    const doc = {{
      hidden: false,
      getElementById: (id) => els[id] || null,
      querySelectorAll: () => [],
      addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
    }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/overview' }},
      sessionStorage: {{ getItem: () => 'all', setItem: () => {{}} }},
      setTimeout, clearTimeout,
      setInterval: win.setInterval, clearInterval: () => {{}},
      fetch: (url) => {{
        calls.push(String(url));
        if (String(url) === '/api/live') {{
          const liveSess = {{
            BTCUSDT: {{
              running: true, stopping: false, mode: 'live', started_ts: 1700000000000,
              open_risk_usdt: 10, pending_risk_usdt: 0, notional_usdt: 200,
              ledger_total_closed: closedCnt, ledger_closed: 1,
              mark_price: 110,
              position: {{ side: 'LONG', qty: 1, entry: 100, orig_sl: 90, stop_loss: 90, take_profit: 120, mark_price: 110 }},
            }},
          }};
          const paperSess = {{
            ETHUSDT: {{
              running: true, stopping: false, mode: 'paper', started_ts: 1700000000000,
              open_risk_usdt: 50, pending_risk_usdt: 0, notional_usdt: 500,
              ledger_total_closed: 3, ledger_closed: 3,
              mark_price: 50,
              position: {{ side: 'LONG', qty: 10, entry: 100, orig_sl: 90, stop_loss: 90, take_profit: 120, mark_price: 50 }},
            }},
          }};
          return Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify({{
            available: true,
            bindings: {{ BTCUSDT: {{ strategies: [{{ provider: 'deepseek', model: 'deepseek-reasoner' }}] }} }},
            sessions: Object.assign({{}}, liveSess, paperSess),
            live_sessions: liveSess,
            paper_sessions: paperSess,
            account: {{ live_running: 1, paper_running: 1, live_equity_usdt: 1000, paper_equity_usdt: 5000, open_risk_usdt: 60, notional_usdt: 700, open_positions: 2 }},
          }})) }});
        }}
        return Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify({{
          trades: [{{ symbol: 'BTCUSDT', mode: 'live', pnl_r: 1, net_usdt: 10, fee_total: 0.5 }}],
          by_mode_symbol: {{ live: {{ BTCUSDT: {{ n: 250, wins: 150, net_r: 42.5, net_usdt: 425.0, fee_total: 12.5 }} }} }},
        }})) }});
      }},
      console,
    }});
    vm.runInContext(read('dash_core.js'), ctx);
    vm.runInContext(read('dash_overview.js'), ctx);
    vm.runInContext(read('dashboard.js'), ctx);
    (listeners['DOMContentLoaded'] || []).forEach(fn => fn());
    await new Promise(r => setTimeout(r, 40));

    const stageHtml = els['ov-flow-stage'].innerHTML;
    const ribHtml = els['ov-ribbon'].innerHTML;
    if (!stageHtml.includes('>TIMESFM<') || stageHtml.includes('TIMESFM 2.5')) throw new Error('Expected unified TIMESFM label in overview SVG');
    if (!stageHtml.includes('DEEPSEEK') || !stageHtml.includes('REASONER')) throw new Error('Expected dynamic LLM provider/model in overview SVG');
    if (!ribHtml.includes('+$425.00') || !ribHtml.includes('250 closed')) throw new Error('Expected uncapped by_mode_symbol 250 closed / +$425.00: ' + ribHtml);
    // Mixed mode: ribbon must reflect Live open_risk ($10, 1 open) and Live unreal (+$10), NOT Paper (-$500 / $60 risk / 2 open)
    if (!ribHtml.includes('$10.00') || !ribHtml.includes('1 open') || !ribHtml.includes('+$10.00')) {{
      throw new Error('Mixed mode leaked Paper stats into Live ribbon: ' + ribHtml);
    }}
    const perfCountBefore = calls.filter(u => u.startsWith('/api/performance')).length;
    pollCb(); // 15s poll with unchanged closed counts -> must NOT refetch /api/performance
    await new Promise(r => setTimeout(r, 30));
    const perfCountAfter = calls.filter(u => u.startsWith('/api/performance')).length;
    if (perfCountAfter !== perfCountBefore) throw new Error('Expected /api/performance NOT re-fetched on unchanged 15s poll');
    closedCnt = 251;
    pollCb(); // closed count changed -> MUST refetch /api/performance
    await new Promise(r => setTimeout(r, 30));
    const perfCountChanged = calls.filter(u => u.startsWith('/api/performance')).length;
    if (perfCountChanged !== perfCountBefore + 1) throw new Error('Expected /api/performance re-fetched when closed count changed');
  }}

  // 2a. dash_overview.js: flat symbol in active_stage='llm' must render THINKING without ReferenceError
  {{
    const els = {{}};
    ['v2-banner', 'ov-ribbon', 'ov-flow-stage', 'ov-flow-dock', 'ov-hb-txt', 'ov-hb-dot'].forEach(id => els[id] = makeEl(id));
    const listeners = {{}};
    const win = {{ addEventListener: () => {{}}, setTimeout, clearTimeout, setInterval: () => 1, clearInterval: () => {{}} }};
    const doc = {{
      hidden: false,
      getElementById: (id) => els[id] || null,
      querySelectorAll: () => [],
      addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
    }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/overview' }},
      sessionStorage: {{ getItem: () => 'all', setItem: () => {{}} }},
      setTimeout, clearTimeout,
      setInterval: win.setInterval, clearInterval: () => {{}},
      fetch: (url) => {{
        if (String(url) === '/api/live') {{
          const liveSess = {{
            ZECUSDT: {{
              running: true, stopping: false, mode: 'live', started_ts: 1700000000000,
              open_risk_usdt: 0, pending_risk_usdt: 0, notional_usdt: 0,
              ledger_total_closed: 0, ledger_closed: 0, mark_price: 42.5,
              pipeline_trace: {{ in_flight: true, active_stage: 'llm' }},
            }},
            BTCUSDT: {{
              running: true, stopping: false, mode: 'live', started_ts: 1700000000000,
              open_risk_usdt: 0, pending_risk_usdt: 0, notional_usdt: 0,
              ledger_total_closed: 0, ledger_closed: 0, mark_price: 90000,
              pipeline_trace: {{ in_flight: true, active_stage: 'forecast' }},
            }},
          }};
          return Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify({{
            available: true,
            bindings: {{ ZECUSDT: {{ strategies: [{{ provider: 'gemini', model: 'gemini-flash-lite-latest' }}] }} }},
            sessions: liveSess,
            live_sessions: liveSess,
            paper_sessions: {{}},
            account: {{ live_running: 2, paper_running: 0, live_equity_usdt: 1000, open_risk_usdt: 0, notional_usdt: 0, open_positions: 0 }},
          }})) }});
        }}
        return Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify({{ trades: [], by_mode_symbol: {{}} }})) }});
      }},
      console,
    }});
    vm.runInContext(read('dash_core.js'), ctx);
    vm.runInContext(read('dash_overview_fx.js'), ctx);
    vm.runInContext(read('dash_overview.js'), ctx);
    vm.runInContext(read('dashboard.js'), ctx);
    (listeners['DOMContentLoaded'] || []).forEach(fn => fn());
    await new Promise(r => setTimeout(r, 40));

    if (els['v2-banner'].innerHTML) throw new Error('Unexpected banner during in_flight llm stage: ' + els['v2-banner'].innerHTML);
    const stageHtml = els['ov-flow-stage'].innerHTML;
    if (!stageHtml.includes('THINKING') || !stageHtml.includes('LLM inferring 1h signal')) {{
      throw new Error('Expected THINKING + LLM inferring 1h signal in overview stage during active_stage=llm');
    }}
    if (!String(els['ov-hb-txt'].textContent || '').includes('LLM thinking')) {{
      throw new Error('Expected ov-hb-txt to show LLM thinking, got: ' + els['ov-hb-txt'].textContent);
    }}
  }}

  // 2b. dash_analytics.js: /performance passes include_single=false/true & shows #v2-banner on error; /data renders micro & macro
  {{
    const els = {{}};
    ['v2-banner','p2-symbol','p2-metric','p2-refresh','p2-single-wrap','p2-include-single','p2-basis-badge',
     'p2-kpis','p2-equity','p2-equity-tip','p2-equity-detail','p2-equity-meta','p2-by-symbol','p2-groups','p2-trades'].forEach(id => els[id] = makeEl(id));
    els['p2-metric'].value = 'r';
    const llmBtn = makeEl('btn-llm');
    llmBtn.getAttribute = (k) => k === 'data-p2-basis' ? 'llm' : null;
    const listeners = {{}};
    const perfUrls = [];
    let failPerf = false;
    const win = {{ addEventListener: () => {{}}, setTimeout, clearTimeout }};
    const doc = {{
      getElementById: (id) => els[id] || null,
      createElement: () => ({{ value: '', textContent: '' }}),
      querySelectorAll: (sel) => sel === '#p2-source-pills [data-p2-basis]' ? [llmBtn] : [],
      addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
    }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/performance' }},
      setTimeout, clearTimeout, console,
      fetch: (url) => {{
        perfUrls.push(String(url));
        if (failPerf) return Promise.resolve({{ ok: false, status: 500, text: () => Promise.resolve(JSON.stringify({{ detail: 'perf down' }})) }});
        return Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify({{
          n: 1, net_r: 2.0, gross_r: 2.1, fee_r: 0.1, win_rate: 1.0, pf: null, worst_r: 2.0, max_dd_r: 0,
          avg_r: 2.0, tp_n: 1, be_n: 0, sl_n: 0, manual_n: 0, timeout_n: 0, no_fill_n: 2, limit_fill_rate: 0.33,
          partial_n: 0, one_shot_rate: 0, basis: 'llm', basis_label: 'llm_counterfactual (Live Loop · One-Shot)',
          equity: [], by_symbol: {{}}, by_outcome: {{}}, by_side: {{}}, by_order_type: {{}}, trades: [], symbols: ['BTCUSDT'],
        }})) }});
      }},
    }});
    vm.runInContext(read('dash_core.js'), ctx);
    vm.runInContext(read('dash_analytics.js'), ctx);
    vm.runInContext(read('dashboard.js'), ctx);
    (listeners['DOMContentLoaded'] || []).forEach(fn => fn());
    await new Promise(r => setTimeout(r, 30));
    llmBtn.onclick();
    await new Promise(r => setTimeout(r, 30));
    if (!perfUrls.some(u => u.includes('basis=llm') && u.includes('include_single=false'))) {{
      throw new Error('Expected include_single=false on LLM Audit tab: ' + JSON.stringify(perfUrls));
    }}
    if (els['p2-kpis'].innerHTML.includes('99.00')) throw new Error('PF=99.00 bug still present!');
    if (!els['p2-kpis'].innerHTML.includes('2 no-fill')) throw new Error('Expected server no_fill_n rendered');
    els['p2-include-single'].checked = true;
    els['p2-include-single'].onchange();
    await new Promise(r => setTimeout(r, 30));
    if (!perfUrls.some(u => u.includes('basis=llm') && u.includes('include_single=true'))) {{
      throw new Error('Expected include_single=true when checkbox checked: ' + JSON.stringify(perfUrls));
    }}
    failPerf = true;
    await els['p2-refresh'].onclick();
    if (!els['v2-banner'].innerHTML.includes('perf down')) throw new Error('Expected #v2-banner error on /performance failure');
  }}

  // 2c. dash_analytics.js /data renders BOTH raw_last_micro and raw_last_macro
  {{
    const els = {{}};
    ['v2-banner','data2-profile','data2-instruments','data2-symbols'].forEach(id => els[id] = makeEl(id));
    const listeners = {{}};
    const win = {{ addEventListener: () => {{}}, setTimeout, clearTimeout }};
    const doc = {{
      getElementById: (id) => els[id] || null,
      addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
    }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/data' }},
      setTimeout, clearTimeout, console,
      fetch: () => Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify({{
        profile: {{ id: '15m_1h', micro: '15m', macro: '1h' }},
        runtime: {{}}, instruments: {{}}, bindings: {{}},
        symbols: {{ BTCUSDT: {{ raw_last_micro: 1798088400000, raw_last_macro: 1798084800000, observations: 10, forecast: {{ targets_ready: 4, targets_total: 4 }}, decisions: {{}}, ledger: {{}} }} }},
      }})) }}),
    }});
    vm.runInContext(read('dash_core.js'), ctx);
    vm.runInContext(read('dash_analytics.js'), ctx);
    vm.runInContext(read('dashboard.js'), ctx);
    (listeners['DOMContentLoaded'] || []).forEach(fn => fn());
    await new Promise(r => setTimeout(r, 30));
    const symHtml = els['data2-symbols'].innerHTML;
    if (!symHtml.includes('15m:') || !symHtml.includes('1h:')) {{
      throw new Error('Expected both 15m and 1h timestamps on /data, got: ' + symHtml);
    }}
  }}

  // 3. dash_views.js: /audits?symbol=BTCUSDT still populates all symbols + shows #v2-banner on error
  {{
    const els = {{}};
    ['v2-banner', 'a2-symbol', 'a2-outcome', 'a2-basis', 'a2-refresh', 'a2-run', 'a2-note', 'a2-body', 'a2-detail'].forEach(id => els[id] = makeEl(id));
    els['a2-symbol'].appendChild({{ value: '', textContent: 'All' }});
    els['a2-basis'].value = 'all';
    const listeners = {{}};
    let shouldFail = false;
    const win = {{ addEventListener: () => {{}}, setTimeout, clearTimeout }};
    const doc = {{
      getElementById: (id) => els[id] || null,
      createElement: () => ({{ value: '', textContent: '', selected: false }}),
      querySelectorAll: () => [],
      addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
    }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/audits', search: '?symbol=BTCUSDT' }},
      URLSearchParams, setTimeout, clearTimeout, console,
      fetch: () => shouldFail
        ? Promise.resolve({{ ok: false, status: 500, text: () => Promise.resolve(JSON.stringify({{ detail: 'boom' }})) }})
        : Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify({{ rows: [], symbols: ['BTCUSDT', 'ETHUSDT', 'SOLUSDT'] }})) }}),
    }});
    vm.runInContext(read('dash_core.js'), ctx);
    vm.runInContext(read('dash_views.js'), ctx);
    vm.runInContext(read('dashboard.js'), ctx);
    (listeners['DOMContentLoaded'] || []).forEach(fn => fn());
    await new Promise(r => setTimeout(r, 30));
    const vals = els['a2-symbol'].options.map(o => o.value);
    if (!vals.includes('ETHUSDT') || !vals.includes('SOLUSDT')) throw new Error('Expected all symbols populated on /audits?symbol=BTCUSDT, got: ' + JSON.stringify(vals));
    shouldFail = true;
    await els['a2-refresh'].onclick();
    if (!els['v2-banner'].innerHTML.includes('boom')) throw new Error('Expected #v2-banner error on /audits failure');
  }}

  // 4. dashboard.js /logs: server-side filtering sends level/window/hide_noisy params + All chip active by default
  {{
    const els = {{}};
    ['v2-banner', 'lg-window', 'lg-level', 'lg-symbol', 'lg-q', 'lg-hide-noisy', 'lg-chips', 'lg-kpis', 'lg-count', 'lg-body', 'lg-pager', 'lg-refresh', 'lg-auto', 'lg-table-card',
     'lg-first', 'lg-prev', 'lg-next', 'lg-last', 'lg-pagesize'].forEach(id => els[id] = makeEl(id));
    els['lg-window'].value = '60';
    const listeners = {{}};
    const logFetches = [];
    const nowIso = new Date().toISOString();
    const win = {{ addEventListener: () => {{}}, setTimeout, clearTimeout, setInterval: () => 1, clearInterval: () => {{}} }};
    const doc = {{
      hidden: false,
      getElementById: (id) => els[id] || null,
      createElement: () => ({{ value: '', textContent: '' }}),
      querySelector: () => null,
      querySelectorAll: () => [],
      addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
    }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/logs', search: '' }},
      URLSearchParams, setTimeout, clearTimeout, setInterval: () => 1, clearInterval: () => {{}}, console,
      fetch: (url) => {{
        if (String(url).startsWith('/api/logs')) logFetches.push(String(url));
        const body = String(url).startsWith('/api/logs')
          ? {{
              logs: [{{ ts: nowIso, level: 'info', component: 'live', symbol: 'BTCUSDT', event: 'tick', message: 'ok' }}],
              total: 1, window_counts: {{ total: 1, errors: 0, warnings: 0 }}, component_counts: {{ live: 1 }},
              symbols: ['BTCUSDT'], last_ts: nowIso,
            }}
          : {{ symbols: ['BTCUSDT'] }};
        return Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify(body)) }});
      }},
    }});
    vm.runInContext(read('dash_core.js'), ctx);
    vm.runInContext(read('dashboard.js'), ctx);
    (listeners['DOMContentLoaded'] || []).forEach(fn => fn());
    await new Promise(r => setTimeout(r, 40));
    if (logFetches.length !== 1) throw new Error('Expected 1 initial /api/logs fetch, got ' + logFetches.length);
    if (!logFetches[0].includes('limit=100')) throw new Error('Expected paginated limit=100, got: ' + logFetches[0]);
    if (!els['lg-chips'].innerHTML.includes('class="chip on" data-comp=""')) throw new Error('Expected All chip active by default: ' + els['lg-chips'].innerHTML);
    els['lg-level'].value = 'error';
    await els['lg-level'].onchange();
    if (logFetches.length !== 2 || !logFetches[1].includes('level=error')) throw new Error('Level filter SHOULD query server-side level=error, got: ' + JSON.stringify(logFetches));
    els['lg-window'].value = '360';
    await els['lg-window'].onchange();
    if (logFetches.length !== 3 || !logFetches[2].includes('window=360')) throw new Error('Window change SHOULD refetch /api/logs with window=360');
  }}

  // 5. dash_live.js: stopped session edits NOT clobbered by 15s poll
  {{
    const els = {{}};
    ['v2-banner', 'live-mode-bar', 'live-mode-note', 'live-updated', 'live-sections', 'live-account', 'live-batch-bar'].forEach(id => els[id] = makeEl(id));
    const listeners = {{}};
    let pollCb = null;
    const win = {{ addEventListener: () => {{}}, confirm: () => true, setTimeout, clearTimeout, setInterval: (fn, ms) => {{ if (ms === 15000) pollCb = fn; return 1; }}, clearInterval: () => {{}} }};
    const doc = {{
      hidden: false, activeElement: null,
      getElementById: (id) => els[id] || null,
      querySelector: () => null, querySelectorAll: () => [],
      addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
    }};
    const inputHandlers = [];
    els['live-sections'].addEventListener = (t, fn) => {{ if (t === 'input') inputHandlers.push(fn); }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/live', hash: '' }},
      localStorage: {{ getItem: () => 'paper', setItem: () => {{}} }},
      setTimeout, clearTimeout, setInterval: win.setInterval, clearInterval: () => {{}}, console,
      fetch: () => Promise.resolve({{ ok: true, status: 200, text: () => Promise.resolve(JSON.stringify({{
        available: true, symbols: ['BTCUSDT'],
        sessions: {{ BTCUSDT: {{ running: false, stopping: false, mode: 'paper', risk_pct_override: 1.0, cap_usdt: 500 }} }},
        live_sessions: {{}}, paper_sessions: {{}},
        presets: {{ symbols: {{ BTCUSDT: {{ risk_pct: 1.0, cap_usdt: 500, enabled: true }} }} }},
        account: {{}},
      }})) }}),
    }});
    vm.runInContext(read('dash_core.js'), ctx);
    vm.runInContext(read('dash_live.js'), ctx);
    vm.runInContext(read('dashboard.js'), ctx);
    (listeners['DOMContentLoaded'] || []).forEach(fn => fn());
    await new Promise(r => setTimeout(r, 40));
    inputHandlers.forEach(fn => fn({{ target: {{ value: '2.5', getAttribute: (k) => k === 'data-live-input' ? 'risk' : 'BTCUSDT' }} }}));
    await pollCb();
    if (!els['live-sections'].innerHTML.includes('value="2.5"')) {{
      throw new Error('Stopped session Risk % edit was clobbered by 15s poll!');
    }}
  }}

  // 6. shell.js + tools.js + llm_strategy.js share 1 /api/bindings fetch + data-label on tables
  {{
    const els = {{}};
    ['q-symbol','q-entry','q-sl','q-tp','q-risk','q-notice','q-result','q-calc','q-prefill','q-prefill-note',
     'fv-symbol','fv-refresh','fv-notice','fv-body','fv-chart',
     'ls-symbol','ls-channel','ls-risk','ls-cap','ls-run','ls-notice','ls-result','ls-chat'].forEach(id => els[id] = makeEl(id));
    let bindingsFetches = 0;
    const win = {{ addEventListener: () => {{}}, setTimeout, clearTimeout, setInterval: () => 1, clearInterval: () => {{}}, BSv2ForecastChart: {{ clear: () => {{}}, render: () => {{}} }} }};
    const doc = {{
      body: {{ appendChild: () => {{}} }},
      getElementById: (id) => els[id] || null,
      createElement: () => ({{ value: '', textContent: '', style: {{}}, setAttribute: () => {{}} }}),
      querySelectorAll: () => [],
      addEventListener: () => {{}},
    }};
    const ctx = vm.createContext({{
      window: win, document: doc, location: {{ pathname: '/tools' }},
      setTimeout, clearTimeout, console,
      fetch: (url) => {{
        const u = String(url);
        if (u === '/api/bindings') bindingsFetches += 1;
        let payload = {{}};
        if (u === '/api/bindings') payload = {{ symbols: ['BTCUSDT'] }};
        else if (u.startsWith('/api/tools/forecast/chart')) payload = {{ bars: [] }};
        else if (u.startsWith('/api/tools/forecast')) payload = {{ symbol: 'BTCUSDT', freshness: {{ is_latest: true }}, targets: [{{ label: '24h range', available: true, display: {{ q10: 1, q50: 2, q90: 3, unit: 'high_low_span_pct' }}, research: {{}} }}], notices: [] }};
        else if (u.startsWith('/api/tools/llm-strategy/latest')) payload = {{ record: null }};
        return Promise.resolve({{ ok: true, status: 200, json: () => Promise.resolve(payload), text: () => Promise.resolve(JSON.stringify(payload)) }});
      }},
    }});
    vm.runInContext(read('shell.js'), ctx);
    vm.runInContext(read('tools.js'), ctx);
    vm.runInContext(read('llm_strategy.js'), ctx);
    await new Promise(r => setTimeout(r, 50));
    if (bindingsFetches !== 1) throw new Error('Expected 1 shared /api/bindings fetch on /tools, got ' + bindingsFetches);
    if (!els['fv-body'].innerHTML.includes('data-label="低 q10"')) throw new Error('Missing data-label on tools.js forecast table');
  }}
}})().catch(err => {{ console.error(err); process.exit(1); }});
"""
    proc = subprocess.run([NODE, "-e", script], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
