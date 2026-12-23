from copy import deepcopy

from src.pipeline.observation.config import load_observation_config
from src.pipeline.observation.liquidation_estimates import (
    METHOD,
    build_liquidation_estimates,
)


def _cfg():
    c = deepcopy(load_observation_config()["liquidation_estimates"])
    c.update(
        lookback_bars=40,
        volume_moving_average_period=3,
        volume_surge_vs_ma_ratio=1.0,
        grid_bins=100,
        gaussian_sigma=1.0,
        grid_padding_atr=1.0,
    )
    return c


def _inputs(taker=1.2):
    start = 1_700_000_000_000
    step = 900_000
    bars = [
        {"open_time": start + i * step, "close": 100.0, "high": 100.5,
         "low": 99.5, "volume": 1.0 if i < 38 else 100.0}
        for i in range(40)
    ]
    oi = [{"ts": b["open_time"], "open_interest": 1000.0 + i}
          for i, b in enumerate(bars)]
    tk = [{"ts": b["open_time"], "long_short_ratio": taker} for b in bars]
    return bars, {"open_interest": oi, "taker_long_short_ratio": tk}


def test_long_and_short_clusters_are_estimated_with_distances():
    bars, derived = _inputs(taker=1.2)
    ts = bars[-1]["open_time"]
    long = build_liquidation_estimates(bars, derived, ts, 100.0, 2.0, _cfg())
    assert long["available"] is True and long["estimated"] is True
    assert long["method"] == METHOD and long["reason"] is None
    assert long["counts"]["long"] == len(long["long_liquidation"]) == 2
    assert long["counts"]["short"] == 0 and long["short_liquidation"] == []
    for c in long["long_liquidation"]:
        assert c["price"] < 100.0
        assert c["distance_atr"] > 0 and c["distance_pct"] < 0
        assert 0 < c["intensity"] <= 1

    bars, derived = _inputs(taker=0.8)
    short = build_liquidation_estimates(bars, derived, ts, 100.0, 2.0, _cfg())
    assert short["counts"]["short"] == len(short["short_liquidation"]) == 2
    assert short["counts"]["long"] == 0
    for c in short["short_liquidation"]:
        assert c["price"] > 100.0 and c["distance_atr"] > 0


def test_estimator_uses_only_known_rows_and_degrades_explicitly():
    bars, derived = _inputs()
    ts = bars[-1]["open_time"]
    base = build_liquidation_estimates(bars, derived, ts, 100.0, 2.0, _cfg())
    future = deepcopy(derived)
    future["open_interest"].append({"ts": ts + 900_000, "open_interest": 999999.0})
    future["taker_long_short_ratio"].append(
        {"ts": ts + 900_000, "long_short_ratio": 0.1}
    )
    assert build_liquidation_estimates(bars, future, ts, 100.0, 2.0, _cfg()) == base

    no_taker = {"open_interest": derived["open_interest"]}
    missing = build_liquidation_estimates(bars, no_taker, ts, 100.0, 2.0, _cfg())
    assert missing["available"] is False
    assert missing["reason"] == "missing_taker_long_short_ratio"
    assert missing["long_liquidation"] == [] and missing["short_liquidation"] == []

    stale = deepcopy(derived)
    stale["open_interest"] = stale["open_interest"][:-10]
    stale["taker_long_short_ratio"] = stale["taker_long_short_ratio"][:-10]
    r = build_liquidation_estimates(bars, stale, ts, 100.0, 2.0, _cfg())
    assert r["available"] is False and r["reason"] == "stale_open_interest"

    c = _cfg(); c["enabled"] = False
    assert build_liquidation_estimates(bars, derived, ts, 100.0, 2.0, c)["reason"] == "disabled"
