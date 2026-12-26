"""Unit tests for the v2 Evolution Layer (`src/evolution/*` + audit MFE/MAE + applier/rollback)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from src.evolution.analyzer import run_evolution_analysis
from src.evolution.applier import apply_proposal, list_generations, rollback_generation
from src.evolution.path_metrics import compute_forward_excursion, compute_path_metrics
from src.evolution.proposals import generate_proposals
from src.evolution.report import render_markdown_report
from src.evolution.telemetry import (
    append_gate_event,
    config_fingerprint,
    read_gate_events,
)
from src.execution.bar_simulator import simulate_selected
from src.execution.exit_policies import OneShotExitConfig
from src.pipeline.execution_outcome_audit import build_actual_payload
from src.store import artifacts


def _make_bars(start_ms: int, ohlc_list: list[tuple[float, float, float, float]], step_ms: int = 900_000) -> list[dict]:
    return [
        {"open_time": start_ms + i * step_ms, "open": o, "high": h, "low": l, "close": c, "volume": 100.0}
        for i, (o, h, l, c) in enumerate(ohlc_list)
    ]


def test_config_fingerprint_deterministic_and_sensitive(tmp_path: Path):
    cfg_dir = tmp_path / "config"
    (cfg_dir / "prompts").mkdir(parents=True)
    (cfg_dir / "llm_strategy.yaml").write_text(
        "schema: 1\nprompt_path: config/prompts/llm_strategy_v1.md\nprompt_id: llm_strategy_v1\nmodel: gemini-flash-lite-latest\nlight_gate:\n  min_micro_atr_pct: 30.0\n",
        encoding="utf-8",
    )
    (cfg_dir / "execution.yaml").write_text("taker_fee_rate: 0.00075\none_shot_exit:\n  enabled: true\n  trigger_r: 1.0\n", encoding="utf-8")
    (cfg_dir / "instruments.yaml").write_text("symbols:\n  BTCUSDT:\n    min_order_qty: 0.001\n", encoding="utf-8")
    (cfg_dir / "prompts" / "llm_strategy_v1.md").write_text("Default to HOLD.", encoding="utf-8")

    fp1 = config_fingerprint(tmp_path)
    fp2 = config_fingerprint(tmp_path)
    assert fp1 == fp2
    assert fp1["gen_id"].startswith("gen_")

    # Comment-only change does not alter semantic YAML fingerprint
    (cfg_dir / "execution.yaml").write_text("# comment\ntaker_fee_rate: 0.00075\none_shot_exit:\n  enabled: true\n  trigger_r: 1.0\n", encoding="utf-8")
    assert config_fingerprint(tmp_path)["gen_id"] == fp1["gen_id"]

    # Value change produces a distinct generation fingerprint
    (cfg_dir / "execution.yaml").write_text("taker_fee_rate: 0.00075\none_shot_exit:\n  enabled: true\n  trigger_r: 1.2\n", encoding="utf-8")
    assert config_fingerprint(tmp_path)["gen_id"] != fp1["gen_id"]


def test_path_metrics_mfe_mae_and_bar_simulator_integration():
    t0 = 1_760_000_000_000
    # Entry=100, SL=98 (risk=2), TP=106 -> rises to 103 (+1.5R) on bar 2, dips to 99 (-0.5R), then hits SL=98
    bars = _make_bars(
        t0,
        [
            (100.0, 100.5, 99.5, 100.2),  # bar 0 (decision bar)
            (100.0, 101.0, 99.0, 100.8),  # bar 1 (fill at open 100)
            (100.8, 103.0, 100.5, 102.5), # bar 2 (+1.5R MFE)
            (102.5, 102.6, 97.5, 97.8),   # bar 3 (hits SL)
        ],
    )
    pm = compute_path_metrics("LONG", 100.0, 2.0, t0 + 900_000, t0 + 3 * 900_000, bars, pnl_r=-1.0, entry_ref=100.2)
    assert pm["mfe_r"] == pytest.approx(1.5, abs=1e-4)
    assert pm["mae_r"] == pytest.approx(-1.25, abs=1e-4)
    assert pm["time_to_mfe_bars"] == 2
    assert pm["hit_1r_before_exit"] is True
    assert pm["entry_slippage_r"] == pytest.approx(0.1, abs=1e-4)  # bought 0.2 cheaper than ref

    # Verify bar_simulator embeds MFE/MAE directly in outcome
    sel = {
        "side": "long",
        "order_intent": {"order_type": "market", "entry": 100.0, "stop_loss": 98.0, "take_profit": 106.0},
    }
    sim = simulate_selected(
        "BTCUSDT", t0, sel, bars,
        {"sl_slippage_buffer": 0.0, "taker_fee_rate": 0.0},
        one_shot_cfg=OneShotExitConfig(enabled=False),
    )
    assert sim["status"] == "resolved"
    assert sim["outcome"]["exit_reason"] == "sl"
    assert sim["outcome"]["mfe_r"] == pytest.approx(1.5, abs=1e-4)
    assert sim["outcome"]["hit_1r_before_exit"] is True

    # Forward excursion anti-survivorship check (zero lookahead: strictly >= cutoff_ms)
    exc = compute_forward_excursion(t0 + 900_000, 100.0, 1.0, bars, horizon_hours=24.0)
    assert exc is not None
    assert exc["fwd_max_up_atr"] == pytest.approx(3.0, abs=1e-3)
    assert exc["fwd_max_dn_atr"] == pytest.approx(2.5, abs=1e-3)


def test_gate_events_telemetry_roundtrip_and_dedup(tmp_path: Path):
    append_gate_event(
        "BTCUSDT", ts_ms=1000, cutoff_ms=3_600_000, outcome="miss", triggered=False,
        blocked_reason="low_atr", micro_atr=50.0, micro_atr_pct=18.5, close_price=90000.0,
        mode="live", root=tmp_path,
    )
    # Duplicate cutoff/mode/outcome deduplicated on read
    append_gate_event(
        "BTCUSDT", ts_ms=1000, cutoff_ms=3_600_000, outcome="miss", triggered=False,
        blocked_reason="low_atr", micro_atr=50.0, micro_atr_pct=18.5, close_price=90000.0,
        mode="live", root=tmp_path,
    )
    append_gate_event(
        "BTCUSDT", ts_ms=4_600_000, cutoff_ms=7_200_000, outcome="hit", triggered=True,
        reasons=["fresh_macro_breakout"], micro_atr=120.0, micro_atr_pct=82.0, close_price=91000.0,
        mode="live", root=tmp_path,
    )
    events = read_gate_events("BTCUSDT", root=tmp_path)
    assert len(events) == 2
    assert events[0]["outcome"] == "miss" and events[1]["outcome"] == "hit"


def test_actual_audit_embeds_path_metrics_when_bars_provided():
    t0 = 1_760_000_000_000
    bars = _make_bars(
        t0,
        [
            (100.0, 100.5, 99.5, 100.0),
            (100.0, 104.0, 99.6, 103.5),
            (103.5, 104.5, 101.0, 102.0),
        ],
    )
    state = {
        "execution_ref": "ex_1",
        "submitted": {
            "ts": t0, "side": "LONG", "entry_ref": 100.0, "stop_loss": 98.0, "take_profit": 106.0,
            "qty": 1.0, "order_type": "market", "mode": "live", "decision_ref": "llm_strategy_run:r1",
        },
        "filled": {"ts": t0 + 900_000, "price": 100.0, "qty": 1.0},
        "closed": {"ts": t0 + 2 * 900_000, "price": 102.0, "reason": "manual", "fee": 0.15, "bars_held": 2},
    }
    pay = build_actual_payload("BTCUSDT", state, {"sl_slippage_buffer": 0.0, "taker_fee_rate": 0.00075}, "aph", bars=bars)
    assert pay["outcome"]["mfe_r"] == pytest.approx(2.25, abs=1e-4)
    assert pay["outcome"]["hit_1r_before_exit"] is True
    assert pay["config_fingerprint"] is not None


def test_evolution_analyzer_leak_sample_guard_and_proposals(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = {
        "data": {"root": str(tmp_path), "profile": "15m_1h_m15"},
        "timeframes": {"micro": "15m", "macro": "1h"},
    }
    t0 = 1_760_000_000_000
    # Create 40 micro bars: entry at 100, rises to 103 (+1.5R), then drops to 97 (SL)
    bars = _make_bars(
        t0,
        [(100.0, 100.4, 99.6, 100.0)]
        + [(100.0, 103.2, 99.5, 102.5)]
        + [(102.5, 102.8, 97.5, 98.0)] * 38,
    )
    hist_path = tmp_path / "BTCUSDT" / "history" / "15m.jsonl"
    hist_path.parent.mkdir(parents=True, exist_ok=True)
    hist_path.write_text("\n".join(json.dumps(b) for b in bars) + "\n", encoding="utf-8")

    # Write 4 LLM runs (2 MARKET orders that reach +1.5R then hit SL, 2 HOLDs)
    run_dir = tmp_path / "BTCUSDT" / "llm_strategy_run"
    run_dir.mkdir(parents=True, exist_ok=True)
    for i in range(2):
        rid = f"run_m{i}"
        rec = {
            "schema": "llm_strategy_run/v1",
            "run_id": rid,
            "status": "ok",
            "symbol": "BTCUSDT",
            "decision_as_of_ms": t0 + 900_000,
            "observation_bar_open_ms": t0,
            "prompt_id": "llm_strategy_v1",
            "model": {"id": "gemini-flash-lite-latest"},
            "transport": {"kind": "live_loop", "mode": "live"},
            "light_gate": {"triggered": True, "reasons": ["vol_expansion"]},
            "hard_guard": {"allowed": True, "blocks": []},
            "facts": {"applicable": True, "rr_gross": 3.0, "fee_r_estimate": 0.08},
            "input": {"reference_price": 100.0, "observation": {"regime": {"label": "trend_up"}, "timeframes": {"micro": {"volatility": {"atr": {"value": 1.0}}}}}},
            "decision": {
                "action": "MARKET", "reference_price": 100.0, "confidence": 0.72, "rationale": "test",
                "order": {"side": "long", "stop_loss": 98.0, "take_profit": 106.0},
            },
        }
        (run_dir / f"20261226T00000{i}Z_{rid}.json").write_text(json.dumps(rec), encoding="utf-8")
        # Matching counterfactual audit (TP/BE = +0.5R) & manual actual audit (closed early at +0.2R -> hurt by -0.3R)
        cf_pay = {
            "key": f"cf_{i}", "stage": "llm_outcome_audit", "schema": "llm_outcome_audit/v1",
            "symbol": "BTCUSDT", "ts": t0, "decision_ref": f"llm_strategy_run:{rid}",
            "source_key": f"llm_strategy_run:{rid}", "basis": "llm_counterfactual", "counterfactual": True,
            "execution_ref": None, "hard_guard_allowed": True,
            "selected": {"side": "LONG", "strategy": "gemini-flash-lite-latest", "release": "llm_strategy_v1", "order_intent": {"order_type": "market"}},
            "outcome": {"filled": True, "entry": 100.0, "entry_ref": 100.0, "exit": 101.0, "exit_reason": "be",
                        "sl": 98.0, "tp": 106.0, "risk_unit": 2.0, "pnl_r": 0.5, "gross_r": 0.58, "fee_r": 0.08,
                        "fill_ts": t0 + 900_000, "exit_ts": t0 + 2 * 900_000, "order_type": "market", "partial_done": True},
        }
        artifacts.write_artifact("llm_outcome_audit", "BTCUSDT", t0 + i, f"cf_{i}", cf_pay, cfg)
        act_pay = {
            "key": f"ac_{i}", "stage": "execution_outcome_audit", "schema": "execution_outcome_audit/v1",
            "symbol": "BTCUSDT", "ts": t0, "decision_ref": f"llm_strategy_run:{rid}",
            "source_key": f"llm_strategy_run:{rid}", "basis": "executed_order", "counterfactual": False,
            "execution_ref": f"ex_{i}", "owner": f"ex_{i}",
            "selected": {"side": "LONG", "strategy": "gemini-flash-lite-latest", "release": "llm_strategy_v1", "order_intent": {"order_type": "market"}},
            "outcome": {"filled": True, "entry": 100.0, "entry_ref": 100.0, "exit": 100.4, "exit_reason": "manual",
                        "sl": 98.0, "tp": 106.0, "risk_unit": 2.0, "pnl_r": 0.2, "gross_r": 0.28, "fee_r": 0.08,
                        "qty": 1.0, "net": 0.4, "fill_ts": t0 + 900_000, "exit_ts": t0 + 2 * 900_000, "mode": "live", "actual": True},
        }
        artifacts.write_artifact("execution_outcome_audit", "BTCUSDT", t0 + i, f"ac_{i}", act_pay, cfg)

    hold_rec = {
        "schema": "llm_strategy_run/v1", "run_id": "run_h0", "status": "ok", "symbol": "BTCUSDT",
        "decision_as_of_ms": t0 + 900_000, "prompt_id": "llm_strategy_v1", "model": {"id": "gemini-flash-lite-latest"},
        "transport": {"kind": "live_loop", "mode": "live"},
        "input": {"reference_price": 100.0, "observation": {"timeframes": {"micro": {"volatility": {"atr": {"value": 1.0}}}}}},
        "decision": {"action": "HOLD", "reference_price": 100.0, "confidence": 0.6, "order": None, "rationale": "chop"},
    }
    (run_dir / "20261226T010000Z_run_h0.json").write_text(json.dumps(hold_rec), encoding="utf-8")

    snap = run_evolution_analysis(cfg, symbols=["BTCUSDT"], min_sample_n=15)
    assert snap["summary"]["llm_runs_ok"] == 3
    assert snap["summary"]["hold_n"] == 1
    assert snap["summary"]["actual_live"]["status"] == "INSUFFICIENT_SAMPLE"
    assert snap["execution_leak"]["paired_count"] == 2
    assert snap["execution_leak"]["manual_interventions"]["count"] == 2
    assert snap["execution_leak"]["manual_interventions"]["net_delta_vs_hold_to_end_r"] == pytest.approx(-0.6, abs=1e-4)
    assert snap["opportunity_cost"]["hold_evaluated"] == 1
    assert snap["attribution"]["gate_trigger"]["vol_expansion"]["n"] == 2
    assert snap["attribution"]["gate_trigger"]["vol_expansion"]["status"] == "INSUFFICIENT_SAMPLE"

    props = generate_proposals(snap, cfg, min_delta_r=0.1)
    md = render_markdown_report(snap, props)
    assert "# BinaryStar Evolution Report" in md
    assert "LOW_N" in md
    assert "Manual Closes" in md


def test_applier_allowlist_dry_run_apply_and_exact_rollback(tmp_path: Path):
    proj = tmp_path / "repo"
    data = tmp_path / "data"
    (proj / "config" / "prompts").mkdir(parents=True)
    orig_exec = "# keep my comment\ntaker_fee_rate: 0.00075\none_shot_exit:\n  enabled: true\n  trigger_r: 1.0\n  partial_frac: 0.70\n  be_offset_r: 0.15\n  min_runner_tp_r: 2.0\n  min_notional_usdt: 10.0\n"
    (proj / "config" / "execution.yaml").write_text(orig_exec, encoding="utf-8")
    (proj / "config" / "llm_strategy.yaml").write_text("schema: 1\n", encoding="utf-8")
    (proj / "config" / "instruments.yaml").write_text("symbols: {}\n", encoding="utf-8")
    (proj / "config" / "prompts" / "llm_strategy_v1.md").write_text("Default to HOLD.\n", encoding="utf-8")

    # 1. Hard-refuse patching System Prompt or Python files
    bad_prompt_prop = {
        "id": "bad_prompt", "status": "ready", "target_file": "config/prompts/llm_strategy_v1.md",
        "patches": [{"path": "x", "before": 1, "after": 2}],
    }
    with pytest.raises(PermissionError):
        apply_proposal(bad_prompt_prop, execute=True, project_root=proj, data_root=data)

    # 2. Refuse low-sample proposal without explicit override
    low_prop = {
        "id": "L3_one_shot_tune", "layer": "L3_EXIT", "status": "advisory_low_sample",
        "sample_n": 5, "min_sample_n": 15, "title": "Tune trigger_r",
        "target_file": "config/execution.yaml",
        "patches": [{"path": "one_shot_exit.trigger_r", "before": 1.0, "after": 1.2}],
    }
    with pytest.raises(ValueError, match="advisory_low_sample"):
        apply_proposal(low_prop, execute=False, project_root=proj, data_root=data)

    # 3. Dry-run validates and produces diff without mutating file
    ready_prop = {**low_prop, "status": "ready", "sample_n": 25}
    dry = apply_proposal(ready_prop, cycle_id="evo_test", execute=False, project_root=proj, data_root=data)
    assert dry["mode"] == "dry_run" and dry["validated"] is True
    assert "trigger_r: 1.2" in dry["diff"]
    assert (proj / "config" / "execution.yaml").read_text(encoding="utf-8") == orig_exec

    # 4. Execute writes validated YAML, snapshots exact original, logs generation
    exe = apply_proposal(ready_prop, cycle_id="evo_test", execute=True, project_root=proj, data_root=data)
    assert exe["mode"] == "execute"
    assert exe["before_fingerprint"]["gen_id"] != exe["after_fingerprint"]["gen_id"]
    updated = yaml.safe_load((proj / "config" / "execution.yaml").read_text(encoding="utf-8"))
    assert updated["one_shot_exit"]["trigger_r"] == 1.2
    assert len(list_generations(data_root=data)) == 1

    # 5. Rollback restores byte-exact original file (including comments!)
    rb = rollback_generation(exe["apply_id"], execute=True, project_root=proj, data_root=data)
    assert rb["mode"] == "execute"
    assert (proj / "config" / "execution.yaml").read_text(encoding="utf-8") == orig_exec
    assert len(list_generations(data_root=data)) == 2
    assert list_generations(data_root=data)[-1]["event"] == "rollback"
