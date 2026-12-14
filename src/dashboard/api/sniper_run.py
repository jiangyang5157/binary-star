"""API endpoints for starting/stopping the Sniper daemon."""

import json
import os
import subprocess
import signal
import sys
import logging
from datetime import datetime, timezone
from pathlib import Path

import yaml

from fastapi import APIRouter, Query, HTTPException, Depends
from pydantic import BaseModel

from src.utils.progress_utils import enrich_progress, elapsed_since_iso

from src.dashboard.api._utils import _resolve_data_root, _is_pid_alive

router = APIRouter(prefix="/api/sniper")



PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
STATUS_FILENAME = ".sniper_state.json"
PULSE_FILENAME = ".sniper_pulse.json"
HISTORY_FILENAME = ".sniper_pulse_history.json"

# Load net_qty_tolerance once at module level (tiny config read, no perf concern)
_NET_QTY_TOLERANCE = 0.0001  # fallback if config missing
try:
    _cfg_path = PROJECT_ROOT / "config" / "global_config.yaml"
    if _cfg_path.exists():
        with open(_cfg_path) as _f:
            _NET_QTY_TOLERANCE = yaml.safe_load(_f).get("trade_management", {}).get("net_qty_tolerance", 0.0001)
except Exception:
    pass

log = logging.getLogger("SniperRunAPI")


# ── Models ──────────────────────────────────────────────────────────────

class SniperStartRequest(BaseModel):
    symbol_prefix: str
    trade: bool = False
    balance: float | None = None
    risk_per_trade: float | None = None
    llm: bool = False  # enable AI session dispatch (--trade implies --llm)
    strategies: str = "vp_structure,value_fade"  # 策略多选（CSV）


# ── Helpers ─────────────────────────────────────────────────────────────


def _read_sniper_status(data_root: str) -> dict | None:
    path = Path(data_root) / STATUS_FILENAME
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _write_sniper_status(data_root: str, updates: dict) -> None:
    """Read-modify-write .sniper_state.json — preserves fields not in updates."""
    path = Path(data_root) / STATUS_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    current = {}
    if path.exists():
        try:
            current = json.loads(path.read_text())
        except Exception:
            pass
    current.update(updates)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(current, default=str, indent=2))
    tmp.replace(path)


@router.post("/start")
def sniper_start(req: SniperStartRequest, data_root: str = Query("")):
    """启动新架构 LiveRunner（单 symbol、策略可多选）。"""
    from src.execution.live_runner import LiveRunner, get_runner, set_runner
    from src.pipeline.data import load_system_config
    from src.pipeline.symbol_config import all_symbols
    from src.utils.symbol_utils import resolve_symbols

    try:
        symbols = resolve_symbols((req.symbol_prefix or "").strip())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    supported = all_symbols()
    unknown = [sym for sym in symbols if sym not in supported]
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown symbol(s): {', '.join(unknown)}. Supported: {', '.join(supported)}",
        )
    if len(symbols) != 1:
        raise HTTPException(status_code=400, detail="新执行循环一次只跑一个 symbol")

    runner = get_runner()
    if runner is not None and runner.running:
        raise HTTPException(status_code=409,
                            detail=f"Live loop already running: {runner.symbol}")

    cap = req.balance if req.balance and req.balance > 0 else 100.0
    risk_usdt = cap * req.risk_per_trade if req.risk_per_trade else 1.0
    names = [n.strip() for n in (req.strategies or "").split(",") if n.strip()]
    if not names:
        raise HTTPException(status_code=400, detail="至少选择一个策略")

    runner = LiveRunner(
        symbols[0], names, load_system_config(),
        dry_run=not req.trade, cap_usdt=cap, risk_usdt=risk_usdt,
    )
    set_runner(runner)
    log.info("Live loop started | symbol=%s | strategies=%s | dry_run=%s | cap=%.2f | risk=%.2f",
             symbols[0], names, not req.trade, cap, risk_usdt)
    return runner.start()


@router.post("/stop")
def sniper_stop(data_root: str = Query("")):
    """停止新架构 LiveRunner（不自动平仓）。"""
    from src.execution.live_runner import get_runner

    runner = get_runner()
    if runner is None or not runner.running:
        raise HTTPException(status_code=404, detail="No live loop is running")
    log.info("Live loop stopping | symbol=%s", runner.symbol)
    return runner.stop()


