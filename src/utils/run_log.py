"""运行日志（可观测）：结构化 JSONL，追加写。

落盘：``<data_root>/logs/app.jsonl``（运行时数据，gitignored）。
每条：``{"ts": ISO, "level": "info|warn|error", "component": "...", "event": "...", ...fields}``

component = stage（数据链路的每一层）+ 运行态：
- ``history``  : raw 同步（start / done；derived_error）
- ``feature``  : 蒸馏（start / done）
- ``read``     : LLM 读盘（call: model/elapsed_ms/macro/micro/fallback；error）
- ``decision`` : 决策（start / done / error）
- ``audit``    : 审计（start / done / outcome / error；pending）
- ``patch``    : 进化（start / done）
- ``live``     : live loop 与订单管理（start/stop/hold/enter/fill/move_sl/partial/exit/entry_timeout/error）
- ``server``   : dashboard 服务生命周期（start: version/commit/data_root/port）
- ``job``      : 后台任务外壳（run/start / run/done: kind/symbol/returncode/elapsed_ms）

level 默认自动推断：event 含 error / returncode≠0 / ok=False → error；
entry_timeout / entry_rejected / fallback → warn；其余 info。

日志写入失败一律吞掉——日志不能影响交易。
"""
from __future__ import annotations

import contextvars
import json
import secrets
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from src.utils.path_utils import data_root

_LOCK = threading.Lock()
_MAX_BYTES = 10 * 1024 * 1024
_BACKUP_COUNT = 10
COMPONENTS = ("history", "observation", "observation_read", "feature", "read", "decision",
              "llm_strategy", "llm_live", "hard_guard", "symbol_lease",
              "llm_outcome_audit", "execution_outcome_audit",
              "execution", "paper", "live", "risk", "audit", "patch", "server", "job", "dashboard", "email")
_WARN_EVENTS = {"entry_timeout", "entry_rejected", "fallback", "derived_error", "skip",
                "size_zero", "broker_rejected", "stale_decision", "halt", "blocked"}
_CTX: contextvars.ContextVar[dict] = contextvars.ContextVar("run_log_ctx", default={})


def new_id(prefix: str = "run") -> str:
    """Short correlation id for logs: run_/flow_/req_YYYYMMDDTHHMMSS_hex."""
    return f"{prefix}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{secrets.token_hex(3)}"


@contextmanager
def log_scope(**fields: Any) -> Iterator[None]:
    """Attach correlation fields (run_id/flow_id/request_id/symbol/...) to every log in scope."""
    token = _CTX.set({**_CTX.get(), **fields})
    try:
        yield
    finally:
        _CTX.reset(token)


def current_context() -> dict:
    return dict(_CTX.get())


def logs_dir() -> Path:
    return data_root() / "logs"


def log_path() -> Path:
    return logs_dir() / "app.jsonl"


def _derive_level(event: str, fields: dict) -> str:
    ev = str(event or "").lower()
    rc = fields.get("returncode")
    if "error" in ev or (rc is not None and rc != 0) or fields.get("ok") is False:
        return "error"
    if ev in _WARN_EVENTS or fields.get("fallback") is True:
        return "warn"
    return "info"


def _rotate_logs(p: Path, backup_count: int = _BACKUP_COUNT) -> None:
    """Rotate ``app.jsonl`` -> ``app.jsonl.1`` .. ``app.jsonl.<backup_count>``."""
    if backup_count <= 0:
        p.unlink(missing_ok=True)
        return
    oldest = p.with_name(f"{p.name}.{backup_count}")
    if oldest.exists():
        oldest.unlink(missing_ok=True)
    for idx in range(backup_count - 1, 0, -1):
        src = p.with_name(f"{p.name}.{idx}")
        if src.exists():
            src.replace(p.with_name(f"{p.name}.{idx + 1}"))
    if p.exists():
        p.replace(p.with_name(f"{p.name}.1"))


