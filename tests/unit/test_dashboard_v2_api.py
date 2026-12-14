"""Tests for the dashboard v2 read-only API surface."""
import json

from fastapi.testclient import TestClient

import src.dashboard.server as S


def _client():
    return TestClient(S.app)


def test_v2_page_renders():
    # 新架构转正：/ 现在是 v3 流程页
    resp = _client().get("/")
    assert resp.status_code == 200
    assert 'id="loop"' in resp.text
    assert "sidebar" in resp.text


def test_health_shape():
    r = _client().get("/api/v2/health")
    assert r.status_code == 200
    data = r.json()
    assert set(("data_root", "version", "daemon", "pulse")) <= set(data)
    assert isinstance(data["daemon"]["running"], bool)
    assert "age_seconds" in data["pulse"]


def test_gate_shape():
    r = _client().get("/api/v2/gate")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data["symbols"], list)
    for sym in data["symbols"]:
        assert "symbol" in sym and "gate_result" in sym and "signals" in sym


def test_sessions_shape():
    r = _client().get("/api/v2/sessions?limit=3")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data["sessions"], list)
    assert data["total"] >= len(data["sessions"])
    assert "has_more" in data


def test_pulse_history_shape():
    r = _client().get("/api/v2/pulse-history?limit=5")
    assert r.status_code == 200
    assert isinstance(r.json()["series"], dict)


def _write_session(directory, name, opinion, entry):
    payload = {
        "observation": {"symbol": "TESTUSDT", "observed_at": "2026-12-13T00:00:00Z"},
        "final_decision": {
            "opinion": opinion,
            "confidence_score": 50,
            "tactical_parameters": {"entry": entry},
        },
    }
    (directory / name).write_text(json.dumps(payload), encoding="utf-8")


