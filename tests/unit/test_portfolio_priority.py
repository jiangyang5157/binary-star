"""Step4 multi-strategy portfolio phase1: binding + priority arbitration + one-position state."""
from __future__ import annotations

import copy

import pytest
import yaml

from src.pipeline.strategy_decision import config as cc
from src.pipeline.strategy_decision import portfolio as pf


def _bars():
    return [
        {"open_time": 0, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 900000, "open": 100.0, "high": 105.0, "low": 99.0, "close": 104.0},
        {"open_time": 1800000, "open": 104.0, "high": 130.0, "low": 103.0, "close": 125.0},  # trade1 TP hit (120)
        {"open_time": 2700000, "open": 125.0, "high": 126.0, "low": 120.0, "close": 121.0},
        {"open_time": 3600000, "open": 121.0, "high": 130.0, "low": 120.0, "close": 125.0},
        {"open_time": 4500000, "open": 125.0, "high": 145.0, "low": 124.0, "close": 140.0},  # trade2 TP hit (140)
    ]


def _dec(entry, sl, tp, side="long"):
    return {"decision": {"action": "enter", "side": side,
                         "order_intent": {"entry": entry, "stop_loss": sl, "take_profit": tp,
                                          "order_type": "market"}},
            "branch": "ema_trend"}


def _cfg(priority, release):
    return {"strategy": "ema_trend", "release": release, "read_mode": "none",
            "exit_overlay": {"mode": "none"}, "priority": priority, "portfolio": {"max_positions": 1, "selection": "priority"}}


def _sim(monkeypatch):
    monkeypatch.setattr(pf, "load_klines", lambda *a, **k: _bars())
    monkeypatch.setattr(pf, "cost_model", lambda symbol: {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0})
    cfg = {"data": {"timeframes": {"micro": {"interval": "15m"}}}}
    a = _cfg(10, "rel_a"); b = _cfg(20, "rel_b")
    decisions = {
        "rel_a": [
            {"ts": 0, **_dec(100.0, 90.0, 120.0)},
            {"ts": 1800000, **_dec(104.0, 94.0, 124.0)},  # exit bar of trade1 → busy
        ],
        "rel_b": [
            {"ts": 0, **_dec(100.0, 90.0, 120.0)},         # loses priority at ts0
            {"ts": 1800000, **_dec(104.0, 94.0, 124.0)},  # busy
            {"ts": 2700000, **_dec(120.0, 110.0, 140.0)}, # after flat → selected
        ],
    }
    return pf.simulate_portfolio("XAUTUSDT", decisions, cfg, {"rel_a": a, "rel_b": b}), decisions


def test_priority_selects_high_priority_and_busy_suppresses_others(monkeypatch):
    sim, _ = _sim(monkeypatch)
    assert [t["owner_release"] for t in sim["trades"]] == ["rel_a", "rel_b"]
    assert [t["exit_reason"] for t in sim["trades"]] == ["tp", "tp"]
    a, b = sim["counts"]["rel_a"], sim["counts"]["rel_b"]
    assert (a["enter_signals"], a["selected"], a["suppressed_by_priority"], a["suppressed_busy"]) == (2, 1, 0, 1)
    assert (b["enter_signals"], b["selected"], b["suppressed_by_priority"], b["suppressed_busy"]) == (3, 1, 1, 1)
    # at ts0 priority 10 wins, rel_b suppressed by priority
    ev0 = [e for e in sim["selected_events"] if e["ts"] == 0][0]
    assert ev0["release"] == "rel_a" and ev0["suppressed_by_priority"] == ["rel_b"]
    assert any(e["ts"] == 1800000 and e["reason"] == "busy" for e in sim["suppressed_events"])

    # integrity: no overlap, fill next open, exit at tp, R recompute
    prev = None
    for t in sim["trades"]:
        assert t["fill_ts"] > t["ts"] and t["fill_ts"] == t["ts"] + 900000
        if prev is not None:
            assert t["fill_ts"] > prev["exit_ts"]
        assert t["exit_reason"] == "tp" and t["exit"] == t["tp"]
        assert abs(t["r"] - ((t["gross"] - t["fee"]) / t["risk_unit"])) < 1e-9
        prev = t


