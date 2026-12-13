"""Dashboard v2 API — read-only views for the redesigned UI.

Mounted at ``/api/v2``; the legacy APIs stay untouched so the old pages keep
working while the new shell is previewed at ``/v2``.
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from src.dashboard.api._utils import _resolve_data_root

router = APIRouter(prefix="/api/v2", tags=["Dashboard v2"])

_REGIME_RE = re.compile(r"regime=([a-z_]+)")


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _parse_ts(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _age_seconds(value: Any) -> int | None:
    ts = _parse_ts(value)
    if ts is None:
        return None
    return max(0, int((datetime.now(timezone.utc) - ts).total_seconds()))


@router.get("/health")
def health(data_root: str = Query("")) -> dict[str, Any]:
    """Daemon / pulse health for the shell header and Overview tiles."""
    from src.utils.pipeline_utils import load_global_config, get_project_version

    root = _resolve_data_root(data_root)
    state = _read_json(Path(root) / ".sniper_state.json") or {}
    pulse = _read_json(Path(root) / ".sniper_pulse.json") or {}

    cfg = load_global_config()
    interval = (
        cfg.get("sniper", {}).get("heartbeat", {}).get("pulse_interval_minutes", 2.0)
    )

    started_at = state.get("started_at")
    uptime = None
    if state.get("running") and started_at:
        ts = _parse_ts(started_at)
        if ts is not None:
            uptime = max(0, int((datetime.now(timezone.utc) - ts).total_seconds()))

    return {
        "data_root": root,
        "version": get_project_version(),
        "daemon": {
            "running": bool(state.get("running")),
            "pid": state.get("pid"),
            "started_at": started_at,
            "uptime_seconds": uptime,
            "symbols": state.get("symbols") or [],
            "trade_enabled": state.get("trade_enabled"),
            "balance": state.get("balance"),
            "risk_per_trade": state.get("risk_per_trade"),
        },
        "pulse": {
            "at": pulse.get("pulse_at"),
            "age_seconds": _age_seconds(pulse.get("pulse_at")),
            "interval_minutes": float(interval),
        },
    }


@router.get("/gate")
def gate(data_root: str = Query("")) -> dict[str, Any]:
    """Per-symbol gate state — the data behind the Overview gate board."""
    root = _resolve_data_root(data_root)
    pulse = _read_json(Path(root) / ".sniper_pulse.json") or {}

    symbols: list[dict[str, Any]] = []
    for name, s in (pulse.get("symbols") or {}).items():
        reason = s.get("gate_reason") or ""
        regime_match = _REGIME_RE.search(reason)
        signals = [
            {
                "type": sig.get("type"),
                "source": sig.get("source"),
                "direction": sig.get("direction"),
                "strength": sig.get("strength"),
                "is_active": bool(sig.get("is_active")),
            }
            for sig in (s.get("signals") or [])
            if isinstance(sig, dict)
        ]
        symbols.append(
            {
                "symbol": name,
                "price": s.get("current_price"),
                "atr": s.get("atr"),
                "confluence_score": s.get("confluence_score"),
                "threshold": s.get("threshold"),
                "direction": s.get("direction"),
                "gate_result": s.get("gate_result"),
                "gate_reason": reason,
                "regime": regime_match.group(1) if regime_match else None,
                "sources": s.get("sources") or [],
                "signals": signals,
                "cooldown_active": bool(s.get("cooldown_active")),
                "cooldown_remaining_seconds": s.get("cooldown_remaining_seconds"),
                "position": {
                    "net_qty": s.get("net_qty"),
                    "active_orders": s.get("active_orders"),
                    "entry_price": s.get("entry_price"),
                    "tp_price": s.get("tp_price"),
                    "sl_price": s.get("sl_price"),
                },
            }
        )

    symbols.sort(key=lambda item: item["symbol"])
    return {"pulse_at": pulse.get("pulse_at"), "symbols": symbols}


def _session_summary(path: Path) -> dict[str, Any] | None:
    data = _read_json(path)
    if not data:
        return None
    observation = data.get("observation") or {}
    decision = data.get("final_decision") or {}
    tactic = decision.get("tactical_parameters") or {}
    opinion = str(decision.get("opinion") or "NEUTRAL").upper()
    entry = tactic.get("entry")
    if opinion in ("BULLISH", "BEARISH"):
        verdict = "TRADED" if entry is not None else "NO_ENTRY"
    elif opinion == "NEUTRAL":
        verdict = "NEUTRAL"
    else:
        verdict = "SKIPPED"
    return {
        "filename": path.name,
        "symbol": observation.get("symbol"),
        "observed_at": observation.get("observed_at"),
        "opinion": opinion,
        "confidence": decision.get("confidence_score"),
        "entry": entry,
        "take_profit": tactic.get("take_profit"),
        "stop_loss": tactic.get("stop_loss"),
        "verdict": verdict,
        "template": decision.get("template"),
    }


@router.get("/sessions")
def sessions(
    data_root: str = Query(""),
    limit: int = Query(10, ge=1, le=100),
) -> dict[str, Any]:
    """Most recent decisions (metadata only, newest first)."""
    root = _resolve_data_root(data_root)
    directory = Path(root) / "sessions"
    files = sorted(
        (p for p in directory.glob("*.json") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[:limit]

    items = [item for item in (_session_summary(p) for p in files) if item]
    return {"sessions": items, "total": len(items)}


@router.get("/pulse-history")
def pulse_history(
    data_root: str = Query(""),
    limit: int = Query(60, ge=1, le=200),
) -> dict[str, Any]:
    """Recent confluence scores per symbol (for sparklines)."""
    root = _resolve_data_root(data_root)
    history = _read_json(Path(root) / ".sniper_pulse_history.json") or []
    if not isinstance(history, list):
        history = []

    series: dict[str, list[dict[str, Any]]] = {}
    for entry in history[-limit:]:
        at = entry.get("at")
        for name, s in (entry.get("symbols") or {}).items():
            series.setdefault(name, []).append(
                {
                    "at": at,
                    "confluence_score": s.get("confluence_score"),
                    "threshold": s.get("threshold"),
                    "direction": s.get("direction"),
                }
            )
    return {"series": series}


@router.get("/stream")
async def stream(
    interval: float = Query(2.0, ge=0.5, le=30.0),
    max_events: int | None = Query(None, ge=1, le=1000),
) -> StreamingResponse:
    """Server-Sent Events: pushes {health, gate} snapshots for the shell.

    ``max_events`` exists for tests; the browser omits it and keeps the
    connection open. Clients fall back to polling on error.
    """

    async def generator():
        sent = 0
        while True:
            payload = {"health": health(""), "gate": gate("")}
            yield "event: state\ndata: " + json.dumps(payload, default=str) + "\n\n"
            sent += 1
            if max_events is not None and sent >= max_events:
                return
            await asyncio.sleep(interval)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
