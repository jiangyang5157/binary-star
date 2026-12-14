"""Step 2 蒸馏模块的单元测试（合成数据，不碰网络）。"""
import json

from src.pipeline.data import Candle, RawMarketData
from src.pipeline.distill import distill, persist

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


def _candles(n=300):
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


def test_distill_produces_feature_pack():
    raw = RawMarketData(
        symbol="XAUTUSDT", collected_at="2026-12-14T00:00:00+00:00",
        macro=_candles(), micro=_candles(),
        long_short_ratio=[{"long_short_ratio": 1.8, "timestamp": 1}],
        open_interest=[{"open_interest": 100, "timestamp": 1},
                       {"open_interest": 90, "timestamp": 2}],
    )
    pack = distill(raw, DISTILL_CFG)

    assert pack.symbol == "XAUTUSDT"
    mi = pack.macro["indicators"]
    assert mi["ema"]["21"] is not None
    assert mi["rsi"] is not None
    assert set(mi["kdj"]) == {"k", "d", "j"}
    assert mi["bb"]["upper"] is not None and mi["kc"]["upper"] is not None
    assert pack.macro["structure"]["poc"] is not None

    assert set(pack.regime) >= {
        "IS_TREND", "HAS_CVD_MOMENTUM", "HAS_BULL_FLOW",
        "HAS_RETAIL_LONG_IMBALANCE", "HAS_ABSORPTION_RISK",
    }
    assert all(isinstance(v, bool) for v in pack.regime.values())
    # ls 1.8 > 1.5 → 零售多头失衡
    assert pack.regime["HAS_RETAIL_LONG_IMBALANCE"] is True


def test_distill_empty_candles_is_safe():
    raw = RawMarketData(symbol="XAUTUSDT", collected_at="", macro=[], micro=[])
    pack = distill(raw, DISTILL_CFG)
    assert pack.macro == {"empty": True}
    assert pack.micro == {"empty": True}
    assert pack.regime == {}


def test_persist_writes_features_json(tmp_path):
    raw = RawMarketData(symbol="XAUTUSDT", collected_at="", macro=_candles(), micro=_candles())
    pack = distill(raw, DISTILL_CFG)
    cfg = {"data": {"root": str(tmp_path)}, "paths": {"distill": "distill"}}
    base = persist(pack, cfg)
    assert (base / "features.json").exists()
    data = json.loads((base / "features.json").read_text())
    assert data["symbol"] == "XAUTUSDT"
