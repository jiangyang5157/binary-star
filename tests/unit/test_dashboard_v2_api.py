"""Tests for the dashboard v2 read-only API surface."""
import json

from fastapi.testclient import TestClient

import src.dashboard.server as S


def _client():
    return TestClient(S.app)


def test_v2_page_renders():
    resp = _client().get("/v2")
    assert resp.status_code == 200
    body = resp.text
    assert "Gate board" in body
    assert "sidebar" in body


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
    assert data["total"] == len(data["sessions"])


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
