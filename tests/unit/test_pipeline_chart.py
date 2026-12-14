"""Step 2.5 快照渲染单元测试（合成数据，真实渲染 PNG）。"""
from pathlib import Path

from src.pipeline.chart import render_snapshots
from src.pipeline.data import Candle, RawMarketData

DISTILL_CFG = {
    "structure": {
        "value_area_ratio": 0.68, "resolution_bins": 40, "atr_period": 14,
        "max_volume_node_count": 3, "high_volume_node_detection_threshold": 0.3,
        "low_volume_node_detection_threshold": 0.1, "min_node_gap_atr": 0.5,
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


def test_render_snapshots_writes_png_and_text(tmp_path):
    raw = RawMarketData(symbol="XAUTUSDT", collected_at="", macro=_candles(), micro=_candles())
    sys_cfg = {
        "data": {
            "root": str(tmp_path),
            "timeframes": {
                "macro": {"interval": "1h"},
                "micro": {"interval": "15m"},
            },
        },
        "paths": {"snapshots": "snapshots"},
    }
    bundle = render_snapshots("XAUTUSDT", raw, sys_cfg, DISTILL_CFG)

    assert bundle.macro.png_path and Path(bundle.macro.png_path).exists()
    assert bundle.micro.png_path and Path(bundle.micro.png_path).exists()
    assert "XAUTUSDT" in bundle.macro.text
    assert "XAUTUSDT" in bundle.micro.text
    assert "POC" in bundle.macro.text.upper() or "VOLUME PROFILE" in bundle.macro.text.upper()
