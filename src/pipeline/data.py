"""Step 1 — 市场数据采集、标准化与落盘（策略无关）。

这一层不知道任何策略：对单个 symbol 拉双周期 K 线 + 衍生数据（OI / 资金费率 /
多空比 / 清算），标准化成 pipeline 自己的 `Candle`，落盘到
``data/<root>/<SYMBOL>/``，供后续蒸馏、快照、策略、审计复用。
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional

import yaml

from src.infrastructure.binance.client import BinanceFuturesClient
from src.infrastructure.exchange.models import KlineData
from src.utils.path_utils import resolve_project_root
from src.utils.symbol_utils import resolve_symbol

logger = logging.getLogger(__name__)


@dataclass
class Candle:
    """Pipeline 自己的标准化 K 线（与交易所模型解耦）。"""

    open_time: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    close_time: int
    quote_volume: Optional[float] = None
    trades: Optional[int] = None
    taker_buy_base: Optional[float] = None
    taker_buy_quote: Optional[float] = None


@dataclass
class RawMarketData:
    """Step 1 输出：一个 symbol 的完整原始底座。"""

    symbol: str
    collected_at: str
    macro: List[Candle]                 # 宏观周期 K 线
    micro: List[Candle]                 # 微观周期 K 线
    liquidations: List[Any] = field(default_factory=list)
    open_interest: List[Any] = field(default_factory=list)
    long_short_ratio: List[Any] = field(default_factory=list)
    funding_rate: List[Any] = field(default_factory=list)


def load_system_config(path: str = "config/system.yaml") -> dict:
    root = resolve_project_root()
    with open(os.path.join(root, path), encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    if "data" not in cfg:
        raise ValueError("system.yaml 缺少 data 段")
    return cfg


def _to_candle(k: KlineData) -> Candle:
    return Candle(
        open_time=k.open_time, open=k.open, high=k.high, low=k.low,
        close=k.close, volume=k.volume, close_time=k.close_time,
        quote_volume=k.quote_volume, trades=k.trades,
        taker_buy_base=k.taker_buy_base, taker_buy_quote=k.taker_buy_quote,
    )


def _jsonable(obj: Any) -> Any:
    """dataclass → dict；list → 递归；其余原样。"""
    if dataclasses.is_dataclass(obj):
        return {k: _jsonable(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, list):
        return [_jsonable(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    return obj


def collect(symbol: str, cfg: dict, client: Optional[Any] = None) -> RawMarketData:
    """拉取并标准化一个 symbol 的宏观/微观 K 线 + 衍生数据。

    ``client`` 可注入（测试用假 client）；默认用真实 Binance 只读 client。
    """
    quote = (cfg.get("data") or {}).get("quote_currency")
    symbol = resolve_symbol(symbol, quote)
    network = ((cfg.get("network") or {}).get("binance"))
    client = client if client is not None else BinanceFuturesClient(network_config=network)

    tf = cfg["data"]["timeframes"]
    derive = cfg["data"].get("derive", {})

    macro = [_to_candle(k) for k in client.fetch_historical_klines(
        symbol, tf["macro"]["interval"], tf["macro"]["limit"])]
    micro = [_to_candle(k) for k in client.fetch_historical_klines(
        symbol, tf["micro"]["interval"], tf["micro"]["limit"])]

    def _best_effort(label, fn, *args, **kwargs):
        try:
            return list(fn(*args, **kwargs) or [])
        except Exception as e:  # 公开端点可能偶发失败，不应拖垮 Step 1
            logger.warning(f"[{symbol}] derive {label} failed: {e}")
            return []

    period = derive.get("long_short_ratio_period") or "1h"
    liquidations = _best_effort("liquidations", client.fetch_liquidations, symbol) if derive.get("liquidations") else []
    open_interest = _best_effort("open_interest", client.fetch_open_interest, symbol) if derive.get("open_interest") else []
    long_short = _best_effort("long_short_ratio", client.fetch_long_short_ratio, symbol, period) if derive.get("long_short_ratio") else []
    funding = _best_effort("funding_rate", client.fetch_funding_rate, symbol) if derive.get("funding_rate") else []

    return RawMarketData(
        symbol=symbol,
        collected_at=datetime.now(timezone.utc).isoformat(),
        macro=macro,
        micro=micro,
        liquidations=list(liquidations or []),
        open_interest=list(open_interest or []),
        long_short_ratio=list(long_short or []),
        funding_rate=list(funding or []),
    )


def symbol_root(symbol: str, cfg: dict) -> Path:
    """data/<root>/<SYMBOL>/ —— 该 symbol 的根目录。"""
    return Path(resolve_project_root()) / cfg["data"]["root"] / symbol


def persist(data: RawMarketData, cfg: dict) -> Path:
    """把 RawMarketData 覆盖写到 cache/（最新一份），返回 cache 目录。"""
    cache = symbol_root(data.symbol, cfg) / "cache"
    kdir = cache / "klines"
    ddir = cache / "derived"
    kdir.mkdir(parents=True, exist_ok=True)
    ddir.mkdir(parents=True, exist_ok=True)

    def _dump(obj: Any, path: Path) -> None:
        path.write_text(json.dumps(_jsonable(obj), indent=2), encoding="utf-8")

    tf = cfg["data"]["timeframes"]
    _dump(data.macro, kdir / f"{tf['macro']['interval']}.json")
    _dump(data.micro, kdir / f"{tf['micro']['interval']}.json")
    for name in ("liquidations", "open_interest", "long_short_ratio", "funding_rate"):
        value = getattr(data, name)
        if value:
            _dump(value, ddir / f"{name}.json")
    _dump({"symbol": data.symbol, "collected_at": data.collected_at}, cache / "meta.json")
    return cache


def load_raw(symbol: str, cfg: dict) -> RawMarketData:
    """读取 cache/ 里最新一份数据（distill / backtest / replay 复用）。"""
    cache = symbol_root(symbol, cfg) / "cache"
    tf = cfg["data"]["timeframes"]

    def _read(path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    kdir = cache / "klines"
    ddir = cache / "derived"
    macro = [Candle(**c) for c in _read(kdir / f"{tf['macro']['interval']}.json")]
    micro = [Candle(**c) for c in _read(kdir / f"{tf['micro']['interval']}.json")]
    derived = {name: _read(ddir / f"{name}.json") for name in
               ("liquidations", "open_interest", "long_short_ratio", "funding_rate")}
    meta = _read(cache / "meta.json")
    collected_at = meta.get("collected_at") if isinstance(meta, dict) else None
    return RawMarketData(
        symbol=symbol,
        collected_at=collected_at or "",
        macro=macro,
        micro=micro,
        liquidations=derived["liquidations"],
        open_interest=derived["open_interest"],
        long_short_ratio=derived["long_short_ratio"],
        funding_rate=derived["funding_rate"],
    )


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Step 1: 采集 + 落盘市场数据")
    parser.add_argument("symbol", help="交易对前缀，如 XAUT 或 BTC")
    parser.add_argument("--config", default="config/system.yaml")
    parser.add_argument("--data-root", default=None, help="覆盖 system.yaml 的 data.root")
    args = parser.parse_args(argv)

    cfg = load_system_config(args.config)
    if args.data_root:
        cfg["data"]["root"] = args.data_root

    data = collect(args.symbol, cfg)
    base = persist(data, cfg)
    print(f"✅ {data.symbol}: macro={len(data.macro)} micro={len(data.micro)} "
          f"liq={len(data.liquidations)} oi={len(data.open_interest)} "
          f"ls={len(data.long_short_ratio)} funding={len(data.funding_rate)}")
    print(f"   → {base}")


if __name__ == "__main__":
    main()
