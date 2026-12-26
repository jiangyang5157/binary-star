"""Phase 3 hardening tests: Step 3c Hard Guard, Sizing, Decimal precision & telemetry confidence."""
from __future__ import annotations

import math

import pytest

from src.evolution.telemetry import confidence_bucket, extract_attribution_tags, sanitize_confidence
from src.execution.decision_sources import OrderIntent
from src.execution.executor import (
    ExecutorConfig,
    effective_risk_per_unit,
    floor_decimal_qty,
    round_trip_fee_per_unit,
    target_qty,
)
from src.execution.sizing import preview_sizing
from src.pipeline.llm_strategy.validation import (
    _forecast_facts,
    _resolve_costs_from_input,
    check_live_hard_guard,
    compute_facts,
    load_hard_guard_config,
    size_proposal,
)


def test_floor_decimal_qty_prevents_ieee754_drift():
    # Binary float: math.floor(0.29 * 100) == 28 -> 0.28; Decimal ROUND_DOWN preserves exact 0.29
    assert floor_decimal_qty(0.29, 2) == 0.29
    assert floor_decimal_qty(0.00999, 4) == 0.0099
    assert floor_decimal_qty(1.999999, 3) == 1.999
    assert floor_decimal_qty(0.0, 4) == 0.0
    assert floor_decimal_qty(-1.0, 4) == 0.0
    assert floor_decimal_qty(float("nan"), 4) == 0.0
    assert floor_decimal_qty(float("inf"), 4) == 0.0


def test_target_qty_guards_slippage_maker_fee_and_min_notional():
    cfg = ExecutorConfig(
        symbol="BTCUSDT",
        precision_qty=4,
        precision_price=1,
        min_order_qty=0.001,
        sl_slippage_buffer=10.0,
        taker_fee_rate=0.00075,
        maker_fee_rate=0.0,
        min_notional_usdt=5.0,
    )
    # Fail-closed on invalid/non-finite inputs
    assert target_qty(0.0, 48000.0, 1000.0, 10.0, cfg) == 0.0
    assert target_qty(48500.0, 0.0, 1000.0, 10.0, cfg) == 0.0
    assert target_qty(48500.0, 48500.0, 1000.0, 10.0, cfg) == 0.0
    assert target_qty(48500.0, 48000.0, -100.0, 10.0, cfg) == 0.0
    assert target_qty(48500.0, 48000.0, 1000.0, 0.0, cfg) == 0.0
    assert target_qty(float("nan"), 48000.0, 1000.0, 10.0, cfg) == 0.0

    # Limit order pays maker+taker (0 + 0.00075) vs market 2*taker (0.0015)
    rt_lim = round_trip_fee_per_unit(48500.0, cfg, order_type="limit")
    rt_mkt = round_trip_fee_per_unit(48500.0, cfg, order_type="market")
    assert rt_lim == pytest.approx(0.00075 * 48500.0)
    assert rt_mkt == pytest.approx(0.0015 * 48500.0)
    assert effective_risk_per_unit(48500.0, 47900.0, cfg, order_type="limit") == pytest.approx(600.0 + 10.0 + rt_lim)
    q_lim = target_qty(48500.0, 47900.0, 1000.0, 10.0, cfg, order_type="limit")
    q_mkt = target_qty(48500.0, 47900.0, 1000.0, 10.0, cfg, order_type="market")
    assert q_lim > q_mkt > 0

    # Below MIN_NOTIONAL ($5) returns 0 even if >= min_order_qty
    cfg_small = ExecutorConfig(
        symbol="SOLUSDT", precision_qty=2, min_order_qty=0.01,
        sl_slippage_buffer=0.0, taker_fee_rate=0.001, min_notional_usdt=5.0,
    )
    # risk=$0.10, |100-95|=5 -> qty=0.01 (>= min_order_qty), notional=$1.00 (< $5.0)
    assert target_qty(100.0, 95.0, 100.0, 0.10, cfg_small, check_min_notional=True) == 0.0
    assert target_qty(100.0, 95.0, 100.0, 0.10, cfg_small, check_min_notional=False) > 0.0


