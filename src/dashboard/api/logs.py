"""Logs API only (new dashboard). Legacy core routes moved out/retired."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

router = APIRouter(prefix="/api", tags=["Logs"])

_NOISY_EVENTS = frozenset({"account_equity"})


@router.get("/logs")
def logs(
    component: str = Query(""),
    symbol: str = Query(""),
    level: str = Query(""),
    limit: int = Query(200, ge=1, le=50000),
    offset: int = Query(0, ge=0),
    window: int = Query(1440, ge=1, le=525600),
    flow_id: str = Query(""),
    run_id: str = Query(""),
    request_id: str = Query(""),
    event: str = Query(""),
    q: str = Query(""),
    hide_noisy: bool = Query(False),
) -> dict[str, Any]:
    """运行日志（含轮转文件 `.1..10` 按窗口倒序扫描与服务端过滤）+ 健康摘要 + LiveLoop 状态。"""
    from src.execution.live_loop import live_status, paper_status
    from src.utils.run_log import COMPONENTS, log_summary, read_logs_window

    sessions = {**live_status(), **paper_status()}
    res = read_logs_window(
        window_minutes=window,
        component=component or None,
        symbol=symbol or None,
        level=level or None,
        flow_id=flow_id or None,
        run_id=run_id or None,
        request_id=request_id or None,
        event=event or None,
        q=q or None,
        exclude_events=(set(_NOISY_EVENTS) if hide_noisy else None),
        offset=offset,
        limit=limit,
    )
    summary = log_summary(logs=res["logs"], window_minutes=window)
    wc = res["window_counts"]
    summary["events_in_window"] = wc["total"]
    summary["errors_in_window"] = wc["errors"]
    summary["warnings_in_window"] = wc["warnings"]
    summary["errors"] = wc["errors"]
    summary["warnings"] = wc["warnings"]
    summary["counts"] = dict(res["component_counts"])
    summary["levels"] = {
        "info": max(0, int(wc["total"]) - int(wc["errors"]) - int(wc["warnings"])),
        "warn": int(wc["warnings"]),
        "error": int(wc["errors"]),
    }
    return {
        "logs": res["logs"],
        "total": res["total"],
        "offset": res["offset"],
        "limit": res["limit"],
        "truncated": res["truncated"],
        "files_scanned": res["files_scanned"],
        "last_ts": res["last_ts"],
        "symbols": res["symbols"],
        "component_counts": res["component_counts"],
        "window_counts": wc,
        "summary": summary,
        "components": list(COMPONENTS),
        "live": {
            "running": sorted(sym for sym, x in sessions.items() if x.get("running")),
            "stopping": sorted(sym for sym, x in sessions.items() if x.get("stopping")),
            "sessions": len(sessions), "dry_run": False, "source": "live_loop",
        },
    }
