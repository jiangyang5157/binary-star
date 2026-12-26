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
from src.stages.portfolio_outcome_audit import audit_symbol as audit_legacy_symbol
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


@router.get("/audits")
def dashboard_audits(symbol: Optional[str] = None, outcome: Optional[str] = None,
                 basis: str = Query("all", pattern="^(all|research|llm|actual)$"),
                 mode: str = Query("", pattern="^(|live|paper)$"),
                 limit: int = Query(200, ge=1, le=1000)) -> dict:
    rows = []
    for s in _symbols():
        stages = []
        if basis in ("all", "llm", "research"):
            stages.append("llm_outcome_audit")
        if basis in ("all", "research"):
            stages.append("portfolio_outcome_audit")
        if basis in ("all", "actual"):
            stages.append("execution_outcome_audit")
        for stage in stages:
            rows.extend(_audit_outcome_view(a) for a in artifacts.list_artifacts(stage, s))
    if basis in ("all", "actual"):
        rows.extend(_paper_live_actual_rows())
    rows.sort(key=lambda r: (int(r.get("exit_ts") or r.get("ts") or 0)), reverse=True)
    if symbol:
        rows = [r for r in rows if r["symbol"] == symbol.upper()]
    if outcome:
        rows = [r for r in rows if r["exit_reason"] == outcome]
    if mode:
        rows = [r for r in rows if str(r.get("mode") or "") == mode]
    counts = {
        "all": len(rows),
        "research": sum(1 for r in rows if not r.get("actual")),
        "llm": sum(1 for r in rows if r.get("basis") == "llm_counterfactual"),
        "actual": sum(1 for r in rows if r.get("actual")),
        "tp_n": sum(1 for r in rows if r.get("exit_reason") == "tp"),
        "be_n": sum(1 for r in rows if r.get("exit_reason") == "be"),
        "sl_n": sum(1 for r in rows if r.get("exit_reason") == "sl"),
        "manual_n": sum(1 for r in rows if r.get("exit_reason") == "manual"),
        "timeout_n": sum(1 for r in rows if r.get("exit_reason") == "timeout"),
        "partial_n": sum(1 for r in rows if r.get("partial_done")),
    }
    ab = "executed_order (actual " + (mode if mode else "paper/live") + ")" if mode else "executed_order (paper/live)"
    return {"total": len(rows), "rows": rows[:limit], "symbols": _symbols(), "limit": limit,
            "basis": basis, "mode": mode or "all", "counts": counts, "actual_basis": ab}