@router.get("/status")
def sniper_status(data_root: str = Query("")):
    """Return current sniper daemon status."""
    data_root = _resolve_data_root(data_root)

    status = _read_sniper_status(data_root)
    if not status or not status.get("running"):
        return {"running": False}

    pid = status.get("pid")
    if pid and not _is_pid_alive(pid):
        log.warning("Clearing stale sniper lock for dead PID %s", pid)
        _write_sniper_status(data_root, {"running": False})
        return {"running": False}

    started_str = status.get("started_at", "")
    elapsed = elapsed_since_iso(started_str)

    symbols = status.get("symbols", [])

    # Pulse timer: from state file's last_pulse_at (always fresh, zero-API)
    pulse_seconds = _read_pulse_seconds(data_root, fallback_elapsed=round(elapsed))

    # Combined pulse file: position + signal diagnostics (single read)
    pulse_signals = _read_pulse(data_root)
    pulse_history = _read_pulse_history(data_root)

    # Active session (AI session triggered by sniper signal)
    active_session = status.get("active_session")
    if active_session and active_session.get("progress"):
        trig_iso = active_session.get("triggered_at_iso", "")
        if trig_iso:
            active_session["progress"]["elapsed_seconds"] = elapsed_since_iso(trig_iso)
        enrich_progress(active_session["progress"])

    return {
        "running": True,
        "symbols": symbols,
        "trade_enabled": status.get("trade_enabled", False),
        "balance": status.get("balance"),
        "risk_per_trade": status.get("risk_per_trade"),
        "started_at": started_str,
        "elapsed_seconds": round(elapsed),
        "pulse_seconds": pulse_seconds,
        "net_qty_tolerance": _NET_QTY_TOLERANCE,
        "active_session": active_session,
        "pulse_signals": pulse_signals,
        "pulse_history": pulse_history or [],
    }


def _read_pulse_seconds(data_root: str, fallback_elapsed: int = 0) -> int:
    """Seconds since the last daemon pulse, from the state file's last_pulse_at."""
    path = Path(data_root) / STATUS_FILENAME
    if path.exists():
        try:
            data = json.loads(path.read_text())
            last_str = data.get("last_pulse_at", "")
            if last_str:
                return elapsed_since_iso(last_str)
        except Exception:
            pass
    return fallback_elapsed


def _read_pulse(data_root: str) -> dict | None:
    """Read .sniper_pulse.json, return merged per-symbol dict.

    Each symbol entry carries position fields (net_qty, active_orders,
    entry_price, tp_price, sl_price, current_price) and signal fields
    (confluence_score, threshold, direction, all_signals, etc.).

    Returns None if the file is missing or unreadable.
    """
    path = Path(data_root) / PULSE_FILENAME
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return None

    result = {
        "pulse_at": data.get("pulse_at", ""),
        "symbols": {},
    }

    try:
        for sym, entry in data.get("symbols", {}).items():
            if not isinstance(entry, dict):
                continue
            result["symbols"][sym] = {
                # Position fields
                "net_qty": entry.get("net_qty", 0.0),
                "active_orders": entry.get("active_orders", 0),
                "entry_price": entry.get("entry_price"),
                "tp_price": entry.get("tp_price"),
                "sl_price": entry.get("sl_price"),
                "current_price": entry.get("current_price"),
                # Signal fields
                "triggered": entry.get("triggered", False),
                "confluence_score": entry.get("confluence_score", 0.0),
                "threshold": entry.get("threshold") or 0.0,
                "direction": entry.get("direction", "NEUTRAL"),
                "all_signals": entry.get("signals", []),
                # Independent information sources behind the dominant direction.
                # Forwarded explicitly so the panel does not have to re-derive
                # it from all_signals — that fallback had the union-of-both-
                # directions bug the backend no longer has.
                "sources": entry.get("sources", []),
                "cooldown_active": entry.get("cooldown_active", False),
                "cooldown_remaining_seconds": entry.get("cooldown_remaining_seconds", 0),
            }
    except Exception as e:
        log.warning("pulse entry iteration failed | error=%s", e)

    return result


def _read_pulse_history(data_root: str) -> list | None:
    """Read .sniper_pulse_history.json, return the array or None if missing."""
    path = Path(data_root) / HISTORY_FILENAME
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return None
