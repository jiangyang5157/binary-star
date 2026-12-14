"""参数扫描：用缓存的 LLM reads 对策略变体做秒级回测对比（零 LLM 成本）。

用法：
  python -m src.backtest.sweep XAUT --strategy vp_structure --read llm
  python -m src.backtest.sweep XAUT --strategy vp_structure --read stub
  python -m src.backtest.sweep XAUT --grid '{"structural_buffer_atr":[0.75,1.5,2.5]}'
"""
from __future__ import annotations

try:  # 与其它 CLI 一致：加载 .env
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass

import argparse
import importlib
import itertools
import json
from typing import Dict, List, Optional

from src.backtest.data import fetch_history
from src.backtest.features import load_or_build
from src.backtest.llm_compare import _cache_path, _features_key
from src.backtest.read import stub_read
from src.backtest.runner import run_backtest, summarize
from src.pipeline.data import load_system_config
from src.pipeline.distill import load_distill_config
from src.pipeline.read import MarketRead
from src.strategies.base import load_strategy_config

DEFAULT_GRID = {
    "structural_buffer_atr": [0.75, 1.5, 2.5],
    "target_source": ["macro", "micro"],
}


def load_reads(symbol: str, cfg: dict, decisions) -> Dict[int, MarketRead]:
    reads: Dict[int, MarketRead] = {}
    for dp in decisions:
        path = _cache_path(symbol, cfg, _features_key(dp.features))
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
            reads[dp.timestamp] = MarketRead(
                payload["macro"], payload["micro"], payload["reasoning"], payload.get("raw"))
    return reads


def make_strategy(name: str, overrides: dict):
    cfg = {**load_strategy_config(name), **overrides}
    module = importlib.import_module(f"src.strategies.{name}.strategy")
    return module.Strategy(cfg)


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="策略参数扫描（用缓存 reads）")
    parser.add_argument("symbol", help="如 XAUT")
    parser.add_argument("--strategy", default="vp_structure")
    parser.add_argument("--read", choices=["stub", "llm"], default="llm")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--all", action="store_true", help="用整个 archive（累积）")
    parser.add_argument("--grid", default=None, help="JSON 覆盖网格")
    args = parser.parse_args(argv)

    cfg = load_system_config()
    dcfg = load_distill_config()
    symbol, macro, micro = fetch_history(args.symbol, cfg=cfg, days=None if args.all else args.days, refresh=False)
    decisions = load_or_build(symbol, cfg, macro, micro, step=4, warmup=900, distill_cfg=dcfg)

    if args.read == "llm":
        reads = load_reads(symbol, cfg, decisions)
        if len(reads) < len(decisions):
            print(f"warning: reads {len(reads)}/{len(decisions)} — run llm_compare first")
        read_fn = lambda features: reads[features.micro["last"]["open_time"]]
    else:
        read_fn = stub_read

    grid = json.loads(args.grid) if args.grid else DEFAULT_GRID
    keys = list(grid)
    results = []
    for values in itertools.product(*[grid[k] for k in keys]):
        overrides = dict(zip(keys, values))
        strategy = make_strategy(args.strategy, overrides)
        trades = run_backtest(symbol, macro, micro, [strategy], read_fn, decisions=decisions)
        summary = summarize(trades)
        results.append({"overrides": overrides, **{
            k: summary[k] for k in ("orders", "fills", "win_rate", "avg_r", "total_r")}})

    results.sort(key=lambda row: row["total_r"] or 0, reverse=True)
    print(f"{'overrides':<60} {'orders':>6} {'fills':>5} {'win':>6} {'avgR':>8} {'totalR':>8}")
    for row in results:
        print(f"{json.dumps(row['overrides'], ensure_ascii=False):<60} "
              f"{row['orders']:>6} {row['fills']:>5} {str(row['win_rate']):>6} "
              f"{str(row['avg_r']):>8} {str(row['total_r']):>8}")


if __name__ == "__main__":
    main()
