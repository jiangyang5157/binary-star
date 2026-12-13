"""Unit tests for regime_states compute functions."""
import pytest
from src.analyzer.regime_states import (
    compute_shared_regime_states,
    compute_evolver_states,
    compute_time_calibration,
    _format_states,
)
from src.config.sub_configs import RegimeConfig, RiskConfig, AuditConfig
from src.utils.pipeline_utils import load_combined_config as _BASE_CFG
from src.config.loader import load_regime_config as _BASE_RG, load_risk_config as _BASE_RK, load_audit_config as _BASE_AC
from dataclasses import asdict as _ASDICT
_BASE_CFG = _BASE_CFG()


# ── Shared regime states fixtures ──────────────────────────────

def _make_observation(overrides=None):
    """Minimal valid observation dict for shared macro testing."""
    base = {
        "quantitative_metrics": {
            "price_dynamics": {
                "volatility_expansion_index": 1.0,
                "volatility_intensity_index": 1.0,
            },
            "market_regime": {
                "squeeze_factor": 1.0,
                "trend_intensity": 0.0,
                "volume_participation_ratio": 1.0,
            },
            "sentiment_signals": {
                "cvd_intensity_ratio": 0.0,
                "ls_ratio_micro": 1.0,
                "oi_delta_micro": 0.0,
            },
        }
    }
    if overrides:
        _deep_update(base, overrides)
    return base


def _deep_update(d, updates):
    for k, v in updates.items():
        if isinstance(v, dict) and k in d and isinstance(d[k], dict):
            _deep_update(d[k], v)
        else:
            d[k] = v


def _make_regime_config(**overrides):
    base = _ASDICT(_BASE_RG(_BASE_CFG))
    base.update(overrides)
    return RegimeConfig(**base)


# ── Shared 12 macros ─────────────────────────────────────────

