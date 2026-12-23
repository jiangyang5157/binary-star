"""Step4 strategy_decision v0：vp_regime（trend/range branch）、OrderIntent/risk gate、read filter/key/artifact。"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml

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
    p["order_types"] = ["market"]; p["default_order_type"] = "market"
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
    assert dc["strategy"] == "btc_pdva" and dc["release"] == "btc_pdva_r1"
    assert dc["read_mode"] == "none" and dc["read_support"] == ["none"]
    assert dc["exit_overlay"] == {"mode": "none"}
    assert dc["btc_pdva"]["trend_mode"] == "ma2_px55" and dc["btc_pdva"]["session"] == "ny_overlap"
    assert dc["btc_pdva"]["atr_stop"] == 3.5 and dc["btc_pdva"]["target_r"] == 3.0 and dc["btc_pdva"]["min_atr_percentile"] == 30
    assert dc["order_types"] == ["market"] and dc["default_order_type"] == "market"
    assert dc["symbol"] == "BTCUSDT"
    xc = load_decision_config("XAUTUSDT")
    assert xc["strategy"] == "xaut_pdva_short" and xc["release"] == "xaut_pdva_short_r1"
    assert xc["read_mode"] == "none" and xc["read_support"] == ["none"]
    assert xc["exit_overlay"] == {"mode": "none"}
    assert xc["order_types"] == ["market"] and xc["default_order_type"] == "market"
    p = xc["xaut_pdva_short"]
    assert p["stop_atr"] == 3.5 and p["target_r"] == 3.0 and p["min_atr_percentile"] == 60
    from src.pipeline.strategy_decision.config import load_decision_portfolio
    xport = load_decision_portfolio("XAUTUSDT")
    xp = xport["strategies"]
    # Step13 live reset: XAUT PDVA short only (new); old ny + old cap archived.
    assert xport["portfolio"].get("live_enabled") is True
    assert [x["strategy"] for x in xp] == ["xaut_pdva_short"]
    assert [x["priority"] for x in xp] == [10]
    assert xp[0]["order_types"] == ["market"]
    with pytest.raises(ValueError):
        load_decision_config("SOLUSDT")           # unknown/unbound symbol → fail-closed
    bad = copy.deepcopy(dc); bad["read_mode"] = "required"
    with pytest.raises(ValueError):
        validate_decision_config(bad)             # release read_support=[none]
    # ema_adx_band uses same evaluator; builder dispatch must work
    cost = cost_model("BTCUSDT")
    r = sb.decide(_base(), dc, cost, 120, read_mode="none")
    assert r["read_mode"] == "none" and r["decision"]["action"] in ("hold", "enter")


def test_macro_pullback_long_short_and_filters():
    from src.pipeline.strategy_decision.macro_pullback import evaluate_macro_pullback
    dec = load_decision_config(path="research/step4/base/strategy_decision.macro_pullback_btc_v1.yaml")
    cost = cost_model("BTCUSDT")
    o = copy.deepcopy(OBS)
    m = o["timeframes"]["micro"]
    m["price"]["close"] = 59600.0
    m["trend"]["ema"]["21"]["value"] = 59700.0
    m["trend"]["ema"]["55"]["value"] = 59000.0
    m["trend"]["ema"]["200"]["value"] = 58000.0
    m["momentum"]["rsi"]["14"]["value"] = 35.0
    m["volatility"]["atr"]["value"] = 100.0
    o["timeframes"]["macro"]["trend"]["alignment"] = "bullish_stack"
    r = evaluate_macro_pullback(o, dec, dec["risk"], cost, 0)
    assert r["branch"] == "macro_pullback" and r["decision"]["action"] == "enter" and r["decision"]["side"] == "long"
    oi = r["decision"]["order_intent"]
    assert oi["order_type"] == "market" and oi["entry"] == 59600.0
    assert oi["stop_loss"] == pytest.approx(59300.0) and oi["take_profit"] == pytest.approx(60800.0)
    assert oi["reward_risk"] == 4.0 and r["risk"]["checks"]["rr_net"] is True
    # short mirror: macro bear, price below EMA200/55, RSI>60, pullback up to EMA21
    o2 = copy.deepcopy(o); m2 = o2["timeframes"]["micro"]
    m2["price"]["close"] = 58400.0; m2["trend"]["ema"]["21"]["value"] = 58300.0
    m2["trend"]["ema"]["55"]["value"] = 59000.0; m2["trend"]["ema"]["200"]["value"] = 60000.0
    m2["momentum"]["rsi"]["14"]["value"] = 65.0
    o2["timeframes"]["macro"]["trend"]["alignment"] = "bearish_stack"
    r2 = evaluate_macro_pullback(o2, dec, dec["risk"], cost, 0)
    assert r2["decision"]["action"] == "enter" and r2["decision"]["side"] == "short"
    assert r2["decision"]["order_intent"]["stop_loss"] > 58400.0 > r2["decision"]["order_intent"]["take_profit"]
    # mixed macro / no pullback / wrong side -> hold
    o3 = copy.deepcopy(o); o3["timeframes"]["macro"]["trend"]["alignment"] = "mixed"
    assert evaluate_macro_pullback(o3, dec, dec["risk"], cost, 0)["decision"]["action"] == "hold"
    assert "macro_filter" in evaluate_macro_pullback(o3, dec, dec["risk"], cost, 0)["decision"]["reason_codes"]
    o4 = copy.deepcopy(o); o4["timeframes"]["micro"]["momentum"]["rsi"]["14"]["value"] = 55.0
    r4 = evaluate_macro_pullback(o4, dec, dec["risk"], cost, 0)
    assert r4["decision"]["action"] == "hold" and "no_pullback" in r4["decision"]["reason_codes"]
    o5 = copy.deepcopy(o); o5["timeframes"]["micro"]["price"]["close"] = 59800.0
    assert evaluate_macro_pullback(o5, dec, dec["risk"], cost, 0)["decision"]["action"] == "hold"


def test_live_bindings_are_only_btc_and_xaut():
    raw = yaml.safe_load((ROOT / "config/strategy_decision.yaml").read_text(encoding="utf-8"))
    assert set(raw["symbols"]) == {"BTCUSDT", "XAUTUSDT"}


def test_eth_fund_short_is_unbound_but_archived_evaluator_still_works():
    from src.pipeline.strategy_decision.config import load_decision_portfolio
    from src.pipeline.strategy_decision.eth_fund_short import evaluate_eth_fund_short
    with pytest.raises(ValueError, match="no strategy binding"):
        load_decision_portfolio("ETHUSDT")

    release = yaml.safe_load(
        (ROOT / "config/strategies/eth_fund_short_r1.yaml").read_text(encoding="utf-8")
    )
    cfg = validate_decision_config({
        "schema": 1,
        "strategy": "eth_fund_short",
        "read_mode": "none",
        "read_support": release["read_support"],
        "risk": release["risk"],
        "exit_overlay": {"mode": "none"},
        "order_types": release["order_types"],
        "default_order_type": release["default_order_type"],
        "eth_fund_short": release["params"],
    })
    cost = cost_model("ETHUSDT")
    o = copy.deepcopy(OBS)
    ma = o["timeframes"]["macro"]
    ma["price"]["close"] = 3000.0
    ma["trend"]["ema"] = {"21": {"value": 2990.0}, "55": {"value": 3010.0}}
    m = o["timeframes"]["micro"]
    m["price"]["close"] = 3000.0
    m["volatility"]["atr"]["percentile"] = 70.0
    m["volatility"]["atr"]["value"] = 10.0
    fr = o.setdefault("positioning", {}).setdefault("funding_rate", {})
    fr.update({"available": True, "last": 0.0001, "percentile_90e": 90.0})
    r = evaluate_eth_fund_short(o, cfg, cfg["risk"], cost, 0)
    assert r["branch"] == "eth_fund_short" and r["decision"]["action"] == "enter"
    assert r["decision"]["side"] == "short"
    oi = r["decision"]["order_intent"]
    assert oi["order_type"] == "market" and oi["entry"] == 3000.0
    assert oi["stop_loss"] == pytest.approx(3040.0) and oi["take_profit"] == pytest.approx(2840.0)
    assert oi["reward_risk"] == 4.0 and oi["pending_timeout_min"] == 0
    # funding percentile must be >82, ATR pct >=15, trend must be bearish 21/55+px55
    o2 = copy.deepcopy(o); o2["positioning"]["funding_rate"]["percentile_90e"] = 82.0
    assert evaluate_eth_fund_short(o2, cfg, cfg["risk"], cost, 0)["decision"]["action"] == "hold"
    o3 = copy.deepcopy(o); o3["timeframes"]["micro"]["volatility"]["atr"]["percentile"] = 14.0
    assert evaluate_eth_fund_short(o3, cfg, cfg["risk"], cost, 0)["decision"]["action"] == "hold"
    o4 = copy.deepcopy(o); o4["timeframes"]["macro"]["trend"]["ema"]["21"]["value"] = 3020.0
    assert evaluate_eth_fund_short(o4, cfg, cfg["risk"], cost, 0)["decision"]["action"] == "hold"
