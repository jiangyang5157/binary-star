"""极薄的 JSON / JSONL IO 工具（原子写、append）。"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, obj: Any) -> None:
    """原子写（tmp + replace），缩进 2，末尾换行。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False, indent=2, default=str))
            f.write("\n")
        os.replace(tmp, p)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except Exception:
            pass


def read_jsonl(path: Path) -> List[dict]:
    p = Path(path)
    if not p.is_file():
        return []
    out: List[dict] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def append_jsonl(path: Path, records: Iterable[dict]) -> int:
    """追加若干行（单次打开写入；非空文件若末字节非换行则自动补换行）。返回写入条数。"""
    rows = list(records)
    if not rows:
        return 0
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    need_nl = False
    if p.is_file() and p.stat().st_size > 0:
        with p.open("rb") as rf:
            rf.seek(-1, os.SEEK_END)
            need_nl = rf.read(1) != b"\n"
    with p.open("a", encoding="utf-8") as f:
        if need_nl:
            f.write("\n")
        for rec in rows:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    return len(rows)


def first_jsonl_record(path: Path) -> Any:
    """O(1) 读取 JSONL 首条合法 JSON 对象（不加载整文件）。"""
    p = Path(path)
    if not p.is_file():
        return None
    try:
        with p.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s:
                    continue
                try:
                    rec = json.loads(s)
                    if isinstance(rec, dict):
                        return rec
                except Exception:
                    continue
    except Exception:
        return None
    return None


def last_jsonl_record(path: Path) -> Any:
    """O(1) 从文件尾部 seek 读取末条合法 JSON 对象（不加载整文件）。"""
    p = Path(path)
    if not p.is_file():
        return None
    try:
        size = p.stat().st_size
        if size <= 0:
            return None
        chunk_size = min(size, 16_384)
        with p.open("rb") as f:
            while True:
                offset = max(0, size - chunk_size)
                f.seek(offset)
                raw = f.read(size - offset)
                lines = raw.splitlines()
                # Skip potentially truncated first line unless offset == 0
                scan = lines if offset == 0 else lines[1:]
                for raw_line in reversed(scan):
                    s = raw_line.strip()
                    if not s:
                        continue
                    try:
                        rec = json.loads(s.decode("utf-8"))
                        if isinstance(rec, dict):
                            return rec
                    except Exception:
                        continue
                if offset == 0:
                    return None
                chunk_size = min(size, chunk_size * 4)
    except Exception:
        return None


def count_jsonl_lines(path: Path) -> int:
    """快速统计 JSONL 非空记录行数（二进制分块扫描，避免全量 json.loads）。"""
    p = Path(path)
    if not p.is_file():
        return 0
    size = p.stat().st_size
    if size == 0:
        return 0
    nl = 0
    last_byte = b"\n"
    with p.open("rb") as f:
        while True:
            buf = f.read(1_048_576)
            if not buf:
                break
            nl += buf.count(b"\n")
            last_byte = buf[-1:]
    return nl if last_byte == b"\n" else nl + 1


_TAIL_SEEK_THRESHOLD = 262_144  # 256 KB: small files use exact full read


def read_jsonl_since(path: Path, ts_key: str, min_ts: int) -> List[dict]:
    """读取 JSONL 中 ``ts_key >= min_ts`` 的记录；大文件从尾部指数扩窗 seek，避免全量解析。"""
    p = Path(path)
    if not p.is_file():
        return []
    size = p.stat().st_size
    if size == 0:
        return []
    if size <= _TAIL_SEEK_THRESHOLD:
        return [r for r in read_jsonl(p) if int(r.get(ts_key, 0) or 0) >= int(min_ts)]

    chunk_size = 131_072
    with p.open("rb") as f:
        while True:
            offset = max(0, size - chunk_size)
            f.seek(offset)
            raw = f.read(size - offset)
            lines = raw.splitlines()
            scan = lines if offset == 0 else lines[1:]
            parsed: List[dict] = []
            for raw_line in scan:
                s = raw_line.strip()
                if not s:
                    continue
                try:
                    rec = json.loads(s.decode("utf-8"))
                    if isinstance(rec, dict):
                        parsed.append(rec)
                except Exception:
                    continue
            if offset == 0:
                return [r for r in parsed if int(r.get(ts_key, 0) or 0) >= int(min_ts)]
            if parsed:
                first_ts = int(parsed[0].get(ts_key, 0) or 0)
                if first_ts < int(min_ts):
                    # Verify monotonic tail; fall back to full read if unsorted file encountered
                    prev = first_ts
                    monotonic = True
                    for r in parsed[1:]:
                        cur = int(r.get(ts_key, 0) or 0)
                        if cur < prev:
                            monotonic = False
                            break
                        prev = cur
                    if monotonic:
                        return [r for r in parsed if int(r.get(ts_key, 0) or 0) >= int(min_ts)]
                    return [r for r in read_jsonl(p) if int(r.get(ts_key, 0) or 0) >= int(min_ts)]
            chunk_size = min(size, chunk_size * 2)


