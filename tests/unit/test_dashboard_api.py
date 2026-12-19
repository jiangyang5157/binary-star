"""Tests for the dashboard read-only API surface."""
import json

from fastapi.testclient import TestClient

import src.dashboard.server as S


def _client():
    return TestClient(S.app)


def test_root_redirects_to_overview():
    """/ → Step4 dashboard Overview（旧 Live 首页已替换）。"""
    c = _client()
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/overview"
    page = c.get("/overview")
    assert page.status_code == 200 and "sidebar" in page.text


def test_health_shape():
    r = _client().get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert set(("data_root", "version", "daemon", "pulse")) <= set(data)
    assert isinstance(data["daemon"]["running"], bool)
    assert "age_seconds" in data["pulse"]


def test_gate_shape():
    r = _client().get("/api/gate")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data["symbols"], list)
    for sym in data["symbols"]:
        assert "symbol" in sym and "macro" in sym and "micro" in sym
        assert "actions" in sym and "position" in sym and "loop_running" in sym


def test_sessions_shape():
    r = _client().get("/api/sessions?limit=3")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data["sessions"], list)
    assert data["total"] >= len(data["sessions"])
    assert "has_more" in data


def test_pulse_history_shape():
    r = _client().get("/api/pulse-history?limit=5")
    assert r.status_code == 200
    assert isinstance(r.json()["series"], dict)


def _write_session(directory, name, opinion, entry):
    payload = {
        "observation": {"symbol": "TESTUSDT", "observed_at": "2026-12-13T00:00:00Z"},
        "final_decision": {
            "opinion": opinion,
            "confidence_score": 50,
            "tactical_parameters": {"entry": entry},
        },
    }
    (directory / name).write_text(json.dumps(payload), encoding="utf-8")


def test_sessions_expose_run_history():
    """Decisions 页的数据源：新架构 run 历史（旧响应形状）。"""
    r = _client().get("/api/sessions", params={"limit": 5})
    assert r.status_code == 200
    data = r.json()
    assert "sessions" in data and "total" in data
    for s in data["sessions"]:
        assert {"filename", "symbol", "observed_at", "opinion", "verdict"} <= set(s)
def test_live_page_renders():
    # Live page has real controls; the old unused loading placeholder must not come back.
    resp = _client().get("/live")
    assert resp.status_code == 200
    assert 'id="live-sections"' in resp.text and 'id="live-account"' in resp.text
    assert 'id="live2-control"' not in resp.text and 'id="live2-status"' not in resp.text


def test_gate_symbols_carry_decision_fields():
    data = _client().get("/api/gate").json()
    for sym in data["symbols"]:
        assert "macro" in sym and "micro" in sym
        assert isinstance(sym["actions"], list)
        assert "chosen" in sym and "loop_events" in sym


def test_sse_stream_emits_state_event():
    with _client().stream(
        "GET", "/api/stream", params={"interval": 0.5, "max_events": 1}
    ) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        lines = resp.iter_lines()
        first = next(iter(lines))
        assert "event: state" in first


def test_decisions_page_renders():
    resp = _client().get("/decisions")
    assert resp.status_code == 200
    assert 'id="d2-body"' in resp.text


def test_decision_detail_rejects_unknown_run():
    c = _client()
    assert c.get("/api/decisions/../etc/passwd").status_code in (400, 404)
    assert c.get("/api/decisions/foo.txt").status_code == 404
    assert c.get("/api/decisions/missing.json").status_code == 404


def test_performance_page_renders():
    resp = _client().get("/performance")
    assert resp.status_code == 200
    assert 'id="p2-equity"' in resp.text


