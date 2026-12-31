from types import SimpleNamespace

from src.execution.decision_sources import DecisionView
from src.execution.intents import OrderIntent
from src.notifications import order_email as oe


def _view():
    intent = OrderIntent("BTCUSDT", "LONG", "market", 100.0, 95.0, 115.0, 1.0, "dec-1",
                         release="btc_pdva_r1", strategy="btc_pdva", priority=10,
                         source_stage="strategy_decision")
    return DecisionView("BTCUSDT", 1797970500000, "enter", "dec-1", "strategy_decision",
                        release="btc_pdva_r1", strategy="btc_pdva", priority=10,
                        intent=intent, reason_codes=("btc_pdva",))


def test_render_order_email_includes_mode_and_order_plan():
    subject, body = oe.render_order_email(
        symbol="BTCUSDT", mode="paper", view=_view(),
        sizing=SimpleNamespace(ok=True, reason="", risk_base_usdt=1000, risk_base_source="equity",
                               risk_pct_effective=1.0, risk_usdt=10, qty=0.2,
                               notional_usdt=20, notional_cap_usdt=1000))
    assert subject.startswith("[PAPER LIVE]") and "ORDER ENTER" in subject
    assert "Mode: paper" in body
    assert "Entry reference: 100" in body
    assert "Stop loss: 95" in body
    assert "Take profit: 115" in body
    assert "Current price: 100" in body
    assert "not a fill confirmation" in body
    assert "Reward / risk: 3R" in body
    assert "no real order was sent" in body
    html = oe.render_order_email_html(symbol="BTCUSDT", mode="paper", view=_view(),
                                      sizing=SimpleNamespace(ok=True, reason="", risk_base_usdt=1000,
                                                             risk_base_source="equity", risk_pct_effective=1.0,
                                                             risk_usdt=10, qty=0.2, notional_usdt=20,
                                                             notional_cap_usdt=1000))
    assert "ORDER INTENT — not a fill confirmation" in html
    assert "PAPER LIVE" in html and "BTCUSDT" in html and "Stop loss" in html
    assert "Current price" in html
    assert "<script" not in html and "http://" not in html


def test_legacy_main_email_env_names(monkeypatch):
    for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASS", "SMTP_FROM", "SMTP_TO"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("EMAIL_ADDRESS", "old@example.com")
    monkeypatch.setenv("EMAIL_APP_PASSWORD", "app-pw")
    monkeypatch.setenv("EMAIL_SMTP_SERVER", "smtp.gmail.com")
    monkeypatch.setenv("EMAIL_SMTP_PORT", "587")
    s = oe.email_settings()
    assert s["host"] == "smtp.gmail.com" and s["user"] == "old@example.com"
    assert s["password"] == "app-pw" and s["to"] == ["jiangyang5157@gmail.com"]
    assert oe.email_configured() is True


def test_send_order_email_via_smtp(monkeypatch):
    sent = []
    class FakeSMTP:
        def __init__(self, host, port, timeout=None): self.host, self.port = host, port
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, u, p): pass
        def send_message(self, msg): sent.append(msg)
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_TO", "a@example.com,b@example.com")
    monkeypatch.setenv("SMTP_FROM", "bot@example.com")
    monkeypatch.setattr(oe.smtplib, "SMTP", FakeSMTP)
    ok = oe.send_order_email(symbol="BTCUSDT", mode="live", view=_view())
    assert ok is True and len(sent) == 1
    assert sent[0]["Subject"].startswith("[LIVE]")
    assert sent[0]["To"] == "a@example.com, b@example.com"


def test_live_loop_notify_sends_for_actionable_live_and_paper_only(monkeypatch):
    from src.execution.live_loop import LiveLoop

    called = []
    monkeypatch.setattr(oe, "notify_order_intent", lambda **kw: called.append(kw) or True)

    def _fake_loop(mode, *, open_ref=None, blocked="", sizing_ok=True):
        lp = object.__new__(LiveLoop)
        lp.symbol = "BTCUSDT"
        lp.mode = mode
        lp.run_id = "r1"
        lp.last_mark_price = 100.5
        lp.runner = SimpleNamespace(
            status=lambda: {"open": open_ref, "blocked": blocked},
            sizing=lambda intent: SimpleNamespace(ok=sizing_ok),
        )
        return lp

    # Busy (open position), blocked, or sizing failed -> never emails (in live or paper)
    _fake_loop("live", open_ref="ex_1")._notify_order_intent(_view())
    _fake_loop("paper", open_ref="ex_1")._notify_order_intent(_view())
    _fake_loop("live", blocked="orphan_position")._notify_order_intent(_view())
    _fake_loop("paper", sizing_ok=False)._notify_order_intent(_view())
    assert called == []
    # Paper Live actionable ENTER -> emails once and deduplicates repeated cycles for same decision_ref
    paper_lp = _fake_loop("paper")
    paper_lp._notify_order_intent(_view())
    paper_lp._notify_order_intent(_view())
    assert len(called) == 1 and called[0]["mode"] == "paper" and called[0]["current_price"] == 100.5
    # Real Live actionable ENTER -> emails with mode="live"
    _fake_loop("live")._notify_order_intent(_view())
    assert len(called) == 2 and called[1]["mode"] == "live" and called[1]["current_price"] == 100.5


