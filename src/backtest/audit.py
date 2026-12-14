"""Step 6 — Audit：按 (strategy_id, strategy_version) 汇总回测结果。

输出是 Evolution 的输入：每个策略在数据集上的 orders/fills/win_rate/avg_r/total_r，
以及"多策略 + 仲裁"的组合结果。只读缓存的 LLM reads，零 LLM 成本。

用法：
  python -m src.backtest.audit XAUT --strategies vp_trend,vp_range --all
"""
from __future__ import annotations

try:  # 与其它 CLI 一致：加载 .env
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass

import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

from src.backtest.data import fetch_history
from src.backtest.features import DecisionPoint, load_or_build
from src.backtest.llm_compare import _cache_path, _features_key
from src.backtest.read import stub_read
from src.backtest.runner import BacktestTrade, run_backtest, summarize
from src.pipeline.data import load_system_config, symbol_root
from src.pipeline.distill import load_distill_config
from src.pipeline.read import MarketRead
from src.strategies.base import load_strategies
from src.execution.exit_policy import load_exit_policy


def current_signature(symbol: str, names: List[str]) -> dict:
    """Audit 的输入指纹：策略版本 + exit 参数 + 数据集大小 + 窗口起点。

    输入不变 → 重算结果逐位相同 → 可以跳过。
    """
    sys_cfg = load_system_config()
    strategies = load_strategies(names)
    ep = load_exit_policy(symbol=symbol)
    base = symbol_root(symbol, sys_cfg)
    reads_count = 0
    dec_path = base / "reads" / "_decisions.json"
    if dec_path.is_file():
        try:
            reads_count = len(json.loads(dec_path.read_text(encoding="utf-8")))
        except Exception:
            reads_count = 0
    window_start = None
    win_path = base / "reads" / "_window.json"
    if win_path.is_file():
        try:
            window_start = (json.loads(win_path.read_text(encoding="utf-8")) or {}).get("start_ms")
        except Exception:
            window_start = None
    return {
        "strategies": {s.id: s.version for s in strategies},
        "exit_policy": asdict(ep),
        "reads": reads_count,
        "window_start": window_start,
    }


