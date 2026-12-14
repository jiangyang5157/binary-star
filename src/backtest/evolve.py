"""Step 6 — Evolution：从数据集出发，提议配置 → 样本内选优 → 样本外验证 → 采纳/拒绝。

- 目的是让"改参数"这件事**有验证、可复现、可拒绝**，而不是拍脑袋；
- 只读缓存的 LLM reads（零 LLM 成本），输出 evolution.json；
- `--apply` 且被采纳时，才把参数写回策略 config（行级替换，保留注释）。

用法：
  python -m src.backtest.evolve XAUT --strategy vp_structure --all
  python -m src.backtest.evolve XAUT --strategy vp_structure --all --apply
"""
from __future__ import annotations

try:  # 与其它 CLI 一致：加载 .env
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass

import argparse
import itertools
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

from src.backtest.data import fetch_history
from src.backtest.features import DecisionPoint, load_or_build
from src.backtest.llm_compare import _cache_path, _features_key
from src.backtest.read import stub_read
from src.backtest.runner import run_backtest, summarize
from src.backtest.sweep import make_exit_policy, make_strategy
from src.pipeline.data import load_system_config, symbol_root
from src.pipeline.distill import load_distill_config
from src.pipeline.read import MarketRead
from src.execution.exit_policy import ExitPolicyConfig, load_exit_policy
from src.strategies.base import load_strategy_config, strategy_hash
from src.utils.path_utils import resolve_project_root

DEFAULT_GRID = {
    "structural_buffer_atr": [0.75, 1.5, 2.5],
    "target_source": ["macro", "micro"],
}


def load_reads(symbol: str, cfg: dict, decisions: List[DecisionPoint]) -> Dict[int, MarketRead]:
    reads: Dict[int, MarketRead] = {}
    for dp in decisions:
        path = _cache_path(symbol, cfg, _features_key(dp.features))
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
            reads[dp.timestamp] = MarketRead(
                payload["macro"], payload["micro"], payload["reasoning"], payload.get("raw"),
                payload.get("macro_confidence"))
    return reads


def _fitness(summary: dict, min_fills: int) -> float:
    """适应度：总 R，但成交数不足则判为无效（防过拟合到 1-2 笔）。"""
    if (summary.get("fills") or 0) < min_fills:
        return float("-inf")
    return float(summary.get("total_r") or 0.0)


