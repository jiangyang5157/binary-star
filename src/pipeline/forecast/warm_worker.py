"""Lazy persistent TimesFM warm worker subprocess (JSON-line IPC + idle auto-exit).

Keeps the MLX TimesFM backend weights hot in ONE isolated `.venv-forecast`
subprocess across multiple symbols (cutting 5-symbol refresh time from ~25s to
<2s), while keeping MLX/Metal completely out of the main Dashboard process.

Safety invariants:
- Single-threaded inside the worker; callers serialize under `forecast_lock(cfg)`.
- Auto-exits after `idle_timeout` seconds of inactivity (default 600s) or on
  parent EOF, freeing unified GPU memory automatically.
- Redirects noisy library stdout prints to stderr while sending framed JSON
  responses (`__BS_WARM_JSON__:...`) on the original stdout channel.
- Client automatically cleans up broken workers and falls back to the one-shot
  subprocess (`python -m src.stages.forecast refresh`) on any IPC/spawn failure.
"""
from __future__ import annotations

import argparse
import atexit
from collections import deque
import json
import os
import select
import subprocess
import sys
import threading
import time
from typing import Any, Optional

from src.store.paths import data_root_for
from src.utils.path_utils import resolve_project_root

RESP_PREFIX = "__BS_WARM_JSON__:"
RESP_PREFIX_BYTES = RESP_PREFIX.encode("utf-8")
DEFAULT_IDLE_TIMEOUT = 600


class WarmWorkerError(RuntimeError):
    """Raised when the warm worker fails at the transport/lifecycle layer."""


