"""Small DeepSeek OpenAI-compatible client for the single-run research tool."""
from __future__ import annotations

import os
import time
from typing import Any

import requests


class LLMClientError(RuntimeError):
    pass


def call_deepseek(
    messages: list[dict[str, str]],
    params: dict[str, Any],
    *,
    api_key: str | None = None,
    session: Any = None,
) -> dict[str, Any]:
    """Make one chat-completions call and return content + metadata.

    The returned dict never contains the API key or request headers.
    """
    key = api_key or os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise LLMClientError("DEEPSEEK_API_KEY is not configured")
    base = str(params.get("base_url") or "https://api.deepseek.com").rstrip("/")
    payload = {
        "model": params["model"],
        "messages": messages,
        "temperature": float(params.get("temperature", 0.0)),
        "max_tokens": int(params.get("max_tokens", 900)),
        "response_format": {"type": "json_object"},
    }
    if params.get("thinking"):
        payload["thinking"] = {"type": str(params["thinking"])}
    if params.get("reasoning_effort"):
        payload["reasoning_effort"] = str(params["reasoning_effort"])
    timeout = float(params.get("timeout_seconds", 180))
    started = time.monotonic()
    try:
        response = (session or requests).post(
            base + "/chat/completions",
            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
            json=payload, timeout=(10, timeout),
        )
    except Exception as exc:  # requests exceptions or network errors
        raise LLMClientError(f"request failed: {type(exc).__name__}: {str(exc)[:400]}") from exc
    if response.status_code < 200 or response.status_code >= 300:
        raise LLMClientError(f"HTTP {response.status_code}: {response.text[:600]}")
    try:
        data = response.json()
    except Exception as exc:
        raise LLMClientError("provider response is not JSON") from exc
    choices = data.get("choices") or []
    if not choices:
        raise LLMClientError("provider returned no choices")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if not isinstance(content, str):
        raise LLMClientError("provider returned no text content")
    return {
        "content": content,
        "reasoning_content": message.get("reasoning_content"),
        "finish_reason": choices[0].get("finish_reason"),
        "usage": data.get("usage") or {},
        "response_id": data.get("id"),
        "latency_ms": int((time.monotonic() - started) * 1000),
    }
