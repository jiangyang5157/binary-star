"""Dashboard read/command API (decisions, audits, performance, data, live).

数据源：config binding + `portfolio_decision` / `strategy_decision` + `portfolio_outcome_audit` + canonical data。
Research outcome = selected-decision counterfactual; actual = executed_order (live); paper replay is API-only.
"""
from __future__ import annotations

import glob
import math
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from src.execution.audit_params import cost_model, taker_fee_rate
from src.execution.decision_sources import decision_source_for
from src.execution.executor import load_executor_config
from src.execution.exit_policies import load_one_shot_exit_config
from src.execution.ledger import ExecutionLedger
from src.execution.live_loop import (get_live, live_available, live_status, paper_live_root,
                                     paper_status, start_live, start_paper_live, stop_live,
                                     validate_cap_usdt, validate_risk_pct)
from src.execution.live_presets import load_live_presets, save_live_presets
from src.execution.paper_replay import run_paper_replay
from src.execution.sizing import preview_sizing
from src.pipeline.data import load_system_config
from src.pipeline.execution_outcome_audit import actual_audit_payloads
from src.pipeline.llm_strategy.light_gate import DEFAULT_LIGHT_GATE, load_light_gate_config
from src.pipeline.llm_strategy.runner import load_llm_strategy_config
from src.pipeline.llm_strategy.validation import DEFAULT_HARD_GUARD, load_hard_guard_config
from src.pipeline.symbol_config import load_instruments
from src.stages.execution_outcome_audit import audit_symbol as audit_actual_symbol
from src.stages.llm_outcome_audit import audit_all_symbols as audit_llm_all
from src.stages.llm_outcome_audit import audit_symbol as audit_llm_symbol
from src.store import artifacts
from src.store.history import interval_ms
from src.store.paths import data_root_for, klines_path
from src.utils.run_log import log_event
from src.dashboard.llm_decision_adapter import LLM_SOURCE_STAGE, adapt_llm_run, llm_decision_key

router = APIRouter(prefix="/api", tags=["Dashboard"])


def _symbols() -> List[str]:
    """Canonical symbol universe from config/instruments.yaml + forecast specs (zero Step4 dependency)."""
    from src.pipeline.forecast.view import supported_symbols

    out = [str(x).upper() for x in load_instruments().keys()]
    for sym in supported_symbols():
        s = str(sym).upper()
        if s not in out:
            out.append(s)
    return out


