"""Tests for the public position-size calculator endpoint (dashboard tool)."""
import pytest
from fastapi import HTTPException

from src.dashboard.api.tools import QtyRequest, calculate_qty


def _calc(**kw):
    return calculate_qty(QtyRequest(**kw))


def test_btc_sizing_with_symbol_precision():
    r = _calc(symbol="BTC", entry=48000, sl=47000, tp=50000, risk_usdt=2.5)
    assert r["direction"] == "LONG"
    assert r["symbol"] == "BTCUSDT"
    assert r["symbol_configured"] is True
    assert r["precision_qty"] == 4
    # max_loss 2.5; eff_delta = 1000 + 2*0.001*48000 = 1096 -> raw 0.002281 -> 4dp
    assert r["qty"] == pytest.approx(0.0023)
    assert r["max_loss"] == pytest.approx(2.5)
    assert r["rr"] == pytest.approx(2.0)


def test_pure_math_without_symbol():
    r = _calc(entry=48000, sl=47000, tp=50000, risk_usdt=2.5)
    assert r["symbol"] is None
    assert r["precision_qty"] == 6
    assert r["qty"] == pytest.approx(2.5 / 1096, abs=1e-6)
    assert r["rr"] == pytest.approx(2.0)


def test_entry_equals_sl_rejected():
    with pytest.raises(HTTPException) as exc:
        _calc(entry=100, sl=100, risk_usdt=2)
    assert exc.value.status_code == 422


def test_non_positive_prices_rejected():
    with pytest.raises(HTTPException):
        _calc(entry=-1, sl=90, risk_usdt=2)
    with pytest.raises(HTTPException):
        _calc(entry=100, sl=0, risk_usdt=2)


def test_risk_usdt_must_be_positive():
    with pytest.raises(HTTPException):
        _calc(entry=100, sl=90, risk_usdt=0)
    with pytest.raises(HTTPException):
        _calc(entry=100, sl=90, risk_usdt=-5)


def test_equity_risk_pct_alternative_path():
    r = _calc(entry=100, sl=90, equity=500, risk_pct=0.005)
    assert r["max_loss"] == pytest.approx(2.5)
    assert r["risk_pct"] == pytest.approx(0.005)
    assert r["leverage"] is not None
    with pytest.raises(HTTPException):
        _calc(entry=100, sl=90, equity=500, risk_pct=1.5)


def test_unconfigured_symbol_uses_display_precision():
    r = _calc(symbol="DOGE", entry=1.0, sl=0.9, risk_usdt=1.0)
    assert r["symbol_configured"] is False
    assert r["precision_qty"] == 6
    assert r["min_order_qty"] == 0.0


def test_min_qty_floor_adds_note():
    r = _calc(symbol="XAUT", entry=3700, sl=3690, risk_usdt=0.05)
    assert r["min_order_qty"] > 0
    assert r["qty"] == pytest.approx(r["min_order_qty"])
    assert any("min order qty" in n for n in r["notes"])


def test_long_requires_sl_below_entry():
    with pytest.raises(HTTPException) as exc:
        _calc(direction="LONG", entry=100, sl=110, risk_usdt=2)
    assert "below entry" in str(exc.value.detail)


def test_short_requires_sl_above_entry():
    with pytest.raises(HTTPException):
        _calc(direction="SHORT", entry=100, sl=90, risk_usdt=2)


def test_short_sizing_and_target_side():
    r = _calc(direction="SHORT", entry=100, sl=110, tp=80, risk_usdt=2)
    assert r["direction"] == "SHORT"
    assert r["rr"] == pytest.approx(2.0)
    with pytest.raises(HTTPException):
        _calc(direction="SHORT", entry=100, sl=110, tp=120, risk_usdt=2)


def test_direction_aliases_and_invalid():
    assert _calc(direction="bullish", entry=100, sl=90, risk_usdt=1)["direction"] == "LONG"
    assert _calc(direction="BEARISH", entry=100, sl=110, risk_usdt=1)["direction"] == "SHORT"
    with pytest.raises(HTTPException):
        _calc(direction="sideways", entry=100, sl=90, risk_usdt=1)


def test_rr_targets_backcalculation_long():
    r = _calc(direction="LONG", entry=100, sl=90, risk_usdt=2)
    t = {x["rr"]: x["tp"] for x in r["rr_targets"]}
    assert t[1.0] == pytest.approx(110)
    assert t[1.5] == pytest.approx(115)
    assert t[2.0] == pytest.approx(120)
    assert t[3.0] == pytest.approx(130)


def test_rr_targets_backcalculation_short():
    r = _calc(direction="SHORT", entry=100, sl=110, risk_usdt=2)
    t = {x["rr"]: x["tp"] for x in r["rr_targets"]}
    assert t[1.0] == pytest.approx(90)
    assert t[2.0] == pytest.approx(80)


def test_pct_and_usdt_paths_agree():
    a = _calc(entry=100, sl=90, equity=500, risk_pct=0.005)
    b = _calc(entry=100, sl=90, risk_usdt=2.5)
    assert a["max_loss"] == pytest.approx(b["max_loss"])
    assert a["qty"] == pytest.approx(b["qty"])
