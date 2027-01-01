"""Dashboard Live, Paper Live, Named Presets, Preflight & Executions API routes.

Uses acyclic imports from `src.dashboard.api.common` and `src.execution.live_registry`
(zero reverse imports to `dashboard.py`).
"""
from __future__ import annotations

import asyncio
import math
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from src.audit.store import dedup_actual_audits
from src.dashboard.api import common as _common
from src.execution.audit_params import cost_model
from src.execution.executor import load_executor_config
from src.execution.ledger import ExecutionLedger
from src.execution.live_presets import (
    delete_live_preset,
    load_live_presets,
    save_live_presets,
    select_live_preset,
)
from src.execution.live_registry import (
    live_available,
    live_status,
    paper_status,
    recheck_stopped_live,
    start_live,
    start_paper_live,
    stop_live,
    validate_cap_usdt,
    validate_risk_pct,
)
from src.execution.paper_replay import run_paper_replay
from src.execution.sizing import preview_sizing
from src.pipeline.data import load_system_config
from src.pipeline import profile as _profile
from src.pipeline.llm_strategy.light_gate import DEFAULT_LIGHT_GATE, load_light_gate_config
from src.store import artifacts
from src.store.history import interval_ms
from src.store.paths import data_root_for

router = APIRouter()


def _active_timeframe(cfg: dict) -> dict[str, Any]:
    try:
        prof = _profile.active_profile(cfg)
        micro = str(prof["micro"])
        macro = str(prof["macro"])
        micro_ms = int(interval_ms(micro))
        macro_ms = int(interval_ms(macro))
        if micro_ms > 0 and macro_ms >= micro_ms:
            return {
                "profile": str(prof.get("id") or ""),
                "micro": micro,
                "macro": macro,
                "micro_ms": micro_ms,
                "macro_ms": macro_ms,
            }
    except Exception:  # noqa: BLE001
        pass
    return {"profile": "15m_1h", "micro": "15m", "macro": "1h", "micro_ms": 900_000, "macro_ms": 3_600_000}


def _active_light_gate_summary() -> dict[str, float]:
    try:
        g = load_light_gate_config()
    except Exception:  # noqa: BLE001
        g = DEFAULT_LIGHT_GATE
    return {
        "min_micro_atr_pct": float(g.min_micro_atr_pct),
        "vol_expansion_atr_pct": float(g.vol_expansion_atr_pct),
        "near_prior_day_va_atr": float(g.near_prior_day_va_atr),
    }


def _live_symbol(s: str, root) -> dict:
    led = ExecutionLedger(s, root=root)
    actuals = sorted(
        (_common._audit_outcome_view(a) for a in dedup_actual_audits(artifacts.list_artifacts("execution_outcome_audit", s))),
        key=lambda x: int(x.get("exit_ts") or x.get("ts") or 0),
        reverse=True,
    )
    state = led.open_state()
    return {
        "symbol": s, "open_state": state,
        "submitted": sum(1 for e in led.events() if e.get("type") == "submitted"),
        "closed": len(led.closed_trades()), "actual_count": len(actuals),
        "latest_actual": actuals[0] if actuals else None,
        "ledger": {"events": len(led.events()), "path": str(led.path)},
    }


@router.get("/live")
def dashboard_live() -> dict:
    """Live status: real (armed) + paper-live sessions, merged by symbol (one mode per symbol)."""
    available = live_available()
    armed = available
    live_sessions = live_status()
    paper_sessions = paper_status()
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
    syms = _common._symbols()
    cfg = load_system_config()
    presets = load_live_presets(cfg, symbols=syms)
    return {
        "wired": True, "mode": "live", "paper_only": False, "modes": ["paper", "live"],
        "paper_available": True, "arm_required": False,
        "available": available, "armed": armed, "real_live": armed,
        "live_enabled": armed, "sessions": sessions,
        "live_sessions": live_sessions, "paper_sessions": paper_sessions,
        "account": account, "bindings": _common._bindings(), "symbols": syms,
        "timeframe": _active_timeframe(cfg),
        "light_gate": _active_light_gate_summary(),
        "presets": presets, "message": msg,
    }


@router.get("/live/presets")
def dashboard_live_presets_get() -> dict:
    return load_live_presets(load_system_config(), symbols=_common._symbols())


