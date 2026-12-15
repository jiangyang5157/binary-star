"""Dashboard 数据链路：用 `scripts/build_mock.py` 生成的样例数据根验证（decision/read/audit/live/logs）。

不依赖本地 `mock/` 目录：测试里调用 builder 生成到 tmp（同一套 key 公式 / 真实模拟）。
样例覆盖 HOLD / TP / SL / no_fill / open / pending 全部状态。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.dashboard.server import app

BUILDER = Path(__file__).resolve().parents[2] / "scripts" / "build_mock.py"


def _load_builder():
    spec = importlib.util.spec_from_file_location("build_mock", BUILDER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("mockdata") / "data"
    rows = _load_builder().build(out)
    return out, rows


@pytest.fixture
def mock_root(built, monkeypatch):
    root, rows = built
    monkeypatch.setenv("BINARY_STAR_DATA_ROOT", str(root))
    from src.utils import run_log
    monkeypatch.setattr(run_log, "logs_dir", lambda: root / "logs")
    return root


@pytest.fixture
def rows(built):
    return built[1]


def _by_ts(rows, symbol):
    return {r["ts"]: r for r in rows[symbol]}


def test_symbols_and_health(mock_root, rows):
    c = TestClient(app)
    assert c.get("/api/symbols").json()["symbols"] == ["BTCUSDT", "XAUTUSDT"]
    h = c.get("/api/health").json()
    assert h["supported_symbols"] == ["BTCUSDT", "XAUTUSDT"]
    assert h["pulse"]["at"] == "2026-12-14T10:00:00+00:00"     # 最新 decision（XAUT 10:00）
    assert h["daemon"]["running"] is False


def test_overview_reads_decision_audit_patch(mock_root, rows):
    c = TestClient(app)
    x = _by_ts(rows, "XAUTUSDT")
    d = c.get("/api/overview/XAUTUSDT").json()
    assert d["symbol"] == "XAUTUSDT"
    assert d["decision"]["key"] == x[1797206400000 + 10 * 3600_000]["decision"]
    assert d["audit"]["key"] == x[1797206400000 + 9 * 3600_000]["audit"]     # 最新 audit（09:00 no_fill）
    assert len(d["patches"]) == 2 and d["patches"][0]["run_id"] == "20261215_120000"
    assert d["config"]["precision_qty"] == 3
    assert c.get("/api/overview/NOPE").status_code == 404


def test_sessions_cover_all_states(mock_root, rows):
    c = TestClient(app)
    d = c.get("/api/sessions?limit=50").json()
    assert d["total"] == 16                                # XAUT 10 + BTC 6
    by_key = {r["filename"]: r for r in d["sessions"]}
    x = _by_ts(rows, "XAUTUSDT")
    b = _by_ts(rows, "BTCUSDT")

    def row(r):
        return by_key[r["decision"]]

    # 最新在前（XAUT 10:00 → BTC 06:00 …）
    assert d["sessions"][0]["filename"] == x[1797206400000 + 10 * 3600_000]["decision"]
    # HOLD
    hold = row(x[1797206400000 + 1 * 3600_000])
    assert hold["verdict"] == "HOLD" and hold["opinion"] == "NEUTRAL" and hold["status"] == "hold"
    # TP / SL / no_fill / open / pending
    assert row(x[1797206400000 + 2 * 3600_000])["result"] == "tp"
    assert row(x[1797206400000 + 3 * 3600_000])["result"] == "sl"
    nf = row(x[1797206400000 + 4 * 3600_000])
    assert nf["result"] == "no_fill" and nf["pnl_r"] is None and nf["status"] == "resolved"
    op = row(x[1797206400000 + 5 * 3600_000])
    assert op["status"] == "open" and op["result"] is None and op["verdict"] == "TRADED"
    pend = row(x[1797206400000 + 10 * 3600_000])
    assert pend["status"] == "open" and pend["result"] is None and pend["verdict"] == "TRADED"
    assert row(b[1797206400000 + 2 * 3600_000])["symbol"] == "BTCUSDT"
    assert row(b[1797206400000 + 2 * 3600_000])["result"] == "tp"


def test_decision_detail_chain(mock_root, rows):
    c = TestClient(app)
    x = _by_ts(rows, "XAUTUSDT")
    tp = c.get(f"/api/decisions/{x[1797206400000 + 2 * 3600_000]['decision']}").json()
    assert tp["_symbol"] == "XAUTUSDT" and tp["status"] == "resolved"
    assert tp["read"]["macro"] == "TREND_DOWN" and tp["read"]["micro"] == "SHORT_LIMIT"
    ch = tp["chosen"]
    assert ch["strategy_id"] == "vp_trend" and ch["direction"] == "SHORT"
    assert ch["result"]["exit_reason"] == "tp"
    assert [a["strategy_id"] for a in tp["actions"]] == ["vp_trend", "vp_range"]
    assert tp["audit"]["key"] == x[1797206400000 + 2 * 3600_000]["audit"]

    sl = c.get(f"/api/decisions/{x[1797206400000 + 3 * 3600_000]['decision']}").json()
    assert sl["chosen"]["result"]["exit_reason"] == "sl" and sl["chosen"]["result"]["pnl_r"] < 0

    nf = c.get(f"/api/decisions/{x[1797206400000 + 4 * 3600_000]['decision']}").json()
    assert nf["chosen"]["result"]["exit_reason"] == "no_fill"
    assert nf["chosen"]["result"]["filled"] is False

    op = c.get(f"/api/decisions/{x[1797206400000 + 5 * 3600_000]['decision']}").json()
    assert op["audit"] is None and op["status"] == "open"

    pend = c.get(f"/api/decisions/{x[1797206400000 + 10 * 3600_000]['decision']}").json()
    assert pend["audit"] is None and pend["chosen"] is not None

    hold = c.get(f"/api/decisions/{x[1797206400000 + 1 * 3600_000]['decision']}").json()
    assert hold["chosen"] is None and hold["status"] == "hold" and len(hold["actions"]) == 2

    assert c.get("/api/decisions/deadbeef0000").status_code == 404


def test_gate_uses_decision_and_live_state(mock_root, rows):
    c = TestClient(app)
    x = _by_ts(rows, "XAUTUSDT")
    b = _by_ts(rows, "BTCUSDT")
    syms = {s["symbol"]: s for s in c.get("/api/gate").json()["symbols"]}
    g = syms["XAUTUSDT"]
    assert g["key"] == x[1797206400000 + 10 * 3600_000]["decision"]
    assert g["macro"] == "TREND_UP" and g["gate_result"] == "pass"
    assert g["chosen"]["strategy_id"] == "vp_trend"
    assert g["loop_events"] and g["loop_events"][-1]["event"] == "enter"
    assert g["position"]["status"] == "pending"          # 10:00 决策的限价单还在等成交
    gb = syms["BTCUSDT"]
    assert gb["key"] == b[1797206400000 + 6 * 3600_000]["decision"]
    assert gb["gate_result"] == "hold" and gb["chosen"] is None


def test_trades_and_performance(mock_root, rows):
    c = TestClient(app)
    x = _by_ts(rows, "XAUTUSDT")
    trades = c.get("/api/trades").json()["trades"]
    assert len(trades) == 12                               # 有 order 的 decision（hold 不进）
    by_key = {t["key"]: t for t in trades}
    kinds = {}
    for t in trades:
        kinds[t["tp_sl_result"]] = kinds.get(t["tp_sl_result"], 0) + 1
    assert kinds == {"TP_HIT": 3, "SL_HIT": 3, "NO_FILL": 3, "OPEN": 3}
    tp = by_key[x[1797206400000 + 2 * 3600_000]["decision"]]
    assert tp["tp_sl_result"] == "TP_HIT" and tp["pnl_pct"] > 0 and tp["is_filled"] is True
    nf = by_key[x[1797206400000 + 4 * 3600_000]["decision"]]
    assert nf["tp_sl_result"] == "NO_FILL" and nf["is_filled"] is False
    op = by_key[x[1797206400000 + 5 * 3600_000]["decision"]]
    assert op["status"] == "open" and op["is_filled"] is None

    perf = c.get("/api/performance").json()
    assert perf["unit"] == "R"
    assert perf["total_sessions"] == 12
    assert perf["total_filled"] == 6 and perf["total_wins"] == 3 and perf["total_losses"] == 3
    assert perf["win_rate"] == 50.0
    assert perf["max_drawdown_pct"] > 0
    assert len(perf["equity_curve"]) == 12
    assert perf["net_pnl_pct"] == pytest.approx(0.913, abs=0.01)

    live = c.get("/api/trades?source=live").json()["trades"]
    assert len(live) == 2
    assert {t["key"] for t in live} == {
        x[1797206400000 + 2 * 3600_000]["decision"],
        x[1797206400000 + 8 * 3600_000]["decision"],
    }


def test_live_trades_match_their_decision_orders(built):
    """live 真实成交必须引用同一个订单（entry/sl/tp/方向/策略/版本一致）；
    与 audit 的差异只允许在 exit/pnl（滑点级）。loop_state 的 pending 持仓也来自 10:00 决策。"""
    import json
    root, rows = built
    xroot = root / "XAUTUSDT"

    def _read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    live = [json.loads(line) for line in (xroot / "live" / "trades.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(live) == 2
    for t in live:
        r = next(r for r in rows["XAUTUSDT"] if r["decision"] == t["decision_key"])
        dec = _read(xroot / "decision" / f"{r['ts_name']}_{r['decision']}.json")
        order = dec["chosen"]["order"]
        assert t["direction"] == order["direction"]
        assert t["entry"] == order["entry"] and t["sl"] == order["sl"] and t["tp"] == order["tp"]
        assert t["strategy_id"] == dec["chosen"]["strategy_id"]
        assert t["strategy_version"] == dec["chosen"]["strategy_version"]
        assert t["decision_ts"] == r["ts"]
        aud = _read(xroot / "audit" / f"{r['ts_name']}_{r['audit']}.json")
        assert t["exit_reason"] == aud["outcome"]["exit_reason"]
        assert t["exit_reason"] in ("tp", "sl")
        assert t["pnl_r"] < aud["outcome"]["pnl_r"]                 # 滑点：真实成交略差
        assert abs(t["pnl_r"] - aud["outcome"]["pnl_r"]) < 0.2
        # live exit 在 audit exit 的不利一侧（滑点方向正确）
        aud_exit = aud["outcome"]["exit_price"]
        assert (t["exit_price"] >= aud_exit) if t["direction"] == "SHORT" else (t["exit_price"] <= aud_exit)

    st = _read(xroot / "live" / "loop_state.json")
    ld = st["last_decision"]
    r10 = next(r for r in rows["XAUTUSDT"] if r["decision"] == ld["key"])
    assert r10["ts_name"] == "20261214T100000Z"
    d10 = _read(xroot / "decision" / f"{r10['ts_name']}_{r10['decision']}.json")
    p, o10 = st["position"], d10["chosen"]["order"]
    assert p["status"] == "pending" and p["direction"] == o10["direction"]
    assert p["entry"] == o10["entry"] and p["sl"] == o10["sl"] and p["tp"] == o10["tp"]
    assert p["meta"]["decision_key"] == r10["decision"]
    assert [e["event"] for e in st["events"]].count("exit") == 2


def test_history_and_audit_history(mock_root, rows):
    c = TestClient(app)
    x = _by_ts(rows, "XAUTUSDT")
    runs = c.get("/api/history/XAUTUSDT?limit=20").json()["runs"]
    assert len(runs) == 10
    assert runs[0]["key"] == x[1797206400000 + 10 * 3600_000]["decision"]
    assert runs[0]["status"] == "open" and runs[0]["macro"] == "TREND_UP"
    audits = c.get("/api/audit-history/XAUTUSDT?limit=20").json()["audits"]
    assert len(audits) == 6
    assert {a["exit_reason"] for a in audits} == {"tp", "sl", "no_fill"}


def test_pulse_history(mock_root):
    c = TestClient(app)
    s = c.get("/api/pulse-history?limit=100").json()["series"]
    assert len(s["XAUTUSDT"]) == 10 and len(s["BTCUSDT"]) == 6
    assert s["XAUTUSDT"][0]["direction"] == "HOLD"
    assert s["XAUTUSDT"][1]["confluence_score"] is not None


def test_logs_from_mock(mock_root):
    c = TestClient(app)
    d = c.get("/api/logs?limit=200").json()
    comps = set(d["components"])
    assert {"history", "feature", "read", "decision", "audit", "patch", "live", "server", "job"} <= comps
    assert any(r["component"] == "read" and r["level"] == "error" for r in d["logs"])
    assert any(r["component"] == "audit" and r["event"] == "outcome" for r in d["logs"])
    assert d["summary"]
    only_live = c.get("/api/logs?component=live&limit=200").json()["logs"]
    assert only_live and all(r["component"] == "live" for r in only_live)


def test_audit_status_counts_and_up_to_date(mock_root):
    c = TestClient(app)
    st = c.get("/api/audits/status?symbol=XAUTUSDT").json()
    assert st["running"] is False and st["up_to_date"] is True and st["pending"] == 0
    assert st["decisions"] == 10 and st["hold"] == 2 and st["orders"] == 8
    assert st["resolved"] == 6 and st["open"] == 2          # open(1) + pending(1)
    b = c.get("/api/audits/status?symbol=BTCUSDT").json()
    assert b["decisions"] == 6 and b["hold"] == 2 and b["orders"] == 4
    assert b["resolved"] == 3 and b["open"] == 1
    res = c.post("/api/audits/run?symbol=XAUTUSDT").json()
    assert res["started"] is False and res["up_to_date"] is True


def test_run_plan_preview(mock_root, rows):
    c = TestClient(app)
    x = _by_ts(rows, "XAUTUSDT")
    r = x[1797206400000 + 4 * 3600_000]
    plan = c.get(f"/api/run/plan/XAUTUSDT?ts={r['ts']}&strategies=vp_trend,vp_range").json()
    assert plan["window_ok"] is True and plan["needs_history"] is False
    assert plan["feature"] == {"key": r["feature"], "exists": True}
    assert plan["read"]["key"] == r["read"] and plan["read"]["exists"] is True
    assert plan["decision"] == {"key": r["decision"], "exists": True}
    assert plan["would_call_llm"] == 0
    # 本地 history 没覆盖到 → needs_history
    late = c.get(f"/api/run/plan/XAUTUSDT?ts={r['ts'] + 30 * 86_400_000}").json()
    assert late["window_ok"] is False and late["needs_history"] is True
    assert c.get("/api/run/plan/XAUTUSDT?ts=not-a-ts").status_code == 400


def test_patches_history(mock_root, rows):
    c = TestClient(app)
    d = c.get("/api/patches/XAUTUSDT").json()
    assert d["symbol"] == "XAUTUSDT"
    assert d["selection"] == {"decisions": 10, "orders": 8, "audits": 6}
    assert d["default_grid"]["structural_buffer_atr"]
    assert [p["run_id"] for p in d["patches"]] == ["20261215_120000", "20261214_180000"]
    assert d["patches"][0]["accepted"] is True and d["patches"][1]["accepted"] is False
    assert c.get("/api/patches/NOPE").status_code == 404


def test_loop_status_idle(mock_root):
    c = TestClient(app)
    assert c.get("/api/loop/status").json()["running"] is False
