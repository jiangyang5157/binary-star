"""Step 3 — 通用宏微观 LLM 观测与分析（策略无关）。

输入：Step 2 的 `FeaturePack` + Step 2.5 的 `SnapshotBundle`（图 + 文本）。
输出：`MarketRead` = {macro, micro, reasoning}，严格枚举，策略据此 switch/when。
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from src.infrastructure.ai_client import AIResponse, VisualMode, VisualPart
from src.infrastructure.ai_factory import AIFactory
from src.pipeline.distill import FeaturePack
from src.pipeline.models import SnapshotBundle
from src.utils.prompt_io import read_prompt_template

log = logging.getLogger("MarketRead")
from src.utils.path_utils import resolve_project_root

# read（读盘）采样参数 = 代码常量（**不进 config、不进 read_key**）。
# 改这里会改变 read 输出但 read_key 不变 → 必须同步 bump keys.READ_VERSION（或以后启用 read_params_hash 方案）；
# 目前没有调它们的需求（0.3 + JSON + thinking off 已跑过 2630+ 次）。进化提议的采样参数在 system.yaml → llm.advice。
READ_TEMPERATURE = 0.3

MACRO_VALUES = ("TREND_UP", "TREND_DOWN", "RANGE", "COILING", "CHAOS")
MICRO_VALUES = ("HOLD", "LONG_LIMIT", "SHORT_LIMIT", "LONG_MARKET", "SHORT_MARKET")

PROMPT_PATH = "config/prompts/market_read.md"


@dataclass
class MarketRead:
    macro: str
    micro: str
    reasoning: str
    raw: Optional[Dict[str, Any]] = None
    macro_confidence: Optional[str] = None   # high|medium|low（旧 reads 缺失时为 None）


def _feature_context(pack: FeaturePack) -> Dict[str, Any]:
    """喂给 LLM 的蒸馏特征（去掉图表用的冗余分布）。"""
    return {
        "macro": {
            "structure": pack.macro.get("structure"),
            "indicators": pack.macro.get("indicators"),
        },
        "micro": {
            "structure": pack.micro.get("structure"),
            "indicators": pack.micro.get("indicators"),
        },
        "regime_booleans": pack.regime,
        "derived": pack.derived,
    }


def _fill(template: str, values: Dict[str, str]) -> str:
    for key, value in values.items():
        template = template.replace(f"<<{key}>>", value)
    return template


def build_prompt(pack: FeaturePack, bundle: SnapshotBundle, sys_cfg: dict,
                 prompt_path: str = PROMPT_PATH) -> str:
    from src.pipeline import profile as _profile
    if prompt_path == PROMPT_PATH:
        prompt_path = _profile.prompt_path()
    tf = sys_cfg["data"]["timeframes"]
    template = read_prompt_template(os.path.join(resolve_project_root(), prompt_path))
    return _fill(template, {
        "SYMBOL": pack.symbol,
        "MACRO_INTERVAL": tf["macro"]["interval"],
        "MICRO_INTERVAL": tf["micro"]["interval"],
        "MACRO_PANORAMA": bundle.macro.text or "(no text)",
        "MICRO_PANORAMA": bundle.micro.text or "(no text)",
        "FEATURE_JSON": json.dumps(_feature_context(pack), ensure_ascii=False, indent=2),
    })


def _extract_json(clean: str) -> Any:
    """先整体解析；失败则从文本里抠出第一个 {...} 块再试（容忍前后说明文字）。"""
    try:
        return json.loads(clean)
    except (json.JSONDecodeError, TypeError):
        pass
    match = re.search(r"\{.*\}", clean, re.S)
    if match:
        try:
            return json.loads(match.group(0))
        except (json.JSONDecodeError, TypeError):
            pass
    return None


def parse_read(text: str) -> MarketRead:
    """解析 LLM 文本为 MarketRead；非法/缺失一律保守回退。"""
    clean = (text or "").strip()
    if clean.startswith("```"):
        clean = clean.split("\n", 1)[-1]
        if clean.rstrip().endswith("```"):
            clean = clean.rstrip()[:-3]
    payload = _extract_json(clean)
    if payload is None:
        log.warning("LLM read unparseable, conservative fallback | text=%r", clean[:500])
        return MarketRead("RANGE", "HOLD", "LLM 输出无法解析，保守回退", raw=None)
    if not isinstance(payload, dict):
        log.warning("LLM read not a JSON object, conservative fallback | text=%r", clean[:500])
        return MarketRead("RANGE", "HOLD", "LLM 输出不是对象，保守回退", raw=None)

    macro = str(payload.get("macro", "")).strip().upper()
    micro = str(payload.get("micro", "")).strip().upper()
    reasoning = str(payload.get("reasoning", "") or "").strip()
    if macro not in MACRO_VALUES:
        macro = "RANGE"
    if micro not in MICRO_VALUES:
        micro = "HOLD"
    conf = str(payload.get("macro_confidence", "") or "").strip().lower()
    if conf not in ("high", "medium", "low"):
        conf = None
    return MarketRead(macro, micro, reasoning or "（无理由）", raw=payload,
                      macro_confidence=conf)


def _build_client(sys_cfg: dict):
    """按 system.yaml → llm（provider/model/base_url/api_timeout_seconds）建 DeepSeek 客户端。"""
    return AIFactory.create_client(config_dict=sys_cfg)


def read_market(pack: FeaturePack, bundle: SnapshotBundle, sys_cfg: dict,
                client: Optional[Any] = None, prompt_path: str = PROMPT_PATH) -> MarketRead:
    client = client or _build_client(sys_cfg)
    model = (sys_cfg.get("llm") or {}).get("model", "deepseek-flash")
    prompt = build_prompt(pack, bundle, sys_cfg, prompt_path)

    visual_parts = None
    if client.visual_mode == VisualMode.IMAGE:
        visual_parts = []
        for tf in (bundle.macro, bundle.micro):
            if tf.png_path and Path(tf.png_path).exists():
                visual_parts.append(VisualPart(
                    mime_type="image/png",
                    data=Path(tf.png_path).read_bytes(),
                    label=tf.interval,
                ))

    from src.utils.run_log import log_event

    t0 = time.monotonic()
    client.begin_session(system_instruction=None, visual_parts=visual_parts, model=model)
    try:
        response = client.generate_content(
            model=model,
            contents=[{"role": "user", "text": prompt}],
            temperature=READ_TEMPERATURE,
            response_json=True,   # API 强制 JSON 输出（DeepSeek response_format=json_object）
        )
    except Exception as exc:
        log_event("read", "error", symbol=pack.symbol, model=model,
                  elapsed_ms=int((time.monotonic() - t0) * 1000), error=str(exc)[:300])
        raise
    finally:
        client.end_session()

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    read = parse_read(response.text if isinstance(response, AIResponse) else str(response))
    log_event("read", "call", symbol=pack.symbol, model=model, elapsed_ms=elapsed_ms,
              macro=read.macro, micro=read.micro,
              fallback=("无法解析" in (read.reasoning or "") or "不是对象" in (read.reasoning or "")))
    return read
