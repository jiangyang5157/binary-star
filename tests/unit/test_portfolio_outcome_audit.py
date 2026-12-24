"""Step4 post-trade outcome audit: selected decision → future raw → resolved tp/sl outcome."""
from __future__ import annotations

import pytest

from src.pipeline.data import load_system_config
from src.pipeline.strategy_decision import outcome_audit as oa
from src.stages import portfolio_outcome_audit as stg
from src.store import artifacts


def _bars():
    return [
        {"open_time": 0, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 900000, "open": 100.0, "high": 105.0, "low": 99.0, "close": 104.0},
        {"open_time": 1800000, "open": 104.0, "high": 130.0, "low": 103.0, "close": 125.0},  # TP 120
    ]


def _cost():
    return {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0}


def _pdec(selected=True, side="long", sl=90.0, tp=120.0):
    return {"key": "pkey1", "stage": "portfolio_decision", "symbol": "XAUTUSDT", "ts": 0,
            "selected": ({"release": "rel_b", "strategy": "ema_trend", "priority": 10,
                          "branch": "ema_trend", "side": side, "decision_key": "ckey",
                          "read_mode": "none", "read_used": False,
                          "order_intent": {"entry": 100.0, "stop_loss": sl, "take_profit": tp,
                                           "order_type": "market"}} if selected else None)}


def _sdec(side="long", sl=90.0, tp=120.0):
    return {"key": "skey1", "stage": "strategy_decision", "symbol": "XAUTUSDT", "ts": 0,
            "strategy_id": "ema_trend", "release": "rel_x", "branch": "ema_trend", "read_mode": "none",
            "decision": {"action": "enter", "side": side,
                         "order_intent": {"entry": 100.0, "stop_loss": sl, "take_profit": tp,
                                          "order_type": "market"}}}


def test_selected_from_both_sources():
    sel = oa.selected_from_payload(_pdec())
    assert sel["src"] if False else sel["source_stage"] == "portfolio_decision"
    assert sel["release"] == "rel_b" and sel["side"] == "long"
    assert oa.selected_from_payload(_pdec(selected=False)) is None
    s2 = oa.selected_from_payload(_sdec())
    assert s2["source_stage"] == "strategy_decision" and s2["release"] == "rel_x"
    assert oa.selected_from_payload({**_sdec(), "decision": {"action": "hold"}}) is None


def test_simulate_resolved_tp_matches_strategy_decision_semantics():
    sel = oa.selected_from_payload(_pdec())
    sim = oa.simulate_selected("XAUTUSDT", 0, sel, _bars(), _cost())
    assert sim["status"] == "resolved"
    o = sim["outcome"]
    assert o["entry"] == 100.0 and o["exit"] == 120.0 and o["exit_reason"] == "tp"
    assert o["fill_ts"] == 900000 and o["exit_ts"] == 1800000
    assert abs(o["risk_unit"] - 11.0) < 1e-9
    assert abs(o["fee"] - 0.2) < 1e-9
    assert abs(o["pnl_r"] - ((20.0 - 0.2) / 11.0)) < 1e-9
    assert o["gap_stop"] is False


def test_simulate_gap_stop_uses_open_minus_slip():
    bars = [
        {"open_time": 0, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 900000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 1800000, "open": 85.0, "high": 86.0, "low": 84.0, "close": 85.0},  # gap below SL 90
    ]
    sel = oa.selected_from_payload(_pdec(sl=90.0, tp=130.0))
    sim = oa.simulate_selected("XAUTUSDT", 0, sel, bars, _cost())
    o = sim["outcome"]
    assert sim["status"] == "resolved" and o["exit_reason"] == "sl" and o["gap_stop"] is True
    assert o["exit"] == 84.0  # open 85 - slip 1
    assert o["pnl_r"] < -1.0


