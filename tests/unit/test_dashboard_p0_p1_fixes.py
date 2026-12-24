"""Regression tests for Dashboard, Notifications, and Logging P0/P1/P2 fixes."""
from __future__ import annotations

import asyncio
import contextlib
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


# ── P1-14: Quiet high-frequency GETs + 10-file log rotation ──────────────────

def test_log_api_flow_skips_fast_2xx_quiet_gets_but_logs_errors_and_slow(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path / "logs")
    c = TestClient(app)

    for path in ("/api/meta", "/api/bindings", "/api/live", "/api/audits"):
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


# ── P1-17: Preflight strategy_mode + paper_live audits in _audit_map & /data ─

def test_live_preflight_respects_llm_strategy_mode(tmp_path, monkeypatch):
    import json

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
    hold_rec = _llm_rec(
        "run_live_hold",
        action="HOLD",
        ts=TS,
        transport_kind="live_loop",
        ref_price=3605.0,
    )
    run_dir = tmp_path / SYMBOL / "llm_strategy_run"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / f"{TS - 3_600_000}_run_live_pre.json").write_text(json.dumps(live_rec), encoding="utf-8")
    (run_dir / f"{TS}_run_live_hold.json").write_text(json.dumps(hold_rec), encoding="utf-8")

    c = TestClient(app)
    res = c.get(
        "/api/live/preflight",
        params={"symbol": SYMBOL, "strategy_mode": "llm", "risk_pct": 1.0, "balance_usdt": 1000},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True, body
    assert body["strategy_mode"] == "llm"
    assert body["decision_ref"] == "llm_strategy_run:run_live_pre"
    assert body["current_action"] == "hold"
    assert body["order_type"] == "limit"
    assert body["limit_price"] == 3580.0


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

    # Write a research counterfactual audit on the same key -> paper_live must beat research
    res_audit = {
        "key": "a_res",
        "stage": "portfolio_outcome_audit",
        "schema": "portfolio_outcome_audit/v1",
        "symbol": SYMBOL,
        "ts": TS,
        "source_stage": "llm_strategy_run",
        "source_key": key_ok,
        "decision_key": key_ok,
        "basis": "selected_decision",
        "counterfactual": True,
        "execution_ref": None,
        "selected": {"release": "llm_live_loop", "strategy": "gemini", "side": "LONG"},
        "outcome": {"exit_reason": "sl", "pnl_r": -1.0, "exit_ts": TS + 1_800_000},
    }
    artifacts.write_artifact("portfolio_outcome_audit", SYMBOL, TS, "a_res", res_audit, cfg)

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
