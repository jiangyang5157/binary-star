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

router = APIRouter(prefix="/api", tags=["Dashboard"])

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


def _storage_display_root() -> str:
    """相对 storage root（sidebar 展示用，如 storage/prod）。"""
    import os
    import yaml
    from src.utils.path_utils import resolve_project_root

    sys_yaml = Path(resolve_project_root()) / "config" / "system.yaml"
    root = "storage/prod"
    if sys_yaml.exists():
        cfg = yaml.safe_load(sys_yaml.read_text(encoding="utf-8")) or {}
        root = (cfg.get("data") or {}).get("root") or root
    return root


@router.get("/health")
def health(data_root: str = Query("")) -> dict[str, Any]:
    """新架构健康：LiveRunner 状态 + 最新决策 + symbols（保持旧响应形状）。"""
    from src.execution.live_runner import get_runner
    from src.pipeline.symbol_config import all_symbols
    from src.strategies.base import system_version
    from src.utils.path_utils import resolve_project_root
    from src.utils.versioning import get_git_commit, get_project_version

    storage = Path(resolve_project_root()) / "storage" / "prod"
    runner = get_runner()
    symbols = all_symbols()
    latest_at = None
    for sym in symbols:
        runs_dir = storage / sym / "runs"
        if not runs_dir.is_dir():
            continue
        for run in sorted((p for p in runs_dir.iterdir() if p.is_dir()), reverse=True):
            dec = _read_json(run / "decision.json")
            if dec:
                at = dec.get("generated_at")
                if at and (latest_at is None or at > latest_at):
                    latest_at = at
                break
    return {
        "data_root": _storage_display_root(),
        "version": get_project_version(),
        "system_hash": system_version(),
        "commit": get_git_commit(),
        "supported_symbols": symbols,
        "daemon": {
            "running": bool(runner and runner.running),
            "pid": None,
            "started_at": None,
            "uptime_seconds": None,
            "symbols": [runner.symbol] if runner else [],
            "trade_enabled": bool(runner and not runner.dry_run),
            "balance": runner.cap_usdt if runner else None,
            "risk_per_trade": (runner.risk_usdt / runner.cap_usdt) if runner and runner.cap_usdt else None,
            "active_session": None,
        },
        "pulse": {
            "at": latest_at,
            "age_seconds": _age_seconds(latest_at),
            "interval_minutes": 15.0,
        },
    }


@router.get("/gate")
def gate(data_root: str = Query("")) -> dict[str, Any]:
    """新架构：每个 symbol 的最新决策 + 持仓（Overview gate board 形状）。"""
    from src.pipeline.symbol_config import all_symbols
    from src.utils.path_utils import resolve_project_root

    storage = Path(resolve_project_root()) / "storage" / "prod"
    symbols: list[dict[str, Any]] = []
    for sym in all_symbols():
        dec = None
        runs_dir = storage / sym / "runs"
        if runs_dir.is_dir():
            for run in sorted((p for p in runs_dir.iterdir() if p.is_dir()), reverse=True):
                dec = _read_json(run / "decision.json")
                if dec:
                    break
        loop = _read_json(storage / sym / "loop_state.json") or {}
        pos = loop.get("position") or {}
        read = (dec or {}).get("read") or {}
        chosen = (dec or {}).get("chosen")
        symbols.append({
            "symbol": sym,
            "price": ((dec or {}).get("price") or {}).get("micro_close"),
            "atr": None,
            "confluence_score": None,
            "threshold": None,
            "direction": read.get("micro"),
            "gate_result": "pass" if chosen else "hold",
            "gate_reason": (chosen or {}).get("strategy_id") or "HOLD",
            "regime": read.get("macro"),
            "sources": [],
            "signals": [],
            "cooldown_active": False,
            "cooldown_remaining_seconds": None,
            "position": {
                "net_qty": pos.get("qty"),
                "active_orders": None,
                "entry_price": pos.get("entry"),
                "tp_price": pos.get("tp"),
                "sl_price": pos.get("sl"),
            },
        })
    return {"pulse_at": None, "symbols": symbols, "all_sources": []}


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


def _run_rows() -> list[dict[str, Any]]:
    """所有标的的 run 历史（新架构），按时间倒序。"""
    from src.pipeline.symbol_config import all_symbols
    from src.utils.path_utils import resolve_project_root

    storage = Path(resolve_project_root()) / "storage" / "prod"
    rows: list[dict[str, Any]] = []
    for sym in all_symbols():
        runs_dir = storage / sym / "runs"
        if not runs_dir.is_dir():
            continue
        for run in sorted((p for p in runs_dir.iterdir() if p.is_dir()), reverse=True):
            dec = _read_json(run / "decision.json")
            if dec:
                rows.append({"symbol": sym, "run_id": run.name, "decision": dec})
    rows.sort(key=lambda r: str(r["decision"].get("generated_at") or ""), reverse=True)
    return rows


