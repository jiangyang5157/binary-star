"""Timeframe / decision grid config tests (15m/1h and 1h/4h profiles)."""
from src.pipeline import profile as P


def test_decision_micro_bars_config_and_15m_grid():
    """micro × N 可配置：15m/1h N=1；1h/4h N=4。"""
    b = P.active_profile(profile_id="15m_1h_m15")
    c = P.active_profile(profile_id="1h_4h")
    assert (b["decision_micro_bars"], b["grid_step"], b["decision_interval_minutes"]) == (1, 1, 15.0)
    assert (c["decision_micro_bars"], c["grid_step"], c["decision_interval_minutes"]) == (4, 4, 240.0)
    assert b["id"] == "15m_1h_m15" and b["key_era"] == "profile"
    assert c["id"] == "1h_4h" and c["key_era"] == "profile"