def test_priority_order_is_explicit_not_list_order(monkeypatch):
    # swap priorities: rel_b should win ts0 even though rel_a is listed first
    sim, _ = _sim(monkeypatch)
    # no direct swap; test pure order_candidates helper
    cands = [{"release": "a", "priority": 30}, {"release": "b", "priority": 10}, {"release": "c", "priority": 20}]
    assert [c["release"] for c in pf.order_candidates(cands)] == ["b", "c", "a"]
    with pytest.raises(ValueError):
        pf.order_candidates([{"release": "a", "priority": 1}, {"release": "b", "priority": 1}])


def test_single_strategy_portfolio_equals_existing_sim(monkeypatch):
    # single release portfolio must be behaviourally equivalent to _simulate_symbol on same decisions
    import scripts.eval_strategy_decision as ev
    monkeypatch.setattr(pf, "load_klines", lambda *a, **k: _bars())
    monkeypatch.setattr(ev, "load_klines", lambda *a, **k: _bars())
    monkeypatch.setattr(pf, "cost_model", lambda symbol: {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0})
    monkeypatch.setattr(ev, "cost_model", lambda symbol: {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0})
    cfg = {"data": {"timeframes": {"micro": {"interval": "15m"}}}}
    dec = _cfg(10, "rel_a")
    d = [{"ts": 0, **_dec(100.0, 90.0, 120.0)}]
    one = ev._simulate_symbol("XAUTUSDT", d, cfg, {"ema_trend": {"atr_stop": 2.0}})
    p = pf.simulate_portfolio("XAUTUSDT", {"rel_a": d}, cfg, {"rel_a": dec})
    assert len(one["trades"]) == len(p["trades"]) == 1
    assert one["trades"][0]["entry"] == p["trades"][0]["entry"]
    assert one["trades"][0]["exit"] == p["trades"][0]["exit"]
    assert abs(one["trades"][0]["r"] - p["trades"][0]["r"]) < 1e-9


def _release(name):
    return {"schema": 1, "release": name, "strategy": "ema_trend", "read_support": ["none"],
            "params": {"fast": 8, "slow": 21, "trend": 55, "cross_max_age": 1,
                       "require_macro_alignment": False, "require_trend_ema": True,
                       "min_adx": 0, "atr_stop": 2.0, "target_r": 2.0, "order_type": "market",
                       "allow_side": "short"}}


def test_multi_strategy_binding_loader(tmp_path, monkeypatch):
    sd = tmp_path / "strategies"; sd.mkdir()
    for n in ("rel_a", "rel_b"):
        (sd / f"{n}.yaml").write_text(yaml.safe_dump(_release(n)), encoding="utf-8")
    monkeypatch.setattr(cc, "STRATEGIES_DIR", str(sd))
    raw = {"schema": 2, "defaults": {"risk": {"risk_pct": 0.5, "min_sl_atr": 0.5, "min_rr": 1.2, "min_rr_net": 1.2},
                                      "read": {"min_confidence": 0.55, "require_alignment_not_conflicting": True}},
           "symbols": {"XAUTUSDT": {"portfolio": {"max_positions": 1, "selection": "priority"},
                                     "strategies": [
                                         {"strategy": "ema_trend", "release": "rel_a", "priority": 20, "read_mode": "none"},
                                         {"strategy": "ema_trend", "release": "rel_b", "priority": 10, "read_mode": "none"}]}}}
    cfg_path = tmp_path / "strategy_decision.yaml"; cfg_path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    p = cc.load_decision_portfolio("XAUTUSDT", path=str(cfg_path))
    assert [s["release"] for s in p["strategies"]] == ["rel_b", "rel_a"]
    assert [s["priority"] for s in p["strategies"]] == [10, 20]
    assert p["portfolio"] == {"max_positions": 1, "selection": "priority"}
    # legacy API returns highest priority only
    assert cc.load_decision_config("XAUTUSDT", path=str(cfg_path))["release"] == "rel_b"
    # duplicate priority must fail
    raw["symbols"]["XAUTUSDT"]["strategies"][0]["priority"] = 10
    cfg_path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError):
        cc.load_decision_portfolio("XAUTUSDT", path=str(cfg_path))
    # max_positions != 1 rejected
    raw["symbols"]["XAUTUSDT"]["strategies"][0]["priority"] = 20
    raw["symbols"]["XAUTUSDT"]["portfolio"]["max_positions"] = 2
    cfg_path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError):
        cc.load_decision_portfolio("XAUTUSDT", path=str(cfg_path))