def test_preview_sizing_fail_closed_cap_risk_and_min_notional():
    cfg = ExecutorConfig(
        symbol="SOLUSDT", precision_qty=2, precision_price=2,
        min_order_qty=0.01, sl_slippage_buffer=0.1, taker_fee_rate=0.00075,
        min_notional_usdt=5.0,
    )
    intent = OrderIntent(
        symbol="SOLUSDT", side="LONG", order_type="limit",
        entry_ref=100.0, limit_price=99.0, stop_loss=95.0, take_profit=107.0,
        risk_pct=1.0, decision_ref="d1",
    )
    # Explicit cap_usdt <= 0 must fail closed — never silently fall back to balance_usdt!
    sp_bad_cap = preview_sizing(intent, cfg, cap_usdt=0.0, balance_usdt=5000.0)
    assert sp_bad_cap.ok is False and sp_bad_cap.reason == "invalid_cap_usdt" and sp_bad_cap.qty == 0.0

    sp_neg_cap = preview_sizing(intent, cfg, cap_usdt=-50.0, balance_usdt=5000.0)
    assert sp_neg_cap.ok is False and sp_neg_cap.reason == "invalid_cap_usdt"

    # Out-of-bounds risk_pct fails closed
    sp_bad_risk = preview_sizing(intent, cfg, cap_usdt=1000.0, risk_pct_override=150.0)
    assert sp_bad_risk.ok is False and sp_bad_risk.reason == "risk_pct_out_of_range"

    # Distinct below_min_notional vs below_min_qty
    sp_min_not = preview_sizing(intent, cfg, cap_usdt=100.0, risk_pct_override=0.1)
    assert sp_min_not.ok is False and sp_min_not.reason == "below_min_notional"

    sp_min_qty = preview_sizing(intent, cfg, cap_usdt=10.0, risk_pct_override=0.1)
    assert sp_min_qty.ok is False and sp_min_qty.reason == "below_min_qty"


def test_forecast_facts_safe_quantiles_and_fail_closed_costs():
    # 3-quantile list must NOT raise IndexError (previously hardcoded q[4])
    inp = {
        "forecast": {
            "targets": [{
                "target_id": "range_24h",
                "available": True,
                "horizon_hours": 24,
                "unit": "high_low_span_pct",
                "quantile_levels": [0.1, 0.5, 0.9],
                "quantiles": [1.0, 2.5, 5.0],
            }]
        }
    }
    ff = _forecast_facts(inp, risk_pct=1.0, reward_pct=2.0, valid_for_hours=12)
    assert ff["targets"]["range_24h"]["q50"] == 2.5
    assert ff["targets"]["range_24h"]["risk_pct_over_q50_span"] == pytest.approx(0.4)

    # Omitting taker_fee_rate from account_context never silently defaults to 0.0
    taker, maker, slip = _resolve_costs_from_input({"symbol": "BTCUSDT", "account_context": {}})
    assert taker > 0.0
    assert maker >= 0.0
    assert slip >= 0.0


