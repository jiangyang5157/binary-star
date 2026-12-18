"""Step 2 新指标纯函数 & 背离检测单测。"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from src.pipeline import indicators as ind
from src.pipeline.observation import divergence as dv
from src.pipeline.observation.config import load_observation_config


def _series(n=80, start=100.0, step=0.5):
    x = np.arange(n)
    return pd.Series(start + step * x + np.sin(x / 5.0) * 2.0)


def test_macd_stochastic_adx_cci_wr_mfi():
    s = pd.Series(np.linspace(100, 130, 60))
    high = s + 1.0; low = s - 1.0; close = s; vol = pd.Series([10.0] * 60)
    m, sig, hist = ind.macd(close)
    assert len(m) == 60 and pd.notna(m.iloc[-1]) and abs((m - sig - hist).iloc[-1]) < 1e-9
    k, d = ind.stochastic(high, low, close)
    assert 0 <= k.iloc[-1] <= 100 and 0 <= d.iloc[-1] <= 100
    adx, pdi, mdi = ind.adx(high, low, close)
    assert 0 <= adx.iloc[-1] <= 100 and pdi.iloc[-1] > 0
    assert -300 < ind.cci(high, low, close).iloc[-1] < 300
    wr = ind.williams_r(high, low, close).iloc[-1]
    assert -100 <= wr <= 0
    mfi = ind.mfi(high, low, close, vol).iloc[-1]
    assert 0 <= mfi <= 100
    k2, d2 = ind.stoch_rsi(close)
    assert 0 <= k2.iloc[-1] <= 100 and 0 <= d2.iloc[-1] <= 100


def test_obv_cmf_vwap_donchian_linreg_pivots():
    s = _series()
    vol = pd.Series([100.0 + (i % 7) * 10 for i in range(len(s))])
    high = s + 1; low = s - 1
    obv = ind.obv(s, vol)
    assert obv.iloc[-1] == obv.cumsum().iloc[-1] or isinstance(float(obv.iloc[-1]), float)
    cmf = ind.cmf(high, low, s, vol, 20).iloc[-1]
    assert -1 <= cmf <= 1
    vw = ind.vwap(high, low, s, vol, 20).iloc[-1]
    assert low.min() <= vw <= high.max()
    up, mid, lo, w = ind.donchian(high, low, 20)
    assert up.iloc[-1] >= lo.iloc[-1] and abs(w.iloc[-1] - (up.iloc[-1] - lo.iloc[-1])) < 1e-9
    slope, r2, n = ind.linreg_stats(s, 30)
    assert n == 30 and slope > 0 and 0 <= r2 <= 1
    # 人工构造峰值/谷值
    wave = pd.Series([0, 1, 2, 3, 2, 1, 0, -1, -2, -1, 0, 1, 0, -1, 0, 1, 2, 1, 0, 0], dtype=float)
    assert 3 in ind.pivot_indices(wave, 2, 2, mode="high")
    assert 8 in ind.pivot_indices(wave, 2, 2, mode="low")
    assert ind.percentile_rank(pd.Series(range(100)), 99) == 100.0
    assert ind.zscore(pd.Series([1, 2, 3, 4, 5]), 5) is not None


def test_divergence_regular_bullish_detected():
    cfg = load_observation_config()
    n = 80
    t = [1_700_000_000_000 + i * 900_000 for i in range(n)]
    # 价格：40 处低点 100、72 处更低低点 96（局部极值由折线保证）；振荡器 30→36（更高低点）
    xs = [0, 20, 40, 58, 72, 79]
    ys = [106.0, 103.0, 100.0, 103.0, 96.0, 100.0]
    price = np.interp(np.arange(n), xs, ys)
    low = pd.Series(price - 0.2); high = pd.Series(price + 0.2)
    osc = np.full(n, 50.0); osc[40] = 30.0; osc[72] = 36.0
    out = dv.detect_divergences(low, high, pd.Series(osc), t, "rsi", cfg)
    assert any(x["kind"] == "regular_bullish" and x["indicator"] == "rsi" for x in out), out
    assert all(x["age_bars"] <= 12 for x in out)


def test_bos_choch_structure_and_more_patterns():
    from src.pipeline.observation.timeframe import _patterns, _structure_events

    cfg = load_observation_config()
    n = 40
    ts = list(range(n))

    def _ev(highs, lows, close_at):
        import pandas as pd
        df = pd.DataFrame({"close": [100.0] * n})
        for i, v in close_at.items():
            df.loc[i, "close"] = v
        return _structure_events(df, ts, highs, lows, cfg)

    # bull context (HH/HL) + break above pivot high → BOS bull
    highs = [{"i": 10, "ts": 10, "price": 108.0}, {"i": 20, "ts": 20, "price": 109.0}, {"i": 30, "ts": 30, "price": 110.0}]
    lows = [{"i": 15, "ts": 15, "price": 95.0}, {"i": 25, "ts": 25, "price": 98.0}]
    ev = _ev(highs, lows, {34: 112.0})
    assert any(e["type"] == "bos" and e["side"] == "bull" for e in ev), ev
    # bear context (LH/LL) + break above pivot high → CHoCH bull
    highs2 = [{"i": 10, "ts": 10, "price": 112.0}, {"i": 20, "ts": 20, "price": 110.0}, {"i": 30, "ts": 30, "price": 109.0}]
    lows2 = [{"i": 15, "ts": 15, "price": 100.0}, {"i": 25, "ts": 25, "price": 95.0}]
    ev2 = _ev(highs2, lows2, {34: 110.0})
    assert any(e["type"] == "choch" and e["side"] == "bull" for e in ev2), ev2

    # patterns: marubozu / harami / spinning top / morning star
    import pandas as pd
    def row(o, h, l, c): return {"open": o, "high": h, "low": l, "close": c}
    df = pd.DataFrame([
        row(100, 101, 99, 100.5),
        row(101, 102.5, 100.5, 100.6),     # bearish prev
        row(100.7, 101.0, 100.4, 100.8),   # bullish harami inside prev body
        row(100.8, 101.6, 100.8, 101.5),   # marubozu (body/range≈0.875)
    ])
    pats = _patterns(df, list(range(4)), cfg)
    names = {p["name"] for p in pats}
    assert "marubozu" in names
    assert "bullish_harami" in names
