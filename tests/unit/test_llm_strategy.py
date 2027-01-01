"""Tests for the read-only LLM single-run strategy layer."""
from __future__ import annotations

import copy
import json
import math

import pytest

from src.pipeline.llm_strategy import runner
from src.pipeline.llm_strategy import live_submit
from src.pipeline.llm_strategy import otoco_submit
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
    from src.pipeline.llm_strategy.input import make_account_context
    return make_account_context(risk_pct, cap_usdt, symbol=SYMBOL)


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
    assert c.get("/api/tools/llm-strategy/latest", params={"symbol": "DOGEUSDT"}).status_code == 404
    assert c.post("/api/tools/llm-strategy/single-run", params={"symbol": "DOGEUSDT"}).status_code == 404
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
    assert 'id="ls-cap"' in page and 'data-no-spin="cap" value="1000"' in page
    assert "确认提交 Live LIMIT + OCO" in page
    js = c.get("/static/llm_strategy.js").text
    assert "提交 Live LIMIT + OCO" in js and "LIVE OTOCO available" in js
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


class _FakeOtocoClient:
    """No position methods: an unexpected get_position call would fail this test."""

    def __init__(self):
        self.calls = []
        self.cancel_calls = []
        self.order_list_id = 123
        self.working_order_id = 111
        self.list_order_status = "EXECUTING"
        self.orders = [{"symbol": SYMBOL, "orderId": self.working_order_id,
                        "status": "NEW", "executedQty": "0"}]

    def place_otoco_order_response(self, symbol, side, qty, entry_price, tp_price,
                                    sl_trigger_price, sl_limit_price):
        self.calls.append({"symbol": symbol, "side": side, "qty": qty,
                           "entry_price": entry_price, "tp_price": tp_price,
                           "sl_trigger_price": sl_trigger_price,
                           "sl_limit_price": sl_limit_price})
        return {"orderListId": self.order_list_id, "listOrderStatus": "EXECUTING",
                "orderReports": [{"orderId": self.working_order_id, "status": "NEW"}]}

    def get_margin_order_list(self, order_list_id):
        return {"orderListId": order_list_id, "listOrderStatus": self.list_order_status,
                "orders": self.orders}

    def get_margin_order(self, symbol, order_id):
        for row in self.orders:
            if str(row.get("orderId")) == str(order_id):
                return row
        return None

    def cancel_margin_order_list(self, symbol, order_list_id):
        self.cancel_calls.append((symbol, order_list_id))
        self.list_order_status = "ALL_DONE"
        return True


def _patch_otoco_context(monkeypatch, cfg):
    from pathlib import Path
    from src.store.paths import data_root_for
    monkeypatch.setattr(otoco_submit, "load_system_config", lambda: cfg)
    monkeypatch.setattr(otoco_submit.live_loop_module, "live_available", lambda: True)
    monkeypatch.setenv("BINARYSTAR_LOCK_DIR", str(Path(data_root_for(cfg)) / "_test_locks"))


def test_submit_otoco_uses_ticket_qty_without_position_precondition(tmp_path, monkeypatch):
    cfg, rec = _live_record(tmp_path, run_id="run_otoco")
    _, ticket = live_submit.build_live_view(rec, now_ms=CUTOFF + 60_000)
    _patch_otoco_context(monkeypatch, cfg)
    fake = _FakeOtocoClient()

    sub = otoco_submit.submit_otoco_order(rec, now_ms=CUTOFF + 60_000, client=fake)

    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call["side"] == "BUY" and call["qty"] == ticket["qty"]
    assert call["entry_price"] == ticket["limit_price"]
    assert call["tp_price"] == ticket["take_profit"] and call["sl_trigger_price"] == ticket["stop_loss"]
    assert sub["submission_kind"] == "otoco" and sub["status"] == "pending"
    assert sub["order_list_id"] == 123 and sub["working_order_id"] == 111
    assert sub["ticket"]["qty"] == ticket["qty"]
    assert live_submit.read_submission(SYMBOL, "run_otoco", cfg)["status"] == "pending"
    with pytest.raises(live_submit.LiveSubmitError, match="already has a live submission"):
        otoco_submit.submit_otoco_order(rec, now_ms=CUTOFF + 60_000, client=fake)
    assert len(fake.calls) == 1


