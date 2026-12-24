"""Tests for the read-only LLM single-run strategy layer."""
from __future__ import annotations

import copy
import json
import math

import pytest

from src.pipeline.llm_strategy import runner
from src.pipeline.llm_strategy.input import build_llm_strategy_input, canonical_json, input_hash, sha256_text
from src.pipeline.llm_strategy.validation import (
    _level_anchors, compute_facts, size_proposal, validate_proposal,
)
from src.store.paths import klines_path

H = 3_600_000
M = 900_000
SYMBOL = "XAUTUSDT"
CUTOFF = 1798088400000
REF = 100.0


def _bars(start: int, n: int, step: int):
    rows = []
    for i in range(n):
        t = start + i * step
        px = REF + (i % 7) - 3
        rows.append({"open_time": t, "open": px, "high": px + 1.0, "low": px - 1.0,
                     "close": px + 0.2, "volume": 10 + i})
    return rows


def _write_klines(tmp_path, cutoff=CUTOFF):
    cfg = {"data": {"root": str(tmp_path)}}
    for interval, step, n, start in (
        ("1h", H, 48, cutoff - 48 * H),
        ("15m", M, 32, cutoff - 32 * M),
    ):
        p = klines_path(SYMBOL, interval, cfg)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(json.dumps(x) for x in _bars(start, n, step)) + "\n", encoding="utf-8")
    return cfg


def _target(tid, horizon, unit, is_range):
    levels = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
    if is_range:
        vals = [(math.exp(0.01 + i * 0.002) - 1) * 100 for i in range(9)]
        raw = [math.log(1.0 + v / 100.0) for v in vals]
    else:
        vals = [0.1 + i * 0.015 for i in range(9)]
        raw = [math.log(v) for v in vals]
    return {
        "target_id": tid, "label": tid, "spec_id": tid + "_spec", "horizon_hours": horizon,
        "available": True, "information_cutoff_ms": CUTOFF,
        "quantiles": [{"level": lv, "value": v} for lv, v in zip(levels, raw)],
        "display": {"unit": unit, "q10": vals[0], "q50": vals[4], "q90": vals[-1]},
        "research": {"verdict": "strong_baseline_passed"},
        "provenance": {"forecast_key": "fk_" + tid},
    }


def _view():
    return {
        "symbol": SYMBOL,
        "freshness": {"is_latest": True, "latest_1h_bar_ts_ms": CUTOFF - H,
                      "forecast_information_cutoff_ms": CUTOFF},
        "context": {"as_of_ts": CUTOFF - M, "last_price": REF},
        "targets": [
            _target("range_24h", 24, "high_low_span_pct", True),
            _target("volatility_24h", 24, "hourly_rms_vol_pct", False),
            _target("volatility_72h", 72, "hourly_rms_vol_pct", False),
            _target("range_72h", 72, "high_low_span_pct", True),
        ],
    }


def _obs():
    return {
        "ts": CUTOFF - M, "key": "obs_key",
        "context": {"last_price": REF},
        "timeframes": {
            "micro": {"volatility": {"atr": {"value": 1.0}}, "vp": {"poc": 99.0, "vah": 100.5, "val": 98.0}},
            "macro": {"volatility": {"atr": {"value": 2.0}}, "vp": {"poc": 100.0, "vah": 102.0, "val": 97.0}},
        },
        "levels": {
            "nearest_support": {"center": 99.0, "sources": ["vp_macro"], "types": ["VP_LVN"], "strength": 0.4},
            "nearest_resistance": {"center": 101.0, "sources": ["swing"], "types": ["swing_high"], "strength": 0.5},
            "prior_day": {"date": "2026-12-23", "vah": 100.8, "val": 98.2, "poc": 99.5},
        },
        "liquidation_estimates": {"available": True, "estimated": True, "method": "synthetic_leverage_clusters_v1",
                                 "long_liquidation": [{"price": 97.5, "intensity": 1.0}],
                                 "short_liquidation": [{"price": 103.0, "intensity": 0.7}]},
        "regime": {}, "positioning": {}, "cross_asset": {},
        "quality": {"warnings": [], "missing": []},
    }


def _input(tmp_path):
    cfg = _write_klines(tmp_path)
    inp = build_llm_strategy_input(SYMBOL, _view(), _obs(), cfg)
    return cfg, inp


def _limit(entry=99.0, sl=97.0, tp=103.0, vh=24):
    return {"reference_price": REF, "action": "LIMIT", "order": {
        "side": "long", "limit_price": entry, "stop_loss": sl, "take_profit": tp,
        "valid_for_hours": vh}, "rationale": "Uses levels.nearest_support and range_24h q50."}