def _run_summary(row: dict[str, Any]) -> dict[str, Any]:
    dec = row["decision"]
    read = dec.get("read") or {}
    chosen = dec.get("chosen")
    order = (chosen or {}).get("order") or {}
    micro = str(read.get("micro") or "").upper()
    opinion = ("BULLISH" if micro.startswith("LONG")
               else "BEARISH" if micro.startswith("SHORT") else "NEUTRAL")
    verdict = "TRADED" if chosen else ("NEUTRAL" if opinion == "NEUTRAL" else "NO_ENTRY")
    return {
        "filename": row["run_id"],
        "symbol": row["symbol"],
        "observed_at": dec.get("generated_at"),
        "opinion": opinion,
        "confidence": None,
        "entry": order.get("entry"),
        "take_profit": order.get("tp"),
        "stop_loss": order.get("sl"),
        "rr": order.get("rr"),
        "verdict": verdict,
        "template": (chosen or {}).get("strategy_id") or (read.get("macro") or ""),
    }


@router.get("/sessions")
def sessions(
    data_root: str = Query(""),
    limit: int = Query(10, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """最近决策（新架构 run 历史），分页。"""
    rows = _run_rows()
    total = len(rows)
    page = rows[offset:offset + limit]
    return {
        "sessions": [_run_summary(r) for r in page],
        "total": total,
        "offset": offset,
        "limit": limit,
        "has_more": offset + limit < total,
    }


@router.get("/pulse-history")
def pulse_history(
    data_root: str = Query(""),
    limit: int = Query(60, ge=1, le=200),
) -> dict[str, Any]:
    """决策历史序列（按 symbol），供 Live 页 sparkline。"""
    rows = _run_rows()[:limit]
    series: dict[str, list[dict[str, Any]]] = {}
    for row in reversed(rows):   # chronological
        dec = row["decision"]
        read = dec.get("read") or {}
        chosen = dec.get("chosen")
        micro = str(read.get("micro") or "")
        series.setdefault(row["symbol"], []).append({
            "at": dec.get("generated_at"),
            "confluence_score": (chosen or {}).get("order", {}).get("rr"),
            "threshold": None,
            "direction": micro,
        })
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


# ── Audit（新架构：跑 src.backtest.audit 子进程，可停止）───────────────
import subprocess
import sys

_AUDIT_PROC: dict[str, Any] = {
    "proc": None, "symbol": None, "strategies": None,
    "started_at": None, "output": "", "returncode": None,
}
_AUDIT_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _drain_audit(proc) -> None:
    try:
        for line in proc.stdout:
            with _AUDIT_LOCK:
                _AUDIT_PROC["output"] += line
    except Exception:
        pass


@router.post("/audits/run")
def start_audit(symbol: str = Query(""),
                strategies: str = Query("vp_structure,value_fade")) -> dict[str, Any]:
    """启动新架构 audit：跨标的跑 src.backtest.audit 子进程（可停止）。"""
    from fastapi import HTTPException
    from src.pipeline.symbol_config import all_symbols
    from src.utils.path_utils import resolve_project_root

    with _AUDIT_LOCK:
        proc = _AUDIT_PROC["proc"]
        if proc is not None and proc.poll() is None:
            raise HTTPException(status_code=409, detail="audit already running")
        configured = all_symbols()
        sym = (symbol or "").upper() or (configured[0] if configured else "")
        if not sym:
            raise HTTPException(status_code=400, detail="no symbol configured")
        cmd = [sys.executable, "-m", "src.backtest.audit", sym,
               "--strategies", strategies, "--all"]
        proc = subprocess.Popen(cmd, cwd=str(resolve_project_root()), text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        _AUDIT_PROC.update({"proc": proc, "symbol": sym, "strategies": strategies,
                            "started_at": _now_iso(), "output": "", "returncode": None})
        threading.Thread(target=_drain_audit, args=(proc,), daemon=True, name="audit-drain").start()
    return {"started": True, "symbol": sym, "strategies": strategies}


@router.get("/audits/status")
def audit_status() -> dict[str, Any]:
    with _AUDIT_LOCK:
        proc = _AUDIT_PROC["proc"]
        running = proc is not None and proc.poll() is None
        if proc is not None and not running and _AUDIT_PROC["returncode"] is None:
            _AUDIT_PROC["returncode"] = proc.returncode
        return {
            "running": running,
            "audited": 0 if running else 1,
            "done": 0 if running else 1,
            "total": 1,
            "symbol": _AUDIT_PROC["symbol"],
            "strategies": _AUDIT_PROC["strategies"],
            "returncode": _AUDIT_PROC["returncode"],
            "started_at": _AUDIT_PROC["started_at"],
            "output": _AUDIT_PROC["output"][-4000:],
        }


@router.post("/audits/stop")
def stop_audit() -> dict[str, Any]:
    """停止正在跑的 audit 子进程。"""
    with _AUDIT_LOCK:
        proc = _AUDIT_PROC["proc"]
        if proc is not None and proc.poll() is None:
            proc.kill()
    return {"running": False}

# ── 通用 job runner（sweep / evolve，子进程可停）──────────────────
_JOB: dict[str, Any] = {"proc": None, "kind": None, "cmd": None,
                        "started_at": None, "output": "", "returncode": None}
_JOB_LOCK = threading.Lock()


def _drain_job(proc) -> None:
    try:
        for line in proc.stdout:
            with _JOB_LOCK:
                _JOB["output"] += line
    except Exception:
        pass


def _job_cmd(kind: str, symbol: str, strategy: str, grid: str, exit_grid: str,
             apply: bool) -> list[str]:
    cmd = [sys.executable, "-m", f"src.backtest.{kind}", symbol,
           "--strategy", strategy, "--all"]
    if kind == "sweep":
        cmd += ["--read", "llm"]
    if grid:
        cmd += ["--grid", grid]
    if exit_grid:
        cmd += ["--exit-grid", exit_grid]
    if kind == "evolve" and apply:
        cmd += ["--apply"]
    return cmd


@router.post("/jobs/run")
def start_job(kind: str = Query(...), symbol: str = Query(""),
              strategy: str = Query("vp_structure"), grid: str = Query(""),
              exit_grid: str = Query(""), apply: bool = Query(False)) -> dict[str, Any]:
    """跑 sweep / evolve 子进程（可停止）。"""
    from fastapi import HTTPException
    from src.pipeline.symbol_config import all_symbols
    from src.utils.path_utils import resolve_project_root

    if kind not in ("sweep", "evolve"):
        raise HTTPException(status_code=400, detail="kind must be sweep|evolve")
    with _JOB_LOCK:
        proc = _JOB["proc"]
        if proc is not None and proc.poll() is None:
            raise HTTPException(status_code=409, detail="job already running")
        sym = (symbol or "").upper() or (all_symbols()[0] if all_symbols() else "")
        if not sym:
            raise HTTPException(status_code=400, detail="no symbol")
        cmd = _job_cmd(kind, sym, strategy, grid, exit_grid, apply)
        proc = subprocess.Popen(cmd, cwd=str(resolve_project_root()), text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        _JOB.update({"proc": proc, "kind": kind, "cmd": " ".join(cmd),
                     "started_at": _now_iso(), "output": "", "returncode": None})
        threading.Thread(target=_drain_job, args=(proc,), daemon=True, name=f"job-{kind}").start()
    return {"started": True, "kind": kind, "symbol": sym, "strategy": strategy}


@router.get("/jobs/status")
def job_status() -> dict[str, Any]:
    with _JOB_LOCK:
        proc = _JOB["proc"]
        running = proc is not None and proc.poll() is None
        if proc is not None and not running and _JOB["returncode"] is None:
            _JOB["returncode"] = proc.returncode
        return {
            "running": running,
            "kind": _JOB["kind"],
            "cmd": _JOB["cmd"],
            "returncode": _JOB["returncode"],
            "started_at": _JOB["started_at"],
            "output": _JOB["output"][-8000:],
        }


@router.post("/jobs/stop")
def stop_job() -> dict[str, Any]:
    with _JOB_LOCK:
        proc = _JOB["proc"]
        if proc is not None and proc.poll() is None:
            proc.kill()
    return {"running": False}


# ── Activity feed ───────────────────────────────────────────────────────
@router.get("/events")
def events(
    data_root: str = Query(""),
    limit: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    """新架构活动流：最近的决策（runs）与审计（audits）。"""
    from src.pipeline.symbol_config import all_symbols
    from src.utils.path_utils import resolve_project_root

    storage = Path(resolve_project_root()) / "storage" / "prod"
    items: list[dict[str, Any]] = []

    for sym in all_symbols():
        runs_dir = storage / sym / "runs"
        if runs_dir.is_dir():
            for run in sorted((p for p in runs_dir.iterdir() if p.is_dir()), reverse=True)[:limit]:
                dec = _read_json(run / "decision.json")
                if not dec:
                    continue
                read = dec.get("read") or {}
                chosen = dec.get("chosen")
                tots = {k: v.get("total_r") for k, v in (dec.get("actions") or {}).items()} if False else None
                items.append({
                    "type": "decision",
                    "at": dec.get("generated_at"),
                    "symbol": sym,
                    "title": "Decision — " + str(read.get("macro") or "?"),
                    "detail": str(read.get("micro") or "") +
                              ("" if not chosen else " · " + str(chosen.get("strategy_id"))),
                    "href": None,
                })
        audit_dir = storage / sym / "audit"
        if audit_dir.is_dir():
            for d in sorted((p for p in audit_dir.iterdir() if p.is_dir()), reverse=True)[:limit]:
                payload = _read_json(d / "audit.json")
                if not payload:
                    continue
                by = payload.get("by_strategy") or {}
                summary = " ".join(f"{k}={v.get('total_r')}" for k, v in by.items())
                items.append({
                    "type": "audit",
                    "at": payload.get("generated_at"),
                    "symbol": sym,
                    "title": "Audit completed",
                    "detail": (payload.get("read_source") or "") + (" · " + summary if summary else ""),
                    "href": None,
                })

    items.sort(key=lambda item: str(item.get("at") or ""), reverse=True)
    return {"events": items[:limit]}
