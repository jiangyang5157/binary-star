"""Dashboard core API — health / gate / events / sessions / decisions.

Serves the new architecture's state (LiveRunner status, per-symbol decisions,
run history, derived activity) in the shapes the dashboard shell renders.
"""
from __future__ import annotations

import asyncio
import json
import re
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from src.utils.path_utils import data_root as _storage_root, data_root_rel, resolve_project_root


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


def _storage_display_root() -> str:
    """相对 storage root（sidebar 展示用，来自 system.yaml）。"""
    return data_root_rel()


@router.get("/health")
def health(data_root: str = Query("")) -> dict[str, Any]:
    """新架构健康：LiveRunner 状态 + 最新决策 + symbols（保持旧响应形状）。"""
    from src.execution.live_runner import get_runners
    from src.pipeline.symbol_config import all_symbols
    from src.strategies.base import system_version
    from src.utils.versioning import get_git_commit, get_project_version

    storage = _storage_root()
    runners = get_runners()
    running_runners = [r for r in runners.values() if r.running]
    first = running_runners[0] if running_runners else next(iter(runners.values()), None)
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
            "running": bool(running_runners),
            "pid": None,
            "started_at": None,
            "uptime_seconds": None,
            "symbols": sorted(r.symbol for r in running_runners),
            "trade_enabled": any(not r.dry_run for r in running_runners),
            "balance": first.cap_usdt if first else None,
            "risk_per_trade": (first.risk_usdt / first.cap_usdt)
                              if first and first.cap_usdt else None,
            "active_session": None,
        },
        "pulse": {
            "at": latest_at,
            "age_seconds": _age_seconds(latest_at),
            "interval_minutes": 15.0,
        },
    }


@router.get("/logs")
def logs(component: str = Query(""), symbol: str = Query(""),
         limit: int = Query(200, ge=1, le=2000)) -> dict[str, Any]:
    """运行日志（data/prod/logs/app.jsonl 的 tail，新的在前）+ 健康摘要。"""
    from src.execution.live_runner import get_runners
    from src.utils.run_log import COMPONENTS, log_summary, read_logs

    runners = get_runners()
    all_logs = read_logs(limit=5000)          # 一次读文件：summary 用全量，logs 用过滤后的切片
    summary = log_summary(logs=all_logs)
    logs_out = all_logs
    if component:
        logs_out = [r for r in logs_out if r.get("component") == component]
    if symbol:
        logs_out = [r for r in logs_out if str(r.get("symbol") or "").upper() == symbol.upper()]
    return {
        "logs": logs_out[:limit],
        "summary": summary,
        "components": list(COMPONENTS),
        "live": {
            "running": sorted(sym for sym, r in runners.items() if r.running),
            "dry_run": any(r.dry_run for r in runners.values() if r.running),
        },
    }


@router.get("/gate")
def gate(data_root: str = Query("")) -> dict[str, Any]:
    """新架构：每个 symbol 的最新决策 + 持仓（Overview gate board 形状）。"""
    from src.execution.live_runner import get_runners
    from src.pipeline.symbol_config import all_symbols

    storage = _storage_root()
    live_runners = get_runners()
    symbols: list[dict[str, Any]] = []
    for sym in all_symbols():
        dec = None
        dec_key = None
        runs_dir = storage / sym / "runs"
        if runs_dir.is_dir():
            for run in sorted((p for p in runs_dir.iterdir() if p.is_dir()), reverse=True):
                dec = _read_json(run / "decision.json")
                if dec:
                    feats = _read_json(run / "features.json")
                    if feats:
                        from src.backtest.read_cache import features_key_from_dict
                        dec_key = features_key_from_dict(feats)
                    break
        loop = _read_json(storage / sym / "loop_state.json") or {}
        pos = loop.get("position") or {}
        read = (dec or {}).get("read") or {}
        chosen = (dec or {}).get("chosen")
        pos_status = pos.get("status")
        pending = pos_status == "pending"
        symbols.append({
            "symbol": sym,
            "price": loop.get("price") or ((dec or {}).get("price") or {}).get("micro_close"),
            "macro": read.get("macro"),
            "micro": read.get("micro"),
            "confidence": read.get("macro_confidence"),
            "reasoning": read.get("reasoning"),
            "actions": (dec or {}).get("actions") or [],
            "chosen": chosen,
            "run_id": (dec or {}).get("run_id"),
            "key": dec_key,
            "generated_at": (dec or {}).get("generated_at"),
            "loop_running": bool(live_runners.get(sym, None) and live_runners[sym].running),
            "loop_updated_at": loop.get("updated_at"),
            "loop_events": (loop.get("events") or [])[-6:],
            "loop_error": loop.get("error") or "",
            # legacy shape kept for the Overview position strip
            "direction": read.get("micro"),
            "regime": read.get("macro"),
            "gate_result": "pass" if chosen else "hold",
            "gate_reason": (chosen or {}).get("strategy_id") or "HOLD",
            "position": {
                "net_qty": 0 if pending else pos.get("qty"),
                "status": pos_status,
                "direction": pos.get("direction"),
                "qty": pos.get("qty"),
                "active_orders": None,
                "entry_price": pos.get("entry"),
                "tp_price": pos.get("tp"),
                "sl_price": pos.get("sl"),
            },
        })
    return {"pulse_at": None, "symbols": symbols, "all_sources": []}


