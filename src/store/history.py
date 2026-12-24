"""Stage 1 raw store：history（klines + derived）的读写 / 合并 / 补齐 / 窗口切片。

- ``history/<interval>.jsonl``：klines，append-only；**已收 bar 不可变**（first-write-wins）。
- ``history/derived/<kind>.jsonl``：derived（open_interest / long_short_ratio / funding_rate / liquidations）。
- ``ensure_history``：把 [start, end] 区间缺的 bar / derived 增量补进来（可注入 fake client）。
- ``window_at``：决策 ts 的**有界窗口**（micro/macro 各 N 根 + derived 摘要输入）→ hash。
"""
from __future__ import annotations

import time
from dataclasses import fields as dc_fields
from typing import Any, Dict, List, Optional, Tuple

from src.pipeline.data import Candle, load_system_config
from src.store import keys
from src.store.io import read_jsonl, write_jsonl
from src.store.paths import klines_path, derived_path
from src.utils.datetime_utils import get_interval_seconds
from src.utils.run_log import log_event

# 已采集的 derived：核心 3 类（feature/窗口用）+ 2 类比例（flow/情绪，step2 可用）+ liquidations（API 无公开数据，按缺失）
DERIVED_KINDS = ("open_interest", "long_short_ratio", "funding_rate",
                 "taker_long_short_ratio", "top_long_short_accounts", "liquidations")
# 交易所 REST 保留窗口：OI 与三类 LS 比例约 30 天；恰好 30 天会被拒（-1130）→ 29.4 天余量。
# 更早历史不走 REST，走 Binance Vision 归档（scripts/backfill_archive.py）；liquidations 无公开源。
_DERIVED_LOOKBACK_MS = int(29.4 * 86_400_000)
# 这些是 feature/窗口的必需项（liquidations 只取 count 可缺；taker/top LS 为增值扩展，不参与 legacy 窗口/hash）
REQUIRED_DERIVED = ("open_interest", "long_short_ratio", "funding_rate")
CANDLE_FIELDS = {f.name for f in dc_fields(Candle)}


def interval_ms(interval: str) -> int:
    return int(get_interval_seconds(interval)) * 1000


# ── klines ────────────────────────────────────────────────────────
def load_klines(symbol: str, interval: str, cfg: Optional[dict] = None,
                start_ms: Optional[int] = None, end_ms: Optional[int] = None) -> List[dict]:
    rows = read_jsonl(klines_path(symbol, interval, cfg))
    if start_ms is not None:
        rows = [r for r in rows if int(r.get("open_time", 0)) >= start_ms]
    if end_ms is not None:
        rows = [r for r in rows if int(r.get("open_time", 0)) <= end_ms]
    rows.sort(key=lambda r: int(r.get("open_time", 0)))
    return rows


def merge_klines(symbol: str, interval: str, bars: List[dict], cfg: Optional[dict] = None) -> int:
    """按 open_time 合并（first-write-wins：已有 bar 不覆盖）；返回合并后总数。"""
    path = klines_path(symbol, interval, cfg)
    existing = read_jsonl(path)
    by_ts = {int(r["open_time"]): r for r in existing if r.get("open_time") is not None}
    for b in bars:
        ts = int(b.get("open_time", 0))
        if ts and ts not in by_ts:
            by_ts[ts] = b
    merged = [by_ts[t] for t in sorted(by_ts)]
    if len(merged) != len(existing):
        write_jsonl(path, merged)
    return len(merged)


# ── derived ───────────────────────────────────────────────────────
def load_derived(symbol: str, kind: str, cfg: Optional[dict] = None,
                 start_ms: Optional[int] = None, end_ms: Optional[int] = None) -> List[dict]:
    rows = read_jsonl(derived_path(symbol, kind, cfg))
    if start_ms is not None:
        rows = [r for r in rows if int(r.get("ts", 0)) >= start_ms]
    if end_ms is not None:
        rows = [r for r in rows if int(r.get("ts", 0)) <= end_ms]
    rows.sort(key=lambda r: int(r.get("ts", 0)))
    return rows


def merge_derived(symbol: str, kind: str, records: List[dict], cfg: Optional[dict] = None) -> int:
    path = derived_path(symbol, kind, cfg)
    existing = read_jsonl(path)
    by_ts = {int(r["ts"]): r for r in existing if r.get("ts") is not None}
    for rec in records:
        ts = int(rec.get("ts", 0))
        if ts and ts not in by_ts:
            by_ts[ts] = rec
    merged = [by_ts[t] for t in sorted(by_ts)]
    if len(merged) != len(existing):
        write_jsonl(path, merged)
    return len(merged)


