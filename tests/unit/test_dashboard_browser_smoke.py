"""Headless Chrome CDP E2E smoke test for all 8 Dashboard pages.

Runs against an ephemeral local uvicorn instance with isolated DATA_ROOT=tmp_path
so the live Dashboard daemon is never touched. Skips cleanly if Chrome is absent.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest

_CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
)


def _find_chrome() -> str | None:
    for p in _CHROME_CANDIDATES:
        if p and Path(p).exists():
            return p
    return None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _seed_sample_data(data_root: Path) -> None:
    """Seed one minimal LLM run so Decisions/Audits/Performance/Overview render cleanly."""
    run_dir = data_root / "BTCUSDT" / "llm_strategy_run"
    run_dir.mkdir(parents=True, exist_ok=True)
    ts_ms = 1_760_000_000_000
    rec = {
        "schema": "llm_strategy_run/v1",
        "run_id": f"smoke_{ts_ms}",
        "symbol": "BTCUSDT",
        "decision_as_of_ms": ts_ms,
        "information_cutoff_ms": ts_ms,
        "reference_price": 65000.0,
        "transport": {"kind": "live_loop", "mode": "paper"},
        "model": {"provider": "gemini", "id": "gemini-2.5-pro"},
        "decision": {
            "action": "HOLD",
            "confidence": 0.4,
            "thesis": "Smoke test fixture hold decision",
            "order": None,
        },
        "validation": {"valid": True, "errors": []},
        "sizing": {"risk_pct": 1.0, "cap_usdt": 100.0},
    }
    (run_dir / f"{ts_ms}_smoke.json").write_text(json.dumps(rec), encoding="utf-8")


class _CDPClient:
    """Minimal stdlib WebSocket client for Chrome DevTools Protocol."""

    def __init__(self, ws_url: str, timeout: float = 10.0) -> None:
        parsed = urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise RuntimeError("CDP WebSocket handshake closed")
            buf += chunk
        header_end = buf.index(b"\r\n\r\n") + 4
        headers = buf[:header_end].decode("latin1")
        if "101" not in headers.splitlines()[0]:
            raise RuntimeError(f"CDP handshake failed: {headers.splitlines()[0]}")
        expected_accept = base64.b64encode(
            hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
        ).decode("ascii")
        if expected_accept not in headers:
            raise RuntimeError("CDP handshake invalid Sec-WebSocket-Accept")
        self._rx = bytearray(buf[header_end:])
        self._seq = 0
        self.events: list[dict[str, Any]] = []

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass

    def _read_exact(self, n: int) -> bytes:
        while len(self._rx) < n:
            chunk = self._sock.recv(65536)
            if not chunk:
                raise EOFError("CDP socket closed")
            self._rx.extend(chunk)
        out = bytes(self._rx[:n])
        del self._rx[:n]
        return out

    def _send_text(self, text: str) -> None:
        payload = text.encode("utf-8")
        mask = os.urandom(4)
        header = bytearray([0x81])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def _recv_frame(self) -> tuple[int, bytes]:
        while True:
            b0, b1 = self._read_exact(2)
            opcode = b0 & 0x0F
            length = b1 & 0x7F
            if length == 126:
                (length,) = struct.unpack("!H", self._read_exact(2))
            elif length == 127:
                (length,) = struct.unpack("!Q", self._read_exact(8))
            if b1 & 0x80:
                mask = self._read_exact(4)
                raw = self._read_exact(length)
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(raw))
            else:
                data = self._read_exact(length)
            if opcode == 0x9:  # ping -> pong
                self._sock.sendall(bytes([0x8A, 0x80]) + os.urandom(4))
                continue
            return opcode, data

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._seq += 1
        cmd_id = self._seq
        self._send_text(json.dumps({"id": cmd_id, "method": method, "params": params or {}}))
        while True:
            opcode, data = self._recv_frame()
            if opcode == 0x8:
                raise EOFError("CDP server closed connection")
            if opcode != 0x1:
                continue
            msg = json.loads(data.decode("utf-8"))
            if msg.get("id") == cmd_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} error: {msg['error']}")
                return msg.get("result") or {}
            self.events.append(msg)

    def eval_js(self, expr: str) -> Any:
        res = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True})
        if "exceptionDetails" in res:
            raise AssertionError(f"JS eval exception: {res['exceptionDetails']}")
        return (res.get("result") or {}).get("value")

    def drain_events(self, wait_s: float = 0.25) -> None:
        end = time.monotonic() + wait_s
        old_to = self._sock.gettimeout()
        try:
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                self._sock.settimeout(rem)
                try:
                    opcode, data = self._recv_frame()
                except TimeoutError:
                    break
                if opcode == 0x1:
                    self.events.append(json.loads(data.decode("utf-8")))
        finally:
            self._sock.settimeout(old_to)


def _wait_http_ok(url: str, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(0.15)
    raise RuntimeError(f"Timed out waiting for {url}: {last_err}")


@pytest.mark.skipif(_find_chrome() is None, reason="Google Chrome binary not installed")
def test_dashboard_all_8_pages_browser_smoke(tmp_path: Path) -> None:
    chrome_bin = _find_chrome()
    assert chrome_bin is not None
    _seed_sample_data(tmp_path)

    http_port = _free_port()
    cdp_port = _free_port()
    base_url = f"http://127.0.0.1:{http_port}"

    env = {
        **os.environ,
        "DATA_ROOT": str(tmp_path),
        "DASHBOARD_TOKEN": "",
        "PYTEST_CURRENT_TEST": "1",
    }
    server_proc = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn",
            "src.dashboard.server:app",
            "--host", "127.0.0.1",
            "--port", str(http_port),
            "--log-level", "warning",
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    chrome_dir = tmp_path / "chrome_profile"
    chrome_dir.mkdir(parents=True, exist_ok=True)
    chrome_proc = subprocess.Popen(
        [
            chrome_bin,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={chrome_dir}",
            f"--remote-debugging-port={cdp_port}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    cdp: _CDPClient | None = None
    try:
        _wait_http_ok(f"{base_url}/api/meta", timeout=15.0)
        _wait_http_ok(f"http://127.0.0.1:{cdp_port}/json", timeout=15.0)

        with urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json", timeout=3.0) as resp:
            targets = json.loads(resp.read().decode("utf-8"))
        page_ws = next(t["webSocketDebuggerUrl"] for t in targets if t.get("type") == "page")

        cdp = _CDPClient(page_ws, timeout=10.0)
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call("Log.enable")

        routes = [
            "/overview",
            "/live",
            "/decisions",
            "/audits",
            "/performance",
            "/data",
            "/logs",
            "/tools",
        ]
        for route in routes:
            cdp.events.clear()
            cdp.call("Page.navigate", {"url": f"{base_url}{route}"})
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline:
                if cdp.eval_js("document.readyState") == "complete":
                    break
                time.sleep(0.05)
            # Let async fetch() hydration settle on each page
            cdp.drain_events(0.45)

            body_text = str(cdp.eval_js("document.body ? document.body.innerText : ''") or "")
            assert len(body_text.strip()) > 40, f"{route}: empty page body"
            assert "Load failed:" not in body_text, f"{route}: Load failed banner rendered: {body_text[:300]}"

            # Check for uncaught JS exceptions or console.error / error logs
            exceptions = [
                ev.get("params") for ev in cdp.events
                if ev.get("method") == "Runtime.exceptionThrown"
            ]
            assert not exceptions, f"{route}: uncaught JS exception(s): {exceptions}"

            console_errors = [
                ev.get("params") for ev in cdp.events
                if ev.get("method") == "Runtime.consoleAPICalled"
                and (ev.get("params") or {}).get("type") == "error"
            ]
            assert not console_errors, f"{route}: console.error(s): {console_errors}"

            if route == "/live":
                pipe_nodes = cdp.eval_js(
                    "document.querySelectorAll('.live-symbol-card:first-of-type .strat-pipe .sp-node').length"
                )
                assert pipe_nodes == 6, f"/live expected 6 .sp-node elements in first card, got {pipe_nodes}"
                drawers = cdp.eval_js("document.querySelectorAll('.live-config-drawer').length")
                assert drawers >= 1, f"/live expected collapsible .live-config-drawer, got {drawers}"
                toggles = cdp.eval_js("document.querySelectorAll('[data-live-toggle]').length")
                assert toggles >= 1, f"/live expected per-symbol [data-live-toggle], got {toggles}"
                legacy_preset_ui = cdp.eval_js(
                    "Boolean(document.getElementById('live-preset-select') || document.getElementById('live-save-preset-as') || document.getElementById('live-del-preset'))"
                )
                assert not legacy_preset_ui, "/live should not render Save As / Del / preset dropdown"
                cdp.call("Emulation.setDeviceMetricsOverride", {
                    "width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True,
                })
                overflow_info = cdp.eval_js(
                    "(() => { const w = document.documentElement.clientWidth; const culprits = Array.from(document.querySelectorAll('*')).filter(el => el.getBoundingClientRect().right > w + 1).slice(0, 5).map(el => el.tagName + '.' + (el.className || '') + ':' + Math.round(el.getBoundingClientRect().right)); return {px: document.documentElement.scrollWidth - w, culprits}; })()"
                )
                cdp.call("Emulation.clearDeviceMetricsOverride")
                assert overflow_info["px"] <= 1, f"/live 375px mobile overflow: {overflow_info}"
            elif route == "/decisions":
                opts = cdp.eval_js(
                    "Array.from(document.querySelectorAll('#d2-source option')).map(o => [o.value, o.textContent.trim()])"
                )
                assert ["llm_live", "LLM Live"] in opts and ["llm_single", "LLM Single Run"] in opts, opts
            elif route == "/logs":
                all_opts = cdp.eval_js(
                    "Array.from(document.querySelectorAll('#lg-symbol option')).filter(o => o.textContent.trim().toLowerCase() === 'all').length"
                )
                assert all_opts == 1, f"/logs #lg-symbol expected 1 All option, got {all_opts}"
    finally:
        if cdp is not None:
            cdp.close()
        for proc in (chrome_proc, server_proc):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
