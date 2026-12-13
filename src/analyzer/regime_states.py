"""Regime state pre-computation for Binary Star agents.

Pure functions that compute boolean macro states from structured inputs.
Replaces the LOGIC_MACROS sections in the four prompt files.

All functions return dict[str, bool] — keyed by UPPER_SNAKE_CASE macro names.
"""

from __future__ import annotations

import json
from typing import Any


def _format_states(states: dict[str, bool]) -> str:
    """JSON-formatted states block for prompt injection."""
    return json.dumps(states, indent=2)


def compute_time_calibration(
    audit_reports: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Per-regime signed time error from TP_HIT trades only.

    For each regime (highway/standard/dead_water/climax), collects the
    percentage difference between actual and projected holding hours for
    every TP_HIT trade and reports the mean signed error.

    Positive error → trades took longer than projected (dilation too tight).
    Negative error → trades finished faster than projected (dilation too loose).
    """
    # Short alias for the config key
    regime_keys = [
        "temporal_dilation_highway",
        "temporal_dilation_standard",
        "temporal_dilation_dead_water",
        "temporal_dilation_climax",
    ]
    errors: dict[str, list[float]] = {k: [] for k in regime_keys}

    for r in audit_reports:
        outcome = r.get("market_outcome", {})
        if outcome.get("tp_sl_result") != "TP_HIT":
            continue
        metrics = outcome.get("trade_execution_metrics", {})
        actual = metrics.get("actual_holding_hours")
        projected = metrics.get("projected_holding_hours")
        regime = metrics.get("temporal_dilation_regime", "")
        if (
            actual is not None
            and projected is not None
            and projected > 0
            and regime in errors
        ):
            error_pct = (actual - projected) / projected * 100
            errors[regime].append(error_pct)

    report: dict[str, dict[str, Any]] = {}
    for regime in regime_keys:
        vals = errors[regime]
        n = len(vals)
        report[regime] = {
            "avg_time_error_pct": round(sum(vals) / n, 1) if n > 0 else None,
            "samples": n,
        }
    return report


# ── Shared 12 regime states ───────────────────────────────────

def compute_shared_regime_states(
    observation: dict[str, Any],
    regime_config,  # RegimeConfig
) -> dict[str, bool]:
    """Compute the shared market regime states from observation telemetry."""
    metrics = observation.get("quantitative_metrics", {})
    price_dyn = metrics.get("price_dynamics", {})
    market_reg = metrics.get("market_regime", {})
    sentiment = metrics.get("sentiment_signals", {})

    vol_exp_idx = float(price_dyn.get("volatility_expansion_index", 1.0))
    squeeze = float(market_reg.get("squeeze_factor", 1.0))
    trend = float(market_reg.get("trend_intensity", 0.0))
    vol_part = float(market_reg.get("volume_participation_ratio", 1.0))
    cvd = float(sentiment.get("cvd_intensity_ratio", 0.0))
    ls_raw = sentiment.get("ls_ratio_micro")
    ls_micro = float(ls_raw) if isinstance(ls_raw, (int, float)) else None
    oi_delta = float(sentiment.get("oi_delta_micro", 0.0))

    # MarketRegimeAnalyzer returns a -1.0 sentinel for every regime value when
    # there are not enough candles. squeeze_factor is a positive ratio by
    # construction, so -1.0 unambiguously means "no regime data" — do not let
    # the sentinel masquerade as an extreme trend/squeeze.
    regime_available = squeeze != -1.0

    is_expanding = regime_available and vol_exp_idx > regime_config.volatility_baseline_ratio
    is_chaos = regime_available and vol_exp_idx > regime_config.volatility_extreme_ratio
    is_trend = regime_available and abs(trend) >= regime_config.trend_intensity_threshold
    is_trend_strong = regime_available and abs(trend) > regime_config.trend_intensity_strong

    return {
        "IS_EXPANDING": is_expanding,
        "IS_CHAOS": is_chaos,
        "IS_SQUEEZING": regime_available and squeeze < regime_config.squeeze_threshold,
        "IS_TREND": is_trend,
        "IS_TREND_STRONG": is_trend_strong,
        "HAS_VOLUME_SURGE": regime_available and vol_part > regime_config.min_volume_participation_ratio,
        "HAS_CVD_MOMENTUM": abs(cvd) > regime_config.cvd_intensity_threshold,
        "HAS_BULL_FLOW": cvd > regime_config.cvd_intensity_threshold,
        "HAS_BEAR_FLOW": cvd < -regime_config.cvd_intensity_threshold,
        "HAS_RETAIL_LONG_IMBALANCE": ls_micro is not None and ls_micro > regime_config.long_short_imbalance_ratio,
        "HAS_RETAIL_SHORT_IMBALANCE": ls_micro is not None and ls_micro < regime_config.short_heavy_imbalance_ratio,
        "HAS_ABSORPTION_RISK": (oi_delta < 0 and abs(cvd) > regime_config.cvd_intensity_extreme),
    }


# ── Session 3 states ─────────────────────────────────────────

# ── Evolver 7 states ─────────────────────────────────────────

def compute_evolver_states(
    audit_reports: list[dict[str, Any]],
    audit_config,  # AuditConfig
) -> dict[str, Any]:
    """Compute batch-level evolver states and time calibration from audit reports."""
    total = len(audit_reports)
    if total == 0:
        empty_regimes = {
            "temporal_dilation_highway": {"avg_time_error_pct": None, "samples": 0},
            "temporal_dilation_standard": {"avg_time_error_pct": None, "samples": 0},
            "temporal_dilation_dead_water": {"avg_time_error_pct": None, "samples": 0},
            "temporal_dilation_climax": {"avg_time_error_pct": None, "samples": 0},
        }
        return {
            "IS_BATCH_SIGNIFICANT": False,
            "IS_FAILURE_RATIO_ALARM": False,
            "HAS_SYSTEMIC_PATHOLOGY": False,
            "VETO_SUPPRESSION": False,
            "HAS_STRUCTURAL_AMNESTY": False,
            "IS_PROFIT_EVAPORATION": False,
            "IS_CATASTROPHIC_NEUTRAL_MISS": False,
            "IS_CATASTROPHIC_UNFILLED_MISS": False,
            "fill_rate_pct": 0,
            "near_miss_rate": 0,
            "mae_stress_distribution": {"PINPOINT": 0, "STANDARD": 0, "LUCK": 0, "LOGIC_FAILURE": 0},
            "veto_reason_distribution": {},
            "time_calibration_report": empty_regimes,
        }

    non_profit = sum(
        1 for r in audit_reports
        if (r.get("market_outcome", {}).get("tp_sl_result") or "").upper() != "TP_HIT"
    )
    is_batch_significant = non_profit >= 2
    is_failure_ratio_alarm = (non_profit / total) > 0.2
    has_systemic_pathology = is_batch_significant and is_failure_ratio_alarm

    # VETO_SUPPRESSION: NEUTRAL sessions where the classifier picked a
    # directional stance but the deterministic veto chain blocked it. This
    # replaces the old "cowardice" critic tags (which no longer exist in the
    # Phase-1 flow).
    veto_suppression = False
    for r in audit_reports:
        session = r.get("session", {})
        if (session.get("final_decision", {}).get("opinion") or "").upper() != "NEUTRAL":
            continue
        classifier = (session.get("pipeline", {}) or {}).get("classifier", {}) or {}
        if (classifier.get("direction") or "").upper() in ("BULLISH", "BEARISH"):
            veto_suppression = True
            break

    # HAS_STRUCTURAL_AMNESTY: any filled report where the math check
    # confirms sl_shielded AND mae_stress_tier is STANDARD.
    has_structural_amnesty = False
    for r in audit_reports:
        outcome = r.get("market_outcome", {})
        if not outcome.get("is_filled"):
            continue
        session = r.get("session", {})
        math_check = (session.get("pipeline", {}) or {}).get("math_check", {}) or {}
        sl_shielded = math_check.get("compliance_verdict", {}).get("sl_is_shielded", False)
        mae_tier = (outcome.get("trade_execution_metrics", {}).get("mae_stress_tier") or "").upper()
        if sl_shielded and mae_tier == "STANDARD":
            has_structural_amnesty = True
            break

    # IS_PROFIT_EVAPORATION: outcome=NEITHER AND MFE >= 60% of TP distance.
    # NEUTRAL sessions excluded — no position was entered, no profit to evaporate.
    is_profit_evaporation = False
    for r in audit_reports:
        outcome = r.get("market_outcome", {})
        if (outcome.get("tp_sl_result") or "").upper() != "NEITHER":
            continue
        session = r.get("session", {})
        opinion = (session.get("final_decision", {}).get("opinion") or "").upper()
        if opinion == "NEUTRAL":
            continue
        mfe_atr = float(outcome.get("market_forensics", {}).get("max_favorable_runup_atr", 0))
        tp_params = session.get("final_decision", {}).get("tactical_parameters", {})
        entry = float(tp_params.get("entry") or 0)
        tp = float(tp_params.get("take_profit") or 0)
        atr = float(session.get("observation", {}).get("quantitative_metrics", {}).get("price_dynamics", {}).get("atr_macro", 1.0))
        tp_distance_atr = abs(tp - entry) / atr if atr > 0 else 1.0
        if mfe_atr >= 0.6 * tp_distance_atr:
            is_profit_evaporation = True
            break

    # ── Batch forensic stats ─────────────────────────────────────

    # fill_rate_pct: directional session fill rate
    directional = [r for r in audit_reports
        if (r.get("session", {}).get("final_decision", {}).get("opinion") or "").upper() != "NEUTRAL"]
    filled = [r for r in directional
        if r.get("market_outcome", {}).get("is_filled")]
    fill_rate_pct = round(len(filled) / len(directional) * 100, 1) if directional else 0

    # near_miss_rate: of unfilled sessions, % where entry was close to filling
    unfilled = [r for r in directional
        if not r.get("market_outcome", {}).get("is_filled")]
    near_miss = [r for r in unfilled
        if r.get("market_outcome", {}).get("execution_forensics", {}).get("is_near_miss")]
    near_miss_rate = round(len(near_miss) / len(unfilled) * 100, 1) if unfilled else 0

    # mae_stress_distribution: counts per tier across filled trades only
    distribution = {"PINPOINT": 0, "STANDARD": 0, "LUCK": 0, "LOGIC_FAILURE": 0}
    for r in audit_reports:
        if not r.get("market_outcome", {}).get("is_filled"):
            continue
        tier = (r.get("market_outcome", {}).get("trade_execution_metrics", {}) or {}).get("mae_stress_tier", "")
        if tier in distribution:
            distribution[tier] += 1
    mae_stress_distribution = distribution

    # veto_reason_distribution: why directional stances were suppressed, keyed
    # by the veto layer (e.g. V3_FLOW, V5_ENERGY, GEOMETRY).
    veto_reasons: dict[str, int] = {}
    for r in audit_reports:
        session = r.get("session", {})
        if (session.get("final_decision", {}).get("opinion") or "").upper() != "NEUTRAL":
            continue
        pipeline = session.get("pipeline", {}) or {}
        classifier = pipeline.get("classifier", {}) or {}
        if (classifier.get("direction") or "").upper() not in ("BULLISH", "BEARISH"):
            continue
        layer = (pipeline.get("veto", {}) or {}).get("layer") or "UNKNOWN"
        veto_reasons[layer] = veto_reasons.get(layer, 0) + 1

    # IS_CATASTROPHIC_MISS split: NEUTRAL (sat out) vs directional unfilled (couldn't reach entry)
    is_catastrophic_neutral_miss = any(
        (r.get("session", {}).get("final_decision", {}).get("opinion") or "").upper() == "NEUTRAL"
        and r.get("market_outcome", {}).get("forensic_verdict", {}).get("is_catastrophic_miss") is True
        for r in audit_reports
    )

    is_catastrophic_unfilled_miss = any(
        (r.get("session", {}).get("final_decision", {}).get("opinion") or "").upper() != "NEUTRAL"
        and not r.get("market_outcome", {}).get("is_filled")
        and r.get("market_outcome", {}).get("forensic_verdict", {}).get("is_catastrophic_miss") is True
        for r in audit_reports
    )

    # Time calibration
    time_cal = compute_time_calibration(audit_reports)

    return {
        "IS_BATCH_SIGNIFICANT": is_batch_significant,
        "IS_FAILURE_RATIO_ALARM": is_failure_ratio_alarm,
        "HAS_SYSTEMIC_PATHOLOGY": has_systemic_pathology,
        "VETO_SUPPRESSION": veto_suppression,
        "HAS_STRUCTURAL_AMNESTY": has_structural_amnesty,
        "IS_PROFIT_EVAPORATION": is_profit_evaporation,
        "IS_CATASTROPHIC_NEUTRAL_MISS": is_catastrophic_neutral_miss,
        "IS_CATASTROPHIC_UNFILLED_MISS": is_catastrophic_unfilled_miss,
        "fill_rate_pct": fill_rate_pct,
        "near_miss_rate": near_miss_rate,
        "mae_stress_distribution": mae_stress_distribution,
        "veto_reason_distribution": veto_reasons,
        "time_calibration_report": time_cal,
    }
