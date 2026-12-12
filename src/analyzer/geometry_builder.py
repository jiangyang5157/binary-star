"""Deterministic trade-geometry builder (Phase 1: authority inversion).

The LLM only picks a direction and a strategy template. This module derives
``entry / take_profit / stop_loss`` from the observation telemetry and the
current regime, then enforces the hard constraints (order physics, entry
proximity, minimum RR). A rejected candidate returns ``None`` with a reason so
the caller can try another template or fall back to NEUTRAL.

Design notes
------------
* Risk-first: the stop-loss is always derived before the take-profit; a target
  that cannot satisfy ``min_rr`` is rejected rather than invented.
* Fallback chain (validated on 238 historical observations): when the nearest
  structural anchor is beyond ``max_entry_distance_atr``, liquidation clusters
  join the anchor pool; in a strong trend a market entry + Kinetic Shield is
  used instead of a phantom deep limit order.
* No LLM, no free text: every number is a pure function of the inputs.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional

# Templates the classifier may choose from.
# NOTE: "liquidity_hunt" was removed in Phase 2b — a breakout entry above VAH
# (or below VAL) violates limit-order physics (a limit buy must sit at or below
# the market), so the template could never produce a valid geometry (0/476
# historical slots). "hit_and_run" already covers the chaos-breakout reaction
# with a market entry + kinetic shield.
DIRECTIONAL_TEMPLATES = (
    "momentum",
    "pullback",
    "dle_mean_reversion",
    "sweep_and_fade",
    "hit_and_run",
)

# The two templates where a market entry (no structural anchor) is acceptable.
_KINETIC_OK = ("momentum", "hit_and_run")


@dataclass(frozen=True)
class Geometry:
    """A verified, tradeable trade geometry."""
    direction: str
    template: str
    entry: float
    take_profit: float
    stop_loss: float
    rr_ratio: float
    reference: str = ""


@dataclass(frozen=True)
class GeometryResult:
    """Either a geometry or the reason it could not be built."""
    geometry: Optional[Geometry]
    reason: str


def _f(value: Any, default: float = 0.0) -> float:
    try:
        v = float(value)
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def _node_price(node: Any) -> float:
    if isinstance(node, dict):
        return _f(node.get("price", 0))
    return _f(node)


def _min_rr(trend: float, vol_exp: float, regime_cfg, risk_cfg) -> float:
    """Minimum RR, tightened in trends and relaxed by the chaos discount."""
    base = float(risk_cfg.min_rr_trending) if abs(trend) >= float(regime_cfg.trend_intensity_threshold) \
        else float(risk_cfg.min_rr_ranging)
    if vol_exp > float(regime_cfg.volatility_extreme_ratio):
        base *= (1.0 - float(risk_cfg.chaos_rr_discount))
    return base


def _snapshot(observation: dict[str, Any]) -> dict[str, Any]:
    """Extract the deterministic price/structure snapshot used by every template."""
    metrics = observation.get("quantitative_metrics", {}) or {}
    dynamics = metrics.get("price_dynamics", {}) or {}
    profile = metrics.get("volume_profile", {}) or {}
    regime = metrics.get("market_regime", {}) or {}
    sentiment = metrics.get("sentiment_signals", {}) or {}

    price = _f(dynamics.get("current_price", 0))
    atr = _f(dynamics.get("atr_macro", 0))
    vol_exp = _f(dynamics.get("volatility_expansion_index", 1.0), 1.0)
    trend = _f(regime.get("trend_intensity", 0.0))

    above = sorted(p for p in (_node_price(n) for n in (profile.get("anchors_above") or [])) if p > price)
    below = sorted((p for p in (_node_price(n) for n in (profile.get("anchors_below") or [])) if 0 < p < price),
                   reverse=True)

    clusters = sentiment.get("liquidation_clusters", {}) or {}
    long_liq = sorted((p for p in (_node_price(c) for c in (clusters.get("long_liquidation") or []))
                       if 0 < p < price), reverse=True)
    short_liq = sorted(p for p in (_node_price(c) for c in (clusters.get("short_liquidation") or [])) if p > price)

    return {
        "price": price,
        "atr": atr,
        "vol_exp": vol_exp,
        "trend": trend,
        "cvd": _f(sentiment.get("cvd_intensity_ratio", 0.0)),
        "vah": _f(profile.get("vah", 0)),
        "val": _f(profile.get("val", 0)),
        "poc": _f(profile.get("poc", 0)),
        "above": above,
        "below": below,
        "long_liq": long_liq,
        "short_liq": short_liq,
    }


def _targets(direction: str, s: dict[str, Any]) -> list[float]:
    """Structural targets in the profit direction, nearest first."""
    price = s["price"]
    if direction == "BULLISH":
        return sorted(v for v in ([s["vah"]] + s["above"]) if v > price)
    return sorted((v for v in ([s["val"]] + s["below"]) if 0 < v < price), reverse=True)


def _anchor_entries(direction: str, s: dict[str, Any]) -> list[tuple[float, str]]:
    """Same-side anchors usable as limit-entry prices, nearest first.

    Includes POC and liquidation clusters so the fallback chain from Phase 1's
    feasibility study can rescue cases where the nearest HVN is out of range.
    """
    price = s["price"]
    if direction == "BULLISH":
        pool = [(s["poc"], "poc")] if 0 < s["poc"] < price else []
        pool += [(p, "hvn/lvn") for p in s["below"]]
        pool += [(p, "liquidation") for p in s["long_liq"]]
        return sorted(pool, key=lambda x: -x[0])
    pool = [(s["poc"], "poc")] if s["poc"] > price else []
    pool += [(p, "hvn/lvn") for p in s["above"]]
    pool += [(p, "liquidation") for p in s["short_liq"]]
    return sorted(pool, key=lambda x: x[0])


def _reject(reason: str) -> GeometryResult:
    return GeometryResult(None, reason)


def _clusters(direction: str, s: dict[str, Any]) -> list[tuple[float, str]]:
    """Liquidation clusters on the entry side, nearest first."""
    if direction == "BULLISH":
        return [(p, "liquidation") for p in s["long_liq"]]
    return [(p, "liquidation") for p in s["short_liq"]]


def _finalize(direction: str, template: str, entry: float, take_profit: float,
              stop_loss: float, s: dict[str, Any], regime_cfg, risk_cfg,
              reference: str) -> GeometryResult:
    """Apply the hard constraints to a candidate geometry."""
    price, atr = s["price"], s["atr"]
    if not all(math.isfinite(v) and v > 0 for v in (entry, take_profit, stop_loss)):
        return _reject("non_finite")

    if direction == "BULLISH":
        physics = entry <= price and take_profit > entry and stop_loss < entry
        risk = entry - stop_loss
        reward = take_profit - entry
    else:
        physics = entry >= price and take_profit < entry and stop_loss > entry
        risk = stop_loss - entry
        reward = entry - take_profit
    if not physics:
        return _reject("order_physics")
    if risk <= 0:
        return _reject("zero_risk")

    if abs(entry - price) / atr > float(risk_cfg.max_entry_distance_atr):
        return _reject("entry_too_far")

    rr = reward / risk
    if rr < _min_rr(s["trend"], s["vol_exp"], regime_cfg, risk_cfg):
        return _reject("rr_low")

    return GeometryResult(Geometry(
        direction=direction,
        template=template,
        entry=round(entry, 8),
        take_profit=round(take_profit, 8),
        stop_loss=round(stop_loss, 8),
        rr_ratio=round(rr, 4),
        reference=reference,
    ), "ok")


def _momentum(direction: str, s: dict[str, Any], regime_cfg, risk_cfg) -> GeometryResult:
    price, atr = s["price"], s["atr"]
    buf = max(1.0, float(risk_cfg.structural_buffer_atr))
    targets = _targets(direction, s)
    if not targets:
        return _reject("no_target")
    if direction == "BULLISH":
        return _finalize(direction, "momentum", price, targets[0], price - buf * atr, s,
                         regime_cfg, risk_cfg, "market entry + kinetic shield")
    return _finalize(direction, "momentum", price, targets[0], price + buf * atr, s,
                     regime_cfg, risk_cfg, "market entry + kinetic shield")


def _kinetic_entry(direction: str, template: str, targets: list[float],
                   s: dict[str, Any], regime_cfg, risk_cfg) -> GeometryResult:
    """Market entry + Kinetic Shield when no structural entry is reachable."""
    price, atr = s["price"], s["atr"]
    buf = max(1.0, float(risk_cfg.structural_buffer_atr))
    if direction == "BULLISH":
        return _finalize(direction, template, price, targets[0],
                         price - buf * atr, s, regime_cfg, risk_cfg,
                         "market entry + kinetic shield")
    return _finalize(direction, template, price, targets[0],
                     price + buf * atr, s, regime_cfg, risk_cfg,
                     "market entry + kinetic shield")


def _structural_entry(direction: str, template: str, s: dict[str, Any],
                      regime_cfg, risk_cfg) -> GeometryResult:
    """Structural-entry templates: pullback / dle / sweep / hit-and-run."""
    price, atr = s["price"], s["atr"]
    buf = float(risk_cfg.structural_buffer_atr)
    trend_strong = abs(s["trend"]) >= float(regime_cfg.trend_intensity_strong)
    max_dist = float(risk_cfg.max_entry_distance_atr)

    targets = _targets(direction, s)
    if not targets:
        return _reject("no_target")

    # ── Sweep & fade: must be *at* a pierced liquidation cluster. ──
    if template == "sweep_and_fade":
        clusters = _clusters(direction, s)
        if not clusters:
            return _reject("no_cluster")
        entry, kind = clusters[0]
        if abs(entry - price) / atr > max_dist:
            return _reject("entry_too_far")  # don't fade a cluster we are not at
        stop = entry - 0.5 * atr if direction == "BULLISH" else entry + 0.5 * atr
        return _finalize(direction, template, entry, targets[0], stop, s,
                         regime_cfg, risk_cfg, f"fade at {kind}")

    # ── Hit & run: cluster entry, else market entry + kinetic (chaos reaction). ──
    if template == "hit_and_run":
        clusters = _clusters(direction, s)
        if clusters and abs(clusters[0][0] - price) / atr <= max_dist:
            entry, kind = clusters[0]
            stop = entry - 0.5 * atr if direction == "BULLISH" else entry + 0.5 * atr
            return _finalize(direction, template, entry, targets[0], stop, s,
                             regime_cfg, risk_cfg, f"hit-and-run at {kind}")
        return _kinetic_entry(direction, template, targets, s, regime_cfg, risk_cfg)

    # ── Pullback / mean reversion: anchor entry, structural stop. ──
    anchor_entries = _anchor_entries(direction, s)
    if not anchor_entries:
        if not trend_strong:
            return _reject("no_anchor")
        return _kinetic_entry(direction, template, targets, s, regime_cfg, risk_cfg)

    entry, kind = anchor_entries[0]
    if abs(entry - price) / atr > max_dist:
        if not trend_strong:
            return _reject("too_far")
        return _kinetic_entry(direction, template, targets, s, regime_cfg, risk_cfg)

    stop = entry - buf * atr if direction == "BULLISH" else entry + buf * atr
    label = "pullback" if template == "pullback" else "mean-reversion"
    return _finalize(direction, template, entry, targets[0], stop, s,
                     regime_cfg, risk_cfg, f"{label} at {kind}")


def build_geometry(direction: str, template: str, observation: dict[str, Any],
                   regime_cfg, risk_cfg) -> GeometryResult:
    """Build a deterministic geometry for ``(direction, template)``.

    Args:
        direction: "BULLISH" | "BEARISH" (caller must map NEUTRAL to no trade).
        template: one of ``DIRECTIONAL_TEMPLATES``.
        observation: the MarketObserver observation dict.
        regime_cfg: RegimeConfig (trend / volatility / frontrun thresholds).
        risk_cfg: RiskConfig (RR, buffers, max entry distance).

    Returns:
        GeometryResult with either a verified ``Geometry`` or a ``reason``.
    """
    direction = (direction or "").upper()
    if direction not in ("BULLISH", "BEARISH"):
        return _reject("no_direction")
    if template not in DIRECTIONAL_TEMPLATES:
        return _reject("unknown_template")

    s = _snapshot(observation)
    if s["price"] <= 0 or s["atr"] <= 0:
        return _reject("no_price_or_atr")

    if template == "momentum":
        return _momentum(direction, s, regime_cfg, risk_cfg)
    return _structural_entry(direction, template, s, regime_cfg, risk_cfg)