def _req_id(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


def _action(request: Request, event: str, level: str = "info", **fields) -> None:
    rid = _req_id(request)
    log_event("dashboard", event, level=level, request_id=rid, flow_id=rid, **fields)


def _profile_timeout() -> Optional[int]:
    try:
        from src.pipeline import profile as _profile
        return _profile.active_profile(load_system_config()).get("audit_timeout_macro_bars")
    except Exception:  # noqa: BLE001
        return None


_BINDINGS_TTL = 5.0
_BINDINGS_CACHE: Dict[str, Any] = {"at": 0.0, "data": None}


def _bindings() -> Dict[str, dict]:
    now = time.monotonic()
    if _BINDINGS_CACHE["data"] is not None and now - _BINDINGS_CACHE["at"] < _BINDINGS_TTL:
        return _BINDINGS_CACHE["data"]
    out: Dict[str, dict] = {}
    default_to = _profile_timeout()
    try:
        llm_cfg = load_llm_strategy_config()
    except Exception:  # noqa: BLE001
        llm_cfg = {}
    try:
        os_cfg = load_one_shot_exit_config()
        exit_overlay = (
            {"mode": "one_shot_exit", "trigger_r": os_cfg.trigger_r, "partial_frac": os_cfg.partial_frac,
             "be_offset_r": os_cfg.be_offset_r, "min_runner_tp_r": os_cfg.min_runner_tp_r}
            if os_cfg.enabled
            else {"mode": "fixed_sl_tp"}
        )
    except Exception:  # noqa: BLE001
        exit_overlay = {"mode": "fixed_sl_tp"}
    prompt_id = str(llm_cfg.get("prompt_id") or "llm_strategy_v1")
    model_id = str(llm_cfg.get("model") or "gemini-flash-lite-latest")
    provider = str(llm_cfg.get("provider") or "gemini")
    for s in _symbols():
        out[s] = {
            "strategies": [{
                "strategy": "llm_strategy",
                "release": prompt_id,
                "model": model_id,
                "provider": provider,
                "priority": 10,
                "read_mode": "llm_direct",
                "exit_overlay": exit_overlay,
                "audit_timeout_macro_bars": default_to,
                "audit_timeout_source": "profile",
            }],
            "portfolio": {"max_positions": 1, "selection": "llm", "live_enabled": True},
        }
    _BINDINGS_CACHE.update({"at": now, "data": out})
    return out


def _priority_for(symbol: str, release: Optional[str]) -> Optional[int]:
    if not release:
        return None
    b = _bindings().get(symbol) or {}
    for x in b.get("strategies") or []:
        if x.get("release") == release:
            return x.get("priority")
    return None


def _sources(symbol: str) -> tuple:
    """The most recent populated Python source (for overview's single latest card)."""
    groups = []
    for stage in ("portfolio_decision", "strategy_decision"):
        items = artifacts.list_artifacts(stage, symbol)
        if items:
            groups.append((max(int(x.get("ts") or 0) for x in items), stage, items))
    if not groups:
        return "none", []
    _, stage, items = max(groups, key=lambda x: (x[0], x[1] == "portfolio_decision"))
    return stage, items


def _latest_by_ts(items: List[dict]) -> List[dict]:
    by = {}
    for d in items:
        ts = int(d.get("ts") or 0)
        cur = by.get(ts)
        if cur is None or str(d.get("created_at") or "") > str(cur.get("created_at") or ""):
            by[ts] = d
    return [by[k] for k in sorted(by)]


def _actual(a: dict) -> bool:
    return bool(a.get("basis") == "executed_order" and a.get("execution_ref"))


def _audit_map(*, paper_payloads: Optional[List[dict]] = None) -> Dict[tuple, dict]:
    """Precedence: live execution_outcome_audit > paper_live > llm_outcome_audit > portfolio_outcome_audit."""
    m: Dict[tuple, dict] = {}
    syms = _symbols()
    for s in syms:
        for a in artifacts.list_artifacts("portfolio_outcome_audit", s):
            m[(s, str(a.get("source_key") or a.get("decision_key") or ""))] = a
        for a in artifacts.list_artifacts("llm_outcome_audit", s):
            m[(s, str(a.get("source_key") or a.get("decision_key") or ""))] = a
    for p in (paper_payloads if paper_payloads is not None else _paper_live_actual_payloads()):
        s = str(p.get("symbol") or "").upper()
        k = str(p.get("source_key") or p.get("decision_key") or p.get("decision_ref") or "")
        if s and k:
            m[(s, k)] = p
    for s in syms:
        for a in artifacts.list_artifacts("execution_outcome_audit", s):
            m[(s, str(a.get("source_key") or a.get("decision_key") or ""))] = a
    return m


def _normalize_decision(symbol: str, p: dict) -> dict:
    stage = str(p.get("stage") or "")
    ts = int(p.get("ts") or 0)
    if stage == "portfolio_decision":
        sel = p.get("selected")
        cands = p.get("candidates") or []
        suppressed = p.get("suppressed_by_priority") or []
        row = {"key": p.get("key"), "ts": ts, "symbol": symbol, "source_stage": stage,
               "selected": sel, "candidates": cands, "suppressed_by_priority": suppressed,
               "action": "enter" if sel else "hold", "release": (sel or {}).get("release"),
               "strategy": (sel or {}).get("strategy"), "priority": (sel or {}).get("priority"),
               "side": (sel or {}).get("side"), "n_candidates": len(cands)}
    elif stage == "strategy_decision":
        dec = p.get("decision") or {}
        action = str(dec.get("action") or "hold")
        sel = None
        if action == "enter":
            _pri = _priority_for(symbol, p.get("release"))
            sel = {"release": p.get("release"), "strategy": p.get("strategy_id"), "priority": _pri,
                   "branch": p.get("branch"), "side": dec.get("side"), "order_intent": dec.get("order_intent") or {},
                   "decision_key": p.get("key"), "read_mode": p.get("read_mode"), "read_used": p.get("read_used")}
        else:
            _pri = _priority_for(symbol, p.get("release"))
        cands = [{"release": p.get("release"), "strategy": p.get("strategy_id"), "priority": _pri,
                  "branch": p.get("branch"), "decision": dec, "risk": p.get("risk") or {},
                  "decision_key": p.get("key"), "read_mode": p.get("read_mode")}]
        row = {"key": p.get("key"), "ts": ts, "symbol": symbol, "source_stage": stage,
               "selected": sel, "candidates": cands, "suppressed_by_priority": [],
               "action": action, "release": p.get("release"), "strategy": p.get("strategy_id"),
               "priority": _pri, "side": dec.get("side") if sel else None, "n_candidates": 1}
    else:
        row = {"key": p.get("key"), "ts": ts, "symbol": symbol, "source_stage": stage,
               "selected": None, "candidates": [], "suppressed_by_priority": [],
               "action": "hold", "release": None, "strategy": None, "priority": None, "side": None, "n_candidates": 0}
    return row


def _net_usdt(o: dict):
    """Net PnL in USDT = qty × net(price points); None if unavailable."""
    try:
        return round(float(o.get("qty")) * float(o.get("net")), 6)
    except (TypeError, ValueError):
        return None


def _risk_usdt(o: dict):
    """Initial risk in USDT = qty × risk_unit(price points)."""
    try:
        return round(float(o.get("qty")) * float(o.get("risk_unit")), 6)
    except (TypeError, ValueError):
        return None


def _audit_outcome_view(a: dict) -> dict:
    o = a.get("outcome") or {}
    _sel = a.get("selected") or {}
    _oi = _sel.get("order_intent") or {}
    _sym = a.get("symbol")
    _pri = _sel.get("priority")
    if _pri is None:
        _pri = _priority_for(str(_sym or ""), _sel.get("release"))
    pe = o.get("partial_exit") if isinstance(o.get("partial_exit"), dict) else None
    partial_done = bool(o.get("partial_done") or pe is not None or str(o.get("exit_reason") or "").lower() == "be")
    order_type = str(o.get("order_type") or _oi.get("order_type") or "").lower() or None
    return {"key": a.get("key"), "ts": int(a.get("ts") or 0), "symbol": a.get("symbol"),
            "source_stage": a.get("source_stage"), "source_key": a.get("source_key") or a.get("decision_key"),
            "release": _sel.get("release"), "strategy": _sel.get("strategy"),
            "priority": _pri, "side": _sel.get("side"),
            "order_type": order_type, "partial_done": partial_done, "partial_exit": pe,
            "transport": a.get("transport"), "hard_guard_allowed": a.get("hard_guard_allowed"),
            "basis": a.get("basis"), "counterfactual": bool(a.get("counterfactual")),
            "actual": _actual(a), "mode": o.get("mode"), "qty": o.get("qty"),
            "owner": a.get("owner") or o.get("owner"),
            "decision_ref": a.get("decision_ref") or a.get("source_key"),
            "execution_ref": a.get("execution_ref"), "exit_reason": o.get("exit_reason"),
            "pnl_r": o.get("pnl_r"), "gross_r": o.get("gross_r"), "fee_r": o.get("fee_r"),
            "fee_total": o.get("fee_total"),
            "net": o.get("net"), "net_usdt": _net_usdt(o), "risk_unit": o.get("risk_unit"),
            "risk_usdt": _risk_usdt(o), "entry_ref": o.get("entry_ref"), "sl": o.get("sl"), "tp": o.get("tp"),
            "entry": o.get("entry"), "exit": o.get("exit"), "bars_held": o.get("bars_held"),
            "fill_wait_bars": o.get("fill_wait_bars"), "exit_ts": o.get("exit_ts"),
            "deadline_ms": o.get("deadline_ms"), "created_at": a.get("created_at")}


def _all_decisions() -> List[dict]:
    rows = []
    for s in _symbols():
        py_rows = []
        for stage in ("portfolio_decision", "strategy_decision"):
            for p in _latest_by_ts(artifacts.list_artifacts(stage, s)):
                py_rows.append(_normalize_decision(s, p))
        rows.extend(_latest_by_ts(py_rows))
        try:
            from src.pipeline.llm_strategy.runner import list_runs
            llm_rows = [r for r in (adapt_llm_run(x) for x in list_runs(s)) if r]
            rows.extend(llm_rows)
        except Exception:  # noqa: BLE001 - an unreadable/malformed LLM run must not break the decision log
            log_event("dashboard", "llm_decision_adapter_error", level="warn", symbol=s)
    rows.sort(key=lambda r: (int(r.get("ts") or 0), str(r.get("created_at") or ""), r.get("symbol") or ""), reverse=True)
    return rows


@router.get("/meta")
def dashboard_meta() -> dict:
    """Small shell metadata for sidebar (env/version/commit); no old /api/health dependency."""
    from src.utils.path_utils import data_root_rel
    from src.utils.versioning import get_git_commit, get_project_version
    return {"data_root": data_root_rel(), "version": get_project_version(), "commit": get_git_commit()}


@router.get("/bindings")
def dashboard_bindings() -> dict:
    return {"symbols": _symbols(), "bindings": _bindings(), "live_wired": live_available(),
            "live_available": live_available(), "live_armed": live_available(),
            "live_enabled": live_available()}


def _paper_live_actual_payloads() -> List[dict]:
    """Read-only raw actual audit payloads from the separate Paper Live ledger."""
    from src.pipeline.execution_outcome_audit import build_actual_payload
    from src.store import keys

    cfg = load_system_config()
    root = paper_live_root(cfg)
    payloads: List[dict] = []
    for s in _symbols():
        try:
            cost = cost_model(s)
            aph = keys.audit_params_hash(s)
            ledger = ExecutionLedger(s, root=root)
            closed = ledger.closed_trades()
        except Exception as exc:  # noqa: BLE001 - no paper ledger / malformed paper data must not break live view
            log_event("dashboard", "paper_live_audit_error", level="warn",
                      symbol=s, error=str(exc)[:300])
            continue
        for st in closed:
            try:
                payloads.append(build_actual_payload(s, st, cost, aph))
            except Exception as exc:  # noqa: BLE001 - skip malformed individual trade, keep rest of symbol
                log_event("dashboard", "paper_live_audit_error", level="warn",
                          symbol=s, execution_ref=st.get("execution_ref"),
                          error=str(exc)[:300])
    return payloads


def _paper_live_actual_rows() -> list:
    """Read-only actual rows from the separate Paper Live ledger (never written as live audits)."""
    return [_audit_outcome_view(p) for p in _paper_live_actual_payloads()]


@router.get("/overview")
def dashboard_overview() -> dict:
    paper_payloads = _paper_live_actual_payloads()
    paper_rows = [_audit_outcome_view(p) for p in paper_payloads]
    amap = _audit_map(paper_payloads=paper_payloads)
    bindings = _bindings()
    out = {"symbols": _symbols(), "bindings": bindings, "live_wired": live_available(),
           "live_available": live_available(), "live_armed": live_available(),
           "live_enabled": live_available(), "paper_only": False, "research_only": False, "per_symbol": {}}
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
        out["per_symbol"][s] = {"source_stage": stage, "decisions_count": len(decs),
                                "llm_runs_count": llm_runs_count,
                                "latest_decision": latest_dec, "audits_count": len(audits),
                                "latest_audit": audits[0] if audits else None,
                                "resolved": len(audits),
                                "actual_count": len(actuals),
                                "paper_closed_count": len(paper_actuals),
                                "latest_actual": actuals[0] if actuals else None}
    return out


@router.get("/decisions")
def dashboard_decisions(symbol: Optional[str] = None, action: Optional[str] = None,
                    source: Optional[str] = None,
                    limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)) -> dict:
    amap = _audit_map()
    all_rows = _all_decisions()
    counts = {"all": len(all_rows), "enter": sum(1 for r in all_rows if r["action"] == "enter"),
              "hold": sum(1 for r in all_rows if r["action"] == "hold")}
    source_counts = {k: sum(1 for r in all_rows if r["source_stage"] == v)
                     for k, v in {"portfolio": "portfolio_decision", "strategy": "strategy_decision",
                                  "llm": LLM_SOURCE_STAGE}.items()}
    rows = all_rows
    if symbol:
        rows = [r for r in rows if r["symbol"] == symbol.upper()]
    if action:
        rows = [r for r in rows if r["action"] == action]
    if source and source != "all":
        want = {"portfolio": "portfolio_decision", "strategy": "strategy_decision",
                "llm": LLM_SOURCE_STAGE}.get(source)
        if want is None:
            raise HTTPException(status_code=422, detail="source must be all|portfolio|strategy|llm")
        rows = [r for r in rows if r["source_stage"] == want]
    total = len(rows)
    page = rows[offset:offset + limit]
    for r in page:
        a = amap.get((r["symbol"], str(r.get("key"))))
        r["audit"] = _audit_outcome_view(a) if a else None
        r.pop("candidates", None)  # detail endpoint only
    return {"total": total, "rows": page, "limit": limit, "offset": offset, "symbols": _symbols(),
            "counts": counts, "source_counts": source_counts}


