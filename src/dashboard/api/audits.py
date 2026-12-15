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
    return query.performance_from(trades, strategies, source)


@router.get("/trades")
def get_trades(symbol: str | None = None, strategy: str | None = None,
               source: str = "backtest"):
    """逐笔交易（有 order 的 decision + 当前 audit 结果）。"""
    from src.store import query

    return {"trades": query.trades_rows(_symbols(symbol), None, strategy, source),
            "source": source}
