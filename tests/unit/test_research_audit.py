"""Reusable research harness: one-position simulation, timeout conversion, stats."""
from __future__ import annotations

import pytest

from src.pipeline.strategy_decision.research import (
    DEV_SPLIT_TS, _tf_timeout, integrity_checks, simulate_one_position, split_report, trade_stats,
)

TS = 1_000_000
BARS = [
    {"open_time": TS, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
    {"open_time": TS + 900_000, "open": 100.0, "high": 111.0, "low": 99.0, "close": 110.0},
    {"open_time": TS + 1_800_000, "open": 110.0, "high": 112.0, "low": 109.0, "close": 111.0},
    {"open_time": TS + 2_700_000, "open": 111.0, "high": 112.0, "low": 100.0, "close": 100.0},
]
COST = {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0}


def _dec(ts, ref="d1", side="long", entry=100.0, sl=90.0, tp=110.0, otype="market", limit=None, pto=0):
    oi = {"order_type": otype, "entry": entry, "stop_loss": sl, "take_profit": tp, "pending_timeout_min": pto}
    if limit is not None:
        oi["limit_price"] = limit
    return {"ts": ts, "branch": "test", "decision": {"action": "enter", "side": side, "order_intent": oi}}


def test_timeout_conversion_explicit():
    assert _tf_timeout(48, 60) == 48
    assert _tf_timeout(48, 60) is not None
    assert _tf_timeout(0, 60) is None
    assert _tf_timeout(-1, 60) is None
    with pytest.raises(ValueError):
        _tf_timeout(0.1, 60)


def test_one_position_busy_and_stats_integrity():
    decisions = [_dec(TS + 900_000, "d2"), _dec(TS, "d1")]
    sim = simulate_one_position("XAUTUSDT", decisions, BARS, COST, timeout_hours=0)
    assert sim["enter_signals"] == 2 and sim["busy"] == 1
    assert len(sim["trades"]) == 1 and sim["trades"][0]["exit_reason"] == "tp"
    st = trade_stats(sim["trades"], sim)
    assert st["n"] == 1 and st["net_r"] > 0 and st["tp_n"] == 1
    assert st["by_side"]["long"]["n"] == 1
    chk = integrity_checks("XAUTUSDT", BARS, sim, COST)
    assert all(c["ok"] for c in chk), chk


def test_research_timeout_and_limit_fill():
    # market entry at next open; timeout horizon 1h = 1 macro bar; the fill bar opens
    # after the deadline, so the timeout exit is at that open (entry 100, timeout).
    tb = [{"open_time": 0, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
          {"open_time": 3_600_001, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0}]
    d = _dec(0)
    sim = simulate_one_position("XAUTUSDT", [d], tb, COST, timeout_hours=1, macro_minutes=60)
    assert len(sim["trades"]) == 1 and sim["trades"][0]["exit_reason"] == "timeout"
    # limit: limit 99 below bar1 low? bar1 low 99 -> touch; fill 99; TP 110? bar1 high 111 -> tp
    dl = _dec(TS, otype="limit", limit=99.0, pto=30)
    sim2 = simulate_one_position("XAUTUSDT", [dl], BARS, COST, timeout_hours=0)
    assert len(sim2["trades"]) == 1 and sim2["trades"][0]["entry"] == 99.0
    # untouched limit with too-short pending timeout -> pending_timeout, no trade
    dl2 = _dec(TS, otype="limit", limit=98.0, pto=1)
    bars2 = [BARS[0], BARS[1], BARS[2], BARS[3]]
    sim3 = simulate_one_position("XAUTUSDT", [dl2], bars2, COST, timeout_hours=0)
    assert sim3["trades"] == [] and sim3["pending_timeout"] == 1


def test_split_report_dev_val_full():
    S = DEV_SPLIT_TS
    bars = [{"open_time": S - 1_800_000 + k * 900_000, "open": 100.0, "high": 111.0,
             "low": 99.0, "close": 100.0} for k in range(5)]
    decisions = [_dec(S - 900_000, "d1")]
    r = split_report("XAUTUSDT", decisions, bars, COST, splits=("dev", "val", "full"), timeout_hours=0)
    assert r["splits"]["dev"]["stats"]["n"] == 1
    assert r["splits"]["val"]["stats"]["n"] == 0
    assert r["splits"]["full"]["stats"]["n"] == 1