def test_render_order_email_rich_llm_context_and_one_shot_split():
    from src.execution.exit_policies import OneShotExitConfig

    intent = OrderIntent(
        "ETHUSDT", "LONG", "limit", 1571.5, 1562.0, 1595.0, 1.0,
        "llm_strategy_run:bd51710186f08619",
        release="llm_strategy_v1", strategy="gemini-flash-lite-latest",
        source_stage="llm_strategy_run", limit_price=1571.5, pending_timeout_min=1440,
    )
    view = DecisionView(
        "ETHUSDT", 1798281900000, "enter", "llm_strategy_run:bd51710186f08619",
        "llm_strategy_run", release="llm_strategy_v1", strategy="gemini-flash-lite-latest",
        intent=intent, reason_codes=("llm_limit_hard_guard_ok",),
        rationale="Bullish breakout <15m> aligned with 4h trend.",
    )
    run_record = {
        "schema": "llm_strategy_run/v1",
        "run_id": "bd51710186f08619",
        "decision_as_of_ms": 1798282800000,
        "model": {"id": "gemini-flash-lite-latest"},
        "decision": {"confidence": 0.65, "rationale": view.rationale},
        "hard_guard": {"allowed": True, "blocks": []},
        "light_gate": {
            "triggered": True,
            "reasons": ["near_prior_day_va", "fresh_macro_breakout"],
            "metrics": {"prior_day_va_anchor": "poc", "prior_day_va_dist_atr": 0.067},
        },
        "facts": {
            "rr_gross": 2.474,
            "rr_net": 1.78,
            "fee_r_estimate": 0.2481,
            "taker_fee_rate": 0.00075,
            "micro_atr_units": {"risk_distance": 1.566, "reward_distance": 3.873},
            "level_relations": [
                {"name": "nearest_support", "price": 1571.59, "distance_from_entry_pct": 0.01},
                {"name": "nearest_resistance", "price": 1577.04, "distance_from_entry_pct": 0.35},
            ],
        },
        "sizing": {
            "qty": 0.6363, "notional_usdt": 999.95, "estimated_max_loss_usdt": 7.54,
            "binding_constraint": "notional", "precision_qty": 4, "min_order_qty": 0.0001,
        },
        "input": {
            "observation": {
                "context": {"session": "europe", "weekday": "Saturday", "is_weekend": True},
                "regime": {"flags": {"micro_breakout_up": True, "micro_volume_surge": True, "macro_trend_range": True}},
            },
            "higher_timeframe": {"trend_alignment": "bullish", "window_position_0_to_1": 0.7124, "ema_21_slope_3bar_pct": 0.28},
            "forecast": {
                "targets": [{
                    "target_id": "range_24h", "available": True, "horizon_hours": 24,
                    "quantile_levels": [0.1, 0.5, 0.9], "quantiles": [4.28, 8.49, 15.02],
                }]
            },
        },
    }
    sizing = SimpleNamespace(
        ok=True, reason="", risk_base_usdt=1000.0, risk_base_source="cap",
        risk_pct_effective=1.0, risk_usdt=10.0, qty=0.6363,
        notional_usdt=999.95, notional_cap_usdt=1000.0,
    )
    os_cfg = OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0, min_notional_usdt=10.0)

    subj, body = oe.render_order_email(
        symbol="ETHUSDT", mode="live", view=view, sizing=sizing,
        current_price=1573.96, run_record=run_record, one_shot_cfg=os_cfg,
    )
    assert subj == "[LIVE] ORDER ENTER ETHUSDT LONG · LIMIT @ 1571.5 (2.47R)"
    assert "AUTO EXIT — ONE-SHOT v2" in body
    assert "close 70%" in body and "0.4454 ETH" in body
    assert "Prior-Day VA (POC · 0.07 ATR)" in body
    assert "TimesFM 24h range: q50 8.49%" in body
    assert "Net: 1.78R" in body

    html = oe.render_order_email_html(
        symbol="ETHUSDT", mode="live", view=view, sizing=sizing,
        current_price=1573.96, run_record=run_record, one_shot_cfg=os_cfg,
    )
    assert "Auto Exit · One-Shot v2" in html
    assert "15s Heartbeat" in html
    assert "Market-close <b>70%</b>" in html
    assert "1581" in html and "1572.925" in html
    assert "Conf 65%" in html
    assert "Prior-Day VA (POC · 0.07 ATR)" in html
    assert "1h Breakout" in html
    assert "TimesFM 24h Range" in html and "q50 8.49%" in html
    assert "Net 1.78R" in html
    assert "Bullish breakout &lt;15m&gt; aligned with 4h trend." in html
    assert "calc(" not in html
    assert "<script" not in html and "http://" not in html and "https://" not in html


