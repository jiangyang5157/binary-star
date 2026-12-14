"""Dashboard pipeline API：symbols / overview 端点（只读，不触发 pipeline）。

这些用例依赖本地数据根（data/）里已有 XAUTUSDT 的数据；数据根为空时 skip。
"""
import pytest
from fastapi.testclient import TestClient

from src.dashboard.server import app


def test_v3_symbols_lists_storage_symbols():
    client = TestClient(app)
    res = client.get("/api/symbols")
    assert res.status_code == 200
    if "XAUTUSDT" not in res.json()["symbols"]:
        pytest.skip("no local data under data/")


def test_v3_overview_returns_decision_and_config():
    client = TestClient(app)
    res = client.get("/api/overview/XAUTUSDT")
    if res.status_code == 404:
        pytest.skip("no local data under data/")
    assert res.status_code == 200
    data = res.json()
    assert data["symbol"] == "XAUTUSDT"
    if data["decision"] is None:
        pytest.skip("no local decision data under data/")
    assert data["config"]["precision_qty"] == 3



def test_v3_loop_status_when_idle():
    client = TestClient(app)
    res = client.get("/api/loop/status")
    assert res.status_code == 200
    assert res.json()["running"] is False


def test_v3_history_lists_runs():
    client = TestClient(app)
    res = client.get("/api/history/XAUTUSDT?limit=5")
    assert res.status_code == 200
    data = res.json()
    assert data["symbol"] == "XAUTUSDT"
    assert isinstance(data["runs"], list)
    if data["runs"]:
        row = data["runs"][0]
        assert "run_id" in row and "macro" in row


def test_v3_audits_history():
    client = TestClient(app)
    res = client.get("/api/audit-history/XAUTUSDT?limit=3")
    assert res.status_code == 200
    data = res.json()
    assert data["symbol"] == "XAUTUSDT"
    assert isinstance(data["audits"], list)
