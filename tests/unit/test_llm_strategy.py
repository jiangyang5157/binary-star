"""Tests for the read-only LLM single-run strategy layer."""
from __future__ import annotations

import copy
import json
import math

import pytest

from src.pipeline.llm_strategy import runner
from src.pipeline.llm_strategy import live_submit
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


def _account_context(risk_pct=1.0, cap_usdt=5000.0):
    return {"position": "flat", "open_orders": 0, "risk_pct": risk_pct,
            "cap_usdt": cap_usdt, "taker_fee_rate": 0.00075}


def _input(tmp_path):
    cfg = _write_klines(tmp_path)
    inp = build_llm_strategy_input(SYMBOL, _view(), _obs(), cfg,
                                   account_context=_account_context())
    return cfg, inp


def _limit(entry=99.0, sl=97.0, tp=103.0, vh=24, confidence=0.6):
    return {"reference_price": REF, "action": "LIMIT", "order": {
        "side": "long", "limit_price": entry, "stop_loss": sl, "take_profit": tp,
        "valid_for_hours": vh}, "confidence": confidence,
        "rationale": "Uses levels.nearest_support and range_24h q50."}


def test_input_contract_units_hash_and_timing(tmp_path):
    cfg, inp = _input(tmp_path)
    assert inp["schema"] == "llm_strategy_input/v1"
    assert inp["decision_as_of_ms"] == inp["information_cutoff_ms"] == CUTOFF
    assert inp["observation_bar_open_ms"] == CUTOFF - M
    assert inp["reference_price"] == REF
    assert inp["account_context"]["position"] == "flat"
    assert inp["account_context"]["risk_pct"] == 1.0 and inp["account_context"]["cap_usdt"] == 5000.0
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
        build_llm_strategy_input(SYMBOL, view, _obs(), cfg, account_context=_account_context())


def test_validator_is_only_structural(tmp_path):
    cfg, inp = _input(tmp_path)
    ok = validate_proposal(_limit(), REF)
    assert ok["valid"] is True
    bad = _limit(entry=101.0)  # long limit above reference
    res = validate_proposal(bad, REF)
    assert res["valid"] is False and any("below" in e for e in res["errors"])
    extra = copy.deepcopy(_limit()); extra["unexpected"] = 1
    assert validate_proposal(extra, REF)["valid"] is False
    bad_conf = copy.deepcopy(_limit()); bad_conf["confidence"] = 50
    assert validate_proposal(bad_conf, REF)["valid"] is True
    missing_conf = copy.deepcopy(_limit()); missing_conf.pop("confidence")
    assert validate_proposal(missing_conf, REF)["valid"] is True
    # confidence is record-only: changing it must not change deterministic sizing
    low = size_proposal(SYMBOL, inp, _limit(confidence=0.1))
    high = size_proposal(SYMBOL, inp, _limit(confidence=0.9))
    assert low == high
    # no low-RR gate: tiny target but mechanically valid
    small = _limit(entry=99.0, sl=98.0, tp=99.1)
    assert validate_proposal(small, REF)["valid"] is True


def test_latest_and_list_run_use_decision_cutoff_not_import_mtime(tmp_path):
    import os
    import time

    cfg, _ = _input(tmp_path)
    d = runner._run_dir(SYMBOL, cfg)
    d.mkdir(parents=True, exist_ok=True)
    old = {"schema": "llm_strategy_run/v1", "run_id": "chat_old",
           "decision_as_of_ms": 1000, "created_at": "2026-12-24T07:00:00+00:00"}
    new = {"schema": "llm_strategy_run/v1", "run_id": "api_new",
           "decision_as_of_ms": 2000, "created_at": "2026-12-24T08:00:00+00:00"}
    old_path, new_path = d / "old.json", d / "new.json"
    old_path.write_text(json.dumps(old)); new_path.write_text(json.dumps(new))
    now = time.time()
    os.utime(new_path, (now, now))
    os.utime(old_path, (now + 100, now + 100))  # old decision imported later
    assert runner.read_latest_run(SYMBOL, cfg)["run_id"] == "api_new"
    assert [r["run_id"] for r in runner.list_runs(SYMBOL, cfg)] == ["chat_old", "api_new"]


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
    rec = runner.run_single_llm_strategy(SYMBOL, cfg, llm_call=fake_call, cap_usdt=5000.0)
    assert rec["status"] == "ok" and rec["validation"]["valid"] is True
    assert rec["decision"]["action"] == "LIMIT"
    assert rec["facts"]["rr_gross"] == pytest.approx(2.0)
    assert rec["sizing"]["feasible"] is True
    assert rec["request"]["messages"][0]["role"] == "system"
    assert rec["request"]["messages"][1]["role"] == "user"
    assert rec["response"]["raw_text"].startswith("{")
    assert len(calls) == 1
    again = runner.run_single_llm_strategy(SYMBOL, cfg, llm_call=fake_call, cap_usdt=5000.0)
    assert again["run_id"] == rec["run_id"] and len(calls) == 1
    assert runner.read_latest_run(SYMBOL, cfg)["run_id"] == rec["run_id"]