def latest_audit(symbol: str) -> Optional[dict]:
    """最新一份 audit.json（没有则 None）。"""
    base = symbol_root(symbol, load_system_config()) / "audit"
    if not base.is_dir():
        return None
    dirs = sorted(p for p in base.iterdir() if (p / "audit.json").is_file())
    if not dirs:
        return None
    try:
        return json.loads((dirs[-1] / "audit.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def is_up_to_date(symbol: str, names: List[str]) -> tuple[bool, Optional[str]]:
    """当前输入指纹是否与最新 audit 一致；返回 (up_to_date, latest_run_id)。"""
    latest = latest_audit(symbol)
    if not latest or not latest.get("signature"):
        return False, None
    # 用 JSON 规范化比较（tuples <-> lists 的差异要抹平）
    stored = json.dumps(latest["signature"], sort_keys=True, default=str)
    current = json.dumps(current_signature(symbol, names), sort_keys=True, default=str)
    return stored == current, latest.get("run_id")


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


def _extra_stats(trades: List[BacktestTrade]) -> dict:
    """MAE/MFE、持仓时间、最大回撤（从旧 audit 的指标思路重实现，无旧耦合）。"""
    filled = [t.result for t in trades if t.result and t.result.filled]
    pnls = [r.pnl_r for r in filled if r.pnl_r is not None]
    held = [r.bars_held for r in filled if r.bars_held is not None]
    to_fill = [r.bars_to_fill for r in filled if r.bars_to_fill is not None]
    mae = [r.mae_r for r in filled if r.mae_r is not None]
    mfe = [r.mfe_r for r in filled if r.mfe_r is not None]
    unfilled = [t.result.unfilled_proximity_r for t in trades
                if t.order is not None and not t.result.filled
                and t.result.unfilled_proximity_r is not None]

    cum = peak = drawdown = 0.0
    for pnl in pnls:
        cum += pnl
        peak = max(peak, cum)
        drawdown = min(drawdown, cum - peak)

    return {
        "avg_bars_held": round(sum(held) / len(held), 1) if held else None,
        "avg_bars_to_fill": round(sum(to_fill) / len(to_fill), 1) if to_fill else None,
        "avg_mae_r": round(sum(mae) / len(mae), 3) if mae else None,
        "avg_mfe_r": round(sum(mfe) / len(mfe), 3) if mfe else None,
        "max_drawdown_r": round(drawdown, 3),
        "avg_unfilled_proximity_r": round(sum(unfilled) / len(unfilled), 3) if unfilled else None,
    }


def _trade_row(trade: BacktestTrade) -> Optional[dict]:
    if trade.order is None:
        return None
    return {
        "timestamp": trade.timestamp,
        "strategy_id": trade.strategy_id,
        "strategy_version": trade.strategy_version,
        "order": trade.order,
        "result": asdict(trade.result),
    }


def build_audit(symbol: str, macro, micro, decisions: List[DecisionPoint],
                strategies: List[object], read_fn: Callable,
                read_source: str = "llm", exit_policy=None) -> dict:
    by_strategy: Dict[str, dict] = {}
    for strategy in strategies:
        trades = run_backtest(symbol, macro, micro, [strategy], read_fn, decisions=decisions,
                              exit_policy=exit_policy)
        by_strategy[getattr(strategy, "id", "?")] = {
            "strategy_version": getattr(strategy, "version", ""),
            **summarize(trades),
            **_extra_stats(trades),
            "trades": [_trade_row(t) for t in trades if t.order is not None],
        }
    combined = run_backtest(symbol, macro, micro, strategies, read_fn, decisions=decisions,
                            exit_policy=exit_policy)
    return {
        "symbol": symbol,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "read_source": read_source,
        "exit_policy": "static" if exit_policy is None else "managed",
        "decisions": len(decisions),
        "by_strategy": by_strategy,
        "combined": {**summarize(combined), **_extra_stats(combined)},
    }


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="按策略/版本汇总回测结果（Audit）")
    parser.add_argument("symbol", help="如 XAUT")
    parser.add_argument("--strategies", required=True, help="逗号分隔")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--all", action="store_true", help="用冻结窗口（累积）")
    parser.add_argument("--stub", action="store_true", help="用 stub read（否则用缓存的 LLM reads）")
    parser.add_argument("--static", action="store_true", help="不用 ExitPolicy（静态 SL/TP，旧行为）")
    args = parser.parse_args(argv)

    sys_cfg = load_system_config()
    dcfg = load_distill_config()
    names = [n.strip() for n in args.strategies.split(",") if n.strip()]
    symbol, macro, micro = fetch_history(args.symbol, cfg=sys_cfg,
                                         days=None if args.all else args.days, refresh=False)
    decisions = load_or_build(symbol, sys_cfg, macro, micro, step=4, warmup=900, distill_cfg=dcfg)
    strategies = load_strategies(names)

    if args.stub:
        read_fn, read_source = stub_read, "stub"
    else:
        reads = load_reads(symbol, sys_cfg, decisions)
        covered = [dp for dp in decisions if dp.timestamp in reads]
        if len(covered) < len(decisions):
            print(f"warning: reads {len(covered)}/{len(decisions)} — using covered decisions only")
        decisions = covered
        read_fn, read_source = (lambda f: reads[f.micro["last"]["open_time"]]), "llm"

    exit_policy = None if args.static else load_exit_policy(symbol=symbol)
    report = build_audit(symbol, macro, micro, decisions, strategies, read_fn, read_source,
                         exit_policy=exit_policy)

    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    report["run_id"] = run_id
    report["signature"] = current_signature(symbol, names)
    base = symbol_root(symbol, sys_cfg) / "audit" / run_id
    base.mkdir(parents=True, exist_ok=True)
    (base / "audit.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    print(f"decisions={report['decisions']} read={read_source}")
    for name, bucket in report["by_strategy"].items():
        print(f"  {name:<14} v={bucket['strategy_version']} orders={bucket['orders']} "
              f"fills={bucket['fills']} win={bucket['win_rate']} totalR={bucket['total_r']} "
              f"| avgR={bucket['avg_r']} mae={bucket['avg_mae_r']} mfe={bucket['avg_mfe_r']} "
              f"held={bucket['avg_bars_held']} dd={bucket['max_drawdown_r']}")
    print(f"  combined       orders={report['combined']['orders']} fills={report['combined']['fills']} "
          f"totalR={report['combined']['total_r']}")
    print(f"archive: {base}")


if __name__ == "__main__":
    main()
