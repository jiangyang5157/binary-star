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
    assert perf["net_pnl_pct"] == pytest.approx(-1.754, abs=0.01)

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
    # 最近审计表需要策略/方向/入场/出场（join decision）
    assert {a["strategy_id"] for a in audits} == {"vp_trend", "vp_range"}
    assert {a["direction"] for a in audits} == {"LONG", "SHORT"}
    assert all(a["entry"] is not None for a in audits)
    assert any(a["exit_price"] is not None for a in audits)


def test_pulse_history(mock_root):
    c = TestClient(app)
    s = c.get("/api/pulse-history?limit=100").json()["series"]
    assert len(s["XAUTUSDT"]) == 10 and len(s["BTCUSDT"]) == 6
    assert s["XAUTUSDT"][0]["direction"] == "HOLD"
    assert s["XAUTUSDT"][1]["confluence_score"] is not None


def test_logs_from_mock(mock_root):
    c = TestClient(app)
    # Logs 页拉 limit=5000，与 summary 的 read_logs(limit=5000) 同源（修 error 卡计数 97 vs 点开 0 的错位）
    assert c.get("/api/logs?limit=5000").status_code == 200
    assert c.get("/api/logs?limit=5001").status_code == 422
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
    assert st["kinds"] == {"tp": 2, "sl": 2, "no_fill": 2, "open": 2, "hold": 2}
    assert st["policy_hash"] and len(st["policy_hash"]) == 12
    b = c.get("/api/audits/status?symbol=BTCUSDT").json()
    assert b["decisions"] == 6 and b["hold"] == 2 and b["orders"] == 4
    assert b["resolved"] == 3 and b["open"] == 1
    assert b["kinds"] == {"tp": 1, "sl": 1, "no_fill": 1, "open": 1, "hold": 2}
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
    sel = d["selection"]
    assert (sel["decisions"], sel["orders"], sel["audits"], sel["closed"]) == (10, 8, 6, 4)
    assert sel["total_decisions"] == 10
    assert sel["range"] == {"from": None, "to": None, "all": True}
    # 70/30 时间序切分：train 01:00–07:00（已结算 3）、test 08:00–10:00（已结算 1：08:00 sl）
    assert sel["split"] == {"train": 7, "test": 3, "train_closed": 3, "test_closed": 1}
    assert (sel["min_fills"], sel["min_fills_test"]) == (15, 5)
    assert sel["orders_unresolved"] == 2
    assert sel["range_decisions"] == 10 and sel["total_decisions"] == 10
    assert sel["skipped_stale"] == 0 and sel["skipped_window"] == 0
    assert sel["exit_policy_hash"] and len(sel["exit_policy_hash"]) == 12
    # 各策略 baseline 统计（决定进化哪个策略）：orders/chosen_orders/fills/closed + train/test 拆分
    bs = sel["by_strategy"]
    assert set(bs) == {"vp_range", "vp_trend"}
    assert sum(x["chosen_orders"] for x in bs.values()) == sel["orders"]
    assert sum(x["closed"] for x in bs.values()) == sel["closed"]
    assert bs["vp_trend"]["chosen_orders"] == 5 and bs["vp_range"]["chosen_orders"] == 3
    assert bs["vp_trend"]["orders"] == 5 and bs["vp_range"]["orders"] == 3
    assert bs["vp_trend"]["closed"] + bs["vp_range"]["closed"] == 4
    assert bs["vp_trend"]["train"]["closed"] + bs["vp_trend"]["test"]["closed"] == bs["vp_trend"]["closed"]
    assert bs["vp_trend"]["orders"] >= bs["vp_trend"]["chosen_orders"]
    assert bs["vp_trend"]["total_r"] == pytest.approx(-1.9798, abs=0.02) and bs["vp_range"]["total_r"] == pytest.approx(1.5001, abs=0.02)
    assert d["thresholds"] == {"min_fills": 15, "min_fills_test": 5, "margin": 1.0}
    assert d["grid_limits"]["max_candidates"] == 60
    assert "default_grid" not in d   # 不再有默认网格（网格必须自己填）
    # 「刷新已有范围」：已有 decisions 的范围（区别于 raw 支持的全量）
    assert sel["existing_range"] == {"count": 10, "from_ts": 1797210000000, "to_ts": 1797242400000,
                                     "from": "2026-12-14T01:00:00+00:00", "to": "2026-12-14T10:00:00+00:00",
                                     "span_days": 0.38}
    # 当前生效配置（策略 global + 该 symbol exit 生效/覆盖）+ 影响 symbol
    cc = d["current_config"]
    # per-symbol 覆盖模型：策略参数 = global 默认 ⊕ 该 symbol 覆盖；apply 只写本 symbol
    assert cc["strategy"] == "vp_trend"
    assert cc["scope"] == {"strategy": "symbol:XAUTUSDT", "exit": "symbol:XAUTUSDT"}
    assert cc["affected_symbols"] == ["XAUTUSDT"] and d["affected_symbols"] == ["XAUTUSDT"]
    # 生效值随真实 config（含 per-symbol 覆盖）动态断言，不硬编码（否则一 apply 测试就挂）
    from src.execution.exit_policy import load_exit_policy
    from src.strategies.base import load_strategy_config, strategy_hash

    g_cfg = load_strategy_config("vp_trend")
    e_cfg = load_strategy_config("vp_trend", "XAUTUSDT")
    epol = load_exit_policy(symbol="XAUTUSDT")
    for k in cc["params"]:
        assert cc["params"][k] == e_cfg[k], k
        assert cc["params_global"][k] == g_cfg[k], k
    assert cc["params_override"] == {k: e_cfg[k] for k in cc["params"] if e_cfg[k] != g_cfg[k]}
    assert "min_rr" in cc["param_docs"] and cc["param_docs"]["min_rr"]
    assert cc["param_sources"]["min_rr"] == ("symbol" if e_cfg["min_rr"] != g_cfg["min_rr"] else "global")
    assert cc["strategy_version"] == strategy_hash("vp_trend", "XAUTUSDT")
    assert cc["global_strategy_version"] == strategy_hash("vp_trend")
    assert cc["exit"]["effective"]["breakeven_r"] == epol.breakeven_r
    assert cc["exit"]["effective"]["trail_distance_r"] == epol.trail_distance_r
    assert cc["exit"]["effective"]["trail_start_r"] == epol.trail_start_r
    assert "breakeven_r" in cc["exit"]["overrides"]   # XAUT 覆盖了 breakeven_r（1.5）
    assert cc["exit"]["exit_policy_hash"] == sel["exit_policy_hash"]
    # 报告评估时的版本/exit hash vs 当前配置：mock 报告用当前版本生成 → ok=True；未写回 → applied_drift=None
    cm = d["patches"][0]["config_match"]
    assert cm["ok"] is True and cm["strategy_match"] is True and cm["exit_match"] is True
    assert cm["recorded_strategy_version"] == cc["strategy_version"]
    assert cm["recorded_exit_hash"] == sel["exit_policy_hash"] and cm["applied_drift"] is None
    # 按 strategy 查询当前配置（UI 的 j-strategy 变化时用）
    d2 = c.get("/api/patches/XAUTUSDT?strategy=vp_range").json()
    assert d2["current_config"]["strategy"] == "vp_range" and d2["current_config"]["params"].get("min_rr") is not None
    assert [p["run_id"] for p in d["patches"]] == ["20261215_120000", "20261214_180000"]
    assert d["patches"][0]["accepted"] is True and d["patches"][1]["accepted"] is False
    assert c.get("/api/patches/NOPE").status_code == 404

    # From/To 只影响 selection（范围预览），patch 历史不变
    r = c.get("/api/patches/XAUTUSDT?ts_from=2026-12-14T03:00:00%2B00:00&ts_to=2026-12-14T06:00:00%2B00:00").json()
    rs = r["selection"]
    assert (rs["decisions"], rs["orders"], rs["audits"], rs["closed"]) == (4, 4, 3, 2)
    assert rs["range"]["all"] is False and rs["range"]["from"].startswith("2026-12-14T03:00")
    assert rs["split"] == {"train": 2, "test": 2, "train_closed": 1, "test_closed": 1}
    assert rs["total_decisions"] == 10 and rs["range_decisions"] == 4
    assert (rs["skipped_stale"], rs["skipped_window"]) == (0, 0)
    assert [p["run_id"] for p in r["patches"]] == ["20261215_120000", "20261214_180000"]
    # 空范围
    e = c.get("/api/patches/XAUTUSDT?ts_from=2030-01-01T00:00:00%2B00:00").json()["selection"]
    assert e["decisions"] == 0 and e["split"] == {"train": 0, "test": 0, "train_closed": 0, "test_closed": 0}