@router.post("/live/presets")
async def dashboard_live_presets_save(request: Request) -> dict:
    try:
        body = await request.json()
        # Prevent disabling any symbol that is actively running or has an open/pending order.
        incoming_syms = body.get("symbols") if isinstance(body, dict) else None
        if isinstance(incoming_syms, dict):
            active_sessions = {**live_status(), **paper_status()}
            for raw_sym, entry in incoming_syms.items():
                if isinstance(entry, dict) and entry.get("enabled") is not None and not bool(entry.get("enabled")):
                    sym = str(raw_sym).upper()
                    cur = active_sessions.get(sym) or {}
                    if cur.get("running") or cur.get("stopping") or cur.get("position") or cur.get("pending"):
                        raise ValueError(f"stop loop and resolve open/pending orders before disabling {sym}")
        saved = await asyncio.to_thread(save_live_presets, body, load_system_config(), symbols=_common._symbols())
        _common._action(
            request, "live_presets_save",
            preset=saved.get("active_preset"),
            symbols=sorted((saved.get("symbols") or {}).keys()),
        )
        return saved
    except Exception as e:  # noqa: BLE001
        _common._action(request, "action_error", level="error", action="live_presets_save", error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/live/presets/select")
async def dashboard_live_presets_select(request: Request) -> dict:
    try:
        body = await request.json()
        name = str((body or {}).get("name") or "").strip()
        selected = await asyncio.to_thread(select_live_preset, name, load_system_config(), symbols=_common._symbols())
        _common._action(request, "live_presets_select", preset=selected.get("active_preset"))
        return selected
    except Exception as e:  # noqa: BLE001
        _common._action(request, "action_error", level="error", action="live_presets_select", error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/live/presets/{name}")
def dashboard_live_presets_delete(request: Request, name: str) -> dict:
    try:
        out = delete_live_preset(name, load_system_config(), symbols=_common._symbols())
        _common._action(request, "live_presets_delete", preset=name, active_preset=out.get("active_preset"))
        return out
    except Exception as e:  # noqa: BLE001
        _common._action(request, "action_error", level="error", action="live_presets_delete", error=str(e)[:300])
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
        _common._action(request, "live_start_all_denied", level="warn", reason="not_configured")
        raise HTTPException(status_code=400, detail="live not configured: missing Binance Spot Margin Cross credentials")

    cfg = load_system_config()
    all_syms = _common._symbols()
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

    presets_doc = load_live_presets(cfg, symbols=all_syms)
    preset_name = body.get("preset")
    if preset_name:
        pmap = presets_doc.get("presets") or {}
        if preset_name not in pmap:
            raise HTTPException(status_code=400, detail=f"preset not found: {preset_name!r}")
        presets = pmap[preset_name].get("symbols") or {}
    else:
        presets = presets_doc.get("symbols") or {}

    overrides_raw = body.get("overrides")
    overrides: dict[str, Any] = overrides_raw if isinstance(overrides_raw, dict) else {}
    overrides_norm = {str(k).upper(): v for k, v in overrides.items() if isinstance(v, dict)}
    if body.get("equity_usdt") is None:
        eq_default = 1000.0
    else:
        try:
            eq_default = float(body["equity_usdt"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="equity_usdt must be a positive number")
        if not math.isfinite(eq_default) or eq_default <= 0:
            raise HTTPException(status_code=400, detail="equity_usdt must be a positive number")

    current_sessions = {**live_status(), **paper_status()}
    def _run_starts() -> tuple[list[dict], list[dict], dict[str, str]]:
        started_l: list[dict] = []
        skipped_l: list[dict] = []
        errors_l: dict[str, str] = {}
        for sym in targets:
            cur = current_sessions.get(sym) or {}
            if cur.get("running") or cur.get("stopping"):
                skipped_l.append({"symbol": sym, "reason": "already_running", "mode": cur.get("mode")})
                continue
            base_cfg = dict(presets.get(sym) or {})
            ov = overrides_norm.get(sym) or {}
            if base_cfg.get("enabled", True) is False and ov.get("enabled") is not True:
                skipped_l.append({"symbol": sym, "reason": "disabled"})
                continue
            cap_raw = ov.get("cap_usdt", base_cfg.get("cap_usdt"))
            risk_raw = ov.get("risk_pct", base_cfg.get("risk_pct", 1.0))
            strat = str(ov.get("strategy_mode", base_cfg.get("strategy_mode", "llm")) or "llm").strip().lower()
            try:
                risk_pct = validate_risk_pct(None if risk_raw is None else float(risk_raw))
                cap_usdt = validate_cap_usdt(None if cap_raw is None else float(cap_raw))
                if strat != "llm":
                    raise ValueError(f"unsupported strategy_mode: {strat!r} (only 'llm' is active)")
                if mode == "paper":
                    eq = eq_default if ov.get("equity_usdt") is None else float(ov["equity_usdt"])
                    loop = start_paper_live(
                        sym, risk_pct_override=risk_pct, cap_usdt=cap_usdt,
                        equity_usdt=eq, strategy_mode="llm",
                    )
                else:
                    loop = start_live(
                        sym, risk_pct_override=risk_pct, cap_usdt=cap_usdt,
                        strategy_mode="llm",
                    )
                st = loop.status()
                started_l.append({
                    "symbol": sym, "run_id": st.get("run_id"), "mode": mode,
                    "cap_usdt": cap_usdt, "risk_pct": risk_pct, "strategy_mode": "llm",
                })
            except Exception as exc:  # noqa: BLE001
                errors_l[sym] = str(exc)[:300]
        return started_l, skipped_l, errors_l

    started, skipped, errors = await asyncio.to_thread(_run_starts)

    _common._action(
        request, "live_start_all", mode=mode,
        started=[x["symbol"] for x in started],
        skipped=[x["symbol"] for x in skipped],
        errors=errors,
    )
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
        if not isinstance(req_syms, list):
            raise HTTPException(status_code=400, detail="symbols must be a list")
        targets = [str(s).upper() for s in req_syms]

    def _run_stops() -> tuple[list[str], dict[str, str]]:
        stopped_l: list[str] = []
        errors_l: dict[str, str] = {}
        for sym in targets:
            try:
                if stop_live(sym):
                    stopped_l.append(sym)
            except Exception as exc:  # noqa: BLE001
                errors_l[sym] = str(exc)[:300]
        return stopped_l, errors_l

    stopped, errors = await asyncio.to_thread(_run_stops)

    _common._action(request, "live_stop_all", stopped=stopped, errors=errors)
    return {"stopped": stopped, "errors": errors}


@router.post("/live/start")
def dashboard_live_start(
    request: Request,
    symbol: str = Query(...),
    risk_pct: Optional[float] = None,
    cap_usdt: Optional[float] = None,
    mode: str = Query("live", pattern="^(live|paper)$"),
    equity_usdt: Optional[float] = None,
    strategy_mode: str = Query("llm", pattern="^(llm)$"),
) -> dict:
    try:
        risk_pct = validate_risk_pct(risk_pct)
        cap_usdt = validate_cap_usdt(cap_usdt)
        if mode == "paper":
            eq = 1000.0 if equity_usdt is None else float(equity_usdt)
            loop = start_paper_live(
                symbol, risk_pct_override=risk_pct, cap_usdt=cap_usdt,
                equity_usdt=eq, strategy_mode=strategy_mode,
            )
            out = loop.status()
            _common._action(
                request, "paper_live_start", symbol=symbol.upper(), run_id=out.get("run_id"),
                risk_pct_override=risk_pct, cap_usdt=cap_usdt, equity_usdt=out.get("equity_usdt"),
                strategy_mode=strategy_mode,
            )
            return out
        if not live_available():
            _common._action(request, "live_start_denied", level="warn", symbol=symbol.upper(), reason="not_configured")
            raise HTTPException(status_code=400, detail="live not configured: missing Binance Spot Margin Cross credentials")
        loop = start_live(
            symbol, risk_pct_override=risk_pct, cap_usdt=cap_usdt,
            strategy_mode=strategy_mode,
        )
        out = loop.status()
        _common._action(
            request, "live_start", symbol=symbol.upper(), run_id=out.get("run_id"),
            risk_pct_override=risk_pct, cap_usdt=cap_usdt, equity_usdt=out.get("equity_usdt"),
            strategy_mode=strategy_mode,
        )
        return out
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        _common._action(request, "action_error", level="error", action="live_start",
                        symbol=symbol.upper(), mode=mode, error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/live/stop")
def dashboard_live_stop(request: Request, symbol: str = Query(...)) -> dict:
    try:
        out = stop_live(symbol)
        _common._action(request, "live_stop", symbol=symbol.upper(), stopped=bool(out))
        return {"stopped": bool(out), "status": out}
    except Exception as e:  # noqa: BLE001
        _common._action(request, "action_error", level="error", action="live_stop",
                        symbol=symbol.upper(), error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/live/preflight")
def dashboard_live_preflight(
    request: Request,
    symbol: str = Query(...),
    cap_usdt: Optional[float] = None,
    risk_pct: Optional[float] = None,
    balance_usdt: Optional[float] = None,
    mode: str = Query("live", pattern="^(live|paper)$"),
    strategy_mode: str = Query("llm", pattern="^(llm)$"),
) -> dict:
    """Optional read-only sizing check (no order, no Binance call)."""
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
            equity_source = "snapshot"
        from src.pipeline.llm_strategy.live_decision import LLMDecisionSource
        source = LLMDecisionSource(cfg=cfg, mode=mode)
        current = source.latest(symbol)
        view = source.latest_selected(symbol) if hasattr(source, "latest_selected") else current
        if view is None or view.intent is None:
            return {
                "ok": False, "reason": "no_selected_decision", "symbol": symbol.upper(),
                "mode": mode, "strategy_mode": strategy_mode,
            }
        intent = view.intent
        cfg_exec = load_executor_config(symbol)
        cost = cost_model(symbol)
        cfg_exec.sl_slippage_buffer = float(cost.get("sl_slippage_buffer") or 0.0)
        cfg_exec.taker_fee_rate = float(cost.get("taker_fee_rate") or 0.0)
        sp = preview_sizing(
            intent, cfg_exec, cap_usdt=cap_usdt, balance_usdt=balance_usdt,
            risk_pct_override=risk_pct,
        )
        out = sp.__dict__.copy()
        out.update({
            "symbol": symbol.upper(), "mode": mode, "strategy_mode": strategy_mode,
            "decision_ref": view.decision_ref,
            "selection_mode": "latest_selected", "current_action": (current.action if current else None),
            "current_decision_ref": (current.decision_ref if current else None),
            "decision_ts": view.ts, "release": view.release, "priority": view.priority,
            "order_type": intent.order_type, "limit_price": intent.limit_price,
            "entry_ref": intent.entry_ref, "stop_loss": intent.stop_loss,
            "take_profit": intent.take_profit,
            "cap_usdt": cap_usdt, "balance_usdt": balance_usdt,
            "equity_source": equity_source,
            "exchange_min_notional_checked": bool(cfg_exec.min_notional_usdt > 0),
            "min_notional_usdt": cfg_exec.min_notional_usdt,
            "note": "risk base = cap if cap set, else equity; qty below min_order_qty or min_notional → skip (no round-up)",
        })
        return out
    except Exception as e:  # noqa: BLE001
        _common._action(request, "action_error", level="error", action="preflight", symbol=symbol.upper(),
                        error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/paper/replay")
def dashboard_paper_replay(
    request: Request,
    symbol: str = Query(...),
    ts_from: Optional[int] = None,
    ts_to: Optional[int] = None,
    cap_usdt: Optional[float] = None,
    risk_pct: Optional[float] = None,
    balance_usdt: float = 1000.0,
    fresh: bool = True,
) -> dict:
    sym_u = symbol.upper()
    active_sessions = {**live_status(), **paper_status()}
    cur = active_sessions.get(sym_u) or {}
    if cur.get("running") or cur.get("stopping") or cur.get("position") or cur.get("pending"):
        raise HTTPException(
            status_code=409,
            detail=f"{sym_u} has an active or unresolved live/paper session; stop and resolve before paper replay",
        )
    cfg = load_system_config()
    rid = _common._req_id(request)
    try:
        out = run_paper_replay(
            symbol, cfg, ts_from=ts_from, ts_to=ts_to, write_audit=True,
            cap_usdt=cap_usdt, risk_pct_override=risk_pct,
            balance_usdt=balance_usdt, fresh=fresh, flow_id=rid,
        )
        _common._action(
            request, "paper_replay", symbol=symbol.upper(), run_id=out.get("run_id"),
            submitted=out.get("submitted"), closed=out.get("closed"),
            bars=out.get("bars"), fresh=fresh, cap_usdt=cap_usdt,
            risk_pct_override=risk_pct, balance_usdt=balance_usdt,
            blocked=out.get("blocked"),
        )
        return out
    except Exception as e:  # noqa: BLE001
        _common._action(request, "action_error", level="error", action="paper_replay",
                        symbol=symbol.upper(), error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/live/recheck")
async def dashboard_live_recheck(request: Request, symbol: str = Query(...)) -> dict:
    """Re-probe a stopped unresolved symbol against Binance and unlock UI if now flat."""
    sym = symbol.upper()
    try:
        out = await asyncio.to_thread(recheck_stopped_live, sym)
        _common._action(request, "live_recheck", symbol=sym, resolved=out.get("resolved"))
        return out
    except Exception as e:  # noqa: BLE001
        _common._action(request, "action_error", level="error", action="live_recheck",
                        symbol=sym, error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/executions")
def dashboard_executions(symbol: Optional[str] = None) -> dict:
    cfg = load_system_config()
    root = data_root_for(cfg)
    out = {}
    for s in _common._symbols():
        if symbol and s != symbol.upper():
            continue
        led = ExecutionLedger(s, root=root)
        out[s] = {"states": led.states()[-100:]}
    return {"symbols": _common._symbols(), "executions": out}