def test_submit_otoco_allows_explicitly_retryable_rejected_submission(tmp_path, monkeypatch):
    cfg, rec = _live_record(tmp_path, run_id="run_retry")
    _patch_otoco_context(monkeypatch, cfg)
    fake = _FakeOtocoClient()
    first = otoco_submit.submit_otoco_order(rec, now_ms=CUTOFF + 60_000, client=fake)
    first.update({"status": "rejected", "retryable": True,
                  "error": "no order sent: old orphan guard"})
    live_submit.write_submission(SYMBOL, "run_retry", first, cfg)
    assert otoco_submit.is_retryable_rejected(first) is True

    again = otoco_submit.submit_otoco_order(rec, now_ms=CUTOFF + 60_000, client=fake)
    assert again["status"] == "pending" and len(fake.calls) == 2
    assert again["retried_from"]["status"] == "rejected"
    stored = live_submit.read_submission(SYMBOL, "run_retry", cfg)
    assert stored["status"] == "pending" and "retryable" not in stored


def test_otoco_params_use_same_ticket_qty_for_entry_and_oco():
    from src.infrastructure.binance.margin_client import BinanceMarginClient

    class _Transport:
        def __init__(self):
            self.params = None

        def sign_request(self, method, path, params):
            self.params = (method, path, params)
            return {"orderListId": 5}

    transport = _Transport()
    client = object.__new__(BinanceMarginClient)
    client.client = transport
    client._get_precisions = lambda symbol: (8, 2, 0)
    resp = client.place_otoco_order_response("BTCUSDT", "BUY", 0.0083, 47500.0, 48800.0, 46850.0, 46840.0)
    assert resp["orderListId"] == 5
    method, path, p = transport.params
    assert (method, path) == ("POST", "/sapi/v1/margin/order/otoco")
    assert p["workingType"] == "LIMIT" and p["workingSide"] == "BUY"
    assert p["workingQuantity"] == p["pendingQuantity"] == 0.0083
    assert p["pendingAboveType"] == "LIMIT_MAKER"
    assert p["pendingBelowType"] == "STOP_LOSS_LIMIT"
    assert p["sideEffectType"] == "AUTO_BORROW_REPAY"

    # Entry limit rounding is conservative: BUY floors, SELL ceils (never pays worse price).
    client._get_precisions = lambda symbol: (4, 1, 0)
    client.place_otoco_order_response("BTCUSDT", "BUY", 0.01, 47500.19, 48800.0, 46850.0, 46840.0)
    assert transport.params[2]["workingPrice"] == 47500.1
    client.place_otoco_order_response("BTCUSDT", "SELL", 0.01, 47500.11, 46000.0, 48000.0, 48010.0)
    assert transport.params[2]["workingPrice"] == 47500.2


def test_otoco_refresh_tracks_fill_and_oco_close(tmp_path):
    fake = _FakeOtocoClient()
    sub = {"submission_kind": "otoco", "symbol": SYMBOL, "run_id": "r",
           "status": "pending", "order_list_id": 123, "working_order_id": 111,
           "ticket": {"qty": 0.0083, "valid_until_ms": CUTOFF + 24 * H}}
    fake.orders[0].update({"status": "NEW", "executedQty": "0"})
    otoco_submit.refresh_otoco_order(sub, client=fake, now_ms=CUTOFF + 60_000)
    assert sub["status"] == "pending"

    fake.orders[0].update({"status": "FILLED", "executedQty": "0.0083",
                           "cummulativeQuoteQty": "394.25"})
    fake.orders.append({"orderId": 222, "status": "NEW"})
    otoco_submit.refresh_otoco_order(sub, client=fake, now_ms=CUTOFF + 60_000)
    assert sub["status"] == "filled" and sub["filled_avg_price"] == pytest.approx(47500.0, abs=0.01)

    fake.orders[1].update({"status": "FILLED", "price": "46840.0",
                           "executedQty": "0.0083", "cummulativeQuoteQty": "388.855"})
    fake.list_order_status = "ALL_DONE"
    otoco_submit.refresh_otoco_order(sub, client=fake, now_ms=CUTOFF + 60_000)
    assert sub["status"] == "closed"
    # Uses actual fill average (cummulativeQuoteQty / executedQty), not limit price 46840
    assert sub["exit_price"] == pytest.approx(388.855 / 0.0083, rel=1e-6)


