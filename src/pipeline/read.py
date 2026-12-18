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
    # LLM 可观测性（2026-12-18 起）：原始响应/思维/用量/结束原因/提示词/重试；
    # 旧 artifacts 没有这些字段（None）→ 兼容；不改变 read_key（派生元数据）。
    raw_text: Optional[str] = None
    reasoning_content: Optional[str] = None
    usage: Optional[Dict[str, Any]] = None
    finish_reason: Optional[str] = None
    prompt_text: Optional[str] = None
    attempts: int = 1
    fallback: bool = False
    fallback_reason: Optional[str] = None


def rule_market_read(pack: FeaturePack, variant: str = "rule_momentum") -> MarketRead:
    """确定性 rule read（0 LLM）：由 features 合成 macro/micro，与 P0-3 的 rule_momentum 同口径。

    - macro：regime 趋势（IS_TREND/IS_TREND_STRONG）+ 宏观 EMA9 vs EMA50；CHAOS→RANGE；SQUEEZING→COILING；
    - micro：rule_momentum 要求 micro 收盘/EMA9/EMA21/RSI 动量对齐（否则 HOLD）；rule_macro_only 只跟 macro。
    """
    reg = pack.regime or {}
    mi = (pack.macro or {}).get("indicators") or {}
    ema = mi.get("ema") or {}
    e9, e50 = float(ema.get("9") or 0), float(ema.get("50") or 0)
    if (reg.get("IS_TREND") or reg.get("IS_TREND_STRONG")) and e9 and e50:
        macro = "TREND_UP" if e9 > e50 else "TREND_DOWN"
    elif reg.get("IS_CHAOS"):
        macro = "RANGE"
    elif reg.get("IS_SQUEEZING"):
        macro = "COILING"
    else:
        macro = "RANGE"
    conf = "high" if reg.get("IS_TREND_STRONG") else ("low" if reg.get("IS_CHAOS") else "medium")
    ni = (pack.micro or {}).get("indicators") or {}
    nl = (pack.micro or {}).get("last") or {}
    mema = ni.get("ema") or {}
    me9, me21 = float(mema.get("9") or 0), float(mema.get("21") or 0)
    mclose = float(nl.get("close") or 0)
    rsi = float(ni.get("rsi") or 50.0)
    if macro == "TREND_UP":
        micro = "LONG_LIMIT" if (variant == "rule_macro_only" or (mclose > me9 and me9 >= me21 and rsi >= 50)) else "HOLD"
    elif macro == "TREND_DOWN":
        micro = "SHORT_LIMIT" if (variant == "rule_macro_only" or (mclose < me9 and me9 <= me21 and rsi <= 50)) else "HOLD"
    else:
        micro = "HOLD"
    return MarketRead(macro=macro, micro=micro, reasoning=f"feature-rule:{variant}",
                      macro_confidence=conf)


