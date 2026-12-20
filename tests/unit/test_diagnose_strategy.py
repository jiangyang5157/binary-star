"""Deterministic diagnostic digest tests (no network; no live)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("diagnose_strategy", ROOT / "scripts" / "diagnose_strategy.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

XAUT_FILTERS = [
    {"filterType": "PRICE_FILTER", "minPrice": "0.01", "maxPrice": "1000000", "tickSize": "0.01"},
    {"filterType": "PERCENT_PRICE_BY_SIDE", "bidMultiplierUp": "1.1", "bidMultiplierDown": "0.8",
     "askMultiplierUp": "1.2", "askMultiplierDown": "0.9", "avgPriceMins": 5},
]


def _trade(ts, side, entry, sl, tp, pnl, reason="sl"):
    return {"decision_ts": ts, "side": side, "entry": entry, "exit": entry, "sl": sl, "tp": tp,
            "pnl_r": pnl, "fee_r": 0.2, "exit_reason": reason, "bars_held": 10, "filled": True}


def test_digest_slices_and_price_band(tmp_path):
    report = {"symbol": "XAUTUSDT", "timeout_hours": 72.0,
              "splits": {"full": {"trades": [
                  _trade(1770000000000, "long", 100.0, 95.0, 110.0, 1.0, "tp"),
                  _trade(1770000900000, "short", 100.0, 110.0, 75.0, -1.0, "sl"),
                  _trade(1780000000000, "long", 100.0, 90.0, 130.0, 2.0, "tp"),
              ]}}}
    rp = tmp_path / "report.json"; rp.write_text(json.dumps(report))
    ep = tmp_path / "exchange.json"; ep.write_text(json.dumps({"symbols": [{"symbol": "XAUTUSDT", "filters": XAUT_FILTERS}]}))
    md, d = mod.build_digest(str(rp), exchange_info=str(ep), label="t")
    assert d["summary"]["n"] == 3
    assert d["summary"]["timeout_n"] == 0
    assert d["fees"]["has_filter"] is True
    # long TP 130 = +30% > SELL 1.2 -> fail; short TP 75 = -25% < BUY 0.8 -> fail
    assert d["fees"]["tp_fail"] == 2
    assert "TP outside price band: 2/3" in d["flags"]
    # time quarters and worst streak exist
    assert len(d["time"]["quarters"]) == 2
    assert d["time"]["max_losing_streak"] == 1
    assert "Deterministic diagnostic digest" in md
