"""Unit tests for the deterministic geometry builder (Phase 1)."""
from types import SimpleNamespace

from src.analyzer.geometry_builder import DIRECTIONAL_TEMPLATES, build_geometry


def _regime_cfg():
    return SimpleNamespace(
        trend_intensity_threshold=0.2, trend_intensity_strong=0.4,
        trend_intensity_min_expansion=0.08,
        volatility_baseline_ratio=1.25, volatility_extreme_ratio=2.2,
        squeeze_threshold=1.0, min_volume_participation_ratio=1.0,
        cvd_intensity_threshold=0.25, cvd_intensity_extreme=0.5,
        long_short_imbalance_ratio=1.5, short_heavy_imbalance_ratio=0.6,
        funding_extreme_threshold=0.0005, vacuum_risk_score=0.3,
        breakout_frontrun_atr=0.2,
    )


def _risk_cfg():
    return SimpleNamespace(
        min_rr_ranging=1.0, min_rr_trending=1.2, structural_buffer_atr=1.0,
        stop_loss_buffer_min=1.5, poc_gravity_atr_distance=4.0,
        max_entry_distance_atr=1.2, chaos_rr_discount=0.35, max_holding_hours=72.0,
    )


def _obs(price=100.0, atr=10.0, trend=0.0, vol_exp=1.0, squeeze=1.5, cvd=0.0,
         vah=120.0, val=80.0, poc=100.0, above=None, below=None, liq=None, ls=1.0):
    return {"quantitative_metrics": {
        "price_dynamics": {"current_price": price, "atr_macro": atr,
                           "volatility_expansion_index": vol_exp},
        "market_regime": {"trend_intensity": trend, "squeeze_factor": squeeze,
                          "volume_participation_ratio": 1.0},
        "sentiment_signals": {"cvd_intensity_ratio": cvd, "oi_delta_micro": 0.0,
                              "funding_rate": 0.0, "ls_ratio_micro": ls,
                              "liquidation_clusters": liq or {}},
        "volume_profile": {"poc": poc, "vah": vah, "val": val,
                           "anchors_above": above or [], "anchors_below": below or []},
        "structural_anchors": {"poc_dist_atr": 0.0}}}


class TestMomentum:
    def test_bullish_market_entry(self):
        res = build_geometry("BULLISH", "momentum", _obs(trend=0.6), _regime_cfg(), _risk_cfg())
        assert res.geometry is not None
        g = res.geometry
        assert g.entry == 100.0
        assert g.take_profit == 120.0
        assert g.stop_loss == 90.0
        assert g.rr_ratio == 2.0

    def test_no_target_rejects(self):
        res = build_geometry("BULLISH", "momentum", _obs(vah=0.0, above=[], below=[]),
                             _regime_cfg(), _risk_cfg())
        assert res.geometry is None
        assert res.reason == "no_target"


class TestPullbackAndFallback:
    def test_pullback_uses_nearest_anchor(self):
        obs = _obs(trend=0.6, below=[{"price": 95.0}])
        res = build_geometry("BULLISH", "pullback", obs, _regime_cfg(), _risk_cfg())
        assert res.geometry is not None
        g = res.geometry
        assert g.entry == 95.0       # nearest anchor below
        assert g.stop_loss == 85.0   # entry - 1.0 ATR
        assert g.take_profit == 120.0
        assert g.rr_ratio == 2.5

    def test_too_far_anchor_in_strong_trend_falls_back_to_kinetic(self):
        # nearest anchor is 80 -> 2.0 ATR away, beyond max_entry_distance_atr=1.2
        obs = _obs(trend=0.6, poc=0.0, below=[{"price": 80.0}])
        res = build_geometry("BULLISH", "pullback", obs, _regime_cfg(), _risk_cfg())
        assert res.geometry is not None
        g = res.geometry
        assert g.entry == 100.0      # market entry fallback
        assert g.stop_loss == 90.0   # kinetic shield
        assert "kinetic" in g.reference

    def test_too_far_anchor_without_strong_trend_rejects(self):
        obs = _obs(trend=0.0, poc=0.0, below=[{"price": 80.0}])
        res = build_geometry("BULLISH", "pullback", obs, _regime_cfg(), _risk_cfg())
        assert res.geometry is None
        assert res.reason == "too_far"


class TestBearish:
    def test_bearish_pullback(self):
        obs = _obs(trend=-0.6, val=80.0, poc=100.0, above=[{"price": 105.0}])
        res = build_geometry("BEARISH", "pullback", obs, _regime_cfg(), _risk_cfg())
        assert res.geometry is not None
        g = res.geometry
        assert g.entry == 105.0      # nearest anchor above
        assert g.stop_loss == 115.0  # entry + 1.0 ATR
        assert g.take_profit == 80.0
        assert g.direction == "BEARISH"


class TestHardConstraints:
    def test_rr_below_minimum_rejects(self):
        # tp 103 gives RR 0.3 < min_rr
        res = build_geometry("BULLISH", "momentum", _obs(trend=0.6, vah=103.0, above=[]),
                             _regime_cfg(), _risk_cfg())
        assert res.geometry is None
        assert res.reason == "rr_low"

    def test_invalid_direction_and_template_reject(self):
        assert build_geometry("NEUTRAL", "momentum", _obs(), _regime_cfg(), _risk_cfg()).reason == "no_direction"
        assert build_geometry("BULLISH", "nope", _obs(), _regime_cfg(), _risk_cfg()).reason == "unknown_template"
        assert build_geometry("BULLISH", "momentum",
                              _obs(atr=0.0), _regime_cfg(), _risk_cfg()).reason == "no_price_or_atr"

    def test_all_templates_are_accepted_by_router(self):
        # Each valid template either yields a geometry or a known rejection reason.
        obs = _obs(trend=0.6, below=[{"price": 95.0}], above=[{"price": 110.0}])
        for tpl in DIRECTIONAL_TEMPLATES:
            res = build_geometry("BULLISH", tpl, obs, _regime_cfg(), _risk_cfg())
            assert res.geometry is not None or res.reason in {
                "no_target", "no_anchor", "no_cluster", "no_boundary", "rr_low",
                "too_far", "order_physics", "entry_too_far", "no_price_or_atr",
            }, f"{tpl}: {res.reason}"
