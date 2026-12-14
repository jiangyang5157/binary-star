"""Dashboard v3 API — 新架构（data→distill→read→strategies→arbitrate→execute）。

数据源：storage/prod/<SYMBOL>/{runs,audit,evolution}/；只读为主，
`POST /api/v3/run/{symbol}` 触发一次 dry-run pipeline（不执行下单）。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from src.utils.path_utils import resolve_project_root

router = APIRouter(prefix="/api", tags=["Dashboard"])

DEFAULT_STRATEGIES = "vp_structure,value_fade"

from src.execution.live_runner import get_runner, set_runner


def _storage_root() -> Path:
    root = es = None
    import os
    import yaml
    project = Path(resolve_project_root())
    sys_yaml = project / "config" / "system.yaml"
    root = "storage/prod"
    if sys_yaml.exists():
        cfg = yaml.safe_load(sys_yaml.read_text(encoding="utf-8")) or {}
        root = (cfg.get("data") or {}).get("root") or root
    return project / root


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _symbols() -> List[str]:
    root = _storage_root()
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_dir())


def _latest_run(symbol: str) -> Optional[Dict[str, Any]]:
    runs_dir = _storage_root() / symbol / "runs"
    if not runs_dir.is_dir():
        return None
    runs = sorted((p for p in runs_dir.iterdir() if p.is_dir()), reverse=True)
    for run in runs:
        decision = _read_json(run / "decision.json")
        if decision is not None:
            decision["_run_id"] = run.name
            return decision
    return None


def _latest_json(symbol: str, category: str) -> Optional[Dict[str, Any]]:
    base = _storage_root() / symbol / category
    if not base.is_dir():
        return None
    dirs = sorted((p for p in base.iterdir() if p.is_dir()), reverse=True)
    for d in dirs:
        payload = _read_json(d / f"{category}.json")
        if payload is not None:
            payload["_run_id"] = d.name
            return payload
    return None


def _symbol_config(symbol: str) -> Dict[str, Any]:
    from src.pipeline.symbol_config import load_symbol_config
    from src.execution.exit_policy import load_exit_policy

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
    symbol = symbol.upper()
    if not (_storage_root() / symbol).is_dir():
        raise HTTPException(status_code=404, detail=f"unknown symbol {symbol}")
    decision = _latest_run(symbol)
    return {
        "symbol": symbol,
        "decision": decision,
        "audit": _latest_json(symbol, "audit"),
        "evolution": _latest_json(symbol, "evolution"),
        "config": _symbol_config(symbol),
    }


@router.get("/history/{symbol}")
def history(symbol: str, limit: int = Query(default=30, ge=1, le=200)) -> Dict[str, Any]:
    symbol = symbol.upper()
    runs_dir = _storage_root() / symbol / "runs"
    if not runs_dir.is_dir():
        return {"symbol": symbol, "runs": []}
    runs = sorted((p for p in runs_dir.iterdir() if p.is_dir()), reverse=True)[:limit]
    rows: List[Dict[str, Any]] = []
    for run in runs:
        decision = _read_json(run / "decision.json")
        if decision is None:
            continue
        read = decision.get("read") or {}
        chosen = decision.get("chosen")
        order = (chosen or {}).get("order") or {}
        rows.append({
            "run_id": run.name,
            "generated_at": decision.get("generated_at"),
            "macro": read.get("macro"),
            "micro": read.get("micro"),
            "confidence": read.get("macro_confidence"),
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
    return {"symbol": symbol, "runs": rows}


@router.get("/audit-history/{symbol}")
def audits_history(symbol: str, limit: int = Query(default=10, ge=1, le=50)) -> Dict[str, Any]:
    symbol = symbol.upper()
    base = _storage_root() / symbol / "audit"
    if not base.is_dir():
        return {"symbol": symbol, "audits": []}
    dirs = sorted((p for p in base.iterdir() if p.is_dir()), reverse=True)[:limit]
    rows: List[Dict[str, Any]] = []
    for d in dirs:
        payload = _read_json(d / "audit.json")
        if payload is None:
            continue
        by = payload.get("by_strategy") or {}
        rows.append({
            "run_id": d.name,
            "generated_at": payload.get("generated_at"),
            "read_source": payload.get("read_source"),
            "exit_policy": payload.get("exit_policy"),
            "by_strategy": {
                name: {k: b.get(k) for k in ("strategy_version", "fills", "win_rate", "total_r", "max_drawdown_r")}
                for name, b in by.items()
            },
        })
    return {"symbol": symbol, "audits": rows}


@router.get("/snapshot/{symbol}/{run_id}/{which}")
def snapshot(symbol: str, run_id: str, which: str):
    if which not in ("macro", "micro"):
        raise HTTPException(status_code=400, detail="which must be macro|micro")
    snap_dir = _storage_root() / symbol.upper() / "runs" / run_id / "snapshots"
    if not snap_dir.is_dir():
        raise HTTPException(status_code=404, detail="no snapshots")
    interval = "1h" if which == "macro" else "15m"
    matches = sorted(snap_dir.glob(f"*_{interval}_*.png"))
    if not matches:
        matches = sorted(snap_dir.glob(f"*{interval}*.png"))
    if not matches:
        raise HTTPException(status_code=404, detail="snapshot not found")
    return FileResponse(str(matches[-1]), media_type="image/png")


@router.post("/run/{symbol}")
def run_once(symbol: str, strategies: str = Query(default=DEFAULT_STRATEGIES)) -> Dict[str, Any]:
    """跑一次 dry-run pipeline（不执行下单），返回新决策。"""
    from src.pipeline.run import run

    symbol = symbol.upper()
    names = [n.strip() for n in strategies.split(",") if n.strip()]
    try:
        result = run(symbol, names)
    except Exception as exc:  # pragma: no cover - surfaced to the UI
        raise HTTPException(status_code=500, detail=f"pipeline failed: {exc}")
    run_dir = result.get("run_dir")
    decision = _read_json(Path(run_dir) / "decision.json") if run_dir else None
    if decision is not None:
        decision["_run_id"] = result.get("run_id")
    return {"run_id": result.get("run_id"), "decision": decision}


# ── live loop control ──────────────────────────────────────────────


@router.get("/loop/status")
def loop_status() -> Dict[str, Any]:
    runner = get_runner()
    if runner is None:
        return {"running": False, "position": None, "events": [], "dry_run": True}
    return runner.status()


@router.post("/loop/start")
def loop_start(symbol: str, strategies: str = Query(default=DEFAULT_STRATEGIES),
               dry_run: bool = Query(default=True), cap: float = Query(default=100.0),
               risk: float = Query(default=1.0), interval: float = Query(default=60.0)) -> Dict[str, Any]:
    from src.execution.live_runner import LiveRunner
    from src.pipeline.data import load_system_config

    runner = get_runner()
    if runner is not None and runner.running:
        runner.stop()
    runner = LiveRunner(
        symbol.upper(), [n.strip() for n in strategies.split(",") if n.strip()],
        load_system_config(), dry_run=dry_run, cap_usdt=cap, risk_usdt=risk,
        interval_seconds=interval,
    )
    set_runner(runner)
    return runner.start()


@router.post("/loop/stop")
def loop_stop() -> Dict[str, Any]:
    runner = get_runner()
    if runner is None:
        return {"running": False}
    return runner.stop()
