"""Dashboard 数据链路：用仓库里的 `mock/` 样例数据根验证（decision/read/audit/live/logs）。

把 `mock/` 拷到 tmp 作为 BINARY_STAR_DATA_ROOT → 走真实 API（不 mock 数据）。
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.dashboard.server import app

MOCK = Path(__file__).resolve().parents[2] / "mock"
# mock 里的链（见 mock/README.md）
X_T1 = "32ca5d42bef9"      # 01:00 HOLD（无 audit）
X_T2 = "e533e7236cb4"      # 02:00 order → TP（audit f1b468a808c9）
X_T3 = "10a617797d10"      # 03:00 order → open（无 audit）
X_T4 = "cd2be7b9abb6"      # 04:00 order → no_fill（audit 286b3bfbb32e）
B_T1 = "4226d7203afd"      # BTC 01:00 HOLD


@pytest.fixture
def mock_root(tmp_path, monkeypatch):
    root = tmp_path / "data"
    shutil.copytree(MOCK, root)
    monkeypatch.setenv("BINARY_STAR_DATA_ROOT", str(root))
    from src.utils import run_log
    monkeypatch.setattr(run_log, "logs_dir", lambda: root / "logs")
    return root


def test_symbols_and_health(mock_root):
    c = TestClient(app)
    assert c.get("/api/symbols").json()["symbols"] == ["BTCUSDT", "XAUTUSDT"]
    h = c.get("/api/health").json()
    assert h["supported_symbols"] == ["BTCUSDT", "XAUTUSDT"]
    assert h["pulse"]["at"] == "2026-12-14T04:00:00+00:00"     # 最新 decision
    assert h["daemon"]["running"] is False


def test_overview_reads_decision_audit_patch(mock_root):
    c = TestClient(app)
    d = c.get("/api/overview/XAUTUSDT").json()
    assert d["symbol"] == "XAUTUSDT"
    assert d["decision"]["key"] == X_T4 and d["decision"]["status"] == "resolved"
    assert d["audit"]["key"] == "286b3bfbb32e"
    assert d["patches"] and d["patches"][0]["run_id"] == "20261215_120000"
    assert d["config"]["precision_qty"] == 3
    assert c.get("/api/overview/NOPE").status_code == 404


def test_sessions_list_and_chain(mock_root):
    c = TestClient(app)
    d = c.get("/api/sessions?limit=50").json()
    assert d["total"] == 5                               # XAUT 4 + BTC 1
    rows = {r["filename"]: r for r in d["sessions"]}
    assert set(rows) == {X_T1, X_T2, X_T3, X_T4, B_T1}
    t1, t2, t3, t4 = rows[X_T1], rows[X_T2], rows[X_T3], rows[X_T4]
    assert t1["verdict"] == "HOLD" and t1["opinion"] == "NEUTRAL" and t1["status"] == "hold"
    assert t2["verdict"] == "TRADED" and t2["opinion"] == "SHORT"
    assert t2["template"] == "vp_trend" and t2["rr"] == 2.4
    assert t2["result"] == "tp" and t2["pnl_r"] == 2.04
    assert t3["status"] == "open" and t3["result"] is None and t3["verdict"] == "TRADED"
    assert t4["result"] == "no_fill" and t4["pnl_r"] is None
    assert rows[B_T1]["symbol"] == "BTCUSDT"
    # 倒序（最新在前）
    assert d["sessions"][0]["filename"] == X_T4


def test_decision_detail_chain(mock_root):
    c = TestClient(app)
    d = c.get(f"/api/decisions/{X_T2}").json()
    assert d["_symbol"] == "XAUTUSDT" and d["_run_id"] == X_T2
    assert d["read"]["macro"] == "TREND_DOWN" and d["read"]["micro"] == "SHORT_LIMIT"
    ch = d["chosen"]
    assert ch["strategy_id"] == "vp_trend" and ch["direction"] == "SHORT"
    assert ch["order"]["rr"] == 2.4
    assert ch["result"]["exit_reason"] == "tp" and ch["result"]["pnl_r"] == 2.04
    assert d["audit"]["key"] == "f1b468a808c9"
    assert [a["strategy_id"] for a in d["actions"]] == ["vp_trend", "vp_range"]
    # hold 决策：chosen=None
    h = c.get(f"/api/decisions/{X_T1}").json()
    assert h["chosen"] is None and h["actions"] and h["status"] == "hold"
    # open 决策：无 audit
    o = c.get(f"/api/decisions/{X_T3}").json()
    assert o["audit"] is None and o["status"] == "open"
    assert c.get("/api/decisions/deadbeef0000").status_code == 404


def test_gate_uses_decision_and_live_state(mock_root):
    c = TestClient(app)
    d = c.get("/api/gate").json()
    syms = {s["symbol"]: s for s in d["symbols"]}
    x = syms["XAUTUSDT"]
    assert x["key"] == X_T4 and x["macro"] == "TREND_DOWN"
    assert x["gate_result"] == "pass" and x["chosen"]["strategy_id"] == "vp_trend"
    assert x["loop_updated_at"] == "2026-12-14T04:05:00+00:00"
    assert x["loop_events"] and x["loop_events"][-1]["event"] == "exit"
    assert x["position"]["status"] is None
    b = syms["BTCUSDT"]
    assert b["gate_result"] == "hold" and b["chosen"] is None


def test_trades_and_performance(mock_root):
    c = TestClient(app)
    trades = c.get("/api/trades").json()["trades"]
    by_key = {t["key"]: t for t in trades}
    assert set(by_key) == {X_T2, X_T3, X_T4}            # 有 order 的 decision（hold 不进）
    assert by_key[X_T2]["tp_sl_result"] == "TP_HIT" and by_key[X_T2]["pnl_pct"] == 2.04
    assert by_key[X_T4]["tp_sl_result"] == "NO_FILL" and by_key[X_T4]["is_filled"] is False
    assert by_key[X_T3]["status"] == "open" and by_key[X_T3]["is_filled"] is None
    perf = c.get("/api/performance").json()
    assert perf["unit"] == "R"
    assert perf["total_sessions"] == 3
    assert perf["total_filled"] == 1 and perf["total_wins"] == 1
    assert perf["net_pnl_pct"] == 2.04
    assert perf["win_rate"] == 100.0
    # live 源：真实成交（引用 decision_key）
    live = c.get("/api/trades?source=live").json()["trades"]
    assert len(live) == 1 and live[0]["key"] == X_T2 and live[0]["pnl_pct"] == 1.98


def test_history_and_audit_history(mock_root):
    c = TestClient(app)
    runs = c.get("/api/history/XAUTUSDT?limit=10").json()["runs"]
    assert [r["key"] for r in runs] == [X_T4, X_T3, X_T2, X_T1]
    assert runs[0]["macro"] == "TREND_DOWN" and runs[0]["status"] == "resolved"
    audits = c.get("/api/audit-history/XAUTUSDT?limit=10").json()["audits"]
    assert {a["key"] for a in audits} == {"f1b468a808c9", "286b3bfbb32e"}


def test_pulse_history(mock_root):
    c = TestClient(app)
    s = c.get("/api/pulse-history").json()["series"]
    assert len(s["XAUTUSDT"]) == 4 and len(s["BTCUSDT"]) == 1
    assert s["XAUTUSDT"][0]["direction"] == "HOLD"
    assert s["XAUTUSDT"][1]["confluence_score"] == 2.4


def test_logs_from_mock(mock_root):
    c = TestClient(app)
    d = c.get("/api/logs?limit=100").json()
    comps = set(d["components"])
    assert {"history", "feature", "read", "decision", "audit", "patch", "live", "server"} <= comps
    assert d["logs"] and any(r["component"] == "read" and r["level"] == "error" for r in d["logs"])
    assert d["summary"]
    only_live = c.get("/api/logs?component=live&limit=100").json()["logs"]
    assert only_live and all(r["component"] == "live" for r in only_live)


def test_audit_status_up_to_date_on_mock(mock_root):
    c = TestClient(app)
    st = c.get("/api/audits/status").json()
    assert st["running"] is False
    # mock 里 03:00 是 open（不落盘）；02:00/04:00 已有 audit → 没有"能定但没写"的
    assert st["up_to_date"] is True and st["pending"] == 0
    res = c.post("/api/audits/run?symbol=XAUTUSDT").json()
    assert res["started"] is False and res["up_to_date"] is True


def test_loop_status_idle(mock_root):
    c = TestClient(app)
    assert c.get("/api/loop/status").json()["running"] is False