# ── fetch（可注入 client）───────────────────────────────────────────
def _to_dict(k: Any) -> dict:
    return {
        "open_time": int(k.open_time), "open": float(k.open), "high": float(k.high),
        "low": float(k.low), "close": float(k.close), "volume": float(k.volume),
        "close_time": int(k.close_time),
        "quote_volume": getattr(k, "quote_volume", None),
        "trades": getattr(k, "trades", None),
        "taker_buy_base": getattr(k, "taker_buy_base", None),
        "taker_buy_quote": getattr(k, "taker_buy_quote", None),
    }


def fetch_klines(client: Any, symbol: str, interval: str, start_ms: int, end_ms: int,
                 now_ms: Optional[int] = None) -> List[dict]:
    """拉 [start_ms, end_ms] 区间的 **已收盘** klines。"""
    now_ms = now_ms or int(time.time() * 1000)
    iv = interval_ms(interval)
    raw = client.fetch_historical_klines(symbol, interval, 10000,
                                         startTime=int(start_ms), endTime=int(end_ms + iv - 1))
    out: List[dict] = []
    for k in raw or []:
        d = _to_dict(k)
        if d["open_time"] + iv <= now_ms:          # 只要已收盘 bar
            out.append(d)
    return out


def _derived_records(client: Any, symbol: str, cfg: dict, start_ms: int, end_ms: int) -> Dict[str, List[dict]]:
    derive = (cfg.get("data") or {}).get("derive") or {}
    period = derive.get("long_short_ratio_period") or "1h"
    out: Dict[str, List[dict]] = {k: [] for k in DERIVED_KINDS}

    def _try(kind: str, fn, *args, **kwargs):
        try:
            for d in list(fn(*args, **kwargs) or []):
                ts = int(getattr(d, "timestamp", 0) or 0)
                if ts and start_ms <= ts <= end_ms:
                    out[kind].append(d)
        except Exception as exc:  # noqa: BLE001 - derived 是 best-effort
            log_event("history", "warn", level="warn", symbol=symbol,
                      kind=kind, error=str(exc)[:160])

    if derive.get("open_interest"):
        _try("open_interest", client.fetch_open_interest, symbol, period=period, limit=1000,
             startTime=start_ms, endTime=end_ms)
    if derive.get("long_short_ratio"):
        _try("long_short_ratio", client.fetch_long_short_ratio, symbol, period, 1000,
             startTime=start_ms, endTime=end_ms)
    # 增值比例类（与 OI/LS 同为 ~30d 保留；best-effort；legacy 窗口/hash 不使用，step2 可选消费）
    if derive.get("taker_long_short_ratio"):
        _try("taker_long_short_ratio", client.fetch_taker_long_short_ratio, symbol, period, 1000,
             startTime=start_ms, endTime=end_ms)
    if derive.get("top_long_short_accounts"):
        _try("top_long_short_accounts", client.fetch_top_long_short_accounts, symbol, period, 1000,
             startTime=start_ms, endTime=end_ms)
    if derive.get("funding_rate"):
        _try("funding_rate", client.fetch_funding_rate, symbol, limit=1000,
             startTime=start_ms, endTime=end_ms)
    if derive.get("liquidations"):
        _try("liquidations", client.fetch_liquidations, symbol)

    rows: Dict[str, List[dict]] = {
        "open_interest": [{"ts": int(d.timestamp), "open_interest": float(d.open_interest)} for d in out["open_interest"]],
        "long_short_ratio": [{"ts": int(d.timestamp), "long_short_ratio": float(d.long_short_ratio)} for d in out["long_short_ratio"]],
        "taker_long_short_ratio": [{"ts": int(d.timestamp), "long_short_ratio": float(d.long_short_ratio)} for d in out["taker_long_short_ratio"]],
        "top_long_short_accounts": [{"ts": int(d.timestamp), "long_short_ratio": float(d.long_short_ratio)} for d in out["top_long_short_accounts"]],
        "funding_rate": [{"ts": int(d.timestamp), "funding_rate": float(d.funding_rate)} for d in out["funding_rate"]],
        "liquidations": [{"ts": int(d.timestamp), "price": float(d.price), "qty": float(d.qty), "side": d.side} for d in out["liquidations"]],
    }
    return rows


def _missing_ranges(existing_ts: List[int], lo_ts: int, hi_ts: int, iv: int) -> List[Tuple[int, int]]:
    """[lo_ts, hi_ts]（都是对齐的 bar open_time）里缺的连续区间。"""
    have = set(existing_ts)
    ts = lo_ts
    runs: List[Tuple[int, int]] = []
    start: Optional[int] = None
    while ts <= hi_ts:
        if ts not in have:
            if start is None:
                start = ts
        elif start is not None:
            runs.append((start, ts - iv))
            start = None
        ts += iv
    if start is not None:
        runs.append((start, hi_ts))
    return runs