def test_hard_guard_rr_net_distances_staleness_hold_and_yaml_validation(tmp_path):
    inp = {
        "symbol": "ETHUSDT",
        "reference_price": 2000.0,
        "account_context": {
            "cap_usdt": 1000.0,
            "risk_pct": 1.0,
            "taker_fee_rate": 0.00075,
            "maker_fee_rate": 0.00075,
            "sl_slippage_buffer": 1.0,
        },
        "observation": {},
        "forecast": {"targets": []},
    }
    # 1) rr_gross=1.0, fee_r=0.25 -> rr_net=(1.0-0.25)/(1.0+0.083+0.25) < 0.85 -> BLOCKED by rr_net_below_min!
    dec_marginal = {
        "reference_price": 2000.0,
        "action": "MARKET",
        "rationale": "marginal rr_gross=1.0 with high fee drag",
        "confidence": 0.6,
        "order": {
            "side": "long",
            "stop_loss": 1988.0,  # risk=12, fee_rt=3.0 -> fee_r=0.25 (passes max_fee_r!)
            "take_profit": 2012.0,  # reward=12 -> rr_gross=1.0 (passes min_rr_gross!), rr_net=0.5625 (<0.85!)
        },
    }
    facts = compute_facts(inp, dec_marginal)
    assert facts["rr_gross"] == pytest.approx(1.0)
    assert facts["fee_r_estimate"] == pytest.approx(0.25)
    assert facts["rr_net"] < 0.85
    sizing = size_proposal("ETHUSDT", inp, dec_marginal)
    hg = check_live_hard_guard(inp, dec_marginal, facts, sizing)
    assert hg["allowed"] is False
    assert any(b.startswith("rr_net_below_min:") for b in hg["blocks"])

    # 2) MARKET staleness TTL check
    dec_ok = {
        "reference_price": 2000.0,
        "action": "MARKET",
        "rationale": "valid setup",
        "confidence": 0.7,
        "order": {"side": "long", "stop_loss": 1950.0, "take_profit": 2120.0},
    }
    f_ok = compute_facts(inp, dec_ok)
    s_ok = size_proposal("ETHUSDT", inp, dec_ok)
    t0 = 1_700_000_000_000
    assert check_live_hard_guard(inp, dec_ok, f_ok, s_ok, decision_as_of_ms=t0, now_ms=t0 + 60_000)["allowed"] is True
    hg_stale = check_live_hard_guard(inp, dec_ok, f_ok, s_ok, decision_as_of_ms=t0, now_ms=t0 + 600_000)
    assert hg_stale["allowed"] is False and any(b.startswith("market_stale:") for b in hg_stale["blocks"])

    # 3) Stop / limit distance sanity caps
    dec_far = {
        "reference_price": 2000.0,
        "action": "LIMIT",
        "rationale": "absurdly far limit & stop",
        "confidence": 0.6,
        "order": {"side": "long", "limit_price": 1500.0, "stop_loss": 900.0, "take_profit": 3000.0, "valid_for_hours": 12},
    }
    hg_far = check_live_hard_guard(inp, dec_far, compute_facts(inp, dec_far), size_proposal("ETHUSDT", inp, dec_far))
    assert hg_far["allowed"] is False
    assert any(b.startswith("stop_distance_too_wide:") for b in hg_far["blocks"])
    assert any(b.startswith("limit_distance_too_far:") for b in hg_far["blocks"])

    # 4) HOLD structural validation
    hg_bad_hold = check_live_hard_guard(
        inp, {"reference_price": 2000.0, "action": "HOLD", "rationale": "bad", "order": {"side": "long"}}
    )
    assert hg_bad_hold["allowed"] is False and any("structural:" in b for b in hg_bad_hold["blocks"])
    hg_good_hold = check_live_hard_guard(
        inp, {"reference_price": 2000.0, "action": "HOLD", "rationale": "no edge", "confidence": 0.5, "order": None}
    )
    assert hg_good_hold["allowed"] is True

    # 5) Strict YAML validation rejects unknown keys & out-of-bounds values
    bad_yaml = tmp_path / "llm_strategy.yaml"
    bad_yaml.write_text("hard_guard:\n  max_fee_r: 0.25\n  typo_key: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown hard_guard keys"):
        load_hard_guard_config(str(bad_yaml))

    bad_yaml.write_text("hard_guard:\n  min_rr_net: -1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="out of bounds"):
        load_hard_guard_config(str(bad_yaml))


def test_telemetry_confidence_sanitization():
    assert sanitize_confidence(0.72) == 0.72
    assert sanitize_confidence(75) == 0.75
    assert sanitize_confidence(100) == 1.0
    assert sanitize_confidence(0) == 0.0
    assert sanitize_confidence(-0.1) is None
    assert sanitize_confidence(150) is None
    assert sanitize_confidence(True) is None
    assert sanitize_confidence(math.nan) is None
    assert confidence_bucket(75) == ">=0.75"
    assert confidence_bucket(999) == "unknown"

    tags = extract_attribution_tags({"decision": {"action": "HOLD", "confidence": 82}})
    assert tags["confidence"] == 0.82
    assert tags["confidence_bucket"] == ">=0.75"
