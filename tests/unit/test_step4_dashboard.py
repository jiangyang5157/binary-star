"""Step4 dashboard API/page smoke: bindings, decisions, audits, performance, data, live placeholder."""
from __future__ import annotations

from fastapi.testclient import TestClient

from src.dashboard.server import app
from src.pipeline.data import load_system_config
from src.store import artifacts


def _setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    ts = 1796052600000
    sel = {"release": "ema_macro_trend_xaut_v1", "strategy": "ema_trend", "priority": 10,
           "branch": "ema_trend", "side": "short", "decision_key": "ckey",
           "read_mode": "none", "read_used": False,
           "order_intent": {"entry": 3600.0, "stop_loss": 3612.0, "take_profit": 3576.0, "order_type": "market"}}
    pdec = {"stage": "portfolio_decision", "schema": "portfolio_decision/v1", "stateless": True,
            "key": "pkey", "symbol": "XAUTUSDT", "ts": ts, "selected": sel,
            "candidates": [dict(sel, decision={"action": "enter", "side": "short", "order_intent": sel["order_intent"]},
                                 strategy_hash="s", risk_hash="r", decision_key="ckey")],
            "suppressed_by_priority": [], "created_at": "2026-12-19T00:00:00Z"}
    artifacts.write_artifact("portfolio_decision", "XAUTUSDT", ts, "pkey", pdec, cfg)
    audit = {"key": "akey", "stage": "portfolio_outcome_audit", "schema": "portfolio_outcome_audit/v1",
             "symbol": "XAUTUSDT", "ts": ts, "source_stage": "portfolio_decision", "source_key": "pkey",
             "decision_key": "pkey", "basis": "selected_decision", "counterfactual": True, "execution_ref": None,
             "selected": {"release": "ema_macro_trend_xaut_v1", "strategy": "ema_trend", "priority": 10,
                          "side": "short", "order_intent": sel["order_intent"], "decision_key": "ckey"},
             "outcome": {"filled": True, "entry": 3600.0, "exit": 3576.0, "exit_reason": "tp", "sl": 3612.0,
                         "tp": 3576.0, "risk_unit": 13.0, "gross": 24.0, "fee": 7.2, "net": 16.8,
                         "gross_r": 1.846, "fee_r": 0.554, "pnl_r": 1.292, "fill_ts": ts + 900000,
                         "exit_ts": ts + 1800000, "bars_held": 2, "fill_wait_bars": 1, "gap_stop": False},
             "created_at": "2026-12-19T00:00:01Z"}
    artifacts.write_artifact("portfolio_outcome_audit", "XAUTUSDT", ts, "akey", audit, cfg)
    return cfg


