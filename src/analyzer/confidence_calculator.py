"""Deterministic confidence score (Phase 2: small and interpretable).

This replaces the former 13-dimension / ~90-magic-number score. It is a 0-100
*quality* score for an already-verified deterministic plan. The hard trade
decision is made by the veto chain, so this score only ranks quality and acts
as a secondary threshold (notifications / the sniper gate).

Four factors, each a single line of arithmetic:

  RR quality          0-45   reward/risk relative to the regime minimum
  Anchor / shield     0-30   structural stop shield vs kinetic fallback
  Data completeness   0-15   required telemetry present
  Temporal sanity     0-10   projected holding inside the max window

Nothing here reads free text from the LLM; every input is either the
deterministic geometry, the observation, or the math fact-check.
"""
from __future__ import annotations

import math
from typing import Any

_FACTOR_RR = 45.0
_FACTOR_ANCHOR = 30.0
_FACTOR_DATA = 15.0
_FACTOR_TEMPORAL = 10.0


def _f(value: Any, default: float = 0.0) -> float:
    try:
        v = float(value)
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def _min_rr(observation: dict[str, Any], regime_config, risk_config) -> float:
    metrics = observation.get("quantitative_metrics", {}) or {}
    trend = _f((metrics.get("market_regime", {}) or {}).get("trend_intensity", 0.0))
    if abs(trend) >= float(regime_config.trend_intensity_threshold):
        return float(risk_config.min_rr_trending)
    return float(risk_config.min_rr_ranging)


def compute_confidence(
    plan: dict[str, Any],
    observation: dict[str, Any],
    math_fact_check: dict[str, Any] | None,
    debate_history: list[dict[str, Any]] | None = None,  # kept for signature stability
    regime_config=None,
    risk_config=None,
) -> float:
    """Compute the 0-100 quality score for a deterministic plan.

    Returns 0.0 for NEUTRAL, RR-invalid plans, or non-finite prices — a
    non-finite coordinate must never score (the old min/max NaN loophole).
    """
    opinion = str(plan.get("opinion") or "NEUTRAL").upper()
    if opinion == "NEUTRAL":
        return 0.0

    mfc = math_fact_check or {}
    compliance = mfc.get("compliance_verdict", {}) or {}
    if compliance.get("rr_is_valid") is False:
        return 0.0

    tactical = plan.get("tactical_parameters", {}) or {}
    entry = _f(tactical.get("entry"))
    sl = _f(tactical.get("stop_loss"))
    tp = _f(tactical.get("take_profit"))
    if not all(math.isfinite(v) and v > 0 for v in (entry, sl, tp)):
        return 0.0

    if regime_config is None or risk_config is None:
        # Defensive: without the regime/risk config the score is meaningless.
        return 0.0

    score = 0.0

    # ── 1. RR quality ────────────────────────────────────────────────
    rr = _f(tactical.get("rr_ratio"))
    if rr <= 0:
        risk = abs(entry - sl)
        rr = (abs(tp - entry) / risk) if risk > 0 else 0.0
    min_rr = max(_min_rr(observation, regime_config, risk_config), 1e-9)
    score += min(rr / (min_rr * 2.0), 1.0) * _FACTOR_RR

    # ── 2. Anchor / shield ───────────────────────────────────────────
    reference = str(plan.get("geometry_reference", "") or "").lower()
    if compliance.get("sl_is_shielded") is True:
        score += _FACTOR_ANCHOR
    elif "kinetic" in reference:
        score += _FACTOR_ANCHOR * 0.33
    else:
        score += _FACTOR_ANCHOR * 0.66

    # ── 3. Data completeness ─────────────────────────────────────────
    metrics = observation.get("quantitative_metrics", {}) or {}
    dynamics = metrics.get("price_dynamics", {}) or {}
    profile = metrics.get("volume_profile", {}) or {}
    sentiment = metrics.get("sentiment_signals", {}) or {}
    if _f(dynamics.get("atr_macro")) > 0:
        score += 5.0
    if any(_f(profile.get(k)) > 0 for k in ("poc", "vah", "val")):
        score += 5.0
    if isinstance(sentiment.get("cvd_intensity_ratio"), (int, float)):
        score += 5.0

    # ── 4. Temporal sanity ───────────────────────────────────────────
    proj_hold = _f(tactical.get("projected_holding_hours"))
    max_hold = float(risk_config.max_holding_hours)
    if 0 < proj_hold <= max_hold:
        score += _FACTOR_TEMPORAL

    return round(max(0.0, min(100.0, score)), 1)
