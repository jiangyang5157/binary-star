"""Unit tests for stateless per-call LLM provider fallback (Gemini -> DeepSeek)."""
from __future__ import annotations

import pytest

from src.pipeline.llm_strategy import client as llm_client


def _fb_params(enabled: bool = True) -> dict:
    return {
        "provider": "gemini",
        "model": "gemini-flash-lite-latest",
        "fallback": {
            "enabled": enabled,
            "provider": "deepseek",
            "model": "deepseek-flash",
            "temperature": 0.0,
        },
    }


def test_call_llm_stateless_fallback_then_returns_to_primary(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "d-key")
    calls: list[str] = []
    fail_gemini = {"flag": True}

    def fake_gemini(msgs, params, **kw):
        calls.append("gemini")
        if fail_gemini["flag"]:
            raise llm_client.LLMClientError("HTTP 503: overloaded", status_code=503, retryable=True)
        return {"content": '{"action":"HOLD"}', "usage": {}}

    def fake_deepseek(msgs, params, **kw):
        calls.append(f"deepseek:{params['model']}")
        return {"content": '{"action":"HOLD"}', "usage": {}}

    monkeypatch.setattr(llm_client, "call_gemini", fake_gemini)
    monkeypatch.setattr(llm_client, "call_deepseek", fake_deepseek)

    # Call 1: Gemini 503 -> automatically falls back to DeepSeek for THIS call
    r1 = llm_client.call_llm([{"role": "user", "content": "hi"}], _fb_params(True))
    assert r1["fallback_used"] is True
    assert r1["provider_used"] == "deepseek"
    assert r1["model_used"] == "deepseek-flash"
    assert "503" in r1["primary_error"]
    assert calls == ["gemini", "deepseek:deepseek-flash"]

    # Call 2: Gemini recovered -> tries Gemini FIRST and succeeds without calling DeepSeek!
    fail_gemini["flag"] = False
    r2 = llm_client.call_llm([{"role": "user", "content": "hi"}], _fb_params(True))
    assert not r2.get("fallback_used")
    assert calls == ["gemini", "deepseek:deepseek-flash", "gemini"]


def test_call_llm_fallback_skips_on_non_retryable_400_or_missing_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "d-key")
    ds_called = []

    def fake_ds(*a, **kw):
        ds_called.append(True)
        return {"content": "{}"}

    monkeypatch.setattr(llm_client, "call_deepseek", fake_ds)

    # Non-retryable 400 -> must NOT mask bug by falling back
    monkeypatch.setattr(
        llm_client, "call_gemini",
        lambda *a, **kw: (_ for _ in ()).throw(llm_client.LLMClientError("HTTP 400: bad schema", status_code=400, retryable=False)),
    )
    with pytest.raises(llm_client.LLMClientError, match="400"):
        llm_client.call_llm([{"role": "user", "content": "hi"}], _fb_params(True))
    assert ds_called == []

    # Retryable 429, but DEEPSEEK_API_KEY absent -> re-raises primary 429 cleanly
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(
        llm_client, "call_gemini",
        lambda *a, **kw: (_ for _ in ()).throw(llm_client.LLMRateLimitError("HTTP 429: quota")),
    )
    with pytest.raises(llm_client.LLMRateLimitError, match="429"):
        llm_client.call_llm([{"role": "user", "content": "hi"}], _fb_params(True))
    assert ds_called == []
