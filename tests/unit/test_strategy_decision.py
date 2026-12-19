"""Step4 strategy_decision v0：vp_regime（trend/range branch）、OrderIntent/risk gate、read filter/key/artifact。"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from src.pipeline.data import load_system_config
from src.pipeline.strategy_decision import builder as sb
from src.pipeline.strategy_decision.config import cost_model, load_decision_config, validate_decision_config
from src.pipeline.strategy_decision.vp_regime import _structure_trigger, evaluate_vp_regime
from src.store import artifacts

ROOT = Path(__file__).resolve().parents[2]
BASE_CFG = "research/step4/base/strategy_decision.vp_regime.yaml"
OBS = json.loads((ROOT / "tests/fixtures/step2/BTCUSDT_20261130T153000Z.observation.json").read_text(encoding="utf-8"))


def _base():
    return copy.deepcopy(OBS)


def _cfg(tmp_path):
    cfg = load_system_config()
    return {**cfg, "data": {**cfg["data"], "root": str(tmp_path)}}


def _trend_enter_obs():
    """sample: macro bearish trend, price near nearest resistance; make a short target far enough for net RR."""
    o = _base()
    o["levels"]["support"] = [{"center": 58400.0, "low": 58300.0, "high": 58500.0, "sources": ["test"], "types": ["support"], "role": "support"}]
    return o


def _range_enter_obs():
    o = _base()
    o["regime"]["flags"]["macro_trend_range"] = True
    o["regime"]["flags"]["macro_trending"] = False
    o["timeframes"]["macro"]["vp"].update({"val": 58750.0, "vah": 60000.0, "poc": 59400.0, "price_location": "in_va"})
    o["timeframes"]["micro"]["patterns"] = [{"name": "hammer", "side": "bull", "bars_ago": 0, "strength": 0.7}]
    return o


def _read_record(bias="bearish", confidence=0.62, alignment="bearish_aligned"):
    """最小合法 read（grounding 对当前 obs 通过；key_levels 取 obs 的 nearest_resistance 值）。"""
    nr = OBS["levels"]["nearest_resistance"]
    read = {"bias": bias, "horizon": "both", "confidence": confidence,
            "scenario": "trend pullback", "summary": "test read",
            "timeframe_alignment": alignment,
            "key_levels": [{"label": "nearest resistance", "price": float(nr["center"]), "role": "resistance",
                            "source": "levels.nearest_resistance.center"}],
            "risks": [], "evidence": [{"observation_path": "timeframes.macro.trend.alignment", "note": "macro alignment"}],
            "caveats": []}
    return {"key": "read-test-key", "schema": "observation_read/v1", "read": read}


def test_branch_selection_and_trend_hold_on_real_sample(tmp_path):
    cfg = load_decision_config(path=BASE_CFG); cost = cost_model("BTCUSDT")
    r = evaluate_vp_regime(OBS, cfg, cfg["risk"], cost, 120)
    assert r["branch"] == "trend" and r["decision"]["action"] == "hold"
    assert "risk_gate" in r["decision"]["reason_codes"]
    # 模糊/无 regime → hold none
    o = _base(); o["regime"]["flags"]["macro_trend_range"] = True; o["regime"]["flags"]["macro_trending"] = True
    r2 = evaluate_vp_regime(o, cfg, cfg["risk"], cost, 120)
    assert r2["branch"] == "none" and "regime_ambiguous" in r2["decision"]["reason_codes"]
    o2 = _base(); o2["regime"]["flags"]["macro_trend_range"] = False; o2["regime"]["flags"]["macro_trending"] = False
    r3 = evaluate_vp_regime(o2, cfg, cfg["risk"], cost, 120)
    assert r3["branch"] == "none" and "no_regime" in r3["decision"]["reason_codes"]


def test_trend_branch_enter_and_order_intent(tmp_path):
    cfg = load_decision_config(path=BASE_CFG); cost = cost_model("BTCUSDT")
    r = evaluate_vp_regime(_trend_enter_obs(), cfg, cfg["risk"], cost, 120)
    assert r["branch"] == "trend" and r["decision"]["action"] == "enter" and r["decision"]["side"] == "short"
    oi = r["decision"]["order_intent"]; checks = r["risk"]["checks"]
    assert oi["order_type"] == "limit" and oi["entry"] == pytest.approx(59050.4122)
    assert oi["stop_loss"] > oi["entry"] > oi["take_profit"]
    assert oi["reward_risk"] >= cfg["risk"]["min_rr"] and oi["reward_risk_net"] >= cfg["risk"]["min_rr_net"]
    assert all(checks[k] is True for k in ("rr", "rr_net", "sl_atr", "entry_distance", "cost"))
    assert oi["risk_pct"] == cfg["risk"]["risk_pct"] and oi["pending_timeout_min"] == 120


def test_range_branch_enter(tmp_path):
    cfg = load_decision_config(path=BASE_CFG); cost = cost_model("BTCUSDT")
    r = evaluate_vp_regime(_range_enter_obs(), cfg, cfg["risk"], cost, 120)
    assert r["branch"] == "range" and r["decision"]["action"] == "enter" and r["decision"]["side"] == "long"
    oi = r["decision"]["order_intent"]
    assert oi["order_type"] == "limit" and oi["entry"] == pytest.approx(58750.0)
    assert oi["take_profit"] == pytest.approx(59400.0) and oi["stop_loss"] < oi["entry"] < oi["take_profit"]
    assert r["risk"]["checks"]["rr_net"] is True and r["risk"]["checks"]["read_gate"] is None
    # patterns 空但最近 bar 触边+收盘不反向（Observation-only rejection）→ 仍可 enter
    o = _range_enter_obs(); o["timeframes"]["micro"]["patterns"] = []
    r2 = evaluate_vp_regime(o, cfg, cfg["risk"], cost, 120)
    assert r2["branch"] == "range" and r2["decision"]["action"] == "enter"
    assert any(e["observation_path"] == "timeframes.micro.price" for e in r2["decision"]["evidence"])
    # 触边但收盘反向（close < open）→ hold no_trigger
    o2 = _range_enter_obs(); o2["timeframes"]["micro"]["patterns"] = []
    pc = o2["timeframes"]["micro"]["price"]; pc["open"] = float(pc["close"]) + 10.0
    r3 = evaluate_vp_regime(o2, cfg, cfg["risk"], cost, 120)
    assert r3["branch"] == "range" and r3["decision"]["action"] == "hold" and "no_trigger" in r3["decision"]["reason_codes"]


def test_read_mode_required_filter_and_fail_closed(tmp_path):
    cfg = load_decision_config(path=BASE_CFG); cost = cost_model("BTCUSDT"); obs = _trend_enter_obs()
    rr = _read_record(bias="bearish", confidence=0.62, alignment="bearish_aligned")
    ok = sb.decide(obs, cfg, cost, 120, read_record=rr, read_mode="required")
    assert ok["decision"]["action"] == "enter" and ok["read_used"] is True
    assert ok["observation_read_key"] == "read-test-key" and ok["risk"]["checks"]["read_gate"] is True
    # wrong bias → hold read_gate (not degraded)
    bad = sb.decide(obs, cfg, cost, 120, read_record=_read_record(bias="bullish"), read_mode="required")
    assert bad["decision"]["action"] == "hold" and "read_gate" in bad["decision"]["reason_codes"]
    assert bad["decision"]["degraded"] is False and bad["risk"]["checks"]["read_gate"] is False
    # low confidence → read_gate
    low = sb.decide(obs, cfg, cost, 120, read_record=_read_record(confidence=0.5), read_mode="required")
    assert low["decision"]["action"] == "hold" and low["risk"]["checks"]["read_gate"] is False
    # conflicting alignment → read_gate
    cf = sb.decide(obs, cfg, cost, 120, read_record=_read_record(alignment="conflicting"), read_mode="required")
    assert cf["decision"]["action"] == "hold" and "read_gate" in cf["decision"]["reason_codes"]
    # read missing → fail-closed degraded hold
    miss = sb.decide(obs, cfg, cost, 120, read_record=None, read_mode="required")
    assert miss["decision"]["action"] == "hold" and miss["decision"]["degraded"] is True
    assert miss["decision"]["degraded_reason"] == "observation_read_unavailable"
    assert miss["read_used"] is False and miss["observation_read_key"] is None
    # none mode ignores read / no read key
    none = sb.decide(obs, cfg, cost, 120, read_record=rr, read_mode="none")
    assert none["decision"]["action"] == "enter" and none["read_used"] is False and none["observation_read_key"] is None


def test_artifact_key_branch_and_reuse(tmp_path):
    cfg = _cfg(tmp_path); dec = load_decision_config(path=BASE_CFG); obs = _trend_enter_obs()
    p = sb.build_decision_artifact("BTCUSDT", 1796052600000, obs, cfg, dec, read_mode="none", write=True)
    assert p["schema"] == "strategy_decision/v1" and p["stage"] == "strategy_decision"
    assert p["branch"] == "trend" and p["decision"]["action"] == "enter" and p["read_mode"] == "none"
    assert p["read_used"] is False and p["observation_read_key"] is None
    path = artifacts.artifact_path("strategy_decision", "BTCUSDT", 1796052600000, p["key"], cfg)
    assert path.is_file() and path.parent.name == "strategy_decision"
    loaded = artifacts.load_artifact("strategy_decision", "BTCUSDT", 1796052600000, p["key"], cfg)
    assert loaded["key"] == p["key"] and loaded["decision"]["order_intent"]["entry"] == p["decision"]["order_intent"]["entry"]
    # read mode / read key → 不同 decision key
    pr = sb.build_decision_artifact("BTCUSDT", 1796052600000, obs, cfg, dec, read_record=_read_record(),
                                    read_mode="required", write=False)
    assert pr["key"] != p["key"] and pr["read_used"] is True and pr["read_mode"] == "required"
    assert pr["observation_read_key"] == "read-test-key"
    # strategy identity 稳定；改 branch 参数 → hash 变
    assert sb.strategy_identity(dec)["strategy_hash"]
    d2 = copy.deepcopy(dec); d2["branches"]["trend"]["trigger_max_age"] = 10
    assert sb.strategy_identity(d2)["strategy_hash"] != sb.strategy_identity(dec)["strategy_hash"]


def test_config_validation(tmp_path):
    c = load_decision_config(path=BASE_CFG)
    for field, val in (("strategy", "x"), ("read_mode", "optional"), ("risk", {"risk_pct": 0})):
        bad = copy.deepcopy(c); bad[field] = val
        with pytest.raises(ValueError):
            validate_decision_config(bad)


def test_trigger_switches_for_research_variants():
    micro = {"trend": {"market_structure": {"events": [{"type": "bos", "side": "bull", "age_bars": 1}],
                                             "last_bos": {"type": "bos", "side": "bull", "age_bars": 1}}}}
    assert _structure_trigger(micro, "bull", 4)
    assert _structure_trigger(micro, "bull", 4, allow_bos=False) is None
    assert _structure_trigger(micro, "bull", 4, allow_bos=False, allow_choch=False) is None
    micro["trend"]["market_structure"]["events"] = [{"type": "choch", "side": "bull", "age_bars": 2}]
    micro["trend"]["market_structure"]["last_bos"] = {}
    assert _structure_trigger(micro, "bull", 4, allow_bos=False)
    assert _structure_trigger(micro, "bull", 4, allow_bos=False, allow_choch=False) is None


def test_ema_trend_baseline_enter_long_and_short_symmetry():
    from src.pipeline.strategy_decision.ema_trend import evaluate_ema_trend
    dec = load_decision_config(path=BASE_CFG); cost = cost_model("BTCUSDT")
    o = copy.deepcopy(OBS)
    o["timeframes"]["micro"]["price"]["close"] = 59600.0
    o["timeframes"]["micro"]["trend"]["alignment"] = "bullish_stack"
    o["timeframes"]["macro"]["trend"]["alignment"] = "bullish_stack"
    o["timeframes"]["micro"]["trend"]["crosses"]["8x21"] = {"state": "bull", "bars_ago": 1, "last_cross_ts": 1796052000000}
    p = copy.deepcopy(dec); p["strategy"] = "ema_trend"
    p["ema_trend"] = {"fast": 8, "slow": 21, "trend": 55, "cross_max_age": 4,
                      "require_macro_alignment": True, "require_trend_ema": True,
                      "min_adx": 0, "atr_stop": 1.5, "target_r": 2.0, "order_type": "market"}
    p = validate_decision_config(p)
    r = evaluate_ema_trend(o, p, p["risk"], cost, 0)
    assert r["branch"] == "ema_trend" and r["decision"]["action"] == "enter" and r["decision"]["side"] == "long"
    oi = r["decision"]["order_intent"]
    assert oi["order_type"] == "market" and oi["reward_risk"] == 2.0 and oi["take_profit"] > oi["entry"] > oi["stop_loss"]
    assert r["risk"]["checks"]["rr_net"] is True
    # old cross → hold
    o["timeframes"]["micro"]["trend"]["crosses"]["8x21"]["bars_ago"] = 10
    r2 = evaluate_ema_trend(o, p, p["risk"], cost, 0)
    assert r2["decision"]["action"] == "hold" and "no_cross" in r2["decision"]["reason_codes"]


def test_symbol_binding_and_read_support_contract():
    dc = load_decision_config("BTCUSDT")
    assert dc["strategy"] == "ema_adx_band" and dc["release"] == "ema_adx_band_btc_v1"
    assert dc["read_mode"] == "none" and dc["read_support"] == ["none"]
    assert dc["exit_overlay"] == {"mode": "none"}   # trailing default none; BTC has no override
    assert dc["ema_adx_band"]["min_adx"] == 28 and dc["ema_adx_band"]["max_adx"] == 30
    assert dc["symbol"] == "BTCUSDT"
    xc = load_decision_config("XAUTUSDT")
    assert xc["strategy"] == "ema_trend" and xc["release"] == "ema_macro_trend_xaut_v1"
    assert xc["read_mode"] == "none" and xc["read_support"] == ["none"]
    assert xc["exit_overlay"] == {"mode": "none"}
    p = xc["ema_trend"]
    assert p["signal_timeframe"] == "macro" and p["allow_side"] == "short" and p["max_adx"] == 28
    assert p["exclude_vol_states"] == ["extreme"] and p["exclude_squeeze"] is True
    with pytest.raises(ValueError):
        load_decision_config("ETHUSDT")           # unknown/unbound symbol → fail-closed
    bad = copy.deepcopy(dc); bad["read_mode"] = "required"
    with pytest.raises(ValueError):
        validate_decision_config(bad)             # release read_support=[none]
    # ema_adx_band uses same evaluator; builder dispatch must work
    cost = cost_model("BTCUSDT")
    r = sb.decide(_base(), dc, cost, 120, read_mode="none")
    assert r["read_mode"] == "none" and r["decision"]["action"] in ("hold", "enter")
