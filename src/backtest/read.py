"""Backtest 用的可插拔 read（stub = 确定性规则，不花 LLM）。"""
from __future__ import annotations

from src.pipeline.distill import FeaturePack
from src.pipeline.read import MarketRead


def stub_read(features: FeaturePack) -> MarketRead:
    """用 regime 布尔 + 指标做确定性代理读盘（便宜、可回放几千根）。"""
    regime = features.regime or {}
    macro_ind = (features.macro or {}).get("indicators") or {}
    micro_ind = (features.micro or {}).get("indicators") or {}
    macro_struct = (features.macro or {}).get("structure") or {}
    price = float(((features.micro or {}).get("last") or {}).get("close") or 0.0)
    poc = float(macro_struct.get("poc") or price)
    trend = float(macro_ind.get("trend_intensity") or 0.0)

    if regime.get("IS_CHAOS"):
        return MarketRead("CHAOS", "HOLD", "stub: chaos")
    if regime.get("IS_SQUEEZING") and not regime.get("IS_TREND"):
        return MarketRead("COILING", "HOLD", "stub: coiling")
    if regime.get("IS_TREND") or regime.get("IS_TREND_STRONG"):
        if trend > 0:
            return MarketRead("TREND_UP", "LONG_LIMIT", "stub: uptrend pullback")
        return MarketRead("TREND_DOWN", "SHORT_LIMIT", "stub: downtrend pullback")
    micro = "LONG_LIMIT" if (price and price < poc) else "SHORT_LIMIT"
    return MarketRead("RANGE", micro, "stub: range fade")