class WarmForecastWorker:
    """Managed persistent subprocess client for a specific `(python_bin, data_root)`."""

    def __init__(
        self,
        python_bin: str,
        data_root: str,
        *,
        idle_timeout: int = DEFAULT_IDLE_TIMEOUT,
        profile_id: Optional[str] = None,
    ) -> None:
        self.python_bin = str(python_bin)
        self.data_root = str(data_root)
        self.profile_id = str(profile_id) if profile_id else None
        self.idle_timeout = max(10, int(idle_timeout))
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[bytes]] = None
        self._stdout_buf = bytearray()
        self._stderr_tail: deque[str] = deque(maxlen=40)
        self._stderr_thread: Optional[threading.Thread] = None

    def _is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _start_stderr_drain(self, stream: Any) -> None:
        tail = self._stderr_tail

        def _drain() -> None:
            try:
                while True:
                    line = stream.readline()
                    if not line:
                        break
                    tail.append(line.decode("utf-8", errors="replace").rstrip())
            except Exception:  # noqa: BLE001
                pass

        t = threading.Thread(target=_drain, name="warm-forecast-stderr", daemon=True)
        t.start()
        self._stderr_thread = t

    def _spawn(self) -> subprocess.Popen[bytes]:
        env = os.environ.copy()
        env["DATA_ROOT"] = self.data_root
        if self.profile_id:
            env["TIMEFRAME_PROFILE"] = self.profile_id
        env["PYTHONUNBUFFERED"] = "1"
        self._stdout_buf.clear()
        self._stderr_tail.clear()
        proc = subprocess.Popen(
            [
                self.python_bin,
                "-m",
                "src.pipeline.forecast.warm_worker",
                "--idle-timeout",
                str(self.idle_timeout),
            ],
            cwd=str(resolve_project_root()),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        self._proc = proc
        if proc.stderr is not None:
            self._start_stderr_drain(proc.stderr)
        return proc

    def close(self) -> None:
        with self._lock:
            self._terminate_locked()

    def _err_summary(self) -> str:
        return "\n".join(self._stderr_tail)[-400:]

    def _terminate_locked(self) -> None:
        proc = self._proc
        self._proc = None
        self._stdout_buf.clear()
        if proc is None:
            return
        try:
            if proc.stdin:
                try:
                    proc.stdin.write((json.dumps({"cmd": "shutdown"}) + "\n").encode("utf-8"))
                    proc.stdin.flush()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    proc.stdin.close()
                except Exception:  # noqa: BLE001
                    pass
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=1.0)
        except Exception:  # noqa: BLE001
            pass
        finally:
            for stream in (proc.stdout, proc.stderr):
                if stream:
                    try:
                        stream.close()
                    except Exception:  # noqa: BLE001
                        pass

    def _readline_unbuffered(self, proc: subprocess.Popen[bytes], deadline: float, timeout_seconds: float) -> bytes:
        assert proc.stdout is not None
        fd = proc.stdout.fileno()
        while True:
            nl = self._stdout_buf.find(b"\n")
            if nl >= 0:
                line = bytes(self._stdout_buf[:nl + 1])
                del self._stdout_buf[:nl + 1]
                return line
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._terminate_locked()
                raise subprocess.TimeoutExpired(
                    cmd=[self.python_bin, "-m", "src.pipeline.forecast.warm_worker"],
                    timeout=timeout_seconds,
                )
            ready, _, _ = select.select([fd], [], [], min(remaining, 1.0))
            if not ready:
                if proc.poll() is not None:
                    err_tail = self._err_summary()
                    rc = proc.returncode
                    self._terminate_locked()
                    raise WarmWorkerError(f"warm worker exited unexpectedly (rc={rc}): {err_tail}")
                continue
            chunk = os.read(fd, 65536)
            if not chunk:
                if self._stdout_buf:
                    line = bytes(self._stdout_buf)
                    self._stdout_buf.clear()
                    return line
                rc = proc.poll()
                err_tail = self._err_summary()
                self._terminate_locked()
                raise WarmWorkerError(f"warm worker EOF (rc={rc}): {err_tail}")
            self._stdout_buf.extend(chunk)

    def request(self, payload: dict[str, Any], *, timeout_seconds: float = 300.0) -> dict[str, Any]:
        with self._lock:
            if not self._is_alive():
                self._terminate_locked()
                proc = self._spawn()
            else:
                assert self._proc is not None
                proc = self._proc

            if proc.stdin is None or proc.stdout is None:
                self._terminate_locked()
                raise WarmWorkerError("warm worker pipes unavailable")

            try:
                proc.stdin.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
                proc.stdin.flush()
            except Exception as exc:  # noqa: BLE001
                self._terminate_locked()
                raise WarmWorkerError(f"warm worker write failed: {exc}") from exc

            deadline = time.monotonic() + max(1.0, float(timeout_seconds))
            while True:
                raw_line = self._readline_unbuffered(proc, deadline, timeout_seconds)
                stripped = raw_line.strip()
                if not stripped.startswith(RESP_PREFIX_BYTES):
                    continue
                raw_json = stripped[len(RESP_PREFIX_BYTES):].decode("utf-8", errors="replace")
                try:
                    resp = json.loads(raw_json)
                except json.JSONDecodeError as exc:
                    self._terminate_locked()
                    raise WarmWorkerError(f"warm worker malformed JSON: {exc}") from exc
                if not isinstance(resp, dict):
                    self._terminate_locked()
                    raise WarmWorkerError("warm worker response is not a JSON object")
                return resp


_WORKERS_GUARD = threading.Lock()
_WORKERS: dict[tuple[str, str, str], WarmForecastWorker] = {}


def get_warm_worker(
    python_bin: str,
    data_root: str,
    *,
    idle_timeout: int = DEFAULT_IDLE_TIMEOUT,
    profile_id: Optional[str] = None,
) -> WarmForecastWorker:
    pid = str(profile_id or os.environ.get("TIMEFRAME_PROFILE") or "")
    key = (str(python_bin), str(data_root), pid)
    with _WORKERS_GUARD:
        w = _WORKERS.get(key)
        if w is None:
            w = WarmForecastWorker(python_bin, data_root, idle_timeout=idle_timeout, profile_id=pid or None)
            _WORKERS[key] = w
        return w


def shutdown_all_warm_workers() -> None:
    with _WORKERS_GUARD:
        workers = list(_WORKERS.values())
        _WORKERS.clear()
    for w in workers:
        try:
            w.close()
        except Exception:  # noqa: BLE001
            pass


atexit.register(shutdown_all_warm_workers)


