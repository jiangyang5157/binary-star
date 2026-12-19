"""Trailing overlay simulator semantics: bar-close updates, floor, gap-through, no TP."""
from __future__ import annotations

import scripts.eval_strategy_decision as ev


def _bars():
    # open_time, open, high, low, close
    return [
        {"open_time": 0, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0},
        {"open_time": 900000, "open": 100.0, "high": 105.0, "low": 99.0, "close": 104.0},
        {"open_time": 1800000, "open": 104.0, "high": 130.0, "low": 118.0, "close": 128.0},
        {"open_time": 2700000, "open": 127.0, "high": 128.0, "low": 121.0, "close": 122.0},
        {"open_time": 3600000, "open": 122.0, "high": 123.0, "low": 121.0, "close": 122.0},
    ]


def _decisions():
    return [{"ts": 0, "branch": "ema_trend", "decision": {
        "action": "enter", "side": "long",
        "order_intent": {"entry": 100.0, "stop_loss": 90.0, "take_profit": 120.0, "order_type": "market"}}}]


def test_trailing_bar_close_floor_and_gap(monkeypatch):
    monkeypatch.setattr(ev, "load_klines", lambda *a, **k: _bars())
    monkeypatch.setattr(ev, "cost_model", lambda symbol: {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0})
    cfg = {"data": {"timeframes": {"micro": {"interval": "15m"}}}}
    dec_cfg = {"ema_adx_band": {"atr_stop": 2.5}}
    ov = {"mode": "atr_trail", "activation_r": 2.0, "trail_atr": 2.0, "floor_r": 2.0, "keep_tp": False}
    sim = ev._simulate_symbol("BTCUSDT", _decisions(), cfg, dec_cfg, exit_overlay=ov)
    t = sim["trades"][0]
    # fill at bar1 open=100; bar2 high=130 activates at close; floor=entry+2R=100+2*11=122
    # bar3 open=127 < stop 122? no → low 121 hits stop 122; gap not triggered here; exit=122-1=121
    assert t["entry"] == 100.0 and t["fill_ts"] == 900000 and t["exit_ts"] == 2700000
    assert t["exit_reason"] == "trail" and abs(t["exit_stop"] - 122.0) < 1e-9
    assert abs(t["exit"] - 121.0) < 1e-9


def test_trailing_gap_through_uses_open(monkeypatch):
    bars = _bars()
    bars[3]["open"] = 120.0  # gap below floor 122 at next bar
    monkeypatch.setattr(ev, "load_klines", lambda *a, **k: bars)
    monkeypatch.setattr(ev, "cost_model", lambda symbol: {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0})
    cfg = {"data": {"timeframes": {"micro": {"interval": "15m"}}}}
    dec_cfg = {"ema_adx_band": {"atr_stop": 2.5}}
    ov = {"mode": "atr_trail", "activation_r": 2.0, "trail_atr": 2.0, "floor_r": 2.0, "keep_tp": False}
    sim = ev._simulate_symbol("BTCUSDT", _decisions(), cfg, dec_cfg, exit_overlay=ov)
    t = sim["trades"][0]
    assert t["exit_reason"] == "trail" and abs(t["exit"] - 119.0) < 1e-9  # open 120 - slip 1


def test_no_trailing_keeps_fixed_tp(monkeypatch):
    monkeypatch.setattr(ev, "load_klines", lambda *a, **k: _bars())
    monkeypatch.setattr(ev, "cost_model", lambda symbol: {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0})
    cfg = {"data": {"timeframes": {"micro": {"interval": "15m"}}}}
    dec_cfg = {"ema_adx_band": {"atr_stop": 2.5}}
    sim = ev._simulate_symbol("BTCUSDT", _decisions(), cfg, dec_cfg, exit_overlay=None)
    t = sim["trades"][0]
    assert t["exit_reason"] == "tp" and t["exit"] == 120.0
