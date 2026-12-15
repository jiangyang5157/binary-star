"""Stage 1 — history（raw）：从市场 API 取/补某 symbol 的 klines + derived（append-only）。"""
from __future__ import annotations

import argparse
import time
from typing import List, Optional

from src.pipeline.data import load_system_config
from src.stages import common
from src.store.history import ensure_history


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 1: history（raw klines + derived）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--days", type=int, default=30, help="回补天数（默认 30）")
    parser.add_argument("--from", dest="ts_from", default=None, help="显式起点（ms / ISO）")
    parser.add_argument("--to", dest="ts_to", default=None, help="显式终点（ms / ISO）；默认 now")
    parser.add_argument("--no-fetch", action="store_true", help="只统计本地，不向市场补")
    args = parser.parse_args(argv)
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    now_ms = int(time.time() * 1000)
    end_ms = common.parse_ts(args.ts_to, cfg) + common.micro_ms_of(cfg) if args.ts_to else now_ms
    start_ms = common.parse_ts(args.ts_from, cfg) if args.ts_from else now_ms - args.days * 86_400_000
    st = ensure_history(symbol, cfg, start_ms=start_ms, end_ms=end_ms,
                        client=None, log=True) if not args.no_fetch else None
    if st is None:
        from src.store.history import load_klines
        tf = cfg["data"]["timeframes"]
        for k in ("macro", "micro"):
            iv = tf[k]["interval"]
            print(f"{symbol} {iv}: {len(load_klines(symbol, iv, cfg))} bars")
        return
    print(f"{symbol}: fetched={st['fetched']} | klines={st['klines']} | derived={st['derived']}")


if __name__ == "__main__":
    main()