def test_runner_invalid_json_stays_invalid(tmp_path, monkeypatch):
    cfg, _ = _input(tmp_path)
    monkeypatch.setattr(runner, "prepare_run", lambda symbol, cfg: (_view(), _obs()))
    rec = runner.run_single_llm_strategy(SYMBOL, cfg, llm_call=lambda m, p: {"content": "not json"},
                                         cap_usdt=5000.0)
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
    assert 'id="ls-confirm"' in page and 'id="ls-live-submit"' not in page  # button is per-record
    order = [page.index('id="llm-strategy-run"'), page.index('id="forecast-viewer"'),
             page.index("Symbol（精度 / 最小下单量）")]
    assert order == sorted(order)
    assert '<select class="input" id="ls-symbol"></select>' in page
    assert '<select class="input" id="fv-symbol"></select>' in page
    nav_order = ["/overview", "/live", "/tools", "/decisions", "/audits",
                 "/performance", "/data", "/logs"]
    nav_pos = [page.index('data-nav="' + path + '"') for path in nav_order]
    assert nav_pos == sorted(nav_pos) and "Data & Config</a>" in page
    assert '<option value="chat_manual" selected>' in page
    assert 'id="ls-cap"' in page and 'data-no-spin="cap" value="500"' in page
    denied = c.post("/api/tools/llm-strategy/submit-live",
                    json={"symbol": "XAUTUSDT", "run_id": "not-used", "confirm": False})
    assert denied.status_code == 400 and "confirmation" in denied.json()["detail"]


def _live_record(tmp_path, decision=None, run_id="live_run_1"):
    cfg, inp = _input(tmp_path)
    dec = decision or _limit()
    return cfg, {
        "schema": runner.RUN_SCHEMA, "run_id": run_id, "symbol": SYMBOL,
        "decision_as_of_ms": CUTOFF, "decision": dec, "input": inp,
        "validation": validate_proposal(dec, REF),
    }


def test_live_view_stays_available_when_validation_warns(tmp_path):
    """The LLM's validation verdict is advisory; a numeric LIMIT still builds a ticket."""
    _, rec = _live_record(tmp_path, _limit(entry=101.0))  # long limit above reference: validator warning
    assert rec["validation"]["valid"] is False
    view, ticket = live_submit.build_live_view(rec, now_ms=CUTOFF + 60_000)
    assert view.intent.limit_price == 101.0
    assert ticket["limit_price"] == 101.0 and ticket["qty"] > 0
    assert view.reason_codes == ("validation_warning",)
    with pytest.raises(live_submit.LiveSubmitError, match="expired"):
        live_submit.build_live_view(rec, now_ms=CUTOFF + 25 * H)
    bad = copy.deepcopy(rec)
    bad["decision"]["order"]["stop_loss"] = 102.0
    with pytest.raises(live_submit.LiveSubmitError, match="execution contract"):
        live_submit.build_live_view(bad, now_ms=CUTOFF + 60_000)