def test_render_order_email_short_pure_be_fallback_and_2r_floor():
    from src.execution.exit_policies import OneShotExitConfig

    intent = OrderIntent(
        "SOLFDUSD", "SHORT", "market", 100.0, 102.0, 97.0, 1.0,
        "llm_strategy_run:short1",
        release="llm_strategy_v1", strategy="gemini-flash-lite-latest",
        source_stage="llm_strategy_run",
    )
    view = DecisionView(
        "SOLFDUSD", 1798281900000, "enter", "llm_strategy_run:short1",
        "llm_strategy_run", release="llm_strategy_v1", strategy="gemini-flash-lite-latest",
        intent=intent,
    )
    # Small notional ($12) -> 70/30 split falls below $10 min_notional_usdt -> pure BE fallback;
    # orig_tp = 1.5R < 2.0R floor -> runner TP boosted to 96.0 (2.0R).
    sizing = SimpleNamespace(
        ok=True, reason="", risk_base_usdt=100.0, risk_base_source="equity",
        risk_pct_effective=1.0, risk_usdt=1.0, qty=0.12,
        notional_usdt=12.0, notional_cap_usdt=100.0,
    )
    os_cfg = OneShotExitConfig(enabled=True, trigger_r=1.0, partial_frac=0.70, be_offset_r=0.15, min_runner_tp_r=2.0, min_notional_usdt=10.0)
    _, body = oe.render_order_email(
        symbol="SOLFDUSD", mode="paper", view=view, sizing=sizing,
        current_price=100.0, one_shot_cfg=os_cfg,
    )
    assert "pure BE fallback" in body
    assert "100 FDUSD" in body and "0.12 SOL" in body
    assert "99.7" in body and "96" in body

    html = oe.render_order_email_html(
        symbol="SOLFDUSD", mode="paper", view=view, sizing=sizing,
        current_price=100.0, one_shot_cfg=os_cfg,
    )
    assert "Pure Breakeven Fallback" in html
    assert "Intrabar Sim" in html
    assert "99.7" in html and "96" in html
    assert "FDUSD" in html and "SOL" in html


def test_render_order_email_dark_hud_btcfdusd_exec_pill_and_zero_maker_fee(monkeypatch):
    from src.pipeline import symbol_config
    monkeypatch.setattr(
        symbol_config,
        "load_symbol_config",
        lambda sym, strategy=None: {
            "execution_symbol": "BTCFDUSD",
            "maker_fee_rate": 0.0,
            "taker_fee_rate": 0.00075,
            "sl_slippage_buffer": 10.0,
        },
    )
    intent = OrderIntent(
        "BTCUSDT", "LONG", "limit", 88000.0, 87000.0, 90500.0, 1.0,
        "llm_strategy_run:btc_fdusd_1",
        release="llm_strategy_v1", strategy="gemini-flash-lite-latest",
        source_stage="llm_strategy_run", limit_price=88000.0, pending_timeout_min=1440,
    )
    view = DecisionView(
        "BTCUSDT", 1798281900000, "enter", "llm_strategy_run:btc_fdusd_1",
        "llm_strategy_run", release="llm_strategy_v1", strategy="gemini-flash-lite-latest",
        intent=intent,
    )
    sizing = SimpleNamespace(
        ok=True, reason="", risk_base_usdt=1000.0, risk_base_source="cap",
        risk_pct_effective=1.0, risk_usdt=10.0, qty=0.0113,
        notional_usdt=994.4, notional_cap_usdt=1000.0,
    )
    _, text = oe.render_order_email(symbol="BTCUSDT", mode="live", view=view, sizing=sizing, current_price=88100.0)
    html = oe.render_order_email_html(symbol="BTCUSDT", mode="live", view=view, sizing=sizing, current_price=88100.0)
    assert "exec: BTCFDUSD" in text
    assert 'name="color-scheme" content="dark"' in html
    assert "#060a12" in html and "#0b1220" in html
    assert "EXEC: BTCFDUSD · 0% MAKER" in html
    assert "0.075% RT · 0% maker" in html
    assert "INTENT" in html and "FILLED" in html and "+1R BE" in html and "CLOSED" in html
    assert "UTC" in html
    assert "calc(" not in html and "<script" not in html and "http://" not in html and "https://" not in html
