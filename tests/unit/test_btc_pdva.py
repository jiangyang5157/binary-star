"""Step13 BTC PDVA (prior-day Value Area mean reversion; 21/55 + px55; no EMA200)."""
from __future__ import annotations

from src.pipeline.strategy_decision.btc_pdva import evaluate_btc_pdva
from src.pipeline.strategy_decision.config import cost_model, load_decision_config

# Thursday 2026-04-09 13:45 UTC (bar-open) -> weekday NY overlap 12-17 UTC.
TS = 1775742300000


def _obs(side: str = "long", ts: int = TS):
    e21, e55, mclose = (110.0, 100.0, 120.0) if side == "long" else (100.0, 110.0, 80.0)
    o = {
        "ts": ts,
        "levels": {"prior_day": {"val": 92.0, "vah": 102.0, "poc": 97.0}},
        "timeframes": {"macro": {"price": {"close": mclose}, "trend": {"ema": {"21": {"value": e21}, "55": {"value": e55}}}},
                       "micro": {"price": {"high": 105.0, "low": 90.0, "close": 95.0},
                                 "volatility": {"atr": {"value": 2.0, "percentile": 40.0}}}},
    }
    return o


def _eval(o):
    cfg = load_decision_config("BTCUSDT")
    assert cfg["strategy"] == "btc_pdva"
    return evaluate_btc_pdva(o, cfg, cfg["risk"], cost_model("BTCUSDT"), 0)


def test_btc_pdva_long_val_sweep_and_risk():
    r = _eval(_obs("long"))
    assert r["decision"]["action"] == "enter" and r["decision"]["side"] == "long"
    oi = r["decision"]["order_intent"]
    assert oi["entry"] == 95.0 and oi["stop_loss"] == 95.0 - 3.5 * 2.0
    assert oi["take_profit"] == 95.0 + 3.0 * 3.5 * 2.0
    assert oi["reward_risk"] == 3.0
    assert r["risk"]["checks"]["rr"] is True and r["risk"]["checks"]["rr_net"] is True


def test_btc_pdva_short_vah_rejection():
    o = _obs("short")
    o["timeframes"]["micro"]["price"] = {"high": 105.0, "low": 90.0, "close": 98.0}
    r = _eval(o)
    assert r["decision"]["action"] == "enter" and r["decision"]["side"] == "short"
    oi = r["decision"]["order_intent"]
    assert oi["entry"] == 98.0 and oi["stop_loss"] == 98.0 + 3.5 * 2.0
    assert oi["take_profit"] == 98.0 - 3.0 * 3.5 * 2.0


def test_btc_pdva_weekend_and_no_setup_hold():
    # Saturday 2026-04-11 13:45 UTC -> hold
    r = _eval(_obs("long", TS + 2 * 86400000))
    assert r["decision"]["action"] == "hold" and "session_filter" in r["decision"]["reason_codes"]
    o = _obs("long"); o["timeframes"]["micro"]["price"]["close"] = 91.0
    r2 = _eval(o)
    assert r2["decision"]["action"] == "hold" and "no_pdva_setup" in r2["decision"]["reason_codes"]