def patch_config_value(path: Path, key: str, value) -> bool:
    """行级替换 `key: value`，保留行尾注释。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith(key + ":"):
            indent = line[: len(line) - len(stripped)]
            comment = ""
            if "#" in line:
                comment = "  " + line[line.index("#"):]
            lines[i] = f"{indent}{key}: {value}{comment}"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return True
    return False


def evolve(symbol: str, macro, micro, decisions: List[DecisionPoint], strategy_name: str,
           read_fn: Callable, grid: Dict[str, list], exit_grid: Optional[Dict[str, list]] = None,
           baseline_policy: Optional[ExitPolicyConfig] = None,
           train_ratio: float = 0.7,
           min_fills: int = 5, min_fills_test: int = 2, margin: float = 1.0) -> dict:
    split = max(1, int(len(decisions) * train_ratio))
    train, test = decisions[:split], decisions[split:]

    base = make_strategy(strategy_name, {})
    base_policy = baseline_policy or load_exit_policy(symbol=symbol)
    base_train = summarize(run_backtest(symbol, macro, micro, [base], read_fn,
                                        decisions=train, exit_policy=base_policy))
    base_test = summarize(run_backtest(symbol, macro, micro, [base], read_fn,
                                       decisions=test, exit_policy=base_policy))

    keys = list(grid)
    exit_keys = list(exit_grid) if exit_grid else []
    strategy_values = list(itertools.product(*[grid[k] for k in keys])) if keys else [()]
    exit_values = list(itertools.product(*[exit_grid[k] for k in exit_keys])) if exit_keys else [()]

    candidates = []
    for sov in strategy_values:
        strategy_overrides = dict(zip(keys, sov)) if keys else {}
        strategy = make_strategy(strategy_name, strategy_overrides)
        for eov in exit_values:
            exit_overrides = dict(zip(exit_keys, eov)) if exit_keys else {}
            policy = make_exit_policy(base_policy, exit_overrides)
            train_summary = summarize(run_backtest(symbol, macro, micro, [strategy], read_fn,
                                                   decisions=train, exit_policy=policy))
            candidates.append({
                "strategy": strategy_overrides,
                "exit": exit_overrides,
                "train": {k: train_summary[k] for k in ("orders", "fills", "win_rate", "avg_r", "total_r")},
                "fitness": _fitness(train_summary, min_fills),
            })
    candidates.sort(key=lambda c: c["fitness"], reverse=True)
    chosen = candidates[0]

    test_strategy = make_strategy(strategy_name, chosen["strategy"])
    test_policy = make_exit_policy(base_policy, chosen["exit"])
    best_test = summarize(run_backtest(symbol, macro, micro, [test_strategy], read_fn,
                                       decisions=test, exit_policy=test_policy))

    accepted = (_fitness(best_test, min_fills_test) > _fitness(base_test, min_fills_test) + margin)
    reason = ("accepted: best train candidate also beats baseline on the held-out split"
              if accepted else
              "rejected: best train candidate does not beat baseline out-of-sample (likely overfit)")
    return {
        "symbol": symbol,
        "strategy": strategy_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "baseline_version": getattr(base, "version", ""),
        "split": {"train": len(train), "test": len(test)},
        "baseline": {
            "train": {k: base_train[k] for k in ("orders", "fills", "win_rate", "avg_r", "total_r")},
            "test": {k: base_test[k] for k in ("orders", "fills", "win_rate", "avg_r", "total_r")},
        },
        "candidates": candidates,
        "chosen": chosen,
        "test_result": {k: best_test[k] for k in ("orders", "fills", "win_rate", "avg_r", "total_r")},
        "accepted": accepted,
        "reason": reason,
    }


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="策略进化（提议→验证→采纳）")
    parser.add_argument("symbol", help="如 XAUT")
    parser.add_argument("--strategy", default="vp_structure")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--all", action="store_true", help="用冻结窗口（累积）")
    parser.add_argument("--stub", action="store_true", help="用 stub read")
    parser.add_argument("--grid", default=None, help="JSON 策略网格")
    parser.add_argument("--exit-grid", default=None, help="JSON exit_policy 网格")
    parser.add_argument("--apply", action="store_true", help="被采纳时写回策略 config（exit 参数待 per-symbol 落地）")
    args = parser.parse_args(argv)

    sys_cfg = load_system_config()
    dcfg = load_distill_config()
    symbol, macro, micro = fetch_history(args.symbol, cfg=sys_cfg,
                                         days=None if args.all else args.days, refresh=False)
    decisions = load_or_build(symbol, sys_cfg, macro, micro, step=4, warmup=900, distill_cfg=dcfg)

    if args.stub:
        read_fn = stub_read
    else:
        reads = load_reads(symbol, sys_cfg, decisions)
        decisions = [dp for dp in decisions if dp.timestamp in reads]
        read_fn = lambda f: reads[f.micro["last"]["open_time"]]

    grid = json.loads(args.grid) if args.grid else ({} if args.exit_grid else DEFAULT_GRID)
    exit_grid = json.loads(args.exit_grid) if args.exit_grid else None
    report = evolve(symbol, macro, micro, decisions, args.strategy, read_fn, grid,
                    exit_grid=exit_grid)

    config_path = Path(resolve_project_root()) / "config" / "strategies" / args.strategy / "config.yaml"
    if args.apply and report["accepted"] and report["chosen"].get("strategy"):
        for key, value in report["chosen"]["strategy"].items():
            patch_config_value(config_path, key, value)
        report["applied"] = {
            "overrides": report["chosen"]["strategy"],
            "new_version": strategy_hash(args.strategy),
        }

    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    base = symbol_root(symbol, sys_cfg) / "evolution" / run_id
    base.mkdir(parents=True, exist_ok=True)
    (base / "evolution.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    print(f"strategy={report['strategy']} split={report['split']}")
    print(f"  baseline test : {report['baseline']['test']}")
    print(f"  best candidate: {report['chosen']['strategy']} + {report['chosen']['exit']} "
          f"(train {report['chosen']['train']})")
    print(f"  candidate test: {report['test_result']}")
    print(f"  accepted={report['accepted']} | {report['reason']}")
    if "applied" in report:
        print(f"  applied -> new_version={report['applied']['new_version']}")
    print(f"archive: {base}")


if __name__ == "__main__":
    main()
