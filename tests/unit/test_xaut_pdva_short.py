"""Step12 XAUT prior-day VAH rejection short evaluator."""
from __future__ import annotations

from src.pipeline.strategy_decision.config import cost_model, load_decision_config
from src.pipeline.strategy_decision.xaut_pdva_short import evaluate_xaut_pdva_short

# Thursday 2026-04-09 13:45 UTC (bar-open); weekday filter is bar-open UTC.
TS = 1775742300000


def _obs(ts: int = TS):
    return {
        "ts": ts,
        "levels": {"prior_day": {"vah": 100.0, "val": 90.0, "poc": 95.0}},
        "timeframes": {
            "micro": {
                "price": {"high": 102.0, "low": 98.0, "close": 99.0},
                "volatility": {"atr": {"value": 2.0, "percentile": 70.0}},
            }
        },
    }


def _eval(o):
    cfg = load_decision_config("XAUTUSDT")
    assert cfg["strategy"] == "xaut_pdva_short"
    return evaluate_xaut_pdva_short(o, cfg, cfg["risk"], cost_model("XAUTUSDT"), 0)


def test_pdva_short_enter_and_risk():
    r = _eval(_obs())
    assert r["decision"]["action"] == "enter" and r["decision"]["side"] == "short"
    oi = r["decision"]["order_intent"]
    assert oi["order_type"] == "market" and oi["entry"] == 99.0
    assert oi["stop_loss"] == 99.0 + 3.5 * 2.0
    assert oi["take_profit"] == 99.0 - 3.0 * 3.5 * 2.0
    assert oi["reward_risk"] == 3.0
    assert r["risk"]["checks"]["rr"] is True and r["risk"]["checks"]["rr_net"] is True


def test_pdva_short_weekend_and_filters():
    # Saturday 2026-04-11 13:45 UTC -> hold
    r = _eval(_obs(TS + 2 * 86400000))
    assert r["decision"]["action"] == "hold" and "weekend_filter" in r["decision"]["reason_codes"]
    o = _obs(); o["timeframes"]["micro"]["volatility"]["atr"]["percentile"] = 59.0
    r2 = _eval(o)
    assert r2["decision"]["action"] == "hold" and "atr_filter" in r2["decision"]["reason_codes"]
    o = _obs(); o["timeframes"]["micro"]["price"]["close"] = 101.0
    r3 = _eval(o)
    assert r3["decision"]["action"] == "hold" and "no_vah_rejection" in r3["decision"]["reason_codes"]