class TestSharedRegimeStates:
    def test_is_expanding_true(self):
        obs = _make_observation({"quantitative_metrics": {"price_dynamics": {"volatility_expansion_index": 1.2}}})
        cfg = _make_regime_config(volatility_baseline_ratio=1.0)
        result = compute_shared_regime_states(obs, cfg)
        assert result["IS_EXPANDING"] is True

    def test_is_expanding_false(self):
        obs = _make_observation({"quantitative_metrics": {"price_dynamics": {"volatility_expansion_index": 0.9}}})
        cfg = _make_regime_config(volatility_baseline_ratio=1.0)
        result = compute_shared_regime_states(obs, cfg)
        assert result["IS_EXPANDING"] is False

    def test_is_chaos_true(self):
        obs = _make_observation({"quantitative_metrics": {"price_dynamics": {"volatility_expansion_index": 1.8}}})
        cfg = _make_regime_config(volatility_extreme_ratio=1.5)
        result = compute_shared_regime_states(obs, cfg)
        assert result["IS_CHAOS"] is True

    def test_is_squeezing_true(self):
        obs = _make_observation({"quantitative_metrics": {"market_regime": {"squeeze_factor": 0.5}}})
        cfg = _make_regime_config(squeeze_threshold=0.8)
        result = compute_shared_regime_states(obs, cfg)
        assert result["IS_SQUEEZING"] is True

    def test_is_trend_true(self):
        obs = _make_observation({"quantitative_metrics": {"market_regime": {"trend_intensity": 0.4}}})
        cfg = _make_regime_config(trend_intensity_threshold=0.3)
        result = compute_shared_regime_states(obs, cfg)
        assert result["IS_TREND"] is True

    def test_is_trend_strong_true(self):
        obs = _make_observation({"quantitative_metrics": {"market_regime": {"trend_intensity": 0.7}}})
        cfg = _make_regime_config(trend_intensity_strong=0.6)
        result = compute_shared_regime_states(obs, cfg)
        assert result["IS_TREND_STRONG"] is True

    def test_has_volume_surge_true(self):
        obs = _make_observation({"quantitative_metrics": {"market_regime": {"volume_participation_ratio": 2.0}}})
        cfg = _make_regime_config(min_volume_participation_ratio=1.5)
        result = compute_shared_regime_states(obs, cfg)
        assert result["HAS_VOLUME_SURGE"] is True

    def test_has_cvd_momentum_true(self):
        obs = _make_observation({"quantitative_metrics": {"sentiment_signals": {"cvd_intensity_ratio": 0.5}}})
        cfg = _make_regime_config(cvd_intensity_threshold=0.3)
        result = compute_shared_regime_states(obs, cfg)
        assert result["HAS_CVD_MOMENTUM"] is True

    def test_has_bull_flow_true(self):
        obs = _make_observation({"quantitative_metrics": {"sentiment_signals": {"cvd_intensity_ratio": 0.5}}})
        cfg = _make_regime_config(cvd_intensity_threshold=0.3)
        result = compute_shared_regime_states(obs, cfg)
        assert result["HAS_BULL_FLOW"] is True

    def test_has_bear_flow_true(self):
        obs = _make_observation({"quantitative_metrics": {"sentiment_signals": {"cvd_intensity_ratio": -0.5}}})
        cfg = _make_regime_config(cvd_intensity_threshold=0.3)
        result = compute_shared_regime_states(obs, cfg)
        assert result["HAS_BEAR_FLOW"] is True

    def test_has_retail_long_imbalance_true(self):
        obs = _make_observation({"quantitative_metrics": {"sentiment_signals": {"ls_ratio_micro": 3.0}}})
        cfg = _make_regime_config(long_short_imbalance_ratio=2.0)
        result = compute_shared_regime_states(obs, cfg)
        assert result["HAS_RETAIL_LONG_IMBALANCE"] is True

    def test_has_retail_short_imbalance_true(self):
        obs = _make_observation({"quantitative_metrics": {"sentiment_signals": {"ls_ratio_micro": 0.3}}})
        cfg = _make_regime_config(short_heavy_imbalance_ratio=0.5)
        result = compute_shared_regime_states(obs, cfg)
        assert result["HAS_RETAIL_SHORT_IMBALANCE"] is True

    def test_has_absorption_risk_true(self):
        obs = _make_observation({
            "quantitative_metrics": {
                "sentiment_signals": {
                    "cvd_intensity_ratio": 0.8,
                    "oi_delta_micro": -0.01,
                }
            }
        })
        cfg = _make_regime_config(cvd_intensity_extreme=0.7)
        result = compute_shared_regime_states(obs, cfg)
        assert result["HAS_ABSORPTION_RISK"] is True

    def test_returns_all_12_keys(self):
        obs = _make_observation()
        cfg = _make_regime_config()
        result = compute_shared_regime_states(obs, cfg)
        expected_keys = {
            "IS_EXPANDING", "IS_CHAOS", "IS_SQUEEZING", "IS_TREND",
            "IS_TREND_STRONG", "HAS_VOLUME_SURGE", "HAS_CVD_MOMENTUM",
            "HAS_BULL_FLOW", "HAS_BEAR_FLOW", "HAS_RETAIL_LONG_IMBALANCE",
            "HAS_RETAIL_SHORT_IMBALANCE", "HAS_ABSORPTION_RISK",
        }
        assert set(result.keys()) == expected_keys
        assert all(isinstance(v, bool) for v in result.values())


# ── Evolver states ───────────────────────────────────────────

def _make_audit_config(**overrides):
    base = _ASDICT(_BASE_AC(_BASE_CFG))
    base.update(overrides)
    return AuditConfig(**base)


