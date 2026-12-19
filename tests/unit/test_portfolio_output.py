"""Step4 无状态多策略输出：candidates/selected/suppressed_by_priority；无 busy/owner；artifact key。"""
from __future__ import annotations

import copy

import pytest

from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.pipeline.strategy_decision import portfolio_output as po
from src.pipeline.strategy_decision.config import load_decision_config
from src.stages import strategy_decision as stg


def _cfg(priority, release, strategy="ema_trend"):
    s = copy.deepcopy(load_decision_config("XAUTUSDT" if strategy == "ema_trend" else "BTCUSDT"))
    s["priority"] = priority; s["release"] = release
    s["strategy"] = strategy
    s["read_mode"] = "none"
    return s


def _decision(action, side="short"):
    return {"branch": "ema_trend", "read_mode": "none", "read_used": False,
            "observation_read_key": None,
            "decision": {"action": action, "side": side if action == "enter" else "none",
                         "order_intent": ({"entry": 100.0, "stop_loss": 110.0, "take_profit": 80.0,
                                           "order_type": "market"} if action == "enter" else None)},
            "risk": {"checks": {}}}


def test_select_candidates_priority_and_hold():
    cands = [
        {"release": "rel_b", "priority": 20, "decision": {"action": "enter", "side": "short"}, "branch": "b"},
        {"release": "rel_a", "priority": 10, "decision": {"action": "enter", "side": "short"}, "branch": "a"},
        {"release": "rel_c", "priority": 30, "decision": {"action": "hold", "side": "none"}, "branch": "c"},
    ]
    ordered, selected, suppressed = po.select_portfolio_candidates(cands)
    assert [c["release"] for c in ordered] == ["rel_a", "rel_b", "rel_c"]
    assert selected["release"] == "rel_a"
    assert suppressed == ["rel_b"]  # HOLD not suppressed
    _, none, _ = po.select_portfolio_candidates([{"release": "h", "priority": 1, "decision": {"action": "hold"}}])
    assert none is None
    with pytest.raises(ValueError):
        po.select_portfolio_candidates([{"release": "a", "priority": 1}, {"release": "b", "priority": 1}])


def test_stateless_artifact_has_candidates_selected_and_no_state(monkeypatch):
    cfg = load_system_config()
    a = _cfg(20, "rel_a"); b = _cfg(10, "rel_b"); c = _cfg(30, "rel_c")
    calls = []

    def fake_decide(obs, dec_cfg, cost, pending, **kw):
        calls.append(dec_cfg["release"])
        return _decision("enter" if dec_cfg["release"] != "rel_c" else "hold")
    monkeypatch.setattr(po, "decide", fake_decide)
    obs = {"key": "obs-test", "ts": 123}
    p = po.build_portfolio_decision_artifact("XAUTUSDT", 123, obs, cfg, [b, a, c],
                                             {"max_positions": 1, "selection": "priority"},
                                             cost={"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0},
                                             pending_timeout_min=120, write=False)
    assert calls == ["rel_b", "rel_a", "rel_c"]  # evaluated in priority order
    assert [x["release"] for x in p["candidates"]] == ["rel_b", "rel_a", "rel_c"]
    assert p["selected"]["release"] == "rel_b" and p["selected"]["priority"] == 10
    assert p["suppressed_by_priority"] == ["rel_a"]
    # stateless output: no busy/owner/positions state fields
    assert p["stateless"] is True
    assert not any(k in p for k in ("busy", "owner", "owner_release", "positions", "suppressed_busy"))
    for c in p["candidates"]:
        assert "decision_key" in c and "strategy_hash" in c and "decision" in c
    # key/binding hash depends on priority/release set, not state
    a2 = copy.deepcopy(a); a2["priority"] = 10
    b2 = copy.deepcopy(b); b2["priority"] = 20
    p2 = po.build_portfolio_decision_artifact("XAUTUSDT", 123, obs, cfg, [a2, b2, c],
                                              {"max_positions": 1, "selection": "priority"},
                                              cost={"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0},
                                              pending_timeout_min=120, write=False)
    assert p["key"] != p2["key"]
    assert p2["selected"]["release"] == "rel_a"


def test_stage_multi_binding_writes_portfolio_decision_not_single(monkeypatch, tmp_path):
    cfg = load_system_config(); cfg["data"]["root"] = str(tmp_path)
    a = _cfg(20, "rel_a"); b = _cfg(10, "rel_b")
    portfolio = {"strategies": [a, b], "portfolio": {"max_positions": 1, "selection": "priority"}}
    monkeypatch.setattr(stg, "load_decision_portfolio", lambda symbol: portfolio)
    obs = {"key": "obs-test", "ts": 123}
    monkeypatch.setattr(stg, "_obs_for", lambda *a, **k: obs)
    monkeypatch.setattr(po, "decide", lambda *a, **k: _decision("enter" if k.get("dec_cfg", a[1] if len(a) > 1 else {})["release"] == "rel_b" else "hold"))
    rec = stg.build_decision("XAUTUSDT", 123, cfg=cfg, write=True)
    assert rec is not None and rec["stage"] == "portfolio_decision"
    assert rec["selected"]["release"] == "rel_b" and rec["suppressed_by_priority"] == []
    assert rec["stateless"] is True and "busy" not in rec and "owner" not in rec
    path = stg.artifacts.artifact_path("portfolio_decision", "XAUTUSDT", 123, rec["key"], cfg)
    assert path.is_file()
    assert not list((tmp_path / "XAUTUSDT" / "strategy_decision").glob("*.json")) if (tmp_path / "XAUTUSDT" / "strategy_decision").exists() else True
    st = stg.run("XAUTUSDT", [123], cfg=cfg, write=True)
    assert st["mode"] == "portfolio" and st["strategies"] == ["rel_b", "rel_a"]