def test_loop_status_idle(mock_root):
    c = TestClient(app)
    assert c.get("/api/loop/status").json()["running"] is False


def test_sessions_server_side_filters_and_summary(mock_root, rows):
    c = TestClient(app)
    all_ = c.get("/api/sessions?limit=100").json()
    assert all_["summary"]["total"] == 16
    s = all_["summary"]
    assert (s["hold"], s["tp"], s["sl"], s["no_fill"], s["open"]) == (4, 3, 3, 3, 3)
    assert s["orders"] == 12 and s["resolved"] == 9 and s["closed"] == 6
    assert s["wins"] == 3 and s["win_rate"] == 50.0 and s["net_r"] == pytest.approx(-1.754, abs=0.01)

    tp = c.get("/api/sessions?limit=100&result=tp").json()
    assert tp["total"] == 3 and all(r["result"] == "tp" for r in tp["sessions"])
    assert tp["summary"]["resolved"] == 3
    hold = c.get("/api/sessions?limit=100&result=hold").json()
    assert hold["total"] == 4 and all(r["kind"] == "hold" and r["verdict"] == "HOLD" for r in hold["sessions"])
    assert hold["summary"]["orders"] == 0
    sl_x = c.get("/api/sessions?limit=100&symbol=XAUTUSDT&result=sl").json()
    assert sl_x["total"] == 2
    rng = c.get("/api/sessions?limit=100&strategy=vp_range").json()
    assert rng["total"] == 4 and all(r["strategy"] == "vp_range" for r in rng["sessions"])
    short = c.get("/api/sessions?limit=100&direction=SHORT").json()
    assert short["total"] == 5 and all(r["opinion"] == "SHORT" for r in short["sessions"])
    q = c.get(f"/api/sessions?q={rows['XAUTUSDT'][1]['decision']}").json()
    assert q["total"] == 1 and q["sessions"][0]["filename"] == rows["XAUTUSDT"][1]["decision"]
    # 过滤后分页仍准确
    page = c.get("/api/sessions?limit=2&offset=0&result=tp").json()
    assert page["total"] == 3 and len(page["sessions"]) == 2 and page["has_more"] is True


