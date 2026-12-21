"""数据模型 / 系统配置 / 数据根 的单元测试。"""
from src.pipeline.data import Candle, RawMarketData, load_system_config


def test_system_config_loads(tmp_path, monkeypatch):
    import src.pipeline.data as mod
    monkeypatch.setattr(mod, "resolve_project_root", lambda: str(tmp_path))
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "system.yaml").write_text(
        "data:\n  root: data\n  timeframes:\n    macro: {interval: 1h, limit: 336}\n    micro: {interval: 15m, limit: 240}\n",
        encoding="utf-8",
    )
    cfg = load_system_config()
    assert cfg["data"]["timeframes"]["macro"]["limit"] == 336


def test_data_models_defaults():
    c = Candle(open_time=0, open=1.0, high=2.0, low=0.5, close=1.5, volume=10.0, close_time=59)
    assert c.quote_volume is None and c.trades is None
    raw = RawMarketData(symbol="XAUTUSDT", collected_at="", macro=[c], micro=[c])
    assert raw.liquidations == [] and raw.open_interest == []


def test_resolve_symbol_accepts_quote():
    from src.utils.symbol_utils import resolve_symbol

    assert resolve_symbol("XAUT", "USDT") == "XAUTUSDT"
    assert resolve_symbol("XAUTUSDT", "USDT") == "XAUTUSDT"


def test_binance_client_accepts_network_config():
    from src.infrastructure.binance.client import BinanceFuturesClient

    client = BinanceFuturesClient(network_config={"api_timeout_seconds": 12, "retry_count": 5})
    assert client.timeout == 12
    assert client.retry_count == 5


def test_data_root_is_live_fut_15m(monkeypatch):
    """canonical data root is data/live_fut_15m/ (15m unified; system.yaml → data.root; env overrides)."""
    from pathlib import Path
    from src.utils.path_utils import data_root, data_root_rel, resolve_project_root

    monkeypatch.delenv("DATA_ROOT", raising=False)
    assert data_root_rel() == "data/live_fut_15m"
    assert data_root() == Path(resolve_project_root()) / "data/live_fut_15m"
