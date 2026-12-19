"""Timeframe / decision grid config tests (new 30m/15m/4h profiles only)."""
from src.pipeline import profile as P


def test_decision_micro_bars_config_and_15m_grid():
    """micro × N 可配置：30m baseline N=2；15m research grid N=1；1h_4h N=4。"""
    a = P.active_profile(profile_id="15m_1h")
    b = P.active_profile(profile_id="15m_1h_m15")
    c = P.active_profile(profile_id="1h_4h")
    assert (a["decision_micro_bars"], a["grid_step"], a["decision_interval_minutes"]) == (2, 2, 30.0)
    assert (b["decision_micro_bars"], b["grid_step"], b["decision_interval_minutes"]) == (1, 1, 15.0)
    assert (c["decision_micro_bars"], c["grid_step"], c["decision_interval_minutes"]) == (4, 4, 240.0)
    assert b["id"] == "15m_1h_m15" and b["key_era"] == "profile"
    assert a["id"] == "15m_1h" and a["legacy"] is True
