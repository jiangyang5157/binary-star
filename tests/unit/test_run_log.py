"""运行日志（run_log）：JSONL 追加 / tail 读取 / 摘要。"""
from src.utils import run_log


def test_log_event_and_read(tmp_path, monkeypatch):
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path)
    run_log.log_event("live", "start", symbol="XAUTUSDT", dry_run=True)
    run_log.log_event("read", "call", symbol="XAUTUSDT", model="deepseek-flash",
                      elapsed_ms=120, macro="RANGE", micro="HOLD")
    logs = run_log.read_logs(limit=10)
    assert logs[0]["component"] == "read" and logs[0]["event"] == "call"
    assert logs[1]["event"] == "start"
    assert len(run_log.read_logs(component="live")) == 1
    assert len(run_log.read_logs(symbol="XAUTUSDT")) == 2
    assert run_log.read_logs(symbol="BTCUSDT") == []

    summary = run_log.log_summary()
    assert summary["last"]["live"]["event"] == "start"
    assert summary["last"]["read"]["macro"] == "RANGE"
    assert summary["errors"] == 0


def test_log_summary_counts_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path)
    run_log.log_event("live", "error", symbol="XAUTUSDT", error="boom")
    run_log.log_event("read", "call", symbol="XAUTUSDT", macro="RANGE", micro="HOLD")
    summary = run_log.log_summary()
    assert summary["errors"] == 1
    assert summary["error_samples"][0]["event"] == "error"


def test_logs_endpoint_shape():
    from fastapi.testclient import TestClient
    import src.dashboard.server as S

    data = TestClient(S.app).get("/api/logs?limit=5").json()
    assert "logs" in data and "summary" in data and "components" in data


def test_log_levels_and_summary_stats(tmp_path, monkeypatch):
    """level 自动推断（error / warn / info）；summary 给出 counts 与 read（LLM 读盘）延迟统计。"""
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path)
    run_log.log_event("read", "call", symbol="XAUTUSDT", model="deepseek-flash",
                      elapsed_ms=5000, macro="RANGE", micro="HOLD")
    run_log.log_event("read", "call", symbol="XAUTUSDT", model="deepseek-flash",
                      elapsed_ms=7000, macro="RANGE", micro="HOLD")
    run_log.log_event("read", "error", symbol="BTCUSDT", error="HTTP 504")
    run_log.log_event("live", "entry_timeout", symbol="XAUTUSDT", entry=100.0)
    run_log.log_event("live", "error", symbol="XAUTUSDT", error="boom")
    run_log.log_event("job", "done", kind="audit", symbol="XAUTUSDT", returncode=0, elapsed_ms=1200)
    run_log.log_event("job", "done", kind="audit", symbol="XAUTUSDT", returncode=1, elapsed_ms=900)

    assert len(run_log.read_logs(level="error")) == 3       # read/error + live/error + job rc=1
    assert len(run_log.read_logs(level="warn")) == 1        # entry_timeout
    s = run_log.log_summary()
    assert s["read"]["calls"] == 2 and s["read"]["avg_ms"] == 6000 and s["read"]["max_ms"] == 7000
    assert s["read"]["errors"] == 1                         # read/error
    assert s["errors"] == 3 and s["warnings"] == 1
    assert s["counts"]["live"] == 2 and s["counts"]["read"] == 3
