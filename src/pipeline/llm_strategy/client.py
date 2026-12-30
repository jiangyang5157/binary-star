"""Small multi-provider LLM client (DeepSeek + Gemini) for the strategy layer."""
from __future__ import annotations

import os
import time
from typing import Any

import requests

DEFAULT_DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_TRANSIENT_HTTP_STATUS = frozenset({500, 502, 503, 504})

GEMINI_STRATEGY_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "reference_price": {"type": "NUMBER"},
        "action": {"type": "STRING", "enum": ["HOLD", "LIMIT", "MARKET"]},
        "order": {
            "type": "OBJECT",
            "nullable": True,
            "properties": {
                "side": {"type": "STRING", "enum": ["long", "short"]},
                "limit_price": {"type": "NUMBER", "nullable": True},
                "stop_loss": {"type": "NUMBER"},
                "take_profit": {"type": "NUMBER"},
                "valid_for_hours": {"type": "INTEGER", "nullable": True},
            },
            "required": ["side", "stop_loss", "take_profit"],
        },
        "confidence": {"type": "NUMBER"},
        "rationale": {"type": "STRING"},
    },
    "required": ["reference_price", "action", "order", "confidence", "rationale"],
}


class LLMClientError(RuntimeError):
    """Base error for provider HTTP / network / schema failures."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
        is_rate_limit: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
        self.is_rate_limit = is_rate_limit


class LLMRateLimitError(LLMClientError):
    """Raised on HTTP 429 (RPM/TPM/RPD quota exceeded); callers should fail fast & skip bar."""

    def __init__(self, message: str, *, status_code: int = 429) -> None:
        super().__init__(message, status_code=status_code, retryable=True, is_rate_limit=True)


def normalize_thinking(value: Any) -> str:
    """Normalize YAML/config thinking setting (preserves boolean False -> 'false')."""
    return "" if value is None else str(value).strip().lower()


def infer_provider(params: dict[str, Any]) -> str:
    """Resolve provider name ('gemini' | 'deepseek') from explicit config or model id."""
    explicit = str(params.get("provider") or "").strip().lower()
    if explicit in ("gemini", "deepseek"):
        return explicit
    model = str(params.get("model") or "").strip().lower()
    if model.startswith("gemini") or model.startswith("models/gemini"):
        return "gemini"
    return "deepseek"


def default_base_url_for(provider: str) -> str:
    return DEFAULT_GEMINI_BASE_URL if provider == "gemini" else DEFAULT_DEEPSEEK_BASE_URL


def call_deepseek(
    messages: list[dict[str, str]],
    params: dict[str, Any],
    *,
    api_key: str | None = None,
    session: Any = None,
) -> dict[str, Any]:
    """Make one DeepSeek chat-completions call and return content + metadata.

    The returned dict never contains the API key or request headers.
    """
    key = api_key or os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise LLMClientError("DEEPSEEK_API_KEY is not configured")
    base = str(params.get("base_url") or DEFAULT_DEEPSEEK_BASE_URL).rstrip("/")
    payload: dict[str, Any] = {
        "model": params["model"],
        "messages": messages,
        "temperature": float(params.get("temperature", 0.0)),
        "max_tokens": int(params.get("max_tokens") or params.get("max_output_tokens") or 900),
    }
    resp_fmt = params.get("response_format", {"type": "json_object"})
    if resp_fmt is not None:
        payload["response_format"] = resp_fmt
    thinking_mode = normalize_thinking(params.get("thinking"))
    if thinking_mode:
        if thinking_mode in ("disabled", "off", "none", "false"):
            payload["thinking"] = {"type": "disabled"}
        elif thinking_mode in ("enabled", "on", "true"):
            payload["thinking"] = {"type": "enabled"}
        else:
            payload["thinking"] = {"type": thinking_mode}
    if params.get("reasoning_effort"):
        payload["reasoning_effort"] = str(params["reasoning_effort"])
    timeout = float(params.get("timeout_seconds", 180))
    retry_delay = float(params.get("retry_503_delay_seconds", 2.0))
    started = time.monotonic()
    response = None
    for attempt in range(2):
        try:
            response = (session or requests).post(
                base + "/chat/completions",
                headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                json=payload, timeout=(10, timeout),
            )
        except Exception as exc:  # requests exceptions or network errors
            if attempt == 0 and isinstance(exc, (requests.Timeout, requests.ConnectionError)):
                if retry_delay > 0:
                    time.sleep(retry_delay)
                continue
            raise LLMClientError(
                f"request failed: {type(exc).__name__}: {str(exc)[:400]}",
                retryable=True,
            ) from exc
        if response.status_code in _TRANSIENT_HTTP_STATUS and attempt == 0:
            if retry_delay > 0:
                time.sleep(retry_delay)
            continue
        break
    assert response is not None
    if response.status_code == 429:
        raise LLMRateLimitError(f"HTTP 429: {response.text[:600]}")
    if response.status_code < 200 or response.status_code >= 300:
        raise LLMClientError(
            f"HTTP {response.status_code}: {response.text[:600]}",
            status_code=response.status_code,
            retryable=response.status_code >= 500,
        )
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


def _messages_to_gemini_body(messages: list[dict[str, str]], params: dict[str, Any]) -> dict[str, Any]:
    """Translate OpenAI-style messages + params into Gemini generateContent JSON."""
    system_parts: list[dict[str, str]] = []
    contents: list[dict[str, Any]] = []
    for msg in messages:
        role = str(msg.get("role") or "user").strip().lower()
        text = str(msg.get("content") or "")
        if role == "system":
            if text:
                system_parts.append({"text": text})
            continue
        gem_role = "model" if role in ("assistant", "model") else "user"
        contents.append({"role": gem_role, "parts": [{"text": text}]})
    if not contents:
        raise LLMClientError("no user/model messages provided for Gemini request")

    mime_type = params.get("response_mime_type", "application/json")
    gen_cfg: dict[str, Any] = {
        "temperature": float(params.get("temperature", 0.0)),
        "maxOutputTokens": int(params.get("max_tokens") or params.get("max_output_tokens") or 8192),
    }
    if mime_type:
        gen_cfg["responseMimeType"] = str(mime_type)
    if params.get("structured_output", True) and mime_type == "application/json":
        gen_cfg["responseSchema"] = GEMINI_STRATEGY_RESPONSE_SCHEMA

    thinking_mode = normalize_thinking(params.get("thinking"))
    thinking_budget = params.get("thinking_budget")
    thinking_level = str(params.get("thinking_level") or params.get("reasoning_effort") or "").strip().lower()
    model_l = str(params.get("model") or "").strip().lower()
    is_gemini_3 = ("gemini-3" in model_l) or (
        model_l.endswith("-latest") and "gemini-1." not in model_l and "gemini-2." not in model_l
    )
    if thinking_mode in ("disabled", "off", "none", "false"):
        if is_gemini_3:
            gen_cfg["thinkingConfig"] = {"thinkingLevel": "MINIMAL"}
        else:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
    elif thinking_budget is not None and str(thinking_budget) != "":
        tcfg: dict[str, Any] = {"thinkingBudget": int(thinking_budget)}
        if int(thinking_budget) > 0:
            tcfg["includeThoughts"] = True
        gen_cfg["thinkingConfig"] = tcfg
    elif thinking_mode in ("enabled", "on", "true"):
        tcfg = {"includeThoughts": True}
        if is_gemini_3 and thinking_level in ("minimal", "low", "medium", "high"):
            tcfg["thinkingLevel"] = thinking_level.upper()
        gen_cfg["thinkingConfig"] = tcfg

    body: dict[str, Any] = {
        "contents": contents,
        "generationConfig": gen_cfg,
    }
    if system_parts:
        body["systemInstruction"] = {"parts": system_parts}
    return body


def call_gemini(
    messages: list[dict[str, str]],
    params: dict[str, Any],
    *,
    api_key: str | None = None,
    session: Any = None,
) -> dict[str, Any]:
    """Make one Gemini generateContent REST call and return unified content + metadata.

    - Authenticates via `x-goog-api-key` header (never query params, never returned).
    - Fails fast on HTTP 429 (`LLMRateLimitError`) so LiveLoop/callers can skip the bar
      and recover automatically on the next cycle without blocking or crashing.
    """
    key = api_key or os.environ.get("GEMINI_API_KEY")
    if not key:
        raise LLMClientError("GEMINI_API_KEY is not configured")
    model = str(params.get("model") or "gemini-2.5-flash").strip()
    if model.startswith("models/"):
        model = model[len("models/"):]
    base = str(params.get("base_url") or DEFAULT_GEMINI_BASE_URL).rstrip("/")
    url = f"{base}/models/{model}:generateContent"
    payload = _messages_to_gemini_body(messages, params)
    timeout = float(params.get("timeout_seconds", 120))
    retry_503_delay = float(params.get("retry_503_delay_seconds", 3.0))
    started = time.monotonic()
    response = None
    for attempt in range(2):
        try:
            response = (session or requests).post(
                url,
                headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                json=payload,
                timeout=(10, timeout),
            )
        except Exception as exc:
            if attempt == 0 and isinstance(exc, (requests.Timeout, requests.ConnectionError)):
                if retry_503_delay > 0:
                    time.sleep(retry_503_delay)
                continue
            raise LLMClientError(
                f"request failed: {type(exc).__name__}: {str(exc)[:400]}",
                retryable=True,
            ) from exc
        if response.status_code in _TRANSIENT_HTTP_STATUS and attempt == 0:
            if retry_503_delay > 0:
                time.sleep(retry_503_delay)
            continue
        break

    assert response is not None
    if response.status_code == 429:
        raise LLMRateLimitError(f"HTTP 429 (quota/rate limit): {response.text[:600]}")
    if response.status_code < 200 or response.status_code >= 300:
        raise LLMClientError(
            f"HTTP {response.status_code}: {response.text[:600]}",
            status_code=response.status_code,
            retryable=response.status_code >= 500,
        )
    try:
        data = response.json()
    except Exception as exc:
        raise LLMClientError("provider response is not JSON") from exc

    candidates = data.get("candidates") or []
    if not candidates:
        block_reason = ((data.get("promptFeedback") or {}).get("blockReason"))
        detail = f" (blockReason={block_reason})" if block_reason else ""
        raise LLMClientError(f"provider returned no candidates{detail}")

    cand = candidates[0] or {}
    parts = ((cand.get("content") or {}).get("parts")) or []
    text_parts: list[str] = []
    thought_parts: list[str] = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        t = part.get("text")
        if not isinstance(t, str):
            continue
        if part.get("thought"):
            thought_parts.append(t)
        else:
            text_parts.append(t)

    content = "".join(text_parts).strip()
    finish_reason = str(cand.get("finishReason") or "").strip().upper()
    if not content and not (finish_reason == "MAX_TOKENS" and thought_parts):
        raise LLMClientError(
            f"provider returned no text content (finishReason={cand.get('finishReason')})"
        )

    usage_meta = data.get("usageMetadata") or {}
    usage = {
        "prompt_tokens": usage_meta.get("promptTokenCount"),
        "completion_tokens": usage_meta.get("candidatesTokenCount"),
        "thoughts_tokens": usage_meta.get("thoughtsTokenCount"),
        "total_tokens": usage_meta.get("totalTokenCount"),
        "cached_tokens": usage_meta.get("cachedContentTokenCount"),
    }
    usage = {k: v for k, v in usage.items() if v is not None}

    return {
        "content": content,
        "reasoning_content": "".join(thought_parts) or None,
        "finish_reason": cand.get("finishReason"),
        "usage": usage,
        "response_id": data.get("responseId"),
        "latency_ms": int((time.monotonic() - started) * 1000),
    }


def _provider_api_key_present(provider: str) -> bool:
    if provider == "gemini":
        return bool(os.environ.get("GEMINI_API_KEY"))
    return bool(os.environ.get("DEEPSEEK_API_KEY"))


def _dispatch_provider(
    provider: str,
    messages: list[dict[str, str]],
    params: dict[str, Any],
    *,
    api_key: str | None = None,
    session: Any = None,
) -> dict[str, Any]:
    if provider == "gemini":
        return call_gemini(messages, params, api_key=api_key, session=session)
    return call_deepseek(messages, params, api_key=api_key, session=session)


def call_llm(
    messages: list[dict[str, str]],
    params: dict[str, Any],
    *,
    api_key: str | None = None,
    session: Any = None,
) -> dict[str, Any]:
    """Dispatch to Gemini or DeepSeek with optional stateless per-call fallback.

    Every call always tries the primary provider first. Only when primary fails
    with a transient/quota error (`retryable=True` or `is_rate_limit=True`) AND
    `params["fallback"]` is enabled with an alternate provider whose API key is
    configured does this single call fail over to the fallback provider.
    """
    provider = infer_provider(params)
    try:
        return _dispatch_provider(provider, messages, params, api_key=api_key, session=session)
    except LLMClientError as primary_exc:
        fb = params.get("fallback")
        if (
            not (primary_exc.retryable or primary_exc.is_rate_limit)
            or not isinstance(fb, dict)
            or not bool(fb.get("enabled"))
        ):
            raise
        fb_provider = infer_provider(fb)
        if fb_provider == provider:
            raise
        if not _provider_api_key_present(fb_provider):
            raise
        fb_params = dict(fb)
        fb_params.setdefault("provider", fb_provider)
        fb_params.setdefault("base_url", default_base_url_for(fb_provider))
        for fmt_key in ("response_format", "structured_output", "response_mime_type"):
            if fmt_key in params and fmt_key not in fb_params:
                fb_params[fmt_key] = params[fmt_key]
        try:
            res = _dispatch_provider(fb_provider, messages, fb_params, session=session)
        except LLMClientError as fb_exc:
            both_transient = (
                (primary_exc.retryable and not primary_exc.is_rate_limit)
                or (fb_exc.retryable and not fb_exc.is_rate_limit)
            )
            is_rl = bool(primary_exc.is_rate_limit and not (fb_exc.retryable and not fb_exc.is_rate_limit))
            raise LLMClientError(
                f"primary({provider}) failed: {primary_exc}; fallback({fb_provider}) failed: {fb_exc}",
                status_code=fb_exc.status_code or primary_exc.status_code,
                retryable=bool(both_transient),
                is_rate_limit=is_rl,
            ) from fb_exc
        res["provider_used"] = fb_provider
        res["model_used"] = str(fb_params.get("model") or "")
        res["fallback_used"] = True
        res["primary_error"] = f"{type(primary_exc).__name__}: {str(primary_exc)[:300]}"
        return res
