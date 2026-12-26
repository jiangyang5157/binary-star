"""Unit tests for v2 Audit Layer: AuditStore dedup, LIMIT maker fees, no_fill tracking & schema parity."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.audit.store import (
    dedup_actual_audits,
    dedup_llm_audits,
    is_filled_audit,
    load_llm_audits,
    split_filled_and_unfilled,
)
from src.dashboard.server import app
from src.execution.bar_simulator import simulate_selected
from src.execution.exit_policies import OneShotExitConfig
from src.pipeline.execution_outcome_audit import build_actual_payload
from src.stages.llm_outcome_audit import audit_symbol as audit_llm_symbol
from src.store import artifacts


def _bars(t0: int, ohlc: list[tuple[float, float, float, float]], step_ms: int = 900_000) -> list[dict]:
    return [
        {"open_time": t0 + i * step_ms, "open": o, "high": h, "low": l, "close": c, "volume": 100.0}
        for i, (o, h, l, c) in enumerate(ohlc)
    ]


def test_dedup_llm_and_actual_audits_prevent_double_counting():
    old = {
        "key": "k_old", "symbol": "BTCUSDT", "decision_ref": "llm_strategy_run:r1",
        "audit_params_hash": "aph_v1", "created_at": "2026-12-25T00:00:00+00:00",
        "outcome": {"pnl_r": 1.0, "filled": True, "exit_reason": "tp"},
    }
    new = {
        "key": "k_new", "symbol": "BTCUSDT", "decision_ref": "llm_strategy_run:r1",
        "audit_params_hash": "aph_v2", "created_at": "2026-12-26T00:00:00+00:00",
        "outcome": {"pnl_r": 1.4, "filled": True, "exit_reason": "tp"},
    }
    # Prefer active aph_v1 even if aph_v2 is newer
    d1 = dedup_llm_audits([old, new], preferred_aph_by_sym={"BTCUSDT": "aph_v1"})
    assert len(d1) == 1 and d1[0]["key"] == "k_old"
    # Without active preference, pick newest created_at
    d2 = dedup_llm_audits([old, new])
    assert len(d2) == 1 and d2[0]["key"] == "k_new"

    a_old = {"key": "a1", "symbol": "SOLUSDT", "execution_ref": "ex_1", "created_at": "2026-12-25T00:00:00+00:00"}
    a_new = {"key": "a2", "symbol": "SOLUSDT", "execution_ref": "ex_1", "created_at": "2026-12-26T00:00:00+00:00"}
    da = dedup_actual_audits([a_old, a_new])
    assert len(da) == 1 and da[0]["key"] == "a2"


def test_bar_simulator_uses_maker_fee_for_limit_and_taker_for_market():
    t0 = 1_760_000_000_000
    bars = _bars(t0, [
        (100.0, 100.5, 99.5, 100.0),
        (100.0, 100.2, 98.8, 99.5),   # touches limit 99.0
        (99.5, 105.0, 99.2, 104.5),   # hits TP 104.0
    ])
    cost_fdusd = {"sl_slippage_buffer": 0.0, "taker_fee_rate": 0.001, "maker_fee_rate": 0.0}
    sel_lim = {
        "side": "long",
        "order_intent": {
            "order_type": "limit", "entry": 99.0, "limit_price": 99.0,
            "stop_loss": 97.0, "take_profit": 104.0, "pending_timeout_min": 60,
        },
    }
    res_lim = simulate_selected("BTCUSDT", t0, sel_lim, bars, cost_fdusd, one_shot_cfg=OneShotExitConfig(enabled=False))
    assert res_lim["status"] == "resolved"
    # Entry fee = 0% maker, exit fee = 0.1% taker -> total fee = 0.001 * 99.0 = 0.099 (half of 2x taker!)
    assert res_lim["outcome"]["fee"] == pytest.approx(0.099, abs=1e-6)

    sel_mkt = {
        "side": "long",
        "order_intent": {"order_type": "market", "entry": 100.0, "stop_loss": 97.0, "take_profit": 104.0},
    }
    res_mkt = simulate_selected("BTCUSDT", t0, sel_mkt, bars, cost_fdusd, one_shot_cfg=OneShotExitConfig(enabled=False))
    assert res_mkt["status"] == "resolved"
    # Market pays full 2x taker = 0.002 * 100.0 = 0.2
    assert res_mkt["outcome"]["fee"] == pytest.approx(0.2, abs=1e-6)


def test_llm_outcome_audit_persists_expired_no_fill_and_excludes_from_performance_pnl(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = {"data": {"root": str(tmp_path), "profile": "15m_1h_m15"}}
    t0 = 1_760_000_000_000
    # 10 bars (2.5h): price stays 100..105 -> fills limit@100 (TP@104), NEVER fills expired limit@80 (valid 1h),
    # and does NOT expire still-waiting limit@80 (valid 24h)
    bars = _bars(t0, [(100.0, 100.5, 99.8, 100.0)] + [(100.0, 105.0, 99.5, 104.0)] * 9)
    hist_path = tmp_path / "BTCUSDT" / "history" / "15m.jsonl"
    hist_path.parent.mkdir(parents=True, exist_ok=True)
    hist_path.write_text("\n".join(json.dumps(b) for b in bars) + "\n", encoding="utf-8")

    run_dir = tmp_path / "BTCUSDT" / "llm_strategy_run"
    run_dir.mkdir(parents=True, exist_ok=True)

    def _write_run(rid: str, limit_px: float, vh: int, tp: float = 104.0, sl: float = 95.0):
        rec = {
            "schema": "llm_strategy_run/v1", "run_id": rid, "status": "ok", "symbol": "BTCUSDT",
            "decision_as_of_ms": t0 + 900_000, "observation_bar_open_ms": t0,
            "prompt_id": "llm_strategy_v1", "model": {"id": "gemini-flash-lite-latest"},
            "transport": {"kind": "live_loop", "mode": "live"},
            "light_gate": {"triggered": True, "reasons": ["fresh_macro_breakout"]},
            "hard_guard": {"allowed": True, "blocks": []},
            "input": {"reference_price": 100.0, "observation": {"regime": {"label": "trend_up"}}},
            "decision": {
                "action": "LIMIT", "reference_price": 100.0, "confidence": 0.7, "rationale": "test",
                "order": {"side": "long", "limit_price": limit_px, "stop_loss": sl, "take_profit": tp, "valid_for_hours": vh},
            },
        }
        (run_dir / f"20261226T000000Z_{rid}.json").write_text(json.dumps(rec), encoding="utf-8")

    _write_run("r_filled", 99.8, 2)
    _write_run("r_expired_nf", 80.0, 1, tp=90.0, sl=75.0)
    _write_run("r_still_wait", 80.0, 24, tp=90.0, sl=75.0)

    counts = audit_llm_symbol("BTCUSDT", cfg, write=True, log=False)
    assert counts["resolved"] == 1
    assert counts["no_fill"] == 1
    assert counts["pending"] == 1  # r_still_wait not expired yet -> not persisted

    all_auds = load_llm_audits(["BTCUSDT"], cfg, include_unfilled=True)
    filled, unfilled = split_filled_and_unfilled(all_auds)
    assert len(filled) == 1 and len(unfilled) == 1
    assert is_filled_audit(unfilled[0]) is False
    assert unfilled[0]["outcome"]["exit_reason"] == "no_fill"

    # Inject a stale duplicate aph artifact for r_filled -> dashboard must STILL count n=1!
    dup = dict(filled[0])
    dup["key"] = "stale_dup_key"
    dup["audit_params_hash"] = "stale_aph_000"
    dup["created_at"] = "2020-01-01T00:00:00+00:00"
    artifacts.write_artifact("llm_outcome_audit", "BTCUSDT", t0, "stale_dup_key", dup, cfg)

    client = TestClient(app)
    perf = client.get("/api/performance", params={"symbol": "BTCUSDT", "basis": "llm"}).json()
    assert perf["n"] == 1  # deduplicated AND excludes no_fill from PnL denominator!
    assert perf["no_fill_n"] == 1
    assert perf["limit_fill_rate"] == pytest.approx(0.5, abs=1e-4)

    aud = client.get("/api/audits", params={"symbol": "BTCUSDT", "basis": "llm"}).json()
    assert aud["total"] == 2  # 1 filled + 1 no_fill (stale duplicate deduped out)
    assert aud["counts"]["no_fill_n"] == 1
    assert aud["counts"]["limit_fill_rate"] == pytest.approx(0.5, abs=1e-4)


def test_actual_audit_schema_parity_with_llm_audit():
    t0 = 1_760_000_000_000
    bars = _bars(t0, [(100.0, 101.0, 99.5, 100.0), (100.0, 104.0, 99.8, 103.0)])
    run_rec = {
        "run_id": "r1",
        "decision_as_of_ms": t0,
        "light_gate": {"reasons": ["near_prior_day_va"]},
        "hard_guard": {"allowed": True, "blocks": []},
        "input": {"observation": {"regime": {"label": "range"}}},
        "decision": {"action": "LIMIT", "confidence": 0.68, "order": {"side": "long", "valid_for_hours": 12}},
        "model": {"id": "gemini-flash-lite-latest"},
        "prompt_id": "llm_strategy_v1",
    }
    st = {
        "execution_ref": "ex_parity",
        "submitted": {
            "ts": t0, "side": "LONG", "entry_ref": 100.0, "stop_loss": 98.0, "take_profit": 106.0,
            "qty": 1.0, "order_type": "limit", "mode": "live", "decision_ref": "llm_strategy_run:r1",
        },
        "filled": {"ts": t0 + 900_000, "price": 100.0, "qty": 1.0},
        "closed": {"ts": t0 + 900_000, "price": 103.0, "reason": "tp", "fee": 0.1, "bars_held": 1},
    }
    pay = build_actual_payload("BTCUSDT", st, {"sl_slippage_buffer": 0.0, "taker_fee_rate": 0.00075}, "aph", bars=bars, run_rec=run_rec)
    assert pay["attribution"]["gate_triggers"] == ["near_prior_day_va"]
    assert pay["attribution"]["regime"] == "range"
    assert pay["attribution"]["valid_for_hours"] == 12
    assert pay["hard_guard_allowed"] is True
    assert pay["outcome"]["mfe_r"] == pytest.approx(2.0, abs=1e-4)
    assert pay["config_fingerprint"] is not None
