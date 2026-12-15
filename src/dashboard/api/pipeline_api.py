"""Dashboard pipeline API — symbols / overview / history / audit-history / run-once.

数据源 = 新架构 store（decision / audit / patch 产物）。只读；`POST /api/run/{symbol}` 触发
一次 dry-run one-off（1→4，不执行下单）。
"""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Query


router = APIRouter(prefix="/api", tags=["Dashboard"])

DEFAULT_STRATEGIES = "vp_trend,vp_range"


def _symbols() -> List[str]:
    from src.pipeline.symbol_config import all_symbols
    return all_symbols()


def _symbol_config(symbol: str) -> Dict[str, Any]:
    from src.execution.exit_policy import load_exit_policy
    from src.pipeline.symbol_config import load_symbol_config

    cfg = load_symbol_config(symbol)
    policy = load_exit_policy(symbol=symbol)
    return {
        "precision_qty": cfg.get("precision_qty"),
        "precision_price": cfg.get("precision_price"),
        "min_order_qty": cfg.get("min_order_qty"),
        "sl_slippage_buffer": cfg.get("sl_slippage_buffer"),
        "exit_policy": {
            "breakeven_r": policy.breakeven_r,
            "trail_start_r": policy.trail_start_r,
            "trail_distance_r": policy.trail_distance_r,
            "partial_tp": [list(x) for x in policy.partial_tp],
        },
    }


@router.get("/symbols")
def symbols() -> Dict[str, Any]:
    return {"symbols": _symbols()}


@router.get("/overview/{symbol}")
def overview(symbol: str) -> Dict[str, Any]:
    from src.store import artifacts, query

    symbol = symbol.upper()
    if symbol not in _symbols():
        raise HTTPException(status_code=404, detail=f"unknown symbol {symbol}")
    rows = query.decision_rows(symbol)
    latest = rows[-1] if rows else None
    audits = artifacts.list_artifacts("audit", symbol)
    patches = artifacts.list_patches(symbol)
    return {
        "symbol": symbol,
        "decision": latest,
        "audit": audits[-1] if audits else None,
        "patches": patches[:5],
        "config": _symbol_config(symbol),
    }


@router.get("/dataset/status/{symbol}")
def dataset_status(symbol: str) -> Dict[str, Any]:
    """数据集新鲜度：当前版本 vs 现有 decision 用的版本（页面顶部提示"该重跑了"）。"""
    from src.store import query

    symbol = symbol.upper()
    if symbol not in _symbols():
        raise HTTPException(status_code=404, detail=f"unknown symbol {symbol}")
    return query.dataset_status(symbol)


@router.get("/history/{symbol}")
def history(symbol: str, limit: int = Query(default=30, ge=1, le=200)) -> Dict[str, Any]:
    """最近 N 个决策（按 ts 倒序）。"""
    from src.store import query

    symbol = symbol.upper()
    rows = query.decision_rows(symbol)[::-1][:limit]
    out: List[Dict[str, Any]] = []
    for r in rows:
        chosen = r.get("chosen") or {}
        order = chosen.get("order") or {}
        read = r.get("read") or {}
        out.append({
            "run_id": r.get("key"),
            "key": r.get("key"),
            "ts": r.get("ts"),
            "generated_at": r.get("observed_at"),
            "macro": read.get("macro"),
            "micro": read.get("micro"),
            "confidence": read.get("macro_confidence"),
            "status": r.get("status"),
            "kind": r.get("kind"),
            "pnl_r": r.get("pnl_r"),
            "chosen": None if not chosen else {
                "strategy": chosen.get("strategy_id"),
                "direction": chosen.get("direction"),
                "kind": order.get("kind"),
                "entry": order.get("entry"),
                "tp": order.get("tp"),
                "sl": order.get("sl"),
                "rr": order.get("rr"),
            },
        })
    return {"symbol": symbol, "runs": out}


