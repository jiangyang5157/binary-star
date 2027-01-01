"""Logs API only (new dashboard). Legacy core routes moved out/retired."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Query

router = APIRouter(prefix="/api", tags=["Logs"])


@router.get("/logs")
def logs(component: str = Query(""), symbol: str = Query(""),
         limit: int = Query(200, ge=1, le=50000),
         window: int = Query(1440, ge=1, le=525600),
         flow_id: str = Query(""), run_id: str = Query(""), request_id: str = Query(""),
         event: str = Query(""), q: str = Query("")) -> dict[str, Any]:
    """运行日志（data/logs/app.jsonl tail，新的在前）+ 健康摘要 + 新 LiveLoop 状态。"""
    from datetime import datetime, timedelta, timezone
    from src.execution.live_loop import live_status, paper_status
    from src.utils.run_log import COMPONENTS, log_summary, read_logs

    sessions = {**live_status(), **paper_status()}
    all_logs = read_logs(limit=20000)
    summary = log_summary(logs=all_logs, window_minutes=window)
    cutoff_iso = (datetime.now(timezone.utc) - timedelta(minutes=window)).isoformat()
    logs_out = [r for r in all_logs if str(r.get("ts") or "") >= cutoff_iso]
    if component:
        logs_out = [r for r in logs_out if r.get("component") == component]
    if symbol:
        logs_out = [r for r in logs_out if str(r.get("symbol") or "").upper() == symbol.upper()]
    for _k, _v in (("flow_id", flow_id), ("run_id", run_id), ("request_id", request_id),
                   ("event", event)):
        if _v:
            logs_out = [r for r in logs_out if str(r.get(_k) or "") == _v]
    if q:
        logs_out = [r for r in logs_out if q.lower() in json.dumps(r, ensure_ascii=False).lower()]
    return {
        "logs": logs_out[:limit],
        "summary": summary,
        "components": list(COMPONENTS),
        "live": {
            "running": sorted(sym for sym, x in sessions.items() if x.get("running")),
            "stopping": sorted(sym for sym, x in sessions.items() if x.get("stopping")),
            "sessions": len(sessions), "dry_run": False, "source": "live_loop",
        },
    }
