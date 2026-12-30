"""Tests for Pre-Fill TP Invalidation, Cooldown module, and Daily Digest / Weekly GC emails."""
from __future__ import annotations

from src.execution.bar_simulator import simulate_selected
from src.execution.decision_sources import DecisionView, StaticDecisionSource
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import FixedSlTpPolicy
from src.execution.executor import ExecutorConfig
from src.execution.intents import OrderIntent
from src.execution.ledger import ExecutionLedger
from src.execution.paper_broker import PaperBroker
from src.notifications import ops_digest_email as ode
from src.pipeline.llm_strategy.cooldown import (
    evaluate_pre_gate_cooldown,
    hold_cooldown_allows_trigger,
)
from src.pipeline.llm_strategy.light_gate import LightGateConfig

COST = {"taker_fee_rate": 0.00075, "maker_fee_rate": 0.00075, "sl_slippage_buffer": 0.0}
TS = 1_000_000


def test_bar_simulator_invalidates_unfilled_limit_when_tp_hit_first():
    sel_long = {
        "side": "long",
        "order_intent": {
            "order_type": "limit", "entry": 100.0, "limit_price": 100.0,
            "stop_loss": 95.0, "take_profit": 110.0, "pending_timeout_min": 1440,
        },
    }
    bars_long = [
        {"open_time": TS, "open": 102.0, "high": 103.0, "low": 101.0, "close": 102.0},
        # Bar 1: rallies straight to TP=110 without ever touching limit=100!
        {"open_time": TS + 900_000, "open": 102.0, "high": 111.0, "low": 101.5, "close": 109.0},
        # Bar 2: crashes through limit=100 -> must NOT fill because order was invalidated on Bar 1!
        {"open_time": TS + 1_800_000, "open": 109.0, "high": 109.0, "low": 94.0, "close": 94.5},
    ]
    sim = simulate_selected("ETHUSDT", TS, sel_long, bars_long, COST, cancel_pending_on_tp_hit=True)
    assert sim["status"] == "pending"
    assert sim["reason"] == "pending_tp_invalidated"
    assert sim["expired"] is True
    assert sim["invalidated_ts"] == TS + 900_000

    # With cancel_pending_on_tp_hit=False, legacy behavior would catch the knife on Bar 2 and hit SL
    sim_off = simulate_selected("ETHUSDT", TS, sel_long, bars_long, COST, cancel_pending_on_tp_hit=False)
    assert sim_off["status"] == "resolved" and sim_off["outcome"]["exit_reason"] == "sl"

    # SHORT mirror: drops straight to TP=90 without touching limit=100
    sel_short = {
        "side": "short",
        "order_intent": {
            "order_type": "limit", "entry": 100.0, "limit_price": 100.0,
            "stop_loss": 105.0, "take_profit": 90.0, "pending_timeout_min": 1440,
        },
    }
    bars_short = [
        {"open_time": TS, "open": 98.0, "high": 99.0, "low": 97.0, "close": 98.0},
        {"open_time": TS + 900_000, "open": 98.0, "high": 99.0, "low": 89.5, "close": 91.0},
        {"open_time": TS + 1_800_000, "open": 91.0, "high": 106.0, "low": 91.0, "close": 105.5},
    ]
    sim_s = simulate_selected("ETHUSDT", TS, sel_short, bars_short, COST, cancel_pending_on_tp_hit=True)
    assert sim_s["status"] == "pending" and sim_s["reason"] == "pending_tp_invalidated"

    # Deep-pullback bounce order (ref_close=102 already > tp=90) must NOT self-cancel on Bar 1
    sel_deep = {
        "side": "long",
        "order_intent": {
            "order_type": "limit", "entry": 80.0, "limit_price": 80.0,
            "stop_loss": 75.0, "take_profit": 90.0, "pending_timeout_min": 1440,
        },
    }
    sim_deep = simulate_selected("ETHUSDT", TS, sel_deep, bars_long, COST, cancel_pending_on_tp_hit=True)
    assert sim_deep["status"] == "pending" and sim_deep["reason"] == "pending_timeout" and sim_deep["expired"] is False


