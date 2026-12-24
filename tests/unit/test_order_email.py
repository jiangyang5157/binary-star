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
