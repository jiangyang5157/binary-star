"""Regression tests for Track 1 Data Pipeline, Storage, Audit, Evolution & GC hardening."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path

import pytest

from scripts import data_gc, ops_daily_digest
from src.audit import store as audit_store
from src.evolution.applier import apply_proposal, list_generations, rollback_generation
from src.evolution.proposals import generate_proposals
from src.evolution.telemetry import utc_session_label
from src.execution.ledger import ExecutionLedger
from src.pipeline.execution_outcome_audit import actual_audit_payloads
from src.pipeline.forecast import ondemand as fc_ondemand
from src.pipeline.forecast.backends import FakeBackend
from src.pipeline.llm_strategy import chat as llm_chat
from src.pipeline.llm_strategy import input as llm_input
from src.pipeline.llm_strategy import runner as llm_runner
from src.pipeline.llm_strategy import validation as llm_val
from src.pipeline.observation.builder import _session as obs_session
from src.stages import execution_outcome_audit as actual_stage
from src.stages import observation as obs_stage
from src.store import artifacts, history, io as store_io, paths


def _make_bars(start_ms: int, n: int, step_ms: int = 900_000, price: float = 100.0) -> list[dict]:
    return [
        {
            "open_time": start_ms + i * step_ms,
            "open": price,
            "high": price + 2.0,
            "low": price - 2.0,
            "close": price + 0.5,
            "volume": 100.0,
            "close_time": start_ms + (i + 1) * step_ms - 1,
        }
        for i in range(n)
    ]


# ── Item 1 [P0]: Paper Live audit isolation when DATA_ROOT env var is set ──
def test_paper_live_audit_isolation_when_data_root_env_set(tmp_path: Path, monkeypatch):
    live_root = tmp_path / "live_root"
    paper_root = live_root / "paper_live"
    live_root.mkdir()
    paper_root.mkdir()

    # Explicitly set DATA_ROOT env var — previously this broke write_cfg override!
    monkeypatch.setenv("DATA_ROOT", str(live_root))
    cfg = {"data": {"root": str(live_root), "profile": "15m_1h_m15"}}
    t0 = 1_760_000_000_000

    # Explicit root= overrides DATA_ROOT env var on path/write/load helpers
    p = artifacts.artifact_path("execution_outcome_audit", "BTCUSDT", t0, "k1", cfg, root=paper_root)
    assert str(p).startswith(str(paper_root))
    assert not str(p).startswith(str(live_root / "BTCUSDT"))

    # Seed a closed Paper Live trade in paper_root ledger
    led = ExecutionLedger("BTCUSDT", root=paper_root)
    led.append({
        "type": "submitted", "execution_ref": "ex_paper_1", "owner": "ex_paper_1",
        "symbol": "BTCUSDT", "ts": t0, "decision_ref": "llm_strategy_run:rp1",
        "source_stage": "llm_strategy_run", "release": "llm_strategy_v1", "strategy": "gemini",
        "priority": 10, "side": "LONG", "order_type": "market", "entry_ref": 100.0,
        "stop_loss": 98.0, "take_profit": 106.0, "risk_pct": 1.0, "qty": 1.0, "mode": "paper",
    })
    led.record_filled("ex_paper_1", ts=t0 + 900_000, price=100.0, qty=1.0)
    led.record_closed("ex_paper_1", ts=t0 + 1_800_000, price=104.0, qty=1.0, reason="tp", fee=0.1, bars_held=1)

    st = actual_stage.audit_symbol("BTCUSDT", cfg, write=True, ledger_root=paper_root)
    assert st["written"] == 1 and st["failed"] == 0

    # Paper audit MUST live under paper_root and MUST NOT contaminate live_root
    paper_files = list((paper_root / "BTCUSDT" / "execution_outcome_audit").glob("*.json"))
    live_dir = live_root / "BTCUSDT" / "execution_outcome_audit"
    live_files = list(live_dir.glob("*.json")) if live_dir.exists() else []
    assert len(paper_files) == 1
    assert live_files == []

    # Second run reuses from paper_root
    st2 = actual_stage.audit_symbol("BTCUSDT", cfg, write=True, ledger_root=paper_root)
    assert st2["reused"] == 1 and st2["written"] == 0


# ── Item 2 [P1]: ops_daily_digest deduplicates multi-aph execution_outcome_audit ──
def test_ops_daily_digest_dedupes_multi_aph_audits_and_excludes_unfilled():
    now_ms = 1_760_100_000_000
    a_v1 = {
        "key": "k_old", "symbol": "BTCUSDT", "execution_ref": "ex_dup",
        "created_at": "2026-12-25T00:00:00+00:00",
        "outcome": {"filled": True, "mode": "live", "exit_ts": now_ms, "pnl_r": 1.0, "qty": 1.0, "net": 10.0, "exit_reason": "tp"},
    }
    a_v2 = {
        "key": "k_new", "symbol": "BTCUSDT", "execution_ref": "ex_dup",
        "created_at": "2026-12-26T00:00:00+00:00",
        "outcome": {"filled": True, "mode": "live", "exit_ts": now_ms, "pnl_r": 1.5, "qty": 1.0, "net": 15.0, "exit_reason": "tp"},
    }
    no_fill = {
        "key": "k_nf", "symbol": "BTCUSDT", "execution_ref": "ex_nf",
        "created_at": "2026-12-26T01:00:00+00:00",
        "outcome": {"filled": False, "mode": "live", "exit_ts": now_ms, "pnl_r": None, "exit_reason": "no_fill"},
    }
    paper = {
        "key": "k_p", "symbol": "BTCUSDT", "execution_ref": "ex_p",
        "created_at": "2026-12-26T01:00:00+00:00",
        "outcome": {"filled": True, "mode": "paper", "exit_ts": now_ms, "pnl_r": 2.0, "qty": 1.0, "net": 20.0, "exit_reason": "tp"},
    }
    summary = ops_daily_digest._summarize_actual_audits([a_v1, a_v2, no_fill, paper], since_ms=now_ms - 10_000)
    assert summary["n"] == 1
    assert summary["net_r"] == pytest.approx(1.5, abs=1e-4)
    assert summary["net_usd"] == pytest.approx(15.0, abs=1e-4)
    assert summary["tp_n"] == 1


# ── Item 3 [P1]: Leaked loop variable {trig} fixed to {trig_name} ──
def test_proposals_disable_gate_uses_trig_name_not_numeric_trig():
    t0 = 1_760_000_000_000
    # Losing trades solely triggered by vol_expansion + winning trade triggered by fresh_macro_breakout
    bars = [
        {"open_time": t0, "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0, "volume": 100.0},
        {"open_time": t0 + 900_000, "open": 100.0, "high": 100.2, "low": 97.0, "close": 97.5, "volume": 100.0},
        {"open_time": t0 + 1_800_000, "open": 97.5, "high": 105.0, "low": 97.0, "close": 104.5, "volume": 100.0},
    ]
    llm_runs = []
    for i in range(4):
        llm_runs.append({
            "schema": "llm_strategy_run/v1", "run_id": f"bad_{i}", "status": "ok", "symbol": "BTCUSDT",
            "decision_as_of_ms": t0 + 900_000, "observation_bar_open_ms": t0,
            "light_gate": {"triggered": True, "reasons": ["vol_expansion"]},
            "hard_guard": {"allowed": True, "blocks": []},
            "decision": {
                "action": "MARKET", "reference_price": 100.0, "rationale": "bad",
                "order": {"side": "long", "stop_loss": 98.0, "take_profit": 104.0},
            },
        })
    llm_runs.append({
        "schema": "llm_strategy_run/v1", "run_id": "good_1", "status": "ok", "symbol": "BTCUSDT",
        "decision_as_of_ms": t0 + 900_000, "observation_bar_open_ms": t0,
        "light_gate": {"triggered": True, "reasons": ["fresh_macro_breakout"]},
        "hard_guard": {"allowed": True, "blocks": []},
        "decision": {
            "action": "MARKET", "reference_price": 100.0, "rationale": "good",
            "order": {"side": "short", "stop_loss": 102.0, "take_profit": 98.0},
        },
    })
    snap = {
        "min_sample_n": 15,
        "_internal": {"llm_runs": llm_runs, "bars_by_sym": {"BTCUSDT": bars}},
    }
    props = generate_proposals(snap, {"data": {"profile": "15m_1h_m15"}}, min_delta_r=0.5)
    gate_props = [p for p in props if p["id"].startswith("L1_disable_gate_")]
    assert gate_props, f"expected gate disable proposal, got {props}"
    gp = gate_props[0]
    assert gp["id"] == "L1_disable_gate_vol_expansion"
    assert "`vol_expansion`" in gp["title"]
    assert "`vol_expansion`" in gp["rationale"]
    assert "1.4" not in gp["id"]


# ── Item 5 [P1]: data_gc per-spec floor inside flat forecast/<model>/ dir ──
def test_data_gc_forecast_enforces_per_spec_min_keep_floor(tmp_path: Path):
    now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    old_mtime = (now - timedelta(days=5)).timestamp()
    fc_dir = tmp_path / "forecast" / "timesfm3_mlx_research"
    fc_dir.mkdir(parents=True)

    active_btc = "btc_log_rv24_1h_t1024_h24_v1"
    paused_zec = "zec_log_rv24_1h_t1024_h24_v1"

    # BTC has 5 fresh files; ZEC (paused) has 4 expired files (>30d old)
    for i in range(5):
        p = fc_dir / f"{(now - timedelta(days=1 + i)).strftime('%Y%m%dT%H%M%SZ')}_btc{i}.json"
        p.write_text(json.dumps({"input_spec": {"id": active_btc}}), encoding="utf-8")
        os.utime(p, (old_mtime, old_mtime))
    for i in range(4):
        p = fc_dir / f"{(now - timedelta(days=40 + i)).strftime('%Y%m%dT%H%M%SZ')}_zec{i}.json"
        p.write_text(json.dumps({"input_spec": {"id": paused_zec}}), encoding="utf-8")
        os.utime(p, (old_mtime, old_mtime))

    res = data_gc.run_data_gc(
        tmp_path,
        keep_days=30,
        min_keep_per_dir=3,
        min_mtime_hours=24,
        prune_orphan_specs=True,
        categories=("forecast",),
        execute=True,
        active_specs={active_btc, paused_zec},
        now_ts=now.timestamp(),
    )
    # ZEC must retain 3 newest files (only 1 expired deleted), NOT be wiped to 0!
    assert res["categories"]["forecast"]["deleted_files"] == 1
    zec_remaining = [p for p in fc_dir.glob("*_zec*.json")]
    btc_remaining = [p for p in fc_dir.glob("*_btc*.json")]
    assert len(zec_remaining) == 3
    assert len(btc_remaining) == 5


# ── Item 6 [P2]: Cache load_paper_actual_audits + bounded start_ms on load_klines ──
def test_paper_actual_audits_cached_and_bounded_start_ms(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    audit_store.clear_paper_audit_cache()
    cfg = {"data": {"root": str(tmp_path), "profile": "15m_1h_m15"}}
    p_root = tmp_path / "paper_live"
    t0 = 1_760_000_000_000
    bars = _make_bars(t0 - 10 * 900_000, 30, step_ms=900_000)
    store_io.write_jsonl(paths.klines_path("BTCUSDT", "15m", cfg), bars)

    led = ExecutionLedger("BTCUSDT", root=p_root)
    led.append({
        "type": "submitted", "execution_ref": "ex_p1", "owner": "ex_p1",
        "symbol": "BTCUSDT", "ts": t0, "decision_ref": "llm_strategy_run:r1",
        "source_stage": "llm_strategy_run", "release": "llm_strategy_v1", "strategy": "gemini",
        "priority": 10, "side": "LONG", "order_type": "market", "entry_ref": 100.0,
        "stop_loss": 98.0, "take_profit": 106.0, "risk_pct": 1.0, "qty": 1.0, "mode": "paper",
    })
    led.record_filled("ex_p1", ts=t0 + 900_000, price=100.0, qty=1.0)
    led.record_closed("ex_p1", ts=t0 + 2 * 900_000, price=104.0, qty=1.0, reason="tp", fee=0.1, bars_held=1)

    kline_calls: list[dict] = []
    real_load_klines = audit_store.load_klines

    def spy_load_klines(sym, iv, c=None, start_ms=None, end_ms=None):
        kline_calls.append({"sym": sym, "iv": iv, "start_ms": start_ms, "end_ms": end_ms})
        return real_load_klines(sym, iv, c, start_ms=start_ms, end_ms=end_ms)

    monkeypatch.setattr(audit_store, "load_klines", spy_load_klines)

    # First call loads klines with bounded start_ms == fill_ts - bar_ms
    r1 = audit_store.load_paper_actual_audits(["BTCUSDT"], cfg)
    assert len(r1) == 1
    assert len(kline_calls) == 1
    assert kline_calls[0]["start_ms"] == t0

    # Mutating returned dict does not pollute cache
    r1[0]["outcome"]["pnl_r"] = -999.0

    # Second call hits cache -> 0 klines loads and clean copy
    r2 = audit_store.load_paper_actual_audits(["BTCUSDT"], cfg)
    assert len(kline_calls) == 1
    assert r2[0]["outcome"]["pnl_r"] > 0

    # Appending a second closed trade invalidates cache cleanly
    led.append({
        "type": "submitted", "execution_ref": "ex_p2", "owner": "ex_p2",
        "symbol": "BTCUSDT", "ts": t0 + 3 * 900_000, "decision_ref": "llm_strategy_run:r2",
        "source_stage": "llm_strategy_run", "release": "llm_strategy_v1", "strategy": "gemini",
        "priority": 10, "side": "LONG", "order_type": "market", "entry_ref": 100.0,
        "stop_loss": 98.0, "take_profit": 106.0, "risk_pct": 1.0, "qty": 1.0, "mode": "paper",
    })
    led.record_filled("ex_p2", ts=t0 + 4 * 900_000, price=100.0, qty=1.0)
    led.record_closed("ex_p2", ts=t0 + 5 * 900_000, price=102.0, qty=1.0, reason="manual", fee=0.1, bars_held=1)
    r3 = audit_store.load_paper_actual_audits(["BTCUSDT"], cfg)
    assert len(r3) == 2 and len(kline_calls) == 2

    # actual_audit_payloads also passes bounded start_ms to load_klines
    eoa_calls: list[dict] = []

    def spy_hist_load(sym, iv, c=None, start_ms=None, end_ms=None):
        eoa_calls.append({"start_ms": start_ms})
        return real_load_klines(sym, iv, c, start_ms=start_ms, end_ms=end_ms)

    monkeypatch.setattr(history, "load_klines", spy_hist_load)
    pays = actual_audit_payloads("BTCUSDT", root=p_root, cfg=cfg)
    assert len(pays) == 2
    assert eoa_calls and eoa_calls[0]["start_ms"] == t0
    audit_store.clear_paper_audit_cache()


def test_build_llm_strategy_input_passes_bounded_start_ms(tmp_path: Path, monkeypatch):
    cfg = {"data": {"root": str(tmp_path), "profile": "15m_1h_m15"}}
    cutoff = 1_760_000_000_000
    cutoff = (cutoff // 3_600_000) * 3_600_000
    bars_1h = _make_bars(cutoff - 420 * 3_600_000, 420, step_ms=3_600_000)
    bars_15m = _make_bars(cutoff - 60 * 900_000, 60, step_ms=900_000)
    store_io.write_jsonl(paths.klines_path("BTCUSDT", "1h", cfg), bars_1h)
    store_io.write_jsonl(paths.klines_path("BTCUSDT", "15m", cfg), bars_15m)

    calls: list[tuple[str, int | None, int | None]] = []
    real_lk = llm_input.load_klines

    def spy_lk(sym, iv, c=None, start_ms=None, end_ms=None):
        calls.append((iv, start_ms, end_ms))
        return real_lk(sym, iv, c, start_ms=start_ms, end_ms=end_ms)

    monkeypatch.setattr(llm_input, "load_klines", spy_lk)
    view = {
        "freshness": {"is_latest": True, "latest_1h_bar_ts_ms": cutoff - 3_600_000, "forecast_information_cutoff_ms": cutoff},
        "context": {"last_price": 100.5},
        "targets": [],
    }
    obs = {"ts": cutoff - 900_000, "key": "obs_k", "context": {"last_price": 100.5}}
    acct = llm_input.make_account_context(1.0, 5000.0, symbol="BTCUSDT")
    out = llm_input.build_llm_strategy_input("BTCUSDT", view, obs, cfg, include_forecast=False, account_context=acct)
    assert out["decision_as_of_ms"] == cutoff
    assert len(calls) == 2
    for iv, s_ms, e_ms in calls:
        assert s_ms is not None and s_ms > 0
        assert e_ms == cutoff


# ── Item 7a: ondemand trailing-window contiguity check ──
def test_ondemand_refresh_detects_interior_gap_even_with_1200_lines(tmp_path: Path, monkeypatch):
    cfg = {"data": {"root": str(tmp_path)}}
    start = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    # 1250 bars total, but remove 1 bar 100 hours before the end -> interior gap in last 1024 bars
    bars = [
        {"open_time": start + i * 3_600_000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 10.0}
        for i in range(1250)
        if i != 1150
    ]
    kp = paths.klines_path("XAUTUSDT", "1h", cfg)
    store_io.write_jsonl(kp, bars)
    now_ms = bars[-1]["open_time"] + 3_600_000

    seen_starts: list[int | None] = []

    def fake_ensure(symbol, cfg=None, start_ms=None, end_ms=None, **kwargs):
        seen_starts.append(start_ms)
        return {"symbol": symbol, "klines": {}, "derived": {}, "fetched": 0}

    monkeypatch.setattr("src.store.history.ensure_history", fake_ensure)
    fc_ondemand.refresh_latest(
        "XAUTUSDT", cfg, spec_ids=["xaut_log_range24_1h_t1024_h24_v1"],
        now_ms=now_ms, backend=FakeBackend(), fetch=True, write=False,
    )
    assert seen_starts == [now_ms - 60 * 86_400_000]

    # Now write contiguous 1250 bars -> start_ms should be None (tail-only fast path)
    bars_full = [
        {"open_time": start + i * 3_600_000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 10.0}
        for i in range(1250)
    ]
    store_io.write_jsonl(kp, bars_full)
    seen_starts.clear()
    fc_ondemand.refresh_latest(
        "XAUTUSDT", cfg, spec_ids=["xaut_log_range24_1h_t1024_h24_v1"],
        now_ms=now_ms, backend=FakeBackend(), fetch=True, write=False,
    )
    assert seen_starts == [None]


# ── Item 7b: window_at flags gaps cleanly in meta ──
def test_window_at_reports_contiguity_and_gaps(tmp_path: Path):
    cfg = {"data": {"root": str(tmp_path), "profile": "15m_1h_m15"}}
    ts = int(datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)
    micro = _make_bars(ts - 260 * 900_000, 261, step_ms=900_000)
    macro = _make_bars(ts - 360 * 3_600_000, 360, step_ms=3_600_000)
    store_io.write_jsonl(paths.klines_path("BTCUSDT", "15m", cfg), micro)
    store_io.write_jsonl(paths.klines_path("BTCUSDT", "1h", cfg), macro)

    w_ok = history.window_at("BTCUSDT", ts, cfg)
    assert w_ok is not None
    assert w_ok["meta"]["contiguous"] is True
    assert w_ok["meta"]["micro_gaps"] == 0 and w_ok["meta"]["macro_gaps"] == 0

    # Drop 2 interior micro bars (still > 240 total, ends at ts)
    micro_gapped = [b for idx, b in enumerate(micro) if idx not in (200, 201)]
    store_io.write_jsonl(paths.klines_path("BTCUSDT", "15m", cfg), micro_gapped)
    w_gap = history.window_at("BTCUSDT", ts, cfg)
    assert w_gap is not None
    assert w_gap["meta"]["contiguous"] is False
    assert w_gap["meta"]["micro_gaps"] == 1
    assert w_gap["meta"]["micro_missing_bars"] == 2


# ── Item 7c: NaN/Inf rejection in LLM parsing, validation & io writers ──
def test_nan_inf_rejected_in_llm_parser_validation_and_sanitized_in_io(tmp_path: Path):
    # io.py writers sanitize NaN/Inf to null (strict RFC 8259 JSON)
    jp = tmp_path / "nan.json"
    store_io.write_json(jp, {"a": float("nan"), "b": [float("inf"), -float("inf"), 1.5]})
    raw_txt = jp.read_text(encoding="utf-8")
    assert "NaN" not in raw_txt and "Infinity" not in raw_txt
    assert json.loads(raw_txt) == {"a": None, "b": [None, None, 1.5]}

    jlp = tmp_path / "nan.jsonl"
    store_io.write_jsonl(jlp, [{"x": float("nan")}])
    store_io.append_jsonl(jlp, [{"y": float("inf")}])
    assert "NaN" not in jlp.read_text(encoding="utf-8")
    assert "Infinity" not in jlp.read_text(encoding="utf-8")
    assert store_io.read_jsonl(jlp) == [{"x": None}, {"y": None}]

    # runner.finalize_model_response rejects NaN/Infinity via parse_constant
    rec = {"input": {"reference_price": 100.0}}
    out = llm_runner.finalize_model_response(
        "BTCUSDT", rec,
        '{"reference_price": 100.0, "action": "MARKET", "order": {"side": "long", "stop_loss": NaN, "take_profit": Infinity}, "rationale": "x"}',
    )
    assert out["status"] == "invalid"
    assert out["decision"] is None
    assert out["hard_guard"]["allowed"] is False

    # compute_facts and size_proposal reject non-finite floats
    inp = {
        "symbol": "BTCUSDT", "reference_price": 100.0,
        "account_context": {"risk_pct": 1.0, "cap_usdt": 5000.0},
    }
    bad_dec = {"action": "MARKET", "order": {"side": "long", "stop_loss": math.nan, "take_profit": 105.0}}
    with pytest.raises(ValueError, match="non-finite"):
        llm_val.compute_facts(inp, bad_dec)
    sz = llm_val.size_proposal("BTCUSDT", inp, bad_dec)
    assert sz is not None and sz["feasible"] is False


# ── Item 7d: fallback.base_url stripped in runner & chat persisted params ──
def test_runner_and_chat_strip_base_url_and_fallback(tmp_path: Path, monkeypatch):
    plan = {
        "input": {
            "decision_as_of_ms": 1_760_000_000_000,
            "information_cutoff_ms": 1_760_000_000_000,
            "provenance": {"input_hash": "ih", "observation_key": "ok", "forecast_keys": {}},
        },
        "messages": [{"role": "user", "content": "hi"}],
        "params": {
            "provider": "gemini",
            "model": "gemini-flash-lite-latest",
            "temperature": 0.0,
            "base_url": "https://secret-primary.example/v1",
            "fallback": {
                "enabled": True,
                "provider": "deepseek",
                "model": "deepseek-chat",
                "base_url": "https://secret-fallback.example/v1",
            },
        },
        "prompt_hash": "ph",
        "prompt_id": "llm_strategy_v1",
        "request_hash": "rh",
        "provenance": {"observation_key": "ok", "forecast_keys": {}},
    }
    rec = llm_runner.build_run_record("BTCUSDT", plan, run_id="r1")
    req_params = rec["request"]["params"]
    assert "base_url" not in req_params
    assert "fallback" not in req_params
    assert "secret-fallback" not in json.dumps(rec)

    cfg = {"data": {"root": str(tmp_path)}}
    monkeypatch.setattr(llm_runner, "build_call_plan", lambda *a, **k: plan)
    chat_req = llm_chat.prepare_chat_request("BTCUSDT", cfg, cap_usdt=1000.0)
    assert "base_url" not in chat_req["params"]
    assert "fallback" not in chat_req["params"]
    assert "secret-fallback" not in json.dumps(chat_req)


# ── Item 7e: observation.build_one passes cfg into active_profile(cfg) ──
def test_observation_build_one_passes_cfg_to_active_profile(tmp_path: Path, monkeypatch):
    from src.pipeline import profile as _profile

    seen_cfgs: list = []
    real_ap = _profile.active_profile

    def spy_ap(cfg=None, profile_id=None):
        seen_cfgs.append(cfg)
        return real_ap(cfg, profile_id=profile_id)

    monkeypatch.setattr(_profile, "active_profile", spy_ap)
    monkeypatch.setattr(obs_stage, "_plan", lambda *a, **k: {
        "window": {"micro": [], "macro": [], "derived": {}, "meta": {}},
        "klines_hash": "kh", "derived_hash": "dh", "extra_hash": "eh", "key": "ok1",
        "derived_all": {}, "peer_windows": {}, "obs_ver": "v1",
    })
    monkeypatch.setattr(obs_stage, "build_observation", lambda *a, **k: {"key": "ok1"})

    custom_cfg = {"data": {"root": str(tmp_path), "profile": "15m_1h_m15"}}
    obs_stage.build_one("BTCUSDT", 1_760_000_000_000, custom_cfg, {}, write=False)
    assert custom_cfg in seen_cfgs


# ── Item 7f: applier hex suffix, relative snapshot_file, backward-compat & tmp cleanup ──
def test_applier_unique_snap_id_relative_path_and_rollback_cleanup(tmp_path: Path, monkeypatch):
    proj = tmp_path / "repo"
    data = tmp_path / "data"
    (proj / "config" / "prompts").mkdir(parents=True)
    orig = "taker_fee_rate: 0.00075\none_shot_exit:\n  enabled: true\n  trigger_r: 1.0\n  partial_frac: 0.70\n  be_offset_r: 0.15\n  min_runner_tp_r: 2.0\n  min_notional_usdt: 10.0\n"
    (proj / "config" / "execution.yaml").write_text(orig, encoding="utf-8")
    (proj / "config" / "llm_strategy.yaml").write_text("schema: 1\n", encoding="utf-8")
    (proj / "config" / "instruments.yaml").write_text("symbols: {}\n", encoding="utf-8")
    (proj / "config" / "prompts" / "llm_strategy_v1.md").write_text("HOLD\n", encoding="utf-8")

    prop1 = {
        "id": "p1", "layer": "L3_EXIT", "status": "ready", "sample_n": 20, "min_sample_n": 15,
        "title": "t1", "target_file": "config/execution.yaml",
        "patches": [{"path": "one_shot_exit.trigger_r", "before": 1.0, "after": 1.2}],
    }
    prop2 = {
        "id": "p2", "layer": "L3_EXIT", "status": "ready", "sample_n": 20, "min_sample_n": 15,
        "title": "t2", "target_file": "config/execution.yaml",
        "patches": [{"path": "one_shot_exit.trigger_r", "before": 1.2, "after": 1.4}],
    }
    e1 = apply_proposal(prop1, execute=True, project_root=proj, data_root=data)
    e2 = apply_proposal(prop2, execute=True, project_root=proj, data_root=data)
    # Rapid back-to-back applies have distinct snap_ids (hex suffix) and relative snapshot_file
    assert e1["apply_id"] != e2["apply_id"]
    assert not Path(e1["snapshot_file"]).is_absolute()
    assert (data / e1["snapshot_file"]).is_file()

    # Rollback works with relative snapshot_file
    rb = rollback_generation(e1["apply_id"], execute=True, project_root=proj, data_root=data)
    assert rb["mode"] == "execute"
    assert (proj / "config" / "execution.yaml").read_text(encoding="utf-8") == orig

    # Backward compatibility: legacy absolute snapshot_file in generations.jsonl also rolls back cleanly
    gens = list_generations(data_root=data)
    abs_gen = dict(gens[0])
    abs_gen["apply_id"] = "apply_legacy_abs"
    abs_gen["snapshot_file"] = str((data / e1["snapshot_file"]).resolve())
    gen_file = data / "evolution" / "generations.jsonl"
    with gen_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(abs_gen) + "\n")
    rb_abs = rollback_generation("apply_legacy_abs", execute=True, project_root=proj, data_root=data)
    assert rb_abs["mode"] == "execute"

    # Rollback validation failure cleans up temp file (no .yaml.tmp left behind)
    from src.evolution import applier as applier_mod
    monkeypatch.setattr(applier_mod, "_validate_candidate_yaml", lambda *a, **k: (_ for _ in ()).throw(ValueError("bad yaml")))
    with pytest.raises(ValueError, match="bad yaml"):
        rollback_generation(e1["apply_id"], execute=True, project_root=proj, data_root=data)
    assert list((proj / "config").glob("*.yaml.tmp")) == []


# ── Item 7g: telemetry.utc_session_label aligned with observation/builder._session ──
def test_utc_session_label_matches_observation_builder_all_24_hours():
    base_day = datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc)
    for hour in range(24):
        ts_ms = int((base_day + timedelta(hours=hour)).timestamp() * 1000)
        # builder._session computes hour from ts + micro_ms (close_ms); passing ts_ms - 900_000 gives close_ms == ts_ms
        obs_lbl = obs_session(ts_ms - 900_000, 900_000)["session"]
        tel_lbl = utc_session_label(ts_ms)
        assert tel_lbl == obs_lbl, f"hour={hour}: telemetry={tel_lbl!r} != observation={obs_lbl!r}"