def test_execution_runner_paper_invalidates_pending_limit_on_tp_hit(tmp_path):
    pol = FixedSlTpPolicy(sl_slippage_buffer=0.0)
    br = PaperBroker("ETHUSDT", pol, taker_fee_rate=0.00075, precision_qty=4, min_order_qty=0.001)
    led = ExecutionLedger("ETHUSDT", root=tmp_path)
    ec = ExecutorConfig(symbol="ETHUSDT", precision_qty=4, min_order_qty=0.001, taker_fee_rate=0.00075)
    intent = OrderIntent("ETHUSDT", "LONG", "limit", 100.0, 95.0, 110.0, 1.0, "llm_strategy_run:tp1",
                         "llm_strategy_v1", "gemini-flash-lite-latest", 10, "llm_strategy_run",
                         limit_price=100.0, pending_timeout_min=1440)
    src = StaticDecisionSource([DecisionView("ETHUSDT", TS, "enter", "llm_strategy_run:tp1", "llm_strategy_run", intent=intent)])
    runner = ExecutionRunner("ETHUSDT", decision_source=src, broker=br, exit_policy=pol, ledger=led,
                             mode="paper", balance_usdt=1000.0, cap_usdt=1000.0, executor_cfg=ec,
                             cancel_pending_on_tp_hit=True)
    # Bar 0: submits resting limit @ 100
    runner.on_bar({"open_time": TS, "open": 102.0, "high": 103.0, "low": 101.0, "close": 102.0})
    assert runner.status()["pending"] is not None
    # Bar 1: rallies past TP=110 without touching limit=100 -> immediately cancelled!
    runner.on_bar({"open_time": TS + 900_000, "open": 102.0, "high": 111.0, "low": 101.5, "close": 109.0})
    assert runner.status()["pending"] is None and runner.status()["open"] is None
    # Bar 2: crashes through 100 -> must NOT enter or fill!
    runner.on_bar({"open_time": TS + 1_800_000, "open": 109.0, "high": 109.0, "low": 94.0, "close": 94.5})
    assert led.closed_trades() == [] and led.open_state() is None
    cancels = [e for e in led.events() if e.get("type") == "cancelled"]
    assert len(cancels) == 1 and cancels[0]["reason"] == "pending_tp_invalidated"


