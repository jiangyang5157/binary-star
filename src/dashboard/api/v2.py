"""Dashboard v2 API — read-only views for the redesigned UI.

Mounted at ``/api/v2``; the legacy APIs stay untouched so the old pages keep
working while the new shell is previewed at ``/v2``.
"""
from __future__ import annotations

import asyncio
import json
import re
import threading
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


def _active_session_summary(active: Any) -> dict[str, Any] | None:
    """In-flight session progress for the Live banner (None when idle)."""
    if not isinstance(active, dict) or not active:
        return None
    prog = active.get("progress") or {}
    return {
        "symbol": active.get("symbol"),
        "triggered_at": active.get("triggered_at"),
        "elapsed_seconds": _age_seconds(active.get("triggered_at_iso")),
        "status": prog.get("status"),
        "stage": prog.get("current_stage"),
        "stage_label": prog.get("stage_label"),
        "activity": prog.get("activity"),
    }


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

    from src.config.symbol_resolver import list_configured_symbols

    return {
        "data_root": root,
        "version": get_project_version(),
        "supported_symbols": list_configured_symbols(),
        "daemon": {
            "running": bool(state.get("running")),
            "pid": state.get("pid"),
            "started_at": started_at,
            "uptime_seconds": uptime,
            "symbols": state.get("symbols") or [],
            "trade_enabled": state.get("trade_enabled"),
            "balance": state.get("balance"),
            "risk_per_trade": state.get("risk_per_trade"),
            "active_session": _active_session_summary(state.get("active_session")),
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

    from src.sniper.trigger import SIGNAL_SOURCES

    symbols.sort(key=lambda item: item["symbol"])
    return {
        "pulse_at": pulse.get("pulse_at"),
        "symbols": symbols,
        # What the chips can light up, straight from the detector→source map.
        "all_sources": sorted(set(SIGNAL_SOURCES.values())),
    }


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
    tp = tactic.get("take_profit")
    sl = tactic.get("stop_loss")
    rr = None
    if entry is not None and tp is not None and sl is not None:
        sl_delta = abs(float(entry) - float(sl))
        if sl_delta > 0:
            rr = round(abs(float(tp) - float(entry)) / sl_delta, 2)

    return {
        "filename": path.name,
        "symbol": observation.get("symbol"),
        "observed_at": observation.get("observed_at"),
        "opinion": opinion,
        "confidence": decision.get("confidence_score"),
        "entry": entry,
        "take_profit": tp,
        "stop_loss": sl,
        "rr": rr,
        "verdict": verdict,
        "template": decision.get("template"),
    }


@router.get("/sessions")
def sessions(
    data_root: str = Query(""),
    limit: int = Query(10, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """Most recent decisions (metadata only, newest first), paginated."""
    root = _resolve_data_root(data_root)
    directory = Path(root) / "sessions"
    all_files = sorted(
        (p for p in directory.glob("*.json") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    page = all_files[offset:offset + limit]
    items = [item for item in (_session_summary(p) for p in page) if item]
    return {
        "sessions": items,
        "total": len(all_files),
        "offset": offset,
        "limit": limit,
        "has_more": offset + limit < len(all_files),
    }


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
        try:
            while True:
                payload = {"health": health(""), "gate": gate("")}
                yield "event: state\ndata: " + json.dumps(payload, default=str) + "\n\n"
                sent += 1
                if max_events is not None and sent >= max_events:
                    return
                await asyncio.sleep(interval)
        except asyncio.CancelledError:
            # Client disconnected or server is shutting down — end the stream.
            return

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _kline_url(path_value: Any) -> str | None:
    if not path_value:
        return None
    name = str(path_value).replace("\\", "/").split("/klines/")[-1]
    return "/klines/" + name


def _decision_detail_from_data(
    data: dict[str, Any], filename: str,
) -> dict[str, Any]:

    observation = data.get("observation") or {}
    decision = data.get("final_decision") or {}
    tactic = decision.get("tactical_parameters") or {}
    pipeline = data.get("pipeline") or {}
    classifier = pipeline.get("classifier") or {}
    veto = pipeline.get("veto") or {}
    math_check = pipeline.get("math_check") or {}

    metrics = observation.get("quantitative_metrics") or {}
    price_dyn = metrics.get("price_dynamics") or {}
    anchors = metrics.get("structural_anchors") or {}
    regime = metrics.get("market_regime") or {}
    profile = metrics.get("volume_profile") or {}
    sentiment = metrics.get("sentiment_signals") or {}
    visual = observation.get("visual_context") or {}
    brief = observation.get("situation_brief") or {}

    opinion = str(decision.get("opinion") or "NEUTRAL").upper()
    entry = tactic.get("entry")
    tp = tactic.get("take_profit")
    sl = tactic.get("stop_loss")
    rr = None
    if entry is not None and tp is not None and sl is not None:
        sl_delta = abs(float(entry) - float(sl))
        if sl_delta > 0:
            rr = round(abs(float(tp) - float(entry)) / sl_delta, 2)

    if opinion in ("BULLISH", "BEARISH"):
        verdict = "TRADED" if entry is not None else "NO_ENTRY"
    elif opinion == "NEUTRAL":
        verdict = "NEUTRAL"
    else:
        verdict = "SKIPPED"

    veto_level = str(veto.get("level") or "").upper() or None
    veto_layer = veto.get("layer")
    invalidations = veto.get("invalidations") or []
    math_status = str(math_check.get("status") or "SKIPPED").upper()

    trace = [
        {
            "step": "Observer",
            "status": "ok",
            "detail": "POC {poc} · VAH {vah} · VAL {val} · ATR {atr}".format(
                poc=profile.get("poc"), vah=profile.get("vah"), val=profile.get("val"),
                atr=price_dyn.get("atr_macro"),
            ) if profile else "观察数据缺失",
        },
        {
            "step": "Classifier",
            "status": "ok" if opinion else "bad",
            "detail": "{dir} · {tpl}".format(
                dir=classifier.get("direction") or "—",
                tpl=classifier.get("template") or decision.get("template") or "—",
            ),
        },
        {
            "step": "Geometry",
            "status": "ok" if entry is not None else "skip",
            "detail": "entry {e} · TP {t} · SL {s} · RR {r}".format(
                e=entry, t=tp, s=sl, r=rr
            ) if entry is not None else "NEUTRAL — 无几何参数",
        },
        {
            "step": "Veto chain",
            "status": "ok" if veto_level == "PASS" else ("bad" if veto_level == "TERMINAL" else "skip"),
            "detail": "veto={v} · layer={l} · invalidations={n}".format(
                v=veto_level or "—", l=veto_layer or "—",
                n=len(invalidations) if isinstance(invalidations, list) else 0
            ),
        },
        {
            "step": "Math check",
            "status": "ok" if math_status == "VERIFIED" else "skip",
            "detail": "{s} · {r}".format(s=math_status, r=math_check.get("reason") or ""),
        },
        {
            "step": "Confidence",
            "status": "ok" if (decision.get("confidence_score") or 0) > 0 else "skip",
            "detail": "score {c}".format(c=decision.get("confidence_score")),
        },
        {
            "step": "Executor",
            "status": "ok" if verdict == "TRADED" else "skip",
            "detail": "OTCO 已提交（会话记录不含订单状态）" if verdict == "TRADED" else "未执行",
        },
    ]

    return {
        "filename": filename,
        "symbol": observation.get("symbol"),
        "observed_at": observation.get("observed_at"),
        "opinion": opinion,
        "verdict": verdict,
        "template": decision.get("template"),
        "confidence": decision.get("confidence_score"),
        "reasoning": decision.get("reasoning_chain"),
        "thesis": classifier.get("thesis"),
        "veto_summary": veto.get("summary"),
        "tactical": {
            "current_price": tactic.get("current_price"),
            "entry": entry,
            "take_profit": tp,
            "stop_loss": sl,
            "rr": rr,
            "projected_holding_hours": tactic.get("projected_holding_hours"),
            "projected_waiting_hours": tactic.get("projected_waiting_hours"),
        },
        "situation_brief": brief,
        "quantitative": {
            "price": price_dyn.get("current_price"),
            "atr": price_dyn.get("atr_macro"),
            "atr_micro": price_dyn.get("atr_micro"),
            "volatility_expansion_index": price_dyn.get("volatility_expansion_index"),
            "poc": profile.get("poc"),
            "vah": profile.get("vah"),
            "val": profile.get("val"),
            "poc_dist_atr": anchors.get("poc_dist_atr"),
            "vah_dist_atr": anchors.get("vah_dist_atr"),
            "val_dist_atr": anchors.get("val_dist_atr"),
            "squeeze_factor": regime.get("squeeze_factor"),
            "trend_intensity": regime.get("trend_intensity"),
            "volume_participation_ratio": regime.get("volume_participation_ratio"),
            "funding_rate": sentiment.get("funding_rate"),
            "ls_ratio": sentiment.get("ls_ratio_macro"),
        },
        "visual": {
            "macro": _kline_url(visual.get("macro_snapshot")),
            "micro": _kline_url(visual.get("micro_snapshot")),
        },
        "trace": trace,
        "metadata": (data.get("metadata") or {}).get("version_control") or {},
    }


def _decision_detail(path: Path) -> dict[str, Any] | None:
    data = _read_json(path)
    if not data:
        return None
    return _decision_detail_from_data(data, path.name)


@router.get("/decisions/{filename}")
def decision_detail(filename: str, data_root: str = Query("")) -> dict[str, Any]:
    """One decision with its derivation trace."""
    from fastapi import HTTPException

    if "/" in filename or "\\" in filename or not filename.endswith(".json"):
        raise HTTPException(status_code=400, detail="invalid filename")
    root = _resolve_data_root(data_root)
    detail = _decision_detail(Path(root) / "sessions" / filename)
    if detail is None:
        raise HTTPException(status_code=404, detail="decision not found")
    return detail


# ── Background audit (the legacy endpoint is synchronous) ───────────────
_AUDIT_STATUS: dict[str, Any] = {
    "running": False,
    "audited": 0,
    "skipped": 0,
    "waiting": 0,
    "empty": 0,
    "failed": 0,
    "done": 0,
    "total": 0,
    "started_at": None,
    "finished_at": None,
    "error": None,
}
_AUDIT_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.post("/audits/run")
def start_audit(data_root: str = Query("")) -> dict[str, Any]:
    """Start the batch audit in a daemon thread; poll /audits/status for progress."""
    from fastapi import HTTPException

    with _AUDIT_LOCK:
        if _AUDIT_STATUS["running"]:
            raise HTTPException(status_code=409, detail="audit already running")
        root = _resolve_data_root(data_root)
        sessions_dir = Path(root) / "sessions"
        total = len(list(sessions_dir.glob("*.json"))) if sessions_dir.exists() else 0
        _AUDIT_STATUS.update(
            {
                "running": True,
                "audited": 0,
                "skipped": 0,
                "waiting": 0,
                "empty": 0,
                "failed": 0,
                "done": 0,
                "total": total,
                "started_at": _now_iso(),
                "finished_at": None,
                "error": None,
            }
        )

    def worker() -> None:
        from src.dashboard.api.audits import run_audit_batch

        try:
            def progress(snapshot: dict[str, Any]) -> None:
                with _AUDIT_LOCK:
                    _AUDIT_STATUS.update(snapshot)

            result = run_audit_batch(root, progress_cb=progress)
            with _AUDIT_LOCK:
                _AUDIT_STATUS.update(result)
                _AUDIT_STATUS.update(running=False, finished_at=_now_iso())
        except Exception as exc:  # pragma: no cover - defensive
            with _AUDIT_LOCK:
                _AUDIT_STATUS.update(running=False, error=str(exc), finished_at=_now_iso())

    threading.Thread(target=worker, daemon=True, name="v2-audit").start()
    return {"started": True, "total": total}


@router.get("/audits/status")
def audit_status() -> dict[str, Any]:
    with _AUDIT_LOCK:
        return dict(_AUDIT_STATUS)


# ── Activity feed ───────────────────────────────────────────────────────
@router.get("/events")
def events(
    data_root: str = Query(""),
    limit: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    """Recent activity: wakes, decisions and completed audits (newest first)."""
    root = _resolve_data_root(data_root)
    items: list[dict[str, Any]] = []

    # Wakes recorded in the pulse history ring buffer
    history = _read_json(Path(root) / ".sniper_pulse_history.json") or []
    if isinstance(history, list):
        for entry in history[-300:]:
            at = entry.get("at")
            for name, state in (entry.get("symbols") or {}).items():
                if isinstance(state, dict) and state.get("triggered"):
                    items.append(
                        {
                            "type": "wake",
                            "at": at,
                            "symbol": name,
                            "title": "Wake — AI session triggered",
                            "detail": "confluence {c} / {t}".format(
                                c=state.get("confluence_score"), t=state.get("threshold")
                            ),
                            "href": "/live",
                        }
                    )

    # Recent decisions
    sessions_dir = Path(root) / "sessions"
    session_files = sorted(
        (p for p in sessions_dir.glob("*.json") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[: limit]
    for path in session_files:
        summary = _session_summary(path)
        if not summary:
            continue
        items.append(
            {
                "type": "decision",
                "at": summary["observed_at"] or datetime.fromtimestamp(
                    path.stat().st_mtime, tz=timezone.utc
                ).isoformat(),
                "symbol": summary["symbol"],
                "title": "Decision — " + str(summary["opinion"]),
                "detail": summary["verdict"]
                + ("" if summary["confidence"] is None else " · quality " + str(round(summary["confidence"]))),
                "href": "/decisions/" + path.name,
            }
        )

    # Recently written audit reports
    audits_dir = Path(root) / "audits"
    audit_files = sorted(
        (p for p in audits_dir.glob("*.json") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[: limit]
    for path in audit_files:
        report = _read_json(path) or {}
        outcome = report.get("market_outcome") or {}
        session = report.get("session") or {}
        symbol = (
            (session.get("observation") or {}).get("symbol")
            or (path.name.split("_audit_")[0] if "_audit_" in path.name else None)
        )
        result = str(outcome.get("tp_sl_result") or "—").upper()
        items.append(
            {
                "type": "audit",
                "at": datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(),
                "symbol": symbol,
                "title": "Audit completed",
                "detail": "result " + result,
                "href": None,
            }
        )

    items.sort(key=lambda item: str(item.get("at") or ""), reverse=True)
    return {"events": items[:limit]}
