"""Regression tests for P0-7..P0-9, P1-7, P1-10..P1-13, and P2 LLM/Forecast/History fixes."""
from __future__ import annotations

import copy
import datetime as dt
import fcntl
import inspect
import json
import math
import os
from pathlib import Path

import pytest

from src.execution import manual_margin
from src.infrastructure.exchange.models import (
    FundingRateData,
    KlineData,
    OpenInterestData,
    RatioData,
)
from src.pipeline.data import load_system_config
from src.pipeline.forecast import ondemand
from src.pipeline.forecast.backends import FakeBackend
from src.pipeline.llm_strategy import client as llm_client
from src.pipeline.llm_strategy import eval_offline, live_decision, live_submit, otoco_submit, runner
from src.pipeline.llm_strategy.input import _higher_timeframe_context, build_llm_strategy_input
from src.pipeline.llm_strategy.light_gate import LightGateConfig
from src.stages import forecast as forecast_stage
from src.stages import observation as obs_stage
from src.store import history
from src.store.io import write_jsonl
from src.store.paths import derived_path, klines_path
from tests.unit.test_llm_strategy import (
    CUTOFF,
    H,
    M,
    REF,
    SYMBOL,
    _account_context,
    _input,
    _limit,
    _live_record,
    _obs,
    _view,
)


# ── P0-7: live_loop guard, manual_margin reuse, run_id validation ─────────────


def test_p0_7_rejects_live_loop_runs_in_build_live_view_and_submit_otoco(tmp_path, monkeypatch):
    cfg, rec = _live_record(tmp_path, run_id="live_loop_run_1")
    rec["transport"] = {"kind": "live_loop", "mode": "paper"}

    with pytest.raises(live_submit.LiveSubmitError, match="live_loop"):
        live_submit.build_live_view(rec, now_ms=CUTOFF + 60_000)

    class _FailClient:
        def place_otoco_order_response(self, *a, **kw):
            raise AssertionError("must not call Binance for live_loop runs")

    monkeypatch.setattr(otoco_submit, "load_system_config", lambda: cfg)
    monkeypatch.setattr(otoco_submit.live_loop_module, "live_available", lambda: True)
    with pytest.raises(live_submit.LiveSubmitError, match="live_loop"):
        otoco_submit.submit_otoco_order(rec, now_ms=CUTOFF + 60_000, client=_FailClient())

    # Also reject any live_loop* variant
    rec2 = copy.deepcopy(rec)
    rec2["transport"] = {"kind": "live_loop_v2"}
    with pytest.raises(live_submit.LiveSubmitError, match="live_loop"):
        live_submit.build_live_view(rec2, now_ms=CUTOFF + 60_000)


def test_p0_7_otoco_submit_reuses_manual_margin_and_has_no_step4_import():
    src_text = inspect.getsource(otoco_submit)
    assert "strategy_decision" not in src_text
    assert "cost_model" not in src_text

    for side in ("LONG", "SHORT"):
        ticket = {"side": side, "stop_loss": 97.5}
        assert otoco_submit._stop_limit_price(SYMBOL, ticket) == pytest.approx(
            manual_margin.compute_sl_limit_price(SYMBOL, side, 97.5)
        )


def test_p0_7_run_id_validation_blocks_path_traversal_and_wildcards(tmp_path):
    cfg = {"data": {"root": str(tmp_path)}}
    # Create a real run and submission so wildcard/traversal would match if unguarded
    run_dir = runner._run_dir(SYMBOL, cfg)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "20261224T000000Z_valid_123.json").write_text(
        json.dumps({"schema": runner.RUN_SCHEMA, "run_id": "valid_123"}), encoding="utf-8"
    )
    live_submit.write_submission(
        SYMBOL, "valid_123",
        {"schema": live_submit.SUBMISSION_SCHEMA, "run_id": "valid_123", "status": "pending"},
        cfg,
    )

    assert runner.read_run(SYMBOL, "valid_123", cfg) is not None
    assert live_submit.read_submission(SYMBOL, "valid_123", cfg) is not None

    bad_ids = ["", "*", "valid_*", "valid_???", "../valid_123", "a/b", "a\\b", "x" * 65, "run id"]
    for bad in bad_ids:
        assert runner.read_run(SYMBOL, bad, cfg) is None, f"read_run should reject {bad!r}"
        assert live_submit.read_submission(SYMBOL, bad, cfg) is None, f"read_submission should reject {bad!r}"
        with pytest.raises(ValueError, match="invalid run_id"):
            live_submit.write_submission(SYMBOL, bad, {"schema": live_submit.SUBMISSION_SCHEMA}, cfg)


# ── P0-8: entry_ref = limit_price for LIMIT, ref_price for MARKET ─────────────


def test_p0_8_record_to_decision_view_entry_ref_for_limit_and_market(tmp_path):
    _, inp = _input(tmp_path)

    rec_limit = {
        "schema": runner.RUN_SCHEMA, "run_id": "r_lim", "created_at": "2026-12-25T00:00:00Z",
        "symbol": SYMBOL, "decision_as_of_ms": CUTOFF, "model": {"id": "gemini-flash-lite-latest"},
        "prompt_id": "llm_strategy_v1", "input": inp, "transport": {"kind": "live_loop"},
    }
    runner.finalize_model_response(SYMBOL, rec_limit, json.dumps(_limit(entry=99.0, sl=97.0, tp=103.0, vh=12)))
    v_lim = live_decision.record_to_decision_view(rec_limit)
    assert v_lim is not None and v_lim.intent is not None
    assert v_lim.intent.order_type == "limit"
    assert v_lim.intent.limit_price == 99.0
    assert v_lim.intent.entry_ref == 99.0  # limit_price, NOT reference_price (100.0)
    assert v_lim.rationale == str(rec_limit["decision"]["rationale"]).strip()

    rec_mkt = copy.deepcopy(rec_limit)
    rec_mkt["run_id"] = "r_mkt"
    mkt = {
        "reference_price": REF, "action": "MARKET",
        "order": {"side": "long", "stop_loss": 97.0, "take_profit": 106.0},
        "confidence": 0.7, "rationale": "breakout",
    }
    runner.finalize_model_response(SYMBOL, rec_mkt, json.dumps(mkt))
    v_mkt = live_decision.record_to_decision_view(rec_mkt)
    assert v_mkt is not None and v_mkt.intent is not None
    assert v_mkt.intent.order_type == "market"
    assert v_mkt.intent.limit_price is None
    assert v_mkt.intent.entry_ref == REF
    assert v_mkt.rationale == "breakout"


# ── P0-9: window_at freshness, stale peer degradation, peer refresh, cutoff check


