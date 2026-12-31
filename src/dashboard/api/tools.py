"""Public, stateless dashboard utility endpoints (calculators).

These do NOT place orders and require no authentication. The sizing math mirrors
the live executor (``effective_entry_delta``: SL distance + round-trip fees),
so the quantity shown is the quantity the bot would actually size.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import math
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/tools", tags=["Tools"])
_FORECAST_REFRESH_LOCK = asyncio.Lock()
_LLM_STRATEGY_LOCK = asyncio.Lock()

# Pure-math display precision when no exchange symbol is supplied.
_DISPLAY_PRECISION = 6


class QtyRequest(BaseModel):
    entry: float
    sl: float
    direction: str = "LONG"  # LONG | SHORT (also accepts BULLISH | BEARISH)
    tp: float | None = None
    # Primary input: absolute amount you are willing to lose (USDT).
    risk_usdt: float | None = None
    # Optional alternative: equity + risk fraction (decimal). Used only when
    # risk_usdt is not supplied.
    equity: float | None = None
    risk_pct: float | None = None
    # Optional exchange symbol; only affects qty rounding / min-order floor.
    symbol: str | None = None


class LLMSubmitLiveRequest(BaseModel):
    symbol: str
    run_id: str
    confirm: bool = False


class LLMChatImportRequest(BaseModel):
    symbol: str
    request_id: str
    raw_text: str
    provider_label: str = ""
    model_label: str = ""
    chat_url: str = ""


def _normalize_direction(raw: str) -> str:
    d = (raw or "").strip().upper()
    if d in ("LONG", "BULLISH", "BUY"):
        return "LONG"
    if d in ("SHORT", "BEARISH", "SELL"):
        return "SHORT"
    raise HTTPException(status_code=422, detail="direction must be LONG or SHORT")


def _resolve_symbol_params(raw: str | None) -> tuple[str | None, int, float, bool]:
    """Return (full_symbol, precision_qty, min_order_qty, is_configured)."""
    if not raw or not raw.strip():
        return None, _DISPLAY_PRECISION, 0.0, False

    from src.pipeline.symbol_config import load_instruments, load_symbol_config, symbol_config_path
    from src.utils.symbol_utils import resolve_symbol

    try:
        full = resolve_symbol(raw)
    except ValueError:
        return raw.strip().upper(), _DISPLAY_PRECISION, 0.0, False

    configured = symbol_config_path(full).exists() or full in load_instruments()
    if not configured:
        return full, _DISPLAY_PRECISION, 0.0, False
    params = load_symbol_config(full)
    return full, int(params["precision_qty"]), float(params.get("min_order_qty", 0.0)), True


@router.post("/qty")
def calculate_qty(req: QtyRequest) -> dict[str, Any]:
    """Risk-based position size (entry, stop, optional target, risk amount)."""
    import yaml
    from src.utils.math_utils import effective_entry_delta
    from src.utils.path_utils import resolve_project_root

    direction = _normalize_direction(req.direction)

    if not (math.isfinite(req.entry) and math.isfinite(req.sl)) or req.entry <= 0 or req.sl <= 0:
        raise HTTPException(status_code=422, detail="entry and sl must be finite numbers > 0")
    if abs(req.entry - req.sl) < 1e-12:
        raise HTTPException(status_code=422, detail="entry equals sl — stop distance is zero")
    if req.tp is not None and (not math.isfinite(req.tp) or req.tp <= 0):
        raise HTTPException(status_code=422, detail="tp must be a finite number > 0")

    # Direction consistency: the stop must be on the losing side, the target on
    # the winning side.
    if direction == "LONG" and req.sl >= req.entry:
        raise HTTPException(status_code=422, detail="long: stop loss must be below entry")
    if direction == "SHORT" and req.sl <= req.entry:
        raise HTTPException(status_code=422, detail="short: stop loss must be above entry")
    if req.tp is not None:
        if direction == "LONG" and req.tp <= req.entry:
            raise HTTPException(status_code=422, detail="long: target must be above entry")
        if direction == "SHORT" and req.tp >= req.entry:
            raise HTTPException(status_code=422, detail="short: target must be below entry")

    exec_path = Path(resolve_project_root()) / "config" / "execution.yaml"
    exec_cfg = yaml.safe_load(exec_path.read_text(encoding="utf-8")) if exec_path.exists() else {}
    trade_mgmt = {"taker_fee_rate": (exec_cfg or {}).get("taker_fee_rate", 0.001),
                  "risk_per_trade": 0.01}
    taker_fee_rate = float(trade_mgmt.get("taker_fee_rate", 0.001) or 0.0)

    if req.risk_usdt is not None:
        if not math.isfinite(req.risk_usdt) or req.risk_usdt <= 0:
            raise HTTPException(status_code=422, detail="risk_usdt must be finite and > 0")
        max_loss = float(req.risk_usdt)
        equity_used = None
        risk_pct_used = None
    else:
        equity = float(req.equity) if req.equity is not None else 1000.0
        risk_pct = (
            float(req.risk_pct) if req.risk_pct is not None
            else float(trade_mgmt.get("risk_per_trade", 0.005))
        )
        if not math.isfinite(equity) or equity <= 0:
            raise HTTPException(status_code=422, detail="equity must be finite and > 0")
        if not math.isfinite(risk_pct) or risk_pct <= 0 or risk_pct > 1:
            raise HTTPException(status_code=422, detail="risk_pct must be finite and in (0, 1] (decimal)")
        max_loss = equity * risk_pct
        equity_used, risk_pct_used = equity, risk_pct

    symbol, precision, min_qty, configured = _resolve_symbol_params(req.symbol)

    sl_delta = abs(req.entry - req.sl)
    eff_delta = effective_entry_delta(req.entry, req.sl, taker_fee_rate)
    raw_qty = max_loss / eff_delta
    qty = max(round(raw_qty, precision), min_qty)
    notional = qty * req.entry

    reward = abs(req.tp - req.entry) if req.tp is not None else None
    rr = (reward / sl_delta) if (reward is not None and sl_delta > 0) else None
    # Net USDT profit if TP is hit: price move minus round-trip fees on both legs.
    profit = None
    if req.tp is not None and reward is not None:
        profit = qty * reward - qty * taker_fee_rate * (req.entry + req.tp)

    notes: list[str] = []
    if min_qty and qty == min_qty > raw_qty:
        notes.append(
            f"min order qty ({min_qty}) exceeds risk sizing — actual loss would be "
            f"${min_qty * eff_delta:,.4f}"
        )

    return {
        "direction": direction,
        "qty": qty,
        "raw_qty": raw_qty,
        "notional": notional,
        "max_loss": max_loss,
        "entry": req.entry,
        "sl": req.sl,
        "tp": req.tp,
        "sl_delta": sl_delta,
        "sl_delta_pct": (sl_delta / req.entry * 100.0) if req.entry else 0.0,
        "taker_fee_rate": taker_fee_rate,
        "fee_per_unit": eff_delta - sl_delta,
        "effective_delta": eff_delta,
        "rr": rr,
        "profit": profit,
        "symbol": symbol,
        "symbol_configured": configured,
        "precision_qty": precision,
        "min_order_qty": min_qty,
        "equity": equity_used,
        "risk_pct": risk_pct_used,
        "leverage": (notional / equity_used) if equity_used else None,
        "notes": notes,
    }


@router.get("/forecast")
def forecast_view(symbol: str = "XAUTUSDT") -> dict[str, Any]:
    """Latest stored TimesFM forecast view (read-only; never order/decision side effects)."""
    from src.pipeline.forecast.view import build_forecast_tool_view, supported_symbols
    from src.utils.symbol_utils import resolve_symbol

    try:
        sym = resolve_symbol(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if sym not in supported_symbols():
        raise HTTPException(
            status_code=404,
            detail=f"no TimesFM forecast view for {sym}; available: {', '.join(supported_symbols())}",
        )
    try:
        return build_forecast_tool_view(sym)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/forecast/chart")
def forecast_chart(symbol: str = "XAUTUSDT", bars: int = 168) -> dict[str, Any]:
    """Runtime-only chart snapshot: 1h bars + context + current forecast."""
    from src.pipeline.forecast.chart import build_forecast_chart_snapshot, MAX_BARS, MIN_BARS
    from src.pipeline.forecast.view import supported_symbols
    from src.utils.symbol_utils import resolve_symbol

    try:
        sym = resolve_symbol(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if sym not in supported_symbols():
        raise HTTPException(status_code=404, detail=f"no TimesFM forecast view for {sym}")
    if not (MIN_BARS <= bars <= MAX_BARS):
        raise HTTPException(status_code=422, detail=f"bars must be between {MIN_BARS} and {MAX_BARS}")
    try:
        return build_forecast_chart_snapshot(sym, bar_count=bars)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


_REAL_TOOLS_SUBPROCESS_RUN = subprocess.run


def _tools_warm_refresh_enabled() -> bool:
    return (
        subprocess.run is _REAL_TOOLS_SUBPROCESS_RUN
        and os.environ.get("BINARYSTAR_TIMESFM_WARM_WORKER", "1") != "0"
    )


@router.post("/forecast/refresh")
async def refresh_forecast_view(symbol: str = "XAUTUSDT", fetch: bool = True) -> dict[str, Any]:
    """Trigger the latest-forecast path, with optional Step1 data refresh.

    The dashboard's interpreter normally has no TimesFM/mlx, so this launches the
    documented forecast environment as one short-lived subprocess. With
    ``fetch=True`` (default) it first pulls missing history/derived via Step1 and
    rebuilds the latest Observation for context, then writes the canonical
    immutable snapshot/forecast. It never places orders or changes strategy.
    """
    from src.pipeline.data import load_system_config
    from src.pipeline.forecast import ondemand as _ondemand
    from src.pipeline.forecast.view import build_forecast_tool_view, supported_symbols
    from src.utils.path_utils import resolve_project_root
    from src.utils.symbol_utils import resolve_symbol

    try:
        sym = resolve_symbol(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if sym not in supported_symbols():
        raise HTTPException(status_code=404, detail=f"no TimesFM forecast view for {sym}")

    def _is_current(view: dict[str, Any]) -> bool:
        return bool(view.get("freshness", {}).get("is_latest"))

    def _data_is_wallclock_current(view: dict[str, Any]) -> bool:
        """True only when the latest stored 1h bar is the last fully closed wall-clock hour."""
        f = view.get("freshness") or {}
        bar_ts = f.get("latest_1h_bar_ts_ms")
        if bar_ts is None or not _is_current(view):
            return False
        now_ms = int(time.time() * 1000)
        expected = (now_ms // 3_600_000) * 3_600_000 - 3_600_000
        return int(bar_ts) == expected

    current = build_forecast_tool_view(sym)
    need_fetch = bool(fetch and not _data_is_wallclock_current(current))
    if _is_current(current) and not need_fetch:
        return {"status": "already_latest", "view": current}
    python = _ondemand.forecast_python()
    if not python:
        raise HTTPException(
            status_code=503,
            detail=(
                "TimesFM runtime not configured. Create .venv-forecast "
                "(see README) or set FORECAST_PYTHON."
            ),
        )

    def _acquire_forecast_lock():
        lf = getattr(_ondemand, "forecast_lock", None)
        if lf is None:
            return contextlib.nullcontext()
        if callable(lf):
            return lf()
        if hasattr(lf, "__enter__") and hasattr(lf, "__exit__"):
            return lf
        return contextlib.nullcontext()

    def _run_locked() -> tuple[str, Any, bytes, bytes, int]:
        with _acquire_forecast_lock():
            cur = build_forecast_tool_view(sym)
            nf = bool(fetch and not _data_is_wallclock_current(cur))
            if _is_current(cur) and not nf:
                return ("already_latest", cur, b"", b"", 0)
            if _tools_warm_refresh_enabled():
                try:
                    from src.pipeline.forecast.warm_worker import WarmWorkerError, refresh_via_warm_worker

                    res = refresh_via_warm_worker(
                        sym,
                        load_system_config(),
                        python_bin=python,
                        fetch=nf,
                        timeout_seconds=600,
                    )
                    return ("ran", None, json.dumps(res, ensure_ascii=False).encode("utf-8"), b"", 0)
                except WarmWorkerError:
                    pass
                except RuntimeError as exc:
                    return ("ran", None, b"", str(exc).encode("utf-8"), 1)
            cmd = [python, "-m", "src.stages.forecast", "refresh", "--symbol", sym]
            if nf:
                cmd.append("--fetch")
            sub_env = os.environ.copy()
            sub_env["BINARYSTAR_FORECAST_LOCK_HELD"] = "1"
            proc = subprocess.run(
                cmd,
                cwd=str(resolve_project_root()),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=sub_env,
                timeout=600,
                check=False,
            )
            return ("ran", None, proc.stdout or b"", proc.stderr or b"", proc.returncode)

    async with _FORECAST_REFRESH_LOCK:
        try:
            kind, cur_view, stdout, stderr, returncode = await asyncio.to_thread(_run_locked)
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(status_code=504, detail="TimesFM forecast refresh timed out") from exc
        if kind == "already_latest":
            return {"status": "already_latest", "view": cur_view}
        if returncode != 0:
            detail = (stderr.decode("utf-8", "replace") + "\n" + stdout.decode("utf-8", "replace")).strip()[-1200:]
            raise HTTPException(status_code=502, detail=f"TimesFM refresh failed: {detail}")
    refreshed = build_forecast_tool_view(sym)
    run_info = None
    for line in reversed(stdout.decode("utf-8", "replace").splitlines()):
        if line.strip():
            try:
                run_info = json.loads(line)
            except json.JSONDecodeError:
                pass
            break
    return {"status": "refreshed", "run": run_info, "view": refreshed}


@router.post("/llm-strategy/single-run")
async def llm_strategy_single_run(symbol: str = "XAUTUSDT", fetch: bool = True,
                                  risk_pct: float = 1.0,
                                  cap_usdt: float | None = None) -> dict[str, Any]:
    """Prepare fresh Step1/2/2F data and run one read-only LLM decision.

    The existing forecast refresh path is deliberately reused for data
    preparation. This route writes only an LLMStrategyRun research record; it
    never creates StrategyDecision / PortfolioDecision / OrderIntent.
    """
    from src.pipeline.llm_strategy.runner import run_single_llm_strategy
    from src.pipeline.llm_strategy.input import make_account_context
    from src.pipeline.forecast.view import supported_symbols
    from src.utils.symbol_utils import resolve_symbol

    try:
        sym = resolve_symbol(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if sym not in supported_symbols():
        raise HTTPException(status_code=404, detail=f"no LLM strategy run for {sym}")
    if cap_usdt is None:
        raise HTTPException(status_code=422, detail="cap_usdt is required")
    if risk_pct is None:
        raise HTTPException(status_code=422, detail="risk_pct is required")
    try:
        make_account_context(risk_pct, cap_usdt)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await refresh_forecast_view(symbol=sym, fetch=fetch)
    async with _LLM_STRATEGY_LOCK:
        try:
            return await asyncio.to_thread(run_single_llm_strategy, sym,
                                           risk_pct=risk_pct, cap_usdt=cap_usdt)
        except ValueError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - surface provider/storage error
            raise HTTPException(status_code=502, detail=f"LLM strategy run failed: {type(exc).__name__}: {str(exc)[:1000]}") from exc


@router.get("/llm-strategy/latest")
def llm_strategy_latest(symbol: str = "XAUTUSDT") -> dict[str, Any]:
    """Read the newest persisted manual research record (skips live_loop runs; never calls LLM)."""
    from src.pipeline.llm_strategy.runner import list_runs
    from src.pipeline.forecast.view import supported_symbols
    from src.utils.symbol_utils import resolve_symbol

    try:
        sym = resolve_symbol(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if sym not in supported_symbols():
        raise HTTPException(status_code=404, detail=f"no LLM strategy run for {sym}")
    manual_runs = [
        r for r in list_runs(sym)
        if not str((r.get("transport") or {}).get("kind") or "").startswith("live_loop")
    ]
    rec = manual_runs[-1] if manual_runs else None
    sub = None
    if rec and rec.get("run_id"):
        from src.pipeline.llm_strategy.live_submit import read_submission
        sub = read_submission(sym, str(rec["run_id"]))
        try:
            from src.pipeline.llm_strategy.otoco_submit import refresh_submission
            sub = refresh_submission(sym, str(rec["run_id"])) or sub
        except Exception:  # noqa: BLE001 - a stale status must not break the read endpoint
            pass
        try:
            from src.pipeline.llm_strategy.otoco_submit import ensure_otoco_monitor
            ensure_otoco_monitor()
        except Exception:  # noqa: BLE001
            pass
    from src.pipeline.llm_strategy.chat import configured_channel, latest_pending_chat_request
    return {"record": rec, "submission": sub, "channel": configured_channel(),
            "chat_request": latest_pending_chat_request(sym)}


@router.post("/llm-strategy/prepare-chat")
async def llm_strategy_prepare_chat(symbol: str = "XAUTUSDT", fetch: bool = True,
                                    risk_pct: float = 1.0,
                                    cap_usdt: float | None = None) -> dict[str, Any]:
    """Prepare the same frozen prompt/input for a manual chat; never calls an LLM API."""
    from src.pipeline.llm_strategy.chat import prepare_chat_request
    from src.pipeline.llm_strategy.input import make_account_context
    from src.pipeline.forecast.view import supported_symbols
    from src.utils.symbol_utils import resolve_symbol

    try:
        sym = resolve_symbol(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if sym not in supported_symbols():
        raise HTTPException(status_code=404, detail=f"no LLM strategy run for {sym}")
    if cap_usdt is None:
        raise HTTPException(status_code=422, detail="cap_usdt is required")
    if risk_pct is None:
        raise HTTPException(status_code=422, detail="risk_pct is required")
    try:
        make_account_context(risk_pct, cap_usdt)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await refresh_forecast_view(symbol=sym, fetch=fetch)
    async with _LLM_STRATEGY_LOCK:
        try:
            return await asyncio.to_thread(prepare_chat_request, sym,
                                           risk_pct=risk_pct, cap_usdt=cap_usdt)
        except ValueError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=f"chat prompt prepare failed: {type(exc).__name__}: {str(exc)[:1000]}") from exc


@router.post("/llm-strategy/import-chat")
async def llm_strategy_import_chat(req: LLMChatImportRequest) -> dict[str, Any]:
    """Import a pasted chat reply through the same validator/facts/sizing/record path."""
    from src.pipeline.llm_strategy.chat import import_chat_response
    from src.pipeline.forecast.view import supported_symbols
    from src.utils.symbol_utils import resolve_symbol

    try:
        sym = resolve_symbol(req.symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if sym not in supported_symbols():
        raise HTTPException(status_code=404, detail=f"no LLM strategy run for {sym}")
    try:
        async with _LLM_STRATEGY_LOCK:
            rec = await asyncio.to_thread(
                import_chat_response, sym, req.request_id, req.raw_text,
                provider_label=req.provider_label, model_label=req.model_label,
                chat_url=req.chat_url,
            )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"chat import failed: {type(exc).__name__}: {str(exc)[:1000]}") from exc
    return {"record": rec}


@router.post("/llm-strategy/discard-chat")
async def llm_strategy_discard_chat(symbol: str = "XAUTUSDT", request_id: str = "") -> dict[str, Any]:
    """Dismiss a pending manual chat prompt draft so stale requests stop prompting on /tools."""
    from src.pipeline.llm_strategy.chat import discard_chat_request
    from src.pipeline.forecast.view import supported_symbols
    from src.utils.symbol_utils import resolve_symbol

    try:
        sym = resolve_symbol(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if sym not in supported_symbols():
        raise HTTPException(status_code=404, detail=f"no LLM strategy run for {sym}")
    rid = str(request_id or "").strip()
    if not rid:
        raise HTTPException(status_code=422, detail="request_id is required")
    discarded = await asyncio.to_thread(discard_chat_request, sym, rid)
    return {"discarded": bool(discarded), "symbol": sym, "request_id": rid}


@router.post("/llm-strategy/submit-live")
async def llm_strategy_submit_live(req: LLMSubmitLiveRequest) -> dict[str, Any]:
    """Submit one user-confirmed LLM LIMIT as an independent OTOCO ticket.

    This is an explicit real-order action. The ticket is a working LIMIT plus
    its post-fill TP/SL OCO for exactly the ticket qty. It does not use the
    normal live strategy loop's one-position-per-symbol predicate.
    """
    from src.pipeline.llm_strategy.live_submit import LiveSubmitError
    from src.pipeline.llm_strategy.otoco_submit import ensure_otoco_monitor, submit_otoco_order
    from src.pipeline.llm_strategy.runner import read_run
    from src.pipeline.forecast.view import supported_symbols
    from src.utils.symbol_utils import resolve_symbol

    if not req.confirm:
        raise HTTPException(status_code=400, detail="explicit user confirmation is required")
    try:
        sym = resolve_symbol(req.symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if sym not in supported_symbols():
        raise HTTPException(status_code=404, detail=f"no LLM strategy run for {sym}")
    rec = read_run(sym, req.run_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="LLM strategy run not found")
    if str((rec.get("transport") or {}).get("kind") or "").startswith("live_loop"):
        raise HTTPException(status_code=409, detail="live_loop LLM run cannot be manually submitted via Tools OTOCO")
    try:
        sub = await asyncio.to_thread(submit_otoco_order, rec)
        ensure_otoco_monitor()
    except LiveSubmitError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"live submit failed: {type(exc).__name__}: {str(exc)[:1000]}") from exc
    return {"submission": sub}
