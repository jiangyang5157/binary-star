#!/usr/bin/env python3
"""历史数据归档回填原型（Binance Vision；**默认 dry-run，只读/下载到缓存；不写主数据根**）。

背景：Binance API 的 OI/LS 只保留 ~30 天 → 补 60–90 天时旧 ts 会缺 OI/LS/funding；Binance Vision
公开归档有：
- futures/um/daily/metrics/<SYM>/<SYM>-metrics-YYYY-MM-DD.zip（5m；sum_open_interest、count_long_short_ratio）
- futures/um/monthly/fundingRate/<SYM>/<SYM>-fundingRate-YYYY-MM.zip（calc_time、last_funding_rate）
- futures/um/daily/klines/<SYM>/<iv>/<SYM>-<iv>-YYYY-MM-DD.zip（15m / 1h）
已验证（BTC/XAUT 2026-11-20）：归档小时 OI 与现有 API 值 **完全一致**；LS 差 <0.03%（小数位）；funding 与现有行一致。

本脚本：
1) 计算目标起点（latest 决策 ts − total_days）；
2) 只回填「比现有最早行更早」的 raw/derived（append-only；**不覆盖/不改动现有行**）；
3) dry-run（默认）：下载/解析/校验重叠、报告将新增的日期/行数；不写数据根；
4) --apply：先备份并按 ts 排序写回；写后校验现有 ts 的 window_at 指纹不变（追加仅更早行 → 应为不变）；
5) liquidations 不回填（保持空，避免改变现有窗口/特征 key）。
"""
from __future__ import annotations

import argparse
import os
import csv
import datetime as _dt
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages.audit import latest_decisions  # noqa: E402
from src.store import artifacts, keys  # noqa: E402
from src.store.history import (derived_path, klines_path, load_derived, load_klines,  # noqa: E402
                               window_at)

BASE = "https://data.binance.vision/data/futures/um"
DAY = 86_400_000


def _download(url: str, cache: Path, log=print) -> Optional[bytes]:
    name = url.rstrip("/").split("/")[-1]
    p = cache / name
    if p.exists() and p.stat().st_size > 0:
        return p.read_bytes()
    cache.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["curl", "-sS", "-L", "--max-time", "40", "-o", str(p), "-w", "%{http_code}", url],
                       capture_output=True, text=True)
    code = (r.stdout or "").strip()
    if code != "200" or not p.exists() or p.stat().st_size == 0:
        log(f"  [skip] {code} {url}")
        if p.exists():
            p.unlink()
        return None
    return p.read_bytes()


def _zip_csv(data: bytes) -> List[dict]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if n.endswith(".csv")]
        if not names:
            return []
        with z.open(names[0]) as f:
            return list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8")))


def _hour_ms(s: str) -> int:
    return int(_dt.datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=_dt.timezone.utc).timestamp() * 1000)


def _day_str(ms: int) -> str:
    return _dt.datetime.fromtimestamp(ms / 1000, tz=_dt.timezone.utc).strftime("%Y-%m-%d")


def _month_str(ms: int) -> str:
    return _dt.datetime.fromtimestamp(ms / 1000, tz=_dt.timezone.utc).strftime("%Y-%m")