def _seed_symbol_history(tmp_path, symbol: str, ts: int, *, micro_drop_last: int = 0, macro_drop_last: int = 0):
    cfg = load_system_config()
    cfg = {**cfg, "data": {**cfg["data"], "root": str(tmp_path)}}
    micro = []
    for i in range(260 - micro_drop_last):
        t = ts - (259 - i) * M
        px = 100.0 + i * 0.05
        micro.append({
            "open_time": t, "open": px, "high": px + 0.5, "low": px - 0.5,
            "close": px + 0.1, "volume": 100.0, "close_time": t + M - 1,
            "quote_volume": 100.0 * px, "trades": 50,
            "taker_buy_base": 55.0, "taker_buy_quote": 55.0 * px,
        })
    write_jsonl(klines_path(symbol, "15m", cfg), micro)
    expected_macro_last = ((ts + M - H) // H) * H
    macro = []
    for i in range(350 - macro_drop_last):
        t = expected_macro_last - (349 - i) * H
        px = 100.0 + i * 0.05
        macro.append({
            "open_time": t, "open": px, "high": px + 1.0, "low": px - 1.0,
            "close": px + 0.2, "volume": 500.0, "close_time": t + H - 1,
            "quote_volume": 500.0 * px, "trades": 200,
            "taker_buy_base": 270.0, "taker_buy_quote": 270.0 * px,
        })
    write_jsonl(klines_path(symbol, "1h", cfg), macro)
    return cfg


def test_p0_9_window_at_rejects_stale_micro_or_macro_and_degrades_stale_peer(tmp_path):
    ts = int(dt.datetime(2026, 12, 15, 11, 45, tzinfo=dt.timezone.utc).timestamp() * 1000)
    # Fresh primary (ETHUSDT)
    cfg = _seed_symbol_history(tmp_path, "ETHUSDT", ts)
    assert history.window_at("ETHUSDT", ts, cfg) is not None

    # Stale micro (missing bar at ts) -> None
    _seed_symbol_history(tmp_path, "SOLUSDT", ts, micro_drop_last=1)
    assert history.window_at("SOLUSDT", ts, cfg) is None

    # Stale macro (missing closed 1h bar at macro_cutoff) -> None
    _seed_symbol_history(tmp_path, "BTCUSDT", ts, macro_drop_last=1)
    assert history.window_at("BTCUSDT", ts, cfg) is None

    # Fresh XAUTUSDT peer
    _seed_symbol_history(tmp_path, "XAUTUSDT", ts)
    assert history.window_at("XAUTUSDT", ts, cfg) is not None

    # Observation for ETHUSDT: stale BTCUSDT degrades to available=False, fresh XAUTUSDT stays available=True
    obs = obs_stage.build_observation_artifact("ETHUSDT", ts, cfg, write=False)
    assert obs is not None
    peers = {p["symbol"]: p for p in obs["cross_asset"]["peers"]}
    assert peers["BTCUSDT"]["available"] is False
    assert peers["XAUTUSDT"]["available"] is True


def test_p0_9_live_cycle_refreshes_cross_peers_and_enforces_expected_cutoff(tmp_path, monkeypatch):
    cfg = _seed_symbol_history(tmp_path, "ETHUSDT", CUTOFF - M)
    refreshed: list[str] = []

    def fake_ensure_history(sym, c, **kw):
        refreshed.append(sym)
        return {"symbol": sym, "fetched": 0}

    # Build an observation that triggers Light Gate (near prior_day POC with normal ATR pct)
    trigger_obs = _obs()
    trigger_obs["timeframes"]["micro"]["volatility"]["atr"] = {"value": 2.0, "percentile": 55.0}
    trigger_obs["levels"]["prior_day"]["poc"] = REF
    trigger_obs["quality"] = {"ok": True, "warnings": [], "missing": []}

    monkeypatch.setattr("src.store.history.ensure_history", fake_ensure_history)
    monkeypatch.setattr("src.stages.observation.ensure_observation", lambda s, t, c: trigger_obs)

    # Return a stale-cutoff view from prepare_run -> run_single_llm_strategy / LLMLiveCycle must reject it
    stale_view = _view()
    stale_view["freshness"]["forecast_information_cutoff_ms"] = CUTOFF - H
    stale_view["freshness"]["latest_1h_bar_ts_ms"] = CUTOFF - 2 * H
    monkeypatch.setattr(runner, "build_forecast_tool_view", lambda s, c: stale_view)

    with pytest.raises(ValueError, match="expected_cutoff_ms"):
        runner.prepare_run("ETHUSDT", cfg, expected_cutoff_ms=CUTOFF)

    # LLMLiveCycle catches the cutoff mismatch cleanly and does NOT arm cooldown
    cyc = live_decision.LLMLiveCycle(
        has_open_position_fn=lambda: False,
        refresh_forecast_fn=lambda s, c: {"status": "already_latest"},
        llm_call=lambda m, p: {"content": json.dumps(_limit())},
        mode="paper",
    )
    out = cyc("ETHUSDT", cfg, CUTOFF - M)
    assert out["skipped"] == "prepare_error"
    assert cyc._last_trigger_cutoff_ms is None
    assert "ETHUSDT" in refreshed
    assert "BTCUSDT" in refreshed and "XAUTUSDT" in refreshed


# ── P1-7: forecast_lock, snapshot-before-backend, incomplete status, retry bound


def test_p1_7_forecast_lock_acquires_exclusive_flock(tmp_path):
    cfg = {"data": {"root": str(tmp_path)}}
    with ondemand.forecast_lock(cfg) as lock_path:
        assert lock_path == (tmp_path / "forecast.lock").resolve()
        assert lock_path.exists()
        # Separate open file description must fail non-blocking LOCK_EX while lock is held
        fd = os.open(str(lock_path), os.O_RDWR)
        try:
            with pytest.raises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(fd)


def test_p1_7_ondemand_checks_snapshots_before_backend_and_returns_incomplete(tmp_path, monkeypatch):
    cfg = {"data": {"root": str(tmp_path)}}
    # Only 10 bars -> snapshot_unavailable (needs 1024 bars)
    start = int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp() * 1000)
    bars = [
        {"open_time": start + i * H, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1.0}
        for i in range(10)
    ]
    p = klines_path("XAUTUSDT", "1h", cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(json.dumps(b) for b in bars) + "\n", encoding="utf-8")

    backend_calls = {"n": 0}
    monkeypatch.setattr(
        "src.pipeline.forecast.backends.make_backend",
        lambda profile: backend_calls.__setitem__("n", backend_calls["n"] + 1),
    )
    now_ms = bars[-1]["open_time"] + H
    res = ondemand.refresh_latest(
        "XAUTUSDT", cfg, spec_ids=["xaut_log_range24_1h_t1024_h24_v1"], now_ms=now_ms,
    )
    assert res["status"] == "incomplete"
    assert res["skipped"] == 1
    assert backend_calls["n"] == 0  # never loaded TimesFM weights!

    # CLI _refresh returns non-zero exit code for incomplete status
    monkeypatch.setattr(ondemand, "refresh_latest", lambda *a, **kw: res)
    assert forecast_stage._refresh("XAUTUSDT", now_ms=now_ms, fetch=False) == 1


