"""Step 1→5 一条龙：数据 → 蒸馏 → 快照 → LLM 读盘 → 策略 → 仲裁。

结果落盘（生产结构）：
  <SYMBOL>/cache/{klines,derived,distill}                最新一份（覆盖）
  <SYMBOL>/runs/<run_id>/{features.json,decision.json,snapshots/}   历史归档

用法：
  python -m src.pipeline.run XAUT --strategies vp_trend,vp_range
  python -m src.pipeline.run XAUT --strategies vp_trend --collect
  python -m src.pipeline.run XAUT --strategies vp_trend --no-llm     # 无 key 冒烟
"""
from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:  # 与其它 CLI 一致：自动加载 .env（无 dotenv 时静默跳过）
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass

from src.pipeline.arbitrate import arbitrate
from src.pipeline.chart import render_snapshots
from src.pipeline.data import collect, load_raw, load_system_config, persist, symbol_root
from src.pipeline.distill import FeaturePack, distill, load_distill_config, persist as persist_distill
from src.backtest.read_cache import append_live_decision, features_key, write_read
from src.pipeline.read import MarketRead, read_market
from src.execution.adapter import preview_execution
from src.strategies.base import order_dict, Action, MarketContext, load_strategies, system_version
from src.utils.symbol_utils import resolve_symbol

RUN_ID_FORMAT = "%Y%m%d_%H%M%S"


def _prune_runs(base: Path, keep: int) -> None:
    """只保留最近 keep 次运行，超出按 run_id 升序删除。"""
    runs_dir = base / "runs"
    if keep <= 0 or not runs_dir.exists():
        return
    runs = sorted(p for p in runs_dir.iterdir() if p.is_dir())
    for old in runs[:-keep]:
        shutil.rmtree(old, ignore_errors=True)


def _order_dict(action: Optional[Action]) -> Optional[Dict[str, Any]]:
    if action is None or action.order is None:
        return None
    return order_dict(action.order)


def _close_of(pack: FeaturePack, tf: str) -> Optional[float]:
    return ((getattr(pack, tf, {}) or {}).get("last") or {}).get("close")


def _decision_record(run_id: str, run_dt: datetime, symbol: str, read: MarketRead,
                     bundle, actions: List[Action], chosen: Optional[Action],
                     execution: Optional[Any] = None, pack: Optional[FeaturePack] = None) -> Dict[str, Any]:
    return {
        "run_id": run_id,
        "symbol": symbol,
        "generated_at": run_dt.isoformat(),
        "system_version": system_version(),
        "price": {"macro_close": _close_of(pack, "macro"), "micro_close": _close_of(pack, "micro")}
                 if pack is not None else None,
        "read": {"macro": read.macro, "micro": read.micro,
                 "macro_confidence": read.macro_confidence, "reasoning": read.reasoning},
        "actions": [
            {"strategy_id": a.strategy_id, "strategy_version": a.strategy_version,
             "hold": a.is_hold, "direction": a.direction,
             "reference_price": a.reference_price,
             "order": _order_dict(a), "reason": a.meta.get("reason")}
            for a in actions
        ],
        "chosen": None if chosen is None else {
            "strategy_id": chosen.strategy_id, "strategy_version": chosen.strategy_version,
            "order": _order_dict(chosen)},
        "snapshots": {"macro": bundle.macro.png_path, "micro": bundle.micro.png_path},
        "execution": execution.to_dict() if execution is not None else None,
    }


