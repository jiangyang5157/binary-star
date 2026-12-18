"""Stage 1 — history（raw）：从市场 API 取/补某 symbol 的 klines + derived（append-only）。

切换周期/数据根（任选其一，优先级 env > CLI > 约定）：
  - 单命令：``python -m src.stages.history BTC XAUT --timeframe 1h_4h --data-root backtest_1h_4h``
  - 推荐：``export TIMEFRAME_PROFILE=1h_4h; export DATA_ROOT=backtest_1h_4h``
  - 不给 --timeframe/--profile 时沿用当前 active profile / 数据根；symbol 支持 ``BTC``/``BTCUSDT``（必须在 instruments.yaml 注册）。
只拉缺的、只收已收盘 bar；API 限制见 config/system.yaml data.derive 与 docs/notes/data-v1.md。
"""
from __future__ import annotations

import argparse
import os
import time
from typing import List, Optional

from src.pipeline.data import load_system_config
from src.stages import common
from src.store.history import ensure_history
from src.utils.env_switch import ENV_DATA_ROOT, ENV_TIMEFRAME, add_switch_args, apply_switch_args, env_data_root


def _apply_cli_env(profile_id: Optional[str], data_root: Optional[str]) -> None:
    """兼容包装：CLI 显式 --timeframe/--data-root → env（委托 env_switch）。"""
    from types import SimpleNamespace
    apply_switch_args(SimpleNamespace(timeframe=profile_id, data_root=data_root))


def _resolve_registered(raw: str, cfg: dict, known: List[str]) -> str:
    sym = common.resolve(raw, cfg)
    if sym not in known:
        raise ValueError(f"未知 symbol {raw!r} → {sym!r}；已注册: {known}（在 config/instruments.yaml 添加）")
    return sym


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 1: history（raw klines + derived）")
    parser.add_argument("symbol", nargs="+", help="一个或多个：BTC / BTCUSDT / XAUT ...（按 instruments.yaml 注册表）")
    add_switch_args(parser)
    parser.add_argument("--days", type=int, default=30, help="回补天数（默认 30；长历史用 archive/backfill_archive.py）")
    parser.add_argument("--from", dest="ts_from", default=None, help="显式起点（ms / ISO）")
    parser.add_argument("--to", dest="ts_to", default=None, help="显式终点（ms / ISO）；默认 now")
    parser.add_argument("--no-fetch", action="store_true", help="只统计本地，不向市场补")
    args = parser.parse_args(argv)

    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        parser.error(f"timeframe/data-root 无效: {e}")
    cfg = load_system_config()
    from src.pipeline.symbol_config import all_symbols
    from src.store.paths import data_root_for
    known = sorted(all_symbols())
    try:
        symbols = []
        for raw in args.symbol:
            s = _resolve_registered(raw, cfg, known)
            if s not in symbols:
                symbols.append(s)
    except ValueError as e:
        parser.error(str(e))
    root = data_root_for(cfg)
    try:
        root_disp = str(root.relative_to(__import__("pathlib").Path(__file__).resolve().parents[2]))
    except Exception:  # noqa: BLE001
        root_disp = str(root)
    print(f"profile={cfg['data'].get('profile')} root={root_disp} symbols={symbols}")
    now_ms = int(time.time() * 1000)
    end_ms = common.parse_ts(args.ts_to, cfg) + common.micro_ms_of(cfg) if args.ts_to else now_ms
    start_ms = common.parse_ts(args.ts_from, cfg) if args.ts_from else now_ms - args.days * 86_400_000
    for symbol in symbols:
        st = ensure_history(symbol, cfg, start_ms=start_ms, end_ms=end_ms,
                            client=None, log=True) if not args.no_fetch else None
        if st is None:
            from src.store.history import load_klines
            tf = cfg["data"]["timeframes"]
            for k in ("macro", "micro"):
                iv = tf[k]["interval"]
                print(f"{symbol} {iv}: {len(load_klines(symbol, iv, cfg))} bars")
            continue
        print(f"{symbol}: fetched={st['fetched']} | klines={st['klines']} | derived={st['derived']}")


if __name__ == "__main__":
    main()
