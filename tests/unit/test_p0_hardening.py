"""Regression tests for Phase 0 hardening (P0-1 six bombs + P0-3 math enforcement).

Each test pins a case where the deterministic layer used to reach a
confidently-wrong conclusion when input data was missing or malformed:
missing long/short ratio read as "extreme short", a -1.0 regime sentinel read
as a strong trend, a missing POC granting a free "surrender was justified"
bonus, and non-finite prices scoring a perfect confidence.
"""
import math
from types import SimpleNamespace

from src.analyzer.regime_states import (
    compute_shared_regime_states, compute_critic_states, compute_evolver_states,
)
from src.analyzer.audit_assembler import AuditAssembler, AuditReviewConfig
from src.analyzer.confidence_calculator import compute_confidence
from src.analyzer.math_fact_checker import MathFactChecker


def _regime_cfg():
    return SimpleNamespace(
        volatility_baseline_ratio=1.25, volatility_extreme_ratio=2.2,
        trend_intensity_threshold=0.2, trend_intensity_strong=0.4,
        squeeze_threshold=1.0, min_volume_participation_ratio=1.0,
        cvd_intensity_threshold=0.25, long_short_imbalance_ratio=1.5,
        short_heavy_imbalance_ratio=0.6, cvd_intensity_extreme=0.5,
        trend_intensity_min_expansion=0.08, vacuum_risk_score=0.3,
        funding_extreme_threshold=0.0005,
    )


def _risk_cfg():
    return SimpleNamespace(
        structural_buffer_atr=1.0, max_holding_hours=72.0,
        poc_gravity_atr_distance=4.0, max_entry_distance_atr=1.2,
    )


def _observation(ls=None, sentinel=False, volume_profile=None):
    sentiment = {"cvd_intensity_ratio": 0.0, "oi_delta_micro": 0.0, "funding_rate": 0.0}
    if ls is not None:
        sentiment["ls_ratio_micro"] = ls
    market_regime = {
        "squeeze_factor": -1.0 if sentinel else 1.5,
        "trend_intensity": -1.0 if sentinel else 0.0,
        "volume_participation_ratio": -1.0 if sentinel else 1.0,
    }
    return {"quantitative_metrics": {
        "sentiment_signals": sentiment,
        "market_regime": market_regime,
        "price_dynamics": {"volatility_expansion_index": 1.0, "atr_macro": 100.0},
        "structural_anchors": {"poc_dist_atr": 0.0},
        "volume_profile": volume_profile or {
            "poc": 100.0, "vah": 110.0, "val": 90.0,
            "anchors_above": [], "anchors_below": [],
        },
    }}


def _audit_assembler():
    return AuditAssembler(AuditReviewConfig(
        macro_interval="1h", micro_interval="15m", strategy_intent="",
        catastrophic_miss_atr_threshold=3.0, unfilled_proximity_atr_limit=0.1,
        missed_opportunity_atr_threshold=2.0, mae_threshold_pinpoint=20.0,
        mae_threshold_standard=50.0, mae_threshold_luck=80.0,
        base_slippage_bps=5.0, max_slippage_bps=50.0,
    ))


class TestMissingDataMustNotBecomeSignal:
    def test_missing_ls_ratio_is_unknown_not_extreme_short(self):
        states = compute_shared_regime_states(_observation(ls=None), _regime_cfg())
        assert states["HAS_RETAIL_LONG_IMBALANCE"] is False
        assert states["HAS_RETAIL_SHORT_IMBALANCE"] is False

    def test_real_zero_ls_ratio_still_fires(self):
        # A genuine 0.0 reading is still a real (extreme) value, not "missing".
        states = compute_shared_regime_states(_observation(ls=0.0), _regime_cfg())
        assert states["HAS_RETAIL_SHORT_IMBALANCE"] is True

    def test_regime_sentinel_is_not_a_strong_trend(self):
        states = compute_shared_regime_states(_observation(sentinel=True), _regime_cfg())
        assert states["IS_TREND"] is False
        assert states["IS_TREND_STRONG"] is False
        assert states["IS_SQUEEZING"] is False

    def test_deep_lvn_flags_structural_trap(self):
        # vacuum_score is node_volume / max_volume: 0.1 is a DEEP vacuum.
        vp = {"anchors_above": [{"price": 100.0, "type": "LVN", "vacuum_score": 0.1}],
              "anchors_below": []}
        plan = {"opinion": "BULLISH",
                "tactical_parameters": {"entry": 100.0, "current_price": 100.0}}
        states = compute_critic_states(_observation(volume_profile=vp), plan,
                                       {"compliance_verdict": {}},
                                       _regime_cfg(), _risk_cfg())
        assert states["IS_STRUCTURAL_TRAP"] is True

    def test_logic_failure_counts_in_mae_distribution(self):
        reports = [{
            "session": {"final_decision": {"opinion": "BULLISH"}, "debate_history": []},
            "market_outcome": {
                "is_filled": True, "tp_sl_result": "SL_HIT",
                "trade_execution_metrics": {"mae_stress_tier": "LOGIC_FAILURE"},
            },
        }]
        states = compute_evolver_states(reports, None)
        assert states["mae_stress_distribution"]["LOGIC_FAILURE"] == 1


class TestAuditVerdictsMustNotGiveFreePass:
    def test_missing_poc_means_indeterminate(self):
        strategy = {"final_decision": {"opinion": "NEUTRAL"},
                    "observation": {"quantitative_metrics": {"volume_profile": {}}}}
        outcome = {"market_forensics": {"window_volatility_intensity_atr": 1.0,
                                        "max_favorable_runup_atr": 1.0}}
        verdict = _audit_assembler().review(strategy, outcome)["forensic_verdict"]
        assert verdict["is_justified_surrender"] is None

    def test_missing_atr_means_indeterminate(self):
        strategy = {"final_decision": {"opinion": "NEUTRAL"},
                    "observation": {"quantitative_metrics": {"volume_profile": {"poc": 60000}}}}
        outcome = {"market_forensics": {"window_volatility_intensity_atr": 1.0,
                                        "max_favorable_runup_atr": 1.0, "atr_missing": True}}
        verdict = _audit_assembler().review(strategy, outcome)["forensic_verdict"]
        assert verdict["is_justified_surrender"] is None
        assert verdict["is_catastrophic_miss"] is None


class TestMathEnforcement:
    def test_non_finite_prices_score_zero(self):
        plan = {"opinion": "BULLISH", "tactical_parameters": {
            "entry": float("nan"), "stop_loss": 90.0,
            "take_profit": 120.0, "current_price": 100.0}}
        assert compute_confidence(plan, _observation(), {"compliance_verdict": {}}, [],
                                  _regime_cfg(), _risk_cfg()) == 0.0

    def test_non_finite_prices_block_math_verify(self):
        plan = {"opinion": "BULLISH", "tactical_parameters": {
            "entry": float("inf"), "stop_loss": 90.0,
            "take_profit": 120.0, "current_price": 100.0}}
        checker = MathFactChecker(
            math_tools=None,
            session_config=SimpleNamespace(risk=_risk_cfg()),
            bs_agent_config=SimpleNamespace(regime=_regime_cfg(), risk=_risk_cfg()),
            macro_interval="1h",
        )
        result = checker.verify(plan, _observation())
        assert result["status"] == "VERIFICATION_FAILURE"
        assert result["blocking"] is True