@router.post("/audits/run")
def dashboard_run_audits(request: Request,
                         symbol: Optional[str] = Query(None),
                         engine: str = Query("llm", pattern="^(llm|legacy)$")) -> dict:
    cfg = load_system_config()
    rid = _req_id(request)
    try:
        if engine == "legacy":
            sym = (symbol or "BTCUSDT").upper()
            out = audit_legacy_symbol(sym, cfg, source="auto", write=True)
            _action(request, "audit_run", symbol=sym, engine="legacy", result=out)
            return out
        if symbol and symbol.strip():
            sym = symbol.strip().upper()
            out = audit_llm_symbol(sym, cfg, write=True, flow_id=rid)
            _action(request, "audit_run", symbol=sym, engine="llm", result=out)
            return out
        out = audit_llm_all(_symbols(), cfg, write=True, flow_id=rid)
        _action(request, "audit_run", symbol="ALL", engine="llm", result=out)
        return out
    except Exception as e:  # noqa: BLE001
        _action(request, "action_error", level="error", action="audit_run",
                symbol=(symbol or "ALL").upper(), error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/performance")
def dashboard_performance(symbol: Optional[str] = None,
                      basis: str = Query("actual", pattern="^(actual|llm|research|all)$"),
                      mode: str = Query("", pattern="^(|live|paper)$"),
                      days: Optional[int] = Query(None, ge=1, le=3650)) -> dict:
    rows = []
    for s in _symbols():
        stages = []
        if basis in ("llm", "research", "all"):
            stages.append("llm_outcome_audit")
        if basis in ("research", "all"):
            stages.append("portfolio_outcome_audit")
        if basis in ("actual", "all"):
            stages.append("execution_outcome_audit")
        for stage in stages:
            rows.extend(_audit_outcome_view(a) for a in artifacts.list_artifacts(stage, s))
    if basis in ("actual", "all"):
        rows.extend(_paper_live_actual_rows())
    if symbol:
        rows = [r for r in rows if r["symbol"] == symbol.upper()]
    if mode:
        rows = [r for r in rows if str(r.get("mode") or "") == mode]
    if days is not None:
        cutoff_ms = int(time.time() * 1000) - int(days) * 86_400_000
        rows = [r for r in rows if int(r.get("exit_ts") or r.get("ts") or 0) >= cutoff_ms]
    rows.sort(key=lambda r: int(r.get("exit_ts") or r.get("ts") or 0))
    rs = [float(r.get("pnl_r") or 0.0) for r in rows]
    n = len(rows); wins = [x for x in rs if x > 0]; losses = [x for x in rs if x <= 0]
    cum = 0.0; peak = 0.0; mdd = 0.0; eq = []; cum_usdt = 0.0
    usdt_available = bool(rows) and all(r.get("net_usdt") is not None for r in rows)
    risk_available = bool(rows) and all(r.get("risk_usdt") is not None for r in rows)
    for i, r in enumerate(rows):
        x = rs[i]
        cum += x
        if usdt_available:
            cum_usdt += float(r.get("net_usdt") or 0.0)
        peak = max(peak, cum); mdd = min(mdd, cum - peak)
        eq.append({"i": len(eq), "r": round(cum, 4), "usdt": round(cum_usdt, 4) if usdt_available else None,
                   "dd_r": round(cum - peak, 4),
                   "exit_ts": int(r.get("exit_ts") or r.get("ts") or 0),
                   "symbol": r.get("symbol"), "release": r.get("release"), "side": r.get("side"),
                   "order_type": r.get("order_type"), "partial_done": bool(r.get("partial_done")),
                   "exit_reason": r.get("exit_reason"), "pnl_r": r.get("pnl_r"), "net_usdt": r.get("net_usdt"),
                   "decision_ref": r.get("decision_ref"), "execution_ref": r.get("execution_ref"),
                   "mode": r.get("mode"), "actual": bool(r.get("actual")), "basis": r.get("basis")})
    pos = sum(wins); neg = sum(losses)

    def _grp(key, *, rich: bool = False):
        out: Dict[str, list] = {}
        for r in rows:
            raw_k = r.get(key)
            k = str(raw_k) if raw_k not in (None, "") else "unknown"
            out.setdefault(k, []).append(r)
        res = {}
        for k, v in sorted(out.items()):
            v_rs = [float(x.get("pnl_r") or 0.0) for x in v]
            v_pos = sum(x for x in v_rs if x > 0)
            v_neg = sum(x for x in v_rs if x <= 0)
            item: Dict[str, Any] = {
                "n": len(v),
                "net_r": round(sum(v_rs), 4),
                "win_rate": round(sum(1 for x in v_rs if x > 0) / len(v), 4) if v else None,
            }
            if rich:
                v_usdt_ok = all(x.get("net_usdt") is not None for x in v)
                item.update({
                    "net_usdt": round(sum(float(x.get("net_usdt") or 0.0) for x in v), 4) if v_usdt_ok else None,
                    "pf": round(v_pos / abs(v_neg), 4) if v_neg < 0 else None,
                    "tp_n": sum(1 for x in v if x.get("exit_reason") == "tp"),
                    "be_n": sum(1 for x in v if x.get("exit_reason") == "be"),
                    "sl_n": sum(1 for x in v if x.get("exit_reason") == "sl"),
                    "manual_n": sum(1 for x in v if x.get("exit_reason") == "manual"),
                    "partial_n": sum(1 for x in v if x.get("partial_done")),
                })
            res[k] = item
        return res

    partial_n = sum(1 for r in rows if r.get("partial_done"))
    label = {
        "actual": "executed_order (actual " + (mode if mode else "paper/live") + ")",
        "llm": "llm_counterfactual (Live + Single Run · One-Shot)",
        "research": "selected_decision (counterfactual)",
        "all": "actual + counterfactual",
    }[basis]
    return {"n": n, "net_r": round(sum(rs), 4), "avg_r": round(sum(rs) / n, 4) if n else None,
            "win_rate": round(len(wins) / n, 4) if n else None,
            "gross_r": round(sum(float(r.get("gross_r") or 0) for r in rows), 4),
            "fee_r": round(sum(float(r.get("fee_r") or 0) for r in rows), 4),
            "pf": round(pos / abs(neg), 4) if neg < 0 else None,
            "net_usdt": round(cum_usdt, 4) if usdt_available else None,
            "risk_usdt": round(sum(float(r.get("risk_usdt") or 0) for r in rows), 4) if risk_available else None,
            "worst_r": round(min(rs), 4) if rs else None, "max_dd_r": round(mdd, 4),
            "tp_n": sum(1 for r in rows if r.get("exit_reason") == "tp"),
            "be_n": sum(1 for r in rows if r.get("exit_reason") == "be"),
            "sl_n": sum(1 for r in rows if r.get("exit_reason") == "sl"),
            "manual_n": sum(1 for r in rows if r.get("exit_reason") == "manual"),
            "timeout_n": sum(1 for r in rows if r.get("exit_reason") == "timeout"),
            "partial_n": partial_n,
            "one_shot_rate": round(partial_n / n, 4) if n else None,
            "days": days,
            "basis": basis, "mode": mode or "all", "basis_label": label, "actual": basis == "actual",
            "execution_ref": None if basis in ("research", "llm") else "per-row",
            "equity": eq, "by_symbol": _grp("symbol", rich=True),
            "by_order_type": _grp("order_type"), "by_release": _grp("release"),
            "by_side": _grp("side"), "by_outcome": _grp("exit_reason"),
            "trades": list(reversed(rows[-200:])),
            "symbols": _symbols()}


def _last_kline_ts(symbol: str, interval: str, cfg: dict) -> Optional[int]:
    """Read the last closed bar open_time from jsonl in O(1) seek from EOF."""
    import json as _json
    p = klines_path(symbol, interval, cfg)
    if not p.is_file():
        return None
    try:
        with p.open("rb") as f:
            f.seek(0, 2)
            size = f.tell()
            if size <= 0:
                return None
            f.seek(max(0, size - 4096))
            chunk = f.read().decode("utf-8", errors="ignore").strip().splitlines()
            for line in reversed(chunk):
                if line.strip():
                    rec = _json.loads(line)
                    ot = int(rec.get("open_time") or 0)
                    if ot > 0:
                        return ot
    except Exception:  # noqa: BLE001
        return None
    return None


def _forecast_freshness(symbol: str, root: Path) -> dict:
    """Fast filename-only TimesFM forecast coverage check for one symbol."""
    from src.pipeline.forecast.contract import standard_forecast_spec_ids

    specs = list(standard_forecast_spec_ids(symbol).values())
    latest_names: List[str] = []
    ready = 0
    for sp in specs:
        d = root / "forecast_input" / sp
        if d.is_dir():
            files = sorted(d.glob("*.json"))
            if files:
                ready += 1
                latest_names.append(files[-1].name[:16])
    return {
        "targets_ready": ready,
        "targets_total": len(specs),
        "last": max(latest_names) if latest_names else None,
    }


@router.get("/data")
def dashboard_data() -> dict:
    from src.pipeline import profile as _profile
    cfg = load_system_config()
    prof = _profile.active_profile(cfg)
    root = data_root_for(cfg)
    macro_iv = str(prof.get("macro") or "1h")
    micro_iv = str(prof.get("micro") or "15m")
    macro_ms = interval_ms(macro_iv)
    try:
        llm_cfg = load_llm_strategy_config()
    except Exception:  # noqa: BLE001
        llm_cfg = {}
    os_cfg = load_one_shot_exit_config()
    fee_rate = taker_fee_rate()
    try:
        lg = load_light_gate_config()
    except Exception:  # noqa: BLE001
        lg = DEFAULT_LIGHT_GATE
    try:
        hg = load_hard_guard_config()
    except Exception:  # noqa: BLE001
        hg = DEFAULT_HARD_GUARD
    runtime = {
        "llm": {
            "provider": llm_cfg.get("provider"),
            "model": llm_cfg.get("model"),
            "prompt_id": llm_cfg.get("prompt_id"),
            "prompt_path": llm_cfg.get("prompt_path"),
            "temperature": llm_cfg.get("temperature"),
            "thinking": llm_cfg.get("thinking"),
            "reasoning_effort": llm_cfg.get("reasoning_effort"),
            "max_output_tokens": llm_cfg.get("max_output_tokens"),
            "timeout_seconds": llm_cfg.get("timeout_seconds"),
            "channel": llm_cfg.get("channel"),
        },
        "light_gate": {
            **lg.to_dict(),
            "order_cooldown_hours": round(lg.order_cooldown_ms(macro_ms) / 3_600_000.0, 2),
            "hold_cooldown_hours": round(lg.hold_cooldown_ms(macro_ms) / 3_600_000.0, 2),
        },
        "exit_policy": {
            "taker_fee_rate": fee_rate,
            "round_trip_fee_pct": round(fee_rate * 200.0, 4),
            "one_shot": asdict(os_cfg) if os_cfg is not None else {"enabled": False},
        },
        "hard_guard": hg.to_dict(),
        "cross_assets": list(((cfg.get("data") or {}).get("cross_assets") or [])),
    }
    inst_reg = load_instruments()
    instruments: Dict[str, dict] = {}
    for s in _symbols():
        base = inst_reg.get(s) or {}
        cm = cost_model(s)
        instruments[s] = {
            "execution_symbol": cm.get("execution_symbol") or s,
            "precision_qty": base.get("precision_qty"),
            "precision_price": base.get("precision_price"),
            "min_order_qty": base.get("min_order_qty"),
            "sl_slippage_buffer": cm.get("sl_slippage_buffer"),
            "maker_fee_rate": cm.get("maker_fee_rate"),
            "taker_fee_rate": cm.get("taker_fee_rate"),
            "maker_fee_pct": round(float(cm.get("maker_fee_rate") or 0.0) * 100.0, 4),
            "taker_fee_pct": round(float(cm.get("taker_fee_rate") or 0.0) * 100.0, 4),
            "round_trip_fee_pct": round((float(cm.get("maker_fee_rate") or 0.0) + float(cm.get("taker_fee_rate") or 0.0)) * 100.0, 4),
        }
    out = {"symbols": {},
           "profile": {"id": prof.get("id"), "micro": micro_iv, "macro": macro_iv,
                       "decision_interval_minutes": int(macro_ms // 60_000),
                       "micro_interval_minutes": prof.get("decision_interval_minutes"),
                       "audit_timeout_macro_bars": prof.get("audit_timeout_macro_bars")},
           "runtime": runtime,
           "instruments": instruments,
           "bindings": _bindings(), "live_wired": live_available(),
           "live_available": live_available(), "live_armed": live_available(),
           "live_enabled": live_available(),
           "paper_only": False, "actual_basis": "executed_order (paper/live)"}
    paper_root = paper_live_root(cfg)
    for s in _symbols():
        obs = sorted(glob.glob(str(root / s / "observation" / "*.json")))
        dec_counts = {st: len(artifacts.list_artifacts(st, s))
                      for st in ("portfolio_decision", "strategy_decision",
                                 "portfolio_outcome_audit", "llm_outcome_audit",
                                 "execution_outcome_audit")}
        dec_counts["llm_strategy_run"] = len(glob.glob(str(root / s / "llm_strategy_run" / "*.json")))
        led = ExecutionLedger(s, root=root)
        paper_led = ExecutionLedger(s, root=paper_root)
        out["symbols"][s] = {
            "observations": len(obs),
            "first": Path(obs[0]).name[:15] if obs else None,
            "last": Path(obs[-1]).name[:15] if obs else None,
            "raw_last_micro": _last_kline_ts(s, micro_iv, cfg),
            "raw_last_macro": _last_kline_ts(s, macro_iv, cfg),
            "forecast": _forecast_freshness(s, root),
            "decisions": dec_counts,
            "ledger": {
                "submitted": sum(1 for e in led.events() if e.get("type") == "submitted"),
                "closed": len(led.closed_trades()), "open": bool(led.open_state()),
                "paper_closed": len(paper_led.closed_trades()),
                "paper_open": bool(paper_led.open_state()),
            },
        }
    return out


def _live_symbol(s: str, root) -> dict:
    led = ExecutionLedger(s, root=root)
    actuals = sorted((_audit_outcome_view(a) for a in artifacts.list_artifacts("execution_outcome_audit", s)),
                     key=lambda x: int(x.get("exit_ts") or x.get("ts") or 0), reverse=True)
    state = led.open_state()
    return {"symbol": s, "open_state": state, "submitted": sum(1 for e in led.events() if e.get("type") == "submitted"),
            "closed": len(led.closed_trades()), "actual_count": len(actuals),
            "latest_actual": actuals[0] if actuals else None,
            "ledger": {"events": len(led.events()), "path": str(led.path)}}


@router.get("/live")
def dashboard_live() -> dict:
    """Live status: real (armed) + paper-live sessions, merged by symbol (one mode per symbol)."""
    available = live_available(); armed = available
    live_sessions = live_status(); paper_sessions = paper_status()
    sessions = {**live_sessions, **paper_sessions}
    running = [s for s, x in sessions.items() if x.get("running")]
    stopping = [s for s, x in sessions.items() if x.get("stopping")]
    eqs = [float(x.get("equity_usdt") or 0) for x in sessions.values() if float(x.get("equity_usdt") or 0) > 0]
    account = {
        "equity_usdt": round(max(eqs), 4) if eqs else None,
        "open_risk_usdt": round(sum(float(x.get("open_risk_usdt") or 0) for x in sessions.values()), 4),
        "pending_risk_usdt": round(sum(float(x.get("pending_risk_usdt") or 0) for x in sessions.values()), 4),
        "notional_usdt": round(sum(float(x.get("notional_usdt") or 0) for x in sessions.values()), 4),
        "open_positions": sum(1 for x in sessions.values() if x.get("position")),
        "running": len(running), "running_symbols": sorted(running), "stopping_symbols": sorted(stopping),
        "live_running": sum(1 for x in live_sessions.values() if x.get("running")),
        "paper_running": sum(1 for x in paper_sessions.values() if x.get("running")),
        "live_symbols": sorted(s for s, x in live_sessions.items() if x.get("running") or x.get("stopping")),
        "paper_symbols": sorted(s for s, x in paper_sessions.items() if x.get("running") or x.get("stopping")),
        "live_equity_usdt": round(max([float(x.get("equity_usdt") or 0) for x in live_sessions.values()] or [0]), 4) or None,
        "paper_equity_usdt": round(max([float(x.get("equity_usdt") or 0) for x in paper_sessions.values()] or [0]), 4) or None,
    }
    if not available:
        msg = "LIVE NOT CONFIGURED — Binance Spot Margin Cross credentials missing (BINANCE_API_KEY / BINANCE_API_SECRET in .env); real live Start disabled; Paper Live still works."
    else:
        msg = "LIVE READY — selecting Live and starting a symbol sends real Binance orders on the next decision cycle; Stop is per symbol. Paper Live is separate."
    syms = _symbols()
    presets = load_live_presets(load_system_config(), symbols=syms)
    return {"wired": True, "mode": "live", "paper_only": False, "modes": ["paper", "live"],
            "paper_available": True, "arm_required": False,
            "available": available, "armed": armed, "real_live": armed,
            "live_enabled": armed, "sessions": sessions,
            "live_sessions": live_sessions, "paper_sessions": paper_sessions,
            "account": account, "bindings": _bindings(), "symbols": syms,
            "presets": presets, "message": msg}


@router.get("/live/presets")
def dashboard_live_presets_get() -> dict:
    return load_live_presets(load_system_config(), symbols=_symbols())


@router.post("/live/presets")
async def dashboard_live_presets_save(request: Request) -> dict:
    try:
        body = await request.json()
        saved = save_live_presets(body, load_system_config(), symbols=_symbols())
        _action(request, "live_presets_save", symbols=sorted((saved.get("symbols") or {}).keys()))
        return saved
    except Exception as e:  # noqa: BLE001
        _action(request, "action_error", level="error", action="live_presets_save", error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/live/start-all")
async def dashboard_live_start_all(request: Request) -> dict:
    """Batch-start multiple symbols using saved presets + optional per-symbol overrides."""
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="request body must be a JSON object")
    mode = str(body.get("mode") or "live").strip().lower()
    if mode not in ("live", "paper"):
        raise HTTPException(status_code=400, detail="mode must be 'live' or 'paper'")
    if mode == "live" and not live_available():
        _action(request, "live_start_all_denied", level="warn", reason="not_configured")
        raise HTTPException(status_code=400, detail="live not configured: missing Binance Spot Margin Cross credentials")

    cfg = load_system_config()
    all_syms = _symbols()
    req_syms = body.get("symbols")
    if req_syms is None:
        targets = list(all_syms)
    else:
        if not isinstance(req_syms, list) or not req_syms:
            raise HTTPException(status_code=400, detail="symbols must be a non-empty list")
        allowed = set(all_syms)
        targets = [str(s).upper() for s in req_syms]
        unknown = [s for s in targets if s not in allowed]
        if unknown:
            raise HTTPException(status_code=400, detail=f"unregistered symbols: {unknown}")

    presets = load_live_presets(cfg, symbols=all_syms).get("symbols") or {}
    overrides = body.get("overrides") if isinstance(body.get("overrides"), dict) else {}
    overrides_norm = {str(k).upper(): v for k, v in overrides.items() if isinstance(v, dict)}
    eq_default = 1000.0 if body.get("equity_usdt") is None else float(body["equity_usdt"])

    current_sessions = {**live_status(), **paper_status()}
    started: list[dict] = []
    skipped: list[dict] = []
    errors: dict[str, str] = {}

    for sym in targets:
        cur = current_sessions.get(sym) or {}
        if cur.get("running") or cur.get("stopping"):
            skipped.append({"symbol": sym, "reason": "already_running", "mode": cur.get("mode")})
            continue
        base_cfg = dict(presets.get(sym) or {})
        ov = overrides_norm.get(sym) or {}
        cap_raw = ov.get("cap_usdt", base_cfg.get("cap_usdt"))
        risk_raw = ov.get("risk_pct", base_cfg.get("risk_pct", 1.0))
        strat = str(ov.get("strategy_mode", base_cfg.get("strategy_mode", "llm")) or "llm").strip().lower()
        try:
            risk_pct = validate_risk_pct(None if risk_raw is None else float(risk_raw))
            cap_usdt = validate_cap_usdt(None if cap_raw is None else float(cap_raw))
            if strat not in ("llm", "python"):
                raise ValueError(f"invalid strategy_mode: {strat!r}")
            if mode == "paper":
                eq = eq_default if ov.get("equity_usdt") is None else float(ov["equity_usdt"])
                loop = start_paper_live(sym, risk_pct_override=risk_pct, cap_usdt=cap_usdt,
                                        equity_usdt=eq, strategy_mode=strat)
            else:
                loop = start_live(sym, risk_pct_override=risk_pct, cap_usdt=cap_usdt,
                                  strategy_mode=strat)
            st = loop.status()
            started.append({"symbol": sym, "run_id": st.get("run_id"), "mode": mode,
                            "cap_usdt": cap_usdt, "risk_pct": risk_pct, "strategy_mode": strat})
        except Exception as exc:  # noqa: BLE001
            errors[sym] = str(exc)[:300]

    _action(request, "live_start_all", mode=mode,
            started=[x["symbol"] for x in started],
            skipped=[x["symbol"] for x in skipped],
            errors=errors)
    return {"mode": mode, "started": started, "skipped": skipped, "errors": errors}


@router.post("/live/stop-all")
async def dashboard_live_stop_all(request: Request) -> dict:
    """Batch-stop all running live/paper loops (or a specified subset)."""
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    if not isinstance(body, dict):
        body = {}
    req_syms = body.get("symbols")
    sessions = {**live_status(), **paper_status()}
    if req_syms is None:
        targets = sorted(s for s, x in sessions.items() if x.get("running") or x.get("stopping"))
    else:
        targets = [str(s).upper() for s in req_syms]

    stopped: list[str] = []
    errors: dict[str, str] = {}
    for sym in targets:
        try:
            if stop_live(sym):
                stopped.append(sym)
        except Exception as exc:  # noqa: BLE001
            errors[sym] = str(exc)[:300]

    _action(request, "live_stop_all", stopped=stopped, errors=errors)
    return {"stopped": stopped, "errors": errors}


@router.post("/live/start")
def dashboard_live_start(request: Request, symbol: str = Query(...),
                     risk_pct: Optional[float] = None, cap_usdt: Optional[float] = None,
                     mode: str = Query("live", pattern="^(live|paper)$"),
                     equity_usdt: Optional[float] = None,
                     strategy_mode: str = Query("llm", pattern="^(python|llm)$")) -> dict:
    cfg = load_system_config()
    try:
        risk_pct = validate_risk_pct(risk_pct)
        cap_usdt = validate_cap_usdt(cap_usdt)
        if mode == "paper":
            eq = 1000.0 if equity_usdt is None else float(equity_usdt)
            loop = start_paper_live(symbol, risk_pct_override=risk_pct, cap_usdt=cap_usdt,
                                    equity_usdt=eq, strategy_mode=strategy_mode)
            out = loop.status()
            _action(request, "paper_live_start", symbol=symbol.upper(), run_id=out.get("run_id"),
                    risk_pct_override=risk_pct, cap_usdt=cap_usdt, equity_usdt=out.get("equity_usdt"),
                    strategy_mode=strategy_mode)
            return out
        if not live_available():
            _action(request, "live_start_denied", level="warn", symbol=symbol.upper(), reason="not_configured")
            raise HTTPException(status_code=400, detail="live not configured: missing Binance Spot Margin Cross credentials")
        loop = start_live(symbol, risk_pct_override=risk_pct, cap_usdt=cap_usdt,
                          strategy_mode=strategy_mode)
        out = loop.status()
        _action(request, "live_start", symbol=symbol.upper(), run_id=out.get("run_id"),
                risk_pct_override=risk_pct, cap_usdt=cap_usdt, equity_usdt=out.get("equity_usdt"),
                strategy_mode=strategy_mode)
        return out
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        _action(request, "action_error", level="error", action="live_start",
                symbol=symbol.upper(), mode=mode, error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/live/stop")
def dashboard_live_stop(request: Request, symbol: str = Query(...)) -> dict:
    try:
        out = stop_live(symbol)
        _action(request, "live_stop", symbol=symbol.upper(), stopped=bool(out))
        return {"stopped": bool(out), "status": out}
    except Exception as e:  # noqa: BLE001
        _action(request, "action_error", level="error", action="live_stop",
                symbol=symbol.upper(), error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/live/preflight")
def dashboard_live_preflight(request: Request, symbol: str = Query(...), cap_usdt: Optional[float] = None,
                         risk_pct: Optional[float] = None,
                         balance_usdt: Optional[float] = None,
                         mode: str = Query("live", pattern="^(live|paper)$"),
                         strategy_mode: str = Query("llm", pattern="^(python|llm)$")) -> dict:
    """Optional read-only sizing check (no order, no Binance call).

    Equity comes from the caller's balance_usdt (UI passes the start/cycle snapshot) or preview default.
    """
    cfg = load_system_config()
    try:
        risk_pct = validate_risk_pct(risk_pct)
        cap_usdt = validate_cap_usdt(cap_usdt)
        equity_source = "cap" if cap_usdt is not None else None
        if balance_usdt is None:
            balance_usdt = 1000.0
            if equity_source is None:
                equity_source = "preview_default_1000"
        elif equity_source is None:
            equity_source = "snapshot"  # supplied by UI from Start/cycle equity snapshot; no Binance call
        if strategy_mode == "llm":
            from src.pipeline.llm_strategy.live_decision import LLMDecisionSource
            source = LLMDecisionSource(cfg=cfg, mode=mode)
        else:
            source = decision_source_for(symbol, cfg)
        current = source.latest(symbol)
        view = source.latest_selected(symbol) if hasattr(source, "latest_selected") else current
        if view is None or view.intent is None:
            return {"ok": False, "reason": "no_selected_decision", "symbol": symbol.upper(),
                    "mode": mode, "strategy_mode": strategy_mode}
        intent = view.intent
        cfg_exec = load_executor_config(symbol)
        cost = cost_model(symbol)
        cfg_exec.sl_slippage_buffer = float(cost.get("sl_slippage_buffer") or 0.0)
        cfg_exec.taker_fee_rate = float(cost.get("taker_fee_rate") or 0.0)
        sp = preview_sizing(intent, cfg_exec, cap_usdt=cap_usdt, balance_usdt=balance_usdt,
                            risk_pct_override=risk_pct)
        out = sp.__dict__.copy()
        out.update({"symbol": symbol.upper(), "mode": mode, "strategy_mode": strategy_mode,
                    "decision_ref": view.decision_ref,
                    "selection_mode": "latest_selected", "current_action": (current.action if current else None),
                    "current_decision_ref": (current.decision_ref if current else None),
                    "decision_ts": view.ts, "release": view.release, "priority": view.priority,
                    "order_type": intent.order_type, "limit_price": intent.limit_price,
                    "entry_ref": intent.entry_ref, "stop_loss": intent.stop_loss,
                    "take_profit": intent.take_profit,
                    "cap_usdt": cap_usdt, "balance_usdt": balance_usdt,
                    "equity_source": equity_source,
                    "exchange_min_notional_checked": False,
                    "note": "risk base = cap if cap set, else equity; qty below min_order_qty → skip (no round-up)"})
        return out
    except Exception as e:  # noqa: BLE001
        _action(request, "action_error", level="error", action="preflight", symbol=symbol.upper(),
                error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/paper/replay")
def dashboard_paper_replay(request: Request, symbol: str = Query(...), ts_from: Optional[int] = None,
                   ts_to: Optional[int] = None, cap_usdt: Optional[float] = None,
                   risk_pct: Optional[float] = None, balance_usdt: float = 1000.0,
                   fresh: bool = True) -> dict:
    cfg = load_system_config()
    rid = _req_id(request)
    try:
        out = run_paper_replay(symbol, cfg, ts_from=ts_from, ts_to=ts_to, write_audit=True,
                               cap_usdt=cap_usdt, risk_pct_override=risk_pct,
                               balance_usdt=balance_usdt, fresh=fresh, flow_id=rid)
        _action(request, "paper_replay", symbol=symbol.upper(), run_id=out.get("run_id"),
                submitted=out.get("submitted"), closed=out.get("closed"),
                bars=out.get("bars"), fresh=fresh, cap_usdt=cap_usdt,
                risk_pct_override=risk_pct, balance_usdt=balance_usdt,
                blocked=out.get("blocked"))
        return out
    except Exception as e:  # noqa: BLE001
        _action(request, "action_error", level="error", action="paper_replay",
                symbol=symbol.upper(), error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/audits/run-actual")
def dashboard_run_actual_audits(request: Request, symbol: str = Query(...)) -> dict:
    cfg = load_system_config()
    rid = _req_id(request)
    try:
        out = audit_actual_symbol(symbol, cfg, write=True, flow_id=rid)
        _action(request, "actual_audit_run", symbol=symbol.upper(), result=out, run_id=None)
        return out
    except Exception as e:  # noqa: BLE001
        _action(request, "action_error", level="error", action="actual_audit_run",
                symbol=symbol.upper(), error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/executions")
def dashboard_executions(symbol: Optional[str] = None) -> dict:
    cfg = load_system_config()
    root = data_root_for(cfg)
    out = {}
    for s in _symbols():
        if symbol and s != symbol.upper():
            continue
        led = ExecutionLedger(s, root=root)
        out[s] = {"states": led.states()[-100:]}
    return {"symbols": _symbols(), "executions": out}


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
