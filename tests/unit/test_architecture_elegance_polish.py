"""Unit tests for the 5 architectural elegance & flexibility improvements:

1. Unified YAML config (`light_gate` + `hard_guard` in `config/llm_strategy.yaml`).
2. Dynamic forecast 1h templates + archived research fallback.
3. Decomposed execution submodules (`stablecoin_fx`, `exit_classifier`, `one_shot_manager`, `live_snapshot`).
4. Persistent TimesFM warm worker IPC & automatic one-shot fallback.
5. Persistent Live Session Presets + Start All / Stop All API endpoints.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.dashboard.api import common as dashboard_common
from src.dashboard.api import live_routes as dashboard_live_routes
from src.dashboard.server import app
from src.execution import exit_classifier, live_presets, stablecoin_fx
from src.pipeline.forecast import contract as fc_contract
from src.pipeline.forecast import view as fc_view
from src.pipeline.forecast.warm_worker import WarmForecastWorker, WarmWorkerError
from src.pipeline.llm_strategy import light_gate, live_decision, validation


# ── 1. YAML Single Source of Truth: light_gate & hard_guard ─────────────────
def test_yaml_loads_light_gate_and_hard_guard_defaults():
    lg = light_gate.load_light_gate_config()
    assert lg.min_micro_atr_pct == 30.0
    assert lg.cooldown_macro_bars == 2.0
    assert lg.hold_cooldown_macro_bars == 2.0
    assert lg.hold_fresh_event_bypass is True
    assert lg.enable_positioning_extreme is False

    hg = validation.load_hard_guard_config()
    assert hg.max_fee_r == 0.25
    assert hg.min_rr_gross == 1.0


def test_yaml_custom_overrides_and_validation(tmp_path, monkeypatch):
    cfg_file = tmp_path / "llm_strategy.yaml"
    cfg_file.write_text(
        """
schema: 1
light_gate:
  min_micro_atr_pct: 42.5
  cooldown_macro_bars: 6.0
  hold_cooldown_macro_bars: 3.0
  hold_fresh_event_bypass: false
hard_guard:
  max_fee_r: 0.15
  min_rr_gross: 1.5