def test_otoco_order_ids_deduplicated_and_manual_oco_cancel_is_terminal():
    assert otoco_submit._order_ids_from_response({
        "orderReports": [{"orderId": 111}],
        "orders": [{"orderId": 111}, {"orderId": 222}],
    }) == [111, 222]

    fake = _FakeOtocoClient()
    fake.orders = [
        {"symbol": SYMBOL, "orderId": 111, "status": "FILLED", "executedQty": "0.01", "cummulativeQuoteQty": "475.0"},
        {"symbol": SYMBOL, "orderId": 222, "status": "CANCELED"},
        {"symbol": SYMBOL, "orderId": 333, "status": "CANCELED"},
    ]
    fake.list_order_status = "ALL_DONE"
    sub = {"submission_kind": "otoco", "symbol": SYMBOL, "run_id": "r_cancel",
           "status": "filled", "order_list_id": 123, "working_order_id": 111,
           "ticket": {"qty": 0.01, "valid_until_ms": CUTOFF + 24 * H}}
    otoco_submit.refresh_otoco_order(sub, client=fake, now_ms=CUTOFF + 60_000)
    assert sub["status"] == "oco_cancelled"
    assert sub["status"] in otoco_submit.TERMINAL_STATUSES
    assert "warning" in sub


def test_otoco_expiry_cancels_unfilled_order_list():
    fake = _FakeOtocoClient()
    sub = {"submission_kind": "otoco", "symbol": SYMBOL, "run_id": "r",
           "status": "pending", "order_list_id": 123, "working_order_id": 111,
           "ticket": {"qty": 0.0083, "valid_until_ms": 1000}}
    otoco_submit.refresh_otoco_order(sub, client=fake, now_ms=2000)
    assert sub["status"] == "cancelled" and sub["cancel_reason"] == "expired"
    assert fake.cancel_calls == [(SYMBOL, 123)]


class _FakeHttpResp:
    def __init__(self, status_code: int, payload=None, text: str = ""):
        self.status_code = status_code
        self._payload = payload
        self.text = text or (json.dumps(payload) if payload is not None else "")

    def json(self):
        return self._payload


class _FakeHttpSession:
    def __init__(self, resp: _FakeHttpResp):
        self.resp = resp
        self.calls = []

    def post(self, url, *, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return self.resp


def test_gemini_client_happy_path_and_thought_separation():
    from src.pipeline.llm_strategy.client import call_gemini, call_llm, infer_provider

    assert infer_provider({"model": "gemini-2.5-flash"}) == "gemini"
    assert infer_provider({"model": "deepseek-flash"}) == "deepseek"
    assert infer_provider({"provider": "gemini", "model": "custom"}) == "gemini"

    resp_body = {
        "responseId": "gem_resp_1",
        "candidates": [{
            "finishReason": "STOP",
            "content": {
                "role": "model",
                "parts": [
                    {"text": "thinking step...", "thought": True},
                    {"text": json.dumps({"action": "HOLD", "confidence": 0.4, "rationale": "chop"})},
                ],
            },
        }],
        "usageMetadata": {
            "promptTokenCount": 1200,
            "candidatesTokenCount": 40,
            "thoughtsTokenCount": 300,
            "totalTokenCount": 1540,
        },
    }
    sess = _FakeHttpSession(_FakeHttpResp(200, resp_body))
    msgs = [{"role": "system", "content": "sys prompt"}, {"role": "user", "content": "user json"}]
    out = call_llm(
        msgs,
        {"model": "gemini-2.5-flash", "temperature": 0.0, "max_tokens": 4096, "thinking": "enabled"},
        api_key="test-key-never-in-url",
        session=sess,
    )
    assert len(sess.calls) == 1
    c = sess.calls[0]
    assert c["url"].endswith("/models/gemini-2.5-flash:generateContent")
    assert "test-key" not in c["url"]
    assert c["headers"]["x-goog-api-key"] == "test-key-never-in-url"
    assert c["json"]["systemInstruction"]["parts"][0]["text"] == "sys prompt"
    assert c["json"]["generationConfig"]["responseMimeType"] == "application/json"
    assert c["json"]["generationConfig"]["thinkingConfig"] == {"includeThoughts": True}
    assert json.loads(out["content"])["action"] == "HOLD"
    assert out["reasoning_content"] == "thinking step..."
    assert out["usage"]["prompt_tokens"] == 1200
    assert out["usage"]["thoughts_tokens"] == 300
    assert out["finish_reason"] == "STOP"


def test_gemini_client_429_raises_rate_limit_error():
    from src.pipeline.llm_strategy.client import LLMClientError, LLMRateLimitError, call_gemini

    sess = _FakeHttpSession(_FakeHttpResp(429, text='{"error":{"code":429,"status":"RESOURCE_EXHAUSTED"}}'))
    with pytest.raises(LLMRateLimitError) as exc_info:
        call_gemini(
            [{"role": "user", "content": "hi"}],
            {"model": "gemini-2.5-flash"},
            api_key="k",
            session=sess,
        )
    assert isinstance(exc_info.value, LLMClientError)
    assert exc_info.value.is_rate_limit is True
    assert exc_info.value.status_code == 429


def test_gemini_client_503_retries_once_then_succeeds():
    from src.pipeline.llm_strategy.client import call_gemini

    ok_body = {
        "candidates": [{
            "finishReason": "STOP",
            "content": {"role": "model", "parts": [{"text": '{"action":"HOLD"}'}]},
        }],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5},
    }

    class _SeqSession:
        def __init__(self, resps):
            self.resps = list(resps)
            self.calls = 0

        def post(self, url, *, headers=None, json=None, timeout=None):
            r = self.resps[self.calls]
            self.calls += 1
            return r

    sess = _SeqSession([_FakeHttpResp(503, text="high demand"), _FakeHttpResp(200, ok_body)])
    out = call_gemini(
        [{"role": "user", "content": "hi"}],
        {"model": "gemini-flash-lite-latest", "retry_503_delay_seconds": 0.0},
        api_key="k",
        session=sess,
    )
    assert sess.calls == 2
    assert json.loads(out["content"])["action"] == "HOLD"


