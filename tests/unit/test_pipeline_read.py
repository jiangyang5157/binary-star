"""Step 3 LLM 读盘单元测试（假 client，不碰网络）。"""
from src.infrastructure.ai_client import AIResponse, VisualMode
from src.pipeline.models import SnapshotBundle, TimeframeSnapshot
from src.pipeline.distill import FeaturePack
from src.pipeline.read import build_prompt, parse_read, read_market

SYS_CFG = {
    "data": {"timeframes": {"macro": {"interval": "1h"}, "micro": {"interval": "15m"}}},
    "llm": {"provider": "deepseek", "model": "deepseek-flash"},
}


def _pack():
    return FeaturePack(
        symbol="XAUTUSDT", distilled_at="",
        macro={"structure": {}, "indicators": {}},
        micro={"structure": {}, "indicators": {}},
        regime={"IS_TREND": True}, derived={},
    )


def _bundle():
    return SnapshotBundle(
        symbol="XAUTUSDT", generated_at="",
        macro=TimeframeSnapshot("1h", None, "macro panoroma text"),
        micro=TimeframeSnapshot("15m", None, "micro panoroma text"),
    )


class FakeClient:
    visual_mode = VisualMode.NONE

    def __init__(self, text):
        self.text = text
        self.begun = False
        self.ended = False

    def begin_session(self, **kwargs):
        self.begun = True

    def end_session(self):
        self.ended = True

    def generate_content(self, model, contents, **kwargs):
        return AIResponse(text=self.text)


def test_parse_read_valid():
    r = parse_read('{"macro": "TREND_UP", "micro": "LONG_LIMIT", "reasoning": "ok"}')
    assert (r.macro, r.micro, r.reasoning) == ("TREND_UP", "LONG_LIMIT", "ok")


def test_parse_read_fences_and_invalid():
    r = parse_read('```json\n{"macro": "RANGE", "micro": "HOLD", "reasoning": "x"}\n```')
    assert r.macro == "RANGE"
    assert parse_read("not json").macro == "RANGE"
    inv = parse_read('{"macro": "FOO", "micro": "BAR", "reasoning": "x"}')
    assert (inv.macro, inv.micro) == ("RANGE", "HOLD")


def test_read_market_uses_client():
    fake = FakeClient('{"macro": "TREND_DOWN", "micro": "SHORT_MARKET", "reasoning": "down"}')
    r = read_market(_pack(), _bundle(), SYS_CFG, client=fake)
    assert (r.macro, r.micro) == ("TREND_DOWN", "SHORT_MARKET")
    assert fake.begun and fake.ended


def test_build_prompt_fills_placeholders():
    prompt = build_prompt(_pack(), _bundle(), SYS_CFG)
    assert "XAUTUSDT" in prompt
    assert "<<SYMBOL>>" not in prompt
    assert "macro panoroma text" in prompt


def test_parse_read_tolerates_surrounding_text():
    """LLM 偶尔在 JSON 前后加说明文字，不应触发保守回退。"""
    from src.pipeline.read import parse_read

    assert parse_read('{"macro":"TREND_UP","micro":"LONG_LIMIT"}').macro == "TREND_UP"
    assert parse_read('```json\n{"macro":"RANGE","micro":"HOLD"}\n```').macro == "RANGE"
    r = parse_read('Here is my analysis:\n{"macro":"TREND_DOWN","micro":"SHORT_MARKET"}')
    assert r.macro == "TREND_DOWN" and r.micro == "SHORT_MARKET"
    r = parse_read('{"macro":"RANGE","micro":"HOLD"} hope this helps')
    assert r.macro == "RANGE" and r.micro == "HOLD"


def test_parse_read_garbage_falls_back():
    from src.pipeline.read import parse_read

    r = parse_read("I cannot analyze this.")
    assert r.macro == "RANGE" and r.micro == "HOLD"
    assert "无法解析" in r.reasoning
