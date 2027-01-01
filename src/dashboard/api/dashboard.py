"""Dashboard core API router (`/meta`, `/bindings`, `/overview`, `/decisions`, `/client-error`).

Mounts domain sub-routers (`analytics_routes`, `live_routes`) cleanly in a single
acyclic direction (`common` → routers → `dashboard`).
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from src.audit.store import dedup_actual_audits
from src.dashboard.api import analytics_routes as _analytics_routes
from src.dashboard.api import live_routes as _live_routes
from src.dashboard.api.common import (
    _all_decisions,
    _audit_map,
    _audit_maps,
    _audit_outcome_view,
    _bindings,
    _paper_live_actual_payloads,
    _req_id,
    _symbols,
)
from src.dashboard.llm_decision_adapter import LLM_SOURCE_STAGE, adapt_llm_run
from src.execution.live_registry import live_available, paper_live_root as _paper_live_root
from src.store import artifacts
from src.utils.run_log import log_event

router = APIRouter(prefix="/api", tags=["Dashboard"])


def _parse_peer_dashboards(current_profile: str) -> list[dict]:
    """Parse optional ``PEER_DASHBOARD_URLS`` (e.g. ``1h_4h=http://127.0.0.1:8124``) for Workspace links."""
    import os
    from urllib.parse import urlparse

    raw = os.environ.get("PEER_DASHBOARD_URLS", "").strip()
    if not raw:
        return []
    out: list[dict] = []
    for item in raw.split(","):
        part = item.strip()
        if "=" not in part:
            continue
        prof_id, url = part.split("=", 1)
        prof_id = prof_id.strip()
        url = url.strip().rstrip("/")
        if not prof_id or prof_id == current_profile or not url:
            continue
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue
        tf_label = prof_id.replace("_", "/")
        out.append({"profile": prof_id, "timeframe": tf_label, "url": url})
    return out


@router.get("/meta")
def dashboard_meta() -> dict:
    """Small shell metadata for sidebar (env/version/commit/timeframe/peers)."""
    from src.pipeline import profile as _profile
    from src.pipeline.data import load_system_config
    from src.utils.path_utils import data_root_rel
    from src.utils.versioning import get_git_commit, get_project_version

    prof_id = ""
    tf_label = ""
    try:
        prof = _profile.active_profile(load_system_config())
        prof_id = str(prof.get("id") or "")
        micro = str(prof.get("micro") or "")
        macro = str(prof.get("macro") or "")
        tf_label = f"{micro}/{macro}" if (micro and macro) else prof_id
    except Exception:  # noqa: BLE001
        pass

    return {
        "data_root": data_root_rel(),
        "version": get_project_version(),
        "commit": get_git_commit(),
        "profile": prof_id,
        "timeframe": tf_label,
        "peers": _parse_peer_dashboards(prof_id),
    }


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
    paper_all_payloads = _paper_live_actual_payloads(include_unfilled=True, with_bars=False)
    paper_rows = [
        _audit_outcome_view(p) for p in paper_all_payloads
        if (p.get("outcome") or {}).get("filled", True) is not False
        and str((p.get("outcome") or {}).get("exit_reason") or "").lower() != "no_fill"
    ]
    amap = _audit_map(paper_payloads=paper_all_payloads)
    bindings = _bindings()
    out: dict[str, Any] = {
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
        try:
            llm_runs = list_runs(s)
        except Exception:  # noqa: BLE001
            llm_runs = []
        llm_rows = [r for r in (adapt_llm_run(x) for x in llm_runs) if r]
        llm_rows.sort(key=lambda r: (int(r.get("ts") or 0), str(r.get("created_at") or "")))
        latest_dec = llm_rows[-1] if llm_rows else None
        if latest_dec:
            a = amap.get((s, str(latest_dec.get("key"))))
            latest_dec["audit"] = _audit_outcome_view(a) if a else None
        audits = [_audit_outcome_view(a) for k, a in amap.items() if k[0] == s]
        audits.sort(key=lambda x: x["ts"], reverse=True)
        live_actuals = [
            _audit_outcome_view(a)
            for a in dedup_actual_audits(artifacts.list_artifacts("execution_outcome_audit", s))
        ]
        seen_live_refs = {r.get("execution_ref") for r in live_actuals if r.get("execution_ref")}
        paper_actuals = [r for r in paper_rows if r.get("symbol") == s]
        actuals = live_actuals + [r for r in paper_actuals if r.get("execution_ref") not in seen_live_refs]
        actuals.sort(key=lambda x: int(x.get("exit_ts") or x.get("ts") or 0), reverse=True)
        out["per_symbol"][s] = {
            "source_stage": LLM_SOURCE_STAGE if llm_rows else "none",
            "decisions_count": len(llm_rows),
            "llm_runs_count": len(llm_runs),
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
    amap, cf_map = _audit_maps(symbols=([symbol.upper()] if symbol else None))
    all_rows = _all_decisions()
    counts = {
        "all": len(all_rows),
        "enter": sum(1 for r in all_rows if r["action"] == "enter"),
        "hold": sum(1 for r in all_rows if r["action"] == "hold"),
    }
    error_count = sum(1 for r in all_rows if r["action"] == "error")
    def _is_live_row(r: dict) -> bool:
        return bool((r.get("llm") or {}).get("is_live_loop"))

    source_counts = {
        "llm": sum(1 for r in all_rows if r["source_stage"] == LLM_SOURCE_STAGE),
        "llm_live": sum(1 for r in all_rows if _is_live_row(r)),
        "llm_single": sum(1 for r in all_rows if r["source_stage"] == LLM_SOURCE_STAGE and not _is_live_row(r)),
    }
    rows = all_rows
    if symbol:
        rows = [r for r in rows if r["symbol"] == symbol.upper()]
    if action:
        rows = [r for r in rows if r["action"] == action]
    if source and source != "all":
        if source == "llm":
            rows = [r for r in rows if r["source_stage"] == LLM_SOURCE_STAGE]
        elif source == "llm_live":
            rows = [r for r in rows if _is_live_row(r)]
        elif source == "llm_single":
            rows = [r for r in rows if r["source_stage"] == LLM_SOURCE_STAGE and not _is_live_row(r)]
        else:
            raise HTTPException(status_code=422, detail="source must be all|llm|llm_live|llm_single")
    total = len(rows)
    page = rows[offset:offset + limit]
    for r in page:
        k_pair = (r["symbol"], str(r.get("key")))
        a = amap.get(k_pair)
        cf = cf_map.get(k_pair)
        r["audit"] = _audit_outcome_view(a) if a else None
        r["counterfactual_audit"] = (_audit_outcome_view(cf) if (cf and cf is not a) else None)
        r.pop("candidates", None)  # detail endpoint only
    return {
        "total": total,
        "rows": page,
        "limit": limit,
        "offset": offset,
        "symbols": _symbols(),
        "counts": counts,
        "error_count": error_count,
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
        row = adapt_llm_run(rec, detail=True, include_errors=True)
        if row is None:
            raise HTTPException(status_code=404, detail="LLM strategy run has no HOLD/LIMIT/MARKET decision")
        amap, cf_map = _audit_maps(symbols=[symbol])
        a = amap.get((symbol, key))
        cf = cf_map.get((symbol, key))
        row["audit"] = _audit_outcome_view(a) if a else None
        row["counterfactual_audit"] = (_audit_outcome_view(cf) if (cf and cf is not a) else None)
        row["llm"]["submission"] = read_submission(symbol, str(rec.get("run_id")))
        row["source_payload"] = {
            "source_stage": LLM_SOURCE_STAGE,
            "ts": rec.get("decision_as_of_ms"),
            "key": key,
        }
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
paper_live_root = _paper_live_root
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
