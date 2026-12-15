"""API endpoints for trades and performance metrics（源自 store: decision + audit 产物）。"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api")


def _symbols(symbol: str | None) -> list[str]:
    from src.pipeline.symbol_config import all_symbols
    return [symbol.upper()] if symbol else all_symbols()


@router.get("/performance")
def get_performance(symbol: str | None = None, strategy: str | None = None,
                    source: str = "backtest"):
    """KPI/equity（R 计）：source=backtest（decision+audit）| live（live/trades.jsonl）。"""
    from src.store import query

    symbols = _symbols(symbol)
    trades = query.trades_rows(symbols, None, strategy, source)
    strategies = sorted({t["strategy_id"] for t in trades if t.get("strategy_id")})
    out = query.performance_from(trades, strategies, source)
    # 按 read.macro_confidence 分桶（含 HOLD 决策计数；live 成交无 confidence → 空）
    out["by_confidence"] = query.confidence_stats(symbols) if source != "live" else {}
    return out


@router.get("/trades")
def get_trades(symbol: str | None = None, strategy: str | None = None,
               source: str = "backtest", scope: str = "orders"):
    """逐笔交易（有 order 的 decision + 当前 audit 结果）。

    ``scope=decisions`` 时也包含 HOLD 决策（无 order；``tp_sl_result="HOLD"``）→ 供图表画全部决策。
    """
    from src.store import query

    include_hold = scope == "decisions"
    return {"trades": query.trades_rows(_symbols(symbol), None, strategy, source,
                                        include_hold=include_hold),
            "source": source, "scope": scope}