def test_dataset_status_fresh_and_stale(built, mock_root, tmp_path, monkeypatch):
    import json
    import shutil

    from src.store import keys

    c = TestClient(app)
    st = c.get("/api/dataset/status/XAUTUSDT").json()
    assert st["up_to_date"] is True and st["stale"] == {"strategy": 0, "read": 0, "distill": 0}
    assert st["decisions"] == 10 and st["audit"] == {"orders": 8, "resolved": 6, "open": 2}
    assert st["latest_ts"] == "2026-12-14T10:00:00+00:00"
    assert st["kinds"] == {"hold": 2, "tp": 2, "sl": 2, "no_fill": 2, "open": 2}
    assert st["history"]["micro_bars"] == 429 and st["history"]["macro_bars"] == 371
    assert st["history"]["start"] and st["history"]["end"]
    assert st["current"]["strategies"] == keys.strategy_versions(["vp_range", "vp_trend"], "XAUTUSDT")  # per-symbol 生效版本
    assert st["stale_range"] is None          # 全新鲜 → 无旧版本范围
    assert c.get("/api/dataset/status/NOPE").status_code == 404

    # 造一个"旧版本"的 read（改 model）→ stale.read 计数 + up_to_date False
    root = tmp_path / "stale"
    shutil.copytree(built[0], root)
    reads = sorted((root / "XAUTUSDT" / "read").glob("*.json"))
    rec = json.loads(reads[0].read_text(encoding="utf-8"))
    rec["model"] = "old-model"
    reads[0].write_text(json.dumps(rec), encoding="utf-8")
    monkeypatch.setenv("BINARY_STAR_DATA_ROOT", str(root))
    st2 = c.get("/api/dataset/status/XAUTUSDT").json()
    assert st2["stale"]["read"] == 1 and st2["up_to_date"] is False
    # 旧版本范围：给横幅「刷新这 N 个」带范围跳 Run 页（1 条 → from==to）
    sr = st2["stale_range"]
    assert sr["count"] == 1 and sr["from"] == sr["to"] and sr["from_ts"] == sr["to_ts"]
    assert sr["from"].startswith("2026-12-14T") and sr["from"].endswith("+00:00")
    # 再让一个 decision 的策略版本变旧 → stale.strategy + 范围（至少覆盖那条旧 read 的 ts）
    decs = sorted((root / "XAUTUSDT" / "decision").glob("*.json"))
    drec = json.loads(decs[0].read_text(encoding="utf-8"))
    drec["strategies"] = {"vp_range": "old-range-v", "vp_trend": "old-trend-v"}
    decs[0].write_text(json.dumps(drec), encoding="utf-8")
    st3 = c.get("/api/dataset/status/XAUTUSDT").json()
    assert st3["stale"]["strategy"] == 1
    sr3 = st3["stale_range"]
    assert sr3["count"] >= 1 and sr3["count"] <= 2
    assert sr3["from_ts"] <= sr3["to_ts"] and sr3["from"].endswith("+00:00")
    # decision 详情里也标记 stale
    key = json.loads(reads[0].read_text(encoding="utf-8"))
    assert key["model"] == "old-model"