def test_execution_runner_live_invalidates_pending_limit_on_mark_price_tp(tmp_path):
    class FakeLiveBroker:
        def __init__(self):
            self.mark = 102.0
            self.cancelled = 0
        def on_bar(self, bar): pass
        def drain_events(self): return []
        def get_position(self, symbol): return None
        def mark_price(self): return self.mark
        def place_limit_order(self, symbol, side, qty, price, **kw): return "oid-1"
        def cancel_all_symbol_orders(self, symbol):
            self.cancelled += 1
            return True

    pol = FixedSlTpPolicy()
    br = FakeLiveBroker()
    led = ExecutionLedger("ETHUSDT", root=tmp_path)
    ec = ExecutorConfig(symbol="ETHUSDT", precision_qty=4, min_order_qty=0.001, taker_fee_rate=0.00075)
    intent = OrderIntent("ETHUSDT", "LONG", "limit", 100.0, 95.0, 110.0, 1.0, "llm_strategy_run:tp_live",
                         "llm_strategy_v1", "gemini-flash-lite-latest", 10, "llm_strategy_run",
                         limit_price=100.0, pending_timeout_min=1440)
    src = StaticDecisionSource([DecisionView("ETHUSDT", TS, "enter", "llm_strategy_run:tp_live", "llm_strategy_run", intent=intent)])
    runner = ExecutionRunner("ETHUSDT", decision_source=src, broker=br, exit_policy=pol, ledger=led,
                             mode="live", balance_usdt=1000.0, cap_usdt=1000.0, executor_cfg=ec,
                             cancel_pending_on_tp_hit=True)
    runner.on_bar({"open_time": TS, "open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0})
    assert runner.status()["pending"] is not None and br.cancelled == 0
    # Mark jumps to TP=110.5 before limit fills -> cancelled!
    br.mark = 110.5
    runner.on_bar({"open_time": TS + 15_000, "open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0})
    assert runner.status()["pending"] is None and br.cancelled == 1
    assert any(e.get("type") == "cancelled" and e.get("reason") == "pending_tp_invalidated" for e in led.events())


def test_cooldown_pure_evaluation_and_hold_bypass():
    cfg = LightGateConfig(cooldown_macro_bars=4.0, hold_cooldown_macro_bars=2.0, hold_fresh_event_bypass=True)
    H = 3_600_000
    # Same cutoff always blocked
    ev0 = evaluate_pre_gate_cooldown(cutoff_ms=10 * H, last_trigger_cutoff_ms=10 * H, last_trigger_was_order=False, gate_cfg=cfg, macro_ms=H)
    assert ev0.blocked and ev0.cooldown_kind == "same_cutoff"
    # Order cooldown anchored to later execution_ts (e.g. SL exit at 12H -> still cooling at 15H, clear at 16H)
    ev1 = evaluate_pre_gate_cooldown(cutoff_ms=15 * H, last_trigger_cutoff_ms=10 * H, last_trigger_was_order=True, gate_cfg=cfg, macro_ms=H, last_execution_ts_ms=12 * H)
    assert ev1.blocked and ev1.cooldown_kind == "order"
    ev2 = evaluate_pre_gate_cooldown(cutoff_ms=16 * H, last_trigger_cutoff_ms=10 * H, last_trigger_was_order=True, gate_cfg=cfg, macro_ms=H, last_execution_ts_ms=12 * H)
    assert not ev2.blocked
    # Hold cooldown with bypass -> deferred until gate check
    ev3 = evaluate_pre_gate_cooldown(cutoff_ms=11 * H, last_trigger_cutoff_ms=10 * H, last_trigger_was_order=False, gate_cfg=cfg, macro_ms=H)
    assert (not ev3.blocked) and ev3.in_hold_cooldown
    assert not hold_cooldown_allows_trigger(["near_prior_day_va"], in_hold_cooldown=True)
    assert hold_cooldown_allows_trigger(["fresh_macro_breakout"], in_hold_cooldown=True)


def test_ops_digest_and_weekly_gc_email_renderers():
    snap = {
        "generated_local": "2026-12-27 08:30 NZDT",
        "dashboard_reachable": True,
        "alerts": [],
        "equity_usdt": 1056.12,
        "symbols": [
            {"symbol": "BTCUSDT", "running": True, "blocked": "", "last_error": "", "has_position": False, "has_pending": False, "gate_hits_24h": 3, "llm_calls_24h": 2},
            {"symbol": "ETHUSDT", "running": True, "blocked": "", "last_error": "", "has_position": True, "has_pending": False, "gate_hits_24h": 4, "llm_calls_24h": 3},
        ],
        "perf_24h": {"n": 1, "net_r": 0.87, "net_usd": 8.72, "tp_n": 1, "be_n": 0, "sl_n": 0, "manual_n": 0},
        "perf_7d": {"n": 3, "net_r": 1.45, "net_usd": 14.5, "win_pct": 66.7, "one_shot_pct": 66.7},
        "gate_24h": {"hits": 7, "misses": 35, "cooldowns": 6, "llm_calls": 5, "fallback_calls": 1},
        "errors_24h": {"error_count": 0, "warn_count": 2, "top_errors": []},
        "disk": {"total_bytes": 520 * 1024 * 1024, "gc_keep_days": 180, "gc_reclaim_files": 12, "gc_reclaim_bytes": 3 * 1024 * 1024},
    }
    subj, text, html = ode.render_daily_digest_email(snap)
    assert subj.startswith("[OK] BinaryStar Daily Digest · 2/2 Live")
    assert "BTCUSDT" in text and "ETHUSDT" in html and "1 fallback" in html
    assert "<script" not in html and "http://" not in html and "https://" not in html

    snap_bad = dict(snap, dashboard_reachable=False, alerts=["Dashboard unreachable <err>"])
    subj2, _, html2 = ode.render_daily_digest_email(snap_bad)
    assert subj2.startswith("[ALERT] BinaryStar Daily Digest")
    assert "Dashboard unreachable &lt;err&gt;" in html2

    gc_subj, gc_text, gc_html = ode.render_weekly_gc_email({
        "generated_local": "2026-12-27 04:00 NZDT", "keep_days": 180,
        "deleted_files": 420, "deleted_bytes": 45 * 1024 * 1024,
        "kept_files": 12000, "kept_bytes": 500 * 1024 * 1024, "errors": [],
    })
    assert gc_subj.startswith("[OK] BinaryStar Weekly Data GC · Freed 45.0 MB")
    assert "420 files" in gc_text and "45.0 MB" in gc_html
    assert 'name="color-scheme" content="dark"' in gc_html

    # Disabled symbols (UI toggle) should not count against Live Loops or look broken
    snap_dis = dict(
        snap,
        symbols=[
            {"symbol": "XAUTUSDT", "enabled": True, "running": True, "blocked": "", "last_error": "", "has_position": False, "has_pending": False, "gate_hits_24h": 1, "llm_calls_24h": 1},
            {"symbol": "BTCUSDT", "enabled": True, "running": True, "blocked": "", "last_error": "", "has_position": False, "has_pending": False, "gate_hits_24h": 2, "llm_calls_24h": 1},
            {"symbol": "ETHUSDT", "enabled": False, "running": False, "blocked": "", "last_error": "", "has_position": False, "has_pending": False, "gate_hits_24h": 0, "llm_calls_24h": 0},
            {"symbol": "SOLUSDT", "enabled": False, "running": False, "blocked": "", "last_error": "", "has_position": False, "has_pending": False, "gate_hits_24h": 0, "llm_calls_24h": 0},
            {"symbol": "ZECUSDT", "enabled": True, "running": True, "blocked": "open", "last_error": "", "has_position": True, "has_pending": False, "gate_hits_24h": 3, "llm_calls_24h": 2},
        ],
    )
    subj_d, text_d, html_d = ode.render_daily_digest_email(snap_dis)
    assert subj_d.startswith("[OK] BinaryStar Daily Digest · 3/3 Live")
    assert "Disabled (UI toggle): ETHUSDT, SOLUSDT" in text_d
    assert "Disabled (UI toggle): ETHUSDT, SOLUSDT" in html_d
    assert "2 disabled" in html_d
    assert "BLK:open" not in html_d and "BLOCKED(open)" not in text_d
    assert 'name="color-scheme" content="dark"' in html_d

    # Daily digest HTML error page sanitizer
    from scripts.ops_daily_digest import _clean_error_text

    raw_500 = "(500, '<html>\\r\\n<head><title>500 Internal Server Error</title></head>\\r\\n<body><h1>500</h1></body></html>')"
    assert _clean_error_text(raw_500) == "HTTP 500: 500 Internal Server Error"
    assert _clean_error_text("timeout\n  connecting to host") == "timeout connecting to host"


def test_adaptive_heartbeat_config_and_live_loop_cadence(tmp_path):
    from types import SimpleNamespace
    import pytest
    from src.execution.exit_policies import HeartbeatConfig, load_heartbeat_config
    from src.execution.live_loop import LiveLoop

    # Production config loads cleanly
    hb = load_heartbeat_config()
    assert hb == HeartbeatConfig(idle_tick_seconds=15.0, active_tick_seconds=5.0)

    # Rejects active > idle
    bad = tmp_path / "exec_bad.yaml"
    bad.write_text("heartbeat:\n  idle_tick_seconds: 5.0\n  active_tick_seconds: 10.0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="active_tick_seconds"):
        load_heartbeat_config(bad)

    # Adaptive cadence switches between idle (15s) and active (5s) based on open/pending state
    lp = object.__new__(LiveLoop)
    lp.tick_seconds = 15.0
    lp.active_tick_seconds = 5.0
    lp._position_cache = None
    lp.runner = SimpleNamespace(status=lambda: {"open": None, "pending": None})
    assert lp._next_wait_seconds() == 15.0
    lp.runner = SimpleNamespace(status=lambda: {"open": None, "pending": "ex_pend"})
    assert lp._next_wait_seconds() == 5.0
    lp.runner = SimpleNamespace(status=lambda: {"open": "ex_open", "pending": None})
    assert lp._next_wait_seconds() == 5.0
    lp.runner = SimpleNamespace(status=lambda: {"open": None, "pending": None})
    lp._position_cache = object()
    assert lp._next_wait_seconds() == 5.0