def test_step4_dashboard_api_and_pages(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    monkeypatch.setenv("BINANCE_API_KEY", "test-key"); monkeypatch.setenv("BINANCE_API_SECRET", "test-secret")
    c = TestClient(app)
    b = c.get("/api/step4/bindings").json()
    assert "XAUTUSDT" in b["symbols"] and b["live_wired"] is True and b["live_available"] is True
    assert b["bindings"]["XAUTUSDT"]["strategies"][0]["release"] == "ema_macro_trend_xaut_v1"
    assert b["bindings"]["XAUTUSDT"]["strategies"][0]["audit_timeout_macro_bars"] == 48
    assert b["bindings"]["XAUTUSDT"]["strategies"][0]["audit_timeout_source"] == "profile"
    d = c.get("/api/step4/decisions?symbol=XAUTUSDT").json()
    assert d["total"] == 1 and d["rows"][0]["action"] == "enter"
    assert d["rows"][0]["priority"] == 10 and d["counts"] == {"all": 1, "enter": 1, "hold": 0}
    assert d["rows"][0]["release"] == "ema_macro_trend_xaut_v1"
    assert d["rows"][0]["audit"]["exit_reason"] == "tp"
    detail = c.get("/api/step4/decision/XAUTUSDT/pkey").json()
    assert detail["selected"]["priority"] == 10 and detail["audit"]["pnl_r"] == 1.292
    a = c.get("/api/step4/audits?symbol=XAUTUSDT").json()
    assert a["total"] == 1 and a["rows"][0]["counterfactual"] is True and a["rows"][0]["exit_reason"] == "tp"
    p = c.get("/api/step4/performance?symbol=XAUTUSDT").json()
    assert p["n"] == 1 and abs(p["net_r"] - 1.292) < 1e-4 and p["tp_n"] == 1
    assert p["basis"] == "research" and p["basis_label"].startswith("selected")
    ov = c.get("/api/step4/overview").json()
    assert ov["live_wired"] is True and ov["per_symbol"]["XAUTUSDT"]["latest_audit"]["exit_reason"] == "tp"
    data = c.get("/api/step4/data").json()
    assert data["bindings"]["BTCUSDT"]["strategies"][0]["release"] == "ema_adx_band_btc_v1"
    assert data["symbols"]["XAUTUSDT"]["decisions"]["portfolio_decision"] == 1
    live = c.get("/api/step4/live").json()
    assert live["wired"] is True and live["mode"] == "live" and live["paper_only"] is False
    assert live["available"] is True and live["armed"] is False
    assert live["real_live"] is False and live["live_enabled"] is False
    assert "UNARMED" in live["message"] and "Arm" in live["message"]
    assert live["sessions"] == {}
    denied = c.post("/api/step4/live/start", params={"symbol": "XAUTUSDT"})
    assert denied.status_code == 400 and "unarmed" in denied.json()["detail"].lower()
    assert c.get("/api/step4/live/equity", params={"symbol": "XAUTUSDT"}).status_code == 404
    assert c.post("/api/step4/live/arm").status_code == 400
    armed = c.post("/api/step4/live/arm", params={"confirm": "ARM"})
    assert armed.status_code == 200 and armed.json()["armed"] is True
    assert "ARMED" in armed.json()["message"]
    assert c.post("/api/step4/live/disarm").status_code == 400
    dis = c.post("/api/step4/live/disarm", params={"confirm": "DISARM"})
    assert dis.status_code == 200 and dis.json()["armed"] is False
    ov2 = c.get("/api/step4/overview").json()
    assert ov2["paper_only"] is False and ov2["live_enabled"] is False
    assert ov2["live_wired"] is True and ov2["live_available"] is True
    logs_page = c.get("/logs")
    assert logs_page.status_code == 200 and 'id="lg-body"' in logs_page.text
    assert 'id="lg-kpis"' in logs_page.text
    for path in ("/overview", "/decisions", "/audits", "/performance", "/data", "/live", "/logs", "/tools"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 200, path
    assert c.get("/", follow_redirects=False).status_code in (302, 307)
    assert c.get("/run", follow_redirects=False).status_code in (302, 307)


def test_actual_basis_api(tmp_path, monkeypatch):
    cfg = _setup(tmp_path, monkeypatch)
    ts = 1796052600000
    pay = {"key": "akey-actual", "stage": "execution_outcome_audit", "schema": "execution_outcome_audit/v1",
           "symbol": "XAUTUSDT", "ts": ts, "decision_ref": "pkey", "source_key": "pkey",
           "basis": "executed_order", "counterfactual": False, "execution_ref": "ex_actual1",
           "owner": "ex_actual1",
           "selected": {"release": "ema_macro_trend_xaut_v1", "strategy": "ema_trend", "priority": 10,
                        "side": "SHORT", "order_intent": {}, "decision_key": "ckey"},
           "outcome": {"filled": True, "entry": 3600.0, "exit": 3540.0, "exit_reason": "tp",
                       "sl": 3612.0, "tp": 3540.0, "risk_unit": 13.0, "pnl_r": 4.0,
                       "gross_r": 4.6, "fee_r": 0.6, "bars_held": 3, "exit_ts": ts + 1800000,
                       "mode": "paper", "qty": 0.5, "owner": "ex_actual1", "actual": True}}
    artifacts.write_artifact("execution_outcome_audit", "XAUTUSDT", ts, "akey-actual", pay, cfg)
    c = TestClient(app)
    a = c.get("/api/step4/audits?symbol=XAUTUSDT&basis=actual").json()
    assert a["total"] == 1 and a["rows"][0]["actual"] is True
    assert a["rows"][0]["execution_ref"] == "ex_actual1" and a["rows"][0]["counterfactual"] is False
    p = c.get("/api/step4/performance?symbol=XAUTUSDT&basis=actual").json()
    assert p["n"] == 1 and p["basis"] == "actual" and p["actual"] is True and p["net_r"] == 4.0
    assert c.get("/api/step4/audits?symbol=XAUTUSDT&basis=research").json()["total"] == 1
    ov = c.get("/api/step4/overview").json()
    assert ov["per_symbol"]["XAUTUSDT"]["actual_count"] == 1
    assert ov["per_symbol"]["XAUTUSDT"]["latest_actual"]["execution_ref"] == "ex_actual1"
    data = c.get("/api/step4/data").json()
    assert data["symbols"]["XAUTUSDT"]["decisions"]["execution_outcome_audit"] == 1
    assert data["paper_only"] is False and data["live_enabled"] is False


def test_live_preflight_cap_risk_and_min_qty(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    c = TestClient(app)
    pre = c.get("/api/step4/live/preflight", params={"symbol": "XAUTUSDT", "cap_usdt": 100,
                                                    "risk_pct": 0.5, "balance_usdt": 1000}).json()
    assert pre["ok"] is True and pre["risk_base_source"] == "cap"
    assert abs(pre["risk_base_usdt"] - 100.0) < 1e-9 and abs(pre["risk_usdt"] - 0.5) < 1e-9
    assert pre["qty"] > 0 and pre["notional_usdt"] <= 100.0 + 1e-6
    skip = c.get("/api/step4/live/preflight", params={"symbol": "XAUTUSDT", "cap_usdt": 100,
                                                      "risk_pct": 0.1, "balance_usdt": 1000}).json()
    assert skip["ok"] is False and skip["reason"] == "below_min_qty"
    eq = c.get("/api/step4/live/preflight", params={"symbol": "XAUTUSDT", "risk_pct": 0.5,
                                                    "balance_usdt": 1000}).json()
    assert eq["ok"] is True and eq["risk_base_source"] == "equity" and eq["risk_base_usdt"] == 1000.0


def test_live_preflight_risk_override_validation(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    c = TestClient(app)
    for bad in ("0.55", "0.05", "0", "-0.1", "100.1"):
        r = c.get("/api/step4/live/preflight", params={"symbol": "XAUTUSDT", "risk_pct": bad, "balance_usdt": 1000})
        assert r.status_code == 400, (bad, r.status_code, r.text)
    ok = c.get("/api/step4/live/preflight", params={"symbol": "XAUTUSDT", "risk_pct": "1.0", "balance_usdt": 1000})
    assert ok.status_code == 200 and ok.json()["risk_pct_effective"] == 1.0


def test_live_preflight_cap_validation(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    c = TestClient(app)
    for bad in ("0", "-1", "abc"):
        r = c.get("/api/step4/live/preflight", params={"symbol": "XAUTUSDT", "cap_usdt": bad, "risk_pct": "0.5", "balance_usdt": 1000})
        assert r.status_code == 422 or r.status_code == 400, (bad, r.status_code)
    ok = c.get("/api/step4/live/preflight", params={"symbol": "XAUTUSDT", "cap_usdt": "100", "risk_pct": "0.5", "balance_usdt": 1000})
    assert ok.status_code == 200 and ok.json()["risk_base_usdt"] == 100.0