def _dates(start_ms: int, end_ms: int) -> List[str]:
    out = []
    d = _dt.datetime.fromtimestamp(start_ms / 1000, tz=_dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    e = _dt.datetime.fromtimestamp(end_ms / 1000, tz=_dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    while d <= e:
        out.append(d.strftime("%Y-%m-%d"))
        d += _dt.timedelta(days=1)
    return out


def _months(start_ms: int, end_ms: int) -> List[str]:
    out = []
    d = _dt.datetime.fromtimestamp(start_ms / 1000, tz=_dt.timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    e = _dt.datetime.fromtimestamp(end_ms / 1000, tz=_dt.timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    while d <= e:
        out.append(d.strftime("%Y-%m"))
        d = (d.replace(day=28) + _dt.timedelta(days=4)).replace(day=1)
    return out


def build_archive_rows(sym: str, target_start: int, existing: Dict[str, List[dict]], cache: Path, log=print) -> Dict[str, dict]:
    """target_start = 首个目标 decision ts；OI/LS 从 target_start−2h 起，funding 从 target_start−8h 起。"""
    oi_start = target_start - 2 * 3600_000
    fr_start = target_start - 8 * 3600_000
    out: Dict[str, dict] = {}
    # ── OI / LS：需要覆盖 [target_start, existing_min)；下载日期到 existing_min 前一天 ──
    oi_exist = existing["open_interest"]; ls_exist = existing["long_short_ratio"]
    oi_min = int(oi_exist[0]["ts"]) if oi_exist else target_start
    ls_min = int(ls_exist[0]["ts"]) if ls_exist else target_start
    # 为了 overlap 校验，下载从 target_start 到 max(existing_min, target_start+2d) 的日期（含现有覆盖的前 2 天）
    end_day_ms = max(oi_min, ls_min) + 2 * DAY      # 多下 2 天做 overlap 校验（只用于对比，不写入）
    dates = _dates(oi_start, end_day_ms)
    oi_new: List[dict] = []; ls_new: List[dict] = []
    overlap_oi: List[float] = []; overlap_ls: List[float] = []
    cur_oi = {int(r["ts"]): float(r["open_interest"]) for r in oi_exist}
    cur_ls = {int(r["ts"]): float(r["long_short_ratio"]) for r in ls_exist}
    ok_days = 0
    for ds in dates:
        data = _download(f"{BASE}/daily/metrics/{sym}/{sym}-metrics-{ds}.zip", cache, log)
        if data is None:
            continue
        rows = _zip_csv(data)
        ok_days += 1
        for r in rows:
            try:
                ct = r.get("create_time") or ""
                if not ct.endswith(":00:00"):
                    continue
                ts = _hour_ms(ct)
                oi = float(r["sum_open_interest"]); ls = float(r["count_long_short_ratio"])
            except Exception:
                continue
            if ts < oi_min:
                oi_new.append({"ts": ts, "open_interest": round(oi, 6)})
            elif ts in cur_oi:
                overlap_oi.append(abs(cur_oi[ts] - oi) / max(abs(cur_oi[ts]), 1e-9) * 100)
            if ts < ls_min:
                ls_new.append({"ts": ts, "long_short_ratio": round(ls, 4)})
            elif ts in cur_ls:
                overlap_ls.append(abs(cur_ls[ts] - ls) / max(abs(cur_ls[ts]), 1e-9) * 100)
    # 去重/排序/过滤到 target_start 之后（允许第一个小时边界）
    def _dedup(rows, key):
        seen = set(); out2 = []
        for r in sorted(rows, key=lambda x: x["ts"]):
            if r["ts"] >= target_start - 3600_000 and r["ts"] not in seen:
                seen.add(r["ts"]); out2.append(r)
        return out2
    out["open_interest"] = {"rows": _dedup(oi_new, "open_interest"), "days": ok_days,
                            "overlap_median_pct": round(sorted(overlap_oi)[len(overlap_oi)//2], 4) if overlap_oi else None,
                            "overlap_max_pct": round(max(overlap_oi), 4) if overlap_oi else None,
                            "overlap_n": len(overlap_oi)}
    out["long_short_ratio"] = {"rows": _dedup(ls_new, "long_short_ratio"), "days": ok_days,
                               "overlap_median_pct": round(sorted(overlap_ls)[len(overlap_ls)//2], 4) if overlap_ls else None,
                               "overlap_max_pct": round(max(overlap_ls), 4) if overlap_ls else None,
                               "overlap_n": len(overlap_ls)}
    # ── funding：monthly 归档；只追加 < 现有最早行 ──
    fr_exist = existing["funding_rate"]
    fr_min = int(fr_exist[0]["ts"]) if fr_exist else target_start
    fr_new: List[dict] = []
    cur_fr = {int(r["ts"]): float(r["funding_rate"]) for r in fr_exist}
    ov_fr: List[float] = []
    for ms in _months(fr_start, fr_min):
        data = _download(f"{BASE}/monthly/fundingRate/{sym}/{sym}-fundingRate-{ms}.zip", cache, log)
        if data is None:
            continue
        for r in _zip_csv(data):
            try:
                ts = int(r["calc_time"]); rate = float(r["last_funding_rate"])
            except Exception:
                continue
            if ts < fr_min and ts >= fr_start:
                fr_new.append({"ts": ts, "funding_rate": rate})
            elif ts in cur_fr:
                ov_fr.append(abs(cur_fr[ts] - rate))
    fr_new = sorted({r["ts"]: r for r in fr_new}.values(), key=lambda x: x["ts"])
    out["funding_rate"] = {"rows": fr_new, "overlap_n": len(ov_fr),
                           "overlap_max_abs": max(ov_fr) if ov_fr else None}
    # ── raw klines：daily 归档（15m/1h）；只追加 < 现有最早 bar ──
    return out


def build_klines_archive(sym: str, iv: str, target_start: int, existing: List[dict],
                         cache: Path, log=print) -> dict:
    """下载 15m/1h daily klines，返回比现有最早 bar 更早的行（append-only；不覆盖现有）。"""
    if not existing:
        return {"rows": [], "days": 0, "overlap_abs": []}
    first_ms = int(existing[0]["open_time"])
    cur = {int(r["open_time"]): float(r["close"]) for r in existing}
    new: List[dict] = []
    overlap_abs: List[float] = []
    ok = 0
    for ds in _dates(target_start, first_ms):
        data = _download(f"{BASE}/daily/klines/{sym}/{iv}/{sym}-{iv}-{ds}.zip", cache, log)
        if data is None:
            continue
        rows = _zip_csv(data)
        if not rows:
            continue
        ok += 1
        for r in rows:
            try:
                ts = int(r["open_time"])
                row = {
                    "open_time": ts, "open": float(r["open"]), "high": float(r["high"]),
                    "low": float(r["low"]), "close": float(r["close"]), "volume": float(r["volume"]),
                    "close_time": int(r["close_time"]), "quote_volume": float(r["quote_volume"]),
                    "trades": int(r["count"]), "taker_buy_base": float(r["taker_buy_volume"]),
                    "taker_buy_quote": float(r["taker_buy_quote_volume"]),
                }
            except Exception:
                continue
            if ts < first_ms:
                new.append(row)
            elif ts in cur:
                overlap_abs.append(abs(cur[ts] - row["close"]))
    new = sorted({r["open_time"]: r for r in new}.values(), key=lambda x: x["open_time"])
    new = [r for r in new if r["open_time"] >= target_start]
    return {"rows": new, "days": ok, "overlap_n": len(overlap_abs),
            "overlap_max_abs": max(overlap_abs) if overlap_abs else None}


def _download_klines_range(sym: str, iv: str, start_ms: int, end_ms: int, cache: Path, log=print) -> List[dict]:
    """下载 [start_ms, end_ms] 的 klines：完整月用 monthly zip，缺月/当月退回 daily；按 open_time 去重排序。"""
    rows: Dict[int, dict] = {}
    months = _months(start_ms, end_ms)
    for ms in months:
        got = False
        data = _download(f"{BASE}/monthly/klines/{sym}/{iv}/{sym}-{iv}-{ms}.zip", cache, log)
        if data is not None:
            got = True
            for r in _zip_csv(data):
                try:
                    ts = int(r["open_time"])
                    if start_ms <= ts <= end_ms:
                        rows[ts] = {
                            "open_time": ts, "open": float(r["open"]), "high": float(r["high"]),
                            "low": float(r["low"]), "close": float(r["close"]), "volume": float(r["volume"]),
                            "close_time": int(r["close_time"]), "quote_volume": float(r["quote_volume"]),
                            "trades": int(r["count"]), "taker_buy_base": float(r["taker_buy_volume"]),
                            "taker_buy_quote": float(r["taker_buy_quote_volume"]),
                        }
                except Exception:
                    continue
        if not got:
            # 该月 monthly 缺（如当月）→ 用 daily 归档按天补
            import datetime as _d
            y, mo = int(ms[:4]), int(ms[5:7])
            d0 = _d.datetime(y, mo, 1, tzinfo=_d.timezone.utc)
            d1 = (d0.replace(day=28) + _d.timedelta(days=4)).replace(day=1)
            for ds in _dates(int(d0.timestamp() * 1000), int(d1.timestamp() * 1000) - 1):
                dd = _download(f"{BASE}/daily/klines/{sym}/{iv}/{sym}-{iv}-{ds}.zip", cache, log)
                if dd is None:
                    continue
                for r in _zip_csv(dd):
                    try:
                        ts = int(r["open_time"])
                        if start_ms <= ts <= end_ms:
                            rows[ts] = {
                                "open_time": ts, "open": float(r["open"]), "high": float(r["high"]),
                                "low": float(r["low"]), "close": float(r["close"]), "volume": float(r["volume"]),
                                "close_time": int(r["close_time"]), "quote_volume": float(r["quote_volume"]),
                                "trades": int(r["count"]), "taker_buy_base": float(r["taker_buy_volume"]),
                                "taker_buy_quote": float(r["taker_buy_quote_volume"]),
                            }
                    except Exception:
                        continue
    return [rows[k] for k in sorted(rows)]


def _download_derived_range(sym: str, start_ms: int, end_ms: int, cache: Path, log=print) -> Dict[str, List[dict]]:
    """下载 [start_ms, end_ms] 的 OI/LS（daily metrics 5m → 小时行）与 funding（monthly）。"""
    oi: Dict[int, float] = {}; ls: Dict[int, float] = {}; fr: Dict[int, float] = {}
    for ds in _dates(start_ms, end_ms):
        data = _download(f"{BASE}/daily/metrics/{sym}/{sym}-metrics-{ds}.zip", cache, log)
        if data is None:
            continue
        for r in _zip_csv(data):
            try:
                ct = r.get("create_time") or ""
                if not ct.endswith(":00:00"):
                    continue
                ts = _hour_ms(ct)
                if ts < start_ms or ts > end_ms:
                    continue
                oi[ts] = round(float(r["sum_open_interest"]), 6)
                ls[ts] = round(float(r["count_long_short_ratio"]), 4)
            except Exception:
                continue
    for ms in _months(start_ms, end_ms):
        data = _download(f"{BASE}/monthly/fundingRate/{sym}/{sym}-fundingRate-{ms}.zip", cache, log)
        if data is None:
            continue
        for r in _zip_csv(data):
            try:
                ts = int(r["calc_time"]); rate = float(r["last_funding_rate"])
            except Exception:
                continue
            if start_ms <= ts <= end_ms:
                fr[ts] = rate
    return {"open_interest": [{"ts": k, "open_interest": oi[k]} for k in sorted(oi)],
            "long_short_ratio": [{"ts": k, "long_short_ratio": ls[k]} for k in sorted(ls)],
            "funding_rate": [{"ts": k, "funding_rate": fr[k]} for k in sorted(fr)]}


def run_fresh_profile(cfg: dict, args) -> int:
    """为新 profile（独立数据根）回填完整区间 raw/derived（非 append-only；要求空根）。"""
    from src.pipeline import profile as _profile
    from src.store import io as _io
    from src.store import manifest
    from src.store.paths import derived_path, klines_path, symbol_dir

    prof = _profile.active_profile(cfg)
    cache = Path(args.cache_dir)
    # fresh 模式（新根、空 history）允许 legacy 15m_1h：只做 archive 下载/写入，不改 Step1/2 契约；
    # legacy 的 append-only 回填仍走 main() 的非 fresh 分支。
    grid_ms = int(round(prof["decision_interval_minutes"] * 60_000))
    micro_ms = int(round(prof["micro_minutes"] * 60_000))
    to = int(time.time() * 1000) - micro_ms
    if args.ts_to:
        to = common.parse_ts(args.ts_to, cfg)
    to = (to // grid_ms) * grid_ms
    if args.ts_from:
        target_start = common.parse_ts(args.ts_from, cfg)
    else:
        target_start = to - args.total_days * DAY
    target_start = ((target_start + grid_ms - 1) // grid_ms) * grid_ms
    warmup_hours = max(prof["window_hours"]["micro"], prof["window_hours"]["macro"])
    raw_start = int(((target_start - warmup_hours * 3600_000) // DAY - 1) * DAY)
    print(f"profile={prof['id']} micro={prof['micro']} macro={prof['macro']} grid={prof['decision_interval_minutes']}m")
    print(f"target: {keys.iso_of(target_start)} .. {keys.iso_of(to)} ({args.total_days}d); raw_start={keys.iso_of(raw_start)} (warmup {warmup_hours/24:.1f}d + 1d)")
    for sym0 in [x.strip().upper() for x in args.symbols.split(",") if x.strip()]:
        sym = common.resolve(sym0, cfg)
        root = symbol_dir(sym, cfg)
        kp_micro = klines_path(sym, prof["micro"], cfg)
        kp_macro = klines_path(sym, prof["macro"], cfg)
        if kp_micro.exists() or kp_macro.exists():
            raise SystemExit(f"{sym}: {root} 已有 history（fresh 模式要求空根/新目录）")
        if not args.apply:
            print(f"[dry-run] {sym}: 将下载 {prof['micro']}/{prof['macro']} klines [{keys.iso_of(raw_start)}..{keys.iso_of(to)}]、"
                  f"OI/LS/funding 同区间 → {root}；加 --apply 才下载/写入")
            continue
        _io.ensure_dir(root)
        km = _download_klines_range(sym, prof["micro"], raw_start, to, cache, log=print)
        kmac = _download_klines_range(sym, prof["macro"], raw_start, to, cache, log=print)
        der = _download_derived_range(sym, raw_start, to, cache, log=print)
        # 写入（新根，直接覆盖空文件）
        _io.write_jsonl(kp_micro, km)
        _io.write_jsonl(kp_macro, kmac)
        for k in ("open_interest", "long_short_ratio", "funding_rate"):
            _io.write_jsonl(derived_path(sym, k, cfg), der[k])
        manifest.ensure_manifest(sym, cfg)
        print(f"[applied] {sym}: {prof['micro']}={len(km)} bars ({keys.iso_of(km[0]['open_time']) if km else '—'}..{keys.iso_of(km[-1]['open_time']) if km else '—'}), "
              f"{prof['macro']}={len(kmac)} bars, OI={len(der['open_interest'])}, LS={len(der['long_short_ratio'])}, funding={len(der['funding_rate'])}")
    return 0


def _fingerprint(sym: str, cfg: dict, tss: List[int]) -> str:
    out = []
    for ts in tss:
        w = window_at(sym, ts, cfg)
        out.append(keys.H("win", w) if w is not None else None)
    return keys.H("fps", out)


def _append_older(path: Path, new_rows: List[dict], ts_key: str, backup_dir: Path) -> None:
    """备份并把 new_rows（全部应早于现有最早）与现有行按 ts 排序写回。"""
    existing = []
    if path.exists():
        existing = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    old_min = min((int(r[ts_key]) for r in existing), default=None)
    for r in new_rows:
        if old_min is not None and int(r[ts_key]) >= old_min:
            raise ValueError(f"{path.name}: 新行 ts={r[ts_key]} >= 现有最早 {old_min}（拒绝覆盖/插入现有范围）")
    backup_dir.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, backup_dir / (path.name + ".bak"))
    merged = sorted([*existing, *new_rows], key=lambda r: int(r[ts_key]))
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in merged), encoding="utf-8")
    tmp.replace(path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Backfill older raw/derived from Binance Vision archive (dry-run default)")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--total-days", type=int, default=60)
    ap.add_argument("--cache-dir", default="/tmp/bn_archive")
    ap.add_argument("--apply", action="store_true", help="写回数据根（默认 dry-run）")
    ap.add_argument("--out", default=None)
    ap.add_argument("--timeframe", "--profile", dest="profile", default=None, help="Timeframe Profile id（非 legacy；fresh 模式必填）")
    ap.add_argument("--fresh", action="store_true", help="为新 profile 空数据根回填完整区间（非 append-only）")
    ap.add_argument("--from", dest="ts_from", default=None, help="fresh: 首个目标 decision ts（ISO）")
    ap.add_argument("--to", dest="ts_to", default=None, help="fresh: 最后目标 decision ts（ISO）")
    args = ap.parse_args(argv)
    if args.profile:
        os.environ["TIMEFRAME_PROFILE"] = args.profile
    cfg = load_system_config()
    from src.pipeline import profile as _profile
    if args.fresh or not _profile.active_profile(cfg)["legacy"]:
        return run_fresh_profile(cfg, args)
    cache = Path(args.cache_dir)
    report = {"target_days": args.total_days, "apply": args.apply, "symbols": {}}
    lines = ["# 归档回填 dry-run 报告（Binance Vision）", ""]
    for sym0 in [s.strip().upper() for s in args.symbols.split(",") if s.strip()]:
        sym = common.resolve(sym0, cfg)
        decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
        latest = int(decs[-1]["ts"]) if decs else 0
        target_start = latest - args.total_days * DAY       # 首个目标 decision ts
        raw_start = target_start - 16 * DAY                 # macro 需 336 根 = 14d 前导（多留 2d 余量）
        existing = {k: load_derived(sym, k, cfg) for k in ("open_interest", "long_short_ratio", "funding_rate")}
        out = build_archive_rows(sym, target_start, existing, cache, log=print)
        # raw klines：只追加比现有最早更早的 bar；同时做 overlap 校验
        micro = cfg["data"]["timeframes"]["micro"]["interval"]
        macro = cfg["data"]["timeframes"]["macro"]["interval"]
        kmic = load_klines(sym, micro, cfg); kmac = load_klines(sym, macro, cfg)
        kout = {micro: build_klines_archive(sym, micro, raw_start, kmic, cache, log=print),
                macro: build_klines_archive(sym, macro, raw_start, kmac, cache, log=print)}
        raw_need = {"target_start": keys.iso_of(target_start), "raw_start": keys.iso_of(raw_start),
                    "micro_first": keys.iso_of(int(kmic[0]["open_time"])) if kmic else None,
                    "macro_first": keys.iso_of(int(kmac[0]["open_time"])) if kmac else None,
                    "added": {iv: {"n": len(kout[iv]["rows"]),
                                   "first": keys.iso_of(int(kout[iv]["rows"][0]["open_time"])) if kout[iv]["rows"] else None,
                                   "last": keys.iso_of(int(kout[iv]["rows"][-1]["open_time"])) if kout[iv]["rows"] else None,
                                   "overlap_n": kout[iv].get("overlap_n"),
                                   "overlap_max_abs": kout[iv].get("overlap_max_abs")}
                              for iv in (micro, macro)}}
        if args.apply:
            # 校验现有 ts 的 window 指纹不变（追加仅更早行 → 应不变）
            probe_ts = sorted({int(d["ts"]) for d in decs[:1] + decs[-1:]} | {int(decs[len(decs)//2]["ts"])}) if decs else []
            fp_before = _fingerprint(sym, cfg, probe_ts)
            bdir = Path(tempfile.mkdtemp(prefix=f"bak_{sym}_"))
            for k in ("open_interest", "long_short_ratio", "funding_rate"):
                if out[k]["rows"]:
                    _append_older(derived_path(sym, k, cfg), out[k]["rows"], "ts", bdir)
            for iv in (micro, macro):
                if kout[iv]["rows"]:
                    _append_older(klines_path(sym, iv, cfg), kout[iv]["rows"], "open_time", bdir)
            fp_after = _fingerprint(sym, cfg, probe_ts)
            if fp_before != fp_after:
                raise RuntimeError(f"{sym}: 追加后现有 window 指纹变化（{fp_before} -> {fp_after}）；请恢复备份 {bdir}")
            print(f"[applied] {sym}: backups in {bdir}; window fingerprint unchanged={fp_after}")
        sym_rep = {"target_start": keys.iso_of(target_start), "raw_start": keys.iso_of(raw_start), "latest": keys.iso_of(latest),
                   "derived": {k: {"new": len(v["rows"]),
                                   "first": keys.iso_of(v["rows"][0]["ts"]) if v["rows"] else None,
                                   "last": keys.iso_of(v["rows"][-1]["ts"]) if v["rows"] else None,
                                   **{kk: v[kk] for kk in ("days", "overlap_n", "overlap_median_pct", "overlap_max_pct", "overlap_max_abs") if kk in v}}
                              for k, v in out.items()},
                   "raw": raw_need}
        report["symbols"][sym] = sym_rep
        lines += [f"## {sym}", "",
                  f"- 首个目标 decision（{args.total_days} 天）：{keys.iso_of(target_start)} · raw 回填起点（−16d）：{keys.iso_of(raw_start)} · 最新 decision：{keys.iso_of(latest)}",
                  f"- raw 覆盖：micro={raw_need['micro_first']} macro={raw_need['macro_first']}；将追加 micro {raw_need['added'][micro]['n']} 根（{raw_need['added'][micro]['first']} .. {raw_need['added'][micro]['last']}）、macro {raw_need['added'][macro]['n']} 根（{raw_need['added'][macro]['first']} .. {raw_need['added'][macro]['last']}）",
                  f"- 将追加 OI {len(out['open_interest']['rows'])} 行（{keys.iso_of(out['open_interest']['rows'][0]['ts']) if out['open_interest']['rows'] else '—'} .. {keys.iso_of(out['open_interest']['rows'][-1]['ts']) if out['open_interest']['rows'] else '—'}）；overlap 校验 {out['open_interest']['overlap_n']} 点，max diff {out['open_interest']['overlap_max_pct']}%",
                  f"- 将追加 LS {len(out['long_short_ratio']['rows'])} 行；overlap {out['long_short_ratio']['overlap_n']} 点，max diff {out['long_short_ratio']['overlap_max_pct']}%",
                  f"- 将追加 funding {len(out['funding_rate']['rows'])} 行；overlap {out['funding_rate']['overlap_n']} 点，max |diff| {out['funding_rate']['overlap_max_abs']}",
                  ""]
    md = "\n".join(lines) + "\n"
    print(md)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
