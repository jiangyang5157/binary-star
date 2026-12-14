"""Backtest 分析：stub vs LLM 读盘（Q1-Q5）+ 沉淀 dataset。

用法：
  python -m src.backtest.analyze XAUT --strategies vp_structure,value_fade
"""
from __future__ import annotations

try:  # 与其它 CLI 一致：加载 .env
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass

import argparse
import json
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.backtest.data import fetch_history
from src.backtest.features import DecisionPoint, load_or_build
from src.backtest.llm_compare import _cache_path, _features_key
from src.backtest.read import stub_read
from src.backtest.runner import BacktestTrade, run_backtest, summarize
from src.pipeline.data import load_system_config, symbol_root
from src.pipeline.distill import load_distill_config
from src.pipeline.read import MarketRead
from src.strategies.base import load_strategies


def load_llm_reads(symbol: str, cfg: dict,
                   decisions: List[DecisionPoint]) -> Dict[int, MarketRead]:
    reads: Dict[int, MarketRead] = {}
    for dp in decisions:
        path = _cache_path(symbol, cfg, _features_key(dp.features))
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
            reads[dp.timestamp] = MarketRead(
                payload["macro"], payload["micro"], payload["reasoning"], payload.get("raw"))
    return reads


def _r(trade: BacktestTrade) -> Optional[float]:
    return trade.result.pnl_r if trade.result.filled else None


def analyze(symbol: str, cfg: dict, macro, micro, decisions: List[DecisionPoint],
            strategies: List[object]) -> dict:
    llm_reads = load_llm_reads(symbol, cfg, decisions)
    coverage = len(llm_reads) / len(decisions) if decisions else 0.0

    stub_trades = run_backtest(symbol, macro, micro, strategies, stub_read, decisions=decisions)
    full_llm = len(llm_reads) == len(decisions)
    llm_trades = (
        run_backtest(symbol, macro, micro, strategies,
                     lambda f: llm_reads[f.micro["last"]["open_time"]],
                     decisions=decisions)
        if full_llm else []
    )

    # Q4: LLM 读盘分布
    macro_dist = Counter()
    micro_dist = Counter()
    agree_macro = 0
    rows = []
    for i, dp in enumerate(decisions):
        stub = stub_read(dp.features)
        llm = llm_reads.get(dp.timestamp)
        if llm:
            macro_dist[llm.macro] += 1
            micro_dist[llm.micro] += 1
            if llm.macro == stub.macro:
                agree_macro += 1
        rows.append({
            "index": dp.index,
            "timestamp": dp.timestamp,
            "stub": {"macro": stub.macro, "micro": stub.micro},
            "llm": ({"macro": llm.macro, "micro": llm.micro, "reasoning": llm.reasoning}
                    if llm else None),
            "stub_trade": _trade_row(stub_trades[i]),
            "llm_trade": _trade_row(llm_trades[i]) if full_llm else None,
        })

    # Q2: 分歧分析（macro 分歧时，stub vs LLM 各自成交的 R）
    disagree_stub_r = sum(_r(stub_trades[i]) or 0.0 for i, row in enumerate(rows)
                          if row["llm"] and row["llm"]["macro"] != row["stub"]["macro"]
                          and _r(stub_trades[i]) is not None)
    disagree_llm_r = sum(_r(llm_trades[i]) or 0.0 for i, row in enumerate(rows)
                         if row["llm"] and row["llm"]["macro"] != row["stub"]["macro"]
                         and full_llm and _r(llm_trades[i]) is not None) if full_llm else None
    disagree_count = sum(1 for row in rows
                         if row["llm"] and row["llm"]["macro"] != row["stub"]["macro"])

    # Q3: 按 stub macro 分组
    regime = {}
    for i, row in enumerate(rows):
        key = row["stub"]["macro"]
        bucket = regime.setdefault(key, {"count": 0, "stub_r": 0.0, "stub_fills": 0})
        bucket["count"] += 1
        value = _r(stub_trades[i])
        if value is not None:
            bucket["stub_r"] += value
            bucket["stub_fills"] += 1

    return {
        "symbol": symbol,
        "decisions": len(decisions),
        "llm_coverage": round(coverage, 3),
        "stub_summary": summarize(stub_trades),
        "llm_summary": summarize(llm_trades) if full_llm else None,
        "llm_read_distribution": {"macro": dict(macro_dist), "micro": dict(micro_dist)},
        "macro_agreement_rate": round(agree_macro / len(decisions), 3) if decisions else None,
        "disagreements": {
            "count": disagree_count,
            "stub_r": round(disagree_stub_r, 4),
            "llm_r": round(disagree_llm_r, 4) if disagree_llm_r is not None else None,
        },
        "by_regime": regime,
        "rows": rows,
    }


def _trade_row(trade: BacktestTrade) -> Optional[dict]:
    if trade.order is None:
        return None
    return {"strategy_id": trade.strategy_id, "order": trade.order,
            "result": asdict(trade.result)}


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="stub vs LLM 读盘分析（Q1-Q5）")
    parser.add_argument("symbol", help="如 XAUT")
    parser.add_argument("--strategies", required=True, help="逗号分隔")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--all", action="store_true", help="用整个 archive（累积）")
    args = parser.parse_args(argv)

    sys_cfg = load_system_config()
    dcfg = load_distill_config()
    names = [n.strip() for n in args.strategies.split(",") if n.strip()]
    symbol, macro, micro = fetch_history(args.symbol, cfg=sys_cfg, days=None if args.all else args.days, refresh=False)
    decisions = load_or_build(symbol, sys_cfg, macro, micro, step=4, warmup=900, distill_cfg=dcfg)
    report = analyze(symbol, sys_cfg, macro, micro, decisions, load_strategies(names))

    # 落盘 dataset
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    base = symbol_root(symbol, sys_cfg) / "backtest" / "analysis" / run_id
    base.mkdir(parents=True, exist_ok=True)
    summary = {k: v for k, v in report.items() if k != "rows"}
    (base / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (base / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    print(f"coverage: {report['llm_coverage']:.1%} | decisions={report['decisions']}")
    print(f"Q1 stub: {report['stub_summary']['total_r']}R over {report['stub_summary']['fills']} fills")
    if report["llm_summary"]:
        print(f"Q1  llm: {report['llm_summary']['total_r']}R over {report['llm_summary']['fills']} fills")
    print(f"Q4 llm macro dist: {report['llm_read_distribution']['macro']}")
    print(f"   llm micro dist: {report['llm_read_distribution']['micro']}")
    print(f"Q2 agreement: {report['macro_agreement_rate']:.1%} | "
          f"disagreements={report['disagreements']['count']} "
          f"stub_r={report['disagreements']['stub_r']} llm_r={report['disagreements']['llm_r']}")
    print(f"Q3 by regime: {report['by_regime']}")
    print(f"archive: {base}")


if __name__ == "__main__":
    main()