def read_jsonl_tail_before(path: Path, ts_key: str, end_ms: int, limit: int) -> List[dict]:
    """读取 ``ts_key <= end_ms`` 的最后 ``limit`` 条有序记录；大文件优先尾部 seek。"""
    p = Path(path)
    if not p.is_file() or limit <= 0:
        return []
    size = p.stat().st_size
    if size == 0:
        return []
    if size <= _TAIL_SEEK_THRESHOLD:
        rows = [r for r in read_jsonl(p) if int(r.get(ts_key, 0) or 0) <= int(end_ms)]
        rows.sort(key=lambda r: int(r.get(ts_key, 0) or 0))
        return rows[-limit:]

    chunk_size = 131_072
    with p.open("rb") as f:
        while True:
            offset = max(0, size - chunk_size)
            f.seek(offset)
            raw = f.read(size - offset)
            lines = raw.splitlines()
            scan = lines if offset == 0 else lines[1:]
            parsed: List[dict] = []
            for raw_line in scan:
                s = raw_line.strip()
                if not s:
                    continue
                try:
                    rec = json.loads(s.decode("utf-8"))
                    if isinstance(rec, dict):
                        parsed.append(rec)
                except Exception:
                    continue
            if offset == 0:
                rows = [r for r in parsed if int(r.get(ts_key, 0) or 0) <= int(end_ms)]
                rows.sort(key=lambda r: int(r.get(ts_key, 0) or 0))
                return rows[-limit:]
            if parsed:
                monotonic = True
                prev = int(parsed[0].get(ts_key, 0) or 0)
                for r in parsed[1:]:
                    cur = int(r.get(ts_key, 0) or 0)
                    if cur < prev:
                        monotonic = False
                        break
                    prev = cur
                if not monotonic:
                    rows = [r for r in read_jsonl(p) if int(r.get(ts_key, 0) or 0) <= int(end_ms)]
                    rows.sort(key=lambda r: int(r.get(ts_key, 0) or 0))
                    return rows[-limit:]
                eligible = [r for r in parsed if int(r.get(ts_key, 0) or 0) <= int(end_ms)]
                if len(eligible) >= limit and int(parsed[0].get(ts_key, 0) or 0) < int(eligible[-limit].get(ts_key, 0) or 0):
                    return eligible[-limit:]
            chunk_size = min(size, chunk_size * 2)


def write_jsonl(path: Path, records: Iterable[dict]) -> int:
    """覆盖写 JSONL（用于合并后的 history）。"""
    rows = list(records)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for rec in rows:
                f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        os.replace(tmp, p)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except Exception:
            pass
    return len(rows)


def ensure_dir(path: Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


# ── Incremental per-file (mtime_ns, size) JSON directory cache ──────
_JSON_DIR_LOCK = threading.Lock()
# dir_key -> {filename: (mtime_ns, size, parsed_dict_or_none)}
_JSON_DIR_CACHE: Dict[str, Dict[str, Tuple[int, int, Optional[dict]]]] = {}


def clear_json_dir_cache(directory: Optional[Path] = None) -> None:
    """Clear cached JSON directory snapshots (all dirs, or one specific dir)."""
    with _JSON_DIR_LOCK:
        if directory is None:
            _JSON_DIR_CACHE.clear()
        else:
            _JSON_DIR_CACHE.pop(str(Path(directory).resolve()), None)


def scan_json_dir(directory: Path) -> List[Tuple[str, dict]]:
    """Incrementally scan ``*.json`` dict records in ``directory`` (sorted by filename).

    Uses ``os.scandir()`` metadata ``(st_mtime_ns, st_size)`` so unchanged files are
    served straight from memory and only newly added or modified files are parsed.
    Deleted files are evicted automatically, and each returned dict is a shallow copy
    so callers adding top-level keys (e.g. ``_file``) never mutate cached objects.
    """
    d = Path(directory)
    try:
        dir_key = str(d.resolve())
    except OSError:
        dir_key = str(d)
    if not d.is_dir():
        with _JSON_DIR_LOCK:
            _JSON_DIR_CACHE.pop(dir_key, None)
        return []

    live_meta: Dict[str, Tuple[int, int, str]] = {}
    try:
        with os.scandir(d) as it:
            for entry in it:
                name = entry.name
                if not name.endswith(".json"):
                    continue
                try:
                    if not entry.is_file():
                        continue
                    st = entry.stat()
                except OSError:
                    continue
                live_meta[name] = (st.st_mtime_ns, st.st_size, entry.path)
    except OSError:
        return []

    to_parse: List[Tuple[str, int, int, str]] = []
    with _JSON_DIR_LOCK:
        existing = _JSON_DIR_CACHE.get(dir_key) or {}
        for name, (mtime_ns, size, path_str) in live_meta.items():
            cached = existing.get(name)
            if cached is None or cached[0] != mtime_ns or cached[1] != size:
                to_parse.append((name, mtime_ns, size, path_str))

    parsed_delta: Dict[str, Tuple[int, int, Optional[dict]]] = {}
    for name, mtime_ns, size, path_str in to_parse:
        rec = read_json(Path(path_str), default=None)
        parsed_delta[name] = (mtime_ns, size, rec if isinstance(rec, dict) else None)

    with _JSON_DIR_LOCK:
        prev = _JSON_DIR_CACHE.get(dir_key) or {}
        updated: Dict[str, Tuple[int, int, Optional[dict]]] = {}
        for name, (mtime_ns, size, _) in live_meta.items():
            if name in parsed_delta:
                updated[name] = parsed_delta[name]
            else:
                entry_val = prev.get(name)
                if entry_val is not None and entry_val[0] == mtime_ns and entry_val[1] == size:
                    updated[name] = entry_val
        _JSON_DIR_CACHE[dir_key] = updated
        snapshot = [(name, updated[name][2]) for name in sorted(updated.keys())]

    out: List[Tuple[str, dict]] = []
    for name, rec in snapshot:
        if rec is not None:
            out.append((name, dict(rec)))
    return out
