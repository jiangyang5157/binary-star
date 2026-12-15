"""纸面成交模拟（Stage 6 核心）+ exit policy + patch 小工具 单元测试（合成数据）。"""
import pytest

from src.pipeline.data import Candle
from src.stages.simulate import simulate_order
from src.strategies.base import OrderPlan


def _bar(open_, high, low, close, t=0):
    return Candle(open_time=t, open=open_, high=high, low=low, close=close,
                  volume=1.0, close_time=t + 1)


def test_limit_no_fill():
    r = simulate_order(OrderPlan("LONG", "limit", 100, 110, 95), [_bar(101, 102, 101.5, 101.8)])
    assert not r.filled and r.exit_reason == "no_fill"


def test_limit_fill_tp():
    bars = [_bar(101, 102, 99, 101, 0), _bar(101, 111, 100, 110, 1)]
    r = simulate_order(OrderPlan("LONG", "limit", 100, 110, 95), bars)
    assert r.filled and r.exit_reason == "tp" and r.pnl_r > 0


def test_limit_fill_sl():
    bars = [_bar(101, 102, 99, 101, 0), _bar(99, 100, 94, 95, 1)]
    r = simulate_order(OrderPlan("LONG", "limit", 100, 110, 95), bars)
    assert r.filled and r.exit_reason == "sl" and r.pnl_r < 0


def test_short_limit_tp():
    bars = [_bar(104, 106, 103, 105, 0), _bar(105, 105.5, 99, 100, 1)]
    r = simulate_order(OrderPlan("SHORT", "limit", 105, 100, 108), bars)
    assert r.filled and r.exit_reason == "tp" and r.pnl_r > 0


def test_market_fills_at_entry():
    r = simulate_order(OrderPlan("LONG", "market", 100, 110, 95), [_bar(100, 111, 99, 110)])
    assert r.filled and r.bars_to_fill == 0


def test_simulator_records_mae_mfe():
    bars = [_bar(101, 102, 99, 101, 0), _bar(99, 111, 94, 110, 1)]
    r = simulate_order(OrderPlan("LONG", "limit", 100, 110, 95), bars)
    assert r.exit_reason == "sl"
    assert r.mae_r == pytest.approx(6 / 5, abs=0.01)     # entry 100 -> low 94
    assert r.mfe_r == pytest.approx(11 / 5, abs=0.01)    # entry 100 -> high 111


def test_post_fill_runs_until_sl_tp_or_open():
    """成交后不设固定超时：到数据末尾都没碰 TP/SL → open（不是 timeout）。"""
    bars = [_bar(101, 102, 100.5, 101, 0), _bar(101, 102, 100.5, 101, 1),
            _bar(101, 102, 100.5, 101, 2)]
    r = simulate_order(OrderPlan("LONG", "market", 101, 120, 90), bars)
    assert r.filled and r.exit_reason == "open"
    assert r.pnl_r is None and r.exit_price is None and r.bars_held == 3


def test_exit_policy_trailing_and_breakeven():
    from src.execution.exit_policy import ExitPolicyConfig, ExitState, step

    cfg = ExitPolicyConfig(breakeven_r=1.0, trail_start_r=1.0, trail_distance_r=1.0, partial_tp=[])
    state = ExitState(direction="LONG", entry=100.0, risk=5.0, sl=95.0, tp=120.0,
                      best=100.0, worst=100.0)
    res = step(state, _bar(100, 115, 99, 114), cfg, fee=0.0)
    assert not res.exited
    # 3R 有利：trailing SL = 115 - 1R(5) = 110（覆盖 breakeven 的 100）
    assert state.sl == pytest.approx(110.0)


def test_exit_policy_partial_tp():
    from src.execution.exit_policy import ExitPolicyConfig, ExitState, step

    cfg = ExitPolicyConfig(breakeven_r=1.0, trail_start_r=0.0, trail_distance_r=0.0,
                           partial_tp=[(2.0, 0.5)])
    state = ExitState(direction="LONG", entry=100.0, risk=5.0, sl=95.0, tp=200.0,
                      best=100.0, worst=100.0)
    res = step(state, _bar(100, 111, 100, 110), cfg, fee=0.0)
    assert res.partial_qty == pytest.approx(0.5)
    assert state.qty == pytest.approx(0.5)


def test_pending_timeout_from_macro_config():
    """pending 窗口 = pending_timeout_macro_bars × (macro/micro 周期比)；当前 2×4=8 根。"""
    from src.execution.exit_policy import pending_fill_window, pending_timeout_minutes
    assert pending_fill_window() == 8
    assert pending_timeout_minutes() == 120


def test_patch_config_value_preserves_comment(tmp_path):
    from src.stages.patch import patch_config_value

    path = tmp_path / "c.yaml"
    path.write_text("a: 1\nstructural_buffer_atr: 0.75  # note\nb: 2\n", encoding="utf-8")
    assert patch_config_value(path, "structural_buffer_atr", 2.5)
    assert "structural_buffer_atr: 2.5  # note" in path.read_text(encoding="utf-8")


def test_fitness_requires_min_fills():
    from src.stages.patch import _fitness

    assert _fitness({"fills": 3, "total_r": 10.0}, 5) == float("-inf")
    assert _fitness({"fills": 5, "total_r": 10.0}, 5) == 10.0
