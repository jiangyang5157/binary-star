"""Unit tests for trade lifecycle emails: FILLED, ONE-SHOT +1R, and CLOSED."""
from __future__ import annotations

from src.execution.decision_sources import DecisionView, StaticDecisionSource
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import OneShotExitConfig, OneShotPartialBePolicy
from src.execution.executor import ExecutorConfig
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.execution.paper_broker import PaperBroker
from src.notifications import trade_lifecycle_email as tle


def test_render_order_filled_email_live_and_slippage():
    subj, text, html = tle.render_order_filled_email(
        symbol="ETHUSDT", mode="live", execution_ref="ex_fill_1",
        side="LONG", fill_price=1572.0, qty=0.6363,
        fill_ts=1798283100000, intended_entry=1571.5,
        stop_loss=1562.0, take_profit=1595.0, order_type="limit", protected_ok=True,
    )
    assert subj == "[LIVE] FILLED ETHUSDT LONG @ 1572 · OCO ACTIVE"
    assert "Fill price: 1572" in text and "OCO active" in text
    assert "ETHUSDT" in html and "OCO ACTIVE" in html and "1562" in html and "1595" in html
    assert "<script" not in html and "http://" not in html and "https://" not in html


def test_render_one_shot_email_split_and_pure_be():
    subj, text, html = tle.render_one_shot_email(
        symbol="ETHUSDT", mode="live", execution_ref="ex_os_1",
        side="LONG", entry_price=1571.5, exec_price=1581.0,
        partial_qty=0.4454, remaining_qty=0.1909,
        new_sl=1572.925, new_tp=1595.0, split_executed=True, oco_ok=True,
        ts=1798284000000,
    )
    assert subj.startswith("[LIVE] ONE-SHOT +1R ETHUSDT · 70% LOCKED +$4.23")
    assert "Market-closed 70%" in text and "1572.925" in text
    assert "70% LOCKED" in html and "1572.925" in html and "1595" in html

    subj_be, text_be, html_be = tle.render_one_shot_email(
        symbol="SOLFDUSD", mode="paper", execution_ref="ex_os_2",
        side="SHORT", entry_price=100.0, exec_price=98.0,
        partial_qty=0.0, remaining_qty=0.12,
        new_sl=99.7, new_tp=96.0, split_executed=False, oco_ok=True,
    )
    assert subj_be == "[PAPER LIVE] ONE-SHOT BE SOLFDUSD · SL MOVED @ 99.7"
    assert "Pure BE fallback" in text_be and "BE PROTECTED" in html_be


def test_render_trade_closed_email_two_leg_one_shot():
    # Real combined-total contract: BinanceMarginBroker & PaperBroker emit total_qty (100%)
    # and blended weighted-average exit_price across both legs.
    pe_qty, pe_px = 0.4454, 1581.0
    leg2_qty, leg2_px = 0.1909, 1595.0
    total_qty = pe_qty + leg2_qty  # 0.6363
    blended_exit_px = (pe_qty * pe_px + leg2_qty * leg2_px) / total_qty
    subj, text, html = tle.render_trade_closed_email(
        symbol="ETHUSDT", mode="live", execution_ref="ex_cl_1",
        side="LONG", entry_price=1571.5, exit_price=blended_exit_px, exit_qty=total_qty,
        exit_reason="tp", fee_usd=1.50, stop_loss=1562.0,
        fill_ts=1798283100000, close_ts=1798290300000, bars_held=8,
        partial_exit={"split_executed": True, "partial_qty": pe_qty, "price": pe_px},
    )
    # Leg1: (1581-1571.5)*0.4454 = +4.2313; Leg2: (1595-1571.5)*0.1909 = +4.48615 -> gross 8.71745 - 1.50 = +7.22
    # Init risk = (1571.5 - 1562.0) * 0.6363 = 6.04485 -> net_r = 7.21745 / 6.04485 = +1.19R (NOT double-counted!)
    assert subj == "[LIVE] CLOSED ETHUSDT +$7.22 (+1.19R) · TP"
    assert "One-Shot 2-leg:" in text and "0.1909 ETH @ 1595 (+$4.49)" in text
    assert "0.4454 ETH @ 1581 (+$4.23)" in text
    assert "Held" not in text and "Hold time: 2h" in text
    assert "One-Shot 2-Leg Breakdown" in html and "+$7.22" in html and "2h" in html
    assert "0.6363 ETH" in html
    assert 'name="color-scheme" content="dark"' in html
    assert "INTENT" in html and "FILLED" in html and "+1R BE" in html
    assert "Leg 1 (70%)" in html and "Runner TP (30%)" in html
    assert "<script" not in html and "http://" not in html and "https://" not in html