def run(symbol: str, strategies: List[str], sys_cfg: Optional[dict] = None,
        distill_cfg: Optional[dict] = None, client: Optional[Any] = None,
        collect_data: bool = False, data_root: Optional[str] = None,
        stub_read: bool = False, run_id: Optional[str] = None,
        execute: bool = False) -> Dict[str, Any]:
    sys_cfg = sys_cfg or load_system_config()
    if data_root:
        sys_cfg = {**sys_cfg, "data": {**sys_cfg["data"], "root": data_root}}
    dcfg = distill_cfg or load_distill_config()
    symbol = resolve_symbol(symbol, sys_cfg.get("data", {}).get("quote_currency"))
    run_dt = datetime.now(timezone.utc)
    run_id = run_id or run_dt.strftime(RUN_ID_FORMAT)

    # 1) raw data（缓存优先；--collect 或缓存缺失时拉取）
    raw = None if collect_data else load_raw(symbol, sys_cfg)
    if raw is None or (not raw.macro and not raw.micro):
        raw = collect(symbol, sys_cfg)
        persist(raw, sys_cfg)

    # 2) 蒸馏 + 落盘
    pack = distill(raw, dcfg)
    persist_distill(pack, sys_cfg)

    # 2.5) 快照（本次 run 的图落到 runs/<run_id>/snapshots）
    bundle = render_snapshots(symbol, raw, sys_cfg, dcfg, run_id=run_id)

    # 3) LLM 读盘
    read = MarketRead("RANGE", "HOLD", "stub read (--no-llm)") if stub_read else read_market(pack, bundle, sys_cfg, client=client)
    if not stub_read:
        write_read(symbol, sys_cfg, pack, read)   # live read 进 reads/（与 backtest 共享数据集）

    # 4) 策略
    ctx = MarketContext(symbol=symbol, raw=raw, features=pack, read=read)
    strategies = load_strategies(strategies)
    actions = []
    for strategy in strategies:
        action = strategy.evaluate(ctx)
        action.strategy_version = getattr(strategy, "version", "")
        actions.append(action)

    # 5) 仲裁
    chosen = arbitrate(actions)
    # 5a) 登记 live（网格外）决策到 reads/_live.jsonl（sidecar；不动网格 manifest）
    if not stub_read:
        ts = ((pack.micro or {}).get("last") or {}).get("open_time")
        chosen_rec = None
        if chosen is not None and chosen.order is not None:
            chosen_rec = {"strategy_id": chosen.strategy_id,
                          "strategy_version": chosen.strategy_version,
                          "reference_price": chosen.reference_price,
                          "order": order_dict(chosen.order)}
        append_live_decision(symbol, sys_cfg, features_key(pack), ts, run_id, chosen_rec)
    # 5b) 执行预览（dry-run；不触碰交易所）
    execution = preview_execution(chosen, symbol) if execute else None

    # 归档本次运行（features 供进化回放，decision 供审计/归因）
    base = symbol_root(symbol, sys_cfg)
    run_dir = base / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "features.json").write_text(
        json.dumps(asdict(pack), indent=2, default=str), encoding="utf-8")
    (run_dir / "decision.json").write_text(
        json.dumps(_decision_record(run_id, run_dt, symbol, read, bundle, actions, chosen, execution, pack),
                   indent=2, default=str), encoding="utf-8")
    _prune_runs(base, int(sys_cfg["data"].get("runs_keep", 500)))

    return {
        "symbol": symbol, "run_id": run_id, "run_dir": run_dir,
        "read": read, "feature_pack": pack, "snapshot": bundle,
        "actions": actions, "chosen": chosen, "execution": execution,
    }


def format_action(action: Optional[Action]) -> str:
    if action is None or action.is_hold:
        reason = (action.meta.get("reason") if action else None) or "HOLD"
        return f"HOLD ({reason})"
    order = action.order
    ref = f" ref={action.reference_price:.4f}" if action.reference_price is not None else ""
    return (f"{order.direction} {order.kind.upper()} entry={order.entry:.4f} "
            f"tp={order.tp:.4f} sl={order.sl:.4f} rr={order.rr:.2f}{ref}")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Step 1→5 一条龙")
    parser.add_argument("symbol", help="如 XAUT 或 BTC")
    parser.add_argument("--strategies", required=True, help="逗号分隔，如 vp_trend,vp_range")
    parser.add_argument("--collect", action="store_true", help="强制重新拉取数据")
    parser.add_argument("--no-llm", action="store_true", help="跳过 LLM，用保守 stub 读盘（冒烟）")
    parser.add_argument("--data-root", default=None, help="覆盖 data.root")
    parser.add_argument("--execute", action="store_true", help="生成执行预览（dry-run，不下单）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    names = [n.strip() for n in args.strategies.split(",") if n.strip()]
    result = run(args.symbol, names, collect_data=args.collect,
                 data_root=args.data_root, stub_read=args.no_llm, execute=args.execute)
    read: MarketRead = result["read"]

    if args.json:
        payload = {
            "symbol": result["symbol"],
            "run_id": result["run_id"],
            "run_dir": str(result["run_dir"]),
            "read": asdict(read),
            "actions": [
                {"strategy": a.strategy_id, "action": format_action(a), "hold": a.is_hold}
                for a in result["actions"]
            ],
            "chosen": format_action(result["chosen"]),
            "execution": result["execution"].to_dict() if result["execution"] else None,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    pack = result["feature_pack"]
    print(f"symbol: {result['symbol']}  run_id: {result['run_id']}")
    print(f"price : macro={_close_of(pack, 'macro')} micro={_close_of(pack, 'micro')}")
    print(f"read : macro={read.macro} micro={read.micro}")
    print(f"       {read.reasoning}")
    print("strategies:")
    for action in result["actions"]:
        print(f"  - {action.strategy_id:<14} {format_action(action)}")
    chosen = result["chosen"]
    print(f"chosen: {format_action(chosen)}" + (f"  [{chosen.strategy_id}]" if chosen else ""))
    if result.get("execution") is not None:
        preview = result["execution"]
        print(f"execute: {preview.status} direction={preview.direction} "
              f"entry={preview.entry} tp={preview.tp} sl={preview.sl}"
              + (f" qty≈{preview.qty}" if preview.qty is not None else "")
              + (f" | {preview.reason}" if preview.reason else ""))
    print(f"archive: {result['run_dir']}")


if __name__ == "__main__":
    main()
