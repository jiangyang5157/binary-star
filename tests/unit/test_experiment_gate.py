"""Minimal experiment gate pure-helper tests (no subprocess, no live)."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("experiment_gate", ROOT / "scripts" / "experiment_gate.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_interest_sensitivity_reduces_r_by_risk_distance_and_hold():
    trades = [{"pnl_r": 1.0, "entry": 100.0, "sl": 95.0, "bars_held": 96}]  # 1% SL, 1 day
    out = mod._pnl_after_interest(trades, borrow_apr=0.10, bar_minutes=15.0)
    # 0.10 * 1/365 / 0.05 = 0.00548 R
    assert 0.99 < out[0] < 1.0
    trades2 = [{"pnl_r": 1.0, "entry": 100.0, "sl": 90.0, "bars_held": 0}]
    assert mod._pnl_after_interest(trades2, 0.10)[0] == 1.0


def test_zero_interest_is_noop():
    trades = [{"pnl_r": 1.0, "entry": 100.0, "sl": 95.0, "bars_held": 96}]
    out = mod._pnl_after_interest(trades, borrow_apr=0.0, bar_minutes=15.0)
    assert out[0] == 1.0


def test_bootstrap_and_quarters():
    b = mod._bootstrap_p05(np.array([1.0, 2.0, -1.0, 3.0]), n_boot=200, seed=1)
    assert b["mean_p05"] is not None and b["mean_p50"] > 0
    q = mod._quarter_positive_ratio([
        {"decision_ts": 1770000000000, "pnl_r": 1.0},
        {"decision_ts": 1770000900000, "pnl_r": -0.5},
        {"decision_ts": 1780000000000, "pnl_r": 2.0},
    ])
    assert q["ratio"] == 1.0 and len(q["quarters"]) == 2