def test_llm_decision_source_and_live_cycle_precheck(tmp_path):
    from src.pipeline.llm_strategy.live_decision import LLMLiveCycle, LLMDecisionSource, record_to_decision_view

    cfg, inp = _input(tmp_path)
    # 1) Valid LIMIT passing hard-guard -> enter with OrderIntent(order_type='limit')
    rec = {
        "schema": runner.RUN_SCHEMA, "run_id": "r_ok", "created_at": "2026-12-25T00:00:00Z",
        "symbol": SYMBOL, "decision_as_of_ms": CUTOFF, "model": {"id": "gemini-flash-lite-latest"},
        "prompt_id": "llm_strategy_v1", "input": inp,
    }
    runner.finalize_model_response(SYMBOL, rec, json.dumps(_limit(entry=99.0, sl=97.0, tp=103.0, vh=12)))
    v = record_to_decision_view(rec)
    assert v is not None and v.action == "enter" and v.intent is not None
    assert v.intent.order_type == "limit" and v.intent.limit_price == 99.0
    assert v.intent.pending_timeout_min == 720

    # 2) Tight stop with fee_r > 0.25 -> blocked by hard-guard -> hold
    rec_tight = copy.deepcopy(rec)
    rec_tight["run_id"] = "r_tight"
    runner.finalize_model_response(SYMBOL, rec_tight, json.dumps(_limit(entry=99.8, sl=99.5, tp=101.0, vh=12)))
    v_tight = record_to_decision_view(rec_tight)
    assert v_tight is not None and v_tight.action == "hold" and v_tight.intent is None
    assert any("hard_guard:fee_r_above_max" in rc for rc in v_tight.reason_codes)

    # 3) Persisted run lookup via LLMDecisionSource: Tools runs are never auto-executed
    rec_tools = copy.deepcopy(rec)
    rec_tools["run_id"] = "r_tools"
    rec_tools["transport"] = {"kind": "api"}
    runner._write_record(SYMBOL, cfg, rec_tools)
    src = LLMDecisionSource(cfg)
    assert src.latest(SYMBOL, as_of=CUTOFF - M) is None
    rec["transport"] = {"kind": "live_loop"}
    runner._write_record(SYMBOL, cfg, rec)
    # Canonical bar_ts alignment: decision at cutoff=CUTOFF is visible immediately at as_of=CUTOFF - 15m
    v_latest = src.latest(SYMBOL, as_of=CUTOFF - M)
    assert v_latest is not None and v_latest.decision_ref == "llm_strategy_run:r_ok"
    assert v_latest.ts == CUTOFF - M

    # 4) LLMLiveCycle refreshes history even while open (so PaperBroker gets bars),
    #    and skips Observation / LightGate / LLM while position is open.
    import src.store.history as hist_mod
    import src.stages.observation as obs_mod
    orig_eh = hist_mod.ensure_history
    orig_eo = obs_mod.ensure_observation
    called = {"hist": 0, "llm": 0}
    try:
        hist_mod.ensure_history = lambda *a, **kw: called.__setitem__("hist", called["hist"] + 1) or {"fetched": 0}
        obs_mod.ensure_observation = lambda *a, **kw: _obs()  # no ATR pct -> LightGateResult(triggered=False)
        cyc = LLMLiveCycle(
            has_open_position_fn=lambda: True,
            llm_call=lambda m, p: called.__setitem__("llm", called["llm"] + 1) or {},
        )
        out = cyc(SYMBOL, cfg, CUTOFF - M)
        assert out["skipped"] == "open_position"
        assert called["hist"] == 1 and called["llm"] == 0

        # 5) Restart-seeded cooldown skips same/within-4h cutoff; after 4h evaluates LightGateResult cleanly
        cyc2 = LLMLiveCycle(has_open_position_fn=lambda: False)
        assert cyc2(SYMBOL, cfg, CUTOFF - M)["skipped"] == "light_gate_cooldown"
        out2 = cyc2(SYMBOL, cfg, CUTOFF + 4 * H - M)
        assert out2["skipped"] == "light_gate"
        assert isinstance(out2["gate"], dict) and out2["gate"]["triggered"] is False
    finally:
        hist_mod.ensure_history = orig_eh
        obs_mod.ensure_observation = orig_eo