def test_p1_7_live_cycle_bounds_forecast_error_retries(tmp_path, monkeypatch):
    cfg, _ = _input(tmp_path)
    trigger_obs = _obs()
    trigger_obs["timeframes"]["micro"]["volatility"]["atr"] = {"value": 2.0, "percentile": 55.0}
    trigger_obs["levels"]["prior_day"]["poc"] = REF
    trigger_obs["quality"] = {"ok": True, "warnings": [], "missing": []}

    monkeypatch.setattr("src.store.history.ensure_history", lambda *a, **kw: {"fetched": 0})
    monkeypatch.setattr("src.stages.observation.ensure_observation", lambda *a, **kw: trigger_obs)

    calls = {"n": 0}

    def broken_forecast(sym, c):
        calls["n"] += 1
        raise RuntimeError("MLX OOM")

    cyc = live_decision.LLMLiveCycle(
        has_open_position_fn=lambda: False,
        refresh_forecast_fn=broken_forecast,
        max_cutoff_retries=2,
        mode="paper",
    )
    r1 = cyc(SYMBOL, cfg, CUTOFF - M)
    r2 = cyc(SYMBOL, cfg, CUTOFF - M)
    r3 = cyc(SYMBOL, cfg, CUTOFF - M)
    assert r1["skipped"] == "forecast_error" and r1["attempts"] == 1
    assert r2["skipped"] == "forecast_error" and r2["attempts"] == 2
    assert r3["skipped"] == "cutoff_retry_exhausted" and r3["attempts"] == 2
    assert calls["n"] == 2  # third call short-circuited without spawning TimesFM


# ── P1-10: _refresh_forecast_subprocess sets DATA_ROOT = str(data_root_for(cfg))


def test_p1_10_refresh_forecast_subprocess_uses_data_root_for_cfg(tmp_path, monkeypatch):
    env_root = tmp_path / "override_root"
    monkeypatch.setenv("DATA_ROOT", str(env_root))
    cfg = {"data": {"root": "data/default_root_should_not_clobber"}}

    monkeypatch.setattr("src.pipeline.forecast.ondemand.forecast_python", lambda: "/fake/python")
    monkeypatch.setattr(
        "src.pipeline.forecast.view.build_forecast_tool_view",
        lambda sym, c: {"freshness": {"is_latest": False}},
    )
    captured = {}

    class _Done:
        returncode = 0
        stdout = "{}"
        stderr = ""

    def fake_run(cmd, *, cwd=None, env=None, **kw):
        captured["env"] = dict(env or {})
        return _Done()

    monkeypatch.setattr(live_decision.subprocess, "run", fake_run)
    res = live_decision._refresh_forecast_subprocess(SYMBOL, cfg)
    assert res["status"] == "refreshed"
    assert Path(captured["env"]["DATA_ROOT"]).resolve() == env_root.resolve()


# ── P1-11: thinking boolean normalization, Gemini 3 MINIMAL, config forwarding ─


