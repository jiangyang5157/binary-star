"""LLM 配置/工厂（DeepSeek-only）与进化提议参数测试：删 Gemini 后的配置接线。"""
from __future__ import annotations

import json

import pytest

from src.infrastructure.ai.deepseek_adapter import DeepSeekAdapter
from src.infrastructure.ai_factory import AIFactory
from src.pipeline import evolution


def test_factory_deepseek_reads_llm_config(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    cl = AIFactory.create_client(config_dict={"llm": {
        "provider": "deepseek", "model": "deepseek-flash",
        "base_url": "https://example.test", "api_timeout_seconds": 33,
    }})
    assert isinstance(cl, DeepSeekAdapter)
    assert cl.default_model == "deepseek-flash"
    assert cl.base_url == "https://example.test"
    assert cl._http_timeout == 33


def test_factory_legacy_shape_and_defaults(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    cl = AIFactory.create_client(config_dict={"llm": {
        "active_provider": "deepseek", "deepseek": {"model": "deepseek-v4-pro"},
    }})
    assert isinstance(cl, DeepSeekAdapter)
    assert cl.default_model == "deepseek-v4-pro"
    assert cl.base_url == "https://api.deepseek.com"
    assert cl._http_timeout == 240


def test_factory_rejects_unknown_provider_and_missing_key(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        AIFactory.create_client(config_dict={"llm": {"provider": "gemini"}})
    # 未显式给 key 且 env 没有 → 报错
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
        AIFactory.create_client(config_dict={"llm": {"provider": "deepseek"}})


def test_build_client_passes_system_llm_block(monkeypatch):
    from src.pipeline.read import READ_TEMPERATURE, _build_client

    assert READ_TEMPERATURE == 0.3      # read 采样是代码常量，不进 config/key
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    cl = _build_client({"llm": {
        "provider": "deepseek", "model": "deepseek-flash",
        "base_url": "https://example.test", "api_timeout_seconds": 33,
        "advice": {"temperature": 0.4},
    }})
    assert isinstance(cl, DeepSeekAdapter)
    assert cl.base_url == "https://example.test" and cl._http_timeout == 33
    assert cl.default_model == "deepseek-flash"


class _FakeAdviceClient:
    def __init__(self):
        self.kw = {}
        self.session = {}

    def begin_session(self, **kw):
        self.session = kw

    def end_session(self):
        pass

    def generate_content(self, model, contents, **kw):
        self.kw = kw
        from src.infrastructure.ai_client import AIResponse
        return AIResponse(text=json.dumps({"diagnosis": "d", "grid": {"min_rr": [1.2]}, "exit_grid": {}}))


def test_propose_uses_advice_config_and_defaults():
    c1 = _FakeAdviceClient()
    out = evolution.propose("prompt", {"llm": {
        "model": "deepseek-flash",
        "advice": {"temperature": 0.35, "max_output_tokens": 1024, "thinking": True},
    }}, client=c1)
    assert out["parsed"] is not None and out["params"] == {"temperature": 0.35, "max_output_tokens": 1024, "thinking": True}
    assert c1.kw["temperature"] == 0.35 and c1.kw["max_output_tokens"] == 1024
    assert c1.kw["reasoning_effort"] == "high" and c1.kw["response_json"] is True
    # 默认值 = 旧行为（0.2 / 不传 max_tokens / thinking off）
    c2 = _FakeAdviceClient()
    out2 = evolution.propose("prompt", {"llm": {"model": "deepseek-flash"}}, client=c2)
    assert out2["params"] == {"temperature": 0.2, "max_output_tokens": None, "thinking": False}
    assert c2.kw["temperature"] == 0.2 and c2.kw["max_output_tokens"] is None
    assert c2.kw["reasoning_effort"] is None