def test_session_verdict_mapping(tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    _write_session(sessions, "a.json", "BULLISH", 100.0)
    _write_session(sessions, "b.json", "BULLISH", None)
    _write_session(sessions, "c.json", "NEUTRAL", None)

    r = _client().get("/api/v2/sessions", params={"limit": 10, "data_root": str(tmp_path)})
    assert r.status_code == 200
    by_name = {s["filename"]: s for s in r.json()["sessions"]}
    assert by_name["a.json"]["verdict"] == "TRADED"
    assert by_name["b.json"]["verdict"] == "NO_ENTRY"
    assert by_name["c.json"]["verdict"] == "NEUTRAL"


def test_live_page_renders():
    # 新架构转正：/live 现在是 v3 流程页（含 Live Loop）
    resp = _client().get("/live")
    assert resp.status_code == 200
    assert 'id="loop"' in resp.text


def test_gate_symbols_carry_atr_field():
    data = _client().get("/api/v2/gate").json()
    for sym in data["symbols"]:
        assert "atr" in sym


def test_sse_stream_emits_state_event():
    with _client().stream(
        "GET", "/api/v2/stream", params={"interval": 0.5, "max_events": 1}
    ) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        lines = resp.iter_lines()
        first = next(iter(lines))
        assert "event: state" in first


def test_decisions_page_renders():
    resp = _client().get("/decisions")
    assert resp.status_code == 200
    assert 'id="d-body"' in resp.text


def test_decision_detail_rejects_bad_filename():
    c = _client()
    assert c.get("/api/v2/decisions/../etc/passwd").status_code in (400, 404)
    assert c.get("/api/v2/decisions/foo.txt").status_code == 400
    assert c.get("/api/v2/decisions/missing.json").status_code == 404


def test_decision_detail_trace(tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    payload = {
        "observation": {
            "symbol": "TESTUSDT",
            "observed_at": "2026-12-13T00:00:00Z",
            "quantitative_metrics": {
                "price_dynamics": {"current_price": 100.0, "atr_macro": 2.0},
                "volume_profile": {"poc": 98.0, "vah": 104.0, "val": 96.0},
            },
            "visual_context": {},
        },
        "final_decision": {
            "opinion": "BULLISH",
            "confidence_score": 72,
            "tactical_parameters": {"entry": 100.0, "take_profit": 120.0, "stop_loss": 90.0},
        },
        "pipeline": {
            "classifier": {"direction": "BULLISH", "template": "pullback"},
            "veto": {"level": "PASS", "layer": None, "invalidations": []},
            "math_check": {"status": "VERIFIED"},
        },
    }
    (sessions / "s.json").write_text(json.dumps(payload), encoding="utf-8")

    r = _client().get("/api/v2/decisions/s.json", params={"data_root": str(tmp_path)})
    assert r.status_code == 200
    data = r.json()
    assert data["verdict"] == "TRADED"
    assert data["tactical"]["rr"] == 2.0
    steps = {s["step"]: s["status"] for s in data["trace"]}
    assert steps["Geometry"] == "ok"
    assert steps["Veto chain"] == "ok"
    assert steps["Math check"] == "ok"


def test_performance_page_renders():
    resp = _client().get("/performance")
    assert resp.status_code == 200
    assert 'id="p-equity"' in resp.text


def test_tools_and_run_pages_render():
    c = _client()
    assert c.get("/tools").status_code == 200
    assert c.get("/run").status_code == 200


def test_events_shape():
    data = _client().get("/api/v2/events?limit=5").json()
    assert isinstance(data["events"], list)
    for item in data["events"]:
        assert "type" in item and "at" in item


def test_audit_status_shape():
    data = _client().get("/api/v2/audits/status").json()
    assert isinstance(data["running"], bool)
    assert "total" in data


def test_audit_run_conflict_when_already_running(monkeypatch):
    import src.dashboard.api.v2 as v2

    monkeypatch.setitem(v2._AUDIT_STATUS, "running", True)
    resp = _client().post("/api/v2/audits/run")
    assert resp.status_code == 409


def test_sessions_pagination():
    c = _client()
    first = c.get("/api/v2/sessions", params={"limit": 5, "offset": 0}).json()
    assert first["offset"] == 0 and first["limit"] == 5
    if first["total"] > 5:
        second = c.get("/api/v2/sessions", params={"limit": 5, "offset": 5}).json()
        assert second["sessions"]
        assert second["sessions"][0]["filename"] != first["sessions"][0]["filename"]
        assert second["offset"] == 5


def test_session_run_rejects_unknown_symbol():
    resp = _client().post("/api/session/run", json={"symbol_prefix": "asdasd"})
    assert resp.status_code == 400
    assert "Supported" in resp.json()["detail"]


def test_sniper_start_rejects_unknown_symbol():
    resp = _client().post("/api/sniper/start", json={"symbol_prefix": "asdasd"})
    assert resp.status_code == 400
    assert "Supported" in resp.json()["detail"]


def test_health_includes_supported_symbols():
    data = _client().get("/api/v2/health").json()
    symbols = data["supported_symbols"]
    assert isinstance(symbols, list) and symbols
    assert all(isinstance(s, str) for s in symbols)


def test_backtest_preview_rejects_unknown_symbol():
    resp = _client().post(
        "/api/backtest/preview",
        json={"mode": "timestamp", "symbol_prefix": "asdasd"},
    )
    assert resp.status_code == 400
    assert "Supported" in resp.json()["detail"]


def test_trades_link_session_files_and_keep_audit_name():
    """The audit file is not the session file: session_filename must point at a
    real sessions/*.json (or be null) and the audit name is kept separately."""
    from pathlib import Path

    trades = _client().get("/api/trades").json()["trades"]
    if not trades:
        import pytest
        pytest.skip("no local audit data")
    sessions = Path("data/prod/sessions")
    for t in trades:
        assert "audit_filename" in t
        assert t.get("detail_filename")
        if t.get("session_filename"):
            assert (sessions / t["session_filename"]).is_file()


def test_decision_detail_falls_back_to_audit_snapshot():
    """When the session file was pruned, the audit snapshot still renders."""
    from pathlib import Path

    audits = sorted(Path("data/prod/audits").glob("*.json"))
    if not audits:
        import pytest
        pytest.skip("no local audit data")
    resp = _client().get(f"/api/v2/decisions/{audits[0].name}")
    assert resp.status_code == 200
    assert resp.json()["source"] == "audit"
    assert resp.json()["trace"]


def test_health_exposes_in_flight_session(tmp_path):
    """While a session runs, /health carries its progress for the Live banner."""
    import json

    (tmp_path / ".sniper_state.json").write_text(json.dumps({
        "running": True,
        "active_session": {
            "symbol": "XAUTUSDT",
            "triggered_at": "12:34:56",
            "triggered_at_iso": "2026-12-13T00:00:00+00:00",
            "progress": {
                "status": "running",
                "current_stage": 3,
                "stage_label": "Classifying",
                "activity": "Classifying market stance…",
            },
        },
    }), encoding="utf-8")

    data = _client().get("/api/v2/health", params={"data_root": str(tmp_path)}).json()
    s = data["daemon"]["active_session"]
    assert s is not None
    assert s["symbol"] == "XAUTUSDT"
    assert s["stage"] == 3
    assert s["stage_label"] == "Classifying"
    assert s["elapsed_seconds"] is not None
    assert s["elapsed_seconds"] >= 0


def test_health_active_session_is_null_when_idle(tmp_path):
    import json

    (tmp_path / ".sniper_state.json").write_text(
        json.dumps({"running": True}), encoding="utf-8"
    )
    data = _client().get("/api/v2/health", params={"data_root": str(tmp_path)}).json()
    assert data["daemon"]["active_session"] is None
