"""Step 1 raw data QA / dataset manifest：干净通过，缺口/坏 OHLC/重复/缺失派生要报出。"""
from __future__ import annotations

from src.pipeline import data_qa
from src.pipeline.data import load_system_config
from src.store import history, manifest
from src.store.io import write_jsonl

SYM = "BTCUSDT"
T0 = 1796083200000
M15, H1 = 900_000, 3_600_000


def _cfg(tmp_path):
    cfg = load_system_config()
    return {**cfg, "data": {**cfg["data"], "root": str(tmp_path)}}


def _bar(t, iv, bad=False):
    lo, hi = (100.0, 101.0) if not bad else (102.0, 101.0)
    return {"open_time": t, "open": 100.5, "high": hi, "low": lo, "close": 100.8,
            "volume": 10.0, "close_time": t + iv - 1, "quote_volume": 1000.0,
            "trades": 5, "taker_buy_base": 4.0, "taker_buy_quote": 400.0}


def _root(tmp_path):
    cfg = _cfg(tmp_path)
    manifest.ensure_manifest(SYM, cfg)
    m15 = [_bar(T0 + i * M15, M15) for i in range(8)]
    h1 = [_bar(T0 + i * H1, H1) for i in range(2)]
    write_jsonl(history.klines_path(SYM, "15m", cfg), m15)
    write_jsonl(history.klines_path(SYM, "1h", cfg), h1)
    for kind, val in (("open_interest", 1000.0), ("long_short_ratio", 1.2), ("funding_rate", 0.0001)):
        write_jsonl(history.derived_path(SYM, kind, cfg),
                    [{"ts": T0 + i * H1, **{kind: val}} for i in range(2)])
    return cfg


def test_clean_root_passes_and_hashes(tmp_path):
    cfg = _root(tmp_path)
    s = data_qa.summarize_symbol(SYM, tmp_path, cfg)
    assert s["ok"] is True and s["issues"] == []
    km = {k["interval"]: k for k in s["klines"]}
    assert km["15m"]["rows"] == 8 and km["15m"]["gaps"] == 0 and km["1h"]["rows"] == 2
    assert km["15m"]["sha256"] and s["derived"]["open_interest"]["rows"] == 2
    # liquidations 不采 → 只 note、不算失败
    assert any("liquidations" in n for n in s["notes"])
    man = data_qa.build_dataset_manifest(tmp_path, cfg, [SYM])
    assert man["ok"] is True and man["dataset_version"] == "raw_v1"
    assert man["symbols"][0]["symbol"] == SYM and man["profile"]["id"] == "15m_1h"


def test_detects_gap_dup_bad_ohlc_and_missing_derived(tmp_path):
    cfg = _root(tmp_path)
    rows = history.load_klines(SYM, "15m", cfg)
    rows[2] = _bar(rows[2]["open_time"], M15, bad=True)      # 坏 OHLC
    rows.append(dict(rows[-1]))                              # 重复
    rows = rows[:1] + rows[2:]                               # 去掉第 2 根 → 缺口；坏 OHLC 保留
    write_jsonl(history.klines_path(SYM, "15m", cfg), rows)
    history.derived_path(SYM, "funding_rate", cfg).unlink()
    s = data_qa.summarize_symbol(SYM, tmp_path, cfg)
    assert s["ok"] is False
    joined = " | ".join(s["issues"])
    assert "缺口" in joined and "重复" in joined and "OHLC" in joined and "funding_rate" in joined
