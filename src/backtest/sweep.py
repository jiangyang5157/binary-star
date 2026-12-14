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
from src.execution.exit_policy import ExitPolicyConfig, load_exit_policy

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
                payload["macro"], payload["micro"], payload["reasoning"], payload.get("raw"),
                payload.get("macro_confidence"))
    return reads


def make_exit_policy(base: ExitPolicyConfig, overrides: dict) -> ExitPolicyConfig:
    kwargs = {"breakeven_r": base.breakeven_r, "trail_start_r": base.trail_start_r,
              "trail_distance_r": base.trail_distance_r,
              "partial_tp": list(base.partial_tp)}
    for key in ("breakeven_r", "trail_start_r", "trail_distance_r"):
        if key in overrides:
            kwargs[key] = float(overrides[key])
    if "partial_tp" in overrides:
        kwargs["partial_tp"] = [tuple(x) for x in overrides["partial_tp"]]
    return ExitPolicyConfig(**kwargs)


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
    parser.add_argument("--grid", default=None, help="JSON 策略覆盖网格")
    parser.add_argument("--exit-grid", default=None, help="JSON exit_policy 网格（breakeven_r/trail_start_r/trail_distance_r/partial_tp）")
    parser.add_argument("--static", action="store_true", help="不用 ExitPolicy（静态 SL/TP）")
    args = parser.parse_args(argv)

    cfg = load_system_config()
    dcfg = load_distill_config()
    symbol, macro, micro = fetch_history(args.symbol, cfg=cfg, days=None if args.all else args.days, refresh=False)
    decisions = load_or_build(symbol, cfg, macro, micro, step=4, warmup=900, distill_cfg=dcfg)

    if args.read == "llm":
        reads = load_reads(symbol, cfg, decisions)
        covered = [dp for dp in decisions if dp.timestamp in reads]
        if len(covered) < len(decisions):
            print(f"warning: reads {len(covered)}/{len(decisions)} — using covered decisions only")
        decisions = covered
        read_fn = lambda features: reads[features.micro["last"]["open_time"]]
    else:
        read_fn = stub_read

    exit_grid = json.loads(args.exit_grid) if args.exit_grid else None
    grid = json.loads(args.grid) if args.grid else ({} if exit_grid else DEFAULT_GRID)
    base_policy = None if args.static else load_exit_policy(symbol=symbol)

    strategy_values = list(itertools.product(*[grid[k] for k in grid])) if grid else [()]
    exit_values = list(itertools.product(*[exit_grid[k] for k in exit_grid])) if exit_grid else [None]

    results = []
    for sov in strategy_values:
        strategy_overrides = dict(zip(grid, sov)) if grid else {}
        strategy = make_strategy(args.strategy, strategy_overrides)
        for eov in exit_values:
            exit_overrides = dict(zip(exit_grid, eov)) if exit_grid else {}
            policy = None if base_policy is None else make_exit_policy(base_policy, exit_overrides)
            trades = run_backtest(symbol, macro, micro, [strategy], read_fn,
                                  decisions=decisions, exit_policy=policy)
            summary = summarize(trades)
            results.append({
                "strategy": strategy_overrides,
                "exit": (("static" if policy is None else exit_overrides)),
                **{k: summary[k] for k in ("orders", "fills", "win_rate", "avg_r", "total_r")},
            })

    results.sort(key=lambda row: row["total_r"] or 0, reverse=True)
    print(f"{'strategy':<34} {'exit':<42} {'fills':>5} {'win':>6} {'avgR':>8} {'totalR':>8}")
    for row in results:
        print(f"{json.dumps(row['strategy'], ensure_ascii=False):<34} "
              f"{json.dumps(row['exit'], ensure_ascii=False) if isinstance(row['exit'], dict) else row['exit']:<42} "
              f"{row['fills']:>5} {str(row['win_rate']):>6} "
              f"{str(row['avg_r']):>8} {str(row['total_r']):>8}")


if __name__ == "__main__":
    main()
