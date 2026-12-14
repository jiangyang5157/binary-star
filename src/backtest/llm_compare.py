"""Backtest: LLM 读盘 vs stub 读盘对比（同一批决策点，结果缓存）。"""
from __future__ import annotations

try:  # 与其它 CLI 一致：加载 .env（DEEPSEEK_API_KEY）
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass

import argparse
import hashlib
import json
from dataclasses import asdict
from typing import Dict, List, Optional

from src.backtest.data import fetch_history
from src.backtest.features import DecisionPoint, load_or_build
from src.backtest.read import stub_read
from src.backtest.runner import run_backtest, summarize
from src.pipeline.chart import render_text_snapshots
from src.pipeline.data import RawMarketData, load_system_config, symbol_root
from src.pipeline.distill import load_distill_config
from src.pipeline.read import MarketRead, _build_client, read_market
from src.strategies.base import load_strategies

READ_CACHE_DIR = "reads"


def _features_key(features) -> str:
    """只哈希稳定特征内容（排除 distilled_at 构建时间戳）。

    这样特征缓存被删后重建，只要数据/窗口不变，read 缓存仍然命中；
    之前把 distilled_at 算进去，导致每次重建都让全部 read 失联。
    """
    payload = asdict(features)
    payload.pop("distilled_at", None)
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()[:16]


def _cache_path(symbol: str, cfg: dict, key: str):
    return symbol_root(symbol, cfg) / READ_CACHE_DIR / f"{key}.json"


def build_reads(symbol: str, cfg: dict, sys_cfg: dict, macro, micro,
                decisions: List[DecisionPoint], distill_cfg: dict,
                refresh: bool = False) -> Dict[int, MarketRead]:
    """为每个决策点生成/读取 LLM read，按 features 内容缓存（可续跑）。"""
    reads: Dict[int, MarketRead] = {}
    client = _build_client(sys_cfg)          # 单 client 复用，避免 495 个连接
    total, cached, failed = len(decisions), 0, 0
    for idx, dp in enumerate(decisions):
        key = _features_key(dp.features)
        path = _cache_path(symbol, cfg, key)
        if path.exists() and not refresh:
            payload = json.loads(path.read_text(encoding="utf-8"))
            reads[dp.timestamp] = MarketRead(
                payload["macro"], payload["micro"], payload["reasoning"], payload.get("raw"))
            cached += 1
            continue
        try:
            raw = RawMarketData(
                symbol=symbol, collected_at="",
                macro=[c for c in macro if c.open_time <= dp.timestamp],
                micro=micro[: dp.index + 1],
            )
            bundle = render_text_snapshots(symbol, raw, sys_cfg, distill_cfg)
            read = read_market(dp.features, bundle, sys_cfg, client=client)
            reads[dp.timestamp] = read
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(read), ensure_ascii=False), encoding="utf-8")
        except Exception as exc:            # 单点失败不中断；未缓存的下次补
            failed += 1
            print(f"[{idx + 1}/{total}] FAILED: {exc}", flush=True)
        if (idx + 1) % 10 == 0 or idx + 1 == total:
            print(f"[{idx + 1}/{total}] cached={cached} failed={failed}", flush=True)

    # 持久化 decisions 清单（features），使 read 数据集自包含、可对齐
    manifest = [
        {"index": dp.index, "timestamp": dp.timestamp, "features": asdict(dp.features)}
        for dp in decisions
    ]
    manifest_path = symbol_root(symbol, cfg) / READ_CACHE_DIR / "_decisions.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    # 冻结回测窗口起点：追加新数据时保持已有决策点/reads 稳定
    if decisions and len(micro) > 1:
        interval_ms = micro[-1].open_time - micro[-2].open_time
        first = decisions[0]
        window = {"start_ms": first.timestamp - first.index * interval_ms,
                  "first_index": first.index}
        (manifest_path.parent / "_window.json").write_text(
            json.dumps(window), encoding="utf-8")
    return reads


def compare(symbol: str, cfg: dict, macro, micro, strategies, decisions,
            reads: Dict[int, MarketRead]):
    stub_trades = run_backtest(symbol, macro, micro, strategies, stub_read, decisions=decisions)
    llm_trades = run_backtest(
        symbol, macro, micro, strategies,
        lambda features: reads[features.micro["last"]["open_time"]],
        decisions=decisions,
    )
    return summarize(stub_trades), summarize(llm_trades)


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="LLM read vs stub read（同批决策点）")
    parser.add_argument("symbol", help="如 XAUT")
    parser.add_argument("--strategies", required=True, help="逗号分隔")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--stride", type=int, default=24, help="每 N 个决策点抽 1 个做 LLM 读盘")
    parser.add_argument("--no-refresh", action="store_true", help="不用 Binance 增量补齐")
    parser.add_argument("--all", action="store_true", help="用整个 archive（累积）")
    parser.add_argument("--refresh-reads", action="store_true", help="忽略 LLM read 缓存")
    args = parser.parse_args(argv)

    sys_cfg = load_system_config()
    dcfg = load_distill_config()
    names = [n.strip() for n in args.strategies.split(",") if n.strip()]
    symbol, macro, micro = fetch_history(args.symbol, cfg=sys_cfg, days=None if args.all else args.days,
                                         refresh=not args.no_refresh)
    decisions = load_or_build(symbol, sys_cfg, macro, micro, step=4, warmup=900, distill_cfg=dcfg)
    sample = decisions[:: args.stride]
    print(f"{symbol}: {len(decisions)} decisions, LLM sample = {len(sample)}")

    reads = build_reads(symbol, sys_cfg, sys_cfg, macro, micro, sample, dcfg,
                        refresh=args.refresh_reads)
    strategies = load_strategies(names)
    stub_summary, llm_summary = compare(symbol, sys_cfg, macro, micro, strategies, sample, reads)

    for label, summary in (("stub", stub_summary), ("llm ", llm_summary)):
        print(f"{label}: orders={summary['orders']} fills={summary['fills']} "
              f"win_rate={summary['win_rate']} avg_r={summary['avg_r']} total_r={summary['total_r']}")


if __name__ == "__main__":
    main()