def log_event(component: str, event: str, level: Optional[str] = None, **fields: Any) -> None:
    """追加一条日志记录；任何异常都吞掉。``level`` 默认按 event/returncode 推断。

    ``ts`` / ``level`` / ``component`` / ``event`` 是保留字段，不会被 ``fields`` 覆盖
    （要记录决策时间用 ``decision_ts=...``）。
    """
    merged = {**_CTX.get(), **fields}
    extra = {k: v for k, v in merged.items() if k not in ("ts", "level", "component", "event")}
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "level": level or _derive_level(event, fields),
        "component": component,
        "event": event,
        **extra,
    }
    try:
        d = logs_dir()
        d.mkdir(parents=True, exist_ok=True)
        p = log_path()
        line = json.dumps(record, ensure_ascii=False, default=str) + "\n"
        with _LOCK:
            if p.exists() and p.stat().st_size > _MAX_BYTES:
                _rotate_logs(p)
            with p.open("a", encoding="utf-8") as f:
                f.write(line)
    except Exception:  # noqa: BLE001 - logging must never break trading
        pass


def read_logs(component: Optional[str] = None, symbol: Optional[str] = None,
              level: Optional[str] = None, limit: int = 200, *, flow_id: Optional[str] = None,
              run_id: Optional[str] = None, request_id: Optional[str] = None,
              event: Optional[str] = None, q: Optional[str] = None) -> list[dict]:
    """按时间倒序返回最近 N 条（新的在前）；支持 flow/run/request/event/文本过滤。"""
    p = log_path()
    if not p.is_file():
        return []
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except Exception:
        return []
    out: list[dict] = []
    for line in reversed(lines):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if component and rec.get("component") != component:
            continue
        if symbol and str(rec.get("symbol") or "").upper() != symbol.upper():
            continue
        if level and (rec.get("level") or "info") != level:
            continue
        if flow_id and rec.get("flow_id") != flow_id:
            continue
        if run_id and rec.get("run_id") != run_id:
            continue
        if request_id and rec.get("request_id") != request_id:
            continue
        if event and rec.get("event") != event:
            continue
        if q and q.lower() not in json.dumps(rec, ensure_ascii=False).lower():
            continue
        out.append(rec)
        if len(out) >= limit:
            break
    return out


def _log_files_newest_first() -> list[Path]:
    """Return existing `app.jsonl`, `app.jsonl.1` .. `app.jsonl.<_BACKUP_COUNT>` newest first."""
    p = log_path()
    files: list[Path] = []
    if p.is_file():
        files.append(p)
    for idx in range(1, _BACKUP_COUNT + 1):
        cand = p.with_name(f"{p.name}.{idx}")
        if cand.is_file():
            files.append(cand)
    return files


def read_logs_window(
    *,
    window_minutes: int = 1440,
    component: Optional[str] = None,
    symbol: Optional[str] = None,
    level: Optional[str] = None,
    flow_id: Optional[str] = None,
    run_id: Optional[str] = None,
    request_id: Optional[str] = None,
    event: Optional[str] = None,
    q: Optional[str] = None,
    exclude_events: Optional[set[str]] = None,
    offset: int = 0,
    limit: int = 200,
    max_scan_events: int = 120_000,
) -> dict[str, Any]:
    """Scan `app.jsonl` and rotated `.1..N` newest-first within `window_minutes`, stopping early on cutoff.

    Returns paginated filtered `logs` plus exact window KPI & component counts without transferring
    the full window to the browser.
    """
    from datetime import timedelta

    cutoff_ts = (datetime.now(timezone.utc) - timedelta(minutes=max(1, int(window_minutes)))).timestamp()
    sym_u = symbol.upper().strip() if symbol else ""
    lvl = str(level or "").strip().lower()
    q_low = q.lower().strip() if q else ""
    excl = exclude_events or set()

    import os as _os

    files = _log_files_newest_first()
    in_window_total = 0
    errors_in_window = 0
    warns_in_window = 0
    last_ts: Optional[str] = None
    comp_counts: dict[str, int] = {}
    symbols_seen: set[str] = set()
    matched_total = 0
    page: list[dict] = []
    scanned = 0
    truncated = False
    files_scanned = 0
    stop_all = False
    seen_inodes: set[tuple[int, int]] = set()

    for fp in files:
        if stop_all:
            break
        try:
            with fp.open("r", encoding="utf-8", errors="ignore") as fh:
                st = _os.fstat(fh.fileno())
                ino_key = (st.st_dev, st.st_ino)
                if ino_key in seen_inodes:
                    continue
                seen_inodes.add(ino_key)
                lines = fh.read().splitlines()
        except Exception:  # noqa: BLE001
            continue
        files_scanned += 1
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(rec, dict):
                continue
            ts_val = _ts_of(rec)
            if ts_val is None:
                continue
            if ts_val < cutoff_ts:
                if ts_val < cutoff_ts - 60.0:
                    stop_all = True
                    break
                continue
            scanned += 1
            if scanned > max_scan_events:
                truncated = True
                stop_all = True
                break
            if excl and str(rec.get("event") or "") in excl:
                continue
            in_window_total += 1
            if last_ts is None and rec.get("ts"):
                last_ts = str(rec.get("ts"))
            rlvl = str(rec.get("level") or "info").lower()
            if rlvl == "error":
                errors_in_window += 1
            elif rlvl == "warn":
                warns_in_window += 1
            rcomp = str(rec.get("component") or "—")
            comp_counts[rcomp] = comp_counts.get(rcomp, 0) + 1
            rsym = str(rec.get("symbol") or "").upper()
            if rsym and rsym != "ALL":
                symbols_seen.add(rsym)

            if component and rcomp != component:
                continue
            if sym_u and rsym != sym_u:
                continue
            if lvl == "warn+" and rlvl not in ("warn", "error"):
                continue
            if lvl and lvl != "warn+" and rlvl != lvl:
                continue
            if flow_id and str(rec.get("flow_id") or "") != flow_id:
                continue
            if run_id and str(rec.get("run_id") or "") != run_id:
                continue
            if request_id and str(rec.get("request_id") or "") != request_id:
                continue
            if event and str(rec.get("event") or "") != event:
                continue
            if q_low and q_low not in line.lower():
                continue
            if matched_total >= offset and len(page) < limit:
                page.append(rec)
            matched_total += 1

    return {
        "logs": page,
        "total": matched_total,
        "offset": offset,
        "limit": limit,
        "truncated": truncated,
        "files_scanned": files_scanned,
        "last_ts": last_ts,
        "symbols": sorted(symbols_seen),
        "component_counts": comp_counts,
        "window_counts": {
            "total": in_window_total,
            "errors": errors_in_window,
            "warnings": warns_in_window,
        },
    }


