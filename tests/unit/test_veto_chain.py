"""Unit tests for the deterministic veto chain (Phase 1)."""
from types import SimpleNamespace

from src.analyzer.geometry_builder import Geometry
from src.analyzer.veto_chain import apply_vetoes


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
         vah=120.0, val=80.0, poc=100.0):
    return {"quantitative_metrics": {
        "price_dynamics": {"current_price": price, "atr_macro": atr,
                           "volatility_expansion_index": vol_exp},
        "market_regime": {"trend_intensity": trend, "squeeze_factor": squeeze,
                          "volume_participation_ratio": 1.0},
        "sentiment_signals": {"cvd_intensity_ratio": cvd, "oi_delta_micro": 0.0,
                              "funding_rate": 0.0, "ls_ratio_micro": 1.0,
                              "liquidation_clusters": {}},
        "volume_profile": {"poc": poc, "vah": vah, "val": val,
                           "anchors_above": [], "anchors_below": []},
        "structural_anchors": {"poc_dist_atr": 0.0}}}


def _geom(entry=95.0, sl=85.0, tp=120.0, direction="BULLISH", template="pullback"):
    return Geometry(direction=direction, template=template, entry=entry,
                    take_profit=tp, stop_loss=sl, rr_ratio=2.5)


class TestVetoLayers:
    def test_pass(self):
        res = apply_vetoes("BULLISH", "pullback", _geom(),
                           _obs(cvd=0.4, trend=0.6), _regime_cfg(), _risk_cfg())
        assert res.passed is True

    def test_v1_missing_atr(self):
        res = apply_vetoes("BULLISH", "pullback", _geom(),
                           _obs(atr=0.0), _regime_cfg(), _risk_cfg())
        assert res.passed is False
        assert res.layer == "V1_DATA"

    def test_v1_missing_structure(self):
        obs = _obs()
        obs["quantitative_metrics"]["volume_profile"] = {"poc": 0, "vah": 0, "val": 0}
        res = apply_vetoes("BULLISH", "pullback", _geom(), obs, _regime_cfg(), _risk_cfg())
        assert res.passed is False
        assert res.layer == "V1_DATA"

    def test_v2_no_geometry(self):
        res = apply_vetoes("BULLISH", "pullback", None, _obs(), _regime_cfg(), _risk_cfg())
        assert res.passed is False
        assert res.layer == "V2_GEOMETRY"

    def test_v3_flow_opposition(self):
        # bearish CVD against a BULLISH pullback -> veto
        res = apply_vetoes("BULLISH", "pullback", _geom(),
                           _obs(cvd=-0.4), _regime_cfg(), _risk_cfg())
        assert res.passed is False
        assert res.layer == "V3_FLOW"

    def test_v3_fade_exempt_from_flow(self):
        # sweep_and_fade is the only counter-trend template allowed
        res = apply_vetoes("BULLISH", "sweep_and_fade", _geom(template="sweep_and_fade"),
                           _obs(cvd=-0.4), _regime_cfg(), _risk_cfg())
        assert res.passed is True

    def test_v4_entry_too_far(self):
        res = apply_vetoes("BULLISH", "pullback", _geom(entry=85.0, sl=75.0),
                           _obs(), _regime_cfg(), _risk_cfg())
        assert res.passed is False
        assert res.layer == "V4_STRUCTURE"

    def test_v5_chaos_rejects_momentum(self):
        res = apply_vetoes("BULLISH", "momentum", _geom(template="momentum"),
                           _obs(vol_exp=2.5), _regime_cfg(), _risk_cfg())
        assert res.passed is False
        assert res.layer == "V5_ENERGY"

    def test_v5_chaos_allows_hit_and_run(self):
        res = apply_vetoes("BULLISH", "hit_and_run", _geom(template="hit_and_run"),
                           _obs(vol_exp=2.5), _regime_cfg(), _risk_cfg())
        assert res.passed is True

    def test_v5_squeeze_rejects_pullback(self):
        res = apply_vetoes("BULLISH", "pullback", _geom(),
                           _obs(squeeze=0.5), _regime_cfg(), _risk_cfg())
        assert res.passed is False
        assert res.layer == "V5_ENERGY"

    def test_v5_squeeze_allows_mean_reversion(self):
        res = apply_vetoes("BULLISH", "dle_mean_reversion", _geom(template="dle_mean_reversion"),
                           _obs(squeeze=0.5), _regime_cfg(), _risk_cfg())
        assert res.passed is True

    def test_v5_momentum_requires_strong_trend(self):
        res = apply_vetoes("BULLISH", "momentum", _geom(template="momentum"),
                           _obs(trend=0.0), _regime_cfg(), _risk_cfg())
        assert res.passed is False
        assert res.layer == "V5_ENERGY"

    def test_v5_pullback_requires_trend(self):
        res = apply_vetoes("BULLISH", "pullback", _geom(),
                           _obs(trend=0.0), _regime_cfg(), _risk_cfg())
        assert res.passed is False
        assert res.layer == "V5_ENERGY"

    def test_v5_mean_reversion_forbidden_in_strong_trend(self):
        res = apply_vetoes("BULLISH", "dle_mean_reversion",
                           _geom(template="dle_mean_reversion"),
                           _obs(trend=0.6), _regime_cfg(), _risk_cfg())
        assert res.passed is False
        assert res.layer == "V5_ENERGY"
