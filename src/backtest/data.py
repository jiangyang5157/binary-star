"""Backtest 历史数据：从 Binance 拉取指定时间区间的双周期 K 线。"""
from __future__ import annotations

import time
from typing import List, Optional

from src.infrastructure.binance.client import BinanceFuturesClient
from src.pipeline.data import Candle, load_system_config, symbol_root
from src.utils.symbol_utils import resolve_symbol


def _to_candles(raw_klines) -> List[Candle]:
    return [
        Candle(open_time=k.open_time, open=k.open, high=k.high, low=k.low,
               close=k.close, volume=k.volume, close_time=k.close_time,
               quote_volume=k.quote_volume, trades=k.trades,
               taker_buy_base=k.taker_buy_base, taker_buy_quote=k.taker_buy_quote)
        for k in raw_klines
    ]


def fetch_range(client: BinanceFuturesClient, symbol: str, interval: str,
                start_ms: int, end_ms: int) -> List[Candle]:
    """拉取 [start_ms, end_ms] 区间的 K 线（客户端内部向前分页）。"""
    bars = client.fetch_historical_klines(
        symbol, interval, 10000, startTime=start_ms, endTime=end_ms)
    return _to_candles(bars)


def fetch_history(symbol: str, cfg: Optional[dict] = None, days: int = 30,
                  end_ms: Optional[int] = None,
                  client: Optional[BinanceFuturesClient] = None,
                  refresh: bool = True):
    """返回 (symbol, macro_candles, micro_candles)。

    优先读本地 history/ 档案；refresh=True 时先把缺的尾部增量补齐。
    """
    from src.backtest.history import load_candles, sync as sync_history

    cfg = cfg or load_system_config()
    quote = (cfg.get("data") or {}).get("quote_currency")
    symbol = resolve_symbol(symbol, quote)
    network = (cfg.get("network") or {}).get("binance")
    client = client or BinanceFuturesClient(network_config=network)
    tf = cfg["data"]["timeframes"]

    if refresh:
        now_ms = int(time.time() * 1000)
        sync_days = days if days else 30
        sync_history(symbol, cfg, now_ms - sync_days * 86_400_000, now_ms, client)

    if days is None:                      # 累积模式：优先用冻结窗口起点
        window_path = symbol_root(symbol, cfg) / "reads" / "_window.json"
        if window_path.exists():
            import json as _json
            start_ms = _json.loads(window_path.read_text())["start_ms"]
            macro = [c for c in load_candles(symbol, tf["macro"]["interval"], cfg)
                     if c.open_time >= start_ms]
            micro = [c for c in load_candles(symbol, tf["micro"]["interval"], cfg)
                     if c.open_time >= start_ms]
            return symbol, macro, micro
        return (symbol,
                load_candles(symbol, tf["macro"]["interval"], cfg),
                load_candles(symbol, tf["micro"]["interval"], cfg))

    # 窗口锚定到档案最后一根（数据末尾），而非 now —— 保证同一份档案可复现
    micro_all = load_candles(symbol, tf["micro"]["interval"], cfg)
    if not micro_all:
        return symbol, [], []
    interval_ms = (micro_all[-1].open_time - micro_all[-2].open_time
                   if len(micro_all) > 1 else tf["micro"].get("interval_ms", 900_000))
    end_anchor = micro_all[-1].open_time + interval_ms
    start_anchor = end_anchor - days * 86_400_000
    macro = [c for c in load_candles(symbol, tf["macro"]["interval"], cfg)
             if start_anchor <= c.open_time < end_anchor]
    micro = [c for c in micro_all if start_anchor <= c.open_time < end_anchor]
    return symbol, macro, micro


def main(argv=None) -> None:
    import argparse

    from src.backtest.read import stub_read
    from src.backtest.runner import persist_backtest, run_backtest, summarize
    from src.pipeline.data import load_system_config
    from src.strategies.base import load_strategies

    parser = argparse.ArgumentParser(description="历史回放 + 纸面成交")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--strategies", required=True, help="逗号分隔")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--step", type=int, default=4, help="每 N 根 micro bar 决策一次")
    parser.add_argument("--no-refresh", action="store_true", help="不向 Binance 增量补齐，只用本地档案")
    args = parser.parse_args(argv)

    names = [n.strip() for n in args.strategies.split(",") if n.strip()]
    cfg = load_system_config()
    symbol, macro, micro = fetch_history(args.symbol, cfg=cfg, days=args.days,
                                         refresh=not args.no_refresh)
    print(f"{symbol}: macro={len(macro)} micro={len(micro)} bars")
    trades = run_backtest(symbol, macro, micro, load_strategies(names), stub_read,
                          step=args.step)
    summary = summarize(trades)
    print(f"decisions={summary['decisions']} orders={summary['orders']} "
          f"fills={summary['fills']} win_rate={summary['win_rate']} "
          f"avg_r={summary['avg_r']} total_r={summary['total_r']}")
    for name, bucket in summary["by_strategy"].items():
        print(f"  {name:<14} orders={bucket['orders']} fills={bucket['fills']} "
              f"win_rate={bucket['win_rate']} total_r={bucket['total_r']}")
    base = persist_backtest(trades, summary, symbol, cfg)
    print(f"archive: {base}")


if __name__ == "__main__":
    main()