def _ts_of(rec: dict) -> Optional[float]:
    try:
        return datetime.fromisoformat(str(rec.get("ts")).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def log_summary(window_minutes: int = 60, logs: Optional[list[dict]] = None) -> dict:
    """滚动窗口内的健康摘要：各组件最近一条 + 窗口计数/错误/LLM 读盘（read）延迟统计。

    ``logs`` 可传入已读的日志（避免重复读文件）。
    """
    now = datetime.now(timezone.utc)
    cutoff = now.timestamp() - window_minutes * 60
    logs = logs if logs is not None else read_logs(limit=5000)
    summary: dict[str, Any] = {
        "now": now.isoformat(),
        "window_minutes": window_minutes,
        "last": {},
        "counts": {},
        "levels": {"info": 0, "warn": 0, "error": 0},
        "errors": 0,
        "warnings": 0,
        "error_samples": [],
        # LLM 读盘（component=read）的延迟/错误统计
        "read": {"calls": 0, "errors": 0, "fallbacks": 0, "avg_ms": None, "max_ms": None},
    }
    llm_ms: list[float] = []
    for rec in logs:
        comp = rec.get("component")
        if comp not in summary["last"]:
            summary["last"][comp] = rec
        t = _ts_of(rec)
        if t is None or t < cutoff:
            continue
        lvl = rec.get("level") or "info"
        summary["counts"][comp] = summary["counts"].get(comp, 0) + 1
        summary["levels"][lvl] = summary["levels"].get(lvl, 0) + 1
        if lvl == "error":
            summary["errors"] += 1
            if len(summary["error_samples"]) < 5:
                summary["error_samples"].append(rec)
        elif lvl == "warn":
            summary["warnings"] += 1
        if comp == "read":
            if rec.get("event") == "call":
                summary["read"]["calls"] += 1
                el = rec.get("elapsed_ms")
                if isinstance(el, (int, float)) and el >= 0:
                    llm_ms.append(float(el))
                if rec.get("fallback"):
                    summary["read"]["fallbacks"] += 1
            elif lvl == "error":
                summary["read"]["errors"] += 1
    if llm_ms:
        summary["read"]["avg_ms"] = round(sum(llm_ms) / len(llm_ms))
        summary["read"]["max_ms"] = round(max(llm_ms))
    return summary
