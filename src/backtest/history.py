"""本地历史 K 线档案：append-only + 按 open_time 去重合并。

结构：data/<root>/<SYMBOL>/history/<interval>.jsonl（每行一根 Candle）。
Backtest 优先读档案，缺的尾部再向 Binance 增量补齐。
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

from src.pipeline.data import Candle, symbol_root


def archive_path(symbol: str, interval: str, cfg: dict) -> Path:
    return symbol_root(symbol, cfg) / "history" / f"{interval}.jsonl"


def load_candles(symbol: str, interval: str, cfg: dict,
                 start_ms: Optional[int] = None,
                 end_ms: Optional[int] = None) -> List[Candle]:
    path = archive_path(symbol, interval, cfg)
    if not path.exists():
        return []
    out: List[Candle] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            candle = Candle(**json.loads(line))
            if start_ms is not None and candle.open_time < start_ms:
                continue
            if end_ms is not None and candle.open_time > end_ms:
                continue
            out.append(candle)
    return out


def merge_candles(symbol: str, interval: str, new_candles: List[Candle], cfg: dict) -> int:
    """按 open_time 去重合并并写回，返回合并后的总根数。"""
    if not new_candles:
        return len(load_candles(symbol, interval, cfg))
    by_ts = {c.open_time: c for c in load_candles(symbol, interval, cfg)}
    for candle in new_candles:
        by_ts[candle.open_time] = candle
    merged = [by_ts[ts] for ts in sorted(by_ts)]
    path = archive_path(symbol, interval, cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for candle in merged:
            f.write(json.dumps(asdict(candle)) + "\n")
    return len(merged)


def sync(symbol: str, cfg: dict, start_ms: int, end_ms: int, client) -> dict:
    """把 [start_ms, end_ms] 区间增量补进档案（已有尾部之后才拉）。"""
    from src.backtest.data import fetch_range

    tf = cfg["data"]["timeframes"]
    stats = {}
    for key in ("macro", "micro"):
        interval = tf[key]["interval"]
        existing = load_candles(symbol, interval, cfg)
        fetch_start = start_ms
        if existing:
            fetch_start = max(start_ms, existing[-1].open_time + 1)
        if fetch_start >= end_ms:
            stats[interval] = len(existing)
            continue
        bars = fetch_range(client, symbol, interval, fetch_start, end_ms)
        stats[interval] = merge_candles(symbol, interval, bars, cfg)
    return stats