def refresh_via_warm_worker(
    symbol: str,
    cfg: dict,
    *,
    python_bin: str,
    fetch: bool = False,
    now_ms: Optional[int] = None,
    timeout_seconds: float = 300.0,
    idle_timeout: int = DEFAULT_IDLE_TIMEOUT,
) -> dict[str, Any]:
    """Run `refresh_latest` inside the persistent warm worker (caller holds `forecast_lock`)."""
    root = str(data_root_for(cfg))
    prof_id = str((cfg.get("data") or {}).get("profile") or os.environ.get("TIMEFRAME_PROFILE") or "")
    worker = get_warm_worker(python_bin, root, idle_timeout=idle_timeout, profile_id=prof_id or None)
    resp = worker.request(
        {
            "cmd": "refresh",
            "symbol": str(symbol).upper(),
            "fetch": bool(fetch),
            "now_ms": int(now_ms) if now_ms is not None else None,
        },
        timeout_seconds=timeout_seconds,
    )
    if not resp.get("ok"):
        raise RuntimeError(str(resp.get("error") or "warm worker refresh failed"))
    result = resp.get("result")
    if not isinstance(result, dict):
        raise WarmWorkerError("warm worker returned empty result")
    return result


# ── Worker server entrypoint (`python -m src.pipeline.forecast.warm_worker`) ──
def _serve_loop(idle_timeout: int) -> int:
    from src.pipeline.forecast.backends import make_backend
    from src.pipeline.forecast.ondemand import profile_hash, refresh_latest

    # Duplicate fd 1 for the JSONL IPC pipe and redirect OS fd 1 -> fd 2 (stderr)
    # so native MLX/Metal/C++ stdout writes can never corrupt the IPC stream.
    proto_fd = os.dup(1)
    os.dup2(2, 1)
    proto_out = os.fdopen(proto_fd, "w", encoding="utf-8")
    sys.stdout = sys.stderr

    backend_cache: dict[tuple[str, str], Any] = {}

    def _get_backend(profile: Any) -> Any:
        key = (str(profile.id), str(profile_hash(profile)))
        b = backend_cache.get(key)
        if b is None:
            b = make_backend(profile)
            backend_cache[key] = b
        return b

    def _send(obj: dict[str, Any]) -> None:
        proto_out.write(RESP_PREFIX + json.dumps(obj, ensure_ascii=False) + "\n")
        proto_out.flush()

    stdin_fd = sys.stdin.fileno()
    in_buf = bytearray()
    while True:
        nl = in_buf.find(b"\n")
        if nl < 0:
            ready, _, _ = select.select([stdin_fd], [], [], max(1, int(idle_timeout)))
            if not ready:
                return 0  # Idle timeout reached -> exit cleanly and free GPU memory.
            chunk = os.read(stdin_fd, 65536)
            if not chunk:
                return 0  # Parent closed stdin -> exit cleanly.
            in_buf.extend(chunk)
            continue
        line = bytes(in_buf[:nl]).decode("utf-8", errors="replace").strip()
        del in_buf[:nl + 1]
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            _send({"ok": False, "error": f"invalid JSON request: {exc}"})
            continue
        cmd = str((req or {}).get("cmd") or "").strip().lower()
        if cmd == "shutdown":
            _send({"ok": True, "status": "bye"})
            return 0
        if cmd == "ping":
            _send({"ok": True, "status": "pong", "cached_models": len(backend_cache)})
            continue
        if cmd == "refresh":
            sym = str(req.get("symbol") or "").upper()
            fetch = bool(req.get("fetch"))
            now_ms = req.get("now_ms")
            try:
                res = refresh_latest(
                    sym,
                    now_ms=int(now_ms) if now_ms is not None else None,
                    fetch=fetch,
                    backend_factory=_get_backend,
                )
                ok = res.get("status") == "ok"
                _send({"ok": ok, "result": res, "error": None if ok else str(res.get("error") or res.get("status"))})
            except Exception as exc:  # noqa: BLE001
                _send({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
            continue
        _send({"ok": False, "error": f"unknown cmd={cmd}"})


def main() -> int:
    ap = argparse.ArgumentParser(description="Persistent TimesFM warm forecast worker")
    ap.add_argument("--idle-timeout", type=int, default=DEFAULT_IDLE_TIMEOUT)
    args = ap.parse_args()
    return _serve_loop(args.idle_timeout)


if __name__ == "__main__":
    raise SystemExit(main())
