"""Integration smoke tests for AI provider adapters.

These tests verify that adapter constructors and the AIFactory work correctly.
Live API tests are skipped unless real API keys are configured.
"""
import os
import pytest
from dotenv import load_dotenv

load_dotenv()


def test_deepseek_adapter_constructs():
    """DeepSeekAdapter can be constructed with an API key."""
    from src.infrastructure.ai.deepseek_adapter import DeepSeekAdapter
    adapter = DeepSeekAdapter(
        api_key="test-key",
        default_model="deepseek-v4-flash",
        base_url="https://api.deepseek.com",
    )
    assert adapter is not None


def test_gemini_adapter_constructs():
    """GeminiAdapter can be constructed with an API key."""
    from src.infrastructure.ai.gemini_adapter import GeminiAdapter
    adapter = GeminiAdapter(api_key="test-key")
    assert adapter is not None


def test_ai_factory_supports_providers():
    """AIFactory can be imported and lists supported providers."""
    from src.infrastructure.ai_factory import AIFactory
    assert hasattr(AIFactory, 'create_client') or hasattr(AIFactory, 'create')


@pytest.mark.skipif(
    not os.getenv("DEEPSEEK_API_KEY") or "your-deepseek-api-key" in os.getenv("DEEPSEEK_API_KEY", ""),
    reason="DEEPSEEK_API_KEY not configured in .env",
)
def test_deepseek_live_query():
    """DeepSeek adapter can send a live query and receive a response."""
    from src.infrastructure.ai.deepseek_adapter import DeepSeekAdapter
    api_key = os.getenv("DEEPSEEK_API_KEY")
    adapter = DeepSeekAdapter(
        api_key=api_key,
        default_model="deepseek-v4-flash",
        base_url="https://api.deepseek.com",
    )
    response = adapter.generate_content(
        model="deepseek-v4-flash",
        contents=['What is 2+2? Respond with JSON: {"answer": number}'],
        response_json=True,
        temperature=0.1,
    )
    assert response.text is not None
    assert '"answer"' in response.text



def test_gemini_begin_session_puts_ttl_in_config():
    """Regression: Caches.create only accepts model+config, so ttl must be
    inside CreateCachedContentConfig (and use a seconds duration string).

    A top-level `ttl=` raised TypeError at runtime and was never exercised
    because the active provider is DeepSeek.
    """
    from unittest.mock import MagicMock
    from src.infrastructure.ai.gemini_adapter import GeminiAdapter
    from src.infrastructure.ai_client import VisualPart

    adapter = GeminiAdapter(api_key="test-key")
    fake_client = MagicMock()
    fake_client.caches.create.return_value = MagicMock(name="cache")
    adapter._client = fake_client

    adapter.begin_session(
        system_instruction="sys",
        tools=None,
        visual_parts=[VisualPart(mime_type="image/png", data=b"\x89PNG")],
        model="gemini-2.5-pro",
    )

    kwargs = fake_client.caches.create.call_args.kwargs
    assert "ttl" not in kwargs, "ttl must not be a top-level kwarg (TypeError)"
    cfg = kwargs["config"]
    assert cfg.ttl == "600s", f"expected 10 minutes as seconds, got {cfg.ttl!r}"
