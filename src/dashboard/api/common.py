"""Shared helpers for Dashboard API routers (acyclic leaf module).

All Dashboard sub-routers (`dashboard.py`, `analytics_routes.py`, `live_routes.py`)
import shared symbol discovery, audit mapping, and request-logging helpers from
this module — zero reverse/circular imports.
"""
from __future__ import annotations

import ast
import time
from typing import Any, Dict, List, Optional, Tuple

from fastapi import Request

from src.dashboard.llm_decision_adapter import adapt_llm_run
from src.execution.exit_policies import load_one_shot_exit_config
from src.pipeline.data import load_system_config
from src.pipeline.llm_strategy.runner import load_llm_strategy_config
from src.pipeline.symbol_config import load_instruments
from src.store import artifacts
from src.utils.run_log import log_event

_BINDINGS_TTL = 5.0
_BINDINGS_CACHE: Dict[str, Any] = {"at": 0.0, "data": None}


def _symbols() -> List[str]:
    """Canonical symbol universe from config/instruments.yaml + forecast views."""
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
            {
                "mode": "one_shot_exit",
                "trigger_r": os_cfg.trigger_r,
                "partial_frac": os_cfg.partial_frac,
                "be_offset_r": os_cfg.be_offset_r,
                "min_runner_tp_r": os_cfg.min_runner_tp_r,
            }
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


def _latest_by_ts(items: List[dict]) -> List[dict]:
    by: dict[int, dict] = {}
    for d in items:
        ts = int(d.get("ts") or 0)
        cur = by.get(ts)
        if cur is None or str(d.get("created_at") or "") > str(cur.get("created_at") or ""):
            by[ts] = d
    return [by[k] for k in sorted(by)]


def _actual(a: dict) -> bool:
    return bool(a.get("basis") == "executed_order" and a.get("execution_ref"))


def _net_usdt(o: dict):
    """Net PnL in USDT = qty × net(price points); None if unavailable."""
    q_raw = o.get("qty")
    n_raw = o.get("net")
    if q_raw is None or n_raw is None:
        return None
    try:
        return round(float(q_raw) * float(n_raw), 6)
    except (TypeError, ValueError):
        return None


def _risk_usdt(o: dict):
    """Initial risk in USDT = qty × risk_unit(price points)."""
    q_raw = o.get("qty")
    ru_raw = o.get("risk_unit")
    if q_raw is None or ru_raw is None:
        return None
    try:
        return round(float(q_raw) * float(ru_raw), 6)
    except (TypeError, ValueError):
        return None


def _clean_regime(raw: Any) -> Optional[str]:
    """Normalize historical stringified Python-dict `attribution.regime` into a compact label."""
    if raw is None:
        return None
    d: Optional[dict[Any, Any]]
    if isinstance(raw, dict):
        d = raw
    else:
        s = str(raw).strip()
        if not s or s.lower() == "unknown":
            return None
        if not (s.startswith("{") and s.endswith("}")):
            return s[:60]
        try:
            parsed = ast.literal_eval(s)
            d = parsed if isinstance(parsed, dict) else None
        except Exception:  # noqa: BLE001
            return s[:60]
        if not d:
            return s[:60]
    parts: List[str] = []
    for k in ("trend", "regime", "volatility", "state", "bias"):
        v = d.get(k)
        if v not in (None, "", "unknown") and not isinstance(v, (dict, list)):
            parts.append(str(v))
    if parts:
        return " / ".join(parts[:3])
    for k, v in d.items():
        if v not in (None, "", "unknown") and not isinstance(v, (dict, list)):
            parts.append(f"{k}={v}")
            if len(parts) >= 2:
                break
    return " · ".join(parts) if parts else None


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
    attr_raw = a.get("attribution")
    attr = dict(attr_raw) if isinstance(attr_raw, dict) else None
    regime_label = _clean_regime(attr.get("regime")) if attr is not None else None
    if attr is not None and regime_label is not None:
        attr["regime_label"] = regime_label
    return {
        "key": a.get("key"), "ts": int(a.get("ts") or 0), "symbol": a.get("symbol"),
        "source_stage": a.get("source_stage"), "source_key": a.get("source_key") or a.get("decision_key"),
        "release": _sel.get("release"), "strategy": _sel.get("strategy"),
        "priority": _pri, "side": _sel.get("side"),
        "order_type": order_type, "partial_done": partial_done, "partial_exit": pe,
        "trigger_r": (pe.get("trigger_r") if pe else None),
        "filled": o.get("filled", True),
        "mfe_r": o.get("mfe_r"), "mae_r": o.get("mae_r"),
        "time_to_mfe_bars": o.get("time_to_mfe_bars"),
        "capture_ratio": o.get("capture_ratio"),
        "entry_slippage_r": o.get("entry_slippage_r"),
        "config_fingerprint": a.get("config_fingerprint"),
        "attribution": attr, "regime_label": regime_label,
        "transport": a.get("transport"), "hard_guard_allowed": a.get("hard_guard_allowed"),
        "basis": a.get("basis"), "counterfactual": bool(a.get("counterfactual")),
        "actual": _actual(a), "mode": o.get("mode"), "qty": o.get("qty"),
        "owner": a.get("owner") or o.get("owner"),
        "decision_ref": a.get("decision_ref") or a.get("source_key"),
        "execution_ref": a.get("execution_ref"), "exit_reason": o.get("exit_reason"),
        "cancel_reason": o.get("cancel_reason"),
        "pnl_r": o.get("pnl_r"), "gross_r": o.get("gross_r"), "fee_r": o.get("fee_r"),
        "fee_total": o.get("fee_total"),
        "net": o.get("net"), "net_usdt": _net_usdt(o), "risk_unit": o.get("risk_unit"),
        "risk_usdt": _risk_usdt(o), "entry_ref": o.get("entry_ref"), "sl": o.get("sl"), "tp": o.get("tp"),
        "entry": o.get("entry"), "exit": o.get("exit"), "bars_held": o.get("bars_held"),
        "fill_wait_bars": o.get("fill_wait_bars"), "exit_ts": o.get("exit_ts"),
        "deadline_ms": o.get("deadline_ms"), "created_at": a.get("created_at"),
    }


