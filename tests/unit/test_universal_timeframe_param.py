"""Tests for universal multi-timeframe parameterization (env config overrides, HTF, valid_for_hours, range_96h, v3 prompt)."""
from __future__ import annotations

from pathlib import Path
import pytest

from src.execution.audit_params import taker_fee_rate
from src.execution.exit_policies import load_heartbeat_config, load_one_shot_exit_config
from src.pipeline.forecast.contract import (
    load_forecast_input_spec,
    standard_forecast_spec_id,
)
from src.pipeline.forecast.targets import target_series
from src.pipeline.forecast.view import view_targets_for_cfg
from src.pipeline.llm_strategy.contract import load_llm_strategy_config, normalize_decision_posture
from src.pipeline.llm_strategy.input import htf_label_for_macro, htf_multiplier_for_macro
from src.pipeline.llm_strategy.runner import load_prompt_text
from src.pipeline.llm_strategy.validation import check_live_hard_guard, validate_proposal


def test_env_config_overrides(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    llm_yaml = tmp_path / "llm_custom.yaml"
    llm_yaml.write_text("prompt_id: custom_v3\nmodel: gemini-test\n", encoding="utf-8")
    exec_yaml = tmp_path / "exec_custom.yaml"
    exec_yaml.write_text(
        "taker_fee_rate: 0.0005\none_shot_exit:\n  enabled: true\n  partial_frac: 0.5\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_STRATEGY_CONFIG", str(llm_yaml))
    monkeypatch.setenv("EXECUTION_CONFIG", str(exec_yaml))

    assert load_llm_strategy_config()["prompt_id"] == "custom_v3"
    assert taker_fee_rate() == pytest.approx(0.0005)
    assert load_one_shot_exit_config().partial_frac == pytest.approx(0.5)


def test_htf_scaling_and_forecast_range96_targets() -> None:
    hour = 3_600_000
    assert htf_multiplier_for_macro(hour) == 4
    assert htf_label_for_macro(hour) == "4h"
    assert htf_multiplier_for_macro(4 * hour) == 6
    assert htf_label_for_macro(4 * hour) == "1d"

    assert view_targets_for_cfg({"data": {"profile": "15m_1h_m15"}}) == (
        "range_24h", "volatility_24h", "volatility_72h", "range_72h",
    )
    assert view_targets_for_cfg({"data": {"profile": "1h_4h"}}) == (
        "range_24h", "volatility_24h", "volatility_96h", "range_96h",
    )

    spec_id = standard_forecast_spec_id("BTCUSDT", "range_96h")
    assert spec_id == "btc_log_range96_1h_t1024_h96_v1"
    spec = load_forecast_input_spec(spec_id)
    assert spec.horizon_steps == 96
    assert spec.transform == "ln_range96_v1"

    bars = [{"open": 100.0, "high": 102.0, "low": 99.0, "close": 101.0, "volume": 10.0} for _ in range(110)]
    s_range = target_series("ln_range96_v1", bars, hour)
    s_rv = target_series("ln_rv96_v1", bars, hour)
    assert len(s_range) == 110 and len(s_rv) == 110
    assert float(s_range[-1]) > 0.0


def test_universal_v3_prompt_renders_per_timeframe_and_keeps_v2_static() -> None:
    # Legacy v2 remains byte-for-byte static
    v2_txt = load_prompt_text({"prompt_path": "config/prompts/llm_strategy_v2.md"})
    assert "{{" not in v2_txt
    assert "15m" in v2_txt

    # Universal v3 renders 15m/1h -> balanced posture, 1..24h, range_72h, 4h HTF, +1.0R 70% One-Shot
    v3_15m = load_prompt_text(
        {"prompt_path": "config/prompts/llm_strategy_v3.md"},
        cfg={"data": {"profile": "15m_1h_m15"}},
    )
    assert "{{" not in v3_15m
    assert "`15m`" in v3_15m and "`1h`" in v3_15m and "`4h`" in v3_15m
    assert "`1` to `24`" in v3_15m
    assert "`range_72h`" in v3_15m
    assert "+1.0R" in v3_15m and "70%" in v3_15m
    assert "do not wait for perfection" in v3_15m.lower()

    # Universal v3 renders 1h/4h -> strict posture, 4..96h, range_96h, 1d HTF, uniform 4..12 macro bars (16..48h)
    # and reflects 1h_4h locked 50% @ +1.5R One-Shot exit policy
    v3_4h = load_prompt_text(
        {"prompt_path": "config/prompts/llm_strategy_v3.md"},
        cfg={"data": {"profile": "1h_4h"}},
    )
    assert "{{" not in v3_4h
    assert "`1h`" in v3_4h and "`4h`" in v3_4h and "`1d`" in v3_4h
    assert "`4` to `96`" in v3_4h
    assert "`16–48`" in v3_4h
    assert "`range_96h`" in v3_4h
    assert "+1.5R" in v3_4h and "50%" in v3_4h
    assert "only a wake-up screen" in v3_4h.lower()
    assert "do not wait for perfection" not in v3_4h.lower()

    assert normalize_decision_posture(None) == "balanced"
    assert normalize_decision_posture("STRICT") == "strict"
    with pytest.raises(ValueError):
        normalize_decision_posture("aggressive")


def test_v3_prompt_omits_one_shot_milestone_when_disabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    exec_off = tmp_path / "exec_off.yaml"
    exec_off.write_text("taker_fee_rate: 0.00075\none_shot_exit:\n  enabled: false\n", encoding="utf-8")
    monkeypatch.setenv("EXECUTION_CONFIG", str(exec_off))
    rendered = load_prompt_text(
        {"prompt_path": "config/prompts/llm_strategy_v3.md"},
        cfg={"data": {"profile": "1h_4h"}},
    )
    assert "fixed SL/TP OCO only" in rendered
    assert "+1.0R" not in rendered and "+1.5R" not in rendered


def test_profile_level_config_inheritance() -> None:
    # 15m_1h_m15 inherits global defaults untouched (unified v3 + balanced posture)
    cfg_15m = load_llm_strategy_config(profile_id="15m_1h_m15")
    assert cfg_15m["prompt_id"] == "llm_strategy_v3"
    assert cfg_15m["decision_posture"] == "balanced"
    os_15m = load_one_shot_exit_config(profile_id="15m_1h_m15")
    assert os_15m.enabled is True and os_15m.trigger_r == pytest.approx(1.0) and os_15m.partial_frac == pytest.approx(0.70)
    assert load_heartbeat_config(profile_id="15m_1h_m15").idle_tick_seconds == pytest.approx(15.0)

    # 1h_4h deep-merges minimal overrides (strict posture + locked 50%@1.5R exit)
    cfg_4h = load_llm_strategy_config(profile_id="1h_4h")
    assert cfg_4h["prompt_id"] == "llm_strategy_v3"
    assert cfg_4h["decision_posture"] == "strict"
    assert cfg_4h["model"] == cfg_15m["model"]
    assert cfg_4h["hard_guard"]["min_rr_net"] == cfg_15m["hard_guard"]["min_rr_net"]
    os_4h = load_one_shot_exit_config(profile_id="1h_4h")
    assert os_4h.enabled is True
    assert os_4h.trigger_r == pytest.approx(1.5)
    assert os_4h.partial_frac == pytest.approx(0.50)
    assert os_4h.be_offset_r == pytest.approx(0.15)
    assert load_heartbeat_config(profile_id="1h_4h").idle_tick_seconds == pytest.approx(30.0)
    assert taker_fee_rate(profile_id="1h_4h") == pytest.approx(taker_fee_rate(profile_id="15m_1h_m15"))

    # In-memory lcfg hard_guard override and compact_b dict forecast targets are respected
    v3_custom = load_prompt_text(
        {
            "prompt_path": "config/prompts/llm_strategy_v3.md",
            "hard_guard": {"min_rr_net": 1.35, "max_limit_valid_macro_bars": 18.0},
        },
        cfg={"data": {"profile": "1h_4h"}},
        input_payload={"forecast": {"targets": {"range_24h": {}, "range_96h": {}}}},
    )
    assert "1.35" in v3_custom
    assert "`4` to `72`" in v3_custom
    assert "`range_96h`" in v3_custom


def test_eval_offline_timeout_scales_by_timeframe() -> None:
    from src.pipeline.llm_strategy.eval_offline import evaluate_llm_records

    cost = {"taker_fee_rate": 0.00075, "maker_fee_rate": 0.00075, "sl_slippage_buffer": 1.0}
    res_1h = evaluate_llm_records("BTCUSDT", [], [], cost, cfg={"data": {"profile": "15m_1h_m15"}})
    res_4h = evaluate_llm_records("BTCUSDT", [], [], cost, cfg={"data": {"profile": "1h_4h"}})
    assert res_1h["timeout_hours"] == 72
    assert res_4h["timeout_hours"] == 288

    # Also infers 4h directly from record input timeframe when cfg is omitted
    rec_4h = {"decision_as_of_ms": 1_700_000_000_000, "status": "ok", "input": {"timeframe": "4h"}, "decision": {"action": "HOLD"}}
    res_inferred = evaluate_llm_records("BTCUSDT", [rec_4h], [], cost)
    assert res_inferred["timeout_hours"] == 288


def test_valid_for_hours_scales_proportionally_on_4h_macro() -> None:
    dec_ok = {
        "reference_price": 100.0,
        "action": "LIMIT",
        "order": {"side": "long", "limit_price": 99.0, "stop_loss": 95.0, "take_profit": 110.0, "valid_for_hours": 48},
        "confidence": 0.72,
        "rationale": "Clean 4h pullback.",
    }
    val_ok = validate_proposal(dec_ok, 100.0, min_valid_for_hours=4, max_valid_for_hours=96)
    assert val_ok["valid"] is True

    dec_too_short = {**dec_ok, "order": {**dec_ok["order"], "valid_for_hours": 2}}
    val_short = validate_proposal(dec_too_short, 100.0, min_valid_for_hours=4, max_valid_for_hours=96)
    assert val_short["valid"] is False
    assert any("4..96" in e for e in val_short["errors"])

    # Hard guard allows 48h on 4h macro (max 96h) and rejects 2h (< 1 macro bar)
    inp_4h = {"reference_price": 100.0, "timeframe": "4h"}
    facts = {"applicable": True, "rr_gross": 2.75, "fee_r_estimate": 0.05, "rr_net": 2.5}
    sizing = {"feasible": True, "qty": 1.0, "notional_usdt": 100.0}
    hg_ok = check_live_hard_guard(inp_4h, dec_ok, facts, sizing, macro_ms=4 * 3_600_000)
    assert hg_ok["allowed"] is True
    hg_short = check_live_hard_guard(inp_4h, dec_too_short, facts, sizing, macro_ms=4 * 3_600_000)
    assert hg_short["allowed"] is False