def test_decision_detail_traceability_and_live_compare(mock_root, rows):
    c = TestClient(app)
    x = _by_ts(rows, "XAUTUSDT")
    tp = c.get(f"/api/decisions/{x[1797206400000 + 2 * 3600_000]['decision']}").json()
    assert tp["kind"] == "tp" and tp["decided_at"] == "2026-12-14T02:15:00+00:00"
    assert tp["read_meta"]["distill_version"] and tp["read_meta"]["model"] == "deepseek-flash"
    assert tp["versions"]["stale"] == {"strategy": False, "read": False, "distill": False}
    assert tp["versions"]["current"]["strategies"]
    live = tp["live_trades"]
    assert len(live) == 1
    order = tp["chosen"]["order"]
    assert live[0]["entry"] == order["entry"] and live[0]["sl"] == order["sl"] and live[0]["tp"] == order["tp"]
    assert live[0]["pnl_r"] < tp["chosen"]["result"]["pnl_r"]        # 真实成交略差（滑点）
    assert live[0]["decision_key"] == x[1797206400000 + 2 * 3600_000]["decision"]
    # hold / open / pending 的 kind
    hold = c.get(f"/api/decisions/{x[1797206400000 + 1 * 3600_000]['decision']}").json()
    assert hold["kind"] == "hold" and hold["live_trades"] == []
    op = c.get(f"/api/decisions/{x[1797206400000 + 5 * 3600_000]['decision']}").json()
    assert op["kind"] == "open"
    pend = c.get(f"/api/decisions/{x[1797206400000 + 10 * 3600_000]['decision']}").json()
    assert pend["kind"] == "open" and pend["chosen"] is not None


def test_gate_kind_position_meta_and_last_trade(mock_root, rows):
    c = TestClient(app)
    x = _by_ts(rows, "XAUTUSDT")
    syms = {s["symbol"]: s for s in c.get("/api/gate").json()["symbols"]}
    g = syms["XAUTUSDT"]
    assert g["kind"] == "open" and g["result"] is None
    pos = g["position"]
    assert pos["status"] == "pending"
    assert pos["decision_key"] == x[1797206400000 + 10 * 3600_000]["decision"]
    assert pos["strategy_id"] == "vp_trend"
    lt = g["last_trade"]
    assert lt["decision_key"] == x[1797206400000 + 8 * 3600_000]["decision"]
    assert lt["exit_reason"] == "sl" and lt["pnl_r"] < 0
    b = syms["BTCUSDT"]
    assert b["kind"] == "hold" and b["last_trade"] is None


