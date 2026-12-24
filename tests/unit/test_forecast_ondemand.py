"""Test on-demand latest forecast refresh without an ML runtime."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from src.pipeline.forecast.backends import FakeBackend
from src.pipeline.forecast.ondemand import (
    latest_closed_bar_ts,
    refresh_latest,
    view_specs,
)
from src.store.paths import data_root_for, klines_path

SPEC_ID = "xaut_log_range24_1h_t1024_h24_v1"


def _bars(n=1100):
    start = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    return [
        {"open_time": start + i * 3_600_000, "open": 100 + i * 0.01,
         "high": 101 + i * 0.01, "low": 99 + i * 0.01, "close": 100 + i * 0.01,
         "volume": 2.0, "taker_buy_base": 1.2}
        for i in range(n)
    ]


def _write_bars(cfg, bars):
    p = klines_path("XAUTUSDT", "1h", cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(json.dumps(x) for x in bars) + "\n", encoding="utf-8")


def test_refresh_latest_reuses_snapshot_forecast_on_second_call(tmp_path):
    cfg = {"data": {"root": str(tmp_path)}}
    bars = _bars()
    _write_bars(cfg, bars)
    ts = latest_closed_bar_ts("XAUTUSDT", cfg, now_ms=bars[-1]["open_time"] + 3_600_000)
    assert ts == bars[-1]["open_time"]
    # A not-yet-closed last bar is not selected.
    assert latest_closed_bar_ts(
        "XAUTUSDT", cfg, now_ms=bars[-1]["open_time"] + 3_599_999
    ) == bars[-2]["open_time"]

    result = refresh_latest("XAUTUSDT", cfg, spec_ids=[SPEC_ID],
                            now_ms=bars[-1]["open_time"] + 3_600_000,
                            backend=FakeBackend())
    assert result["status"] == "ok"
    assert result["requested_ts_ms"] == ts
    assert result["built"] == 1 and result["reused"] == 0 and result["skipped"] == 0
    item = result["targets"][0]
    assert item["spec_id"] == SPEC_ID and item["forecast_key"]

    again = refresh_latest("XAUTUSDT", cfg, spec_ids=[SPEC_ID],
                           now_ms=bars[-1]["open_time"] + 3_600_000,
                           backend=FakeBackend())
    assert again["built"] == 0 and again["reused"] == 1


def test_view_specs_are_the_four_risk_targets():
    assert view_specs("XAUTUSDT") == [
        "xaut_log_range24_1h_t1024_h24_v1",
        "xaut_log_rv24_1h_t1024_h24_v1",
        "xaut_log_rv72_1h_t1024_h72_v1",
        "xaut_log_range72_1h_t1024_h72_v1",
    ]


def test_refresh_latest_rejects_cross_symbol_spec(tmp_path):
    cfg = {"data": {"root": str(tmp_path)}}
    with pytest.raises(ValueError, match="does not match"):
        refresh_latest(
            "XAUTUSDT", cfg, spec_ids=["btc_log_range24_1h_t1024_h24_v1"],
            backend=FakeBackend(), now_ms=1,
        )


def test_refresh_latest_can_pull_missing_history_first(tmp_path, monkeypatch):
    cfg = {"data": {"root": str(tmp_path)}}
    bars = _bars()
    now_ms = bars[-1]["open_time"] + 3_600_000
    calls = {}

    def fake_ensure_history(symbol, cfg=None, start_ms=None, end_ms=None, **kwargs):
        calls.update(symbol=symbol, start_ms=start_ms, end_ms=end_ms)
        _write_bars(cfg, bars)
        return {"symbol": symbol, "klines": {}, "derived": {}, "fetched": len(bars)}

    monkeypatch.setattr("src.store.history.ensure_history", fake_ensure_history)
    result = refresh_latest("XAUTUSDT", cfg, spec_ids=[SPEC_ID], now_ms=now_ms,
                            backend=FakeBackend(), fetch=True)
    assert calls["symbol"] == "XAUTUSDT" and calls["end_ms"] == now_ms
    assert calls["start_ms"] == now_ms - 60 * 86_400_000
    assert result["status"] == "ok" and result["built"] == 1
    assert result["history"]["fetched"] == len(bars)


def test_refresh_endpoint_explains_when_timesfm_runtime_is_unavailable(tmp_path, monkeypatch):
    import asyncio
    from fastapi import HTTPException
    from src.dashboard.api.tools import refresh_forecast_view
    from src.pipeline.forecast import ondemand

    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(ondemand, "forecast_python", lambda: None)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(refresh_forecast_view("XAUTUSDT"))
    assert exc.value.status_code == 503