def _make_audit_report(**overrides):
    """Build a minimal audit report matching actual audit JSON structure."""
    base = {
        "session": {
            "final_decision": {
                "opinion": "NEUTRAL",
                "tactical_parameters": {
                    "entry": 90000.0,
                    "take_profit": 93000.0,
                },
            },
            "pipeline": {
                "classifier": {"direction": "BULLISH", "template": "momentum"},
                "veto": {
                    "level": "TERMINAL",
                    "layer": "V5_ENERGY",
                    "invalidations": ["momentum requires IS_TREND_STRONG"],
                },
                "math_check": {
                    "compliance_verdict": {"sl_is_shielded": True},
                },
            },
            "observation": {
                "quantitative_metrics": {
                    "price_dynamics": {"atr_macro": 300.0},
                },
            },
        },
        "market_outcome": {
            "tp_sl_result": "TP_HIT",
            "is_filled": True,
            "market_forensics": {
                "max_favorable_runup_atr": 0.3,
            },
            "trade_execution_metrics": {
                "mae_stress_tier": "STANDARD",
                "actual_holding_hours": 5.0,
                "projected_holding_hours": 4.0,
                "temporal_dilation_regime": "temporal_dilation_standard",
            },
            "forensic_verdict": {
                "is_justified_surrender": False,
                "is_catastrophic_miss": False,
            },
        },
    }
    if overrides:
        _deep_update(base, overrides)
    return base


# ── Time calibration ──────────────────────────────────────────