def test_manual_decision_source_is_one_shot_and_time_aware(tmp_path):
    _, rec = _live_record(tmp_path)
    view, _ = live_submit.build_live_view(rec, now_ms=CUTOFF + 60_000)
    source = live_submit.ManualDecisionSource()
    assert source.latest(SYMBOL, as_of=view.ts) is None
    source.submit(view)
    assert source.latest(SYMBOL, as_of=view.ts - 1) is None
    assert source.latest(SYMBOL, as_of=view.ts) is view


class _FakeLiveLoop:
    def __init__(self):
        self.symbol = SYMBOL
        self.run_id = "live-test"
        self.cap_usdt = 5000.0
        self.llm_manual = True
        self.llm_manual_source = live_submit.ManualDecisionSource()

    def status(self):
        return {"running": True, "stopping": False, "pending": None,
                "position": None, "pending_order": None, "last_error": ""}


def _patch_live(monkeypatch, loop):
    monkeypatch.setattr(live_submit.live_loop_module, "live_available", lambda: True)
    monkeypatch.setattr(live_submit.live_loop_module, "get_live", lambda symbol: loop)


def test_submit_live_uses_existing_session_and_persists_confirmed_ticket(tmp_path, monkeypatch):
    cfg, rec = _live_record(tmp_path, _limit(entry=101.0), "run_with_warning")
    loop = _FakeLiveLoop()
    _patch_live(monkeypatch, loop)
    monkeypatch.setattr(live_submit, "load_system_config", lambda: cfg)
    monkeypatch.setattr(live_submit, "_wait_for_outcome",
                        lambda loop, ref, timeout=20: {"status": "pending", "order_id": "fake-oid", "execution_ref": "ex_fake"})
    sub = live_submit.submit_live_order(rec, now_ms=CUTOFF + 60_000)
    assert sub["status"] == "pending" and sub["user_confirmed"] is True
    assert sub["validation"]["valid"] is False
    assert sub["ticket"]["qty"] > 0 and sub["ticket"]["cap_usdt"] == 5000.0
    assert loop.llm_manual_source.latest(SYMBOL).intent.side == "LONG"
    assert live_submit.read_submission(SYMBOL, "run_with_warning", cfg)["run_id"] == "run_with_warning"
    with pytest.raises(live_submit.LiveSubmitError, match="already has a live submission"):
        live_submit.submit_live_order(rec, now_ms=CUTOFF + 60_000)


def test_submit_live_creates_manual_only_session_with_no_strategy_cycle(tmp_path, monkeypatch):
    cfg, rec = _live_record(tmp_path, run_id="run_new_session")
    captured = {}
    loop = _FakeLiveLoop()
    loop.llm_manual = False
    loop.llm_manual_source = None
    _patch_live(monkeypatch, None)
    def fake_start(symbol, **kw):
        captured.update(kw)
        captured["symbol"] = symbol
        loop.llm_manual_source = kw["decision_source"]
        return loop
    monkeypatch.setattr(live_submit.live_loop_module, "start_live", fake_start)
    monkeypatch.setattr(live_submit, "load_system_config", lambda: cfg)
    monkeypatch.setattr(live_submit, "_wait_for_outcome",
                        lambda loop, ref, timeout=20: {"status": "pending", "order_id": "fake-oid", "execution_ref": "ex_fake"})
    sub = live_submit.submit_live_order(rec, now_ms=CUTOFF + 60_000)
    assert sub["status"] == "pending" and captured["symbol"] == SYMBOL
    assert captured["cycle_fn"] is live_submit._noop_cycle
    assert isinstance(captured["decision_source"], live_submit.ManualDecisionSource)
    assert captured["cap_usdt"] == 5000.0 and captured["min_decision_ts"] == 0


def test_submit_live_requires_live_available_and_refuses_normal_strategy_session(tmp_path, monkeypatch):
    cfg, rec = _live_record(tmp_path, run_id="run_not_available")
    monkeypatch.setattr(live_submit.live_loop_module, "live_available", lambda: False)
    with pytest.raises(live_submit.LiveSubmitError, match="not configured"):
        live_submit.submit_live_order(rec, now_ms=CUTOFF + 60_000)
    monkeypatch.setattr(live_submit.live_loop_module, "live_available", lambda: True)
    loop = _FakeLiveLoop()
    loop.llm_manual = False
    monkeypatch.setattr(live_submit.live_loop_module, "get_live", lambda s: loop)
    with pytest.raises(live_submit.LiveSubmitError, match="normal live strategy session"):
        live_submit.submit_live_order(rec, now_ms=CUTOFF + 60_000)


