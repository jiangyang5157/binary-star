"""Dashboard core API — health / logs / gate / sessions / decisions / audits / jobs。

数据源 = 新架构 store：`data/<SYMBOL>/{decision,read,audit,live}/` + `data/logs/app.jsonl`。
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import threading
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from src.utils.path_utils import data_root_rel, resolve_project_root


router = APIRouter(prefix="/api", tags=["Dashboard"])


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
    return data_root_rel()


def _all_symbols() -> list[str]:
    from src.pipeline.symbol_config import all_symbols
    return all_symbols()


@router.get("/health")
def health(data_root: str = Query("")) -> dict[str, Any]:
    """健康：LiveRunner 状态 + 最新决策时间 + symbols。"""
    from src.execution.live_runner import get_runners
    from src.strategies.base import system_version
    from src.store import keys, query
    from src.utils.versioning import get_git_commit, get_project_version

    from src.stages.common import default_strategies

    runners = get_runners()
    running_runners = [r for r in runners.values() if r.running]
    first = running_runners[0] if running_runners else next(iter(runners.values()), None)
    symbols = _all_symbols()
    strategies = default_strategies()
    uptimes = [r.status().get("uptime_seconds") for r in running_runners]
    uptimes = [u for u in uptimes if u is not None]
    started = [r.status().get("started_at") for r in running_runners if r.status().get("started_at")]
    latest_ts = None
    for sym in symbols:
        rows = query.decision_rows(sym)
        if rows:
            ts = rows[-1]["ts"]
            latest_ts = ts if latest_ts is None else max(latest_ts, ts)
    latest_at = keys.iso_of(latest_ts) if latest_ts else None
    from src.pipeline import profile as _profile
    _prof = _profile.active_profile()
    try:
        _decide_min = _profile.decision_interval_minutes(symbols[0] if symbols else None)
    except Exception:  # noqa: BLE001
        _decide_min = 15.0
    return {
        "data_root": _storage_display_root(),
        "version": get_project_version(),
        "system_hash": system_version(),
        "profile": {"id": _prof["id"] or "legacy", "legacy": _prof["legacy"],
                    "micro": _prof["micro"], "macro": _prof["macro"],
                    "decision_interval_minutes": _decide_min,
                    "windows": _prof["windows"], "read_mode": _prof["read_mode"]},
        "commit": get_git_commit(),
        "supported_symbols": symbols,
        "strategies": strategies,
        "daemon": {
            "running": bool(running_runners),
            "pid": None,
            "started_at": min(started) if started else None,
            "uptime_seconds": max(uptimes) if uptimes else None,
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
            "interval_minutes": _decide_min,
        },
    }


@router.get("/logs")
def logs(component: str = Query(""), symbol: str = Query(""),
         limit: int = Query(200, ge=1, le=5000),
         window: int = Query(1440, ge=1, le=525600),
         flow_id: str = Query(""), run_id: str = Query(""), request_id: str = Query(""),
         event: str = Query(""), q: str = Query("")) -> dict[str, Any]:
    """运行日志（data/logs/app.jsonl 的 tail，新的在前）+ 健康摘要（window = 统计窗口分钟，默认 24h）。

    ``summary`` 统计的是 ``read_logs(limit=5000)`` 的最近 5000 条；Logs 页整页拉 ``limit=5000`` 并在本地做
    时间窗/level/组件/搜索过滤 → 卡片计数（error/warn/read 等）与事件流行数同源一致（之前页拉 1000、summary 用 5000，
    点 error 卡只看最近 1000 行 → 显示 0）。
    """
    from src.execution.live_loop import live_status
    from src.utils.run_log import COMPONENTS, log_summary, read_logs

    sessions = live_status()
    all_logs = read_logs(limit=5000)
    summary = log_summary(logs=all_logs, window_minutes=window)
    logs_out = all_logs
    if component:
        logs_out = [r for r in logs_out if r.get("component") == component]
    if symbol:
        logs_out = [r for r in logs_out if str(r.get("symbol") or "").upper() == symbol.upper()]
    for _k, _v in (("flow_id", flow_id), ("run_id", run_id), ("request_id", request_id),
                   ("event", event)):
        if _v:
            logs_out = [r for r in logs_out if str(r.get(_k) or "") == _v]
    if q:
        logs_out = [r for r in logs_out if q.lower() in json.dumps(r, ensure_ascii=False).lower()]
    return {
        "logs": logs_out[:limit],
        "summary": summary,
        "components": list(COMPONENTS),
        "live": {
            "running": sorted(sym for sym, x in sessions.items() if x.get("running")),
            "stopping": sorted(sym for sym, x in sessions.items() if x.get("stopping")),
            "sessions": len(sessions), "dry_run": False, "source": "live_loop",
        },
    }


@router.get("/gate")
def gate(data_root: str = Query("")) -> dict[str, Any]:
    """每个 symbol 的最新决策 + 持仓（Live gate board）。"""
    from src.execution.live_runner import get_runners
    from src.store import query

    live_runners = get_runners()
    symbols: list[dict[str, Any]] = []
    for sym in _all_symbols():
        rows = query.decision_rows(sym)
        row = rows[-1] if rows else None
        loop = query.live_state(sym)
        pos = loop.get("position") or {}
        pos_status = pos.get("status")
        pending = pos_status == "pending"
        read = (row or {}).get("read") or {}
        chosen = (row or {}).get("chosen")
        dkey = (row or {}).get("key")
        from src.store.io import read_jsonl
        from src.store.paths import trades_path

        live_trades = read_jsonl(trades_path(sym))
        live_trades.sort(key=lambda t: str(t.get("closed_at") or ""))
        last_trade = None
        if live_trades:
            t = live_trades[-1]
            last_trade = {k: t.get(k) for k in
                          ("closed_at", "decision_key", "strategy_id", "direction",
                           "entry", "exit_price", "pnl_r", "exit_reason", "qty", "dry_run")}
        pos_meta = pos.get("meta") or {}
        symbols.append({
            "symbol": sym,
            "price": loop.get("price") or (row or {}).get("reference_price"),
            "macro": read.get("macro"),
            "micro": read.get("micro"),
            "confidence": read.get("macro_confidence"),
            "reasoning": read.get("reasoning"),
            "actions": (row or {}).get("actions") or [],
            "chosen": chosen,
            "run_id": dkey,
            "key": dkey,
            "generated_at": (row or {}).get("observed_at"),
            "status": (row or {}).get("status"),
            "kind": (row or {}).get("kind"),
            "result": (row or {}).get("result"),
            "last_trade": last_trade,
            "loop_running": bool(live_runners.get(sym, None) and live_runners[sym].running),
            "loop_updated_at": loop.get("updated_at"),
            "loop_events": (loop.get("events") or [])[-6:],
            "loop_error": loop.get("error") or "",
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
                "strategy_id": pos_meta.get("strategy_id"),
                "decision_key": pos_meta.get("decision_key"),
                "decision_ts": pos_meta.get("decision_ts"),
            },
        })
    return {"pulse_at": None, "symbols": symbols, "all_sources": []}


def _rr_of(order: dict) -> float | None:
    rr = order.get("rr")
    if rr is not None:
        return rr
    entry, sl, tp = order.get("entry"), order.get("sl"), order.get("tp")
    if entry is None or sl is None or tp is None:
        return None
    risk = abs(float(entry) - float(sl))
    return round(abs(float(tp) - float(entry)) / risk, 4) if risk > 0 else None


def _dataset_rows() -> list[dict[str, Any]]:
    """所有标的的决策行（每个 ts 的最新 decision + read + audit），按 ts 倒序。"""
    from src.store import query

    rows: list[dict[str, Any]] = []
    for sym in _all_symbols():
        rows.extend(query.decision_rows(sym))
    rows.sort(key=lambda r: int(r.get("ts") or 0), reverse=True)
    return rows


def _run_summary(row: dict[str, Any]) -> dict[str, Any]:
    read = row.get("read") or {}
    chosen = row.get("chosen") or {}
    order = chosen.get("order") or {}
    result = row.get("result") or {}
    return {
        "filename": row.get("key"),
        "symbol": row["symbol"],
        "source": "grid",
        "observed_at": row.get("observed_at"),
        "opinion": order.get("direction") or "NEUTRAL",
        "confidence": read.get("macro_confidence"),
        "entry": order.get("entry"),
        "take_profit": order.get("tp"),
        "stop_loss": order.get("sl"),
        "rr": _rr_of(order),
        "verdict": "TRADED" if chosen else "HOLD",
        "template": chosen.get("strategy_id") or "—",
        "macro": read.get("macro"),
        "micro": read.get("micro"),
        "strategy": chosen.get("strategy_id"),
        "result": result.get("exit_reason"),
        "pnl_r": result.get("pnl_r"),
        "status": row.get("status"),
        "kind": row.get("kind"),             # hold | tp | sl | no_fill | open
    }


def _rows_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"total": len(rows), "hold": 0, "tp": 0, "sl": 0, "no_fill": 0,
                           "open": 0, "orders": 0, "resolved": 0, "closed": 0, "wins": 0,
                           "win_rate": None, "net_r": None}
    for r in rows:
        k = r.get("kind") or "hold"
        out[k] = out.get(k, 0) + 1
        if k != "hold":
            out["orders"] += 1
        if k in ("tp", "sl", "no_fill"):
            out["resolved"] += 1
    closed = [r for r in rows if r.get("kind") in ("tp", "sl") and r.get("pnl_r") is not None]
    wins = [r for r in closed if r.get("kind") == "tp"]
    out["closed"] = len(closed)
    out["wins"] = len(wins)
    if closed:
        out["win_rate"] = round(len(wins) / len(closed) * 100, 1)
        out["net_r"] = round(sum(float(r["pnl_r"]) for r in closed), 3)
    return out


@router.get("/sessions")
def sessions(
    data_root: str = Query(""),
    limit: int = Query(10, ge=1, le=200),
    offset: int = Query(0, ge=0),
    symbol: str = Query(""),
    result: str = Query(""),
    strategy: str = Query(""),
    direction: str = Query(""),
    q: str = Query(""),
) -> dict[str, Any]:
    """决策列表（服务端过滤 + 统计 + 分页）。

    result: tp | sl | no_fill | open | hold；direction: LONG | SHORT | NEUTRAL；q: key/时间/策略。
    """
    rows = _dataset_rows()
    if symbol:
        sym = symbol.upper()
        rows = [r for r in rows if r["symbol"] == sym]
    res = (result or "").strip().lower()
    if res:
        rows = [r for r in rows if (r.get("kind") or "hold") == res]
    if strategy:
        rows = [r for r in rows if (r.get("strategy") or "") == strategy]
    if direction:
        d = direction.upper()
        rows = [r for r in rows if ((r.get("chosen") or {}).get("direction") or "NEUTRAL") == d]
    qq = (q or "").strip().lower()
    if qq:
        rows = [r for r in rows
                if qq in str(r.get("key") or "").lower()
                or qq in str(r.get("observed_at") or "").lower()
                or qq in str(r.get("strategy") or "").lower()
                or qq in str((r.get("read") or {}).get("macro") or "").lower()]
    total = len(rows)
    page = rows[offset:offset + limit]
    return {
        "sessions": [_run_summary(r) for r in page],
        "total": total,
        "offset": offset,
        "limit": limit,
        "has_more": offset + limit < total,
        "summary": _rows_summary(rows),
    }


@router.get("/pulse-history")
def pulse_history(
    data_root: str = Query(""),
    limit: int = Query(60, ge=1, le=200),
) -> dict[str, Any]:
    """决策历史序列（按 symbol），供 Live 页 sparkline。"""
    rows = _dataset_rows()[:limit]
    series: dict[str, list[dict[str, Any]]] = {}
    for row in reversed(rows):
        read = row.get("read") or {}
        series.setdefault(row["symbol"], []).append({
            "at": row.get("observed_at"),
            "confluence_score": row.get("rr"),
            "threshold": None,
            "direction": read.get("micro") or "",
        })
    return {"series": series}


# ── 优雅退出：Ctrl-C/ SIGTERM 时让 SSE 立即收尾、并终止在跑的子任务 ──────
# 没有这个：SSE 长连接不会自己结束 → uvicorn 等 timeout_graceful_shutdown 后强制取消 →
# 打印 "Cancel N running task(s), timeout graceful shutdown exceeded" + CancelledError traceback
# （进程其实正常退出；纯日志噪音）。server.py 的 _GracefulServer.handle_exit 会先调 request_shutdown()。
_STREAM_SHUTDOWN: asyncio.Event | None = None


def _shutdown_event() -> asyncio.Event:
    global _STREAM_SHUTDOWN
    if _STREAM_SHUTDOWN is None:
        _STREAM_SHUTDOWN = asyncio.Event()
    return _STREAM_SHUTDOWN


def request_shutdown() -> None:
    """服务退出时调用（信号处理器里，尽量短、不加锁）：唤醒 SSE 收尾 + terminate 在跑的 job/audit 子进程。

    已落盘的 read/decision/audit 全部保留；重启后重新点「计算/审计」只补缺。
    """
    try:
        _shutdown_event().set()
    except Exception:  # noqa: BLE001
        pass
    try:
        from src.utils.run_log import log_event
    except Exception:  # noqa: BLE001
        log_event = None  # type: ignore[assignment]
    for key, box in (("job", _JOB), ("audit", _AUDIT_PROC)):
        try:
            proc = box.get("proc")
            if proc is None or proc.poll() is not None:
                continue
            proc.terminate()
            try:
                proc.wait(timeout=1.0)
            except Exception:  # noqa: BLE001 - 超时就让进程自己收尾
                pass
            if log_event is not None:
                log_event("job", "done", kind=box.get("kind") or key, symbol=box.get("symbol"),
                          returncode=-15, stopped=True)
        except Exception:  # noqa: BLE001 - 退出路径绝不抛
            pass


@router.get("/stream")
async def stream(
    interval: float = Query(2.0, ge=0.5, le=30.0),
    max_events: int | None = Query(None, ge=1, le=1000),
) -> StreamingResponse:
    """SSE: pushes {health, gate} snapshots for the shell.

    服务退出（``request_shutdown``）时立即 return → 连接正常关闭，uvicorn 不会超时强杀。
    """

    async def generator():
        sent = 0
        sd = _shutdown_event()
        try:
            while True:
                if sd.is_set():
                    return
                # health/gate 是同步重活（读产物/聚合）；放到线程池并行跑，别在 async 生成器里阻塞事件循环
                # （以前每 2s 同步跑 ~1s，页面所有请求都排队 → 首屏慢）。
                h, g = await asyncio.gather(asyncio.to_thread(health, ""), asyncio.to_thread(gate, ""))
                payload = {"health": h, "gate": g}
                yield "event: state\ndata: " + json.dumps(payload, default=str) + "\n\n"
                sent += 1
                if max_events is not None and sent >= max_events:
                    return
                # 等 interval 秒，或退出信号（立即收尾）
                try:
                    await asyncio.wait_for(sd.wait(), timeout=interval)
                    return
                except asyncio.TimeoutError:
                    continue
        except asyncio.CancelledError:
            return

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/decisions/{filename}")
def decision_detail(filename: str) -> dict[str, Any]:
    """决策详情（filename = decision key）：read + actions + chosen + audit 结果。"""
    from fastapi import HTTPException
    from src.store import query

    detail = query.decision_detail(filename)
    if detail is None:
        raise HTTPException(status_code=404, detail="decision not found")
    return detail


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
                force: bool = Query(False),
                decision_key: str = Query(""),
                ts_from: str = Query(""), ts_to: str = Query("")) -> dict[str, Any]:
    """启动 audit（可停止）；本地可定的结果都已审计 → 跳过。

    ``decision_key`` 非空 = 只重跑这一个决策（同步，必要时补 forward raw；返回 status/written）。
    ``ts_from/ts_to`` 非空 = 只审计该范围（回测窗口）。
    """
    from fastapi import HTTPException
    from src.store import query

    with _AUDIT_LOCK:
        proc = _AUDIT_PROC["proc"]
        if proc is not None and proc.poll() is None:
            raise HTTPException(status_code=409, detail="audit already running")
        sym = (symbol or "").upper() or (_all_symbols()[0] if _all_symbols() else "")
        if not sym:
            raise HTTPException(status_code=400, detail="no symbol configured")
        if decision_key:
            from src.pipeline.data import load_system_config
            from src.stages.audit import audit_decision
            from src.store import artifacts

            cfg = load_system_config()
            dec = next((d for d in artifacts.list_artifacts("decision", sym, cfg)
                        if d.get("key") == decision_key), None)
            if dec is None:
                raise HTTPException(status_code=404, detail="decision not found")
            try:
                res = audit_decision(sym, dec, cfg, ensure=True, log=True)
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(status_code=502, detail=f"audit failed: {exc}")
            from src.utils.run_log import log_event
            log_event("job", "done", kind="audit", symbol=sym, decision_key=decision_key,
                      status=res.get("status"), returncode=0)
            return {"started": False, "up_to_date": res.get("status") in ("resolved", "hold"),
                    "status": res.get("status"), "written": bool(res.get("written")),
                    "symbol": sym, "decision_key": decision_key, "key": res.get("key")}
        rng = bool((ts_from or "").strip() or (ts_to or "").strip())
        if not force and not rng:
            pending = query.audit_pending(sym)
            if pending == 0:
                from src.store import keys, query as q
                rows = [r for r in q.decision_rows(sym) if r.get("audit")]
                latest = keys.ts_name(rows[-1]["ts"]) if rows else ""
                return {"started": False, "up_to_date": True, "symbol": sym,
                        "strategies": strategies, "run_id": latest}
        cmd = [sys.executable, "-m", "src.stages.audit", sym]
        if rng:
            if (ts_from or "").strip():
                cmd += ["--from", ts_from.strip()]
            if (ts_to or "").strip():
                cmd += ["--to", ts_to.strip()]
        else:
            cmd += ["--all"]
        proc = subprocess.Popen(cmd, cwd=str(resolve_project_root()), text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        _AUDIT_PROC.update({"proc": proc, "symbol": sym, "strategies": strategies,
                            "ts_from": (ts_from or "").strip(), "ts_to": (ts_to or "").strip(),
                            "started_at": _now_iso(), "output": "", "returncode": None})
        threading.Thread(target=_drain_audit, args=(proc,), daemon=True, name="audit-drain").start()
        from src.utils.run_log import log_event
        log_event("job", "start", kind="audit", symbol=sym, strategies=strategies)
    return {"started": True, "symbol": sym, "strategies": strategies}


def _audit_progress(symbol: str) -> dict[str, Any]:
    """audit 覆盖：decisions / hold / orders / resolved / pending（可定未审计）/ open（未定）
    + 结果分布（tp/sl/no_fill/open/hold）+ 当前 exit policy hash（audit key 的一部分）。"""
    from collections import Counter

    from src.store import keys, query

    rows = query.decision_rows(symbol)
    orders = [r for r in rows if r.get("chosen")]
    resolved = [r for r in orders if r.get("audit")]
    pending = query.audit_pending(symbol)
    kinds = Counter(r.get("kind") or "hold" for r in rows)
    return {
        "decisions": len(rows), "hold": len(rows) - len(orders), "orders": len(orders),
        "resolved": len(resolved), "pending": pending,
        "open": max(0, len(orders) - len(resolved) - pending),
        "total": len(orders),
        "kinds": {k: kinds.get(k, 0) for k in ("tp", "sl", "no_fill", "open", "hold")},
        "policy_hash": keys.exit_policy_hash(symbol),
        "latest_ts": keys_ts(rows[-1]["ts"]) if rows else None,
        "latest_audit_ts": keys_ts(resolved[-1]["ts"]) if resolved else None,
    }


def keys_ts(ts: int) -> str:
    from src.store import keys
    return keys.ts_name(ts)


@router.get("/audits/status")
def audit_status(symbol: str = Query("")) -> dict[str, Any]:
    """audit 状态 + 覆盖（decisions/hold/orders/resolved/pending/open）+ up_to_date。"""
    with _AUDIT_LOCK:
        proc = _AUDIT_PROC["proc"]
        running = proc is not None and proc.poll() is None
        if proc is not None and not running and _AUDIT_PROC["returncode"] is None:
            _AUDIT_PROC["returncode"] = proc.returncode
        state: dict[str, Any] = {
            "running": running,
            "symbol": _AUDIT_PROC["symbol"],
            "strategies": _AUDIT_PROC["strategies"],
            "ts_from": _AUDIT_PROC.get("ts_from", ""),
            "ts_to": _AUDIT_PROC.get("ts_to", ""),
            "returncode": _AUDIT_PROC["returncode"],
            "started_at": _AUDIT_PROC["started_at"],
            "output": _AUDIT_PROC["output"][-4000:],
        }
    sym = (symbol or "").upper() or _AUDIT_PROC["symbol"] or (
        _all_symbols()[0] if _all_symbols() else "")
    state["symbol"] = state["symbol"] or sym
    if not running:
        try:
            prog = _audit_progress(sym) if sym else {
                "decisions": 0, "hold": 0, "orders": 0, "resolved": 0, "pending": 0, "open": 0,
                "total": 0, "latest_ts": None, "latest_audit_ts": None}
            state.update(prog)
            state.update({
                "audited": prog["resolved"], "done": prog["resolved"],
                "up_to_date": prog["pending"] == 0,
                "latest_run_id": prog["latest_audit_ts"] or prog["latest_ts"] or "",
            })
        except Exception:  # noqa: BLE001
            state.update({"up_to_date": None, "latest_run_id": None, "audited": 0, "done": 0,
                          "total": 0, "pending": 0})
    return state


@router.post("/audits/stop")
def stop_audit() -> dict[str, Any]:
    with _AUDIT_LOCK:
        proc = _AUDIT_PROC["proc"]
        if proc is not None and proc.poll() is None:
            proc.kill()
    return {"running": False}


# ── 通用 job runner（evolve / patch，子进程可停）──────────────────
_JOB: dict[str, Any] = {"proc": None, "kind": None, "symbol": None, "cmd": None,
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
             apply: bool, ts_from: str = "", ts_to: str = "",
             step: int = 0, strategies: str = "", audit: bool = False,
             mode: str = "grid", min_fills: int = 0, min_fills_test: int = 0,
             include_grid: bool = False, single_strategy: str = "") -> list[str]:
    """子进程命令：history（拉 raw）/ run（批量 1→4）/ evolve|patch（网格或 LLM 提议 + 本地核对）。"""
    if kind == "history":
        cmd = [sys.executable, "-m", "src.stages.history", symbol]
        if ts_from:
            cmd += ["--from", ts_from]
        if ts_to:
            cmd += ["--to", ts_to]
        return cmd
    if kind == "run":
        cmd = [sys.executable, "-m", "src.stages.run", symbol, "--progress"]
        if ts_from:
            cmd += ["--from", ts_from]
        if ts_to:
            cmd += ["--to", ts_to]
        if step:
            cmd += ["--step", str(int(step))]
        if single_strategy:
            cmd += ["--strategy", single_strategy]
        elif strategies:
            if "," in strategies:
                raise ValueError("单策略 run：不再支持 --strategies 多值，请传 single_strategy/strategy")
            cmd += ["--strategy", strategies]
        if audit:
            cmd += ["--audit"]
        return cmd
    cmd = [sys.executable, "-m", "src.stages.patch", symbol, "--strategy", strategy]
    if ts_from or ts_to:
        if ts_from:
            cmd += ["--from", ts_from]
        if ts_to:
            cmd += ["--to", ts_to]
    else:
        cmd += ["--all"]
    if grid:
        cmd += ["--grid", grid]
    if exit_grid:
        cmd += ["--exit-grid", exit_grid]
    if mode == "llm":
        cmd += ["--llm-propose"]
        if include_grid:
            cmd += ["--eval-grid"]   # 空网格由 patch 校验报错（不静默忽略）
    if int(min_fills or 0) > 0:
        cmd += ["--min-fills", str(int(min_fills))]
    if int(min_fills_test or 0) > 0:
        cmd += ["--min-fills-test", str(int(min_fills_test))]
    if apply:
        cmd += ["--apply"]
    return cmd


@router.post("/jobs/run")
def start_job(kind: str = Query(...), symbol: str = Query(""),
              strategy: str = Query("vp_trend"), grid: str = Query(""),
              exit_grid: str = Query(""), apply: bool = Query(False),
              ts_from: str = Query(""), ts_to: str = Query(""),
              step: int = Query(0), strategies: str = Query(""),
              strategy_single: str = Query("", alias="single_strategy"),
              audit: bool = Query(False), mode: str = Query("grid"),
              min_fills: int = Query(0), min_fills_test: int = Query(0),
              include_grid: bool = Query(False)) -> dict[str, Any]:
    """跑子进程（可停止）：history（拉 raw）/ run（批量到决策）/ evolve|patch（网格或 LLM 提议 + 本地核对）。

    evolve 只出报告、不写回；写回走 ``POST /api/patches/{symbol}/{run_id}/apply``。
    """
    from fastapi import HTTPException

    if kind not in ("evolve", "patch", "history", "run"):
        raise HTTPException(status_code=400, detail="kind must be evolve|patch|history|run")
    with _JOB_LOCK:
        proc = _JOB["proc"]
        if proc is not None and proc.poll() is None:
            raise HTTPException(status_code=409, detail="job already running")
        sym = (symbol or "").upper() or (_all_symbols()[0] if _all_symbols() else "")
        if not sym:
            raise HTTPException(status_code=400, detail="no symbol")
        step_n = int(step or 0)
        if kind == "run" and step_n > 0:
            try:
                from src.pipeline.data import load_system_config
                from src.store import artifacts, manifest
                from src.store.io import write_json
                from src.store.paths import manifest_path

                cfg0 = load_system_config()
                if not artifacts.list_artifacts("decision", sym, cfg0):
                    m = manifest.ensure_manifest(sym, cfg0)
                    if int(m.get("default_grid_step") or 0) != step_n:
                        m["default_grid_step"] = step_n
                        write_json(manifest_path(sym, cfg0), m)
            except Exception:  # noqa: BLE001 - 写 manifest 失败不阻断任务
                pass
        if mode not in ("grid", "llm"):
            raise HTTPException(status_code=400, detail="mode must be grid|llm")
        cmd = _job_cmd(kind, sym, strategy, grid, exit_grid, apply,
                       (ts_from or "").strip(), (ts_to or "").strip(),
                       step_n, (strategies or "").strip(), bool(audit),
                       mode, int(min_fills or 0), int(min_fills_test or 0),
                       bool(include_grid), (strategy_single or "").strip())
        proc = subprocess.Popen(cmd, cwd=str(resolve_project_root()), text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        _JOB.update({"proc": proc, "kind": kind, "symbol": sym, "cmd": " ".join(cmd),
                     "started_at": _now_iso(), "output": "", "returncode": None})
        threading.Thread(target=_drain_job, args=(proc,), daemon=True, name=f"job-{kind}").start()
        from src.utils.run_log import log_event
        log_event("job", "start", kind=kind, symbol=sym,
                  strategy=strategy if kind in ("evolve", "patch") else None)
    return {"started": True, "kind": kind, "symbol": sym,
            "strategy": strategy if kind in ("evolve", "patch") else None}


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
            "symbol": _JOB.get("symbol"),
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
