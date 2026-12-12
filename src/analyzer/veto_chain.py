"""Deterministic veto chain (Phase 1: authority inversion).

Replaces the LLM Critic's free-text veto with five deterministic layers. The
chain consumes the *single source of truth* shared regime states from
``regime_states.compute_shared_regime_states`` so it can never disagree with
the prompt-facing states.

Layers (evaluated in order, first veto wins):

  V1 DATA      — required telemetry present and finite.
  V2 GEOMETRY  — a verified geometry exists (the builder already enforces
                 order physics, entry proximity and minimum RR).
  V3 FLOW      — directional flow must not oppose the trade (counter-trend
                 fades are only allowed through ``sweep_and_fade``).
  V4 STRUCTURE — entry must stay within ``max_entry_distance_atr``.
  V5 ENERGY    — chaos only permits hit-and-run / fade; squeeze only permits
                 breakout-hunt / mean-reversion.

No LLM is involved anywhere in this module.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from src.analyzer.regime_states import compute_shared_regime_states


@dataclass(frozen=True)
class VetoResult:
    """Outcome of the deterministic veto chain."""
    passed: bool
    layer: str
    reason: str


# Templates tolerated in each regime.
_CHAOS_TEMPLATES = ("hit_and_run", "sweep_and_fade")
_SQUEEZE_TEMPLATES = ("liquidity_hunt", "dle_mean_reversion")
# Counter-trend entries are only allowed for a fade of a pierced cluster.
_COUNTER_TREND_TEMPLATES = ("sweep_and_fade",)


def _pass(layer: str = "OK") -> VetoResult:
    return VetoResult(True, layer, "pass")


def _veto(layer: str, reason: str) -> VetoResult:
    return VetoResult(False, layer, reason)


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def apply_vetoes(
    direction: str,
    template: str,
    geometry: Any,
    observation: dict[str, Any],
    regime_cfg,
    risk_cfg,
) -> VetoResult:
    """Run the deterministic veto chain for a candidate trade.

    Args:
        direction: "BULLISH" | "BEARISH".
        template: the strategy template the classifier chose.
        geometry: the ``Geometry`` produced by geometry_builder (or None).
        observation: MarketObserver observation dict.
        regime_cfg: RegimeConfig.
        risk_cfg: RiskConfig.

    Returns:
        VetoResult(passed, layer, reason). On ``passed=False`` the caller MUST
        publish NEUTRAL rather than the candidate geometry.
    """
    metrics = observation.get("quantitative_metrics", {}) or {}
    dynamics = metrics.get("price_dynamics", {}) or {}
    profile = metrics.get("volume_profile", {}) or {}

    # ── V1 DATA ────────────────────────────────────────────────────────
    price = dynamics.get("current_price")
    atr = dynamics.get("atr_macro")
    if not (_finite(price) and float(price) > 0):
        return _veto("V1_DATA", "missing current_price")
    if not (_finite(atr) and float(atr) > 0):
        return _veto("V1_DATA", "missing atr_macro")
    has_structure = any(_finite(profile.get(k)) and float(profile.get(k)) > 0
                        for k in ("poc", "vah", "val"))
    if not has_structure:
        return _veto("V1_DATA", "no structural anchors (poc/vah/val)")

    # ── V2 GEOMETRY ────────────────────────────────────────────────────
    if geometry is None:
        return _veto("V2_GEOMETRY", "no verifiable geometry")

    # ── V3 FLOW ────────────────────────────────────────────────────────
    shared = compute_shared_regime_states(observation, regime_cfg)
    counter_trend = template not in _COUNTER_TREND_TEMPLATES
    if shared.get("HAS_BULL_FLOW") and direction == "BEARISH" and counter_trend:
        return _veto("V3_FLOW", "bearish against bullish CVD")
    if shared.get("HAS_BEAR_FLOW") and direction == "BULLISH" and counter_trend:
        return _veto("V3_FLOW", "bullish against bearish CVD")

    # ── V4 STRUCTURE ───────────────────────────────────────────────────
    entry = getattr(geometry, "entry", None)
    if entry is None or not _finite(entry):
        return _veto("V4_STRUCTURE", "geometry has no entry")
    if abs(float(entry) - float(price)) / float(atr) > float(risk_cfg.max_entry_distance_atr):
        return _veto("V4_STRUCTURE", "entry beyond max_entry_distance_atr")

    # ── V5 ENERGY ──────────────────────────────────────────────────────
    if shared.get("IS_CHAOS") and template not in _CHAOS_TEMPLATES:
        return _veto("V5_ENERGY", f"chaos forbids template {template}")
    if shared.get("IS_SQUEEZING") and template not in _SQUEEZE_TEMPLATES:
        return _veto("V5_ENERGY", f"squeeze forbids template {template}")

    # Template/regime fit: each template is only valid in the regime it targets.
    # This is the deterministic version of the old critic's "regime mismatch" rule.
    if template == "momentum" and not shared.get("IS_TREND_STRONG"):
        return _veto("V5_ENERGY", "momentum requires IS_TREND_STRONG")
    if template == "pullback" and not shared.get("IS_TREND"):
        return _veto("V5_ENERGY", "pullback requires IS_TREND")
    if template == "dle_mean_reversion" and shared.get("IS_TREND_STRONG"):
        return _veto("V5_ENERGY", "mean-reversion forbidden under IS_TREND_STRONG")
    if template == "liquidity_hunt" and not shared.get("IS_SQUEEZING"):
        return _veto("V5_ENERGY", "liquidity_hunt requires IS_SQUEEZING")
    if template == "hit_and_run" and not shared.get("IS_CHAOS"):
        return _veto("V5_ENERGY", "hit_and_run requires IS_CHAOS")

    return _pass()
