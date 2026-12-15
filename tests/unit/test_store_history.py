"""raw store（history）单元测试：merge / 区间查询 / ensure_history（假 client）/ 窗口。"""
from __future__ import annotations

from src.infrastructure.exchange.models import (
    FundingRateData, KlineData, OpenInterestData, RatioData,
)
from src.pipeline.data import load_system_config
from src.store import history
from src.store.io import write_jsonl

SYMBOL = "XAUTUSDT"
START = 1796083200000        # 2026-12-01T00:00:00Z
MICRO_MS = 900_000
MACRO_MS = 3_600_000


def _bar(t, iv, price=100.0):
    return {"open_time": t, "open": price, "high": price + 1.0, "low": price - 1.0,
            "close": price + 0.2, "volume": 10.0, "close_time": t + iv - 1}


class FakeBinance:
    """按请求区间生成 klines + derived（记录调用，便于断言"只拉缺的"）。"""

    def __init__(self):
        self.calls = []

    def fetch_historical_klines(self, symbol, interval, limit, **kwargs):
        iv = MICRO_MS if interval == "15m" else MACRO_MS
        a, b = int(kwargs["startTime"]), int(kwargs["endTime"])
        self.calls.append(("klines", interval, a, b))
        out, t = [], (a // iv) * iv
        while t <= b:
            price = 100.0 + ((t // iv) % 50) * 0.1
            out.append(KlineData(open_time=t, open=price, high=price + 1, low=price - 1,
                                 close=price + 0.2, volume=10.0, close_time=t + iv - 1))
            t += iv
        return out

    def fetch_open_interest(self, symbol, period="1h", limit=1000, **kwargs):
        a, b = int(kwargs["startTime"]), int(kwargs["endTime"])
        self.calls.append(("oi", a, b))
        return [OpenInterestData(symbol=symbol, open_interest=1000.0 + i, timestamp=t)
                for i, t in enumerate(range((a // MACRO_MS) * MACRO_MS, b + 1, MACRO_MS))]

    def fetch_long_short_ratio(self, symbol, period, limit=1000, **kwargs):
        a, b = int(kwargs["startTime"]), int(kwargs["endTime"])
        return [RatioData(long_short_ratio=1.1 + i * 0.01, timestamp=t)
                for i, t in enumerate(range((a // MACRO_MS) * MACRO_MS, b + 1, MACRO_MS))]

    def fetch_funding_rate(self, symbol, limit=1000, **kwargs):
        a, b = int(kwargs["startTime"]), int(kwargs["endTime"])
        return [FundingRateData(funding_rate=0.0001, timestamp=t)
                for t in range((a // MACRO_MS) * MACRO_MS, b + 1, 8 * MACRO_MS)]

    def fetch_liquidations(self, symbol, limit=100, **kwargs):
        return None


def _cfg(tmp_path):
    cfg = load_system_config()
    return {**cfg, "data": {**cfg["data"], "root": str(tmp_path)}}


def test_merge_klines_first_write_wins_and_sorted(tmp_path):
    cfg = _cfg(tmp_path)
    a = _bar(START, MICRO_MS, 100.0)
    b = _bar(START + MICRO_MS, MICRO_MS, 101.0)
    history.merge_klines(SYMBOL, "15m", [b, a], cfg)
    changed_b = dict(b, close=999.0)
    c = _bar(START + 2 * MICRO_MS, MICRO_MS, 102.0)
    history.merge_klines(SYMBOL, "15m", [changed_b, c], cfg)
    rows = history.load_klines(SYMBOL, "15m", cfg)
    assert [r["open_time"] for r in rows] == [START, START + MICRO_MS, START + 2 * MICRO_MS]
    assert rows[1]["close"] == b["close"]          # 已收 bar 不可变（first-write-wins）
    assert rows[2]["close"] == c["close"]


def test_load_filters_range(tmp_path):
    cfg = _cfg(tmp_path)
    rows = [_bar(START + i * MICRO_MS, MICRO_MS) for i in range(10)]
    write_jsonl(history.klines_path(SYMBOL, "15m", cfg), rows)
    got = history.load_klines(SYMBOL, "15m", cfg, start_ms=START + 2 * MICRO_MS,
                              end_ms=START + 5 * MICRO_MS)
    assert [r["open_time"] for r in got] == [START + i * MICRO_MS for i in range(2, 6)]


def test_merge_derived_dedupes(tmp_path):
    cfg = _cfg(tmp_path)
    history.merge_derived(SYMBOL, "open_interest", [{"ts": START, "open_interest": 1.0}], cfg)
    history.merge_derived(SYMBOL, "open_interest",
                          [{"ts": START, "open_interest": 9.0}, {"ts": START + MACRO_MS, "open_interest": 2.0}], cfg)
    rows = history.load_derived(SYMBOL, "open_interest", cfg)
    assert [r["open_interest"] for r in rows] == [1.0, 2.0]   # 已有 ts 不覆盖


def test_ensure_history_fetches_only_missing_and_derived(tmp_path):
    cfg = _cfg(tmp_path)
    end = START + 2 * 86_400_000            # 2 天
    client = FakeBinance()
    st = history.ensure_history(SYMBOL, cfg, start_ms=START, end_ms=end, client=client, log=False)
    assert st["fetched"] > 0
    micro = history.load_klines(SYMBOL, "15m", cfg)
    macro = history.load_klines(SYMBOL, "1h", cfg)
    # 只存已收盘 bar：最后一根 open_time + iv <= end
    assert micro[-1]["open_time"] + MICRO_MS <= end
    assert macro[-1]["open_time"] + MACRO_MS <= end
    assert len(micro) == 2 * 96 and len(macro) == 2 * 24   # 到 end 前一根（其收盘 ≤ end）
    assert history.load_derived(SYMBOL, "open_interest", cfg)
    assert history.load_derived(SYMBOL, "long_short_ratio", cfg)
    assert history.load_derived(SYMBOL, "funding_rate", cfg)
    # 再跑一次：没有缺的 → 0 次拉取
    client2 = FakeBinance()
    st2 = history.ensure_history(SYMBOL, cfg, start_ms=START, end_ms=end, client=client2, log=False)
    assert st2["fetched"] == 0 and client2.calls == []


def test_ensure_history_backfills_head(tmp_path):
    cfg = _cfg(tmp_path)
    client = FakeBinance()
    history.ensure_history(SYMBOL, cfg, start_ms=START + 86_400_000,
                           end_ms=START + 2 * 86_400_000, client=client, log=False)
    first = history.load_klines(SYMBOL, "15m", cfg)[0]["open_time"]
    # 回填更早一天：只拉缺的头部
    st = history.ensure_history(SYMBOL, cfg, start_ms=START,
                                end_ms=START + 2 * 86_400_000, client=client, log=False)
    assert history.load_klines(SYMBOL, "15m", cfg)[0]["open_time"] < first
    assert st["fetched"] > 0


def test_ensure_history_backfills_derived_head_and_tail(tmp_path):
    """raw 向前回填（如 43 天）时，派生也要补前段；新 ts 也要补最新段；覆盖已足则不再拉。"""
    cfg = _cfg(tmp_path)
    end = START + 10 * 86_400_000
    # 先只有最近 2 天的派生
    history.ensure_history(SYMBOL, cfg, start_ms=START + 8 * 86_400_000, end_ms=end,
                           client=FakeBinance(), log=False)
    assert history.load_derived(SYMBOL, "open_interest", cfg)[0]["ts"] >= START + 8 * 86_400_000
    # 现在回填到 10 天前：klines 头部 + derived 前段都要补
    client = FakeBinance()
    st = history.ensure_history(SYMBOL, cfg, start_ms=START, end_ms=end, client=client, log=False)
    assert history.load_klines(SYMBOL, "15m", cfg)[0]["open_time"] == START
    oi = history.load_derived(SYMBOL, "open_interest", cfg)
    assert oi[0]["ts"] == START and oi[-1]["ts"] == end
    assert [c for c in client.calls if c[0] == "oi"] == [("oi", START, end)]
    assert st["derived"]["open_interest"]["fetched"] > 0
    # 再跑一次：覆盖已足 → 0 次拉取（含派生）
    client2 = FakeBinance()
    st2 = history.ensure_history(SYMBOL, cfg, start_ms=START, end_ms=end, client=client2, log=False)
    assert st2["fetched"] == 0 and client2.calls == []


def test_window_requires_closed_macro_bars(tmp_path):
    cfg = _cfg(tmp_path)
    end = START + 15 * 86_400_000
    history.ensure_history(SYMBOL, cfg, start_ms=START, end_ms=end,
                           client=FakeBinance(), log=False)
    # 14 天处：336 根已收盘 macro（含 open_time=ts-1h 那根）+ 240 根 micro → 满
    ts = START + 14 * 86_400_000
    w = history.window_at(SYMBOL, ts, cfg)
    assert w is not None and len(w["macro"]) == 336 and len(w["micro"]) == 240
    assert w["macro"][-1]["open_time"] == ts - MACRO_MS
    kh, dh = history.window_hashes(w)
    assert len(kh) == 12 and len(dh) == 12
    # 再往前 2 根 → 已收盘 macro 只有 335 根 → 窗口不满
    assert history.window_at(SYMBOL, ts - 2 * MICRO_MS, cfg) is None
    # 派生 digest 输入：OI 最后 2 条 / LS 最后 1 条 / funding 最后 1 条 / liquidations count
    d = history.derived_digest_inputs(w)
    assert len(d["open_interest"]) == 2 and len(d["long_short_ratio"]) == 1
    assert len(d["funding_rate"]) == 1 and d["liquidations"] == []