def ensure_history(symbol: str, cfg: Optional[dict] = None, start_ms: Optional[int] = None,
                   end_ms: Optional[int] = None, client: Any = None,
                   log: bool = True, run_id: Optional[str] = None) -> dict:
    """把 [start_ms, end_ms] 的 klines + derived 增量补进 history（只拉缺的部分；已收 bar 不可变）。

    无缺失时不建 client、不碰网络（live 每 15m 一次 ensure 的开销 ≈ 读文件）。
    """
    cfg = cfg or load_system_config()
    symbol = str(symbol).upper()
    tf = (cfg.get("data") or {}).get("timeframes") or {}
    spot_symbols = {str(x).upper() for x in ((cfg.get("data") or {}).get("spot_symbols") or [])}
    is_spot = symbol in spot_symbols
    now_ms = int(end_ms or time.time() * 1000)
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(now_ms).replace("T", "_").replace("Z", "")
    stats: Dict[str, Any] = {"symbol": symbol, "klines": {}, "derived": {}, "fetched": 0}
    if log:
        log_event("history", "start", symbol=symbol, from_ms=start_ms, to_ms=now_ms, run_id=run_id)
    # ── 先算缺什么（只看本地），再决定是否建 client：无缺失 = 不建 client、不碰网络 ──
    plan: List[Tuple[str, int, int]] = []        # (interval, a, b)
    for key_name in ("macro", "micro"):
        interval = str((tf.get(key_name) or {}).get("interval", "1h" if key_name == "macro" else "15m"))
        iv = interval_ms(interval)
        existing_ts = [int(r["open_time"]) for r in load_klines(symbol, interval, cfg)]
        last_closed = (now_ms // iv) * iv - iv
        if start_ms is None:
            lo = (max(existing_ts) + iv) if existing_ts else last_closed
        else:
            lo = (int(start_ms) // iv) * iv
        if lo <= last_closed:
            for a, b in _missing_ranges(existing_ts, lo, last_closed, iv):
                plan.append((interval, a, b))
    derive = (cfg.get("data") or {}).get("derive") or {}
    # Spot symbols use spot klines to match Spot Margin execution; there is no
    # futures OI/funding/LS series for them in this public spot data path.
    want_derived = (not is_spot) and any(derive.get(k) for k in DERIVED_KINDS)
    # derived 覆盖目标：max(start, wall_now-29.4d) .. end_ms。OI/多空比交易所只保留约 30 天，且 startTime
    # 恰好 30 天前会被拒（400 -1130）；实测 29.5 天可用 → 取 29.4 天留余量（相对**真实当前时间** wall_now，
    # 不能用 end_ms：run 对历史 ts 逐点 ensure 时 end_ms=ts，若拿 ts 当"现在"会算出早于 30 天的 startTime →
    # 每点都请求失败并重试）。
    # 已有派生缺前段（如 raw 向前回填 43 天）或缺最新段（新 ts）→ 补拉；前段容差 14h、后段容差 2h（相对目标 end）。
    wall_now = int(time.time() * 1000)
    d_start = max(int(start_ms) if start_ms is not None else now_ms - _DERIVED_LOOKBACK_MS,
                  wall_now - _DERIVED_LOOKBACK_MS)
    # 覆盖判定按核心 3 类逐项检查（避免某类缺失/陈旧被 max() 掩盖；funding_rate 按 8h 结算周期给 9h 容差）
    _req_kinds = [k for k in REQUIRED_DERIVED if derive.get(k)]
    _have_d = {k: load_derived(symbol, k, cfg) for k in REQUIRED_DERIVED}
    _can_fetch_d = d_start < now_ms          # 目标窗口整体早于 30 天可回溯范围 → 不请求（无法补）

    def _kind_stale(kind: str) -> bool:
        rows = _have_d.get(kind) or []
        if not rows:
            return True
        tail_tol = 9 * 3_600_000 if kind == "funding_rate" else 2 * 3_600_000
        return (
            int(rows[0]["ts"]) > d_start + 14 * 3_600_000
            or int(rows[-1]["ts"]) < now_ms - tail_tol
        )

    need_derived = want_derived and _can_fetch_d and (
        (not any(_have_d.values())) if not _req_kinds else any(_kind_stale(k) for k in _req_kinds)
    )
    if (plan or need_derived) and client is None:
        if is_spot:
            from src.infrastructure.binance.spot_client import BinanceSpotKlinesClient
            client = BinanceSpotKlinesClient(network_config=(cfg.get("network") or {}).get("binance"))
        else:
            from src.infrastructure.binance.client import BinanceFuturesClient
            client = BinanceFuturesClient(network_config=(cfg.get("network") or {}).get("binance"))

    # ── klines ──
    for key_name in ("macro", "micro"):
        interval = str((tf.get(key_name) or {}).get("interval", "1h" if key_name == "macro" else "15m"))
        fetched = 0
        for iv_, a, b in plan:
            if iv_ != interval:
                continue
            bars = fetch_klines(client, symbol, interval, a, b, now_ms=now_ms)
            fetched += len(bars)
            merge_klines(symbol, interval, bars, cfg)
        stats["klines"][interval] = {"fetched": fetched, "total": len(load_klines(symbol, interval, cfg))}
        stats["fetched"] += fetched

    # ── derived（best-effort；只在首次/缺时拉）──
    if want_derived:
        if need_derived:
            try:
                rows = _derived_records(client, symbol, cfg, d_start, now_ms)
                for kind, recs in rows.items():
                    total = merge_derived(symbol, kind, recs, cfg)
                    stats["derived"][kind] = {"fetched": len(recs), "total": total}
                    stats["fetched"] += len(recs)
            except Exception as exc:  # noqa: BLE001
                if log:
                    log_event("history", "warn", level="warn", symbol=symbol,
                              derived_error=str(exc)[:160], run_id=run_id)
        else:
            for kind in DERIVED_KINDS:
                stats["derived"][kind] = {"fetched": 0, "total": len(load_derived(symbol, kind, cfg))}

    if log:
        log_event("history", "done", symbol=symbol,
                  bars_micro=stats["klines"].get(str((tf.get("micro") or {}).get("interval", "15m")), {}).get("total"),
                  bars_macro=stats["klines"].get(str((tf.get("macro") or {}).get("interval", "1h")), {}).get("total"),
                  fetched=stats["fetched"], elapsed_ms=int((time.monotonic() - t0) * 1000), run_id=run_id)
    return stats


# ── 特征窗口 ───────────────────────────────────────────────────────
class HistoryCache:
    """批处理用的只读 raw 缓存：一次读入全量 klines/derived，再按 (start_ms,end_ms) 切片。

    生命周期绑定一次 batch run；不跨 run 复用（避免 raw 更新后陈旧）。
    行为与 ``load_klines``/``load_derived`` 完全一致（同一读入+过滤+排序逻辑）。
    """

    def __init__(self, cfg: Optional[dict] = None):
        import threading
        self.cfg = cfg or load_system_config()
        self._klines: Dict[tuple, List[dict]] = {}
        self._derived: Dict[tuple, List[dict]] = {}
        self._lock = threading.Lock()
        self.hits = 0; self.misses = 0

    @staticmethod
    def _slice(rows: List[dict], key: str, start_ms: Optional[int], end_ms: Optional[int]) -> List[dict]:
        out = rows
        if start_ms is not None:
            out = [r for r in out if int(r.get(key, 0)) >= start_ms]
        if end_ms is not None:
            out = [r for r in out if int(r.get(key, 0)) <= end_ms]
        return list(out)

    def klines(self, symbol: str, interval: str, cfg: Optional[dict] = None,
               start_ms: Optional[int] = None, end_ms: Optional[int] = None) -> List[dict]:
        k = (str(symbol).upper(), str(interval))
        with self._lock:
            if k not in self._klines:
                self.misses += 1
                rows = load_klines(symbol, interval, cfg or self.cfg)
                rows.sort(key=lambda r: int(r.get("open_time", 0)))
                self._klines[k] = rows
            else:
                self.hits += 1
            rows = self._klines[k]
        return self._slice(rows, "open_time", start_ms, end_ms)

    def derived(self, symbol: str, kind: str, cfg: Optional[dict] = None,
                start_ms: Optional[int] = None, end_ms: Optional[int] = None) -> List[dict]:
        k = (str(symbol).upper(), str(kind))
        with self._lock:
            if k not in self._derived:
                self.misses += 1
                rows = load_derived(symbol, kind, cfg or self.cfg)
                rows.sort(key=lambda r: int(r.get("ts", 0)))
                self._derived[k] = rows
            else:
                self.hits += 1
            rows = self._derived[k]
        return self._slice(rows, "ts", start_ms, end_ms)


def window_bars(cfg: Optional[dict] = None) -> Tuple[int, int]:
    """(micro_bars, macro_bars)：来自当前 Timeframe Profile 的 effective distill window（legacy 默认 240/336）。"""
    from src.pipeline import profile as _profile

    w = _profile.active_profile(cfg)["windows"]
    return int(w["micro_bars"]), int(w["macro_bars"])


def window_at(symbol: str, ts: int, cfg: Optional[dict] = None,
              cache: Optional[HistoryCache] = None) -> Optional[dict]:
    """ts 的有界特征窗口；窗口不完整 / 必要 derived 缺失 → None（不是有效决策点）。

    返回 ``{micro: [...], macro: [...], derived: {...}, meta: {micro_bars, macro_bars, start_ms, end_ms}}``。
    """
    cfg = cfg or load_system_config()
    symbol = str(symbol).upper()
    tf = (cfg.get("data") or {}).get("timeframes") or {}
    micro_iv = str((tf.get("micro") or {}).get("interval", "15m"))
    macro_iv = str((tf.get("macro") or {}).get("interval", "1h"))
    micro_ms = interval_ms(micro_iv)
    macro_ms = interval_ms(macro_iv)
    w_micro, w_macro = window_bars(cfg)
    _lk = cache.klines if cache is not None else load_klines
    _ld = cache.derived if cache is not None else load_derived
    # 决策时刻 = ts 那根 micro bar 的收盘（ts + micro_ms）：
    #   micro 窗口 = open_time ≤ ts（含决策 bar 本身，已收盘）
    #   macro 窗口 = open_time + macro_ms ≤ ts + micro_ms（**只含已收盘的 macro bar**，避免
    #     "用当前未收盘的 1h bar" 的前视/不确定性问题）
    micro = _lk(symbol, micro_iv, cfg, end_ms=ts)[-w_micro:]
    macro_cutoff = ts + micro_ms - macro_ms
    expected_macro_ts = (int(macro_cutoff) // macro_ms) * macro_ms
    macro = _lk(symbol, macro_iv, cfg, end_ms=macro_cutoff)[-w_macro:]
    if len(micro) < w_micro or len(macro) < w_macro:
        return None
    if int(micro[-1]["open_time"]) != int(ts) or int(macro[-1]["open_time"]) != expected_macro_ts:
        return None
    from src.pipeline import profile as _profile

    _lb = _profile.active_profile(cfg)["derived_lookbacks"]
    oi = _ld(symbol, "open_interest", cfg, end_ms=ts)[-_lb["open_interest"]:]
    ls = _ld(symbol, "long_short_ratio", cfg, end_ms=ts)[-_lb["long_short_ratio"]:]
    fr = _ld(symbol, "funding_rate", cfg, end_ms=ts)[-_lb["funding_rate"]:]
    liq = _ld(symbol, "liquidations", cfg, end_ms=ts)
    for kind, rows in (("open_interest", oi), ("long_short_ratio", ls), ("funding_rate", fr)):
        if not rows and _ld(symbol, kind, cfg):
            return None          # 该 kind 历史里有数据，但 ts 之前没有 → 窗口不完整
    return {
        "micro": micro, "macro": macro,
        "derived": {"open_interest": oi, "long_short_ratio": ls, "funding_rate": fr, "liquidations": liq},
        "meta": {"micro_bars": w_micro, "macro_bars": w_macro,
                 "start_ms": int(micro[0]["open_time"]), "end_ms": int(ts)},
    }


def window_hashes(window: dict) -> Tuple[str, str]:
    """窗口 → (klines_hash, derived_hash)（内容寻址；含 derived 摘要输入）。"""
    klines_hash = keys.H("klines", {"micro": window["micro"], "macro": window["macro"]})
    d = window["derived"]
    liq = d.get("liquidations") or []
    digest_inputs = {
        "open_interest": d.get("open_interest") or [],
        "long_short_ratio": d.get("long_short_ratio") or [],
        "funding_rate": d.get("funding_rate") or [],
        "liquidations": {"count": len(liq), "last": liq[-1] if liq else None},
    }
    derived_hash = keys.H("derived", digest_inputs)
    return klines_hash, derived_hash


def to_candles(bars: List[dict]) -> List[Candle]:
    return [Candle(**{k: v for k, v in b.items() if k in CANDLE_FIELDS}) for b in bars]


def derived_digest_inputs(window: dict) -> dict:
    """给 distill/_digest_derived 的 raw 字段（open_interest 最后 2 条等）。"""
    d = window["derived"]
    return {
        "open_interest": d.get("open_interest") or [],
        "long_short_ratio": d.get("long_short_ratio") or [],
        "funding_rate": d.get("funding_rate") or [],
        "liquidations": d.get("liquidations") or [],
    }
