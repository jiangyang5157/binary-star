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
    sel = {"release": "xaut_pdva_short_r1", "strategy": "xaut_pdva_short", "priority": 10,
           "branch": "xaut_pdva_short", "side": "short", "decision_key": "ckey",
           "read_mode": "none", "read_used": False,
           "order_intent": {"entry": 3600.0, "stop_loss": 3612.0, "take_profit": 3576.0, "order_type": "market"}}
    pdec = {"stage": "portfolio_decision", "schema": "portfolio_decision/v1", "stateless": True,
            "key": "pkey", "symbol": "XAUTUSDT", "ts": ts, "selected": sel,
            "candidates": [dict(sel, decision={"action": "enter", "side": "short", "order_intent": sel["order_intent"]},
                                 strategy_hash="s", risk_hash="r", decision_key="ckey")],
            "suppressed_by_priority": [], "created_at": "2026-12-19T00:00:00Z"}
    artifacts.write_artifact("portfolio_decision", "XAUTUSDT", ts, "pkey", pdec, cfg)
    audit = {"key": "akey", "stage": "llm_outcome_audit", "schema": "llm_outcome_audit/v1",
             "symbol": "XAUTUSDT", "ts": ts, "source_stage": "portfolio_decision", "source_key": "pkey",
             "decision_key": "pkey", "decision_ref": "pkey", "basis": "llm_counterfactual",
             "counterfactual": True, "execution_ref": None,
             "selected": {"release": "xaut_pdva_short_r1", "strategy": "xaut_pdva_short", "priority": 10,
                          "side": "short", "order_intent": sel["order_intent"], "decision_key": "ckey"},
             "outcome": {"filled": True, "entry": 3600.0, "exit": 3576.0, "exit_reason": "tp", "sl": 3612.0,
                         "tp": 3576.0, "risk_unit": 13.0, "gross": 24.0, "fee": 7.2, "net": 16.8,
                         "gross_r": 1.846, "fee_r": 0.554, "pnl_r": 1.292, "fill_ts": ts + 900000,
                         "exit_ts": ts + 1800000, "bars_held": 2, "fill_wait_bars": 1, "gap_stop": False},
             "created_at": "2026-12-19T00:00:01Z"}
    artifacts.write_artifact("llm_outcome_audit", "XAUTUSDT", ts, "akey", audit, cfg)
    return cfg


def test_dashboard_api_and_pages(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    monkeypatch.setenv("BINANCE_API_KEY", "test-key"); monkeypatch.setenv("BINANCE_API_SECRET", "test-secret")
    c = TestClient(app)
    b = c.get("/api/bindings").json()
    assert "XAUTUSDT" in b["symbols"] and b["live_wired"] is True and b["live_available"] is True
    assert b["bindings"]["XAUTUSDT"]["strategies"][0]["strategy"] == "llm_strategy"
    assert b["bindings"]["XAUTUSDT"]["strategies"][0]["release"] == "llm_strategy_v1"
    assert b["bindings"]["XAUTUSDT"]["strategies"][0]["audit_timeout_macro_bars"] == 48
    assert b["bindings"]["XAUTUSDT"]["strategies"][0]["audit_timeout_source"] == "profile"
    d = c.get("/api/decisions?symbol=XAUTUSDT").json()
    assert d["total"] == 1 and d["rows"][0]["action"] == "enter"
    assert d["rows"][0]["priority"] == 10 and d["counts"] == {"all": 1, "enter": 1, "hold": 0}
    assert d["rows"][0]["release"] == "xaut_pdva_short_r1"
    assert d["rows"][0]["audit"]["exit_reason"] == "tp"
    detail = c.get("/api/decisions/XAUTUSDT/pkey").json()
    assert detail["selected"]["priority"] == 10 and detail["audit"]["pnl_r"] == 1.292
    a = c.get("/api/audits?symbol=XAUTUSDT").json()
    assert a["total"] == 1 and a["rows"][0]["counterfactual"] is True and a["rows"][0]["exit_reason"] == "tp"
    p = c.get("/api/performance?symbol=XAUTUSDT&basis=llm").json()
    assert p["n"] == 1 and abs(p["net_r"] - 1.292) < 1e-4 and p["tp_n"] == 1
    assert p["basis"] == "llm" and p["basis_label"].startswith("llm_counterfactual")
    ov = c.get("/api/overview").json()
    assert ov["live_wired"] is True and ov["per_symbol"]["XAUTUSDT"]["latest_audit"]["exit_reason"] == "tp"
    data = c.get("/api/data").json()
    assert data["bindings"]["BTCUSDT"]["strategies"][0]["strategy"] == "llm_strategy"
    assert data["runtime"]["llm"]["model"]
    assert data["runtime"]["exit_policy"]["one_shot"]["enabled"] is True
    assert data["symbols"]["XAUTUSDT"]["decisions"]["portfolio_decision"] == 1
    live = c.get("/api/live").json()
    assert live["wired"] is True and live["mode"] == "live" and live["paper_only"] is False
    assert live["available"] is True and live["armed"] is True
    assert live["real_live"] is True and live["live_enabled"] is True
    assert live["arm_required"] is False
    assert "LIVE READY" in live["message"] and "real" in live["message"]
    assert live["sessions"] == {}
    assert c.get("/api/live/equity", params={"symbol": "XAUTUSDT"}).status_code == 404
    assert c.get("/api/step4/live").status_code == 404
    ov2 = c.get("/api/overview").json()
    assert ov2["paper_only"] is False and ov2["live_enabled"] is True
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
           "selected": {"release": "xaut_pdva_short_r1", "strategy": "xaut_pdva_short", "priority": 10,
                        "side": "SHORT", "order_intent": {}, "decision_key": "ckey"},
           "outcome": {"filled": True, "entry": 3600.0, "exit": 3540.0, "exit_reason": "tp",
                       "sl": 3612.0, "tp": 3540.0, "risk_unit": 13.0, "pnl_r": 4.0,
                       "gross_r": 4.6, "fee_r": 0.6, "bars_held": 3, "exit_ts": ts + 1800000,
                       "mode": "paper", "qty": 0.5, "owner": "ex_actual1", "actual": True}}
    artifacts.write_artifact("execution_outcome_audit", "XAUTUSDT", ts, "akey-actual", pay, cfg)
    c = TestClient(app)
    a = c.get("/api/audits?symbol=XAUTUSDT&basis=actual").json()
    assert a["total"] == 1 and a["rows"][0]["actual"] is True
    assert a["rows"][0]["execution_ref"] == "ex_actual1" and a["rows"][0]["counterfactual"] is False
    p = c.get("/api/performance?symbol=XAUTUSDT&basis=actual").json()
    assert p["n"] == 1 and p["basis"] == "actual" and p["actual"] is True and p["net_r"] == 4.0
    assert c.get("/api/audits?symbol=XAUTUSDT&basis=llm").json()["total"] == 1
    assert c.get("/api/audits?symbol=XAUTUSDT&basis=research").status_code == 422
    assert c.get("/api/performance?symbol=XAUTUSDT&basis=research").status_code == 422
    ov = c.get("/api/overview").json()
    assert ov["per_symbol"]["XAUTUSDT"]["actual_count"] == 1
    assert ov["per_symbol"]["XAUTUSDT"]["latest_actual"]["execution_ref"] == "ex_actual1"
    data = c.get("/api/data").json()
    assert data["symbols"]["XAUTUSDT"]["decisions"]["execution_outcome_audit"] == 1
    assert data["paper_only"] is False and data["live_enabled"] is True