""".strip(),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "src.pipeline.llm_strategy.contract.resolve_project_root",
        lambda: str(tmp_path),
    )
    lg = light_gate.load_light_gate_config("llm_strategy.yaml")
    assert lg.min_micro_atr_pct == 42.5
    assert lg.cooldown_macro_bars == 6.0
    assert lg.hold_cooldown_macro_bars == 3.0
    assert lg.hold_fresh_event_bypass is False

    hg = validation.load_hard_guard_config("llm_strategy.yaml")
    assert hg.max_fee_r == 0.15
    assert hg.min_rr_gross == 1.5

    # Invalid values must fail closed
    bad = tmp_path / "bad.yaml"
    bad.write_text("schema: 1\nhard_guard:\n  max_fee_r: -0.1\n  min_rr_gross: 1.0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        validation.load_hard_guard_config("bad.yaml")


# ── 2. Dynamic Forecast Input Templates + Archive Fallback ──────────────────
def test_dynamic_forecast_template_synthesizes_new_symbol_without_yaml(monkeypatch):
    monkeypatch.setattr("src.pipeline.symbol_config.all_symbols", lambda: ["BTCUSDT", "DOGEUSDT"])
    specs = fc_contract.standard_forecast_spec_ids("DOGEUSDT")
    assert len(specs) == 4
    for tid, sid in specs.items():
        spec = fc_contract.load_forecast_input_spec(sid)
        assert spec.id == sid
        assert spec.target_symbol == "DOGEUSDT"
        assert spec.interval == "1h"
        assert spec.context_bars == 1024
        assert spec.horizon_steps in (24, 72)

    assert "DOGEUSDT" in fc_view.supported_symbols()
    summary = fc_view._summary_for("DOGEUSDT")
    assert summary["scope"]["symbol"] == "DOGEUSDT"
    assert set(summary["targets"].keys()) == {"range_24h", "range_72h", "volatility_24h", "volatility_72h"}


def test_archived_historical_research_spec_still_loads():
    spec = fc_contract.load_forecast_input_spec("btc_log_close_1h_t1024_h72_v1")
    assert spec.target_symbol == "BTCUSDT"
    assert spec.transform == "ln_close_v1"


# ── 3. Decomposed Execution Submodules ──────────────────────────────────────
def test_stablecoin_fx_and_exit_classifier_standalone():
    fake_client = SimpleNamespace(get_ticker_price=lambda pair: 0.9990 if pair == "FDUSDUSDT" else 0.0)
    fx, cache = stablecoin_fx.resolve_fx_rate(
        client=fake_client,
        market_symbol="BTCUSDT",
        exec_symbol="BTCFDUSD",
        is_cross_quote=True,
        max_depeg_pct=0.5,
        fx_cache=None,
        strict=True,
    )
    assert fx == pytest.approx(0.9990)
    assert cache is not None
    assert stablecoin_fx.to_exec_price(99.9, fx, is_cross_quote=True) == pytest.approx(100.0)
    assert stablecoin_fx.from_exec_price(100.0, fx, is_cross_quote=True) == pytest.approx(99.9)

    # Exit classifier excludes explicit partial_order_id when classifying remaining leg
    rows = [
        {"orderId": "101", "price": "110.0", "qty": "0.7", "time": 2000},
        {"orderId": "102", "price": "101.5", "qty": "0.3", "time": 2500},
    ]
    reason = exit_classifier.classify_exit_reason(
        rows,
        side="LONG",
        entry=100.0,
        sl=101.5,
        tp=120.0,
        exit_price=107.45,
        round_exit_price_fn=lambda v, _s: v,
        partial_done=True,
        partial_order_id="101",
    )
    assert reason == "be"


# ── 4. Persistent TimesFM Warm Worker IPC + Fallback ────────────────────────
def test_warm_worker_ping_and_clean_shutdown(tmp_path):
    worker = WarmForecastWorker(sys.executable, str(tmp_path), idle_timeout=30)
    try:
        pong = worker.request({"cmd": "ping"}, timeout_seconds=15.0)
        assert pong["ok"] is True
        assert pong["status"] == "pong"
        assert pong["cached_models"] == 0
    finally:
        worker.close()
    assert worker._proc is None


def test_refresh_forecast_subprocess_falls_back_on_warm_worker_error(tmp_path, monkeypatch):
    cfg = {"data": {"root": str(tmp_path)}}
    called = []

    monkeypatch.setattr("src.pipeline.forecast.ondemand.forecast_python", lambda: sys.executable)
    monkeypatch.setattr(
        "src.pipeline.forecast.view.build_forecast_tool_view",
        lambda sym, c: {"freshness": {"is_latest": False}},
    )

    def broken_warm(*args, **kwargs):
        raise WarmWorkerError("simulated worker crash")

    monkeypatch.setattr("src.pipeline.forecast.warm_worker.refresh_via_warm_worker", broken_warm)

    def fake_run(cmd, **kwargs):
        called.append(cmd)
        return SimpleNamespace(returncode=0, stdout='{"status":"ok"}', stderr="")

    # Trigger warm path by making _REAL_SUBPROCESS_RUN match our fake_run
    monkeypatch.setattr(live_decision.subprocess, "run", fake_run)
    monkeypatch.setattr(live_decision, "_REAL_SUBPROCESS_RUN", fake_run)

    res = live_decision._refresh_forecast_subprocess("BTCUSDT", cfg)
    assert res["status"] == "refreshed"
    assert res["worker"] == "oneshot"
    assert len(called) == 1
    assert "src.stages.forecast" in called[0]


# ── 5. Live Session Presets + Start All / Stop All API ──────────────────────
def test_live_presets_and_batch_start_stop_api(tmp_path, monkeypatch):
    cfg = {"data": {"root": str(tmp_path)}}
    monkeypatch.setattr(dashboard_live_routes, "load_system_config", lambda: cfg)
    monkeypatch.setattr(dashboard_common, "load_system_config", lambda: cfg)
    monkeypatch.setattr(dashboard_common, "_symbols", lambda: ["BTCUSDT", "ETHUSDT"])
    monkeypatch.setattr(live_presets, "load_system_config", lambda: cfg)

    client = TestClient(app)

    # Default presets
    r0 = client.get("/api/live/presets")
    assert r0.status_code == 200
    d0 = r0.json()
    assert d0["symbols"]["BTCUSDT"]["cap_usdt"] == 1000.0
    assert d0["symbols"]["ETHUSDT"]["risk_pct"] == 1.0

    # Save custom presets
    r1 = client.post(
        "/api/live/presets",
        json={
            "symbols": {
                "BTCUSDT": {"cap_usdt": 1200.0, "risk_pct": 0.8, "strategy_mode": "llm"},
                "ETHUSDT": {"cap_usdt": 800.0, "risk_pct": 1.0, "strategy_mode": "llm"},
            }
        },
    )
    assert r1.status_code == 200
    assert r1.json()["symbols"]["BTCUSDT"]["cap_usdt"] == 1200.0
    assert (tmp_path / "live_presets.json").is_file()

    # Batch start-all in paper mode (skips already-running symbol)
    started_calls = []

    def fake_start_paper(sym, *, risk_pct_override=None, cap_usdt=None, equity_usdt=1000.0, strategy_mode="llm"):
        started_calls.append((sym, risk_pct_override, cap_usdt, strategy_mode))
        return SimpleNamespace(status=lambda: {"run_id": f"r_{sym}", "running": True})

    monkeypatch.setattr(dashboard_live_routes, "start_paper_live", fake_start_paper)
    monkeypatch.setattr(dashboard_live_routes, "live_status", lambda: {})
    monkeypatch.setattr(
        dashboard_live_routes,
        "paper_status",
        lambda: {"ETHUSDT": {"running": True, "mode": "paper"}},
    )

    r2 = client.post("/api/live/start-all", json={"mode": "paper"})
    assert r2.status_code == 200
    b2 = r2.json()
    assert [x["symbol"] for x in b2["started"]] == ["BTCUSDT"]
    assert [x["symbol"] for x in b2["skipped"]] == ["ETHUSDT"]
    assert started_calls == [("BTCUSDT", 0.8, 1200.0, "llm")]

    # Batch stop-all
    stopped_calls = []
    monkeypatch.setattr(dashboard_live_routes, "stop_live", lambda sym: (stopped_calls.append(sym) or True))
    r3 = client.post("/api/live/stop-all", json={})
    assert r3.status_code == 200
    assert r3.json()["stopped"] == ["ETHUSDT"]
    assert stopped_calls == ["ETHUSDT"]


def test_named_multi_presets_save_select_delete_and_start_all(tmp_path, monkeypatch):
    cfg = {"data": {"root": str(tmp_path)}}
    monkeypatch.setattr(dashboard_live_routes, "load_system_config", lambda: cfg)
    monkeypatch.setattr(dashboard_common, "load_system_config", lambda: cfg)
    monkeypatch.setattr(dashboard_common, "_symbols", lambda: ["BTCUSDT", "ETHUSDT"])
    monkeypatch.setattr(live_presets, "load_system_config", lambda: cfg)

    client = TestClient(app)

    # Save a custom named preset
    r_save = client.post(
        "/api/live/presets",
        json={
            "name": "conservative_600",
            "symbols": {
                "BTCUSDT": {"cap_usdt": 600.0, "risk_pct": 0.5, "strategy_mode": "llm"},
                "ETHUSDT": {"cap_usdt": 600.0, "risk_pct": 0.5, "strategy_mode": "llm"},
            },
        },
    )
    assert r_save.status_code == 200
    d_save = r_save.json()
    assert d_save["active_preset"] == "conservative_600"
    assert d_save["preset_names"] == ["default", "conservative_600"]
    assert d_save["symbols"]["BTCUSDT"]["cap_usdt"] == 600.0

    # Switch back to default preset
    r_sel = client.post("/api/live/presets/select", json={"name": "default"})
    assert r_sel.status_code == 200
    assert r_sel.json()["active_preset"] == "default"
    assert r_sel.json()["symbols"]["BTCUSDT"]["cap_usdt"] == 1000.0

    # Start-all targeting explicit named preset
    started = []

    def fake_start_paper(sym, *, risk_pct_override=None, cap_usdt=None, equity_usdt=1000.0, strategy_mode="llm"):
        started.append((sym, cap_usdt, risk_pct_override))
        return SimpleNamespace(status=lambda: {"run_id": f"r_{sym}", "running": True})

    monkeypatch.setattr(dashboard_live_routes, "start_paper_live", fake_start_paper)
    monkeypatch.setattr(dashboard_live_routes, "live_status", lambda: {})
    monkeypatch.setattr(dashboard_live_routes, "paper_status", lambda: {})
    r_go = client.post("/api/live/start-all", json={"mode": "paper", "preset": "conservative_600"})
    assert r_go.status_code == 200
    assert started == [("BTCUSDT", 600.0, 0.5), ("ETHUSDT", 600.0, 0.5)]

    # Cannot delete built-in default preset
    r_bad = client.delete("/api/live/presets/default")
    assert r_bad.status_code == 400

    # Delete custom named preset succeeds
    r_del = client.delete("/api/live/presets/conservative_600")
    assert r_del.status_code == 200
    assert r_del.json()["preset_names"] == ["default"]
    assert r_del.json()["active_preset"] == "default"

    # Disable ETHUSDT: persisted cleanly, blocked if running, and skipped by start-all
    r_dis = client.post("/api/live/presets", json={"symbols": {"ETHUSDT": {"enabled": False}}})
    assert r_dis.status_code == 200
    assert r_dis.json()["symbols"]["ETHUSDT"]["enabled"] is False
    assert r_dis.json()["symbols"]["BTCUSDT"]["enabled"] is True

    started.clear()
    r_start = client.post("/api/live/start-all", json={"mode": "paper"})
    assert r_start.status_code == 200
    assert [s[0] for s in started] == ["BTCUSDT"]
    assert any(x["symbol"] == "ETHUSDT" and x["reason"] == "disabled" for x in r_start.json()["skipped"])

    # Guard: cannot disable a running symbol
    monkeypatch.setattr(dashboard_live_routes, "live_status", lambda: {"BTCUSDT": {"running": True}})
    r_blk = client.post("/api/live/presets", json={"symbols": {"BTCUSDT": {"enabled": False}}})
    assert r_blk.status_code == 400
    assert "before disabling BTCUSDT" in r_blk.json()["detail"]


def test_architecture_hygiene_invariants():
    root = Path(__file__).resolve().parents[2]
    # 1. Single canonical accepts_kwarg helper (zero duplicated `_accepts_kwarg` defs)
    dup_kwarg = [
        p for p in (root / "src").rglob("*.py")
        if "def _accepts_kwarg(" in p.read_text(encoding="utf-8")
    ]
    assert dup_kwarg == [], f"duplicated _accepts_kwarg found in: {dup_kwarg}"

    # 2. Zero reverse `_d()` circular-import helpers in dashboard API
    rev_d = [
        p for p in (root / "src/dashboard/api").glob("*.py")
        if "def _d(" in p.read_text(encoding="utf-8")
    ]
    assert rev_d == [], f"reverse _d() helper found in: {rev_d}"

    # 3. Convention-based capability summary discovery (no hardcoded BTC/XAUT dict)
    assert fc_view._capability_summary_path("BTCUSDT") is not None
    assert fc_view._capability_summary_path("XAUTUSDT") is not None

    # 4. Dashboard JS module boundary hygiene: every `var x = C.x` import must exist on BSDash
    import re
    core_src = (root / "src/dashboard/static/dash_core.js").read_text(encoding="utf-8")
    m_exp = re.search(r"window\.BSDash\s*=\s*\{(.*?)\};", core_src, re.S)
    assert m_exp is not None
    exported = set(re.findall(r"([A-Za-z_$][\w$]*)\s*:", m_exp.group(1)))
    assert {"humanizeCode", "strategyChecks", "api", "esc", "fmtTs"}.issubset(exported)
    for mod in ("dash_views.js", "dash_analytics.js", "dash_live.js", "dashboard.js"):
        msrc = (root / "src/dashboard/static" / mod).read_text(encoding="utf-8")
        used_c = set(re.findall(r"\bC\.([A-Za-z_$][\w$]*)\b", msrc))
        missing = used_c - exported
        assert not missing, f"{mod} imports missing BSDash symbols: {missing}"

    # 5. Zero undefined names (NameError traps) across all of src/ when pyflakes is available
    import shutil
    import subprocess
    if shutil.which("pyflakes"):
        res = subprocess.run(["pyflakes", str(root / "src")], capture_output=True, text=True, check=False)
        undef = [
            line for line in (res.stdout + "\n" + res.stderr).splitlines()
            if "undefined name" in line
        ]
        assert undef == [], f"undefined names in src/: {undef}"


def test_tools_forecast_refresh_warm_worker_path_loads_system_config(monkeypatch):
    """Regression test: POST /api/tools/forecast/refresh warm-worker branch must not NameError."""
    from src.dashboard.api import tools as tools_api
    from src.pipeline.forecast import ondemand as fc_ondemand
    from src.pipeline.forecast import view as fc_view_mod
    from src.pipeline.forecast import warm_worker as fc_warm

    calls = []
    stale_view = {"symbol": "BTCUSDT", "freshness": {"is_latest": False, "latest_1h_bar_ts_ms": 0}}
    fresh_view = {"symbol": "BTCUSDT", "freshness": {"is_latest": True, "latest_1h_bar_ts_ms": 1}}
    seq = iter([stale_view, stale_view, fresh_view])

    monkeypatch.setattr(fc_view_mod, "supported_symbols", lambda: ["BTCUSDT"])
    monkeypatch.setattr(fc_view_mod, "build_forecast_tool_view", lambda sym: next(seq))
    monkeypatch.setattr(fc_ondemand, "forecast_python", lambda: "/fake/venv/python")
    monkeypatch.setattr(tools_api, "_tools_warm_refresh_enabled", lambda: True)

    def fake_warm(sym, cfg, *, python_bin, fetch=False, timeout_seconds=600):
        calls.append((sym, isinstance(cfg, dict), python_bin, fetch))
        return {"symbol": sym, "ok": True}

    monkeypatch.setattr(fc_warm, "refresh_via_warm_worker", fake_warm)
    client = TestClient(app)
    resp = client.post("/api/tools/forecast/refresh", params={"symbol": "BTCUSDT", "fetch": "true"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "refreshed"
    assert calls == [("BTCUSDT", True, "/fake/venv/python", True)]
    assert fc_view._capability_summary_path("ZECUSDT") is None
