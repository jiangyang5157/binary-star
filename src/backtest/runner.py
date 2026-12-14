"""Backtest 回放器：逐 bar 重算特征 → read → 策略 → 仲裁 → 纸面成交。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from src.backtest.simulator import TradeResult, simulate_order
from src.pipeline.arbitrate import arbitrate
from src.backtest.features import DecisionPoint, build_decisions
from src.pipeline.data import Candle, RawMarketData
from src.execution.exit_policy import pending_fill_window
from src.pipeline.distill import load_distill_config
from src.strategies.base import Action, MarketContext, order_dict


@dataclass
class BacktestTrade:
    index: int
    timestamp: int
    read: Dict[str, Any]
    strategy_id: str
    strategy_version: str
    reference_price: Optional[float]
    order: Optional[Dict[str, Any]]
    result: TradeResult


def run_backtest(symbol: str, macro_candles: List[Candle], micro_candles: List[Candle],
                 strategies: List[Any], read_fn: Callable,
                 distill_cfg: Optional[dict] = None, step: int = 4,
                 warmup: int = 900, fill_window: Optional[int] = None,
                 taker_fee: float = 0.0004,
                 decisions: Optional[List[DecisionPoint]] = None,
                 exit_policy=None) -> List[BacktestTrade]:
    """从 warmup 开始，每 step 根 micro bar 做一次决策并纸面成交。

    ``decisions`` 可传入预计算（并缓存）的决策点，参数扫描时复用；
    不传则现场构建。
    """
    if decisions is None:
        distill_cfg = distill_cfg or load_distill_config()
        decisions = build_decisions(symbol, macro_candles, micro_candles, step, warmup, distill_cfg)
    if fill_window is None:
        fill_window = pending_fill_window()

    trades: List[BacktestTrade] = []
    for dp in decisions:
        features = dp.features
        read = read_fn(features)
        # 给策略提供决策点的原始 K 线（range-quality 等结构判断需要）
        raw = RawMarketData(
            symbol=symbol, collected_at="",
            macro=[c for c in macro_candles if c.open_time <= dp.timestamp],
            micro=micro_candles[: dp.index + 1],
        )
        ctx = MarketContext(symbol=symbol, raw=raw, features=features, read=read)

        actions: List[Action] = []
        for strategy in strategies:
            action = strategy.evaluate(ctx)
            action.strategy_version = getattr(strategy, "version", "")
            actions.append(action)
        chosen = arbitrate(actions)

        forward = micro_candles[dp.index + 1:]
        if chosen is not None and chosen.order is not None:
            result = simulate_order(chosen.order, forward, taker_fee, fill_window,
                                    exit_policy=exit_policy)
        else:
            result = TradeResult(filled=False, exit_reason="hold")

        trades.append(BacktestTrade(
            index=dp.index, timestamp=dp.timestamp,
            read={"macro": read.macro, "micro": read.micro, "macro_confidence": read.macro_confidence},
            strategy_id=chosen.strategy_id if chosen else "",
            strategy_version=chosen.strategy_version if chosen else "",
            reference_price=chosen.reference_price if chosen else None,
            order=order_dict(chosen.order) if (chosen and chosen.order) else None,
            result=result,
        ))
    return trades


def persist_backtest(trades: List[BacktestTrade], summary: Dict[str, Any],
                     symbol: str, cfg: dict, run_id: Optional[str] = None):
    """把回测 trades + summary 落盘到 <SYMBOL>/backtest/runs/<run_id>/。"""
    import json
    from dataclasses import asdict
    from datetime import datetime, timezone
    from src.pipeline.data import symbol_root

    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    base = symbol_root(symbol, cfg) / "backtest" / "runs" / run_id
    base.mkdir(parents=True, exist_ok=True)
    (base / "trades.json").write_text(
        json.dumps([asdict(t) for t in trades], indent=2, default=str), encoding="utf-8")
    (base / "summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return base


def summarize(trades: List[BacktestTrade]) -> Dict[str, Any]:
    """fills=已成交；closed=已平仓（有 pnl）；open=成交但数据走完仍未出场（不计胜负/总R）。"""
    orders = [t for t in trades if t.order is not None]
    fills = [t for t in orders if t.result.filled]
    closed = [t for t in fills if t.result.pnl_r is not None]
    still_open = [t for t in fills if t.result.pnl_r is None]
    pnls = [t.result.pnl_r for t in closed]
    wins = [p for p in pnls if p > 0]

    by_strategy: Dict[str, Dict[str, Any]] = {}
    for trade in trades:
        bucket = by_strategy.setdefault(trade.strategy_id or "hold",
                                        {"orders": 0, "fills": 0, "closed": 0, "open": 0,
                                         "wins": 0, "pnls": []})
        if trade.order is not None:
            bucket["orders"] += 1
        if trade.result.filled:
            bucket["fills"] += 1
            if trade.result.pnl_r is not None:
                bucket["closed"] += 1
                bucket["pnls"].append(trade.result.pnl_r)
                if trade.result.pnl_r > 0:
                    bucket["wins"] += 1
            else:
                bucket["open"] += 1
    for bucket in by_strategy.values():
        ps = bucket.pop("pnls")
        bucket["win_rate"] = round(bucket["wins"] / bucket["closed"], 3) if bucket["closed"] else None
        bucket["total_r"] = round(sum(ps), 4) if ps else None

    return {
        "decisions": len(trades),
        "orders": len(orders),
        "fills": len(fills),
        "closed": len(closed),
        "open": len(still_open),
        "wins": len(wins),
        "win_rate": round(len(wins) / len(closed), 3) if closed else None,
        "avg_r": round(sum(pnls) / len(pnls), 4) if pnls else None,
        "total_r": round(sum(pnls), 4) if pnls else None,
        "by_strategy": by_strategy,
    }