def test_render_trade_closed_email_total_qty_le_partial_fallback():
    # Edge case: total_qty <= pe_qty (e.g. partial closed whole position or rounding dust)
    # Must NOT divide by zero or show negative Leg 2; authoritative total_qty/total_gross preserved.
    subj, text, html = tle.render_trade_closed_email(
        symbol="ETHUSDT", mode="live", execution_ref="ex_cl_edge",
        side="LONG", entry_price=1571.5, exit_price=1581.0, exit_qty=0.4454,
        exit_reason="tp", fee_usd=0.50, stop_loss=1562.0,
        partial_exit={"split_executed": True, "partial_qty": 0.4454, "price": 1581.0},
    )
    # Gross = (1581 - 1571.5) * 0.4454 = +4.2313 -> Net = +3.73
    assert subj.startswith("[LIVE] CLOSED ETHUSDT +$3.73")
    assert "One-Shot 2-leg:" not in text
    assert "One-Shot 2-Leg Breakdown" not in html


def test_runner_fires_lifecycle_emails_only_when_enabled(tmp_path, monkeypatch):
    sent: list[tuple[str, dict]] = []
    monkeypatch.setattr(tle, "notify_order_filled", lambda **kw: sent.append(("fill", kw)) or True)
    monkeypatch.setattr(tle, "notify_one_shot_triggered", lambda **kw: sent.append(("one_shot", kw)) or True)
    monkeypatch.setattr(tle, "notify_trade_closed", lambda **kw: sent.append(("closed", kw)) or True)

    ts = 1_000_000
    bars = [
        {"open_time": ts, "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0},
        # Bar 1 fills at open=100, then hits +1.0R (110) triggering One-Shot partial + BE
        {"open_time": ts + 900_000, "open": 100.0, "high": 111.0, "low": 99.5, "close": 110.5},
        # Bar 2 hits runner TP=120
        {"open_time": ts + 1_800_000, "open": 110.5, "high": 121.0, "low": 109.0, "close": 120.5},
    ]

    def _run(notify: bool, sub: str) -> None:
        os_cfg = OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0, min_notional_usdt=10.0)
        pol = OneShotPartialBePolicy(sl_slippage_buffer=0.0, one_shot_cfg=os_cfg)
        br = PaperBroker("ETHUSDT", pol, taker_fee_rate=0.00075, precision_qty=4, min_order_qty=0.001)
        led = ExecutionLedger("ETHUSDT", root=tmp_path / sub)
        ec = ExecutorConfig(symbol="ETHUSDT", precision_qty=4, min_order_qty=0.001, taker_fee_rate=0.00075)
        intent = OrderIntent("ETHUSDT", "LONG", "market", 100.0, 90.0, 120.0, 1.0, "llm_strategy_run:r1",
                             "llm_strategy_v1", "gemini-flash-lite-latest", 10, "llm_strategy_run")
        src = StaticDecisionSource([DecisionView("ETHUSDT", ts, "enter", "llm_strategy_run:r1", "llm_strategy_run", intent=intent)])
        runner = ExecutionRunner("ETHUSDT", decision_source=src, broker=br, exit_policy=pol, ledger=led,
                                 mode="paper", balance_usdt=1000.0, cap_usdt=1000.0, executor_cfg=ec,
                                 notify_lifecycle=notify)
        runner.run_bars(bars)

    # Disabled (default / replay) -> zero lifecycle emails
    _run(False, "off")
    assert sent == []

    # Enabled (LiveLoop) -> fill, one_shot, closed all fire in order!
    _run(True, "on")
    assert [k for k, _ in sent] == ["fill", "one_shot", "closed"]
    assert sent[0][1]["fill_price"] == 100.0
    assert sent[1][1]["split_executed"] is True
    assert sent[2][1]["exit_reason"] == "tp"
    assert sent[2][1]["partial_exit"]["split_executed"] is True
    # Render PaperBroker's real combined payload and verify zero double-counting:
    # Entry=100, SL=90, Leg1=70%@110 (+7/u), Leg2=30%@120 (+6/u) -> blended exit=113, gross = 13 * qty
    closed_kw = sent[2][1]
    c_subj, c_text, _ = tle.render_trade_closed_email(**closed_kw)
    expected_gross = (closed_kw["exit_price"] - closed_kw["entry_price"]) * closed_kw["exit_qty"]
    expected_net = expected_gross - closed_kw["fee_usd"]
    assert f"+${expected_net:.2f}" in c_subj
    assert "One-Shot 2-leg:" in c_text
    assert "@ 120" in c_text
