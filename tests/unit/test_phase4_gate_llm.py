"""Phase 4 hardening tests: Step 3a Light Gate & Step 3b LLM Strategy Engine."""
from __future__ import annotations

import json
import requests
import pytest

from src.evolution.telemetry import read_gate_events
from src.pipeline.llm_strategy import client as llm_client
from src.pipeline.llm_strategy import live_decision, runner
from src.pipeline.llm_strategy.input import (
    build_llm_prompt_payload,
    build_llm_strategy_input,
    canonical_json,
    make_account_context,
    normalize_payload_profile,
)
from src.pipeline.llm_strategy.light_gate import (
    LightGateConfig,
    LightGateResult,
    evaluate_light_gate,
    filter_gated_cutoffs,
    load_light_gate_config,
)
from src.pipeline.llm_strategy.validation import validate_proposal
from tests.unit.test_llm_eval_offline import CUTOFF as EVAL_CUTOFF, H, M, _obs as _gate_obs
from tests.unit.test_llm_strategy import CUTOFF, REF, SYMBOL, _input, _limit, _obs, _view


def test_light_gate_breakout_variants_directional_positioning_and_yaml_bounds(tmp_path):
    # Default metrics is a fresh dict, not None
    assert LightGateResult(False, ()).metrics == {}

    # bos, choch, donchian_break all trigger fresh_macro_breakout; malformed bars_ago doesn't crash
    for ev_type in ("breakout", "bos", "choch", "donchian_break"):
        res = evaluate_light_gate(_gate_obs(
            EVAL_CUTOFF - M,
            pd_vah=130.0, pd_val=70.0, pd_poc=70.0,
            macro_events=[{"type": ev_type, "bars_ago": 0}, {"type": "noise", "bars_ago": "bad"}],
        ))
        assert res.triggered is True and "fresh_macro_breakout" in res.reasons

    # Positioning extreme requires directional agreement (crowded_long + funding_high, NOT funding_low)
    cfg_pos = LightGateConfig(
        enable_near_prior_day_va=False,
        enable_fresh_macro_breakout=False,
        enable_fresh_macro_volume_surge=False,
        enable_vol_expansion=False,
        enable_positioning_extreme=True,
    )
    mismatch = evaluate_light_gate(_gate_obs(
        EVAL_CUTOFF - M, atr_pct=60.0,
        flags={"crowded_long": True, "funding_low": True},
    ), cfg_pos)
    assert mismatch.triggered is False
    aligned = evaluate_light_gate(_gate_obs(
        EVAL_CUTOFF - M, atr_pct=60.0,
        flags={"crowded_short": True, "funding_low": True},
    ), cfg_pos)
    assert aligned.triggered is True and "positioning_extreme" in aligned.reasons

    # Strict YAML validation rejects unknown keys & >100 percentiles
    bad = tmp_path / "lg.yaml"
    bad.write_text("light_gate:\n  unknown_knob: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown light_gate keys"):
        load_light_gate_config(str(bad))
    bad.write_text("light_gate:\n  min_micro_atr_pct: 150\n", encoding="utf-8")
    with pytest.raises(ValueError, match="<= 100.0"):
        load_light_gate_config(str(bad))

    # filter_gated_cutoffs hold mode respects hold_cooldown + fresh event bypass
    items = [
        (EVAL_CUTOFF, _gate_obs(EVAL_CUTOFF - M, pd_poc=100.1)),
        (EVAL_CUTOFF + H, _gate_obs(EVAL_CUTOFF + H - M, pd_poc=100.1)),  # within 2h hold cd, no fresh event -> skip
        (EVAL_CUTOFF + H + H // 2, _gate_obs(  # fresh bos bypasses hold cooldown!
            EVAL_CUTOFF + H + H // 2 - M, pd_vah=130.0, pd_val=70.0, pd_poc=70.0,
            macro_events=[{"type": "bos", "bars_ago": 0}],
        )),
    ]
    sel, _ = filter_gated_cutoffs(
        items,
        LightGateConfig(hold_cooldown_macro_bars=2.0, hold_fresh_event_bypass=True),
        outcome_mode="hold",
    )
    assert [x["cutoff_ms"] for x in sel] == [EVAL_CUTOFF, EVAL_CUTOFF + H + H // 2]


def test_compact_prompt_projection_empty_targets_and_account_context(tmp_path):
    cfg, inp = _input(tmp_path)
    # Add realistic bloat to obs & forecast research metadata
    inp["observation"]["regime"] = {
        "trend_regime": "up",
        "flags": {f"flag_{i}": (i == 0) for i in range(25)},
    }
    inp["observation"]["timeframes"]["micro"]["vp"]["zones"] = [{"low": i, "high": i + 1} for i in range(30)]
    inp["forecast"]["targets"][0]["research"] = {
        "verdict": "strong_baseline_passed",
        "verdict_label": "历史强基线通过（中文冗余描述）" * 10,
        "notes": ["verbose"] * 10,
    }
    compact = build_llm_prompt_payload(inp)
    assert "provenance" not in compact
    assert compact["observation"]["regime"]["active_flags"] == ["flag_0"]
    assert "flags" not in compact["observation"]["regime"]
    assert "zones" not in compact["observation"]["timeframes"]["micro"]["vp"]
    assert compact["forecast"]["targets"][0]["research_verdict"] == "strong_baseline_passed"
    assert len(canonical_json(compact)) < len(canonical_json(inp)) * 0.85

    # Empty targets rejected when include_forecast=True
    bad_view = _view()
    bad_view["targets"] = []
    with pytest.raises(ValueError, match="no targets"):
        build_llm_strategy_input(SYMBOL, bad_view, _obs(), cfg, include_forecast=True, account_context=make_account_context(1.0, 500.0))

    # make_account_context carries per-symbol cost_model + open_orders
    acct = make_account_context(1.0, 500.0, symbol="BTCUSDT", open_orders=1)
    assert acct["open_orders"] == 1
    assert acct["sl_slippage_buffer"] == 10.0
    assert acct["maker_fee_rate"] >= 0.0


def test_client_schema_gemini_version_retry_and_fence_stripping(tmp_path, monkeypatch):
    msgs = [{"role": "user", "content": "hi"}]
    body = llm_client._messages_to_gemini_body(msgs, {"model": "gemini-2.5-flash-latest", "thinking": False})
    assert "responseSchema" in body["generationConfig"]
    # gemini-2.5-flash-latest must NOT be misclassified as Gemini 3
    assert body["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}

    # validate_proposal accepts Gemini responseSchema MARKET with null limit_price/valid_for_hours
    mkt_nulls = {
        "reference_price": REF, "action": "MARKET",
        "order": {"side": "long", "limit_price": None, "stop_loss": 97.0, "take_profit": 106.0, "valid_for_hours": None},
        "confidence": 0.7, "rationale": "ok",
    }
    assert validate_proposal(mkt_nulls, REF)["valid"] is True

    # DeepSeek retries once on Timeout/502
    class _FlakySession:
        def __init__(self):
            self.calls = 0

        def post(self, *a, **kw):
            self.calls += 1
            if self.calls == 1:
                raise requests.Timeout("transient")

            class _Resp:
                status_code = 200
                text = ""

                def json(self):
                    return {"choices": [{"message": {"content": '{"action":"HOLD"}'}, "finish_reason": "stop"}]}

            return _Resp()

    sess = _FlakySession()
    out = llm_client.call_deepseek(
        msgs, {"model": "deepseek-chat", "retry_503_delay_seconds": 0.0}, api_key="k", session=sess,
    )
    assert sess.calls == 2 and json.loads(out["content"])["action"] == "HOLD"

    # Markdown fenced JSON + MAX_TOKENS truncation handling + hard_guard stamped on invalid/error
    cfg, inp = _input(tmp_path)
    rec = {
        "schema": runner.RUN_SCHEMA, "run_id": "r_fence", "created_at": "2026-12-25T00:00:00Z",
        "symbol": SYMBOL, "decision_as_of_ms": CUTOFF, "model": {"id": "m"},
        "prompt_id": "p", "input": inp,
    }
    runner.finalize_model_response(SYMBOL, rec, "```json\n" + json.dumps(_limit()) + "\n```")
    assert rec["status"] == "ok" and rec["decision"]["action"] == "LIMIT"

    rec_trunc = dict(rec, run_id="r_trunc")
    runner.finalize_model_response(SYMBOL, rec_trunc, '{"action": "LIM', meta={"finish_reason": "MAX_TOKENS"})
    assert rec_trunc["status"] == "error" and rec_trunc.get("truncated") is True
    assert rec_trunc["hard_guard"]["allowed"] is False

    # prepare_run calls build_forecast_tool_view only ONCE
    view_calls = {"n": 0}

    def once_view(sym, c):
        view_calls["n"] += 1
        return _view()

    monkeypatch.setattr(runner, "build_forecast_tool_view", once_view)
    monkeypatch.setattr(runner, "ensure_observation", lambda sym, ts, c: _obs())
    v, o = runner.prepare_run(SYMBOL, cfg)
    assert view_calls["n"] == 1 and v["symbol"] == SYMBOL and o["ts"] == CUTOFF - M


def test_live_cycle_exec_anchored_cooldown_telemetry_retryable_and_invalid_cap(tmp_path, monkeypatch):
    cfg, inp = _input(tmp_path)
    trigger_obs = _obs()
    trigger_obs["timeframes"]["micro"]["volatility"]["atr"] = {"value": 2.0, "percentile": 55.0}
    trigger_obs["levels"]["prior_day"]["poc"] = REF
    trigger_obs["quality"] = {"ok": True, "warnings": [], "missing": []}

    monkeypatch.setattr("src.store.history.ensure_history", lambda *a, **kw: {"fetched": 0})
    monkeypatch.setattr("src.stages.observation.ensure_observation", lambda *a, **kw: trigger_obs)

    # 1) Invalid cap_usdt <= 0 fails closed (never invents phantom $500)
    cyc_bad_cap = live_decision.LLMLiveCycle(
        gate_cfg=LightGateConfig(),
        has_open_position_fn=lambda: False,
        cap_usdt_fn=lambda: 0.0,
        include_forecast=False,
        mode="paper",
    )
    out_bad = cyc_bad_cap(SYMBOL, cfg, CUTOFF - M)
    assert out_bad["skipped"] == "invalid_cap_usdt"

    # 2) Post-order cooldown anchored to latest execution exit timestamp & logged to gate_events.jsonl
    last_exec_ts = CUTOFF + 3 * H  # trade exited 3h after decision
    cyc_cd = live_decision.LLMLiveCycle(
        gate_cfg=LightGateConfig(cooldown_macro_bars=4.0),
        has_open_position_fn=lambda: False,
        last_execution_ts_fn=lambda: last_exec_ts,
        include_forecast=False,
        mode="paper",
    )
    cyc_cd._cooldown_seeded = True
    cyc_cd._last_trigger_cutoff_ms = CUTOFF
    cyc_cd._last_trigger_was_order = True
    # 5h after decision (normally >= 4h), but only 2h after SL exit -> still in cooldown!
    out_cd = cyc_cd(SYMBOL, cfg, CUTOFF + 5 * H - M)
    assert out_cd["skipped"] == "light_gate_cooldown"
    events = read_gate_events(SYMBOL, cfg)
    assert any(e["outcome"] == "cooldown" and e["cooldown_kind"] == "order" for e in events)

    # 3) Transient forecast error flags retryable=True until max_cutoff_retries exhausted
    cyc_retry = live_decision.LLMLiveCycle(
        gate_cfg=LightGateConfig(),
        has_open_position_fn=lambda: False,
        refresh_forecast_fn=lambda s, c: (_ for _ in ()).throw(RuntimeError("MLX busy")),
        max_cutoff_retries=2,
        mode="paper",
    )
    r1 = cyc_retry(SYMBOL, cfg, CUTOFF - M)
    r2 = cyc_retry(SYMBOL, cfg, CUTOFF - M)
    assert r1.get("retryable") is True and r1["attempts"] == 1
    assert r2.get("retryable") is False and r2["attempts"] == 2

    # 4) LLMDecisionSource enforces now_ms MARKET staleness TTL
    rec_mkt = {
        "schema": runner.RUN_SCHEMA, "run_id": "r_stale_mkt", "created_at": "2026-12-25T00:00:00Z",
        "symbol": SYMBOL, "decision_as_of_ms": CUTOFF, "model": {"id": "m"},
        "prompt_id": "p", "input": inp, "transport": {"kind": "live_loop", "mode": "paper"},
    }
    mkt = {"reference_price": REF, "action": "MARKET", "order": {"side": "long", "stop_loss": 97.0, "take_profit": 106.0},
           "confidence": 0.7, "rationale": "breakout"}
    runner.finalize_model_response(SYMBOL, rec_mkt, json.dumps(mkt))
    runner._write_record(SYMBOL, cfg, rec_mkt)
    src = live_decision.LLMDecisionSource(cfg, mode="paper")
    assert src.latest(SYMBOL, now_ms=CUTOFF + 60_000).action == "enter"
    stale_v = src.latest(SYMBOL, now_ms=CUTOFF + 600_000)
    assert stale_v.action == "hold" and any("market_stale" in r for r in stale_v.reason_codes)


def test_payload_profiles_full_compact_a_and_compact_b(tmp_path):
    import copy

    assert normalize_payload_profile(None) == "full"
    assert normalize_payload_profile("") == "full"
    assert normalize_payload_profile("COMPACT_A") == "compact_a"
    assert normalize_payload_profile("compact_b") == "compact_b"
    with pytest.raises(ValueError, match="payload_profile must be one of"):
        normalize_payload_profile("compact_z")

    _, inp = _input(tmp_path)
    inp["reference_price"] = 100.1234567
    obs = inp["observation"]
    obs["cross_asset"] = {"definition": "static prose " * 20, "btc_corr": 0.88123456}
    obs["levels"] = {
        "price": 100.1234567,
        "nearest_support": {"center": 98.123456, "side": "support"},
        "nearest_resistance": {"center": 102.987654, "side": "resistance"},
        "support": [
            {"center": 98.0 - i, "side": "support", "n_sources": 2, "score": 3.123456, "ts": 1700000000000, "bars_ago": i}
            for i in range(8)
        ],
        "resistance": [
            {"center": 102.0 + i, "side": "resistance", "n_sources": 1, "score": 2.987654}
            for i in range(8)
        ],
        "prior_day": {"poc": 99.5, "vah": 101.0, "val": 98.0},
    }
    for tf_name in ("micro", "macro"):
        tf = obs["timeframes"][tf_name]
        tf["price"] = {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.123456, "return_1_pct": 0.123456, "extra_noise": 42}
        tf["trend"] = {
            "ema": {"21": {"value": 99.123456}},
            "linreg": {"slope": 0.1},
            "efficiency_ratio": 0.42,
            "market_structure": {"bias": "bullish", "events": [{"type": "bos", "bars_ago": 1, "ts": 1700000000000}]},
            "swings": {"highs": [{"price": 101.0 + i, "age_bars": i, "ts": 1700000000000} for i in range(7)], "lows": []},
        }
        tf["momentum"] = {"rsi": {"14": 55.123456}, "macd": {"hist": 0.12}, "cci": {"20": 80.0}, "williams_r": -25.0, "roc": {"10": 1.2}}
        tf["volatility"] = {"atr": {"value": 1.5, "percentile": 52.0}, "bollinger": {"width": 2.0}, "keltner": {"upper": 102.0}, "donchian": {"high": 103.0}}
        tf["volume"] = {"volume": {"ratio_vs_ma": 1.8}, "cvd": {"state": "pos"}, "cmf": 0.1, "price_volume_corr_20": 0.2}
        tf["vp"] = {"poc": 99.5, "nearest_support": {"price": 98.0}, "hvn": [{"price": 99.0 + i * 0.1} for i in range(6)]}
        tf["events"] = [{"type": "bos", "bars_ago": 1, "ts": 1700000000000}, {"type": "old", "bars_ago": 25}, {"type": "weird", "bars_ago": "bad"}]
        tf["patterns"] = [{"name": "hammer", "bars_ago": 0, "ts": 1700000000000}, {"name": "stale", "bars_ago": 10}]
        tf["divergences"] = [{"kind": "bull", "age_bars": 2, "pivot_ts": 1700000000000}, {"kind": "old", "age_bars": 15}]

    snap_before = copy.deepcopy(inp)

    p_full = build_llm_prompt_payload(inp, profile="full")
    p_a = build_llm_prompt_payload(inp, profile="compact_a")
    p_b = build_llm_prompt_payload(inp, profile="compact_b")

    # Canonical input on disk must never be mutated
    assert inp == snap_before

    # full preserves dict recent_bars and cross_asset.definition
    assert isinstance(p_full["recent_bars"]["15m"][0], dict)
    assert "definition" in p_full["observation"]["cross_asset"]

    # compact_a: lossless dedup + 2D bar rows + timestamp/float cleanup + exact reference_price
    assert p_a["reference_price"] == 100.1234567
    assert p_a["recent_bars"]["cols"] == ["ts_ms", "o", "h", "l", "c", "v"]
    assert len(p_a["recent_bars"]["15m"]) == len(inp["recent_bars"]["15m"])
    assert len(p_a["recent_bars"]["1h"]) == len(inp["recent_bars"]["1h"])
    assert "nearest_support" not in p_a["observation"]["levels"]
    assert "definition" not in p_a["observation"]["cross_asset"]
    assert "events" not in p_a["observation"]["timeframes"]["macro"]["trend"]["market_structure"]
    assert "ts" not in p_a["observation"]["timeframes"]["macro"]["events"][0]
    assert "pivot_ts" not in p_a["observation"]["timeframes"]["macro"]["divergences"][0]
    # Still preserves all oscillators losslessly
    assert "cci" in p_a["observation"]["timeframes"]["macro"]["momentum"]

    # compact_b: orthogonal high-SNR slimming
    assert p_b["reference_price"] == 100.1234567
    assert "cross_asset" not in p_b["observation"]
    assert len(p_b["observation"]["levels"]["support"]) == 5
    assert "side" not in p_b["observation"]["levels"]["support"][0]
    assert "n_sources" not in p_b["observation"]["levels"]["support"][0]
    assert len(p_b["recent_bars"]["15m"]) == 16
    assert len(p_b["recent_bars"]["1h"]) == 24
    macro_b = p_b["observation"]["timeframes"]["macro"]
    assert set(macro_b["momentum"].keys()) == {"rsi", "macd"}
    assert "keltner" not in macro_b["volatility"] and "atr" in macro_b["volatility"]
    assert "cmf" not in macro_b["volume"] and "cvd" in macro_b["volume"]
    assert "linreg" not in macro_b["trend"] and "efficiency_ratio" not in macro_b["trend"]
    assert len(macro_b["trend"]["swings"]["highs"]) == 4
    assert "nearest_support" not in macro_b["vp"] and len(macro_b["vp"]["hvn"]) == 4
    assert len(macro_b["events"]) == 2  # bars_ago=1 + malformed "bad" kept safely; bars_ago=25 dropped
    assert len(macro_b["patterns"]) == 1
    assert len(macro_b["divergences"]) == 1
    assert "forecast" in p_b and "higher_timeframe" in p_b
    assert isinstance(p_b["forecast"]["targets"], dict)
    assert "range_24h" in p_b["forecast"]["targets"]
    assert "p50_pct" in p_b["forecast"]["targets"]["range_24h"]
    assert "p50_span" in p_b["forecast"]["targets"]["range_24h"]

    # Monotonic size reduction and distinct runner messages
    s_full, s_a, s_b = len(canonical_json(p_full)), len(canonical_json(p_a)), len(canonical_json(p_b))
    assert s_b < s_a < s_full
    m_full = runner.build_messages("sys", inp, payload_profile="full")
    m_b = runner.build_messages("sys", inp, payload_profile="compact_b")
    assert len(m_b[1]["content"]) < len(m_full[1]["content"])
