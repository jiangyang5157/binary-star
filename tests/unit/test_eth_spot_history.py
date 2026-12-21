"""Spot klines path for ETH live: public client parsing + ensure_history selects spot (no futures derived)."""
from __future__ import annotations
from types import SimpleNamespace
from src.infrastructure.binance.spot_client import BinanceSpotKlinesClient
from src.store import history


def test_spot_client_parses_and_paginates(monkeypatch):
    c = BinanceSpotKlinesClient({"api_timeout_seconds": 1, "retry_count": 0})
    calls = []
    def fake(params):
        calls.append(params)
        if params["startTime"] <= 1000:
            return [[1000, "10", "11", "9", "10.5", "100", 1599, "1000", 5, "60", "600", "0"]]
        return []
    monkeypatch.setattr(c, "_klines", fake)
    rows = c.fetch_historical_klines("ETHUSDT", "15m", 2, startTime=1000, endTime=2000)
    assert len(rows) == 1 and rows[0].open_time == 1000 and rows[0].close == 10.5
    assert rows[0].trades == 5 and rows[0].taker_buy_base == 60
    assert calls[0]["symbol"] == "ETHUSDT" and calls[0]["interval"] == "15m"


def test_ensure_history_uses_spot_for_eth_and_skips_futures_derived(monkeypatch, tmp_path):
    cfg = {"data": {"root": str(tmp_path), "spot_symbols": ["ETHUSDT"], "timeframes": {"macro": {"interval": "1h"}, "micro": {"interval": "15m"}}, "derive": {"open_interest": True, "funding_rate": True}}, "network": {"binance": {}}}
    class FakeSpot:
        def __init__(self, **kwargs): pass
        def fetch_historical_klines(self, symbol, interval, limit, **kwargs):
            return [SimpleNamespace(open_time=1000, open="1", high="2", low="0.5", close="1.5", volume="10", close_time=1599, quote_volume="15", trades=1, taker_buy_base="5", taker_buy_quote="7.5")]
    import src.infrastructure.binance.spot_client as sc
    monkeypatch.setattr(sc, "BinanceSpotKlinesClient", FakeSpot)
    # fake historical klines only for 1h and 15m; just verify no futures client import/derived calls
    st = history.ensure_history("ETHUSDT", cfg, start_ms=0, end_ms=10**12, log=False)
    assert st["symbol"] == "ETHUSDT" and st["derived"] == {}