class TestTimeCalibration:
    def test_empty_reports(self):
        result = compute_time_calibration([])
        for regime in result.values():
            assert regime["samples"] == 0
            assert regime["avg_time_error_pct"] is None

    def test_skips_sl_hit(self):
        reports = [
            {
                "market_outcome": {
                    "tp_sl_result": "SL_HIT",
                    "trade_execution_metrics": {
                        "actual_holding_hours": 1.0,
                        "projected_holding_hours": 5.0,
                        "temporal_dilation_regime": "temporal_dilation_standard",
                    },
                },
            },
        ]
        result = compute_time_calibration(reports)
        assert result["temporal_dilation_standard"]["samples"] == 0

    def test_skips_neither(self):
        reports = [
            {
                "market_outcome": {
                    "tp_sl_result": "NEITHER",
                    "is_filled": True,
                    "trade_execution_metrics": {
                        "actual_holding_hours": 6.0,
                        "projected_holding_hours": 5.0,
                        "temporal_dilation_regime": "temporal_dilation_standard",
                    },
                },
            },
        ]
        result = compute_time_calibration(reports)
        assert result["temporal_dilation_standard"]["samples"] == 0

    def test_single_tp_hit_positive_error(self):
        reports = [
            {
                "market_outcome": {
                    "tp_sl_result": "TP_HIT",
                    "trade_execution_metrics": {
                        "actual_holding_hours": 6.0,
                        "projected_holding_hours": 5.0,
                        "temporal_dilation_regime": "temporal_dilation_highway",
                    },
                },
            },
        ]
        result = compute_time_calibration(reports)
        assert result["temporal_dilation_highway"]["samples"] == 1
        assert result["temporal_dilation_highway"]["avg_time_error_pct"] == 20.0

    def test_single_tp_hit_negative_error(self):
        reports = [
            {
                "market_outcome": {
                    "tp_sl_result": "TP_HIT",
                    "trade_execution_metrics": {
                        "actual_holding_hours": 3.0,
                        "projected_holding_hours": 5.0,
                        "temporal_dilation_regime": "temporal_dilation_dead_water",
                    },
                },
            },
        ]
        result = compute_time_calibration(reports)
        assert result["temporal_dilation_dead_water"]["samples"] == 1
        assert result["temporal_dilation_dead_water"]["avg_time_error_pct"] == -40.0

    def test_multi_regime_aggregation(self):
        reports = [
            {
                "market_outcome": {
                    "tp_sl_result": "TP_HIT",
                    "trade_execution_metrics": {
                        "actual_holding_hours": 10.0,
                        "projected_holding_hours": 8.0,
                        "temporal_dilation_regime": "temporal_dilation_highway",
                    },
                },
            },
            {
                "market_outcome": {
                    "tp_sl_result": "TP_HIT",
                    "trade_execution_metrics": {
                        "actual_holding_hours": 16.0,
                        "projected_holding_hours": 10.0,
                        "temporal_dilation_regime": "temporal_dilation_highway",
                    },
                },
            },
            {
                "market_outcome": {
                    "tp_sl_result": "TP_HIT",
                    "trade_execution_metrics": {
                        "actual_holding_hours": 5.0,
                        "projected_holding_hours": 10.0,
                        "temporal_dilation_regime": "temporal_dilation_standard",
                    },
                },
            },
        ]
        result = compute_time_calibration(reports)
        # highway: (25% + 60%) / 2 = 42.5%
        assert result["temporal_dilation_highway"]["samples"] == 2
        assert abs(result["temporal_dilation_highway"]["avg_time_error_pct"] - 42.5) < 0.1
        # standard: -50%
        assert result["temporal_dilation_standard"]["samples"] == 1
        assert result["temporal_dilation_standard"]["avg_time_error_pct"] == -50.0
        # dead_water: 0
        assert result["temporal_dilation_dead_water"]["samples"] == 0
        # climax: 0
        assert result["temporal_dilation_climax"]["samples"] == 0

    def test_evolver_states_includes_time_calibration(self):
        reports = [
            _make_audit_report(**{
                "market_outcome": {
                    "tp_sl_result": "TP_HIT",
                    "trade_execution_metrics": {
                        "actual_holding_hours": 6.0,
                        "projected_holding_hours": 5.0,
                        "temporal_dilation_regime": "temporal_dilation_standard",
                    },
                },
            }),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["time_calibration_report"]["temporal_dilation_standard"]["samples"] == 1
        assert result["time_calibration_report"]["temporal_dilation_standard"]["avg_time_error_pct"] == 20.0

    def test_evolver_states_no_time_data(self):
        reports = [
            _make_audit_report(**{"market_outcome": {"tp_sl_result": "SL_HIT"}}),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        for regime in result["time_calibration_report"].values():
            assert regime["samples"] == 0


class TestEvolverStates:
    def test_is_batch_significant_true(self):
        reports = [
            _make_audit_report(**{"market_outcome": {"tp_sl_result": "SL_HIT"}}),
            _make_audit_report(**{"market_outcome": {"tp_sl_result": "SL_HIT"}}),
            _make_audit_report(),  # default TP_HIT
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["IS_BATCH_SIGNIFICANT"] is True

    def test_is_batch_significant_false(self):
        reports = [_make_audit_report(**{"market_outcome": {"tp_sl_result": "SL_HIT"}})]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["IS_BATCH_SIGNIFICANT"] is False

    def test_is_failure_ratio_alarm_true(self):
        reports = [
            _make_audit_report(**{"market_outcome": {"tp_sl_result": "SL_HIT"}}),
            _make_audit_report(**{"market_outcome": {"tp_sl_result": "SL_HIT"}}),
            _make_audit_report(),  # TP_HIT
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["IS_FAILURE_RATIO_ALARM"] is True  # 2/3 > 0.2

    def test_has_systemic_pathology_true(self):
        reports = [
            _make_audit_report(**{"market_outcome": {"tp_sl_result": "SL_HIT"}}),
            _make_audit_report(**{"market_outcome": {"tp_sl_result": "SL_HIT"}}),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["HAS_SYSTEMIC_PATHOLOGY"] is True

    def test_veto_suppression_true(self):
        reports = [_make_audit_report()]  # default: NEUTRAL + directional stance vetoed
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["VETO_SUPPRESSION"] is True

    def test_has_structural_amnesty_true(self):
        reports = [_make_audit_report()]  # default: sl_is_shielded=True, STANDARD
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["HAS_STRUCTURAL_AMNESTY"] is True

    def test_is_profit_evaporation_true(self):
        reports = [
            _make_audit_report(
                **{
                    "market_outcome": {
                        "tp_sl_result": "NEITHER",
                        "market_forensics": {"max_favorable_runup_atr": 0.8},
                    },
                    "session": {
                        "final_decision": {
                            "opinion": "BULLISH",
                            "tactical_parameters": {"entry": 90000.0, "take_profit": 90400.0},
                        },
                        "observation": {
                            "quantitative_metrics": {
                                "price_dynamics": {"atr_macro": 300.0},
                            },
                        },
                    },
                },
            ),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["IS_PROFIT_EVAPORATION"] is True  # 0.8 >= 0.6 * 1.33

    def test_is_catastrophic_neutral_miss_true(self):
        reports = [
            _make_audit_report(
                **{
                    "market_outcome": {
                        "forensic_verdict": {
                            "is_catastrophic_miss": True,
                            "is_justified_surrender": False,
                        },
                    },
                },
            ),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        # Default opinion is NEUTRAL, so this should be a neutral miss
        assert result["IS_CATASTROPHIC_NEUTRAL_MISS"] is True
        assert result["IS_CATASTROPHIC_UNFILLED_MISS"] is False

    def test_is_catastrophic_unfilled_miss_true(self):
        reports = [
            _make_audit_report(
                **{
                    "session": {
                        "final_decision": {
                            "opinion": "BULLISH",
                            "tactical_parameters": {"entry": 90000.0, "take_profit": 93000.0},
                        },
                        "pipeline": {},
                        "observation": {
                            "quantitative_metrics": {
                                "price_dynamics": {"atr_macro": 300.0},
                            },
                        },
                    },
                    "market_outcome": {
                        "is_filled": False,
                        "forensic_verdict": {
                            "is_catastrophic_miss": True,
                            "is_justified_surrender": False,
                        },
                    },
                },
            ),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["IS_CATASTROPHIC_NEUTRAL_MISS"] is False
        assert result["IS_CATASTROPHIC_UNFILLED_MISS"] is True

    def test_fill_rate_pct_all_filled(self):
        reports = [
            _make_audit_report(
                **{
                    "session": {
                        "final_decision": {
                            "opinion": "BULLISH",
                            "tactical_parameters": {"entry": 90000.0, "take_profit": 93000.0},
                        },
                        "pipeline": {},
                        "observation": {
                            "quantitative_metrics": {
                                "price_dynamics": {"atr_macro": 300.0},
                            },
                        },
                    },
                },
            ),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["fill_rate_pct"] == 100.0

    def test_fill_rate_pct_half_filled(self):
        reports = [
            _make_audit_report(
                **{
                    "session": {
                        "final_decision": {
                            "opinion": "BULLISH",
                            "tactical_parameters": {"entry": 90000.0, "take_profit": 93000.0},
                        },
                        "pipeline": {},
                        "observation": {
                            "quantitative_metrics": {
                                "price_dynamics": {"atr_macro": 300.0},
                            },
                        },
                    },
                    "market_outcome": {"is_filled": False},
                },
            ),
            _make_audit_report(
                **{
                    "session": {
                        "final_decision": {
                            "opinion": "BEARISH",
                            "tactical_parameters": {"entry": 90000.0, "take_profit": 87000.0},
                        },
                        "pipeline": {},
                        "observation": {
                            "quantitative_metrics": {
                                "price_dynamics": {"atr_macro": 300.0},
                            },
                        },
                    },
                },
            ),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["fill_rate_pct"] == 50.0

    def test_fill_rate_pct_excludes_neutral(self):
        """NEUTRAL sessions don't count toward fill rate."""
        reports = [
            _make_audit_report(),  # default NEUTRAL
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["fill_rate_pct"] == 0  # no directional sessions

    def test_near_miss_rate(self):
        reports = [
            _make_audit_report(
                **{
                    "session": {
                        "final_decision": {
                            "opinion": "BULLISH",
                            "tactical_parameters": {"entry": 90000.0, "take_profit": 93000.0},
                        },
                        "pipeline": {},
                        "observation": {
                            "quantitative_metrics": {
                                "price_dynamics": {"atr_macro": 300.0},
                            },
                        },
                    },
                    "market_outcome": {
                        "is_filled": False,
                        "execution_forensics": {"is_near_miss": True},
                    },
                },
            ),
            _make_audit_report(
                **{
                    "session": {
                        "final_decision": {
                            "opinion": "BEARISH",
                            "tactical_parameters": {"entry": 90000.0, "take_profit": 87000.0},
                        },
                        "pipeline": {},
                        "observation": {
                            "quantitative_metrics": {
                                "price_dynamics": {"atr_macro": 300.0},
                            },
                        },
                    },
                    "market_outcome": {
                        "is_filled": False,
                        "execution_forensics": {"is_near_miss": False},
                    },
                },
            ),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["near_miss_rate"] == 50.0

    def test_near_miss_rate_no_unfilled(self):
        reports = [
            _make_audit_report(
                **{
                    "session": {
                        "final_decision": {
                            "opinion": "BULLISH",
                            "tactical_parameters": {"entry": 90000.0, "take_profit": 93000.0},
                        },
                        "pipeline": {},
                        "observation": {
                            "quantitative_metrics": {
                                "price_dynamics": {"atr_macro": 300.0},
                            },
                        },
                    },
                },
            ),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["near_miss_rate"] == 0  # all filled, no unfilled

    def test_mae_stress_distribution(self):
        reports = [
            _make_audit_report(
                **{
                    "market_outcome": {
                        "trade_execution_metrics": {"mae_stress_tier": "PINPOINT"},
                    },
                },
            ),
            _make_audit_report(
                **{
                    "market_outcome": {
                        "trade_execution_metrics": {"mae_stress_tier": "STANDARD"},
                    },
                },
            ),
            _make_audit_report(
                **{
                    "market_outcome": {
                        "trade_execution_metrics": {"mae_stress_tier": "LUCK"},
                    },
                },
            ),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["mae_stress_distribution"] == {
            "PINPOINT": 1, "STANDARD": 1, "LUCK": 1, "LOGIC_FAILURE": 0,
        }

    def test_veto_reason_distribution(self):
        # 2 NEUTRAL sessions, each with a directional stance suppressed by a
        # different veto layer.
        reports = [
            _make_audit_report(),  # default: stance BULLISH, V5_ENERGY
            _make_audit_report(
                **{
                    "session": {
                        "final_decision": {"opinion": "NEUTRAL"},
                        "pipeline": {
                            "classifier": {"direction": "BULLISH", "template": "pullback"},
                            "veto": {
                                "level": "TERMINAL",
                                "layer": "V3_FLOW",
                                "invalidations": ["bullish against bearish CVD"],
                            },
                        },
                    },
                },
            ),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["veto_reason_distribution"] == {"V5_ENERGY": 1, "V3_FLOW": 1}

    def test_veto_reason_distribution_no_neutral(self):
        reports = [
            _make_audit_report(
                **{
                    "session": {
                        "final_decision": {
                            "opinion": "BULLISH",
                            "tactical_parameters": {"entry": 90000.0, "take_profit": 93000.0},
                        },
                        "pipeline": {},
                        "observation": {
                            "quantitative_metrics": {
                                "price_dynamics": {"atr_macro": 300.0},
                            },
                        },
                    },
                },
            ),
        ]
        result = compute_evolver_states(reports, _make_audit_config())
        assert result["veto_reason_distribution"] == {}  # no NEUTRAL sessions

    def test_returns_all_evolver_keys(self):
        reports = [_make_audit_report(**{"market_outcome": {"tp_sl_result": "SL_HIT"}})]
        result = compute_evolver_states(reports, _make_audit_config())
        expected = {
            "IS_BATCH_SIGNIFICANT", "IS_FAILURE_RATIO_ALARM",
            "HAS_SYSTEMIC_PATHOLOGY", "VETO_SUPPRESSION",
            "HAS_STRUCTURAL_AMNESTY", "IS_PROFIT_EVAPORATION",
            "IS_CATASTROPHIC_NEUTRAL_MISS", "IS_CATASTROPHIC_UNFILLED_MISS",
            "fill_rate_pct", "near_miss_rate",
            "mae_stress_distribution", "veto_reason_distribution",
            "time_calibration_report",
        }
        assert set(result.keys()) == expected


# ── Format utility ───────────────────────────────────────────

class TestFormatStates:
    def test_format_states_json(self):
        states = {"IS_EXPANDING": True, "IS_CHAOS": False}
        result = _format_states(states)
        assert '"IS_EXPANDING": true' in result
        assert '"IS_CHAOS": false' in result

    def test_format_states_is_valid_json(self):
        import json
        states = {"IS_EXPANDING": True, "HAS_CVD_MOMENTUM": False}
        parsed = json.loads(_format_states(states))
        assert parsed == states
