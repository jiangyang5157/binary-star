"""决策数据集统一视图（dataset.load_dataset）：decisions + reads + outcomes 对齐。"""
import pytest

from src.backtest.dataset import load_dataset


def test_load_dataset_aligns_reads_and_outcomes():
    rows = load_dataset("XAUTUSDT")
    if not rows:
        pytest.skip("no local dataset under data/")
    assert rows, "XAUTUSDT 数据集应有决策点"
    for r in rows:
        assert set(r) >= {"key", "ts", "symbol", "read", "outcome"}
    keys = [r["key"] for r in rows]
    assert len(keys) == len(set(keys)), "decision key 应唯一"
    # 有 outcome 的决策应能取到 combined trade 或 None
    traded = [r for r in rows if r.get("outcome")]
    assert traded, "audit 后应有 outcome"


def test_dataset_is_chronological():
    rows = load_dataset("XAUTUSDT")
    ts = [int(r["ts"]) for r in rows]
    assert ts == sorted(ts)


def test_trades_carry_key_and_rr_for_scatter():
    """Performance scatter 需要 key（点击跳转）+ rr（x 轴）。"""
    from fastapi.testclient import TestClient
    import src.dashboard.server as S

    trades = TestClient(S.app).get("/api/trades").json()["trades"]
    if not trades:
        pytest.skip("no local audit data under data/")
    assert all("key" in t and "rr" in t for t in trades)


def test_decision_detail_carries_reference_price():
    from fastapi.testclient import TestClient
    import src.dashboard.server as S

    c = TestClient(S.app)
    trades = c.get("/api/trades").json()["trades"]
    if not trades:
        pytest.skip("no local audit data under data/")
    d = c.get(f"/api/decisions/{trades[0]['key']}").json()
    assert "reference_price" in d
    assert "chosen" in d


def test_dataset_merges_live_sidecar(tmp_path):
    """网格 ∪ live sidecar：live 行带 source=live/chosen/run_id；同 key 以网格为准。"""
    import json
    from src.backtest.read_cache import append_live_decision, features_key_from_dict
    from src.backtest.dataset import load_dataset

    cfg = {"data": {"root": str(tmp_path)}}
    base = tmp_path / "XAUTUSDT"
    (base / "reads").mkdir(parents=True)
    feats = {"symbol": "XAUTUSDT", "macro": {"a": 1}, "micro": {"last": {"open_time": 1000}}}
    key = features_key_from_dict(feats)
    (base / "reads" / f"{key}.json").write_text(
        json.dumps({"macro": "TREND_DOWN", "micro": "HOLD", "reasoning": "x"}))
    chosen = {"strategy_id": "vp_trend", "strategy_version": "v1", "reference_price": 10.5,
              "order": {"direction": "SHORT", "entry": 10, "tp": 9, "sl": 11, "rr": 2.0}}
    append_live_decision("XAUTUSDT", cfg, key, 1000, "20261214_130424", chosen)

    rows = load_dataset("XAUTUSDT", cfg)
    assert len(rows) == 1
    r = rows[0]
    assert r["source"] == "live" and r["key"] == key and r["outcome"] is None
    assert r["read"]["macro"] == "TREND_DOWN"
    assert r["chosen"]["strategy_id"] == "vp_trend" and r["run_id"] == "20261214_130424"

    # 网格里出现同 key → 以网格（有 outcome）为准，不重复
    (base / "reads" / "_decisions.json").write_text(
        json.dumps([{"index": 0, "timestamp": 1000, "features": feats}]))
    rows = load_dataset("XAUTUSDT", cfg)
    assert len(rows) == 1 and rows[0]["source"] == "grid"