def _feature_context(pack: FeaturePack) -> Dict[str, Any]:
    """喂给 LLM 的蒸馏特征（去掉图表用的冗余分布）。

    v2 profile（`schema_version >= 2`）额外带 `v2` 富蒸馏块（flow/derived_series/VP zones/nearest S/R）；
    legacy profile `pack.v2 is None` → 输出与旧完全一致（read prompt 输入不变）。
    """
    out: Dict[str, Any] = {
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
    if pack.v2 is not None:
        out["v2"] = _v2_digest(pack.v2)
    return out


def _v2_digest(v2: Dict[str, Any]) -> Dict[str, Any]:
    """v2 → LLM 摘要（控制 prompt tokens）：P0/P1 关键字段 + nearest S/R + zone 摘要；完整数据留 feature artifact。"""
    flow = v2.get("flow") or {}
    ds = v2.get("derived_series") or {}
    vp = v2.get("vp") or {}
    def _zone(z):
        if not isinstance(z, dict): return None
        return {k: z.get(k) for k in ("type", "source", "low", "high", "width_atr", "strength", "side",
                                      "dist_atr", "touches", "holds", "breaks", "last_touch", "role") if k in z}
    def _side(side):
        d = vp.get(side) or {}
        zs = d.get("zones") or []
        # 摘要：nearest + 最多各 3 个较近 zone（按 dist_atr 绝对值）
        zs2 = sorted(zs, key=lambda z: abs(z.get("dist_atr") or 0))[:6]
        return {"poc": d.get("poc"), "vah": d.get("vah"), "val": d.get("val"),
                "va_width_atr": d.get("va_width_atr"),
                "nearest_support": _zone(d.get("nearest_support")),
                "nearest_resistance": _zone(d.get("nearest_resistance")),
                "zones_top": [_zone(z) for z in zs2]}
    return {
        "version": v2.get("version", 2),
        "flow": {
            "rv24": (flow.get("volatility") or {}).get("rv24"),
            "range24_atr": (flow.get("volatility") or {}).get("range24_atr"),
            "range_pos": (flow.get("volatility") or {}).get("range_pos"),
            "cvd_4": (flow.get("taker") or {}).get("cvd_4"),
            "cvd_8": (flow.get("taker") or {}).get("cvd_8"),
            "divergence_8": (flow.get("taker") or {}).get("divergence_8"),
            "large_trade_z": (flow.get("large_trade") or {}).get("z"),
            "wick_skew": (flow.get("candle") or {}).get("wick_skew"),
            "ret_4": (flow.get("ret") or {}).get("4"), "ret_8": (flow.get("ret") or {}).get("8"),
            "ret_24": (flow.get("ret") or {}).get("24"),
            "rsi": flow.get("rsi"),
        },
        "derived_series": {
            "oi": {"last": (ds.get("oi") or {}).get("last"),
                   "delta_pct": (ds.get("oi") or {}).get("delta_pct"), "pct": (ds.get("oi") or {}).get("pct")},
            "ls": {"last": (ds.get("ls") or {}).get("last"),
                   "delta_pct": (ds.get("ls") or {}).get("delta_pct"), "pct": (ds.get("ls") or {}).get("pct"),
                   "z": (ds.get("ls") or {}).get("z")},
            "funding": {"last": (ds.get("funding") or {}).get("last"),
                        "mean_24h": (ds.get("funding") or {}).get("mean_24h"),
                        "pct": (ds.get("funding") or {}).get("pct")},
            "liquidations": ds.get("liquidations"),
        },
        "vp": {"macro": _side("macro"), "micro": _side("micro"),
               "prior": vp.get("prior"),
               "note": "完整 zones/derived 序列在 feature artifact；这里为摘要"},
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
        return MarketRead("RANGE", "HOLD", "LLM 输出无法解析，保守回退", raw=None,
                          fallback=True, fallback_reason="unparseable")
    if not isinstance(payload, dict):
        log.warning("LLM read not a JSON object, conservative fallback | text=%r", clean[:500])
        return MarketRead("RANGE", "HOLD", "LLM 输出不是对象，保守回退", raw=None,
                          fallback=True, fallback_reason="not_object")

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
    last_read: Optional[MarketRead] = None
    attempts = 0
    for attempt in range(2):   # 空响应/解析失败/API 异常 → 重试 1 次；不把 fallback 当正常结果缓存
        attempts += 1
        try:
            client.begin_session(system_instruction=None, visual_parts=visual_parts, model=model)
            try:
                response = client.generate_content(
                    model=model,
                    contents=[{"role": "user", "text": prompt}],
                    temperature=READ_TEMPERATURE,
                    response_json=True,   # API 强制 JSON 输出（DeepSeek response_format=json_object）
                )
            finally:
                client.end_session()
        except Exception as exc:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            log_event("read", "error", symbol=pack.symbol, model=model,
                      elapsed_ms=elapsed_ms, attempt=attempts, error=str(exc)[:300])
            if attempt == 0:
                continue
            raise
        text = response.text if isinstance(response, AIResponse) else str(response)
        text = (text or "").strip()
        usage = None; reasoning = None; finish_reason = None
        if isinstance(response, AIResponse):
            u = response.usage
            if u is not None:
                usage = {"in": getattr(u, "prompt_token_count", None), "out": getattr(u, "candidates_token_count", None),
                         "total": getattr(u, "total_token_count", None)}
            reasoning = response.reasoning_content
            finish_reason = response.finish_reason
        if not text:
            read = MarketRead("RANGE", "HOLD", "LLM 空响应，保守回退", raw=None,
                              fallback=True, fallback_reason="empty_response")
        else:
            read = parse_read(text)
        read.raw_text = text or None
        read.reasoning_content = reasoning
        read.usage = usage
        read.finish_reason = finish_reason
        read.prompt_text = prompt
        read.attempts = attempts
        last_read = read
        if not read.fallback:
            break

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    read = last_read or MarketRead("RANGE", "HOLD", "LLM 空响应，保守回退", fallback=True, fallback_reason="empty_response")
    log_event("read", "call", symbol=pack.symbol, model=model, elapsed_ms=elapsed_ms,
              macro=read.macro, micro=read.micro, fallback=bool(read.fallback), attempts=read.attempts,
              tokens=(read.usage or {}).get("total"), finish_reason=read.finish_reason)
    return read