def _log_paper_audit_error(sym: str, eref: Optional[str], exc: Exception) -> None:
    fields: Dict[str, Any] = {"symbol": sym, "error": str(exc)[:300]}
    if eref is not None:
        fields["execution_ref"] = eref
    log_event("dashboard", "paper_live_audit_error", level="warn", **fields)


def _paper_live_actual_payloads(
    *,
    include_unfilled: bool = False,
    symbols: Optional[List[str]] = None,
    with_bars: bool = True,
) -> List[dict]:
    """Read-only raw actual audit payloads from the separate Paper Live ledger (via AuditStore)."""
    from src.audit.store import load_paper_actual_audits

    cfg = load_system_config()
    syms = [str(s).upper() for s in symbols] if symbols is not None else _symbols()
    return load_paper_actual_audits(
        syms, cfg, include_unfilled=include_unfilled, with_bars=with_bars, on_error=_log_paper_audit_error
    )


def _paper_live_actual_rows(*, include_unfilled: bool = False) -> list:
    """Read-only actual rows from the separate Paper Live ledger."""
    return [_audit_outcome_view(p) for p in _paper_live_actual_payloads(include_unfilled=include_unfilled)]


def _audit_maps(
    *,
    paper_payloads: Optional[List[dict]] = None,
    symbols: Optional[List[str]] = None,
    with_bars: bool = False,
) -> Tuple[Dict[tuple, dict], Dict[tuple, dict]]:
    """Return `(primary_map, counterfactual_map)` keyed by `(symbol, decision_ref)`.

    Primary precedence: live actual (filled > no_fill) > paper_live actual (filled > no_fill) > llm_counterfactual.
    Including actual `no_fill` prevents rejected/cancelled live orders from falling through to counterfactual TP/BE.
    """
    from src.audit.store import dedup_actual_audits, is_filled_audit, load_llm_audits
    from src.pipeline.execution_outcome_audit import actual_unfilled_payloads

    cf: Dict[tuple, dict] = {}
    m: Dict[tuple, dict] = {}
    syms = [str(s).upper() for s in symbols] if symbols is not None else _symbols()
    cfg = load_system_config()
    for a in load_llm_audits(syms, cfg, include_unfilled=True):
        s = str(a.get("symbol") or "").upper()
        k = str(a.get("source_key") or a.get("decision_key") or a.get("decision_ref") or "")
        if s and k:
            cf[(s, k)] = a
            m[(s, k)] = a
    paper_all = (
        list(paper_payloads)
        if paper_payloads is not None
        else _paper_live_actual_payloads(include_unfilled=True, symbols=syms, with_bars=with_bars)
    )
    # Apply unfilled before filled so filled always wins for the same key within paper/live
    for p in sorted(paper_all, key=lambda x: 1 if is_filled_audit(x) else 0):
        s = str(p.get("symbol") or "").upper()
        k = str(p.get("source_key") or p.get("decision_key") or p.get("decision_ref") or "")
        if s and k:
            m[(s, k)] = p
    live_raw: List[dict] = []
    for s in syms:
        live_raw.extend(artifacts.list_artifacts("execution_outcome_audit", s, cfg))
        try:
            live_raw.extend(actual_unfilled_payloads(s, cfg=cfg))
        except Exception:  # noqa: BLE001
            pass
    for a in sorted(dedup_actual_audits(live_raw), key=lambda x: 1 if is_filled_audit(x) else 0):
        s = str(a.get("symbol") or "").upper()
        k = str(a.get("source_key") or a.get("decision_key") or a.get("decision_ref") or "")
        if s and k:
            m[(s, k)] = a
    return m, cf


def _audit_map(
    *,
    paper_payloads: Optional[List[dict]] = None,
    symbols: Optional[List[str]] = None,
    with_bars: bool = False,
) -> Dict[tuple, dict]:
    """Precedence: live actual (incl. no_fill) > paper_live actual (incl. no_fill) > llm_outcome_audit."""
    primary, _ = _audit_maps(paper_payloads=paper_payloads, symbols=symbols, with_bars=with_bars)
    return primary


def _all_decisions() -> List[dict]:
    rows = []
    from src.pipeline.llm_strategy.runner import list_runs

    for s in _symbols():
        try:
            llm_rows = [r for r in (adapt_llm_run(x, include_errors=True) for x in list_runs(s)) if r]
            rows.extend(llm_rows)
        except Exception:  # noqa: BLE001
            log_event("dashboard", "llm_decision_adapter_error", level="warn", symbol=s)
    rows.sort(
        key=lambda r: (int(r.get("ts") or 0), str(r.get("created_at") or ""), r.get("symbol") or ""),
        reverse=True,
    )
    return rows
