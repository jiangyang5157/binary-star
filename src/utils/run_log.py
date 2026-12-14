"""运行日志（可观测）：结构化 JSONL，追加写。

落盘：``<data_root>/logs/app.jsonl``（运行时数据，gitignored）。
每条：``{"ts": ISO, "component": "live|llm|job|server", "event": "...", ...fields}``

- live   : start / stop / hold / enter / exit / move_sl / partial / error
- llm    : call（model、elapsed_ms、macro、micro、fallback）/ error
- job    : start / done（kind、symbol、returncode）
- server : start

日志写入失败一律吞掉——日志不能影响交易。
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.utils.path_utils import data_root

_LOCK = threading.Lock()
_MAX_BYTES = 10 * 1024 * 1024


def logs_dir() -> Path:
    return data_root() / "logs"


def log_path() -> Path:
    return logs_dir() / "app.jsonl"


def log_event(component: str, event: str, **fields: Any) -> None:
    """追加一条日志记录；任何异常都吞掉。"""
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "component": component,
        "event": event,
        **fields,
    }
    try:
        d = logs_dir()
        d.mkdir(parents=True, exist_ok=True)
        p = log_path()
        line = json.dumps(record, ensure_ascii=False, default=str) + "\n"
        with _LOCK:
            if p.exists() and p.stat().st_size > _MAX_BYTES:
                p.replace(p.with_name("app.jsonl.1"))
            with p.open("a", encoding="utf-8") as f:
                f.write(line)
    except Exception:  # noqa: BLE001 - logging must never break trading
        pass


def read_logs(component: Optional[str] = None, symbol: Optional[str] = None,
              limit: int = 200) -> list[dict]:
    """按时间倒序返回最近 N 条（新的在前）。"""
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
        out.append(rec)
        if len(out) >= limit:
            break
    return out


def log_summary(window_minutes: int = 60) -> dict:
    """滚动窗口内的健康摘要：各组件最近一条 + 该窗口内错误数。"""
    now = datetime.now(timezone.utc)
    cutoff = now.timestamp() - window_minutes * 60
    logs = read_logs(limit=5000)
    summary: dict[str, Any] = {
        "now": now.isoformat(),
        "window_minutes": window_minutes,
        "last": {},
        "errors": 0,
        "error_samples": [],
    }
    for rec in logs:
        comp = rec.get("component")
        if comp not in summary["last"]:
            summary["last"][comp] = rec
        if "error" in str(rec.get("event") or "").lower():
            try:
                t = datetime.fromisoformat(str(rec.get("ts")).replace("Z", "+00:00")).timestamp()
            except Exception:
                t = None
            if t is not None and t >= cutoff:
                summary["errors"] += 1
                if len(summary["error_samples"]) < 5:
                    summary["error_samples"].append(rec)
    return summary
