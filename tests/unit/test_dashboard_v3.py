"""Dashboard v3 API：symbols / overview 端点（只读，不触发 pipeline）。"""
from fastapi.testclient import TestClient

from src.dashboard.server import app


def test_v3_symbols_lists_storage_symbols():
    client = TestClient(app)
    res = client.get("/api/v3/symbols")
    assert res.status_code == 200
    assert "XAUTUSDT" in res.json()["symbols"]


def test_v3_overview_returns_decision_and_config():
    client = TestClient(app)
    res = client.get("/api/v3/overview/XAUTUSDT")
    assert res.status_code == 200
    data = res.json()
    assert data["symbol"] == "XAUTUSDT"
    assert data["decision"] is not None
    assert data["config"]["precision_qty"] == 3


def test_v3_v3_page_renders():
    client = TestClient(app)
    res = client.get("/v3")
    assert res.status_code == 200
    assert "BinaryStar" in res.text


def test_v3_loop_status_when_idle():
    client = TestClient(app)
    res = client.get("/api/v3/loop/status")
    assert res.status_code == 200
    assert res.json()["running"] is False


def test_v3_history_lists_runs():
    client = TestClient(app)
    res = client.get("/api/v3/history/XAUTUSDT?limit=5")
    assert res.status_code == 200
    data = res.json()
    assert data["symbol"] == "XAUTUSDT"
    assert isinstance(data["runs"], list)
    if data["runs"]:
        row = data["runs"][0]
        assert "run_id" in row and "macro" in row


def test_v3_audits_history():
    client = TestClient(app)
    res = client.get("/api/v3/audits/XAUTUSDT?limit=3")
    assert res.status_code == 200
    data = res.json()
    assert data["symbol"] == "XAUTUSDT"
    assert isinstance(data["audits"], list)
