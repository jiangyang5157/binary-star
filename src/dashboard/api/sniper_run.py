"""Live loop control API — start/stop/status for the new LiveRunner."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

router = APIRouter(prefix="/api/sniper")
log = logging.getLogger("LiveLoopAPI")


class SniperStartRequest(BaseModel):
    symbol_prefix: str
    trade: bool = False
    balance: float | None = None
    risk_per_trade: float | None = None
    llm: bool = False
    strategies: str = "vp_structure,value_fade"


@router.post("/start")
def sniper_start(req: SniperStartRequest, data_root: str = Query("")):
    """启动新架构 LiveRunner（单 symbol、策略可多选）。"""
    from src.execution.live_runner import LiveRunner, get_runner, set_runner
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
    if len(symbols) != 1:
        raise HTTPException(status_code=400, detail="新执行循环一次只跑一个 symbol")

    runner = get_runner()
    if runner is not None and runner.running:
        raise HTTPException(status_code=409,
                            detail=f"Live loop already running: {runner.symbol}")

    cap = req.balance if req.balance and req.balance > 0 else 100.0
    risk_usdt = cap * req.risk_per_trade if req.risk_per_trade else 1.0
    names = [n.strip() for n in (req.strategies or "").split(",") if n.strip()]
    if not names:
        raise HTTPException(status_code=400, detail="至少选择一个策略")

    runner = LiveRunner(
        symbols[0], names, load_system_config(),
        dry_run=not req.trade, cap_usdt=cap, risk_usdt=risk_usdt,
    )
    set_runner(runner)
    log.info("Live loop started | symbol=%s | strategies=%s | dry_run=%s | cap=%.2f | risk=%.2f",
             symbols[0], names, not req.trade, cap, risk_usdt)
    return runner.start()


@router.post("/stop")
def sniper_stop(data_root: str = Query("")):
    """停止新架构 LiveRunner（不自动平仓）。"""
    from src.execution.live_runner import get_runner

    runner = get_runner()
    if runner is None or not runner.running:
        raise HTTPException(status_code=404, detail="No live loop is running")
    log.info("Live loop stopping | symbol=%s", runner.symbol)
    return runner.stop()


@router.get("/status")
def sniper_status() -> dict:
    from src.execution.live_runner import get_runner

    runner = get_runner()
    if runner is None:
        return {"running": False, "symbol": None, "position": None, "events": []}
    return runner.status()