@router.get("/decisions/{symbol}/{key}")
def dashboard_decision_detail(symbol: str, key: str) -> dict:
    symbol = symbol.upper()
    if key.startswith(LLM_SOURCE_STAGE + ":"):
        from src.pipeline.llm_strategy.runner import read_run
        rec = read_run(symbol, key.split(":", 1)[1])
        if rec is None:
            raise HTTPException(status_code=404, detail="LLM strategy run not found")
        row = adapt_llm_run(rec, detail=True)
        if row is None:
            raise HTTPException(status_code=404, detail="LLM strategy run has no HOLD/LIMIT/MARKET decision")
        a = _audit_map().get((symbol, key))
        row["audit"] = _audit_outcome_view(a) if a else None
        from src.pipeline.llm_strategy.live_submit import read_submission
        row["llm"]["submission"] = read_submission(symbol, str(rec.get("run_id")))
        row["source_payload"] = {"source_stage": LLM_SOURCE_STAGE,
                                 "ts": rec.get("decision_as_of_ms"), "key": key}
        return row
    # keys are in filenames; list and find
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
    log_event("dashboard", "client_error", level="error", request_id=rid, flow_id=rid,
              page=str(body.get("page") or "")[:200], message=str(body.get("message") or "")[:500],
              source=str(body.get("source") or "")[:300], line=body.get("line"),
              column=body.get("column"),
              stack=str(body.get("stack") or "")[:1200])
    return {"ok": True}


# Mount domain sub-routers & re-export route handlers for backwards-compatible imports.
from src.dashboard.api import analytics_routes as _analytics_routes  # noqa: E402
from src.dashboard.api import live_routes as _live_routes  # noqa: E402

router.include_router(_analytics_routes.router)
router.include_router(_live_routes.router)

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
