"""决策数据集统一视图（dataset.load_dataset）：decisions + reads + outcomes 对齐。"""
from src.backtest.dataset import load_dataset


def test_load_dataset_aligns_reads_and_outcomes():
    rows = load_dataset("XAUTUSDT")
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
