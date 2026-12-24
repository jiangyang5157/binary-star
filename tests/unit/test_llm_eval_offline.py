"""Tests for Stage 1: Light Gate, live hard guard, and offline LLM evaluator."""
from __future__ import annotations

import json

import pytest

from src.pipeline.llm_strategy.eval_offline import (
    estimate_rmb_cost,
    evaluate_llm_records,
    render_eval_markdown,
    run_offline_batch,
)
from src.pipeline.llm_strategy.light_gate import (
    LightGateConfig,
    evaluate_light_gate,
    filter_gated_cutoffs,
)
from src.pipeline.llm_strategy.validation import check_live_hard_guard
from src.store.paths import klines_path

H = 3_600_000
M = 900_000
CUTOFF = 1_790_000_400_000  # exact 1h multiple (01:00Z-like)
# Make sure CUTOFF % H == 0
CUTOFF = (CUTOFF // H) * H


def _obs(
    ts: int,
    *,
    price: float = 100.0,
    atr: float = 2.0,
    atr_pct: float = 55.0,
    pd_vah: float = 105.0,
    pd_val: float = 95.0,
    pd_poc: float = 100.5,
    macro_events: list | None = None,
    flags: dict | None = None,
    quality_ok: bool = True,
) -> dict:
    return {
        "ts": ts,
        "key": f"obs_{ts}",
        "context": {"last_price": price},
        "quality": {"ok": quality_ok, "warnings": [], "missing": []},
        "levels": {
            "prior_day": {"date": "2026-10-01", "vah": pd_vah, "val": pd_val, "poc": pd_poc},
            "nearest_support": {"center": 98.0, "sources": ["vp"], "types": ["HVN"], "strength": 0.5},
            "nearest_resistance": {"center": 102.0, "sources": ["vp"], "types": ["HVN"], "strength": 0.5},
        },
        "timeframes": {
            "micro": {
                "price": {"close": price},
                "volatility": {"atr": {"value": atr, "percentile": atr_pct}},
                "vp": {"poc": 100.0, "vah": 101.0, "val": 99.0},
            },
            "macro": {
                "price": {"close": price},
                "volatility": {"atr": {"value": atr * 2.0, "percentile": atr_pct}},
                "vp": {"poc": 100.0, "vah": 102.0, "val": 98.0},
                "events": macro_events or [],
            },
        },
        "regime": {"flags": flags or {}},
        "positioning": {},
        "liquidation_estimates": {"available": False},
        "cross_asset": {},
    }


def test_light_gate_triggers_and_cooldown():
    # Low volatility blocked even if near prior-day POC
    r_low = evaluate_light_gate(_obs(CUTOFF - M, atr_pct=15.0, pd_poc=100.1))
    assert r_low.triggered is False and r_low.blocked_reason == "low_volatility"

    # Quiet bar far from VA with no events/flags -> no trigger
    r_quiet = evaluate_light_gate(_obs(CUTOFF - M, atr_pct=50.0, pd_vah=110.0, pd_val=90.0, pd_poc=110.0))
    assert r_quiet.triggered is False and r_quiet.blocked_reason == "no_trigger"

    # Near prior-day VAH (dist = 0.25 ATR <= 0.4) -> triggers
    r_va = evaluate_light_gate(_obs(CUTOFF - M, price=100.0, atr=2.0, pd_vah=100.5, pd_val=90.0, pd_poc=90.0))
    assert r_va.triggered is True and "near_prior_day_va" in r_va.reasons

    # Fresh macro breakout + vol expansion
    r_ev = evaluate_light_gate(_obs(
        CUTOFF - M, atr_pct=80.0, pd_vah=120.0, pd_val=80.0, pd_poc=80.0,
        macro_events=[{"type": "breakout", "bars_ago": 0}],
        flags={"macro_expanding": True},
    ))
    assert r_ev.triggered is True
    assert set(r_ev.reasons) == {"fresh_macro_breakout", "vol_expansion"}

    # Cooldown filters consecutive hourly hits within 4h
    items = [
        (CUTOFF, _obs(CUTOFF - M, pd_poc=100.1)),
        (CUTOFF + 2 * H, _obs(CUTOFF + 2 * H - M, pd_poc=100.1)),  # within 4h -> skipped
        (CUTOFF + 4 * H, _obs(CUTOFF + 4 * H - M, pd_poc=100.1)),  # >=4h -> kept
    ]
    selected, summary = filter_gated_cutoffs(items, LightGateConfig(cooldown_hours=4.0))
    assert [x["cutoff_ms"] for x in selected] == [CUTOFF, CUTOFF + 4 * H]
    assert summary["raw_hits"] == 3 and summary["cooldown_skipped"] == 1 and summary["selected"] == 2


def test_live_hard_guard_enforces_structural_fee_and_rr():
    inp = {"reference_price": 100.0}
    hold = {"reference_price": 100.0, "action": "HOLD", "order": None, "rationale": "quiet"}
    assert check_live_hard_guard(inp, hold)["allowed"] is True

    good = {
        "reference_price": 100.0, "action": "LIMIT",
        "order": {"side": "long", "limit_price": 99.0, "stop_loss": 97.0, "take_profit": 103.0, "valid_for_hours": 12},
        "rationale": "ok",
    }
    facts_ok = {"applicable": True, "rr_gross": 2.0, "fee_r_estimate": 0.075}
    sizing_ok = {"feasible": True, "qty": 0.5}
    assert check_live_hard_guard(inp, good, facts_ok, sizing_ok)["allowed"] is True

    # Crossing limit price (long above ref) -> blocked
    cross = {**good, "order": {**good["order"], "limit_price": 101.0}}
    res_cross = check_live_hard_guard(inp, cross, facts_ok, sizing_ok)
    assert res_cross["allowed"] is False and any("structural:" in b for b in res_cross["blocks"])

    # Excessive fee_r + tiny RR -> blocked
    res_bad = check_live_hard_guard(inp, good, {"applicable": True, "rr_gross": 0.5, "fee_r_estimate": 0.4}, sizing_ok)
    assert res_bad["allowed"] is False
    assert any("rr_gross_below_min" in b for b in res_bad["blocks"])
    assert any("fee_r_above_max" in b for b in res_bad["blocks"])


def test_offline_batch_eval_and_one_position_replay(tmp_path):
    cfg = {"data": {"root": str(tmp_path)}}
    # Build 60h of 1h bars and 120 bars of 15m (covering 48h lookback + forward fill/TP)
    start_1h = CUTOFF - 50 * H
    bars_1h = [
        {"open_time": start_1h + i * H, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 10.0}
        for i in range(60)
    ]
    start_15m = CUTOFF - 40 * M
    bars_15m = []
    for i in range(40):  # history before cutoff
        bars_15m.append({"open_time": start_15m + i * M, "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0, "volume": 5.0})
    # Forward bars after CUTOFF:
    # Bar 0 (CUTOFF): dips to 98.5 -> fills long limit @ 99.0
    bars_15m.append({"open_time": CUTOFF, "open": 100.0, "high": 100.2, "low": 98.5, "close": 99.5, "volume": 8.0})
    # Bar 1 (CUTOFF + 15m): flat
    bars_15m.append({"open_time": CUTOFF + M, "open": 99.5, "high": 100.5, "low": 99.0, "close": 100.2, "volume": 8.0})
    # Bar 2..5 (CUTOFF + 30m .. +75m): rallies and hits TP @ 103.0 at CUTOFF + 75m
    for k in range(2, 6):
        hi = 104.0 if k == 5 else 101.0
        bars_15m.append({"open_time": CUTOFF + k * M, "open": 100.2, "high": hi, "low": 99.8, "close": 101.0, "volume": 8.0})
    for k in range(6, 20):
        bars_15m.append({"open_time": CUTOFF + k * M, "open": 101.0, "high": 101.5, "low": 100.5, "close": 101.0, "volume": 5.0})

    for iv, rows in (("1h", bars_1h), ("15m", bars_15m)):
        p = klines_path("XAUTUSDT", iv, cfg)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    # Two gated cutoffs: CUTOFF (hits TP at CUTOFF+75m) and CUTOFF+1h (busy during first trade!)
    gated = [
        {"cutoff_ms": CUTOFF, "observation": _obs(CUTOFF - M, pd_poc=100.0), "gate": {"triggered": True, "reasons": ["near_prior_day_va"]}},
        {"cutoff_ms": CUTOFF + H, "observation": _obs(CUTOFF + H - M, pd_poc=100.0), "gate": {"triggered": True, "reasons": ["near_prior_day_va"]}},
    ]
    calls = []

    def fake_llm(messages, params):
        calls.append(len(messages))
        return {
            "content": json.dumps({
                "reference_price": 100.0, "action": "LIMIT",
                "order": {"side": "long", "limit_price": 99.0, "stop_loss": 97.0, "take_profit": 103.0, "valid_for_hours": 2},
                "confidence": 0.65,
                "rationale": "Testing prior_day POC and nearest_support.",
            }),
            "usage": {"prompt_tokens": 10000, "prompt_cache_hit_tokens": 500, "prompt_cache_miss_tokens": 9500, "completion_tokens": 2000},
            "finish_reason": "stop", "latency_ms": 50,
        }

    recs = run_offline_batch("XAUTUSDT", gated, cfg, tag="t1", include_forecast=False, workers=1, llm_call=fake_llm)
    assert len(recs) == 2 and len(calls) == 2
    # Second run reuses disk cache (0 new API calls)
    recs2 = run_offline_batch("XAUTUSDT", gated, cfg, tag="t1", include_forecast=False, workers=1, llm_call=fake_llm)
    assert len(recs2) == 2 and len(calls) == 2

    cost = {"taker_fee_rate": 0.00075, "sl_slippage_buffer": 0.0}
    rep = evaluate_llm_records("XAUTUSDT", recs, bars_15m, cost, timeout_hours=72)
    assert rep["counts"]["limit"] == 2 and rep["counts"]["hold"] == 0
    assert rep["counts"]["hard_guard_allowed"] == 2
    # First fills at CUTOFF and hits TP at CUTOFF+75m; second at CUTOFF+60m is skipped by 1-pos replay!
    assert rep["one_position_replay"]["raw"]["n"] == 1
    assert rep["one_position_replay"]["raw"]["busy_skipped"] == 1
    assert rep["one_position_replay"]["raw"]["tp_n"] == 1
    assert rep["one_position_replay"]["raw"]["net_r"] > 1.5
    assert rep["rationale_citations"]["prior_day_va"] == 2
    assert rep["usage"]["cost"]["offpeak_rmb"] > 0

    md = render_eval_markdown(rep, title="Unit Test Eval")
    assert "1-pos replay (hard-guard)" in md and "off-peak" in md


def test_estimate_rmb_cost_matches_offpeak_half_rate():
    c = estimate_rmb_cost(1_000_000, 0, 1_000_000)
    assert c["peak_rmb"] == pytest.approx(10.0)
    assert c["offpeak_rmb"] == pytest.approx(5.0)
