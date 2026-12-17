"""Live loop control API — start/stop/status for the new LiveRunner."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

router = APIRouter(prefix="/api/loop")
log = logging.getLogger("LiveLoopAPI")


class LoopStartRequest(BaseModel):
    symbol_prefix: str
    trade: bool = False
    balance: float | None = None
    risk_per_trade: float | None = None
    llm: bool = False
    strategies: str = "vp_trend,vp_range"
    strategy: str = ""   # P2c 单策略（推荐）；缺省走 legacy strategies


@router.post("/start")
def loop_start(req: LoopStartRequest, data_root: str = Query("")):
    """启动新架构 LiveRunner（单 symbol、策略可多选）。"""
    from src.execution.live_runner import start_runners
    from src.pipeline.data import load_system_config
    from src.pipeline.symbol_config import all_symbols
    from src.utils.symbol_utils import resolve_symbols

    try:
        symbols = resolve_symbols((req.symbol_prefix or "").strip())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    supported = all_symbols()
    unknown = [sym for sym in symbols if sym not in supported]
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown symbol(s): {', '.join(unknown)}. Supported: {', '.join(supported)}",
        )

    cap = req.balance if req.balance and req.balance > 0 else 100.0
    risk_usdt = cap * req.risk_per_trade if req.risk_per_trade else 1.0
    from src.stages import common as _common
    if req.strategy:
        try:
            names = [_common.resolve_strategy(sym, req.strategy) for sym in symbols]
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        if len(set(names)) != 1:
            raise HTTPException(status_code=400, detail="单策略 run 要求所有 symbol 使用同一策略")
        names = [names[0]]
    else:
        names = [n.strip() for n in (req.strategies or "").split(",") if n.strip()]
    if not names:
        raise HTTPException(status_code=400, detail="至少选择一个策略")
    if len(names) != 1 and req.strategy:
        raise HTTPException(status_code=400, detail="单策略 run 只能选一个策略")

    log.info("Live loops starting | symbols=%s | strategies=%s | dry_run=%s | cap=%.2f | risk=%.2f",
             symbols, names, not req.trade, cap, risk_usdt)
    return start_runners(symbols, names, load_system_config(), dry_run=not req.trade,
                         cap_usdt=cap, risk_usdt=risk_usdt)


@router.post("/stop")
def loop_stop(data_root: str = Query("")):
    """停止新架构 LiveRunner（不自动平仓）。"""
    from src.execution.live_runner import get_runners, stop_runners

    if not any(r.running for r in get_runners().values()):
        raise HTTPException(status_code=404, detail="No live loop is running")
    log.info("Live loops stopping")
    return stop_runners()


@router.get("/status")
def loop_status() -> dict:
    from src.execution.live_runner import status_all

    return status_all()