@router.get("/audit-history/{symbol}")
def audits_history(symbol: str, limit: int = Query(default=10, ge=1, le=200)) -> Dict[str, Any]:
    """最近 N 条已定结果（audit 产物，按 ts 倒序）。"""
    from src.store import artifacts

    symbol = symbol.upper()
    audits = artifacts.list_artifacts("audit", symbol)[::-1][:limit]
    rows: List[Dict[str, Any]] = []
    for a in audits:
        o = a.get("outcome") or {}
        rows.append({
            "run_id": str(a.get("decision_key") or a.get("key") or ""),
            "key": a.get("key"),
            "decision_key": a.get("decision_key"),
            "ts": a.get("ts"),
            "generated_at": a.get("created_at"),
            "exit_reason": o.get("exit_reason"),
            "pnl_r": o.get("pnl_r"),
            "filled": o.get("filled"),
            "bars_held": o.get("bars_held"),
        })
    return {"symbol": symbol, "audits": rows}


@router.get("/run/plan/{symbol}")
def run_plan(symbol: str, ts: str = Query(default="now"),
             strategies: str = Query(default=DEFAULT_STRATEGIES)) -> Dict[str, Any]:
    """预检（本地、不拉网络）：这次 one-off 会复用/新建什么、会调几次 LLM。"""
    from src.pipeline.data import load_system_config
    from src.stages import common
    from src.stages.run import run_plan as _plan
    from src.utils.symbol_utils import resolve_symbol

    cfg = load_system_config()
    symbol = resolve_symbol(symbol, (cfg.get("data") or {}).get("quote_currency"))
    names = [n.strip() for n in strategies.split(",") if n.strip()]
    try:
        t = common.parse_ts(ts.strip() if ts else "now", cfg)
    except Exception:
        raise HTTPException(status_code=400, detail=f"invalid ts: {ts}")
    return _plan(symbol, t, names, cfg)


@router.get("/patches/{symbol}")
def patches(symbol: str, limit: int = Query(default=20, ge=1, le=100)) -> Dict[str, Any]:
    """进化（patch）历史 + 当前 selection 概况（供 Run 页）。"""
    from src.stages.patch import DEFAULT_GRID
    from src.store import artifacts, query

    symbol = symbol.upper()
    if symbol not in _symbols():
        raise HTTPException(status_code=404, detail=f"unknown symbol {symbol}")
    rows = query.decision_rows(symbol)
    orders = [r for r in rows if r.get("chosen")]
    items = artifacts.list_patches(symbol)
    return {
        "symbol": symbol,
        "selection": {"decisions": len(rows), "orders": len(orders),
                      "audits": sum(1 for r in rows if r.get("audit"))},
        "default_grid": DEFAULT_GRID,
        "patches": items[:limit],
    }


@router.post("/run/{symbol}")
def run_once(symbol: str, strategies: str = Query(default=DEFAULT_STRATEGIES),
             ts: str = Query(default="now")) -> Dict[str, Any]:
    """跑一次 one-off（1→4；dry-run 不下单），返回链路产物 + 复用/LLM 情况。"""
    from src.pipeline.data import load_system_config
    from src.stages import common
    from src.stages.run import run_one
    from src.store import keys
    from src.utils.symbol_utils import resolve_symbol

    cfg = load_system_config()
    symbol = resolve_symbol(symbol, (cfg.get("data") or {}).get("quote_currency"))
    names = [n.strip() for n in strategies.split(",") if n.strip()]
    try:
        t = common.parse_ts(ts.strip() if ts else "now", cfg)
    except Exception:
        raise HTTPException(status_code=400, detail=f"invalid ts: {ts}")
    try:
        result = run_one(symbol, t, names, cfg, ensure=True)
    except Exception as exc:  # pragma: no cover - surfaced to the UI
        raise HTTPException(status_code=500, detail=f"pipeline failed: {exc}")
    dkey = result.get("decision_key")
    t_num = int(result.get("ts") or t)
    return {
        "run_id": dkey, "ts": t_num, "ts_iso": keys.iso_of(t_num), "symbol": symbol,
        "strategies": names,
        "feature_key": result.get("feature_key"), "read_key": result.get("read_key"),
        "decision_key": dkey,
        "reused": result.get("reused") or {}, "llm_called": bool(result.get("llm_called")),
        "would_call_llm": result.get("would_call_llm"),
        "read": result.get("read"), "actions": result.get("actions") or [],
        "chosen": result.get("chosen"), "error": result.get("error"),
        "decision": {"key": dkey, "ts": t_num, "read": result.get("read"),
                     "actions": result.get("actions") or [], "chosen": result.get("chosen")},
    }
