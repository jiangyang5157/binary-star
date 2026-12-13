"""Tests for the public position-size calculator endpoint (dashboard tool)."""
import pytest
from fastapi import HTTPException

from src.dashboard.api.tools import QtyRequest, calculate_qty


def _calc(**kw):
    return calculate_qty(QtyRequest(**kw))


def test_btc_sizing_and_rr():
    r = _calc(symbol="BTC", entry=48000, sl=47000, tp=50000, equity=500, risk_pct=0.005)
    assert r["symbol"] == "BTCUSDT"
    assert r["symbol_configured"] is True
    # max_loss = 2.5; eff_delta = 1000 + 2*0.001*48000 = 1096 -> raw 0.002281 -> 4dp
    assert r["qty"] == pytest.approx(0.0023)
    assert r["max_loss"] == pytest.approx(2.5)
    assert r["rr"] == pytest.approx(2.0)


def test_entry_equals_sl_rejected():
    with pytest.raises(HTTPException) as exc:
        _calc(entry=100, sl=100, equity=500)
    assert exc.value.status_code == 422


def test_non_positive_prices_rejected():
    with pytest.raises(HTTPException):
        _calc(entry=-1, sl=90, equity=500)
    with pytest.raises(HTTPException):
        _calc(entry=100, sl=0, equity=500)


def test_risk_out_of_range_rejected():
    with pytest.raises(HTTPException):
        _calc(entry=100, sl=90, equity=500, risk_pct=1.5)


def test_unconfigured_symbol_uses_defaults():
    r = _calc(symbol="DOGE", entry=1.0, sl=0.9, equity=100, risk_pct=0.01)
    assert r["symbol_configured"] is False
    assert r["precision_qty"] == 3
    assert r["min_order_qty"] == 0.0


def test_min_qty_floor_reports_forced_loss():
    r = _calc(symbol="XAUT", entry=3700, sl=3690, equity=10, risk_pct=0.005)
    assert r["min_order_qty"] > 0
    assert r["qty"] == pytest.approx(r["min_order_qty"])
    assert r["min_qty_forced_loss"] is not None
    assert r["min_qty_forced_loss"] > r["max_loss"]