def _rr_of(order: dict) -> float | None:
    """order 的 RR：优先用存的 rr，否则由 entry/sl/tp 现算（兼容旧 outcome）。"""
    rr = order.get("rr")
    if rr is not None:
        return rr
    entry, sl, tp = order.get("entry"), order.get("sl"), order.get("tp")
    if entry is None or sl is None or tp is None:
        return None
    risk = abs(float(entry) - float(sl))
    return round(abs(float(tp) - float(entry)) / risk, 4) if risk > 0 else None


def _dataset_rows() -> list[dict[str, Any]]:
    """所有标的的决策数据集（decisions + reads + outcomes），按时间倒序。"""
    from src.backtest.dataset import load_dataset
    from src.pipeline.symbol_config import all_symbols

    rows: list[dict[str, Any]] = []
    for sym in all_symbols():
        rows.extend(load_dataset(sym))
    rows.sort(key=lambda r: int(r.get("ts") or 0), reverse=True)
    return rows


def _run_summary(row: dict[str, Any]) -> dict[str, Any]:
    """决策摘要：read + 该决策点的 chosen/outcome（1:1）。"""
    from src.backtest.dataset import ts_to_iso

    read = row.get("read") or {}
    outcome = row.get("outcome") or {}
    # 网格行用 audit 的 combined；live 行没有 outcome → 用 sidecar 的 chosen
    combined = (outcome.get("trades") or {}).get("combined") or row.get("chosen")
    order = (combined or {}).get("order") or {}
    result = (combined or {}).get("result") or {}
    return {
        "filename": row.get("key"),
        "symbol": row["symbol"],
        "source": row.get("source") or ("grid" if outcome else "live"),
        "observed_at": ts_to_iso(row.get("ts")),
        "opinion": order.get("direction") or "NEUTRAL",
        "confidence": read.get("macro_confidence"),
        "entry": order.get("entry"),
        "take_profit": order.get("tp"),
        "stop_loss": order.get("sl"),
        "rr": _rr_of(order),
        "verdict": "TRADED" if combined else "HOLD",
        "template": (combined or {}).get("strategy_id") or "—",
        "macro": read.get("macro"),
        "strategy": (combined or {}).get("strategy_id"),
        "result": result.get("exit_reason"),
        "pnl_r": result.get("pnl_r"),
    }