def test_live_preflight_cap_risk_and_min_qty(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    c = TestClient(app)
    pre = c.get("/api/live/preflight", params={"symbol": "XAUTUSDT", "cap_usdt": 100,
                                                    "risk_pct": 0.5, "balance_usdt": 1000,
                                                    "strategy_mode": "python"}).json()
    assert pre["ok"] is True and pre["risk_base_source"] == "cap"
    assert abs(pre["risk_base_usdt"] - 100.0) < 1e-9 and abs(pre["risk_usdt"] - 0.5) < 1e-9
    assert pre["qty"] > 0 and pre["notional_usdt"] <= 100.0 + 1e-6
    skip = c.get("/api/live/preflight", params={"symbol": "XAUTUSDT", "cap_usdt": 100,
                                                      "risk_pct": 0.1, "balance_usdt": 1000,
                                                      "strategy_mode": "python"}).json()
    assert skip["ok"] is False and skip["reason"] == "below_min_qty"
    eq = c.get("/api/live/preflight", params={"symbol": "XAUTUSDT", "risk_pct": 0.5,
                                                    "balance_usdt": 1000,
                                                    "strategy_mode": "python"}).json()
    assert eq["ok"] is True and eq["risk_base_source"] == "equity" and eq["risk_base_usdt"] == 1000.0


def test_live_preflight_risk_override_validation(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    c = TestClient(app)
    for bad in ("0.55", "0.05", "0", "-0.1", "100.1"):
        r = c.get("/api/live/preflight", params={"symbol": "XAUTUSDT", "risk_pct": bad, "balance_usdt": 1000, "strategy_mode": "python"})
        assert r.status_code == 400, (bad, r.status_code, r.text)
    ok = c.get("/api/live/preflight", params={"symbol": "XAUTUSDT", "risk_pct": "1.0", "balance_usdt": 1000, "strategy_mode": "python"})
    assert ok.status_code == 200 and ok.json()["risk_pct_effective"] == 1.0


def test_live_preflight_cap_validation(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    c = TestClient(app)
    for bad in ("0", "-1", "abc"):
        r = c.get("/api/live/preflight", params={"symbol": "XAUTUSDT", "cap_usdt": bad, "risk_pct": "0.5", "balance_usdt": 1000, "strategy_mode": "python"})
        assert r.status_code == 422 or r.status_code == 400, (bad, r.status_code)
    ok = c.get("/api/live/preflight", params={"symbol": "XAUTUSDT", "cap_usdt": "100", "risk_pct": "0.5", "balance_usdt": 1000, "strategy_mode": "python"})
    assert ok.status_code == 200 and ok.json()["risk_base_usdt"] == 100.0


def test_same_origin_middleware_blocks_cross_site_posts(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    c = TestClient(app)
    # Cross-site Origin on POST -> 403
    r1 = c.post("/api/live/stop", params={"symbol": "BTCUSDT"},
                headers={"Origin": "https://evil.example"})
    assert r1.status_code == 403
    # Cross-site Sec-Fetch-Site on POST -> 403
    r2 = c.post("/api/live/stop", params={"symbol": "BTCUSDT"},
                headers={"Sec-Fetch-Site": "cross-site"})
    assert r2.status_code == 403
    # Cross-site Referer (no Origin) on POST -> 403
    r3 = c.post("/api/live/stop", params={"symbol": "BTCUSDT"},
                headers={"Referer": "https://evil.example/attack.html"})
    assert r3.status_code == 403
    # Same-origin POST -> allowed
    r4 = c.post("/api/live/stop", params={"symbol": "BTCUSDT"},
                headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"})
    assert r4.status_code == 200
    # Cross-site GET remains allowed (navigation)
    r5 = c.get("/overview", headers={"Sec-Fetch-Site": "cross-site"})
    assert r5.status_code == 200
