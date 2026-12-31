"""Regression tests for Binance microsecond timestamp normalization (XAUTUSDT P0 fix)."""
from __future__ import annotations

from pathlib import Path

from src.execution.exit_classifier import match_entry_trades, select_closing_trades
from src.execution.ledger import ExecutionLedger
from src.execution.timestamps import normalize_ts_ms
from src.pipeline.llm_strategy.cooldown import evaluate_pre_gate_cooldown
from src.pipeline.llm_strategy.light_gate import LightGateConfig


def test_normalize_ts_ms_units() -> None:
    # Real 16-digit Binance Cross Margin SAPI microsecond transactTime
    assert normalize_ts_ms(1798650051955080) == 1798650051955
    # 19-digit nanoseconds
    assert normalize_ts_ms(1798650051955080000) == 1798650051955
    # 13-digit milliseconds (unchanged)
    assert normalize_ts_ms(1798650051955) == 1798650051955
    # 10-digit seconds
    assert normalize_ts_ms(1798650051) == 1798650051000
    # Synthetic small test timestamps pass through unchanged
    assert normalize_ts_ms(0) == 0
    assert normalize_ts_ms(None) == 0
    assert normalize_ts_ms(1000) == 1000
    assert normalize_ts_ms(86_400_000) == 86_400_000


def test_select_closing_trades_handles_microsecond_since() -> None:
    trades = [
        {"id": 23007861, "orderId": 1407261471, "time": 1798650051000, "price": "3513.13", "qty": "0.212", "isBuyer": False},
        {"id": 23025121, "orderId": 1407261566, "time": 1798685498000, "price": "3555.0", "qty": "0.212", "isBuyer": True},
    ]
    rows = select_closing_trades(trades, side="SHORT", since=1798650051955080)
    assert len(rows) == 1
    assert rows[0]["orderId"] == 1407261566

    entry_rows = match_entry_trades(trades, side="SHORT", since_ts=1798650051955080)
    assert len(entry_rows) == 1
    assert entry_rows[0]["orderId"] == 1407261471


def test_cooldown_normalizes_microsecond_execution_ts() -> None:
    gate_cfg = LightGateConfig(cooldown_macro_bars=2.0)
    ev = evaluate_pre_gate_cooldown(
        cutoff_ms=1798706400000,          # ~15h after fill
        last_trigger_cutoff_ms=1798650000000,
        last_trigger_was_order=True,
        gate_cfg=gate_cfg,
        macro_ms=3_600_000,
        last_execution_ts_ms=1798650051955080,  # 16-digit microseconds
    )
    assert ev.blocked is False


def test_ledger_normalizes_microsecond_timestamps(tmp_path: Path) -> None:
    led = ExecutionLedger("XAUTUSDT", root=tmp_path)
    led.record_filled("ex_test", ts=1798650051955080, price=3513.13, qty=0.212, order_id="1407261471")
    led.record_protected("ex_test", ts=1798650051955080, ok=True, stop_loss=3555.0, take_profit=3454.18)
    led.record_closed("ex_test", ts=1798685498000000, price=3555.0, qty=0.212, reason="sl")
    evs = led.events()
    assert [e["ts"] for e in evs] == [1798650051955, 1798650051955, 1798685498000]