def test_pending_and_open_statuses():
    sel = oa.selected_from_payload(_pdec())
    assert oa.simulate_selected("XAUTUSDT", 0, sel, _bars()[:1], _cost())["status"] == "pending"
    bars = [
        {"open_time": 0, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 900000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
    ]
    assert oa.simulate_selected("XAUTUSDT", 0, sel, bars, _cost())["status"] == "open"


def test_macro_relative_timeout_exit():
    bars = [
        {"open_time": 0, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 900000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 1800000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 2700000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 3600000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 4500000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
    ]
    sel = oa.selected_from_payload(_pdec(sl=90.0, tp=130.0))
    sim = oa.simulate_selected("XAUTUSDT", 0, sel, bars, _cost(), timeout_macro_bars=1, macro_minutes=60)
    assert sim["status"] == "resolved"
    o = sim["outcome"]
    assert o["exit_reason"] == "timeout" and o["exit_ts"] == 4500000 and o["deadline_ms"] == 3600000
    assert o["exit"] == 100.0 and o["gap_stop"] is False
    # no timeout configured → still open (not resolved)
    sim2 = oa.simulate_selected("XAUTUSDT", 0, sel, bars, _cost())
    assert sim2["status"] == "open"


def test_stage_writes_resolved_audit_with_basis_and_counterfactual(monkeypatch, tmp_path):
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    root = tmp_path / "XAUTUSDT" / "portfolio_decision"
    artifacts.write_artifact("portfolio_decision", "XAUTUSDT", 0, "pkey1", _pdec(), cfg)
    monkeypatch.setattr(stg, "load_klines", lambda *a, **k: _bars())
    st = stg.audit_symbol("XAUTUSDT", cfg, source="auto")
    assert st["source_stage"] == "portfolio_decision" and st["resolved"] == 1 and st["written"] == 1
    recs = artifacts.list_artifacts("portfolio_outcome_audit", "XAUTUSDT", cfg)
    assert len(recs) == 1
    r = recs[0]
    assert r["stage"] == "portfolio_outcome_audit" and r["schema"] == "portfolio_outcome_audit/v1"
    assert r["basis"] == "selected_decision" and r["counterfactual"] is True and r["execution_ref"] is None
    assert r["source_key"] == "pkey1" and r["outcome"]["exit_reason"] == "tp"
    assert r["outcome"]["pnl_r"] > 0
    # idempotent (same source key → same audit key → reused)
    st2 = stg.audit_symbol("XAUTUSDT", cfg, source="auto")
    assert st2["resolved"] == 1 and st2["reused"] == 1 and st2["written"] == 0
    # hold selected → no audit artifact
    hold = _pdec(selected=False); hold["ts"] = 900000
    artifacts.write_artifact("portfolio_decision", "XAUTUSDT", 900000, "pkey_hold", hold, cfg)
    monkeypatch.setattr(stg, "load_klines", lambda *a, **k: _bars() + [{"open_time": 2700000, "open": 125.0, "high": 126.0, "low": 124.0, "close": 125.0}])
    st3 = stg.audit_symbol("XAUTUSDT", cfg, source="auto")
    assert st3["hold"] >= 1


def test_stage_single_strategy_source(monkeypatch, tmp_path):
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    artifacts.write_artifact("strategy_decision", "XAUTUSDT", 0, "skey1", _sdec(), cfg)
    monkeypatch.setattr(stg, "load_klines", lambda *a, **k: _bars())
    st = stg.audit_symbol("XAUTUSDT", cfg, source="single")
    assert st["source_stage"] == "strategy_decision" and st["resolved"] == 1
    recs = artifacts.list_artifacts("portfolio_outcome_audit", "XAUTUSDT", cfg)
    assert len(recs) == 1 and recs[0]["source_stage"] == "strategy_decision"
    assert recs[0]["selected"]["strategy"] == "ema_trend"


def test_stage_auto_source_prefers_newer_strategy_over_stale_portfolio(monkeypatch, tmp_path):
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    artifacts.write_artifact("portfolio_decision", "XAUTUSDT", 0, "pkey_old", _pdec(), cfg)
    newer = _sdec(); newer["ts"] = 900000; newer["key"] = "skey_new"
    artifacts.write_artifact("strategy_decision", "XAUTUSDT", 900000, "skey_new", newer, cfg)
    bars = _bars() + [{"open_time": 2700000, "open": 125.0, "high": 130.0, "low": 124.0, "close": 128.0}]
    monkeypatch.setattr(stg, "load_klines", lambda *a, **k: bars)
    st = stg.audit_symbol("XAUTUSDT", cfg, source="auto")
    assert st["source_stage"] == "strategy_decision" and st["resolved"] == 1
