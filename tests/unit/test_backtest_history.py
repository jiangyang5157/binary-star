"""本地历史 K 线档案：去重合并 + 区间过滤。"""
from src.backtest.history import load_candles, merge_candles
from src.pipeline.data import Candle


def _c(t, close=100.0):
    return Candle(open_time=t, open=close, high=close + 1, low=close - 1,
                  close=close, volume=1.0, close_time=t + 1)


def test_merge_dedupes_and_sorts(tmp_path):
    cfg = {"data": {"root": str(tmp_path)}}
    merge_candles("XAUTUSDT", "1h", [_c(2), _c(1)], cfg)
    assert [c.open_time for c in load_candles("XAUTUSDT", "1h", cfg)] == [1, 2]

    merge_candles("XAUTUSDT", "1h", [_c(2, 200.0), _c(3)], cfg)
    candles = load_candles("XAUTUSDT", "1h", cfg)
    assert [c.open_time for c in candles] == [1, 2, 3]
    assert candles[1].close == 200.0   # 同 open_time 覆盖


def test_load_filters_range(tmp_path):
    cfg = {"data": {"root": str(tmp_path)}}
    merge_candles("XAUTUSDT", "15m", [_c(i) for i in range(1, 6)], cfg)
    got = load_candles("XAUTUSDT", "15m", cfg, start_ms=2, end_ms=4)
    assert [c.open_time for c in got] == [2, 3, 4]
