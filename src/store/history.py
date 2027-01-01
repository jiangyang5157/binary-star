"""Stage 1 raw store：history（klines + derived）的读写 / 合并 / 补齐 / 窗口切片。

- ``history/<interval>.jsonl``：klines，append-only；**已收 bar 不可变**（first-write-wins）。
- ``history/derived/<kind>.jsonl``：derived（open_interest / long_short_ratio / funding_rate / liquidations）。
- ``ensure_history``：把 [start, end] 区间缺的 bar / derived 增量补进来（可注入 fake client）。
- ``window_at``：决策 ts 的**有界窗口**（micro/macro 各 N 根 + derived 摘要输入）→ hash。
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from contextlib import contextmanager
from dataclasses import fields as dc_fields
import fcntl
import math
from pathlib import Path
import threading
import time
from typing import Any, Dict, Iterator, List, Optional, Tuple

from src.pipeline.data import Candle, load_system_config
from src.store import keys
from src.store.io import (
    append_jsonl,
    count_jsonl_lines,
    first_jsonl_record,
    last_jsonl_record,
    read_jsonl,
    read_jsonl_since,
    read_jsonl_tail_before,
    write_jsonl,
)
from src.store.paths import derived_path, history_dir, klines_path
from src.utils.datetime_utils import get_interval_seconds
from src.utils.run_log import log_event

# 已采集的 derived：核心 3 类（feature/窗口用）+ 2 类比例（flow/情绪，step2 可用）+ liquidations（API 无公开数据，按缺失）
DERIVED_KINDS = ("open_interest", "long_short_ratio", "funding_rate",
                 "taker_long_short_ratio", "top_long_short_accounts", "liquidations")
# 可经公开 REST 拉取的 5 类衍生品（不含无公开源的 liquidations）
POLLABLE_DERIVED = ("open_interest", "long_short_ratio", "funding_rate",
                    "taker_long_short_ratio", "top_long_short_accounts")
# 交易所 REST 保留窗口：OI 与三类 LS 比例约 30 天；恰好 30 天会被拒（-1130）→ 29.4 天余量。
# 更早历史需走离线归档回填；liquidations 无公开源。
_DERIVED_LOOKBACK_MS = int(29.4 * 86_400_000)
# 这些是 feature/窗口的必需项（liquidations 只取 count 可缺；taker/top LS 为增值扩展，不参与 legacy 窗口/hash）
REQUIRED_DERIVED = ("open_interest", "long_short_ratio", "funding_rate")
CANDLE_FIELDS = {f.name for f in dc_fields(Candle)}
_DERIVED_VALUE_KEY = {
    "open_interest": "open_interest",
    "long_short_ratio": "long_short_ratio",
    "taker_long_short_ratio": "long_short_ratio",
    "top_long_short_accounts": "long_short_ratio",
    "funding_rate": "funding_rate",
}
_DERIVED_TAIL_COOLDOWN_SEC = 600.0  # 10 min per (symbol, kind) cooldown if upstream stats lag behind

_SYM_LOCKS_GUARD = threading.Lock()
_SYM_LOCKS: Dict[str, threading.RLock] = {}
_THREAD_LOCK_STATE = threading.local()
_DERIVED_POLL_LOCK = threading.Lock()
_DERIVED_LAST_TAIL_POLL: Dict[Tuple[str, str, str], float] = {}


def _get_symbol_rlock(lock_key: str) -> threading.RLock:
    with _SYM_LOCKS_GUARD:
        lk = _SYM_LOCKS.get(lock_key)
        if lk is None:
            lk = threading.RLock()
            _SYM_LOCKS[lock_key] = lk
        return lk


@contextmanager
def _history_lock(symbol: str, cfg: Optional[dict] = None) -> Iterator[None]:
    """Re-entrant per-symbol thread + cross-process lock protecting history fetch & merge."""
    hdir = history_dir(symbol, cfg)
    hdir.mkdir(parents=True, exist_ok=True)
    lock_file = hdir / ".history.lock"
    key = str(lock_file.resolve())
    rlock = _get_symbol_rlock(key)
    held_raw = getattr(_THREAD_LOCK_STATE, "held", None)
    held: Dict[str, int] = held_raw if isinstance(held_raw, dict) else {}
    if held_raw is None:
        _THREAD_LOCK_STATE.held = held

    with rlock:
        depth = held.get(key, 0)
        if depth > 0:
            held[key] = depth + 1
            try:
                yield
            finally:
                held[key] = depth
            return
        with lock_file.open("a+b") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            held[key] = 1
            try:
                yield
            finally:
                held.pop(key, None)
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass


def _is_valid_kline(bar: Any) -> bool:
    """Validate OHLCV sanity so corrupt bars are never permanently locked in via first-write-wins."""
    if not isinstance(bar, dict):
        return False
    try:
        ot = int(bar.get("open_time") or 0)
        if ot <= 0:
            return False
        ct_raw = bar.get("close_time")
        if ct_raw is not None and int(ct_raw) < ot:
            return False
        o = float(bar["open"])
        h = float(bar["high"])
        lo = float(bar["low"])
        c = float(bar["close"])
        v = float(bar.get("volume", 0.0))
    except (KeyError, TypeError, ValueError):
        return False
    if not (math.isfinite(o) and math.isfinite(h) and math.isfinite(lo) and math.isfinite(c) and math.isfinite(v)):
        return False
    if o <= 0 or h <= 0 or lo <= 0 or c <= 0 or v < 0:
        return False
    eps = max(1e-12, abs(h) * 1e-12)
    if h + eps < max(o, c) or lo - eps > min(o, c) or h + eps < lo:
        return False
    return True


def _is_valid_derived(kind: str, rec: Any) -> bool:
    if not isinstance(rec, dict):
        return False
    try:
        ts = int(rec.get("ts") or 0)
        if ts <= 0:
            return False
        vkey = _DERIVED_VALUE_KEY.get(kind)
        if vkey is not None:
            val = float(rec[vkey])
            if not math.isfinite(val):
                return False
            if kind != "funding_rate" and val < 0:
                return False
    except (KeyError, TypeError, ValueError):
        return False
    return True


def interval_ms(interval: str) -> int:
    return int(get_interval_seconds(interval)) * 1000


# ── klines ────────────────────────────────────────────────────────
def load_klines(symbol: str, interval: str, cfg: Optional[dict] = None,
                start_ms: Optional[int] = None, end_ms: Optional[int] = None) -> List[dict]:
    path = klines_path(symbol, interval, cfg)
    if start_ms is not None:
        rows = read_jsonl_since(path, "open_time", int(start_ms))
    else:
        rows = read_jsonl(path)
    if end_ms is not None:
        rows = [r for r in rows if int(r.get("open_time", 0)) <= int(end_ms)]
    rows.sort(key=lambda r: int(r.get("open_time", 0)))
    return rows


def _merge_sorted_jsonl(
    symbol: str,
    path: Path,
    ts_key: str,
    incoming: List[dict],
    cfg: Optional[dict],
) -> int:
    """First-write-wins merge with O(1) append fast-path for strictly newer tail records."""
    if not incoming:
        return count_jsonl_lines(path)
    by_in: Dict[int, dict] = {}
    for rec in incoming:
        ts = int(rec.get(ts_key, 0) or 0)
        if ts and ts not in by_in:
            by_in[ts] = rec
    if not by_in:
        return count_jsonl_lines(path)
    inc_sorted = [by_in[t] for t in sorted(by_in)]

    with _history_lock(symbol, cfg):
        last_rec = last_jsonl_record(path)
        if last_rec is None:
            write_jsonl(path, inc_sorted)
            return len(inc_sorted)
        last_ts = int(last_rec.get(ts_key, 0) or 0)
        older_or_eq = [r for r in inc_sorted if int(r[ts_key]) <= last_ts]
        strictly_newer = [r for r in inc_sorted if int(r[ts_key]) > last_ts]

        # Fast-path 1: purely newer tail records -> O(1) append without rewriting whole file
        if not older_or_eq:
            append_jsonl(path, strictly_newer)
            return count_jsonl_lines(path)

        # Fast-path 2: overlap records all already exist in tail -> append strictly newer only
        min_old_ts = int(older_or_eq[0][ts_key])
        tail_existing = read_jsonl_since(path, ts_key, min_old_ts)
        tail_ts_set = {int(r.get(ts_key, 0) or 0) for r in tail_existing}
        if all(int(r[ts_key]) in tail_ts_set for r in older_or_eq):
            if strictly_newer:
                append_jsonl(path, strictly_newer)
            return count_jsonl_lines(path)

        # Slow-path (prefix backfill or interior gap repair): full atomic first-write-wins rewrite
        existing = read_jsonl(path)
        by_ts: Dict[int, dict] = {}
        for r in existing:
            if r.get(ts_key) is not None:
                by_ts.setdefault(int(r[ts_key]), r)
        added = 0
        for rec in inc_sorted:
            ts = int(rec[ts_key])
            if ts not in by_ts:
                by_ts[ts] = rec
                added += 1
        merged = [by_ts[t] for t in sorted(by_ts)]
        if added > 0 or len(merged) != len(existing):
            write_jsonl(path, merged)
        return len(merged)


def merge_klines(symbol: str, interval: str, bars: List[dict], cfg: Optional[dict] = None) -> int:
    """按 open_time 合并（first-write-wins：已有 bar 不覆盖；过滤畸形 OHLC）；返回合并后总数。"""
    path = klines_path(symbol, interval, cfg)
    valid: List[dict] = []
    dropped = 0
    for b in bars:
        if _is_valid_kline(b):
            valid.append(b)
        else:
            dropped += 1
    if dropped:
        log_event("history", "invalid_kline", level="warn",
                  symbol=str(symbol).upper(), interval=interval, dropped=dropped)
    return _merge_sorted_jsonl(symbol, path, "open_time", valid, cfg)


# ── derived ───────────────────────────────────────────────────────
def load_derived(symbol: str, kind: str, cfg: Optional[dict] = None,
                 start_ms: Optional[int] = None, end_ms: Optional[int] = None) -> List[dict]:
    path = derived_path(symbol, kind, cfg)
    if start_ms is not None:
        rows = read_jsonl_since(path, "ts", int(start_ms))
    else:
        rows = read_jsonl(path)
    if end_ms is not None:
        rows = [r for r in rows if int(r.get("ts", 0)) <= int(end_ms)]
    rows.sort(key=lambda r: int(r.get("ts", 0)))
    return rows


def merge_derived(symbol: str, kind: str, records: List[dict], cfg: Optional[dict] = None) -> int:
    path = derived_path(symbol, kind, cfg)
    valid = [r for r in records if _is_valid_derived(kind, r)]
    dropped = len(records) - len(valid)
    if dropped:
        log_event("history", "invalid_derived", level="warn",
                  symbol=str(symbol).upper(), kind=kind, dropped=dropped)
    return _merge_sorted_jsonl(symbol, path, "ts", valid, cfg)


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
    """拉 [start_ms, end_ms] 区间的 **已收盘且合法** klines（失败向上抛错，不静默吞错）。"""
    now_ms = now_ms or int(time.time() * 1000)
    iv = interval_ms(interval)
    raw = client.fetch_historical_klines(
        symbol, interval, 10000,
        startTime=int(start_ms), endTime=int(end_ms + iv - 1),
        raise_on_error=True,
    )
    out: List[dict] = []
    dropped = 0
    for k in raw or []:
        d = _to_dict(k)
        if d["open_time"] + iv <= now_ms:          # 只要已收盘 bar
            if _is_valid_kline(d):
                out.append(d)
            else:
                dropped += 1
    if dropped:
        log_event("history", "invalid_kline", level="warn",
                  symbol=str(symbol).upper(), interval=interval, dropped=dropped)
    return out


def _fetch_derived_kind(
    client: Any,
    symbol: str,
    kind: str,
    period: str,
    start_ms: int,
    end_ms: int,
) -> List[dict]:
    """Fetch a single derived kind over `[start_ms, end_ms]` (best-effort; malformed items dropped)."""
    raw_items: List[Any] = []
    try:
        if kind == "open_interest":
            resp = client.fetch_open_interest(
                symbol, period=period, limit=500, startTime=start_ms, endTime=end_ms
            )
        elif kind == "long_short_ratio":
            resp = client.fetch_long_short_ratio(
                symbol, period, 500, startTime=start_ms, endTime=end_ms
            )
        elif kind == "taker_long_short_ratio":
            resp = client.fetch_taker_long_short_ratio(
                symbol, period, 500, startTime=start_ms, endTime=end_ms
            )
        elif kind == "top_long_short_accounts":
            resp = client.fetch_top_long_short_accounts(
                symbol, period, 500, startTime=start_ms, endTime=end_ms
            )
        elif kind == "funding_rate":
            resp = client.fetch_funding_rate(
                symbol, limit=1000, startTime=start_ms, endTime=end_ms
            )
        elif kind == "liquidations":
            resp = client.fetch_liquidations(symbol)
        else:
            resp = []
        for d in list(resp or []):
            ts = int(getattr(d, "timestamp", 0) or 0)
            if ts and start_ms <= ts <= end_ms:
                raw_items.append(d)
    except Exception as exc:  # noqa: BLE001 - derived 是 best-effort
        log_event("history", "warn", level="warn", symbol=symbol,
                  kind=kind, error=str(exc)[:160])
        return []

    if kind == "open_interest":
        return [{"ts": int(d.timestamp), "open_interest": float(d.open_interest)} for d in raw_items]
    if kind in ("long_short_ratio", "taker_long_short_ratio", "top_long_short_accounts"):
        return [{"ts": int(d.timestamp), "long_short_ratio": float(d.long_short_ratio)} for d in raw_items]
    if kind == "funding_rate":
        return [{"ts": int(d.timestamp), "funding_rate": float(d.funding_rate)} for d in raw_items]
    if kind == "liquidations":
        return [{"ts": int(d.timestamp), "price": float(d.price), "qty": float(d.qty), "side": d.side} for d in raw_items]
    return []


def _derived_records(
    client: Any,
    symbol: str,
    cfg: dict,
    start_ms: int,
    end_ms: int,
    *,
    kind_windows: Optional[Dict[str, Tuple[int, int]]] = None,
) -> Dict[str, List[dict]]:
    derive = (cfg.get("data") or {}).get("derive") or {}
    period = derive.get("long_short_ratio_period") or "1h"
    out: Dict[str, List[dict]] = {}
    if kind_windows is not None:
        for kind, (a_ms, b_ms) in kind_windows.items():
            if derive.get(kind):
                out[kind] = _fetch_derived_kind(client, symbol, kind, period, a_ms, b_ms)
        return out
    for kind in DERIVED_KINDS:
        if derive.get(kind):
            out[kind] = _fetch_derived_kind(client, symbol, kind, period, start_ms, end_ms)
        else:
            out[kind] = []
    return out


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

    - per-symbol 进程+线程锁避免多币整点并发重复拉取/覆盖写入；
    - 大文件尾部 seek + O(1) append 消除 17MB 级 JSONL 全量重写；
    - 衍生品按指标独立增量刷新（含 taker/top LS），且自动关闭自建 HTTP Session。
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

    owns_client = False
    with _history_lock(symbol, cfg):
        # ── 先算缺什么（只看本地尾部），再决定是否建 client：无缺失 = 不建 client、不碰网络 ──
        plan: List[Tuple[str, int, int]] = []        # (interval, a, b)
        for key_name in ("macro", "micro"):
            interval = str((tf.get(key_name) or {}).get("interval", "1h" if key_name == "macro" else "15m"))
            iv = interval_ms(interval)
            kpath = klines_path(symbol, interval, cfg)
            last_closed = (now_ms // iv) * iv - iv
            if start_ms is None:
                last_rec = last_jsonl_record(kpath)
                lo = (int(last_rec["open_time"]) + iv) if last_rec and last_rec.get("open_time") else last_closed
                if lo <= last_closed:
                    plan.append((interval, lo, last_closed))
            else:
                lo = (int(start_ms) // iv) * iv
                # Bridge pauses longer than the caller's lookback (e.g. >3d) up to 60d so
                # incremental live refreshes never punch an interior hole in the kline file.
                last_rec = last_jsonl_record(kpath)
                if last_rec and last_rec.get("open_time"):
                    last_ot = int(last_rec["open_time"])
                    bridge_floor = ((last_closed - 60 * 86_400_000) // iv) * iv
                    if last_ot + iv < lo and last_ot >= bridge_floor:
                        lo = max(last_ot + iv, bridge_floor)
                if lo <= last_closed:
                    existing_ts = [int(r["open_time"]) for r in read_jsonl_since(kpath, "open_time", lo)]
                    for a, b in _missing_ranges(existing_ts, lo, last_closed, iv):
                        plan.append((interval, a, b))

        derive = (cfg.get("data") or {}).get("derive") or {}
        want_derived = (not is_spot) and any(derive.get(k) for k in DERIVED_KINDS)
        wall_now = int(time.time() * 1000)
        d_start = max(int(start_ms) if start_ms is not None else now_ms - _DERIVED_LOOKBACK_MS,
                      wall_now - _DERIVED_LOOKBACK_MS)
        _can_fetch_d = d_start < now_ms
        derived_windows: Dict[str, Tuple[int, int]] = {}
        derived_tail_only: Dict[str, bool] = {}

        if want_derived and _can_fetch_d:
            mono_now = time.monotonic()
            root_key = str(history_dir(symbol, cfg).resolve())
            enabled_poll = [k for k in POLLABLE_DERIVED if derive.get(k)]
            bounds: Dict[str, Tuple[Optional[int], Optional[int]]] = {}
            for kind in enabled_poll:
                dp = derived_path(symbol, kind, cfg)
                f_rec = first_jsonl_record(dp)
                l_rec = last_jsonl_record(dp)
                bounds[kind] = (
                    int(f_rec["ts"]) if f_rec and f_rec.get("ts") else None,
                    int(l_rec["ts"]) if l_rec and l_rec.get("ts") else None,
                )

            def _stale_window(kind: str, *, require_when_empty: bool) -> Optional[Tuple[int, int, bool]]:
                f_ts, l_ts = bounds.get(kind, (None, None))
                if f_ts is None or l_ts is None:
                    return (d_start, now_ms, False) if require_when_empty else None
                tail_tol = 9 * 3_600_000 if kind == "funding_rate" else 2 * 3_600_000
                prefix_stale = f_ts > d_start + 14 * 3_600_000
                tail_stale = l_ts < now_ms - tail_tol
                if prefix_stale:
                    return (d_start, now_ms, False)
                if tail_stale:
                    # Cooldown only for real network polling (client is None) so upstream lag doesn't spin every 15m
                    if client is None:
                        with _DERIVED_POLL_LOCK:
                            last_poll = _DERIVED_LAST_TAIL_POLL.get((root_key, symbol, kind), 0.0)
                        if mono_now - last_poll < _DERIVED_TAIL_COOLDOWN_SEC:
                            return None
                    return (max(d_start, l_ts), now_ms, True)
                return None

            core_stale = False
            for kind in enabled_poll:
                if kind in REQUIRED_DERIVED:
                    win = _stale_window(kind, require_when_empty=True)
                    if win is not None:
                        core_stale = True
                        derived_windows[kind] = (win[0], win[1])
                        derived_tail_only[kind] = win[2]
            for kind in enabled_poll:
                if kind not in REQUIRED_DERIVED:
                    # Enrichment ratios: refresh when already populated & stale, or when bootstrapping alongside core
                    win = _stale_window(kind, require_when_empty=core_stale)
                    if win is not None:
                        derived_windows[kind] = (win[0], win[1])
                        derived_tail_only[kind] = win[2]
            if derive.get("liquidations") and core_stale:
                derived_windows["liquidations"] = (d_start, now_ms)
                derived_tail_only["liquidations"] = False

        if (plan or derived_windows) and client is None:
            owns_client = True
            if is_spot:
                from src.infrastructure.binance.spot_client import BinanceSpotKlinesClient
                client = BinanceSpotKlinesClient(network_config=(cfg.get("network") or {}).get("binance"))
            else:
                from src.infrastructure.binance.client import BinanceFuturesClient
                client = BinanceFuturesClient(network_config=(cfg.get("network") or {}).get("binance"))

        try:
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
                stats["klines"][interval] = {
                    "fetched": fetched,
                    "total": count_jsonl_lines(klines_path(symbol, interval, cfg)),
                }
                stats["fetched"] += fetched

            # ── derived（best-effort；仅按缺失指标和缺失区间增量补齐）──
            if want_derived:
                fetched_map: Dict[str, int] = {}
                if derived_windows:
                    try:
                        rows = _derived_records(
                            client, symbol, cfg, d_start, now_ms, kind_windows=derived_windows
                        )
                        mono_done = time.monotonic()
                        root_key = str(history_dir(symbol, cfg).resolve())
                        for kind, recs in rows.items():
                            merge_derived(symbol, kind, recs, cfg)
                            fetched_map[kind] = len(recs)
                            stats["fetched"] += len(recs)
                            if owns_client and derived_tail_only.get(kind):
                                with _DERIVED_POLL_LOCK:
                                    _DERIVED_LAST_TAIL_POLL[(root_key, symbol, kind)] = mono_done
                    except Exception as exc:  # noqa: BLE001
                        if log:
                            log_event("history", "warn", level="warn", symbol=symbol,
                                      derived_error=str(exc)[:160], run_id=run_id)
                for kind in DERIVED_KINDS:
                    stats["derived"][kind] = {
                        "fetched": fetched_map.get(kind, 0),
                        "total": count_jsonl_lines(derived_path(symbol, kind, cfg)),
                    }
        finally:
            if owns_client and client is not None and hasattr(client, "close"):
                try:
                    client.close()
                except Exception:  # noqa: BLE001
                    pass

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
        self._klines_ts: Dict[tuple, List[int]] = {}
        self._derived: Dict[tuple, List[dict]] = {}
        self._derived_ts: Dict[tuple, List[int]] = {}
        self._lock = threading.Lock()
        self.hits = 0; self.misses = 0

    @staticmethod
    def _slice_bisect(rows: List[dict], ts_arr: List[int], start_ms: Optional[int], end_ms: Optional[int]) -> List[dict]:
        lo = bisect_left(ts_arr, int(start_ms)) if start_ms is not None else 0
        hi = bisect_right(ts_arr, int(end_ms)) if end_ms is not None else len(rows)
        return list(rows[lo:hi])

    def klines(self, symbol: str, interval: str, cfg: Optional[dict] = None,
               start_ms: Optional[int] = None, end_ms: Optional[int] = None) -> List[dict]:
        k = (str(symbol).upper(), str(interval))
        with self._lock:
            if k not in self._klines:
                self.misses += 1
                rows = load_klines(symbol, interval, cfg or self.cfg)
                rows.sort(key=lambda r: int(r.get("open_time", 0)))
                self._klines[k] = rows
                self._klines_ts[k] = [int(r.get("open_time", 0)) for r in rows]
            else:
                self.hits += 1
            rows = self._klines[k]
            ts_arr = self._klines_ts[k]
        return self._slice_bisect(rows, ts_arr, start_ms, end_ms)

    def derived(self, symbol: str, kind: str, cfg: Optional[dict] = None,
                start_ms: Optional[int] = None, end_ms: Optional[int] = None) -> List[dict]:
        k = (str(symbol).upper(), str(kind))
        with self._lock:
            if k not in self._derived:
                self.misses += 1
                rows = load_derived(symbol, kind, cfg or self.cfg)
                rows.sort(key=lambda r: int(r.get("ts", 0)))
                self._derived[k] = rows
                self._derived_ts[k] = [int(r.get("ts", 0)) for r in rows]
            else:
                self.hits += 1
            rows = self._derived[k]
            ts_arr = self._derived_ts[k]
        return self._slice_bisect(rows, ts_arr, start_ms, end_ms)


def window_bars(cfg: Optional[dict] = None) -> Tuple[int, int]:
    """(micro_bars, macro_bars)：来自当前 Timeframe Profile 的 effective distill window（legacy 默认 240/336）。"""
    from src.pipeline import profile as _profile

    w = _profile.active_profile(cfg)["windows"]
    return int(w["micro_bars"]), int(w["macro_bars"])


def _count_bar_gaps(bars: List[dict], step_ms: int) -> Tuple[int, int]:
    """Return ``(gap_count, missing_bars)`` across sorted kline bars."""
    if len(bars) < 2 or step_ms <= 0:
        return 0, 0
    gaps = 0
    missing = 0
    prev = int(bars[0]["open_time"])
    for b in bars[1:]:
        cur = int(b["open_time"])
        diff = cur - prev
        if diff > step_ms:
            gaps += 1
            missing += max(1, (diff // step_ms) - 1)
        prev = cur
    return gaps, missing


def window_at(symbol: str, ts: int, cfg: Optional[dict] = None,
              cache: Optional[HistoryCache] = None) -> Optional[dict]:
    """ts 的有界特征窗口；窗口不完整 / 必要 derived 缺失 → None（不是有效决策点）。

    返回 ``{micro: [...], macro: [...], derived: {...}, meta: {micro_bars, macro_bars, start_ms, end_ms, contiguous, ...}}``。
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
    macro_cutoff = ts + micro_ms - macro_ms
    expected_macro_ts = (int(macro_cutoff) // macro_ms) * macro_ms
    if cache is not None:
        micro = _lk(symbol, micro_iv, cfg, end_ms=ts)[-w_micro:]
        macro = _lk(symbol, macro_iv, cfg, end_ms=macro_cutoff)[-w_macro:]
    else:
        micro = read_jsonl_tail_before(klines_path(symbol, micro_iv, cfg), "open_time", int(ts), w_micro)
        macro = read_jsonl_tail_before(klines_path(symbol, macro_iv, cfg), "open_time", int(macro_cutoff), w_macro)
    if len(micro) < w_micro or len(macro) < w_macro:
        return None
    if int(micro[-1]["open_time"]) != int(ts) or int(macro[-1]["open_time"]) != expected_macro_ts:
        return None
    micro_gaps, micro_missing = _count_bar_gaps(micro, micro_ms)
    macro_gaps, macro_missing = _count_bar_gaps(macro, macro_ms)
    from src.pipeline import profile as _profile

    _lb = _profile.active_profile(cfg)["derived_lookbacks"]
    if cache is not None:
        oi = _ld(symbol, "open_interest", cfg, end_ms=ts)[-_lb["open_interest"]:]
        ls = _ld(symbol, "long_short_ratio", cfg, end_ms=ts)[-_lb["long_short_ratio"]:]
        fr = _ld(symbol, "funding_rate", cfg, end_ms=ts)[-_lb["funding_rate"]:]
        liq = _ld(symbol, "liquidations", cfg, end_ms=ts)
    else:
        oi = read_jsonl_tail_before(derived_path(symbol, "open_interest", cfg), "ts", int(ts), int(_lb["open_interest"]))
        ls = read_jsonl_tail_before(derived_path(symbol, "long_short_ratio", cfg), "ts", int(ts), int(_lb["long_short_ratio"]))
        fr = read_jsonl_tail_before(derived_path(symbol, "funding_rate", cfg), "ts", int(ts), int(_lb["funding_rate"]))
        liq = _ld(symbol, "liquidations", cfg, end_ms=ts)
    for kind, rows in (("open_interest", oi), ("long_short_ratio", ls), ("funding_rate", fr)):
        if not rows and first_jsonl_record(derived_path(symbol, kind, cfg)) is not None:
            return None          # 该 kind 历史里有数据，但 ts 之前没有 → 窗口不完整
    return {
        "micro": micro, "macro": macro,
        "derived": {"open_interest": oi, "long_short_ratio": ls, "funding_rate": fr, "liquidations": liq},
        "meta": {
            "micro_bars": w_micro,
            "macro_bars": w_macro,
            "start_ms": int(micro[0]["open_time"]),
            "end_ms": int(ts),
            "contiguous": (micro_gaps == 0 and macro_gaps == 0),
            "micro_gaps": micro_gaps,
            "micro_missing_bars": micro_missing,
            "macro_gaps": macro_gaps,
            "macro_missing_bars": macro_missing,
        },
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