def test_input_contract_units_hash_and_timing(tmp_path):
    cfg, inp = _input(tmp_path)
    assert inp["schema"] == "llm_strategy_input/v1"
    assert inp["decision_as_of_ms"] == inp["information_cutoff_ms"] == CUTOFF
    assert inp["observation_bar_open_ms"] == CUTOFF - M
    assert inp["reference_price"] == REF
    assert inp["account_context"]["position"] == "flat"
    assert len(inp["recent_bars"]["1h"]) == 48 and len(inp["recent_bars"]["15m"]) == 32
    assert inp["recent_bars"]["1h"][-1]["ts_ms"] == CUTOFF - H
    assert [t["target_id"] for t in inp["forecast"]["targets"]] == [
        "range_24h", "volatility_24h", "volatility_72h", "range_72h"]
    rt = inp["forecast"]["targets"][0]
    assert rt["unit"] == "high_low_span_pct"
    assert rt["quantiles"][4] == pytest.approx((math.exp(0.01 + 4 * 0.002) - 1) * 100)
    assert rt["quantile_levels"][-1] == 0.9
    assert len(inp["observation"]) == 8
    # Deterministic hash over canonical content.
    assert inp["provenance"]["input_hash"] == input_hash({k: v for k, v in inp.items() if k != "provenance"})


def test_input_rejects_misaligned_cutoff(tmp_path):
    cfg = _write_klines(tmp_path)
    view = _view()
    view["freshness"]["latest_1h_bar_ts_ms"] = CUTOFF
    with pytest.raises(ValueError):
        build_llm_strategy_input(SYMBOL, view, _obs(), cfg)


def test_validator_is_only_structural(tmp_path):
    cfg, inp = _input(tmp_path)
    ok = validate_proposal(_limit(), REF)
    assert ok["valid"] is True
    bad = _limit(entry=101.0)  # long limit above reference
    res = validate_proposal(bad, REF)
    assert res["valid"] is False and any("below" in e for e in res["errors"])
    extra = copy.deepcopy(_limit()); extra["confidence"] = 50
    assert validate_proposal(extra, REF)["valid"] is False
    # no low-RR gate: tiny target but mechanically valid
    small = _limit(entry=99.0, sl=98.0, tp=99.1)
    assert validate_proposal(small, REF)["valid"] is True


def test_facts_and_sizing_are_separate_and_neutral(tmp_path):
    cfg, inp = _input(tmp_path)
    dec = _limit()
    f = compute_facts(inp, dec)
    assert f["applicable"] is True
    assert f["rr_gross"] == pytest.approx(2.0)
    assert f["risk_pct"] == pytest.approx(2.0)
    assert f["fee_r_estimate"] is not None
    assert any(x["name"] == "nearest_support" and "between_entry_sl" in x for x in f["level_relations"])
    assert "protected" not in canonical_json(f)
    s = size_proposal(SYMBOL, inp, dec)
    assert s["feasible"] is True and s["qty"] > 0
    assert s["qty"] <= s["qty_by_risk"] + 1e-9
    assert s["qty"] <= s["qty_by_cap"] + 1e-9
    # sizing does not mutate the decision
    assert dec == _limit()


def test_runner_records_raw_request_and_is_idempotent(tmp_path, monkeypatch):
    cfg, inp = _input(tmp_path)
    calls = []
    def fake_call(messages, params):
        calls.append((messages, params))
        return {"content": json.dumps(_limit()),
                "finish_reason": "stop", "usage": {"total_tokens": 123}, "latency_ms": 7}
    monkeypatch.setattr(runner, "prepare_run", lambda symbol, cfg: (_view(), _obs()))
    rec = runner.run_single_llm_strategy(SYMBOL, cfg, llm_call=fake_call)
    assert rec["status"] == "ok" and rec["validation"]["valid"] is True
    assert rec["decision"]["action"] == "LIMIT"
    assert rec["facts"]["rr_gross"] == pytest.approx(2.0)
    assert rec["sizing"]["feasible"] is True
    assert rec["request"]["messages"][0]["role"] == "system"
    assert rec["request"]["messages"][1]["role"] == "user"
    assert rec["response"]["raw_text"].startswith("{")
    assert len(calls) == 1
    again = runner.run_single_llm_strategy(SYMBOL, cfg, llm_call=fake_call)
    assert again["run_id"] == rec["run_id"] and len(calls) == 1
    assert runner.read_latest_run(SYMBOL, cfg)["run_id"] == rec["run_id"]


def test_runner_invalid_json_stays_invalid(tmp_path, monkeypatch):
    cfg, _ = _input(tmp_path)
    monkeypatch.setattr(runner, "prepare_run", lambda symbol, cfg: (_view(), _obs()))
    rec = runner.run_single_llm_strategy(SYMBOL, cfg, llm_call=lambda m, p: {"content": "not json"})
    assert rec["status"] == "invalid" and rec["decision"] is None
    assert rec["validation"]["valid"] is False and rec["facts"] is None and rec["sizing"] is None


def test_dashboard_exposes_llm_single_run_controls():
    from fastapi.testclient import TestClient
    from src.dashboard.server import app
    c = TestClient(app)
    page = c.get("/tools").text
    assert 'id="ls-run"' in page and 'id="ls-symbol"' in page
    assert "/static/llm_strategy.js" in page
    assert c.get("/api/tools/llm-strategy/latest", params={"symbol": "ETHUSDT"}).status_code == 404
    assert c.post("/api/tools/llm-strategy/single-run", params={"symbol": "ETHUSDT"}).status_code == 404
