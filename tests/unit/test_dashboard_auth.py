"""Tests for the dashboard's shared-token (single-operator) auth gate."""
import base64

from fastapi.testclient import TestClient

import src.dashboard.server as S


def _basic(password: str, user: str = "operator") -> dict:
    raw = base64.b64encode(f"{user}:{password}".encode()).decode()
    return {"Authorization": f"Basic {raw}"}


def test_no_token_configured_allows_access(monkeypatch):
    monkeypatch.delenv("DASHBOARD_TOKEN", raising=False)
    client = TestClient(S.app)
    assert client.get("/api/trades").status_code == 200


def test_configured_token_rejects_unauthenticated(monkeypatch):
    monkeypatch.setenv("DASHBOARD_TOKEN", "s3cret")
    client = TestClient(S.app)
    resp = client.get("/api/trades")
    assert resp.status_code == 401
    assert resp.headers["www-authenticate"].startswith("Basic")


def test_configured_token_accepts_correct_password(monkeypatch):
    monkeypatch.setenv("DASHBOARD_TOKEN", "s3cret")
    client = TestClient(S.app)
    assert client.get("/api/trades", headers=_basic("s3cret")).status_code == 200


def test_configured_token_rejects_wrong_password(monkeypatch):
    monkeypatch.setenv("DASHBOARD_TOKEN", "s3cret")
    client = TestClient(S.app)
    assert client.get("/api/trades", headers=_basic("wrong")).status_code == 401


def test_malformed_authorization_header_rejected(monkeypatch):
    monkeypatch.setenv("DASHBOARD_TOKEN", "s3cret")
    client = TestClient(S.app)
    assert client.get("/api/trades", headers={"Authorization": "Basic !!!"}).status_code == 401
    assert client.get("/api/trades", headers={"Authorization": "Bearer s3cret"}).status_code == 401
