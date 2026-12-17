"""LLM read raw 可观测性：raw_text/reasoning/usage/finish_reason/prompt/retries/fallback。"""
from __future__ import annotations

from src.infrastructure.ai_client import AIResponse, UsageMetadata, VisualMode
from src.pipeline.data import load_system_config
from src.pipeline.distill import FeaturePack
from src.pipeline.models import SnapshotBundle, TimeframeSnapshot
from src.pipeline.read import read_market


class FakeClient:
    visual_mode = VisualMode.TEXT

    def __init__(self, responses):
        self.responses = list(responses); self.calls = 0

    def begin_session(self, **kw): pass
    def end_session(self): pass

    def generate_content(self, **kw):
        r = self.responses[self.calls]; self.calls += 1
        if isinstance(r, Exception):
            raise r
        return r


def _pack_pair():
    pack = FeaturePack(symbol="BTCUSDT", distilled_at="", macro={"structure": {}, "indicators": {}},
                       micro={"structure": {}, "indicators": {}}, regime={}, derived={})
    bundle = SnapshotBundle(symbol="BTCUSDT", generated_at="",
                            macro=TimeframeSnapshot("1h", None, "macro panorama"),
                            micro=TimeframeSnapshot("15m", None, "micro panorama"))
    return pack, bundle


def _ok(text='{"macro":"RANGE","micro":"HOLD","macro_confidence":"medium","reasoning":"ok"}'):
    return AIResponse(text=text, reasoning_content="thinking...", finish_reason="stop",
                      usage=UsageMetadata(total_token_count=130, prompt_token_count=100, candidates_token_count=30))


def test_read_market_captures_raw_trace():
    cfg = load_system_config(); pack, bundle = _pack_pair()
    client = FakeClient([_ok()])
    rd = read_market(pack, bundle, cfg, client=client)
    assert rd.macro == "RANGE" and rd.micro == "HOLD" and rd.fallback is False
    assert rd.raw_text and '"macro":"RANGE"' in rd.raw_text
    assert rd.reasoning_content == "thinking..."
    assert rd.finish_reason == "stop" and rd.attempts == 1
    assert rd.usage == {"in": 100, "out": 30, "total": 130}
    assert rd.prompt_text and "Market" not in rd.prompt_text[:20]  # prompt 文本已捕获
    assert client.calls == 1


def test_read_market_retries_empty_then_success():
    cfg = load_system_config(); pack, bundle = _pack_pair()
    client = FakeClient([_ok(""), _ok()])
    rd = read_market(pack, bundle, cfg, client=client)
    assert client.calls == 2 and rd.attempts == 2 and rd.fallback is False
    assert rd.raw_text and rd.reasoning_content == "thinking..."


def test_read_market_empty_after_retry_is_flagged_fallback():
    cfg = load_system_config(); pack, bundle = _pack_pair()
    client = FakeClient([_ok(""), _ok("")])
    rd = read_market(pack, bundle, cfg, client=client)
    assert client.calls == 2 and rd.attempts == 2
    assert rd.fallback is True and rd.fallback_reason == "empty_response"
    assert rd.macro == "RANGE" and rd.micro == "HOLD"