def test_p1_11_thinking_false_gemini3_minimal_and_config_forwarding(tmp_path, monkeypatch):
    assert llm_client.normalize_thinking(False) == "false"
    assert llm_client.normalize_thinking(None) == ""
    assert llm_client.normalize_thinking("  OFF ") == "off"

    msgs = [{"role": "user", "content": "hi"}]
    body_g3 = llm_client._messages_to_gemini_body(
        msgs, {"model": "gemini-flash-lite-latest", "thinking": False},
    )
    assert body_g3["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "MINIMAL"}

    body_g3_num = llm_client._messages_to_gemini_body(
        msgs, {"model": "gemini-3.1-flash-lite", "thinking": "disabled"},
    )
    assert body_g3_num["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "MINIMAL"}

    body_g25 = llm_client._messages_to_gemini_body(
        msgs, {"model": "gemini-2.5-flash", "thinking": False},
    )
    assert body_g25["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}

    # Verify runner.py and eval_offline.py honor boolean thinking: False and forward Gemini keys
    cfg, _ = _input(tmp_path)
    fake_lcfg = {
        "prompt_path": "config/prompts/llm_strategy_v1.md",
        "provider": "gemini",
        "model": "gemini-flash-lite-latest",
        "temperature": 1.0,
        "thinking": False,
        "thinking_budget": 1024,
        "thinking_level": "low",
        "retry_503_delay_seconds": 1.5,
        "max_output_tokens": 4096,
        "timeout_seconds": 60,
    }
    monkeypatch.setattr(runner, "load_llm_strategy_config", lambda: fake_lcfg)
    monkeypatch.setattr(eval_offline, "load_llm_strategy_config", lambda: fake_lcfg)
    monkeypatch.setattr(runner, "prepare_run", lambda s, c: (_view(), _obs()))

    seen_runner = {}

    def cap_runner(messages, params):
        seen_runner.update(params)
        return {"content": json.dumps(_limit()), "finish_reason": "STOP", "usage": {}}

    runner.run_single_llm_strategy(SYMBOL, cfg, llm_call=cap_runner, cap_usdt=1000.0)
    assert seen_runner["thinking"] == "false"
    assert seen_runner["thinking_budget"] == 1024
    assert seen_runner["thinking_level"] == "low"
    assert seen_runner["retry_503_delay_seconds"] == 1.5

    seen_eval = {}

    def cap_eval(messages, params):
        seen_eval.update(params)
        return {"content": json.dumps(_limit()), "finish_reason": "STOP", "usage": {}}

    eval_offline.run_offline_cutoff(
        SYMBOL, CUTOFF, _obs(), cfg,
        cache_dir=tmp_path / "eval_cache",
        include_forecast=False,
        llm_call=cap_eval,
    )
    assert seen_eval["thinking"] == "false"
    assert seen_eval["thinking_budget"] == 1024
    assert seen_eval["thinking_level"] == "low"
    assert seen_eval["retry_503_delay_seconds"] == 1.5


# ── P1-12: rolling-anchored HTF buckets + drop partial/gap buckets ───────────


def test_p1_12_higher_timeframe_rolling_anchor_and_drop_incomplete_buckets():
    # Choose a non-4h-aligned cutoff (e.g. 02:00Z -> cutoff % 4h == 2h)
    cutoff_02z = int(dt.datetime(2026, 12, 24, 2, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
    assert cutoff_02z % (4 * H) == 2 * H

    # 60 complete hourly bars ending cleanly at cutoff_02z -> 15 complete 4h buckets
    bars = [
        {
            "open_time": cutoff_02z - (60 - i) * H,
            "open": 100.0 + i * 0.1,
            "high": 101.0 + i * 0.1,
            "low": 99.0 + i * 0.1,
            "close": 100.5 + i * 0.1,
            "volume": 10.0,
        }
        for i in range(60)
    ]
    htf = _higher_timeframe_context(bars, cutoff_02z, H, multiplier=4)
    assert htf is not None
    assert htf["bars_used"] == 15
    assert htf["last_bar_close_ms"] == cutoff_02z
    assert htf["close"] == pytest.approx(bars[-1]["close"])

    # Drop 1 bar inside the oldest bucket and 1 bar inside the newest bucket -> both dropped!
    gapped = [b for idx, b in enumerate(bars) if idx not in (1, 58)]
    htf_gap = _higher_timeframe_context(gapped, cutoff_02z, H, multiplier=4)
    assert htf_gap is not None
    assert htf_gap["bars_used"] == 13  # 2 incomplete buckets dropped
    assert htf_gap["last_bar_close_ms"] == cutoff_02z - 4 * H


# ── P1-13: newest-first mtime cache, latest_selected, mode isolation, frac cd ─


def test_p1_13_decision_source_cache_latest_selected_mode_isolation_and_fractional_cooldown(tmp_path, monkeypatch):
    cfg, inp = _input(tmp_path)

    def _make_rec(run_id: str, cutoff_ms: int, decision: dict, *, transport: dict):
        rec = {
            "schema": runner.RUN_SCHEMA, "run_id": run_id,
            "created_at": "2026-12-25T00:00:00Z", "symbol": SYMBOL,
            "decision_as_of_ms": cutoff_ms, "model": {"id": "gemini-flash-lite-latest"},
            "prompt_id": "llm_strategy_v1", "input": inp, "transport": transport,
        }
        runner.finalize_model_response(SYMBOL, rec, json.dumps(decision))
        runner._write_record(SYMBOL, cfg, rec)
        return rec

    hold = {"reference_price": REF, "action": "HOLD", "order": None, "confidence": 0.4, "rationale": "quiet"}
    # Old paper LIMIT, newer paper HOLD, and a Real Live LIMIT at older ts
    _make_rec("paper_lim_old", CUTOFF - 2 * H, _limit(), transport={"kind": "live_loop", "mode": "paper"})
    _make_rec("paper_hold_new", CUTOFF, hold, transport={"kind": "live_loop", "mode": "paper"})
    _make_rec("live_lim_mid", CUTOFF - H, _limit(), transport={"kind": "live_loop", "mode": "live"})
    _make_rec("legacy_no_mode", CUTOFF + H, _limit(), transport={"kind": "live_loop"})

    from src.pipeline.llm_strategy import decision_source as llm_decision_source

    read_calls = {"n": 0}
    orig_read_json = llm_decision_source.read_json

    def counting_read_json(path, default=None):
        read_calls["n"] += 1
        return orig_read_json(path, default=default)

    monkeypatch.setattr(llm_decision_source, "read_json", counting_read_json)

    # Mode isolation: paper only sees paper; live only sees live; None sees all (including legacy)
    src_paper = live_decision.LLMDecisionSource(cfg, mode="paper")
    v_latest_paper = src_paper.latest(SYMBOL)
    assert v_latest_paper is not None and v_latest_paper.decision_ref == "llm_strategy_run:paper_hold_new"
    assert v_latest_paper.action == "hold"

    # Warm cache: repeating latest() does 0 additional JSON parses!
    reads_after_cold = read_calls["n"]
    assert src_paper.latest(SYMBOL).decision_ref == "llm_strategy_run:paper_hold_new"
    assert read_calls["n"] == reads_after_cold

    # latest_selected() skips the newer HOLD and finds the paper LIMIT
    v_sel_paper = src_paper.latest_selected(SYMBOL)
    assert v_sel_paper is not None and v_sel_paper.decision_ref == "llm_strategy_run:paper_lim_old"
    assert v_sel_paper.intent is not None and v_sel_paper.intent.entry_ref == 99.0

    # Real Live source ignores paper and legacy untagged runs
    src_live = live_decision.LLMDecisionSource(cfg, mode="live")
    assert src_live.latest(SYMBOL).decision_ref == "llm_strategy_run:live_lim_mid"
    assert src_live.latest_selected(SYMBOL).decision_ref == "llm_strategy_run:live_lim_mid"

    # Default mode=None still sees legacy untagged live_loop record
    src_any = live_decision.LLMDecisionSource(cfg)
    assert src_any.latest(SYMBOL).decision_ref == "llm_strategy_run:legacy_no_mode"

    # Cooldown seeding respects mode isolation & fractional cooldown_hours (1.5h)
    monkeypatch.setattr("src.store.history.ensure_history", lambda *a, **kw: {"fetched": 0})
    monkeypatch.setattr("src.stages.observation.ensure_observation", lambda *a, **kw: _obs())

    cyc_live = live_decision.LLMLiveCycle(
        gate_cfg=LightGateConfig(cooldown_hours=1.5),
        has_open_position_fn=lambda: False,
        mode="live",
    )
    # Seeded from live_lim_mid (CUTOFF - 1h); at CUTOFF (delta = 1h < 1.5h) -> cooldown!
    assert cyc_live(SYMBOL, cfg, CUTOFF - M)["skipped"] == "light_gate_cooldown"
    # At CUTOFF + 1h (delta = 2h >= 1.5h) -> evaluates Light Gate (does NOT get blocked by paper_hold_new @ CUTOFF!)
    assert cyc_live(SYMBOL, cfg, CUTOFF + H - M)["skipped"] == "light_gate"


# ── P2 quick wins ─────────────────────────────────────────────────────────────


def test_p2_eval_offline_market_hard_guard_rate_markdown_and_gemini_usage(tmp_path):
    _, inp = _input(tmp_path)
    rec_mkt = {
        "schema": runner.RUN_SCHEMA, "run_id": "r_m1", "created_at": "2026-12-25T00:00:00Z",
        "symbol": SYMBOL, "decision_as_of_ms": CUTOFF, "observation_bar_open_ms": CUTOFF - M,
        "model": {"id": "gemini-flash-lite-latest"}, "prompt_id": "llm_strategy_v1", "input": inp,
    }
    mkt = {
        "reference_price": REF, "action": "MARKET",
        "order": {"side": "long", "stop_loss": 97.0, "take_profit": 106.0},
        "confidence": 0.7, "rationale": "Strong breakout near prior_day VAH.",
    }
    runner.finalize_model_response(
        SYMBOL, rec_mkt, json.dumps(mkt),
        meta={"usage": {
            "prompt_tokens": 2000,
            "cached_tokens": 600,
            "completion_tokens": 100,
            "thoughts_tokens": 450,
            "total_tokens": 2550,
        }},
    )
    bars_15m = [
        {"open_time": CUTOFF + i * M, "open": 100.0, "high": 107.0 if i == 2 else 101.0,
         "low": 99.5, "close": 101.0, "volume": 10.0}
        for i in range(6)
    ]
    rep = eval_offline.evaluate_llm_records(
        SYMBOL, [rec_mkt], bars_15m, {"taker_fee_rate": 0.00075, "sl_slippage_buffer": 0.0},
    )
    assert rep["counts"]["market"] == 1 and rep["counts"]["limit"] == 0
    assert rep["rates"]["hard_guard_pass_rate"] == pytest.approx(1.0)
    assert rep["rates"]["market_rate"] == pytest.approx(1.0)
    assert rep["usage"]["prompt_hit"] == 600
    assert rep["usage"]["prompt_miss"] == 1400
    assert rep["usage"]["reasoning"] == 450
    md = eval_offline.render_eval_markdown(rep)
    assert "MARKET `1`" in md


def test_p2_include_forecast_false_works_without_timesfm_files(tmp_path):
    ts = int(dt.datetime(2026, 12, 15, 11, 45, tzinfo=dt.timezone.utc).timestamp() * 1000)
    cutoff_ms = ts + M
    cfg = _seed_symbol_history(tmp_path, SYMBOL, ts)
    # Note: zero forecast_input or forecast files exist on disk!
    view, obs = runner.prepare_run(SYMBOL, cfg, expected_cutoff_ms=cutoff_ms, include_forecast=False)
    assert view["targets"] == []
    assert obs["ts"] == ts

    inp = build_llm_strategy_input(
        SYMBOL, view, obs, cfg, include_forecast=False, account_context=_account_context(),
    )
    assert "forecast" not in inp
    assert inp["decision_as_of_ms"] == cutoff_ms

    # Also works when view=None directly with include_forecast=False
    inp2 = build_llm_strategy_input(
        SYMBOL, None, obs, cfg, include_forecast=False, account_context=_account_context(),
    )
    assert inp2["decision_as_of_ms"] == cutoff_ms


def test_p2_history_per_kind_derived_staleness_and_ondemand_1200_backfill(tmp_path, monkeypatch):
    cfg = load_system_config()
    cfg = {**cfg, "data": {**cfg["data"], "root": str(tmp_path)}}
    now = int(dt.datetime(2026, 12, 24, 15, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
    start = now - 2 * 86_400_000

    # Pre-fill fresh klines + fresh OI + fresh funding_rate (6h old, within 9h cadence) + STALE long_short_ratio (5h old!)
    micro = [{"open_time": t, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 10.0, "close_time": t + M - 1}
             for t in range(start, now, M)]
    macro = [{"open_time": t, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 10.0, "close_time": t + H - 1}
             for t in range(start, now, H)]
    write_jsonl(klines_path(SYMBOL, "15m", cfg), micro)
    write_jsonl(klines_path(SYMBOL, "1h", cfg), macro)

    history.merge_derived(SYMBOL, "open_interest", [{"ts": t, "open_interest": 100.0} for t in range(start, now + 1, H)], cfg)
    history.merge_derived(SYMBOL, "long_short_ratio", [{"ts": t, "long_short_ratio": 1.0} for t in range(start, now - 5 * H, H)], cfg)
    history.merge_derived(SYMBOL, "funding_rate", [{"ts": t, "funding_rate": 0.0001} for t in range(start, now - 5 * H, 8 * H)], cfg)

    calls = []

    class _FakeDerivedClient:
        def fetch_open_interest(self, symbol, **kw):
            calls.append("oi")
            return [OpenInterestData(symbol=symbol, open_interest=100.0, timestamp=now)]

        def fetch_long_short_ratio(self, symbol, period, limit, **kw):
            calls.append("ls")
            return [RatioData(long_short_ratio=1.1, timestamp=now)]

        def fetch_taker_long_short_ratio(self, symbol, period, limit, **kw):
            return []

        def fetch_top_long_short_accounts(self, symbol, period, limit, **kw):
            return []

        def fetch_funding_rate(self, symbol, **kw):
            calls.append("fr")
            return [FundingRateData(funding_rate=0.0001, timestamp=now - 5 * H)]

        def fetch_liquidations(self, symbol, **kw):
            return []

    # Monkeypatch time.time so wall_now == now (within 29.4d lookback)
    monkeypatch.setattr(history.time, "time", lambda: now / 1000.0)
    history.ensure_history(SYMBOL, cfg, start_ms=start, end_ms=now, client=_FakeDerivedClient(), log=False)
    assert "ls" in calls  # stale long_short_ratio triggered refetch despite fresh open_interest!

    # Second call now that ls is fresh (and funding_rate is 5h old < 9h tol) -> 0 network calls!
    calls.clear()
    history.ensure_history(SYMBOL, cfg, start_ms=start, end_ms=now, client=_FakeDerivedClient(), log=False)
    assert calls == []

    # ondemand.refresh_latest(fetch=True): len(existing) == 48 < 1200 -> triggers 60-day backfill!
    seen_start = {}

    def fake_eh(symbol, cfg=None, start_ms=None, end_ms=None, **kw):
        seen_start["start_ms"] = start_ms
        return {"fetched": 0}

    monkeypatch.setattr("src.store.history.ensure_history", fake_eh)
    ondemand.refresh_latest(
        SYMBOL, cfg, spec_ids=["xaut_log_range24_1h_t1024_h24_v1"],
        now_ms=now, backend=FakeBackend(), fetch=True,
    )
    assert seen_start["start_ms"] == now - 60 * 86_400_000



def _make_live_record_payload(
    tmp_path,
    *,
    run_id: str,
    cutoff_ms: int,
    decision: dict,
    transport_mode: str = "paper",
    symbol: str = SYMBOL,
    persist: bool = False,
    cfg: dict | None = None,
) -> tuple[dict, dict]:
    base_cfg, inp = _input(tmp_path)
    cfg = cfg or base_cfg
    rec = {
        "schema": runner.RUN_SCHEMA,
        "run_id": run_id,
        "created_at": "2026-12-25T00:00:00Z",
        "symbol": symbol,
        "decision_as_of_ms": cutoff_ms,
        "model": {"id": "gemini-flash-lite-latest"},
        "prompt_id": "llm_strategy_v1",
        "input": inp,
        "transport": {"kind": "live_loop", "mode": transport_mode},
    }
    runner.finalize_model_response(symbol, rec, json.dumps(decision))
    if persist:
        runner._write_record(symbol, cfg, rec)
    return cfg, rec


def test_p1_5_call_deepseek_thinking_modes():
    captured: list[dict] = []

    class _FakeResp:
        status_code = 200
        text = "{}"

        def json(self):
            return {
                "id": "resp_1",
                "choices": [{"message": {"content": '{"action":"HOLD"}'}, "finish_reason": "stop"}],
                "usage": {"total_tokens": 42},
            }

    class _FakeSession:
        def post(self, url, *, headers=None, json=None, timeout=None):
            captured.append(json)
            return _FakeResp()

    msgs = [{"role": "user", "content": "hi"}]
    sess = _FakeSession()

    llm_client.call_deepseek(msgs, {"model": "deepseek-chat", "thinking": False}, api_key="k", session=sess)
    llm_client.call_deepseek(msgs, {"model": "deepseek-chat", "thinking": "disabled"}, api_key="k", session=sess)
    llm_client.call_deepseek(msgs, {"model": "deepseek-chat", "thinking": "enabled"}, api_key="k", session=sess)
    llm_client.call_deepseek(msgs, {"model": "deepseek-chat", "thinking": None}, api_key="k", session=sess)

    assert captured[0]["thinking"] == {"type": "disabled"}
    assert captured[1]["thinking"] == {"type": "disabled"}
    assert captured[2]["thinking"] == {"type": "enabled"}
    assert "thinking" not in captured[3]


def test_outcome_aware_cooldown_hold_vs_order_and_fresh_event_bypass(tmp_path, monkeypatch):
    """After HOLD -> 2h cooldown (bypassed by fresh breakout/volume_surge, NEVER at elapsed==0);
    after valid ORDER -> 4h strict; after hard-guard-blocked/malformed LIMIT -> 2h HOLD cooldown."""
    from src.pipeline.llm_strategy.light_gate import LightGateConfig, LightGateResult
    from src.pipeline.llm_strategy.live_decision import HOUR, LLMLiveCycle, MICRO

    assert not hasattr(live_decision, "_FORECAST_LOCK")

    cfg, inp = _input(tmp_path)
    monkeypatch.setattr("src.store.history.ensure_history", lambda *a, **k: {"fetched": 0})
    monkeypatch.setattr("src.stages.observation.ensure_observation", lambda sym, ts, c: {"quality": {"ok": True}})

    gate_reasons = ["near_prior_day_va"]
    monkeypatch.setattr(
        "src.pipeline.llm_strategy.live_decision.evaluate_light_gate",
        lambda obs, gcfg: LightGateResult(True, tuple(gate_reasons), None, {"micro_atr_pct": 55.0}),
    )

    hold_dec = {"reference_price": REF, "action": "HOLD", "order": None, "confidence": 0.4, "rationale": "quiet"}
    limit_dec = _limit(entry=99.0, sl=97.0, tp=103.0, vh=12)
    next_dec = [hold_dec]
    calls = []

    def fake_run(sym, c, **kw):
        cutoff = kw["expected_cutoff_ms"]
        calls.append((cutoff, next_dec[0]["action"]))
        rec = {
            "schema": runner.RUN_SCHEMA,
            "run_id": f"r_{len(calls)}",
            "created_at": "2026-12-25T00:00:00Z",
            "symbol": sym,
            "decision_as_of_ms": cutoff,
            "model": {"id": "gemini-flash-lite-latest"},
            "prompt_id": "llm_strategy_v1",
            "input": inp,
            "transport": {"kind": "live_loop", "mode": "paper"},
        }
        runner.finalize_model_response(sym, rec, json.dumps(next_dec[0]))
        return rec

    monkeypatch.setattr("src.pipeline.llm_strategy.runner.run_single_llm_strategy", fake_run)

    cycle = LLMLiveCycle(
        gate_cfg=LightGateConfig(cooldown_hours=4.0, hold_cooldown_hours=2.0, hold_fresh_event_bypass=True),
        include_forecast=False,
        mode="paper",
    )
    t0 = 1_798_124_400_000  # exact 1h boundary

    # 1) t0 -> triggers, returns HOLD
    r0 = cycle(SYMBOL, cfg, t0 - MICRO)
    assert r0.get("status") == "ok" and len(calls) == 1

    # 1b) Re-ticking at exact same cutoff (elapsed_ms == 0) MUST NOT bypass HOLD cooldown even with fresh breakout!
    gate_reasons[:] = ["fresh_macro_breakout"]
    r0_dup = cycle(SYMBOL, cfg, t0 - MICRO)
    assert r0_dup.get("skipped") == "light_gate_cooldown" and len(calls) == 1

    # 2) t0 + 1h with persistent trigger (near_prior_day_va) -> blocked by 2h HOLD cooldown
    gate_reasons[:] = ["near_prior_day_va"]
    r1 = cycle(SYMBOL, cfg, t0 + 1 * HOUR - MICRO)
    assert r1.get("skipped") == "light_gate_cooldown" and len(calls) == 1

    # 3) t0 + 1h with FRESH breakout -> bypasses HOLD cooldown immediately! Returns valid LIMIT order
    gate_reasons[:] = ["fresh_macro_breakout"]
    next_dec[0] = limit_dec
    r2 = cycle(SYMBOL, cfg, t0 + 1 * HOUR - MICRO)
    assert r2.get("status") == "ok" and len(calls) == 2

    # 4) t0 + 2h (1h after LIMIT) even with fresh breakout -> STRICT 4h order cooldown blocks it!
    r3 = cycle(SYMBOL, cfg, t0 + 2 * HOUR - MICRO)
    assert r3.get("skipped") == "light_gate_cooldown" and len(calls) == 2

    # 5) t0 + 4h (3h after LIMIT) -> still blocked by 4h order cooldown
    r4 = cycle(SYMBOL, cfg, t0 + 4 * HOUR - MICRO)
    assert r4.get("skipped") == "light_gate_cooldown" and len(calls) == 2

    # 6) t0 + 5h (4h after LIMIT) -> allowed again! Return HOLD to test natural 2h expiry + volume_surge
    next_dec[0] = hold_dec
    gate_reasons[:] = ["near_prior_day_va"]
    r5 = cycle(SYMBOL, cfg, t0 + 5 * HOUR - MICRO)
    assert r5.get("status") == "ok" and len(calls) == 3

    # 7) Natural 2h HOLD cooldown expiry without fresh event: t0+6h (+1h) blocked, t0+7h (+2h) allowed
    r6 = cycle(SYMBOL, cfg, t0 + 6 * HOUR - MICRO)
    assert r6.get("skipped") == "light_gate_cooldown" and len(calls) == 3
    r7 = cycle(SYMBOL, cfg, t0 + 7 * HOUR - MICRO)
    assert r7.get("status") == "ok" and len(calls) == 4

    # 8) fresh_macro_volume_surge bypasses 2h HOLD cooldown at t0+8h (+1h)
    gate_reasons[:] = ["fresh_macro_volume_surge"]
    r8 = cycle(SYMBOL, cfg, t0 + 8 * HOUR - MICRO)
    assert r8.get("status") == "ok" and len(calls) == 5

    # 9) hold_fresh_event_bypass=False blocks even fresh_macro_breakout / fresh_macro_volume_surge
    cyc_no_bypass = LLMLiveCycle(
        gate_cfg=LightGateConfig(cooldown_hours=4.0, hold_cooldown_hours=2.0, hold_fresh_event_bypass=False),
        include_forecast=False,
        mode="paper",
    )
    cyc_no_bypass._cooldown_seeded = True
    cyc_no_bypass._last_trigger_cutoff_ms = t0
    cyc_no_bypass._last_trigger_was_order = False
    gate_reasons[:] = ["fresh_macro_breakout", "fresh_macro_volume_surge"]
    r_nb = cyc_no_bypass(SYMBOL, cfg, t0 + 1 * HOUR - MICRO)
    assert r_nb.get("skipped") == "light_gate_cooldown" and len(calls) == 5
    # After 2h natural expiry it runs even with hold_fresh_event_bypass=False
    r_nb2 = cyc_no_bypass(SYMBOL, cfg, t0 + 2 * HOUR - MICRO)
    assert r_nb2.get("status") == "ok" and len(calls) == 6


def test_outcome_aware_cooldown_disk_seeding_hold_limit_blocked_future_and_empty(tmp_path, monkeypatch):
    """Disk _seed_cooldown respects HOLD vs LIMIT vs hard-guard-blocked LIMIT, as_of, and single-scan empty."""
    from src.pipeline.llm_strategy.light_gate import LightGateConfig, LightGateResult
    from src.pipeline.llm_strategy.live_decision import HOUR, LLMLiveCycle, MICRO

    monkeypatch.setattr("src.store.history.ensure_history", lambda *a, **k: {"fetched": 0})
    monkeypatch.setattr("src.stages.observation.ensure_observation", lambda sym, ts, c: {"quality": {"ok": True}})
    gate_reasons = ["fresh_macro_breakout"]
    monkeypatch.setattr(
        "src.pipeline.llm_strategy.live_decision.evaluate_light_gate",
        lambda obs, gcfg: LightGateResult(True, tuple(gate_reasons), None, {"micro_atr_pct": 55.0}),
    )

    t0 = CUTOFF
    hold_dec = {"reference_price": REF, "action": "HOLD", "order": None, "confidence": 0.4, "rationale": "quiet"}
    valid_lim = _limit(entry=99.0, sl=97.0, tp=103.0, vh=12)
    # Hard-guard-blocked LIMIT: poor R:R (tp=100.5 -> rr_gross = 1.5/2.0 = 0.75 < 1.0)
    blocked_lim = _limit(entry=99.0, sl=97.0, tp=100.5, vh=12)

    # 1) Empty symbol scans disk at most once (_cooldown_seeded=True)
    empty_dir = tmp_path / "empty_case"
    empty_cfg, _ = _input(empty_dir)
    seed_calls = {"n": 0}
    orig_seed = LLMLiveCycle._seed_cooldown

    def counting_seed(self, sym, c, *, as_of=None):
        seed_calls["n"] += 1
        return orig_seed(self, sym, c, as_of=as_of)

    monkeypatch.setattr(LLMLiveCycle, "_seed_cooldown", counting_seed)
    monkeypatch.setattr(
        "src.pipeline.llm_strategy.live_decision.evaluate_light_gate",
        lambda obs, gcfg: LightGateResult(False, (), "no_trigger", {}),
    )
    cyc_empty = LLMLiveCycle(include_forecast=False, mode="paper")
    assert cyc_empty(SYMBOL, empty_cfg, t0 - MICRO)["skipped"] == "light_gate"
    assert cyc_empty(SYMBOL, empty_cfg, t0 + HOUR - MICRO)["skipped"] == "light_gate"
    assert seed_calls["n"] == 1 and cyc_empty._cooldown_seeded is True

    # Restore triggering gate
    monkeypatch.setattr(
        "src.pipeline.llm_strategy.live_decision.evaluate_light_gate",
        lambda obs, gcfg: LightGateResult(True, tuple(gate_reasons), None, {"micro_atr_pct": 55.0}),
    )

    llm_calls = []

    def fake_run(sym, c, **kw):
        llm_calls.append(kw["expected_cutoff_ms"])
        _, rec = _make_live_record_payload(tmp_path, run_id=f"r_{len(llm_calls)}", cutoff_ms=kw["expected_cutoff_ms"], decision=hold_dec, cfg=c)
        return rec

    monkeypatch.setattr("src.pipeline.llm_strategy.runner.run_single_llm_strategy", fake_run)

    # 2) Persisted HOLD + future-dated LIMIT: at t0 (restart), future LIMIT is ignored via as_of,
    #    HOLD at t0 seeds elapsed_ms == 0 -> blocks even with fresh_macro_breakout!
    d_hold = tmp_path / "hold_case"
    cfg_h, _ = _make_live_record_payload(d_hold, run_id="hold_t0", cutoff_ms=t0, decision=hold_dec, persist=True)
    _make_live_record_payload(d_hold, run_id="future_lim", cutoff_ms=t0 + 10 * HOUR, decision=valid_lim, persist=True, cfg=cfg_h)

    cyc_h = LLMLiveCycle(
        gate_cfg=LightGateConfig(cooldown_hours=4.0, hold_cooldown_hours=2.0, hold_fresh_event_bypass=True),
        include_forecast=False,
        mode="paper",
    )
    assert cyc_h(SYMBOL, cfg_h, t0 - MICRO)["skipped"] == "light_gate_cooldown"
    assert cyc_h._last_trigger_cutoff_ms == t0 and cyc_h._last_trigger_was_order is False
    # At t0 + 1h with fresh breakout -> bypasses HOLD cooldown!
    out_h = cyc_h(SYMBOL, cfg_h, t0 + HOUR - MICRO)
    assert out_h["status"] == "ok" and len(llm_calls) == 1
    assert out_h["llm"]["raw_action"] == "HOLD" and out_h["llm"]["confidence"] == 0.4
    assert out_h["llm"]["run_id"]

    # 3) Persisted valid LIMIT -> arms 4h ORDER cooldown (_last_trigger_was_order=True)
    d_lim = tmp_path / "lim_case"
    cfg_l, _ = _make_live_record_payload(d_lim, run_id="lim_t0", cutoff_ms=t0, decision=valid_lim, persist=True)
    cyc_l = LLMLiveCycle(
        gate_cfg=LightGateConfig(cooldown_hours=4.0, hold_cooldown_hours=2.0, hold_fresh_event_bypass=True),
        include_forecast=False,
        mode="paper",
    )
    assert cyc_l(SYMBOL, cfg_l, t0 + HOUR - MICRO)["skipped"] == "light_gate_cooldown"
    assert cyc_l._last_trigger_cutoff_ms == t0 and cyc_l._last_trigger_was_order is True

    # 4) Persisted hard-guard-blocked LIMIT -> arms 2h HOLD cooldown (_last_trigger_was_order=False)
    d_blk = tmp_path / "blocked_case"
    cfg_b, rec_b = _make_live_record_payload(d_blk, run_id="blk_t0", cutoff_ms=t0, decision=blocked_lim, persist=True)
    assert rec_b["hard_guard"]["allowed"] is False
    cyc_b = LLMLiveCycle(
        gate_cfg=LightGateConfig(cooldown_hours=4.0, hold_cooldown_hours=2.0, hold_fresh_event_bypass=True),
        include_forecast=False,
        mode="paper",
    )
    # At t0 + 1h with persistent trigger -> blocked by 2h HOLD cooldown; _last_trigger_was_order is False
    gate_reasons[:] = ["near_prior_day_va"]
    assert cyc_b(SYMBOL, cfg_b, t0 + HOUR - MICRO)["skipped"] == "light_gate_cooldown"
    assert cyc_b._last_trigger_cutoff_ms == t0 and cyc_b._last_trigger_was_order is False
    # At t0 + 1h with fresh breakout -> bypasses because blocked LIMIT armed HOLD cooldown, not ORDER cooldown!
    gate_reasons[:] = ["fresh_macro_breakout"]
    assert cyc_b(SYMBOL, cfg_b, t0 + HOUR - MICRO)["status"] == "ok" and len(llm_calls) == 2

    # 5) Malformed LIMIT (missing limit_price even if hard_guard dict says allowed=True) -> False
    bad_rec = copy.deepcopy(rec_b)
    bad_rec["hard_guard"] = {"allowed": True}
    bad_rec["decision"]["order"].pop("limit_price", None)
    assert LLMLiveCycle._rec_produced_order(bad_rec) is False


def test_macro_bar_driven_boundary_and_cooldown_across_profiles(tmp_path, monkeypatch):
    """Macro boundary and ORDER/HOLD cooldown scale automatically with active profile macro_ms."""
    from src.pipeline.llm_strategy.light_gate import LightGateConfig, LightGateResult, filter_gated_cutoffs
    from src.pipeline.llm_strategy.live_decision import HOUR, LLMLiveCycle

    gcfg = LightGateConfig()
    assert gcfg.cooldown_macro_bars == 4.0 and gcfg.hold_cooldown_macro_bars == 2.0
    assert "cooldown_hours" not in gcfg.to_dict() and "hold_cooldown_hours" not in gcfg.to_dict()
    assert gcfg.order_cooldown_ms(15 * 60_000) == 1 * HOUR
    assert gcfg.hold_cooldown_ms(15 * 60_000) == 30 * 60_000
    assert gcfg.order_cooldown_ms(4 * HOUR) == 16 * HOUR
    assert gcfg.hold_cooldown_ms(4 * HOUR) == 8 * HOUR
    # Explicit wall-clock override still takes precedence for backwards compatibility
    legacy = LightGateConfig(cooldown_hours=1.5, hold_cooldown_hours=0.5)
    assert legacy.order_cooldown_ms(4 * HOUR) == int(1.5 * HOUR)
    assert legacy.hold_cooldown_ms(4 * HOUR) == int(0.5 * HOUR)

    # filter_gated_cutoffs scales with macro_ms
    obs_ok = {
        "quality": {"ok": True},
        "context": {"last_price": 100.0},
        "timeframes": {
            "micro": {"price": {"close": 100.0}, "volatility": {"atr": {"value": 1.0, "percentile": 80.0}}},
            "macro": {"events": [{"type": "breakout", "bars_ago": 0}]},
        },
        "regime": {"flags": {"macro_expanding": True}},
        "levels": {},
    }
    base = 1_798_128_000_000  # divisible by 4h (14_400_000)
    assert base % (4 * HOUR) == 0
    sel, _ = filter_gated_cutoffs(
        [(base, obs_ok), (base + 8 * HOUR, obs_ok), (base + 16 * HOUR, obs_ok)],
        gcfg,
        macro_ms=4 * HOUR,
    )
    assert [x["cutoff_ms"] for x in sel] == [base, base + 16 * HOUR]

    # LLMLiveCycle with 1h/4h profile: micro=1h, macro=4h -> boundary every 4h, HOLD=8h, ORDER=16h
    cfg, inp = _input(tmp_path)
    cfg = {**cfg, "data": {**cfg["data"], "profile": "1h_4h"}}
    monkeypatch.setattr(
        "src.pipeline.profile.active_profile",
        lambda c=None: {"id": "1h_4h", "micro": "1h", "macro": "4h"},
    )
    monkeypatch.setattr("src.store.history.ensure_history", lambda *a, **k: {"fetched": 0})
    monkeypatch.setattr("src.stages.observation.ensure_observation", lambda sym, ts, c: {"quality": {"ok": True}})
    monkeypatch.setattr(
        "src.pipeline.llm_strategy.live_decision.evaluate_light_gate",
        lambda obs, gc: LightGateResult(True, ("near_prior_day_va",), None, {"micro_atr_pct": 55.0}),
    )

    hold_dec = {"reference_price": REF, "action": "HOLD", "order": None, "confidence": 0.4, "rationale": "quiet"}
    limit_dec = _limit(entry=99.0, sl=97.0, tp=103.0, vh=12)
    next_dec = [hold_dec]
    calls = []

    def fake_run(sym, c, **kw):
        cutoff = kw["expected_cutoff_ms"]
        calls.append((cutoff, next_dec[0]["action"]))
        rec = {
            "schema": runner.RUN_SCHEMA,
            "run_id": f"r4h_{len(calls)}",
            "created_at": "2026-12-25T00:00:00Z",
            "symbol": sym,
            "decision_as_of_ms": cutoff,
            "model": {"id": "gemini-flash-lite-latest"},
            "prompt_id": "llm_strategy_v1",
            "input": inp,
            "transport": {"kind": "live_loop", "mode": "paper"},
        }
        runner.finalize_model_response(sym, rec, json.dumps(next_dec[0]))
        return rec

    monkeypatch.setattr("src.pipeline.llm_strategy.runner.run_single_llm_strategy", fake_run)

    cyc = LLMLiveCycle(gate_cfg=gcfg, include_forecast=False, mode="paper")
    # Non-4h boundary (base + 1h) -> skipped as not_macro_boundary
    assert cyc(SYMBOL, cfg, base + 1 * HOUR - HOUR)["skipped"] == "not_macro_boundary"
    # Exact 4h boundary (base) -> runs HOLD
    assert cyc(SYMBOL, cfg, base - HOUR)["status"] == "ok" and len(calls) == 1
    # +4h (1 macro bar < 2 macro bars HOLD cooldown) -> blocked
    assert cyc(SYMBOL, cfg, base + 4 * HOUR - HOUR)["skipped"] == "light_gate_cooldown"
    # +8h (2 macro bars HOLD cooldown elapsed) -> runs LIMIT
    next_dec[0] = limit_dec
    assert cyc(SYMBOL, cfg, base + 8 * HOUR - HOUR)["status"] == "ok" and len(calls) == 2
    # +12h (+4h after LIMIT) and +20h (+12h after LIMIT) -> blocked by 4 macro bars (16h) ORDER cooldown
    assert cyc(SYMBOL, cfg, base + 12 * HOUR - HOUR)["skipped"] == "light_gate_cooldown"
    assert cyc(SYMBOL, cfg, base + 20 * HOUR - HOUR)["skipped"] == "light_gate_cooldown"
    # +24h (+16h = 4 macro bars after LIMIT) -> allowed again!
    next_dec[0] = hold_dec
    assert cyc(SYMBOL, cfg, base + 24 * HOUR - HOUR)["status"] == "ok" and len(calls) == 3
