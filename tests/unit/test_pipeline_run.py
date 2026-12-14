"""Step 1→5 一条龙集成测试（合成数据 + 假 LLM，不碰网络/绘图）。"""
import json

from src.infrastructure.ai_client import AIResponse, VisualMode
from src.pipeline.data import Candle, RawMarketData, persist
from src.pipeline.models import SnapshotBundle, TimeframeSnapshot
import src.pipeline.run as runmod

DISTILL_CFG = {
    "structure": {
        "value_area_ratio": 0.68, "resolution_bins": 40, "atr_period": 14,
        "max_volume_node_count": 3, "high_volume_node_detection_threshold": 0.3,
        "low_volume_node_detection_threshold": 0.1, "min_node_gap_atr": 0.5,
    },
    "indicators": {
        "ema_periods": [9, 21], "rsi_period": 14,
        "kdj": {"period": 9, "k_smooth": 3, "d_smooth": 3},
        "bollinger": {"period": 20, "std_dev": 2.0},
        "keltner": {"period": 20, "multiplier": 1.5},
        "trend_lookback": 20, "volume_ma_period": 21,
        "cvd_window": 24, "volatility_baseline_window": 30,
    },
    "regime": {
        "trend_intensity_threshold": 0.2, "trend_intensity_strong": 0.4,
        "volatility_baseline_ratio": 1.25, "volatility_extreme_ratio": 2.2,
        "squeeze_threshold": 1.0, "min_volume_participation_ratio": 1.0,
        "cvd_intensity_threshold": 0.25, "cvd_intensity_extreme": 0.5,
        "long_short_imbalance_ratio": 1.5, "short_heavy_imbalance_ratio": 0.6,
    },
}


def _candles(n=120):
    out = []
    for i in range(n):
        base = 100 + i * 0.1
        quote = (100 + i) * base
        out.append(Candle(
            open_time=i * 60000, open=base, high=base + 1, low=base - 1,
            close=base + 0.5, volume=100 + i, close_time=i * 60000 + 59999,
            quote_volume=quote, trades=10,
            taker_buy_base=(50 + i * 0.5), taker_buy_quote=quote * 0.6,
        ))
    return out


class FakeClient:
    visual_mode = VisualMode.NONE

    def __init__(self, text):
        self.text = text

    def begin_session(self, **kwargs):
        pass

    def end_session(self):
        pass

    def generate_content(self, model, contents, **kwargs):
        return AIResponse(text=self.text)


def test_run_chain_synthetic(tmp_path, monkeypatch):
    sys_cfg = {
        "data": {"root": str(tmp_path), "timeframes": {
            "macro": {"interval": "1h"}, "micro": {"interval": "15m"}}},
        "paths": {"klines": "klines", "derived": "derived", "snapshots": "snapshots", "distill": "distill"},
        "llm": {"provider": "deepseek", "model": "deepseek-flash"},
    }
    persist(RawMarketData(symbol="XAUTUSDT", collected_at="",
                          macro=_candles(), micro=_candles()), sys_cfg)

    monkeypatch.setattr(runmod, "render_snapshots", lambda *a, **k: SnapshotBundle(
        "XAUTUSDT", "", TimeframeSnapshot("1h", None, "macro"), TimeframeSnapshot("15m", None, "micro")))

    fake = FakeClient('{"macro": "TREND_UP", "micro": "LONG_LIMIT", "reasoning": "synthetic"}')
    result = runmod.run("XAUTUSDT", ["vp_trend", "vp_range"],
                        sys_cfg=sys_cfg, distill_cfg=DISTILL_CFG, client=fake, execute=True)

    assert result["read"].macro == "TREND_UP"
    assert result["read"].micro == "LONG_LIMIT"
    assert len(result["actions"]) == 2
    # vp_range only does RANGE -> must hold; vp_trend may or may not produce an order
    vf = [a for a in result["actions"] if a.strategy_id == "vp_range"][0]
    assert vf.is_hold
    # 每次运行归档到 runs/<run_id>/，并记录策略/系统版本
    assert (result["run_dir"] / "decision.json").exists()
    assert (result["run_dir"] / "features.json").exists()
    decision = json.loads((result["run_dir"] / "decision.json").read_text())
    assert decision["system_version"]
    assert "execution" in decision
    assert decision["price"]["micro_close"] is not None
    assert all(a["strategy_version"] for a in decision["actions"])
    # live 决策登记进 sidecar（reads/_live.jsonl）→ 数据集可合并
    live_path = tmp_path / "XAUTUSDT" / "reads" / "_live.jsonl"
    assert live_path.exists()
    rec = json.loads(live_path.read_text().splitlines()[-1])
    assert rec["key"] and rec["ts"] is not None and rec["run_id"] == result["run_id"]
    if result["chosen"] is not None:
        assert rec["chosen"]["strategy_id"] == result["chosen"].strategy_id


def test_run_no_llm_stub(tmp_path, monkeypatch):
    sys_cfg = {
        "data": {"root": str(tmp_path), "timeframes": {
            "macro": {"interval": "1h"}, "micro": {"interval": "15m"}}},
        "paths": {"klines": "klines", "derived": "derived", "snapshots": "snapshots", "distill": "distill"},
    }
    persist(RawMarketData(symbol="XAUTUSDT", collected_at="",
                          macro=_candles(), micro=_candles()), sys_cfg)
    monkeypatch.setattr(runmod, "render_snapshots", lambda *a, **k: SnapshotBundle(
        "XAUTUSDT", "", TimeframeSnapshot("1h", None, ""), TimeframeSnapshot("15m", None, "")))
    result = runmod.run("XAUTUSDT", ["vp_trend"], sys_cfg=sys_cfg,
                        distill_cfg=DISTILL_CFG, stub_read=True)
    assert result["read"].micro == "HOLD"
    assert result["chosen"] is None


def test_strategy_hash_and_system_version():
    from src.strategies.base import strategy_hash, system_version

    vp = strategy_hash("vp_trend")
    vf = strategy_hash("vp_range")
    assert len(vp) == 12 and len(vf) == 12
    assert vp != vf           # 不同策略 → 不同 hash
    assert len(system_version()) == 12