@router.get("/sessions")
def sessions(
    data_root: str = Query(""),
    limit: int = Query(10, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """最近决策（决策数据集），分页。"""
    rows = _dataset_rows()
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
    from src.backtest.dataset import ts_to_iso

    rows = _dataset_rows()[:limit]
    series: dict[str, list[dict[str, Any]]] = {}
    for row in reversed(rows):   # chronological
        read = row.get("read") or {}
        combined = ((row.get("outcome") or {}).get("trades") or {}).get("combined") or row.get("chosen")
        series.setdefault(row["symbol"], []).append({
            "at": ts_to_iso(row.get("ts")),
            "confluence_score": ((combined or {}).get("order") or {}).get("rr"),
            "threshold": None,
            "direction": read.get("micro") or "",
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


@router.get("/decisions/{filename}")
def decision_detail(filename: str) -> dict[str, Any]:
    """决策详情（filename = features key）：read + chosen/outcome。"""
    from fastapi import HTTPException
    from src.backtest.dataset import load_dataset, ts_to_iso
    from src.pipeline.symbol_config import all_symbols

    for sym in all_symbols():
        for row in load_dataset(sym):
            if row["key"] == filename:
                outcome = row.get("outcome") or {}
                combined = (outcome.get("trades") or {}).get("combined") or row.get("chosen")
                read = row.get("read") or {}
                order = dict((combined or {}).get("order") or {}) if combined else {}
                if order:
                    order["rr"] = _rr_of(order)
                return {
                    "_run_id": filename,
                    "_symbol": sym,
                    "source": row.get("source") or ("grid" if outcome else "live"),
                    "generated_at": ts_to_iso(row.get("ts")),
                    "reference_price": (combined or {}).get("reference_price"),
                    "read": read,
                    "chosen": {
                        "strategy_id": (combined or {}).get("strategy_id"),
                        "strategy_version": (combined or {}).get("strategy_version"),
                        "direction": order.get("direction"),
                        "order": order,
                        "result": (combined or {}).get("result"),
                    } if combined else None,
                }
    # dataset 里没有 → fallback：live run（按 features key 或 run_id 匹配）
    run = _decision_detail_from_run(filename)
    if run is not None:
        return run
    raise HTTPException(status_code=404, detail="decision not found")


def _decision_detail_from_run(filename: str) -> dict[str, Any] | None:
    """live run 的决策详情（按 features key 或 run_id）：read + chosen（无回测 outcome）。"""
    from src.backtest.read_cache import features_key_from_dict
    from src.pipeline.symbol_config import all_symbols

    storage = _storage_root()
    for sym in all_symbols():
        runs = storage / sym / "runs"
        if not runs.is_dir():
            continue
        dec = _read_json(runs / filename / "decision.json")
        key = filename
        if dec is None:
            for run in sorted((p for p in runs.iterdir() if p.is_dir()), reverse=True):
                feats = _read_json(run / "features.json")
                if feats and features_key_from_dict(feats) == filename:
                    dec = _read_json(run / "decision.json")
                    break
        if dec is None:
            continue
        chosen = dec.get("chosen")
        order = (chosen or {}).get("order") or {}
        return {
            "_run_id": key,
            "_symbol": sym,
            "generated_at": dec.get("generated_at"),
            "reference_price": (dec.get("price") or {}).get("micro_close"),
            "read": dec.get("read") or {},
            "chosen": {
                "strategy_id": (chosen or {}).get("strategy_id"),
                "strategy_version": (chosen or {}).get("strategy_version"),
                "direction": order.get("direction"),
                "order": order,
                "result": None,
            } if chosen else None,
        }
    return None


_AUDIT_PROC: dict[str, Any] = {
    "proc": None, "symbol": None, "strategies": None,
    "started_at": None, "output": "", "returncode": None,
}
_AUDIT_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _elapsed_ms(started_at: str | None) -> int | None:
    if not started_at:
        return None
    try:
        start = datetime.fromisoformat(str(started_at).replace("Z", "+00:00"))
        return max(0, int((datetime.now(timezone.utc) - start).total_seconds() * 1000))
    except Exception:  # noqa: BLE001
        return None


def _drain_audit(proc) -> None:
    try:
        for line in proc.stdout:
            with _AUDIT_LOCK:
                _AUDIT_PROC["output"] += line
    except Exception:
        pass
    finally:
        try:
            rc = proc.wait()
            from src.utils.run_log import log_event
            log_event("job", "done", kind="audit", symbol=_AUDIT_PROC.get("symbol"),
                      returncode=rc, elapsed_ms=_elapsed_ms(_AUDIT_PROC.get("started_at")))
        except Exception:  # noqa: BLE001
            pass


@router.post("/audits/run")
def start_audit(symbol: str = Query(""),
                strategies: str = Query("vp_trend,vp_range"),
                force: bool = Query(False)) -> dict[str, Any]:
    """启动新架构 audit（可停止）；若输入指纹未变则跳过，直接返回最新一份。"""
    from fastapi import HTTPException
    from src.pipeline.symbol_config import all_symbols

    with _AUDIT_LOCK:
        proc = _AUDIT_PROC["proc"]
        if proc is not None and proc.poll() is None:
            raise HTTPException(status_code=409, detail="audit already running")
        configured = all_symbols()
        sym = (symbol or "").upper() or (configured[0] if configured else "")
        if not sym:
            raise HTTPException(status_code=400, detail="no symbol configured")
        if not force:
            from src.backtest.audit import is_up_to_date
            names = [n.strip() for n in strategies.split(",") if n.strip()]
            up, latest_run = is_up_to_date(sym, names)
            if up:
                return {"started": False, "up_to_date": True, "symbol": sym,
                        "strategies": strategies, "run_id": latest_run}
        cmd = [sys.executable, "-m", "src.backtest.audit", sym,
               "--strategies", strategies, "--all"]
        proc = subprocess.Popen(cmd, cwd=str(resolve_project_root()), text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        _AUDIT_PROC.update({"proc": proc, "symbol": sym, "strategies": strategies,
                            "started_at": _now_iso(), "output": "", "returncode": None})
        threading.Thread(target=_drain_audit, args=(proc,), daemon=True, name="audit-drain").start()
        from src.utils.run_log import log_event
        log_event("job", "start", kind="audit", symbol=sym, strategies=strategies)
    return {"started": True, "symbol": sym, "strategies": strategies}


def _latest_audit_symbol(configured: list[str]) -> str | None:
    """最近一次 audit（跨 symbol）属于哪个 symbol。"""

    storage = _storage_root()
    best: tuple[float, str] | None = None
    for sym in configured:
        base = storage / sym / "audit"
        if not base.is_dir():
            continue
        for run in base.iterdir():
            f = run / "audit.json"
            if f.is_file():
                mt = f.stat().st_mtime
                if best is None or mt > best[0]:
                    best = (mt, sym)
    return best[1] if best else None


@router.get("/audits/status")
def audit_status() -> dict[str, Any]:
    with _AUDIT_LOCK:
        proc = _AUDIT_PROC["proc"]
        running = proc is not None and proc.poll() is None
        if proc is not None and not running and _AUDIT_PROC["returncode"] is None:
            _AUDIT_PROC["returncode"] = proc.returncode
        state = {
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
    if not running:
        try:
            from src.backtest.audit import is_up_to_date
            from src.pipeline.symbol_config import all_symbols
            configured = all_symbols()
            sym = _AUDIT_PROC["symbol"] or _latest_audit_symbol(configured) or (
                configured[0] if configured else "")
            names = [n.strip() for n in (_AUDIT_PROC["strategies"] or "vp_trend,vp_range").split(",") if n.strip()]
            up, latest = is_up_to_date(sym, names)
            state["up_to_date"] = up
            state["latest_run_id"] = latest
        except Exception:  # noqa: BLE001
            state["up_to_date"] = None
            state["latest_run_id"] = None
    return state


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
    finally:
        try:
            rc = proc.wait()
            from src.utils.run_log import log_event
            log_event("job", "done", kind=_JOB.get("kind"), symbol=_JOB.get("symbol"),
                      returncode=rc, elapsed_ms=_elapsed_ms(_JOB.get("started_at")))
        except Exception:  # noqa: BLE001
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
              strategy: str = Query("vp_trend"), grid: str = Query(""),
              exit_grid: str = Query(""), apply: bool = Query(False)) -> dict[str, Any]:
    """跑 sweep / evolve 子进程（可停止）。"""
    from fastapi import HTTPException
    from src.pipeline.symbol_config import all_symbols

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
        from src.utils.run_log import log_event
        log_event("job", "start", kind=kind, symbol=sym, strategy=strategy)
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

    storage = _storage_root()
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
