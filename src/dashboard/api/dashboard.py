"""Dashboard core API router (`/meta`, `/bindings`, `/overview`, `/decisions`, `/client-error`).

Mounts domain sub-routers (`analytics_routes`, `live_routes`) cleanly in a single
acyclic direction (`common` → routers → `dashboard`).
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from src.dashboard.api import analytics_routes as _analytics_routes
from src.dashboard.api import common as _common
from src.dashboard.api import live_routes as _live_routes
from src.dashboard.api.common import (
    _action,
    _actual,
    _all_decisions,
    _audit_map,
    _audit_outcome_view,
    _bindings,
    _latest_by_ts,
    _net_usdt,
    _normalize_decision,
    _paper_live_actual_payloads,
    _paper_live_actual_rows,
    _priority_for,
    _profile_timeout,
    _req_id,
    _risk_usdt,
    _sources,
    _symbols,
)
from src.dashboard.llm_decision_adapter import LLM_SOURCE_STAGE, adapt_llm_run, llm_decision_key
from src.execution.live_registry import live_available, paper_live_root
from src.pipeline.data import load_system_config
from src.pipeline.execution_outcome_audit import actual_audit_payloads
from src.store import artifacts
from src.utils.run_log import log_event

router = APIRouter(prefix="/api", tags=["Dashboard"])


@router.get("/meta")
def dashboard_meta() -> dict:
    """Small shell metadata for sidebar (env/version/commit)."""
    from src.utils.path_utils import data_root_rel
    from src.utils.versioning import get_git_commit, get_project_version

    return {"data_root": data_root_rel(), "version": get_project_version(), "commit": get_git_commit()}


@router.get("/bindings")
def dashboard_bindings() -> dict:
    return {
        "symbols": _symbols(),
        "bindings": _bindings(),
        "live_wired": live_available(),
        "live_available": live_available(),
        "live_armed": live_available(),
        "live_enabled": live_available(),
    }


@router.get("/overview")
def dashboard_overview() -> dict:
    paper_payloads = _paper_live_actual_payloads()
    paper_rows = [_audit_outcome_view(p) for p in paper_payloads]
    amap = _audit_map(paper_payloads=paper_payloads)
    bindings = _bindings()
    out = {
        "symbols": _symbols(),
        "bindings": bindings,
        "live_wired": live_available(),
        "live_available": live_available(),
        "live_armed": live_available(),
        "live_enabled": live_available(),
        "paper_only": False,
        "research_only": False,
        "per_symbol": {},
    }
    from src.pipeline.llm_strategy.runner import list_runs

    for s in _symbols():
        stage, items = _sources(s)
        decs = _latest_by_ts(items) if items else []
        latest_dec = _normalize_decision(s, decs[-1]) if decs else None
        if latest_dec:
            a = amap.get((s, str(latest_dec.get("key"))))
            latest_dec["audit"] = _audit_outcome_view(a) if a else None
        try:
            llm_runs_count = len(list_runs(s))
        except Exception:  # noqa: BLE001
            llm_runs_count = 0
        audits = [_audit_outcome_view(a) for k, a in amap.items() if k[0] == s]
        audits.sort(key=lambda x: x["ts"], reverse=True)
        actuals = [_audit_outcome_view(a) for a in artifacts.list_artifacts("execution_outcome_audit", s)]
        paper_actuals = [r for r in paper_rows if r.get("symbol") == s]
        actuals += paper_actuals
        actuals.sort(key=lambda x: int(x.get("exit_ts") or x.get("ts") or 0), reverse=True)
        out["per_symbol"][s] = {
            "source_stage": stage,
            "decisions_count": len(decs),
            "llm_runs_count": llm_runs_count,
            "latest_decision": latest_dec,
            "audits_count": len(audits),
            "latest_audit": audits[0] if audits else None,
            "resolved": len(audits),
            "actual_count": len(actuals),
            "paper_closed_count": len(paper_actuals),
            "latest_actual": actuals[0] if actuals else None,
        }
    return out


@router.get("/decisions")
def dashboard_decisions(
    symbol: Optional[str] = None,
    action: Optional[str] = None,
    source: Optional[str] = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict:
    amap = _audit_map()
    all_rows = _all_decisions()
    counts = {
        "all": len(all_rows),
        "enter": sum(1 for r in all_rows if r["action"] == "enter"),
        "hold": sum(1 for r in all_rows if r["action"] == "hold"),
    }
    source_counts = {
        k: sum(1 for r in all_rows if r["source_stage"] == v)
        for k, v in {
            "portfolio": "portfolio_decision",
            "strategy": "strategy_decision",
            "llm": LLM_SOURCE_STAGE,
        }.items()
    }
    rows = all_rows
    if symbol:
        rows = [r for r in rows if r["symbol"] == symbol.upper()]
    if action:
        rows = [r for r in rows if r["action"] == action]
    if source and source != "all":
        want = {
            "portfolio": "portfolio_decision",
            "strategy": "strategy_decision",
            "llm": LLM_SOURCE_STAGE,
        }.get(source)
        if want is None:
            raise HTTPException(status_code=422, detail="source must be all|portfolio|strategy|llm")
        rows = [r for r in rows if r["source_stage"] == want]
    total = len(rows)
    page = rows[offset:offset + limit]
    for r in page:
        a = amap.get((r["symbol"], str(r.get("key"))))
        r["audit"] = _audit_outcome_view(a) if a else None
        r.pop("candidates", None)  # detail endpoint only
    return {
        "total": total,
        "rows": page,
        "limit": limit,
        "offset": offset,
        "symbols": _symbols(),
        "counts": counts,
        "source_counts": source_counts,
    }


@router.get("/decisions/{symbol}/{key}")
def dashboard_decision_detail(symbol: str, key: str) -> dict:
    symbol = symbol.upper()
    if key.startswith(LLM_SOURCE_STAGE + ":"):
        from src.pipeline.llm_strategy.live_submit import read_submission
        from src.pipeline.llm_strategy.runner import read_run

        rec = read_run(symbol, key.split(":", 1)[1])
        if rec is None:
            raise HTTPException(status_code=404, detail="LLM strategy run not found")
        row = adapt_llm_run(rec, detail=True)
        if row is None:
            raise HTTPException(status_code=404, detail="LLM strategy run has no HOLD/LIMIT/MARKET decision")
        a = _audit_map().get((symbol, key))
        row["audit"] = _audit_outcome_view(a) if a else None
        row["llm"]["submission"] = read_submission(symbol, str(rec.get("run_id")))
        row["source_payload"] = {
            "source_stage": LLM_SOURCE_STAGE,
            "ts": rec.get("decision_as_of_ms"),
            "key": key,
        }
        return row
    for stage in ("portfolio_decision", "strategy_decision"):
        for p in artifacts.list_artifacts(stage, symbol):
            if str(p.get("key")) == key:
                row = _normalize_decision(symbol, p)
                a = _audit_map().get((symbol, key))
                row["audit"] = _audit_outcome_view(a) if a else None
                row["source_payload"] = {"source_stage": stage, "ts": p.get("ts"), "key": key}
                return row
    raise HTTPException(status_code=404, detail="decision not found")


@router.post("/client-error")
async def dashboard_client_error(request: Request) -> dict:
    """Frontend error beacon (window.onerror / unhandledrejection) → dashboard/client_error log."""
    rid = _req_id(request)
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    log_event(
        "dashboard", "client_error", level="error", request_id=rid, flow_id=rid,
        page=str(body.get("page") or "")[:200], message=str(body.get("message") or "")[:500],
        source=str(body.get("source") or "")[:300], line=body.get("line"),
        column=body.get("column"), stack=str(body.get("stack") or "")[:1200],
    )
    return {"ok": True}


# Mount domain sub-routers (strictly acyclic: common -> sub-routers -> dashboard)
router.include_router(_analytics_routes.router)
router.include_router(_live_routes.router)

# Backwards-compatible handler re-exports
_last_kline_ts = _analytics_routes._last_kline_ts
_forecast_freshness = _analytics_routes._forecast_freshness
dashboard_audits = _analytics_routes.dashboard_audits
dashboard_run_audits = _analytics_routes.dashboard_run_audits
dashboard_run_actual_audits = _analytics_routes.dashboard_run_actual_audits
dashboard_performance = _analytics_routes.dashboard_performance
dashboard_data = _analytics_routes.dashboard_data

_live_symbol = _live_routes._live_symbol
dashboard_live = _live_routes.dashboard_live
dashboard_live_presets_get = _live_routes.dashboard_live_presets_get
dashboard_live_presets_save = _live_routes.dashboard_live_presets_save
dashboard_live_presets_select = _live_routes.dashboard_live_presets_select
dashboard_live_presets_delete = _live_routes.dashboard_live_presets_delete
dashboard_live_start_all = _live_routes.dashboard_live_start_all
dashboard_live_stop_all = _live_routes.dashboard_live_stop_all
dashboard_live_start = _live_routes.dashboard_live_start
dashboard_live_stop = _live_routes.dashboard_live_stop
dashboard_live_preflight = _live_routes.dashboard_live_preflight
dashboard_paper_replay = _live_routes.dashboard_paper_replay
dashboard_executions = _live_routes.dashboard_executions
