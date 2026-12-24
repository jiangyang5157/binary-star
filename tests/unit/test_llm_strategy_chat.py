"""chat_manual channel: same plan/response handling as API, no API call."""
from __future__ import annotations

import json

import pytest

from src.dashboard.server import app
from src.pipeline.llm_strategy import chat, runner
from src.pipeline.llm_strategy.validation import compute_facts, size_proposal
from tests.unit.test_llm_strategy import (
    CUTOFF, SYMBOL, _input, _limit, _obs, _view,
)

CAP = 5000.0


def _prepare(tmp_path, monkeypatch):
    cfg, inp = _input(tmp_path)
    monkeypatch.setattr(runner, "prepare_run", lambda symbol, cfg_: (_view(), _obs()))
    return cfg, inp


def test_chat_prepare_builds_same_plan_and_pending_request(tmp_path, monkeypatch):
    cfg, inp = _prepare(tmp_path, monkeypatch)
    plan = runner.build_call_plan(SYMBOL, cfg, cap_usdt=CAP)
    req = chat.prepare_chat_request(SYMBOL, cfg, cap_usdt=CAP)
    assert req["schema"] == "llm_strategy_chat_request/v1"
    assert req["status"] == "awaiting_chat" and req["request_id"].startswith("chat_")
    assert req["input"] == inp == plan["input"]
    assert req["messages"] == plan["messages"]
    assert req["prompt_hash"] == plan["prompt_hash"]
    assert req["chat_bundle_text"] == chat.build_chat_bundle(plan["messages"])
    assert "Frozen LLMStrategyInput/v1" in req["chat_bundle_text"]
    assert chat.latest_pending_chat_request(SYMBOL, cfg)["request_id"] == req["request_id"]
    assert chat.read_chat_request(SYMBOL, req["request_id"], cfg)["status"] == "awaiting_chat"


def test_chat_import_uses_same_validation_facts_sizing_and_saves_record(tmp_path, monkeypatch):
    cfg, inp = _prepare(tmp_path, monkeypatch)
    req = chat.prepare_chat_request(SYMBOL, cfg, cap_usdt=CAP)
    dec = _limit()
    rec = chat.import_chat_response(
        SYMBOL, req["request_id"], json.dumps(dec), cfg=cfg,
        provider_label="deepseek_chat", model_label="deepseek-flash",
    )
    assert rec["schema"] == "llm_strategy_run/v1" and rec["status"] == "ok"
    assert rec["run_id"] == req["request_id"]
    assert rec["transport"]["kind"] == "chat_manual"
    from src.pipeline.llm_strategy.contract import load_llm_strategy_config
    assert rec["model"]["id"] == "chat_manual" and rec["model"]["configured_model"] == load_llm_strategy_config()["model"]
    assert rec["transport"]["provider_label"] == "deepseek_chat"
    assert rec["transport"]["model_label"] == "deepseek-flash"
    assert rec["transport"]["usage"] is None
    assert rec["input"] == req["input"] and rec["request"]["messages"] == req["messages"]
    assert rec["request_hash"] == req["request_hash"] and rec["prompt_hash"] == req["prompt_hash"]
    assert rec["validation"]["valid"] is True
    assert rec["facts"] == compute_facts(inp, dec)
    assert rec["sizing"] == size_proposal(SYMBOL, inp, dec)
    assert rec["response"]["raw_text"] == json.dumps(dec)
    assert rec["response"]["usage"] is None and rec["runtime_ms"] is None
    assert runner.read_run(SYMBOL, req["request_id"], cfg)["transport"]["kind"] == "chat_manual"
    assert chat.read_chat_request(SYMBOL, req["request_id"], cfg)["status"] == "imported"
    assert chat.latest_pending_chat_request(SYMBOL, cfg) is None
    with pytest.raises(ValueError, match="not awaiting"):
        chat.import_chat_response(SYMBOL, req["request_id"], json.dumps(dec), cfg=cfg)


def test_chat_invalid_json_is_saved_as_invalid_not_a_gate(tmp_path, monkeypatch):
    cfg, _ = _prepare(tmp_path, monkeypatch)
    req = chat.prepare_chat_request(SYMBOL, cfg, cap_usdt=CAP)
    rec = chat.import_chat_response(SYMBOL, req["request_id"], "not json", cfg=cfg)
    assert rec["status"] == "invalid" and rec["decision"] is None
    assert rec["facts"] is None and rec["sizing"] is None
    assert rec["transport"]["kind"] == "chat_manual"
    assert "provider_label" not in rec["transport"]
    assert chat.read_chat_request(SYMBOL, req["request_id"], cfg)["status"] == "imported"


def test_chat_api_routes_and_page_controls(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from src.dashboard.api import tools as tools_api
    from src.pipeline.data import load_system_config

    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    monkeypatch.setattr(chat, "load_system_config", lambda: cfg)
    monkeypatch.setattr(runner, "load_system_config", lambda: cfg)
    async def no_refresh(*args, **kwargs):
        return {"status": "already_latest"}
    monkeypatch.setattr(tools_api, "refresh_forecast_view", no_refresh)
    async_call = {"req": {"schema": "llm_strategy_chat_request/v1", "request_id": "chat_test"}}
    monkeypatch.setattr(chat, "prepare_chat_request", lambda symbol, **kw: async_call["req"])
    c = TestClient(app)
    page = c.get("/tools").text
    assert 'id="ls-channel"' in page and 'id="ls-chat"' in page
    assert 'id="ls-risk"' in page and 'id="ls-cap"' in page
    got = c.post("/api/tools/llm-strategy/prepare-chat",
                 params={"symbol": SYMBOL, "fetch": "false", "cap_usdt": CAP, "risk_pct": 1.0})
    assert got.status_code == 200 and got.json()["request_id"] == "chat_test"
    missing = c.post("/api/tools/llm-strategy/prepare-chat",
                     params={"symbol": SYMBOL, "fetch": "false"})
    assert missing.status_code == 422 and "cap_usdt is required" in missing.json()["detail"]
    assert c.post("/api/tools/llm-strategy/single-run",
                  params={"symbol": SYMBOL, "fetch": "false"}).status_code == 422

    rec = {"schema": "llm_strategy_run/v1", "run_id": "chat_test", "status": "invalid"}
    monkeypatch.setattr(chat, "import_chat_response", lambda *a, **k: rec)
    got = c.post("/api/tools/llm-strategy/import-chat", json={
        "symbol": SYMBOL, "request_id": "chat_test", "raw_text": "x"})
    assert got.status_code == 200 and got.json()["record"]["run_id"] == "chat_test"