def test_runner_does_not_cache_provider_error_records(tmp_path, monkeypatch):
    cfg, _ = _input(tmp_path)
    monkeypatch.setattr(runner, "prepare_run", lambda symbol, cfg: (_view(), _obs()))
    attempts = {"n": 0}

    def flaky_call(messages, params):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("HTTP 503 temporary")
        return {"content": json.dumps(_limit()), "finish_reason": "STOP", "usage": {}, "latency_ms": 5}

    r1 = runner.run_single_llm_strategy(SYMBOL, cfg, llm_call=flaky_call, cap_usdt=5000.0)
    assert r1["status"] == "error" and attempts["n"] == 1
    r2 = runner.run_single_llm_strategy(SYMBOL, cfg, llm_call=flaky_call, cap_usdt=5000.0)
    assert r2["status"] == "ok" and attempts["n"] == 2


def test_market_action_validation_facts_sizing_and_htf_context(tmp_path):
    from src.pipeline.llm_strategy.input import make_account_context
    from src.pipeline.llm_strategy.live_decision import record_to_decision_view

    acct = make_account_context(1.0, 500.0)
    assert acct["round_trip_fee_pct"] == pytest.approx(2.0 * acct["taker_fee_rate"] * 100.0, rel=1e-4)

    cfg, inp = _input(tmp_path)
    # 48 x 1h bars -> 12 x 4h synthesized higher-timeframe bars
    htf = inp.get("higher_timeframe")
    assert htf is not None and htf["multiplier_of_macro"] == 4 and htf["bar_minutes"] == 240
    assert htf["trend_alignment"] in ("bullish", "bearish", "mixed")

    mkt = {
        "reference_price": REF,
        "action": "MARKET",
        "order": {"side": "short", "stop_loss": 103.0, "take_profit": 94.0},
        "confidence": 0.7,
        "rationale": "Strong breakdown aligned with higher_timeframe.",
    }
    val = validate_proposal(mkt, REF)
    assert val["valid"] is True and val["errors"] == []
    facts = compute_facts(inp, mkt)
    assert facts["applicable"] is True and facts["rr_gross"] == pytest.approx(2.0)
    assert facts["entry_distance_from_reference_pct"] == 0.0
    sz = size_proposal(SYMBOL, inp, mkt)
    assert sz["feasible"] is True and sz["qty"] > 0

    rec = {
        "schema": runner.RUN_SCHEMA, "run_id": "r_mkt", "created_at": "2026-12-25T00:00:00Z",
        "symbol": SYMBOL, "decision_as_of_ms": CUTOFF, "model": {"id": "gemini-flash-lite-latest"},
        "prompt_id": "llm_strategy_v1", "input": inp, "transport": {"kind": "live_loop"},
    }
    runner.finalize_model_response(SYMBOL, rec, json.dumps(mkt))
    v = record_to_decision_view(rec)
    assert v is not None and v.action == "enter" and v.intent is not None
    assert v.intent.order_type == "market" and v.intent.limit_price is None
    assert v.intent.side == "SHORT" and v.intent.stop_loss == 103.0 and v.intent.take_profit == 94.0
