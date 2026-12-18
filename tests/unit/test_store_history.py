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

    def fetch_taker_long_short_ratio(self, symbol, period, limit=1000, **kwargs):
        a, b = int(kwargs["startTime"]), int(kwargs["endTime"])
        return [RatioData(long_short_ratio=1.2 + i * 0.01, timestamp=t)
                for i, t in enumerate(range((a // MACRO_MS) * MACRO_MS, b + 1, MACRO_MS))]

    def fetch_top_long_short_accounts(self, symbol, period, limit=1000, **kwargs):
        a, b = int(kwargs["startTime"]), int(kwargs["endTime"])
        return [RatioData(long_short_ratio=1.3 + i * 0.01, timestamp=t)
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
    # 增值比例类（taker/top LS）同批抓取；liquidations API 无数据 → 缺失不算错
    assert history.load_derived(SYMBOL, "taker_long_short_ratio", cfg)
    assert history.load_derived(SYMBOL, "top_long_short_accounts", cfg)
    assert history.load_derived(SYMBOL, "liquidations", cfg) == []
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


def test_ensure_window_history_historical_ts_no_invalid_derived_start(tmp_path):
    """run 对历史 ts 逐点 ensure（end_ms=ts）时：派生回溯必须相对真实当前时间（wall_now），
    不能把历史 ts 当"现在" → 否则会请求早于 30 天的 OI/LS startTime（400 -1130，每点重试刷 ERROR）。
    这里模拟：派生已覆盖 wall_now-29d .. wall_now-1h、klines 覆盖窗口、ts=20 天前 → ensure 应 0 次网络请求。
    """
    import time

    cfg = _cfg(tmp_path)
    wall = int(time.time() * 1000)
    ts = ((wall - 20 * 86_400_000) // MICRO_MS) * MICRO_MS      # 20 天前的对齐 ts
    start = ts - 14 * 86_400_000
    # klines 覆盖 [start, ts]
    micro = [_bar(t, MICRO_MS) for t in range(start, ts + MICRO_MS, MICRO_MS)]
    m_start = (start // MACRO_MS) * MACRO_MS
    macro = [_bar(t, MACRO_MS) for t in range(m_start, ts + MACRO_MS, MACRO_MS)]
    write_jsonl(history.klines_path(SYMBOL, "15m", cfg), micro)
    write_jsonl(history.klines_path(SYMBOL, "1h", cfg), macro)
    # 派生覆盖 [wall-29d, wall-4h]（含 ts 之前；已有历史回填、但最新段落后 4h 的样子）
    oi = [{"ts": t, "open_interest": 100.0} for t in range(wall - 29 * 86_400_000, wall - 4 * 3_600_000, MACRO_MS)]
    ls = [{"ts": t, "long_short_ratio": 1.0} for t in range(wall - 29 * 86_400_000, wall - 4 * 3_600_000, MACRO_MS)]
    fr = [{"ts": t, "funding_rate": 0.0001} for t in range(wall - 29 * 86_400_000, wall - 4 * 3_600_000, 8 * MACRO_MS)]
    history.merge_derived(SYMBOL, "open_interest", oi, cfg)
    history.merge_derived(SYMBOL, "long_short_ratio", ls, cfg)
    history.merge_derived(SYMBOL, "funding_rate", fr, cfg)

    client = FakeBinance()
    st = history.ensure_history(SYMBOL, cfg, start_ms=start, end_ms=ts + MICRO_MS, client=client, log=False)
    assert client.calls == [] and st["fetched"] == 0

    # 派生缺最新段（新 ts 在派生之后）→ 补拉，但 startTime 必须 ≥ wall-30d（合法），且 ≤ end
    ts2 = ((wall - 3_600_000) // MICRO_MS) * MICRO_MS           # 1 小时前的 ts
    s2 = ts2 - 14 * 86_400_000
    micro2 = [_bar(t, MICRO_MS) for t in range(s2, ts2 + MICRO_MS, MICRO_MS)]
    m2_start = (s2 // MACRO_MS) * MACRO_MS
    macro2 = [_bar(t, MACRO_MS) for t in range(m2_start, ts2 + MACRO_MS, MACRO_MS)]
    write_jsonl(history.klines_path(SYMBOL, "15m", cfg), micro + micro2)
    write_jsonl(history.klines_path(SYMBOL, "1h", cfg), macro + macro2)
    client2 = FakeBinance()
    history.ensure_history(SYMBOL, cfg, start_ms=ts2 - 14 * 86_400_000, end_ms=ts2 + MICRO_MS,
                           client=client2, log=False)
    oi_calls = [c for c in client2.calls if c[0] == "oi"]
    assert oi_calls, "expected derived tail backfill"
    for _, a, b in oi_calls:
        assert a >= wall - 30 * 86_400_000, f"invalid OI startTime {a}"
        assert b <= ts2 + MICRO_MS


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


def test_history_cache_loaders_equivalent(tmp_path):
    """HistoryCache 的 klines/derived 切片与磁盘 loader 完全一致（含 start/end 过滤）。"""
    cfg = _cfg(tmp_path)
    end = START + 2 * 86_400_000
    history.ensure_history(SYMBOL, cfg, start_ms=START, end_ms=end, client=FakeBinance(), log=False)
    cache = history.HistoryCache(cfg)
    for iv in ("15m", "1h"):
        assert cache.klines(SYMBOL, iv, cfg, end_ms=end) == history.load_klines(SYMBOL, iv, cfg, end_ms=end)
        assert cache.klines(SYMBOL, iv, cfg, start_ms=START, end_ms=end) == history.load_klines(SYMBOL, iv, cfg, start_ms=START, end_ms=end)
    for kind in ("open_interest", "long_short_ratio", "funding_rate"):
        assert cache.derived(SYMBOL, kind, cfg, end_ms=end) == history.load_derived(SYMBOL, kind, cfg, end_ms=end)
    assert cache.hits >= 1 or cache.misses >= 1
