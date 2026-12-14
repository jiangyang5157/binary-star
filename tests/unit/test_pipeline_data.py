"""Step 1 数据采集模块的单元测试（用假 client，不碰网络）。"""
import json

from src.pipeline.data import (
    RawMarketData,
    collect,
    load_system_config,
    persist,
)
from src.infrastructure.exchange.models import KlineData


class FakeClient:
    def fetch_historical_klines(self, symbol, interval, limit, **kwargs):
        base = 1000
        return [
            KlineData(
                open_time=i, open=base + i, high=base + i + 2, low=base + i - 2,
                close=base + i + 1, volume=100.0, close_time=i + 1,
                quote_volume=10000.0, trades=5, taker_buy_base=50.0,
                taker_buy_quote=5000.0,
            )
            for i in range(limit)
        ]

    def fetch_liquidations(self, symbol, **kwargs):
        return []

    def fetch_open_interest(self, symbol, **kwargs):
        return []

    def fetch_long_short_ratio(self, symbol, **kwargs):
        return []

    def fetch_funding_rate(self, symbol, **kwargs):
        return []


def _cfg(root):
    return {
        "data": {
            "root": root,
            "timeframes": {
                "macro": {"interval": "1h", "limit": 5},
                "micro": {"interval": "15m", "limit": 3},
            },
            "derive": {
                "liquidations": True, "open_interest": True,
                "long_short_ratio": True, "funding_rate": True,
            },
        },
        "paths": {"klines": "klines", "derived": "derived"},
    }


def test_collect_standardizes_and_persists(tmp_path):
    cfg = _cfg(str(tmp_path))
    data = collect("XAUTUSDT", cfg, client=FakeClient())

    assert isinstance(data, RawMarketData)
    assert data.symbol == "XAUTUSDT"
    assert len(data.macro) == 5
    assert len(data.micro) == 3

    base = persist(data, cfg)
    assert (base / "klines" / "1h.json").exists()
    assert (base / "klines" / "15m.json").exists()
    assert (base / "meta.json").exists()

    klines = json.loads((base / "klines" / "1h.json").read_text())
    assert isinstance(klines, list) and len(klines) == 5
    assert set(klines[0]) >= {"open_time", "open", "high", "low", "close", "volume"}


def test_system_config_loads(tmp_path, monkeypatch):
    import src.pipeline.data as mod
    monkeypatch.setattr(mod, "resolve_project_root", lambda: str(tmp_path))
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "system.yaml").write_text(
        "data:\n  root: data\n  timeframes:\n    macro: {interval: 1h, limit: 336}\n    micro: {interval: 15m, limit: 192}\n",
        encoding="utf-8",
    )
    cfg = load_system_config()
    assert cfg["data"]["timeframes"]["macro"]["limit"] == 336


def test_resolve_symbol_accepts_quote():
    from src.utils.symbol_utils import resolve_symbol

    assert resolve_symbol("XAUT", "USDT") == "XAUTUSDT"
    assert resolve_symbol("XAUTUSDT", "USDT") == "XAUTUSDT"


def test_binance_client_accepts_network_config():
    from src.infrastructure.binance.client import BinanceFuturesClient

    client = BinanceFuturesClient(network_config={"api_timeout_seconds": 12, "retry_count": 5})
    assert client.timeout == 12
    assert client.retry_count == 5


def test_data_root_is_data(monkeypatch):
    """数据根统一为 data/（system.yaml → data.root；env 可覆盖）。"""
    from pathlib import Path
    from src.utils.path_utils import data_root, data_root_rel, resolve_project_root

    monkeypatch.delenv("BINARY_STAR_DATA_ROOT", raising=False)
    assert data_root_rel() == "data"
    assert data_root() == Path(resolve_project_root()) / "data"
