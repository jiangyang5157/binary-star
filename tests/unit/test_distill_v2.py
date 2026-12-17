"""Distill v2（schema_version: 2）门控：legacy 输出不变；v2 附加 P0/P1 字段。"""
from __future__ import annotations

import random

from src.pipeline.data import Candle, RawMarketData
from src.pipeline.distill import distill, load_distill_config


def _candles(n=120, step=900_000, start=1_700_000_000_000, base=100.0):
    rnd = random.Random(7); out = []; price = base
    for i in range(n):
        o = price; price *= 1 + rnd.uniform(-0.002, 0.002)
        h = max(o, price) * (1 + rnd.uniform(0, 0.002)); l = min(o, price) * (1 - rnd.uniform(0, 0.002))
        c = price; vol = 1000 + rnd.uniform(-200, 200)
        out.append(Candle(open_time=start + i * step, open=o, high=h, low=l, close=c, volume=vol,
                          close_time=start + (i + 1) * step - 1, quote_volume=vol * c, trades=100,
                          taker_buy_base=vol * 0.5, taker_buy_quote=vol * c * 0.5))
    return out


def _raw():
    micro = _candles(120); macro = _candles(120, step=3_600_000)
    t = micro[-1].open_time
    oi = [{"ts": t - i * 3_600_000, "open_interest": 1000.0 + i} for i in range(0, 30)][::-1]
    ls = [{"ts": t - i * 3_600_000, "long_short_ratio": 1.2 + 0.01 * i} for i in range(0, 30)][::-1]
    fr = [{"ts": t - i * 8 * 3_600_000, "funding_rate": 0.0001} for i in range(0, 10)][::-1]
    return RawMarketData(symbol="BTCUSDT", collected_at="2026-01-01T00:00:00+00:00", macro=macro, micro=micro,
                         open_interest=oi, long_short_ratio=ls, funding_rate=fr, liquidations=[])


def test_legacy_distill_has_no_v2_fields():
    cfg = load_distill_config("config/timeframes/15m_1h/distill.yaml")
    pack = distill(_raw(), cfg)
    assert pack.v2 is None
    assert set(pack.macro["structure"].keys()) == {"poc", "vah", "val", "hvn", "lvn"}
    assert "v2" not in pack.macro


def test_v2_distill_adds_p0_p1_fields_and_keeps_legacy_keys():
    cfg = load_distill_config("config/timeframes/15m_1h_v2/distill.yaml")
    pack = distill(_raw(), cfg)
    assert pack.v2 is not None and pack.v2["version"] == 2
    v2 = pack.v2
    # P0: derived series + volatility
    assert {"oi", "ls", "funding", "liquidations"} <= set(v2["derived_series"].keys())
    assert "delta_pct" in v2["derived_series"]["oi"]
    assert v2["flow"]["available"] is True
    assert "rv24" in v2["flow"]["volatility"]
    assert "cvd_8" in v2["flow"]["taker"]
    # P1: VP zones / nearest S&R / evolution placeholder
    vp = v2["vp"]
    assert {"poc", "vah", "val", "va_width_atr", "zones", "nearest_support", "nearest_resistance"} <= set(vp["macro"].keys())
    assert vp["prior"]["available"] is False
    for z in vp["macro"]["zones"]:
        assert {"type", "low", "high", "width_atr", "strength", "side", "touches", "holds", "breaks", "role"} <= set(z.keys())
    assert len(vp["macro"]["zones"]) > 0 or vp["macro"]["poc"] is not None
    # legacy keys still present unchanged
    assert {"poc", "vah", "val", "hvn", "lvn"} <= set(pack.macro["structure"].keys())
    assert {"EMA" if False else "ema", "rsi", "atr"} <= set(pack.macro["indicators"].keys())
