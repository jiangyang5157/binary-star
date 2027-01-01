"""Dashboard analytics & data-health API routes (`/audits`, `/performance`, `/data`).

Extracted from `dashboard.py`. Resolves shared helpers via `src.dashboard.api.dashboard`
so module-level monkeypatches in unit tests apply uniformly.
"""
from __future__ import annotations

import glob
import os
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from src.audit.store import (
    dedup_actual_audits,
    is_filled_audit,
    load_actual_audits,
    load_llm_audits,
    split_filled_and_unfilled,
)
from src.dashboard.api import common as _common
from src.execution.audit_params import cost_model, taker_fee_rate
from src.execution.exit_policies import load_heartbeat_config, load_one_shot_exit_config
from src.execution.ledger import ExecutionLedger
from src.execution.live_registry import live_available, paper_live_root
from src.pipeline.data import load_system_config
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

router = APIRouter()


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


def _parse_file_ts_ms(name: Optional[str]) -> Optional[int]:
    if not name:
        return None
    s = str(name).strip()
    try:
        dt = datetime.strptime(s[:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except ValueError:
        return None


def _profile_override_paths(profile_id: str) -> Dict[str, List[str]]:
    """Inspect `config/timeframes/<profile_id>/*.yaml` to report overridden config leaf keys."""
    import yaml
    from src.utils.path_utils import resolve_project_root

    out: Dict[str, List[str]] = {}
    if not profile_id:
        return out
    base_dir = Path(resolve_project_root()) / "config" / "timeframes" / profile_id
    if not base_dir.is_dir():
        return out

    def _flatten(obj: Any, prefix: str = "") -> List[str]:
        if not isinstance(obj, dict):
            return [prefix] if prefix else []
        keys_out: List[str] = []
        for k, v in obj.items():
            nxt = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict) and v:
                keys_out.extend(_flatten(v, nxt))
            else:
                keys_out.append(nxt)
        return keys_out

    for name in ("llm_strategy", "execution", "observation"):
        p = base_dir / f"{name}.yaml"
        if p.is_file():
            try:
                doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
                if isinstance(doc, dict) and doc:
                    out[name] = sorted(_flatten(doc))
            except Exception:  # noqa: BLE001
                pass
    return out


def _provider_key_configured(provider: Optional[str]) -> Optional[bool]:
    p = str(provider or "").strip().lower()
    if not p:
        return None
    env_map = {
        "gemini": ("GEMINI_API_KEY",),
        "deepseek": ("DEEPSEEK_API_KEY",),
        "openai": ("OPENAI_API_KEY",),
        "anthropic": ("ANTHROPIC_API_KEY",),
    }
    candidates = env_map.get(p)
    if not candidates:
        return None
    return any(bool(os.environ.get(k, "").strip()) for k in candidates)


def _forecast_freshness(symbol: str, root: Path, cfg: Optional[dict] = None) -> dict:
    """Fast filename-only TimesFM forecast coverage & freshness check for one symbol."""
    from src.pipeline import profile as _profile
    from src.pipeline.forecast.contract import standard_forecast_spec_ids
    from src.pipeline.forecast.view import view_targets_for_cfg

    tids = view_targets_for_cfg(cfg) if cfg is not None else None
    specs = list(standard_forecast_spec_ids(symbol, target_ids=tids).values())
    latest_names: List[str] = []
    ready = 0
    for sp in specs:
        d = root / "forecast_input" / sp
        if d.is_dir():
            files = sorted(d.glob("*.json"))
            if files:
                ready += 1
                latest_names.append(files[-1].name[:16])
    last_name = max(latest_names) if latest_names else None
    last_ms = _parse_file_ts_ms(last_name)
    age_hours = round(max(0.0, (time.time() * 1000.0 - last_ms) / 3_600_000.0), 2) if last_ms is not None else None
    macro_hours = 1.0
    try:
        prof = _profile.active_profile(cfg) if cfg is not None else _profile.active_profile()
        macro_hours = max(1.0, interval_ms(str(prof.get("macro") or "1h")) / 3_600_000.0)
    except Exception:  # noqa: BLE001
        pass
    stale = bool(age_hours is not None and age_hours > max(2.5, 2.0 * macro_hours))
    return {
        "targets_ready": ready,
        "targets_total": len(specs),
        "last": last_name,
        "last_ms": last_ms,
        "age_hours": age_hours,
        "stale": stale,
    }


@router.get("/audits")
def dashboard_audits(
    symbol: Optional[str] = None,
    outcome: Optional[str] = None,
    basis: str = Query("all", pattern="^(all|llm|actual)$"),
    mode: str = Query("", pattern="^(|live|paper)$"),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> dict:
    from src.pipeline import profile as _profile

    cfg = load_system_config()
    prof = _profile.active_profile(cfg)
    os_cfg = load_one_shot_exit_config()
    syms = _common._symbols()
    rows: list[dict[str, Any]] = []
    if basis in ("all", "llm"):
        rows.extend(_common._audit_outcome_view(a) for a in load_llm_audits(syms, cfg, include_unfilled=True))
    if basis in ("all", "actual"):
        actuals = load_actual_audits(
            syms,
            cfg,
            include_live=(mode != "paper"),
            include_paper=(mode != "live"),
            include_unfilled=True,
            on_paper_error=_common._log_paper_audit_error,
        )
        rows.extend(_common._audit_outcome_view(a) for a in actuals)
    rows.sort(key=lambda r: (int(r.get("exit_ts") or r.get("ts") or 0)), reverse=True)
    if symbol:
        rows = [r for r in rows if r["symbol"] == symbol.upper()]
    if outcome:
        rows = [r for r in rows if r["exit_reason"] == outcome]
    if mode:
        rows = [r for r in rows if str(r.get("mode") or "") == mode]
    filled_limits = sum(1 for r in rows if r.get("order_type") == "limit" and is_filled_audit(r))
    no_fill_n = sum(1 for r in rows if r.get("exit_reason") == "no_fill")
    unfilled_limits = sum(1 for r in rows if r.get("exit_reason") == "no_fill" and r.get("order_type") == "limit")
    counts = {
        "all": len(rows),
        "llm": sum(1 for r in rows if r.get("basis") == "llm_counterfactual"),
        "actual": sum(1 for r in rows if r.get("actual")),
        "tp_n": sum(1 for r in rows if r.get("exit_reason") == "tp"),
        "be_n": sum(1 for r in rows if r.get("exit_reason") == "be"),
        "sl_n": sum(1 for r in rows if r.get("exit_reason") == "sl"),
        "manual_n": sum(1 for r in rows if r.get("exit_reason") == "manual"),
        "timeout_n": sum(1 for r in rows if r.get("exit_reason") == "timeout"),
        "no_fill_n": no_fill_n,
        "limit_fill_rate": round(filled_limits / (filled_limits + unfilled_limits), 4) if (filled_limits + unfilled_limits) else None,
        "partial_n": sum(1 for r in rows if r.get("partial_done")),
    }
    ab = "executed_order (actual " + (mode if mode else "paper/live") + ")" if mode else "executed_order (paper/live)"
    return {
        "total": len(rows), "rows": rows[offset:offset + limit], "symbols": syms,
        "limit": limit, "offset": offset,
        "basis": basis, "mode": mode or "all", "counts": counts, "actual_basis": ab,
        "profile": {
            "id": prof.get("id"),
            "micro": prof.get("micro"),
            "macro": prof.get("macro"),
            "one_shot_trigger_r": (os_cfg.trigger_r if os_cfg is not None else 1.0),
        },
    }


@router.post("/audits/run")
def dashboard_run_audits(
    request: Request,
    symbol: Optional[str] = Query(None),
) -> dict:
    cfg = load_system_config()
    rid = _common._req_id(request)
    try:
        if symbol and symbol.strip():
            sym = symbol.strip().upper()
            out = audit_llm_symbol(sym, cfg, write=True, flow_id=rid)
            _common._action(request, "audit_run", symbol=sym, engine="llm", result=out)
            return out
        out = audit_llm_all(_common._symbols(), cfg, write=True, flow_id=rid)
        _common._action(request, "audit_run", symbol="ALL", engine="llm", result=out)
        return out
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        _common._action(request, "action_error", level="error", action="audit_run",
                        symbol=(symbol or "ALL").upper(), error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/audits/run-actual")
def dashboard_run_actual_audits(request: Request, symbol: str = Query(...)) -> dict:
    cfg = load_system_config()
    rid = _common._req_id(request)
    try:
        out = audit_actual_symbol(symbol, cfg, write=True, flow_id=rid)
        _common._action(request, "actual_audit_run", symbol=symbol.upper(), result=out, run_id=None)
        return out
    except Exception as e:  # noqa: BLE001
        _common._action(request, "action_error", level="error", action="actual_audit_run",
                        symbol=symbol.upper(), error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))


def _is_live_loop_audit(r: dict) -> bool:
    """Return True if an LLM counterfactual audit originated from an automated live_loop."""
    tr = r.get("transport")
    tk = str(tr.get("kind") or "") if isinstance(tr, dict) else ""
    return tk.startswith("live_loop") or str(r.get("release") or "") == "llm_live_loop"


@router.get("/performance")
def dashboard_performance(
    symbol: Optional[str] = None,
    basis: str = Query("actual", pattern="^(actual|llm|all)$"),
    mode: str = Query("", pattern="^(|live|paper)$"),
    days: Optional[int] = Query(None, ge=1, le=3650),
    include_single: bool = Query(False),
) -> dict:
    syms = _common._symbols()
    all_rows: list[dict[str, Any]] = []
    if basis in ("llm", "all"):
        llm_views = [_common._audit_outcome_view(a) for a in load_llm_audits(syms, include_unfilled=True)]
        if basis == "llm" and not include_single:
            llm_views = [r for r in llm_views if _is_live_loop_audit(r)]
        all_rows.extend(llm_views)
    if basis in ("actual", "all"):
        actuals = load_actual_audits(
            syms,
            include_live=(mode != "paper"),
            include_paper=(mode != "live"),
            include_unfilled=True,
            on_paper_error=_common._log_paper_audit_error,
        )
        all_rows.extend(_common._audit_outcome_view(a) for a in actuals)
    if symbol:
        all_rows = [r for r in all_rows if r["symbol"] == symbol.upper()]
    if mode:
        all_rows = [r for r in all_rows if str(r.get("mode") or "") == mode]
    if days is not None:
        cutoff_ms = int(time.time() * 1000) - int(days) * 86_400_000
        all_rows = [r for r in all_rows if int(r.get("exit_ts") or r.get("ts") or 0) >= cutoff_ms]
    # Keep unfilled expired limits out of PnL / win-rate denominators; track fill rate separately
    rows, unfilled_rows = split_filled_and_unfilled(all_rows)
    no_fill_n = len(unfilled_rows)
    filled_limits = sum(1 for r in rows if r.get("order_type") == "limit")
    unfilled_limits = sum(1 for r in unfilled_rows if r.get("order_type") == "limit")
    limit_fill_rate = (
        round(filled_limits / (filled_limits + unfilled_limits), 4)
        if (filled_limits + unfilled_limits)
        else None
    )
    rows.sort(key=lambda r: int(r.get("exit_ts") or r.get("ts") or 0))
    rs = [float(r.get("pnl_r") or 0.0) for r in rows]
    n = len(rows)
    wins = [x for x in rs if x > 0]
    losses = [x for x in rs if x <= 0]
    cum = 0.0
    peak = 0.0
    mdd = 0.0
    eq: list[dict[str, Any]] = []
    cum_usdt = 0.0
    usdt_available = bool(rows) and all(r.get("net_usdt") is not None for r in rows)
    risk_available = bool(rows) and all(r.get("risk_usdt") is not None for r in rows)
    for i, r in enumerate(rows):
        x = rs[i]
        cum += x
        if usdt_available:
            cum_usdt += float(r.get("net_usdt") or 0.0)
        peak = max(peak, cum)
        mdd = min(mdd, cum - peak)
        eq.append({
            "i": len(eq), "r": round(cum, 4), "usdt": round(cum_usdt, 4) if usdt_available else None,
            "dd_r": round(cum - peak, 4),
            "exit_ts": int(r.get("exit_ts") or r.get("ts") or 0),
            "symbol": r.get("symbol"), "release": r.get("release"), "side": r.get("side"),
            "order_type": r.get("order_type"), "partial_done": bool(r.get("partial_done")),
            "exit_reason": r.get("exit_reason"), "pnl_r": r.get("pnl_r"), "net_usdt": r.get("net_usdt"),
            "fee_total": r.get("fee_total"),
            "decision_ref": r.get("decision_ref"), "execution_ref": r.get("execution_ref"),
            "mode": r.get("mode"), "actual": bool(r.get("actual")), "basis": r.get("basis"),
        })
    pos = sum(wins)
    neg = sum(losses)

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
                    "wins": sum(1 for x in v_rs if x > 0),
                    "net_usdt": round(sum(float(x.get("net_usdt") or 0.0) for x in v), 4) if v_usdt_ok else None,
                    "fee_total": round(sum(float(x.get("fee_total") or 0.0) for x in v), 4),
                    "pf": round(v_pos / abs(v_neg), 4) if v_neg < 0 else None,
                    "tp_n": sum(1 for x in v if x.get("exit_reason") == "tp"),
                    "be_n": sum(1 for x in v if x.get("exit_reason") == "be"),
                    "sl_n": sum(1 for x in v if x.get("exit_reason") == "sl"),
                    "manual_n": sum(1 for x in v if x.get("exit_reason") == "manual"),
                    "partial_n": sum(1 for x in v if x.get("partial_done")),
                })
            res[k] = item
        return res

    # Uncapped per-mode per-symbol summary (so /overview never truncates at 200 trades or mixes paper/live)
    by_mode_symbol: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for r in rows:
        m_key = str(r.get("mode") or "unknown").strip().lower() or "unknown"
        s_key = str(r.get("symbol") or "unknown")
        bucket = by_mode_symbol.setdefault(m_key, {}).setdefault(
            s_key,
            {"n": 0, "wins": 0, "net_r": 0.0, "net_usdt": 0.0, "fee_total": 0.0, "_usdt_ok": True},
        )
        pr = float(r.get("pnl_r") or 0.0)
        bucket["n"] += 1
        if pr > 0:
            bucket["wins"] += 1
        bucket["net_r"] += pr
        if r.get("net_usdt") is None:
            bucket["_usdt_ok"] = False
        else:
            bucket["net_usdt"] += float(r.get("net_usdt") or 0.0)
        bucket["fee_total"] += float(r.get("fee_total") or 0.0)
    for m_map in by_mode_symbol.values():
        for b in m_map.values():
            usdt_ok = bool(b.pop("_usdt_ok"))
            b["net_r"] = round(float(b["net_r"]), 4)
            b["net_usdt"] = round(float(b["net_usdt"]), 4) if usdt_ok else None
            b["fee_total"] = round(float(b["fee_total"]), 4)
            b["win_rate"] = round(int(b["wins"]) / int(b["n"]), 4) if b["n"] else None

    partial_n = sum(1 for r in rows if r.get("partial_done"))
    llm_label = (
        "llm_counterfactual (Live + Single Run · One-Shot)"
        if include_single
        else "llm_counterfactual (Live Loop · One-Shot)"
    )
    label = {
        "actual": "executed_order (actual " + (mode if mode else "paper/live") + ")",
        "llm": llm_label,
        "all": "actual + counterfactual",
    }[basis]
    return {
        "n": n, "net_r": round(sum(rs), 4), "avg_r": round(sum(rs) / n, 4) if n else None,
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
        "no_fill_n": no_fill_n,
        "limit_fill_rate": limit_fill_rate,
        "partial_n": partial_n,
        "one_shot_rate": round(partial_n / n, 4) if n else None,
        "days": days,
        "include_single": include_single,
        "basis": basis, "mode": mode or "all", "basis_label": label, "actual": basis == "actual",
        "execution_ref": None if basis == "llm" else "per-row",
        "equity": eq, "by_symbol": _grp("symbol", rich=True),
        "by_mode_symbol": by_mode_symbol,
        "by_order_type": _grp("order_type"), "by_release": _grp("release"),
        "by_side": _grp("side"), "by_outcome": _grp("exit_reason"),
        "trades": list(reversed(rows[-200:])),
        "symbols": _common._symbols(),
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
    hb_cfg = load_heartbeat_config()
    fee_rate = taker_fee_rate()
    try:
        lg = load_light_gate_config()
    except Exception:  # noqa: BLE001
        lg = DEFAULT_LIGHT_GATE
    try:
        hg = load_hard_guard_config()
    except Exception:  # noqa: BLE001
        hg = DEFAULT_HARD_GUARD
    from src.pipeline.llm_strategy.input import normalize_payload_profile
    fb_raw = llm_cfg.get("fallback")
    fb_cfg = fb_raw if isinstance(fb_raw, dict) else {}
    runtime = {
        "llm": {
            "provider": llm_cfg.get("provider"),
            "model": llm_cfg.get("model"),
            "prompt_id": llm_cfg.get("prompt_id"),
            "prompt_path": llm_cfg.get("prompt_path"),
            "decision_posture": llm_cfg.get("decision_posture"),
            "payload_profile": normalize_payload_profile(llm_cfg.get("payload_profile")),
            "temperature": llm_cfg.get("temperature"),
            "thinking": llm_cfg.get("thinking"),
            "reasoning_effort": llm_cfg.get("reasoning_effort"),
            "max_output_tokens": llm_cfg.get("max_output_tokens"),
            "timeout_seconds": llm_cfg.get("timeout_seconds"),
            "channel": llm_cfg.get("channel"),
            "fallback": {
                "enabled": bool(fb_cfg.get("enabled")),
                "provider": fb_cfg.get("provider"),
                "model": fb_cfg.get("model"),
                "reasoning_effort": fb_cfg.get("reasoning_effort"),
                "api_key_configured": _provider_key_configured(fb_cfg.get("provider")),
            },
            "api_key_configured": _provider_key_configured(llm_cfg.get("provider")),
        },
        "overrides": _profile_override_paths(str(prof.get("id") or "")),
        "light_gate": {
            **lg.to_dict(),
            "order_cooldown_hours": round(lg.order_cooldown_ms(macro_ms) / 3_600_000.0, 2),
            "hold_cooldown_hours": round(lg.hold_cooldown_ms(macro_ms) / 3_600_000.0, 2),
        },
        "exit_policy": {
            "taker_fee_rate": fee_rate,
            "round_trip_fee_pct": round(fee_rate * 200.0, 4),
            "one_shot": asdict(os_cfg) if os_cfg is not None else {"enabled": False},
            "heartbeat": asdict(hb_cfg),
        },
        "hard_guard": {
            **hg.to_dict(),
            "max_limit_valid_hours": hg.max_limit_valid_hours(macro_ms),
        },
        "cross_assets": list(((cfg.get("data") or {}).get("cross_assets") or [])),
    }
    inst_reg = load_instruments()
    instruments: Dict[str, dict] = {}
    for s in _common._symbols():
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
    out: dict[str, Any] = {
        "symbols": {},
        "profile": {
            "id": prof.get("id"), "micro": micro_iv, "macro": macro_iv,
            "decision_interval_minutes": int(macro_ms // 60_000),
            "micro_interval_minutes": prof.get("decision_interval_minutes"),
            "audit_timeout_macro_bars": prof.get("audit_timeout_macro_bars"),
        },
        "runtime": runtime,
        "instruments": instruments,
        "bindings": _common._bindings(), "live_wired": live_available(),
        "live_available": live_available(), "live_armed": live_available(),
        "live_enabled": live_available(),
        "paper_only": False, "actual_basis": "executed_order (paper/live)",
    }
    from src.audit.store import load_paper_actual_audits
    from src.pipeline.execution_outcome_audit import actual_unfilled_payloads

    paper_root = paper_live_root(cfg)
    for s in _common._symbols():
        obs = sorted(glob.glob(str(root / s / "observation" / "*.json")))
        live_disk = dedup_actual_audits(artifacts.list_artifacts("execution_outcome_audit", s, cfg))
        try:
            live_unfilled = actual_unfilled_payloads(s, cfg=cfg)
        except Exception:  # noqa: BLE001
            live_unfilled = []
        paper_sym = load_paper_actual_audits(
            [s], cfg, include_unfilled=True, with_bars=False, on_error=_common._log_paper_audit_error
        )
        actual_all_sym = dedup_actual_audits(live_disk + live_unfilled + paper_sym)
        actual_filled_sym, actual_unfilled_sym = split_filled_and_unfilled(actual_all_sym)
        dec_counts = {
            "llm_outcome_audit": len(load_llm_audits([s], cfg, include_unfilled=True)),
            "execution_outcome_audit": len(live_disk),
            "actual_audits_total": len(actual_all_sym),
            "actual_filled": len(actual_filled_sym),
            "actual_unfilled": len(actual_unfilled_sym),
            "actual_paper": sum(1 for a in actual_all_sym if str((a.get("outcome") or {}).get("mode") or "").lower() == "paper"),
        }
        dec_counts["llm_strategy_run"] = len(glob.glob(str(root / s / "llm_strategy_run" / "*.json")))
        led = ExecutionLedger(s, root=root)
        paper_led = ExecutionLedger(s, root=paper_root)
        obs_first = Path(obs[0]).name[:15] if obs else None
        obs_last = Path(obs[-1]).name[:15] if obs else None
        out["symbols"][s] = {
            "observations": len(obs),
            "first": obs_first,
            "last": obs_last,
            "first_ms": _parse_file_ts_ms(obs_first),
            "last_ms": _parse_file_ts_ms(obs_last),
            "raw_last_micro": _last_kline_ts(s, micro_iv, cfg),
            "raw_last_macro": _last_kline_ts(s, macro_iv, cfg),
            "forecast": _forecast_freshness(s, root, cfg),
            "decisions": dec_counts,
            "ledger": {
                "submitted": sum(1 for e in led.events() if e.get("type") == "submitted"),
                "closed": len(led.closed_trades()), "unfilled": len(led.unfilled_orders()), "open": bool(led.open_state()),
                "paper_closed": len(paper_led.closed_trades()),
                "paper_unfilled": len(paper_led.unfilled_orders()),
                "paper_open": bool(paper_led.open_state()),
            },
        }
    return out