def test_tools_and_run_pages_render():
    c = _client()
    assert c.get("/tools").status_code == 200
    r = c.get("/run", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/overview"


def test_audit_status_shape():
    data = _client().get("/api/audits/status").json()
    assert isinstance(data["running"], bool)
    assert "total" in data


def test_audit_run_conflict_when_already_running(monkeypatch):
    import src.dashboard.api.core as core

    class FakeProc:
        def poll(self):
            return None  # still running

    monkeypatch.setitem(core._AUDIT_PROC, "proc", FakeProc())
    resp = _client().post("/api/audits/run")
    assert resp.status_code == 409


def test_sessions_pagination():
    c = _client()
    first = c.get("/api/sessions", params={"limit": 5, "offset": 0}).json()
    assert first["offset"] == 0 and first["limit"] == 5
    if first["total"] > 5:
        second = c.get("/api/sessions", params={"limit": 5, "offset": 5}).json()
        assert second["sessions"]
        assert second["sessions"][0]["filename"] != first["sessions"][0]["filename"]
        assert second["offset"] == 5


def test_sniper_start_rejects_unknown_symbol():
    resp = _client().post("/api/loop/start", json={"symbol_prefix": "asdasd"})
    assert resp.status_code == 400
    assert "Supported" in resp.json()["detail"]


def test_health_includes_supported_symbols():
    data = _client().get("/api/health").json()
    symbols = data["supported_symbols"]
    assert isinstance(symbols, list) and symbols
    assert all(isinstance(s, str) for s in symbols)


def test_health_active_session_is_null_when_idle(tmp_path):
    import json

    (tmp_path / ".sniper_state.json").write_text(
        json.dumps({"running": True}), encoding="utf-8"
    )
    data = _client().get("/api/health", params={"data_root": str(tmp_path)}).json()
    assert data["daemon"]["active_session"] is None


def test_loop_status_multi_symbol_shape():
    """多 symbol live loop 的 status 形状。"""
    from src.execution.live_runner import status_all

    st = status_all()
    assert set(st) >= {"running", "dry_run", "symbols", "runners"}
    assert isinstance(st["runners"], dict)


def test_dashboard_loop_status_endpoint_shape():
    c = _client()
    data = c.get("/api/loop/status").json()
    assert "running" in data
    assert "runners" in data


def test_sse_stream_ends_cleanly_on_shutdown_signal(monkeypatch):
    """服务退出时 SSE 立即 return（不再等 uvicorn 超时强杀 → 无 CancelledError traceback）。"""
    import asyncio

    from src.dashboard.api import core

    async def run():
        monkeypatch.setattr(core, "_STREAM_SHUTDOWN", asyncio.Event())
        resp = await core.stream(interval=30.0, max_events=None)
        it = resp.body_iterator
        first = await asyncio.wait_for(it.__anext__(), timeout=5)
        assert "event: state" in first
        core.request_shutdown()          # 模拟 Ctrl-C：_GracefulServer.handle_exit 会调用
        try:
            await asyncio.wait_for(it.__anext__(), timeout=2)
            return "still-streaming"
        except StopAsyncIteration:
            return "ended"

    try:
        assert asyncio.run(run()) == "ended"
    finally:
        core._STREAM_SHUTDOWN = None


def test_request_shutdown_terminates_running_job_and_audit(monkeypatch):
    """Ctrl-C 时：在跑的 job/audit 子进程被 terminate（已落盘保留；重启后重跑只补缺）。"""
    from unittest.mock import MagicMock

    from src.dashboard.api import core

    jp, ap = MagicMock(), MagicMock()
    for proc in (jp, ap):
        proc.poll.return_value = None
        proc.wait.return_value = 0
    monkeypatch.setattr(core, "_STREAM_SHUTDOWN", None)
    monkeypatch.setitem(core._JOB, "proc", jp)
    monkeypatch.setitem(core._JOB, "kind", "run")
    monkeypatch.setitem(core._JOB, "symbol", "XAUTUSDT")
    monkeypatch.setitem(core._AUDIT_PROC, "proc", ap)
    monkeypatch.setitem(core._AUDIT_PROC, "symbol", "XAUTUSDT")
    core.request_shutdown()
    jp.terminate.assert_called_once()
    ap.terminate.assert_called_once()
    jp.wait.assert_called_once()
    ap.wait.assert_called_once()


def test_audit_decision_paths_do_not_import_matplotlib():
    """回测/审计/服务端常用路径不应拉起 matplotlib（读盘渲染快照时才需要）→ 启动/首屏快。"""
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    code = ("import sys, src.stages.audit, src.strategies.base, src.store.query; "
            "print('matplotlib' in sys.modules, 'mplfinance' in sys.modules)")
    r = subprocess.run([sys.executable, "-c", code], cwd=str(root), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-500:]
    assert r.stdout.strip().splitlines()[-1] == "False False", r.stdout + r.stderr[-300:]
