"""Factory for AI clients — returns AbstractAIClient implementations."""
import logging
import os
from typing import Any

from dotenv import load_dotenv

from src.infrastructure.ai_client import AbstractAIClient

logger = logging.getLogger(__name__)

# 让 stage CLI（stages.read / stages.run 等）也能直接读到仓库根的 .env；
# server / loop 各自已 load_dotenv，重复调用无害（不覆盖已存在的 env）。
load_dotenv()


class AIFactory:
    @staticmethod
    def create_client(
        api_key: str | None = None,
        config_dict: dict[str, Any] | None = None,
    ) -> AbstractAIClient:
        config = config_dict or {}
        llm_cfg = config.get("llm", {})
        provider = llm_cfg.get("active_provider", "gemini").lower()

        if provider == "deepseek":
            from src.infrastructure.ai.deepseek_adapter import DeepSeekAdapter
            cfg = llm_cfg.get("deepseek", {})
            key = api_key or os.getenv("DEEPSEEK_API_KEY")
            if not key:
                raise ValueError("DEEPSEEK_API_KEY not found")
            return DeepSeekAdapter(
                api_key=key,
                default_model=cfg.get("model", "deepseek-flash"),
                base_url=cfg.get("base_url", "https://api.deepseek.com"),
                http_timeout=int(llm_cfg.get("api_timeout_seconds", 240)),
            )
        elif provider == "gemini":
            from src.infrastructure.ai.gemini_adapter import GeminiAdapter
            return GeminiAdapter(api_key=api_key)
        else:
            raise ValueError(f"Unknown LLM provider: {provider}")
