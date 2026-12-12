"""Unit tests for the compact Phase-2 confidence score."""
from types import SimpleNamespace

from src.analyzer.confidence_calculator import compute_confidence


def _regime_cfg():
    return SimpleNamespace(trend_intensity_threshold=0.2, trend_intensity_strong=0.4,
                           volatility_extreme_ratio=2.2)


def _risk_cfg():
    return SimpleNamespace(min_rr_ranging=1.0, min_rr_trending=1.2,
                           max_holding_hours=72.0)


def _obs(trend=0.0, cvd=0.1, atr=10.0):
    return {"quantitative_metrics": {
        "price_dynamics": {"atr_macro": atr},
        "volume_profile": {"poc": 100.0, "vah": 110.0, "val": 90.0},
        "market_regime": {"trend_intensity": trend},
        "sentiment_signals": {"cvd_intensity_ratio": cvd},
    }}


def _plan(opinion="BULLISH", entry=95.0, sl=85.0, tp=120.0, rr=2.5,
          holding=10.0, reference="pullback at hvn", template="pullback"):
    return {
        "opinion": opinion,
        "tactical_parameters": {
            "entry": entry, "stop_loss": sl, "take_profit": tp,
            "rr_ratio": rr, "projected_holding_hours": holding,
        },
        "template": template,
        "geometry_reference": reference,
    }


def _mfc(shielded=True, rr_valid=True):
    return {"compliance_verdict": {"sl_is_shielded": shielded, "rr_is_valid": rr_valid}}


def _score(plan, obs=None, mfc=None):
    return compute_confidence(plan, obs or _obs(), mfc or _mfc(), [],
                              _regime_cfg(), _risk_cfg())


class TestConfidence:
    def test_neutral_is_zero(self):
        assert _score(_plan(opinion="NEUTRAL")) == 0.0

    def test_rr_invalid_is_zero(self):
        assert _score(_plan(), mfc=_mfc(rr_valid=False)) == 0.0

    def test_non_finite_is_zero(self):
        assert _score(_plan(entry=float("nan"))) == 0.0
        assert _score(_plan(entry=float("inf"))) == 0.0

    def test_missing_config_is_zero(self):
        assert compute_confidence(_plan(), _obs(), _mfc()) == 0.0

    def test_healthy_plan_scores_positive_and_bounded(self):
        s = _score(_plan())
        assert 0.0 < s <= 100.0

    def test_shielded_scores_higher_than_kinetic(self):
        shielded = _score(_plan(reference="pullback at hvn"), mfc=_mfc(shielded=True))
        kinetic = _score(_plan(reference="kinetic fallback"), mfc=_mfc(shielded=False))
        assert shielded > kinetic

    def test_better_rr_scores_higher(self):
        low = _score(_plan(rr=1.1))
        high = _score(_plan(rr=2.5))
        assert high >= low

    def test_missing_data_reduces_score(self):
        full = _score(_plan())
        no_data = _score(_plan(), obs={"quantitative_metrics": {}})
        assert full > no_data
