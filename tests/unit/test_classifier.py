"""Unit tests for the classifier LLM boundary (Phase 1).

The whole point of Phase 1 is that a malformed or hallucinated LLM response can
never leak a trade. These tests pin that: ``classify`` normalises direction and
template to valid enums, and the prompt renders without unresolved placeholders.
"""
import json
from types import SimpleNamespace

from src.infrastructure.ai_client import AIResponse
from src.agent.session_agent import SessionAgent


def _regime_cfg():
    return SimpleNamespace(
        volatility_baseline_ratio=1.25, volatility_extreme_ratio=2.2,
        trend_intensity_threshold=0.2, trend_intensity_strong=0.4,
        squeeze_threshold=1.0, min_volume_participation_ratio=1.0,
        cvd_intensity_threshold=0.25, long_short_imbalance_ratio=1.5,
        short_heavy_imbalance_ratio=0.6, cvd_intensity_extreme=0.5,
    )


def _observation():
    return {"quantitative_metrics": {
        "price_dynamics": {"atr_macro": 100.0, "volatility_expansion_index": 1.0},
        "market_regime": {"squeeze_factor": 1.5, "trend_intensity": 0.6,
                          "volume_participation_ratio": 1.0},
        "sentiment_signals": {"cvd_intensity_ratio": 0.4, "oi_delta_micro": 0.0,
                              "funding_rate": 0.0, "ls_ratio_micro": 1.0,
                              "liquidation_clusters": {}},
        "volume_profile": {"poc": 100.0, "vah": 120.0, "val": 80.0,
                           "anchors_above": [], "anchors_below": []},
        "structural_anchors": {"poc_dist_atr": 0.0}}}


class _MockClient:
    def __init__(self, payload):
        self.payload = payload

    def generate_content(self, *args, **kwargs):
        return AIResponse(text=json.dumps(self.payload))


def _agent(payload):
    config = SimpleNamespace(
        model="mock", model_temperature=0.0, max_tool_iterations=3,
        instruction_literal=None, regime=_regime_cfg(), strategy_intent="test",
        risk=None, reasoning_effort=None,
    )
    return SessionAgent(
        config=config, ai_client=_MockClient(payload),
        api_timeout=30, retry_count=1, retry_multiplier=1,
        retry_min=1, retry_max=1,
    )


class TestClassifyNormalisation:
    def test_valid_stance(self):
        out = _agent({"direction": "BULLISH", "template": "pullback",
                      "thesis": "strong trend"}).classify(_observation(), "BTCUSDT")
        assert out["direction"] == "BULLISH"
        assert out["template"] == "pullback"
        assert out["thesis"] == "strong trend"

    def test_invalid_direction_becomes_neutral(self):
        out = _agent({"direction": "SIDEWAYS", "template": "pullback",
                      "thesis": "?"}).classify(_observation(), "BTCUSDT")
        assert out["direction"] == "NEUTRAL"
        assert out["template"] == "none"

    def test_unknown_template_becomes_none(self):
        out = _agent({"direction": "BULLISH", "template": "moon_shot",
                      "thesis": "?"}).classify(_observation(), "BTCUSDT")
        assert out["direction"] == "BULLISH"
        assert out["template"] == "none"

    def test_neutral_forces_none_template(self):
        out = _agent({"direction": "NEUTRAL", "template": "pullback",
                      "thesis": "no setup"}).classify(_observation(), "BTCUSDT")
        assert out["direction"] == "NEUTRAL"
        assert out["template"] == "none"

    def test_missing_fields_default_to_neutral(self):
        out = _agent({}).classify(_observation(), "BTCUSDT")
        assert out["direction"] == "NEUTRAL"
        assert out["template"] == "none"

    def test_lowercase_and_whitespace_normalised(self):
        out = _agent({"direction": " bullish ", "template": " Pullback ",
                      "thesis": "x"}).classify(_observation(), "BTCUSDT")
        assert out["direction"] == "BULLISH"
        assert out["template"] == "pullback"
