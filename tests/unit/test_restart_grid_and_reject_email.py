"""Regression tests for next_unclosed_grid_ts (restart :45-:59 macro skip) and broker_rejected alert email."""
from __future__ import annotations

from src.execution.live_loop import latest_closed_grid_ts, next_unclosed_grid_ts
from src.notifications.trade_lifecycle_email import render_order_rejected_email
from src.pipeline.data import load_system_config


def test_next_unclosed_grid_ts_does_not_skip_upcoming_macro_close() -> None:
    cfg = load_system_config()
    # Restart at 08:50:41.516 UTC (inside 08:45-09:00 bar)
    start_ms = 1798707041516
    min_ts = next_unclosed_grid_ts(start_ms, cfg)
    # 08:45:00 UTC is the currently forming bar (will close at 09:00:00 UTC)
    assert min_ts == 1798706700000
    # At startup (08:50:41), latest_closed_grid_ts is 08:30:00 -> still < min_ts (no stale run)
    assert latest_closed_grid_ts(start_ms, cfg) < min_ts
    # At 09:00:01 UTC, latest_closed_grid_ts becomes 08:45:00 -> >= min_ts (macro close fires!)
    after_close_ms = 1798707601000
    assert latest_closed_grid_ts(after_close_ms, cfg) == min_ts


def test_render_order_rejected_email_includes_error_and_exec_symbol() -> None:
    subj, body, html_body = render_order_rejected_email(
        symbol="BTCUSDT",
        mode="live",
        execution_ref="ex_test_rej",
        side="LONG",
        order_type="limit",
        qty=0.02,
        price=50000.0,
        stop_loss=49500.0,
        take_profit=51500.0,
        exec_symbol="BTCFDUSD",
        error_detail="code=-3045 The system does not have enough asset now.",
        ts_ms=1798707600000,
    )
    assert "ORDER REJECTED" in subj
    assert "BTCUSDT" in subj
    assert "-3045" in subj
    assert "BTCFDUSD" in body
    assert "-3045" in html_body