def test_wait_for_outcome_does_not_treat_an_unowned_position_as_filled():
    class ExistingPositionLoop:
        symbol = SYMBOL

        def status(self):
            return {"pending": None, "pending_order": {}, "owner": None,
                    "position": {"side": "LONG", "qty": 0.015}, "last_error": ""}

    outcome = live_submit._wait_for_outcome(ExistingPositionLoop(), "not-ours", timeout=0.01)
    assert outcome["status"] == "queued"

    owner = live_submit.make_execution_ref(SYMBOL, "dec")

    class FilledLoop(ExistingPositionLoop):
        def status(self):
            return {"pending": None, "pending_order": {}, "owner": owner,
                    "position": {"side": "LONG", "qty": 0.01}, "last_error": ""}

    assert live_submit._wait_for_outcome(FilledLoop(), "dec", timeout=0.1)["status"] == "filled"


def test_submit_live_refuses_new_manual_session_blocked_by_orphan_position(tmp_path, monkeypatch):
    cfg, rec = _live_record(tmp_path, run_id="run_orphan_refused")
    loop = _FakeLiveLoop()
    loop.llm_manual = False
    loop.llm_manual_source = None

    class _OrphanLoop(_FakeLiveLoop):
        def status(self):
            st = super().status()
            st.update({"blocked": "orphan_position", "owner": None,
                       "position": {"side": "LONG", "qty": 0.015}})
            return st

    loop.__class__ = _OrphanLoop
    _patch_live(monkeypatch, None)
    stopped = []
    monkeypatch.setattr(live_submit.live_loop_module, "stop_live", lambda s: stopped.append(s))

    def fake_start(symbol, **kw):
        loop.llm_manual_source = kw["decision_source"]
        return loop

    monkeypatch.setattr(live_submit.live_loop_module, "start_live", fake_start)
    monkeypatch.setattr(live_submit, "load_system_config", lambda: cfg)
    with pytest.raises(live_submit.LiveSubmitError, match="orphan_position"):
        live_submit.submit_live_order(rec, now_ms=CUTOFF + 60_000)
    assert stopped == [SYMBOL]
    assert loop.llm_manual_source.latest(SYMBOL) is None
    assert live_submit.read_submission(SYMBOL, "run_orphan_refused", cfg) is None


def test_manual_source_enters_real_execution_runner_without_strategy_cycle(tmp_path, monkeypatch):
    """One fake-broker tick: manual source -> OrderIntent -> ExecutionRunner pending limit."""
    from src.execution.live_loop import LiveLoop
    from tests.unit.test_live_broker import FakeLiveBroker
    cfg, rec = _live_record(tmp_path, _limit(entry=101.0))
    view, ticket = live_submit.build_live_view(rec, now_ms=CUTOFF + 60_000)
    broker = FakeLiveBroker()
    source = live_submit.ManualDecisionSource()
    loop = LiveLoop(SYMBOL, cfg=cfg, broker=broker, decision_source=source,
                    cycle_fn=live_submit._noop_cycle, min_decision_ts=0, tick_seconds=1.0,
                    cap_usdt=5000.0, ledger_root=tmp_path)
    loop.tick(CUTOFF + 60_000)
    assert loop.status().get("pending") is None
    source.submit(view)
    loop.tick(CUTOFF + 62_000)
    st = loop.status()
    assert st["pending"] is not None
    po = st["pending_order"]
    assert po["decision_ref"] == view.decision_ref
    assert po["side"] == "LONG" and po["entry_ref"] == 101.0 and po["qty"] == ticket["qty"]
    assert po["stop_loss"] == 97.0 and po["take_profit"] == 103.0
    assert st["risk_pct_effective"] == pytest.approx(1.0)
    assert st["risk_base_usdt"] == 5000.0