def test_health_lists_strategies_and_logs_window(mock_root, monkeypatch):
    # mock 日志时间固定在 2026-12-14 11:00–12:00Z；把 log_summary 的"现在"冻结到 2026-12-15 00:00Z，
    # 否则真实时间过了 12-15 12:00Z 后它们就掉出 24h 窗口（时间炸弹测试；2026-12-16 发现并修）
    import datetime as _dt
    from src.utils import run_log

    class _FixedDT(_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return _dt.datetime(2026, 12, 15, 0, 0, tzinfo=_dt.timezone.utc)

    monkeypatch.setattr(run_log, "datetime", _FixedDT)
    c = TestClient(app)
    h = c.get("/api/health").json()
    assert h["strategies"] == ["vp_range", "vp_trend"]
    d = c.get("/api/logs?limit=300&window=43200").json()
    assert d["summary"]["window_minutes"] == 43200
    assert d["summary"]["read"]["calls"] == 10            # 10 条 read/call（批量回放）
    assert d["summary"]["read"]["errors"] == 1            # read/error
    # 默认窗口 24h：mock 的日志（约 14h 前）仍应被计入
    d2 = c.get("/api/logs?limit=300").json()
    assert d2["summary"]["window_minutes"] == 1440
    assert d2["summary"]["read"]["calls"] == 10


def test_single_decision_audit_endpoint(mock_root, rows):
    c = TestClient(app)
    x = _by_ts(rows, "XAUTUSDT")
    tp_key = x[1797206400000 + 2 * 3600_000]["decision"]
    r = c.post(f"/api/audits/run?symbol=XAUTUSDT&decision_key={tp_key}").json()
    assert r["status"] == "resolved" and r["up_to_date"] is True and r["started"] is False
    hold_key = x[1797206400000 + 1 * 3600_000]["decision"]
    r2 = c.post(f"/api/audits/run?symbol=XAUTUSDT&decision_key={hold_key}").json()
    assert r2["status"] == "hold" and r2["up_to_date"] is True
    nf_key = x[1797206400000 + 4 * 3600_000]["decision"]
    r3 = c.post(f"/api/audits/run?symbol=XAUTUSDT&decision_key={nf_key}").json()
    assert r3["status"] == "resolved" and r3["key"] == x[1797206400000 + 4 * 3600_000]["audit"]
    assert c.post("/api/audits/run?symbol=XAUTUSDT&decision_key=deadbeef").status_code == 404


def test_performance_by_strategy(mock_root):
    c = TestClient(app)
    p = c.get("/api/performance").json()
    bs = p["by_strategy"]
    assert set(bs) == {"vp_range", "vp_trend"}
    assert bs["vp_range"]["orders"] == 4 and bs["vp_range"]["wins"] == 1
    assert bs["vp_range"]["total_r"] == pytest.approx(1.5, abs=0.01)
    assert bs["vp_trend"]["orders"] == 8 and bs["vp_trend"]["wins"] == 2
    assert bs["vp_trend"]["total_r"] == pytest.approx(-3.254, abs=0.01)
    assert bs["vp_trend"]["win_rate"] == 40.0


def test_backtest_plan_preview(mock_root, monkeypatch):
    """回测窗口预检（0 写入 / 0 LLM）：合法 ts、新建/复用计数、窗口不足提示、混采样率提示、缺 key 预检失败。"""
    c = TestClient(app)
    p = c.get("/api/backtest/plan/XAUTUSDT?all=1").json()
    assert p["window"]["step"] == 4 and p["window"]["manifest_step"] == 4
    assert p["grid"]["n"] == 36
    assert p["counts"] == {"feature_new": 26, "read_new": 26, "read_reuse": 10,
                           "decision_new": 26, "decision_reuse": 10}
    assert p["existing"] == {"decisions": 10, "orders": 8, "audits": 6}
    assert p["existing_range"] == {"count": 10, "from_ts": 1797210000000, "to_ts": 1797242400000,
                                   "from": "2026-12-14T01:00:00+00:00", "to": "2026-12-14T10:00:00+00:00",
                                   "span_days": 0.38}
    assert p["history"]["micro_bars"] == 429 and p["history"]["macro_bars"] == 371
    assert p["preflight"]["ok"] is True
    assert p["estimate"]["llm_calls"] == 26 and p["estimate"]["avg_seconds"] > 0
    assert p["fetch"]["from"] < p["window"]["to"] and p["fetch"]["to"] == p["window"]["to"]

    # 指定窗口 03:00→10:00：mock 已有 8 个决策 → 全部复用、raw 覆盖
    p2 = c.get("/api/backtest/plan/XAUTUSDT"
               "?ts_from=2026-12-14T03:00:00%2B00:00&ts_to=2026-12-14T10:00:00%2B00:00").json()
    assert p2["grid"]["n"] == 8 and p2["grid"]["requested"] == 8 and p2["grid"]["skipped"] == 0
    assert p2["counts"]["read_new"] == 0 and p2["counts"]["read_reuse"] == 8
    assert p2["history"]["covers"] is True
    assert p2["preflight"]["errors"] == [] and p2["preflight"]["warnings"] == []

    # 别名 from/to 与 ts_from/ts_to 等价（防参数名不匹配被静默忽略 → 落回默认最近 N 天）
    pa = c.get("/api/backtest/plan/XAUTUSDT"
               "?from=2026-12-14T03:00:00%2B00:00&to=2026-12-14T10:00:00%2B00:00").json()
    assert pa["window"]["from"] == p2["window"]["from"] and pa["window"]["to"] == p2["window"]["to"]
    assert pa["grid"]["n"] == p2["grid"]["n"] == 8 and pa["counts"]["read_new"] == 0
    assert pa["window"]["days"] is None

    # 窗口向前扩到 raw 之前 → 部分 ts 因窗口未满被跳过 + raw 起点提示 + covers False
    p3 = c.get("/api/backtest/plan/XAUTUSDT"
               "?ts_from=2026-12-12T00:00:00%2B00:00&ts_to=2026-12-14T10:00:00%2B00:00").json()
    assert p3["grid"]["requested"] == 59 and p3["grid"]["n"] == 35 and p3["grid"]["skipped"] == 24
    assert p3["history"]["covers"] is False
    assert any("跳过" in w for w in p3["preflight"]["warnings"])

    # 改步长 + 已有数据 → 混采样率警告
    p4 = c.get("/api/backtest/plan/XAUTUSDT?all=1&step=2").json()
    assert p4["window"]["step"] == 2 and p4["window"]["manifest_step"] == 4
    assert any("混入不同采样率" in w for w in p4["preflight"]["warnings"])

    assert c.get("/api/backtest/plan/NOPE").status_code == 404

    # 缺 LLM key → 预检失败（errors，不启动）
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    p5 = c.get("/api/backtest/plan/XAUTUSDT?all=1").json()
    assert p5["preflight"]["ok"] is False
    assert p5["preflight"]["llm_key_ok"] is False
    assert any("DEEPSEEK_API_KEY" in e for e in p5["preflight"]["errors"])


def test_job_cmd_kinds():
    import sys

    from src.dashboard.api.core import _job_cmd

    h = _job_cmd("history", "XAUTUSDT", "vp_trend", "", "", False,
                 "2026-12-14T03:00:00+00:00", "2026-12-15T02:30:00+00:00")
    assert h[:4] == [sys.executable, "-m", "src.stages.history", "XAUTUSDT"]
    assert h[h.index("--from") + 1] == "2026-12-14T03:00:00+00:00"
    assert h[h.index("--to") + 1] == "2026-12-15T02:30:00+00:00"

    # P2e：run 只接受单策略（single_strategy 或 legacy 单值 strategies）；多值拒绝
    rs = _job_cmd("run", "XAUTUSDT", "vp_trend", "", "", False, "a", "b", 2, "", single_strategy="vp_trend")
    assert rs[:4] == [sys.executable, "-m", "src.stages.run", "XAUTUSDT"]
    assert "--progress" in rs and rs[rs.index("--step") + 1] == "2"
    assert "--strategy" in rs and rs[rs.index("--strategy") + 1] == "vp_trend"
    assert "--strategies" not in rs and rs[rs.index("--from") + 1] == "a" and rs[rs.index("--to") + 1] == "b"
    r1 = _job_cmd("run", "XAUTUSDT", "vp_trend", "", "", False, "a", "b", 2, "vp_trend")
    assert r1[r1.index("--strategy") + 1] == "vp_trend"
    import pytest as _pytest
    with _pytest.raises(ValueError, match="多值"):
        _job_cmd("run", "XAUTUSDT", "vp_trend", "", "", False, "a", "b", 2, "vp_trend,vp_range")

    e = _job_cmd("evolve", "XAUTUSDT", "vp_trend", '{"a":[1]}', "", False, "a", "b")
    assert e[2] == "src.stages.patch" and "--grid" in e and "--all" not in e
    e2 = _job_cmd("evolve", "XAUTUSDT", "vp_trend", "", "", True)
    assert "--all" in e2 and "--apply" in e2 and "--progress" not in e2
    assert "--llm-propose" not in e2 and "--eval-grid" not in e2

    # LLM 提议 + 对照手填网格 + 门槛
    e3 = _job_cmd("evolve", "XAUTUSDT", "vp_trend", '{"min_rr":[1.2]}', "", False, "a", "b",
                  mode="llm", min_fills=6, min_fills_test=3, include_grid=True)
    assert "--llm-propose" in e3 and "--eval-grid" in e3
    assert e3[e3.index("--min-fills") + 1] == "6"
    assert e3[e3.index("--min-fills-test") + 1] == "3"
    assert "--grid" in e3 and "--apply" not in e3
    e4 = _job_cmd("evolve", "XAUTUSDT", "vp_trend", "", "", False, mode="llm", include_grid=True)
    assert "--llm-propose" in e4 and "--eval-grid" in e4   # 空网格由 patch 校验报错（不静默忽略）


def test_start_evolve_llm_job_flags(mock_root, monkeypatch):
    """POST /api/jobs/run?kind=evolve：mode=llm + include_grid + min_fills → CLI 参数；mode 非法 400。"""
    import src.dashboard.api.core as core_mod

    calls = []

    class FakeProc:
        def __init__(self, cmd, **kw):
            calls.append(cmd)
            self.stdout = iter([])
            self.returncode = None
        def poll(self):
            return None
        def wait(self):
            self.returncode = 0
            return 0
        def kill(self):
            pass

    monkeypatch.setattr(core_mod.subprocess, "Popen", FakeProc)
    c = TestClient(app)
    try:
        assert c.post("/api/jobs/run?kind=evolve&symbol=XAUTUSDT&mode=nope").status_code == 400
        r = c.post("/api/jobs/run?kind=evolve&symbol=XAUTUSDT&strategy=vp_trend&mode=llm"
                   "&min_fills=6&min_fills_test=3&include_grid=1"
                   "&grid=%7B%22min_rr%22%3A%5B1.2%5D%7D"
                   "&ts_from=2026-12-14T01%3A00%3A00%2B00%3A00&ts_to=2026-12-14T07%3A00%3A00%2B00%3A00").json()
        assert r["started"] is True and r["kind"] == "evolve"
        cmd = calls[-1]
        assert cmd[2] == "src.stages.patch"
        assert "--llm-propose" in cmd and "--eval-grid" in cmd
        assert cmd[cmd.index("--min-fills") + 1] == "6"
        assert cmd[cmd.index("--min-fills-test") + 1] == "3"
        assert "--grid" in cmd and "--apply" not in cmd
        assert cmd[cmd.index("--from") + 1] == "2026-12-14T01:00:00+00:00"
        assert cmd[cmd.index("--to") + 1] == "2026-12-14T07:00:00+00:00"
        # 网格模式默认不带 --llm-propose（先清掉上一个假任务）
        core_mod._JOB.update({"proc": None, "kind": None, "symbol": None, "cmd": None,
                              "started_at": None, "output": "", "returncode": None})
        c.post("/api/jobs/run?kind=evolve&symbol=XAUTUSDT&mode=grid&min_fills=5&min_fills_test=2")
        cmd2 = calls[-1]
        assert "--llm-propose" not in cmd2 and "--eval-grid" not in cmd2
        assert cmd2[cmd2.index("--min-fills") + 1] == "5"
    finally:
        core_mod._JOB.update({"proc": None, "kind": None, "symbol": None, "cmd": None,
                              "started_at": None, "output": "", "returncode": None})


def test_uvicorn_reload_options():
    """默认 reload 但排除 tests/docs/scripts 等（改测试/文档不会重启服务）；--no-reload 可彻底关闭。"""
    from src.dashboard.server import RELOAD_EXCLUDES, uvicorn_kwargs

    on = uvicorn_kwargs(False)
    assert on["reload"] is True
    for d in ("tests", "docs", "scripts", "data", "mock", "backtest"):
        assert d in on["reload_excludes"], "reload excludes missing: " + d
    off = uvicorn_kwargs(True)
    assert off["reload"] is False
    assert RELOAD_EXCLUDES and off["reload_excludes"] == list(RELOAD_EXCLUDES)


def test_run_job_persists_grid_step_on_fresh_root(tmp_path, monkeypatch):
    """空根上首次跑 run：把 step 写进该 symbol 的 manifest（后续预检/补数据都沿用）。"""
    import json as _json

    import src.dashboard.api.core as core_mod

    monkeypatch.setenv("BINARY_STAR_DATA_ROOT", str(tmp_path))
    calls = []

    class FakeProc:
        def __init__(self, cmd, **kw):
            calls.append(cmd)
            self.stdout = iter([])
            self.returncode = None
        def poll(self):
            return None
        def wait(self):
            self.returncode = 0
            return 0
        def kill(self):
            pass

    monkeypatch.setattr(core_mod.subprocess, "Popen", FakeProc)
    c = TestClient(app)
    try:
        r = c.post("/api/jobs/run?kind=run&symbol=XAUTUSDT"
                   "&ts_from=2026-12-14T03:00:00%2B00:00&ts_to=2026-12-15T02:30:00%2B00:00"
                   "&step=2&strategies=vp_trend").json()
        assert r["started"] is True and r["kind"] == "run"
        assert calls and calls[0][2] == "src.stages.run"
        assert calls[0][calls[0].index("--step") + 1] == "2"
        m = _json.loads((tmp_path / "XAUTUSDT" / "manifest.json").read_text(encoding="utf-8"))
        assert m["default_grid_step"] == 2
        assert m["timeframes"] == {"macro": "1h", "micro": "15m"}
        st = c.get("/api/jobs/status").json()
        assert st["running"] is True and st["kind"] == "run" and st["symbol"] == "XAUTUSDT"
        assert c.post("/api/jobs/run?kind=nope&symbol=XAUTUSDT").status_code == 400
    finally:
        core_mod._JOB.update({"proc": None, "kind": None, "symbol": None, "cmd": None,
                              "started_at": None, "output": "", "returncode": None})


def test_audit_run_with_range_uses_from_to(tmp_path, monkeypatch):
    import src.dashboard.api.core as core_mod

    monkeypatch.setenv("BINARY_STAR_DATA_ROOT", str(tmp_path))
    calls = []

    class FakeProc:
        def __init__(self, cmd, **kw):
            calls.append(cmd)
            self.stdout = iter(["hello\n"])
            self.returncode = None
        def poll(self):
            return None
        def wait(self):
            self.returncode = 0
            return 0
        def kill(self):
            pass

    monkeypatch.setattr(core_mod.subprocess, "Popen", FakeProc)
    c = TestClient(app)
    try:
        r = c.post("/api/audits/run?symbol=XAUTUSDT"
                   "&ts_from=2026-12-14T03:00:00%2B00:00&ts_to=2026-12-15T02:30:00%2B00:00").json()
        assert r["started"] is True
        cmd = calls[0]
        assert cmd[2] == "src.stages.audit"
        assert cmd[cmd.index("--from") + 1] == "2026-12-14T03:00:00+00:00"
        assert cmd[cmd.index("--to") + 1] == "2026-12-15T02:30:00+00:00"
        assert "--all" not in cmd
        st = c.get("/api/audits/status?symbol=XAUTUSDT").json()
        assert st["running"] is True and st["ts_from"].startswith("2026-12-14")
        assert st["ts_to"].startswith("2026-12-15")
    finally:
        core_mod._AUDIT_PROC.update({"proc": None, "symbol": None, "strategies": [], "ts_from": "", "ts_to": "",
                                     "started_at": None, "output": "", "returncode": None})


def test_performance_by_confidence(mock_root):
    """按 read.macro_confidence 分桶（decisions→orders→resolved→胜率/avg R/total R）；avg_confidence 真实计算。"""
    c = TestClient(app)
    p = c.get("/api/performance").json()
    bc = p["by_confidence"]
    assert set(bc) == {"high", "medium", "low"}
    assert bc["high"] == {"decisions": 4, "orders": 4, "resolved": 3, "closed": 3, "wins": 3,
                          "losses": 0, "total_r": 3.833, "win_rate": 100.0, "avg_r": 1.278}
    assert bc["medium"] == {"decisions": 9, "orders": 7, "resolved": 6, "closed": 3, "wins": 0,
                            "losses": 3, "total_r": -5.588, "win_rate": 0.0, "avg_r": -1.863}
    assert bc["low"]["decisions"] == 3 and bc["low"]["orders"] == 1
    assert bc["low"]["win_rate"] is None and bc["low"]["avg_r"] is None
    # 分桶合计 = 总样本（HOLD 计入 decisions，不计入 orders）
    assert sum(b["decisions"] for b in bc.values()) == 16
    assert sum(b["orders"] for b in bc.values()) == 12
    assert sum(b["resolved"] for b in bc.values()) == 9
    assert sum(b["wins"] for b in bc.values()) == 3
    # 平均信心：high=1.0 / medium=0.5 / low=0.0，按 orders 计（4*1 + 7*0.5 + 1*0）/12
    assert p["avg_confidence"] == pytest.approx(0.625, abs=0.01)
    # 过滤 symbol 后只统计该 symbol
    x = c.get("/api/performance?symbol=XAUTUSDT").json()
    assert sum(b["decisions"] for b in x["by_confidence"].values()) == 10
    assert sum(b["orders"] for b in x["by_confidence"].values()) == 8
    # live 源没有 confidence → 空
    assert c.get("/api/performance?source=live").json()["by_confidence"] == {}


def test_decision_rows_cache_hit_and_invalidate(mock_root, monkeypatch):
    """decision_rows 缓存：同签名命中（不再重读全部产物）；新 audit 落盘后自动失效重算。"""
    from src.store import artifacts, query
    from src.store.paths import audit_dir

    query._DECISION_ROWS_CACHE.clear()
    n = {"calls": 0}
    real = artifacts.list_artifacts

    def counted(*a, **k):
        n["calls"] += 1
        return real(*a, **k)

    monkeypatch.setattr(artifacts, "list_artifacts", counted)
    r1 = query.decision_rows("XAUTUSDT")
    calls1 = n["calls"]
    assert len(r1) == 10 and calls1 >= 1
    r2 = query.decision_rows("XAUTUSDT")
    assert n["calls"] == calls1, "second call should hit cache"
    assert len(r2) == len(r1)
    # 新 audit 文件落盘 → 目录 mtime/数量变 → 缓存失效、重新计算；dummy 文件不匹配任何 audit key，不影响行数
    (audit_dir("XAUTUSDT") / "_cache_probe.json").write_text("{}", encoding="utf-8")
    r3 = query.decision_rows("XAUTUSDT")
    assert n["calls"] > calls1, "new artifact should invalidate cache"
    assert len(r3) == len(r1)
    query._DECISION_ROWS_CACHE.clear()
