"""Factory for AI clients — DeepSeek only（Gemini 适配器已于 2026-12-16 移除）。

配置来源：``config/system.yaml`` 的 ``llm`` 块（直接传入 ``config_dict=sys_cfg``）::

    llm:
      provider: deepseek
      model: deepseek-flash
      base_url: https://api.deepseek.com     # 可选
      api_timeout_seconds: 240               # 可选
      advice: {temperature, max_output_tokens, thinking}   # 只给进化提议用

也兼容旧的 ``{active_provider, deepseek: {model, base_url}}`` 形状。
"""
import logging
import os
from typing import Any

from dotenv import load_dotenv

from src.infrastructure.ai_client import AbstractAIClient

logger = logging.getLogger(__name__)

# 让 stage CLI（stages.read / stages.run 等）也能直接读到仓库根的 .env；
# server / loop 各自已 load_dotenv，重复调用无害（不覆盖已存在的 env）。
load_dotenv()

DEFAULT_MODEL = "deepseek-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_TIMEOUT_SECONDS = 240


class AIFactory:
    @staticmethod
    def create_client(
        api_key: str | None = None,
        config_dict: dict[str, Any] | None = None,
    ) -> AbstractAIClient:
        llm = (config_dict or {}).get("llm", {}) or {}
        provider = str(llm.get("provider") or llm.get("active_provider") or "deepseek").lower()
        if provider != "deepseek":
            raise ValueError(f"Unknown LLM provider: {provider}（仅支持 deepseek；Gemini 适配器已移除）")
        ds = llm.get("deepseek") or {}
        model = str(ds.get("model") or llm.get("model") or DEFAULT_MODEL)
        base_url = str(ds.get("base_url") or llm.get("base_url") or DEFAULT_BASE_URL)
        timeout = int(llm.get("api_timeout_seconds") or DEFAULT_TIMEOUT_SECONDS)
        key = api_key or os.getenv("DEEPSEEK_API_KEY")
        if not key:
            raise ValueError("DEEPSEEK_API_KEY not found")
        from src.infrastructure.ai.deepseek_adapter import DeepSeekAdapter

        return DeepSeekAdapter(
            api_key=key,
            default_model=model,
            base_url=base_url,
            http_timeout=timeout,
        )
