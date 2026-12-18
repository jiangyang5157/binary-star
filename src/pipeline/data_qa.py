"""Step 1 数据 QA / 快照：校验 raw history（klines + derived），产出可提交的 dataset manifest。

只读、0 LLM、不写数据根。用于：
- 冻结前验证（缺口/重复/OHLC/排序/派生覆盖/必需字段/sha256）；
- `profile status` 复用 coverage 摘要；
- step2 读取前确认数据契约（dataset_version=raw_v1）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.store.history import DERIVED_KINDS, REQUIRED_DERIVED, interval_ms

OHLC_FIELDS = ("open_time", "open", "high", "low", "close", "volume", "close_time")
KLINE_EXTRA = ("quote_volume", "trades", "taker_buy_base", "taker_buy_quote")
DERIVED_FIELDS = {
    "open_interest": ("ts", "open_interest"),
    "long_short_ratio": ("ts", "long_short_ratio"),
    "taker_long_short_ratio": ("ts", "long_short_ratio"),
    "top_long_short_accounts": ("ts", "long_short_ratio"),
    "funding_rate": ("ts", "funding_rate"),
}


def _iso(ms: Optional[int]) -> Optional[str]:
    if ms is None:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(ms) / 1000))


def _read_jsonl(path: Path) -> tuple[List[dict], int]:
    rows, bad = [], 0
    if not path.is_file():
        return rows, bad
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except Exception:  # noqa: BLE001
                bad += 1
    return rows, bad


def _sha256(path: Path) -> Optional[str]:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _kline_summary(path: Path, interval: str, with_hash: bool) -> dict:
    rows, bad = _read_jsonl(path)
    ims = interval_ms(interval)
    out: Dict[str, Any] = {"kind": "klines", "interval": interval, "path": path.name,
                          "rows": len(rows), "exists": path.is_file(), "bad_lines": bad}
    if rows:
        ts = [int(r["open_time"]) for r in rows]
        gaps = [(a, b) for a, b in zip(ts, ts[1:]) if b - a != ims]
        out.update({
            "first_ts": ts[0], "last_ts": ts[-1], "first": _iso(ts[0]), "last": _iso(ts[-1]),
            "dups": len(ts) - len(set(ts)), "sorted": ts == sorted(ts),
            "gaps": len(gaps), "gap_samples": [g[0] for g in gaps[:10]],
            "missing_fields": sorted({k for r in rows for k in OHLC_FIELDS if r.get(k) is None}),
            "missing_extra": sorted({k for r in rows for k in KLINE_EXTRA if r.get(k) is None}),
            "bad_ohlc": sum(1 for r in rows if not (
                r["low"] <= r["open"] <= r["high"] and r["low"] <= r["close"] <= r["high"]
                and r["low"] <= r["high"] and r["volume"] >= 0)),
        })
    if with_hash:
        out["sha256"] = _sha256(path)
        out["bytes"] = path.stat().st_size if path.is_file() else 0
    return out


def _derived_summary(path: Path, kind: str, with_hash: bool) -> dict:
    rows, bad = _read_jsonl(path)
    out: Dict[str, Any] = {"kind": kind, "path": path.name, "rows": len(rows),
                          "exists": path.is_file(), "bad_lines": bad}
    if rows:
        ts = [int(r["ts"]) for r in rows]
        diffs = [b - a for a, b in zip(ts, ts[1:])]
        out.update({
            "first_ts": ts[0], "last_ts": ts[-1], "first": _iso(ts[0]), "last": _iso(ts[-1]),
            "dups": len(ts) - len(set(ts)), "sorted": ts == sorted(ts),
            "median_step_h": round(statistics.median(diffs) / 3_600_000.0, 3) if diffs else None,
            "max_gap_h": round(max(diffs) / 3_600_000.0, 3) if diffs else None,
            "missing_fields": sorted({k for r in rows for k in DERIVED_FIELDS.get(kind, ("ts",)) if r.get(k) is None}),
        })
    if with_hash:
        out["sha256"] = _sha256(path)
        out["bytes"] = path.stat().st_size if path.is_file() else 0
    return out


def _manifest_check(root: Path, symbol: str, cfg: dict) -> dict:
    mp = root / symbol / "manifest.json"
    issues: List[str] = []
    m = None
    if mp.is_file():
        try:
            m = json.loads(mp.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            issues.append(f"manifest 不可解析: {e}")
    else:
        issues.append("缺少 manifest.json")
    tf = (cfg.get("data") or {}).get("timeframes") or {}
    want_tf = {k: str((tf.get(k) or {}).get("interval", "")) for k in ("macro", "micro")}
    prof = _profile.active_profile(cfg)
    if m:
        if m.get("symbol") != symbol:
            issues.append(f"manifest symbol={m.get('symbol')} != {symbol}")
        if m.get("timeframes") != want_tf:
            issues.append(f"manifest timeframes={m.get('timeframes')} != {want_tf}")
        if not prof["legacy"] and m.get("profile") != prof["id"]:
            issues.append(f"manifest profile={m.get('profile')} != {prof['id']}")
    return {"exists": bool(m), "issues": issues, "profile": prof["id"], "legacy": prof["legacy"]}


def summarize_symbol(symbol: str, root: Path, cfg: Optional[dict] = None,
                     with_hash: bool = True) -> dict:
    """单 symbol 的 raw 数据摘要 + 校验结果（只读）。"""
    cfg = cfg or load_system_config()
    symbol = str(symbol).upper()
    root = Path(root)
    tf = (cfg.get("data") or {}).get("timeframes") or {}
    intervals = []
    for k in ("macro", "micro"):
        iv = str((tf.get(k) or {}).get("interval", ""))
        if iv and iv not in intervals:
            intervals.append(iv)
    manifest = _manifest_check(root, symbol, cfg)
    issues = list(manifest["issues"])
    hd = root / symbol / "history"
    klines = [_kline_summary(hd / f"{iv}.jsonl", iv, with_hash) for iv in intervals]
    for k in klines:
        if not k["exists"]:
            issues.append(f"缺少 klines {k['interval']}")
            continue
        for key, msg in (("gaps", "缺口"), ("dups", "重复"), ("bad_lines", "坏行")):
            if k.get(key):
                issues.append(f"klines {k['interval']} {msg}={k[key]}")
        if not k.get("sorted", True):
            issues.append(f"klines {k['interval']} 未按时间排序")
        if k.get("bad_ohlc"):
            issues.append(f"klines {k['interval']} OHLC 异常={k['bad_ohlc']}")
        if k.get("missing_fields"):
            issues.append(f"klines {k['interval']} 缺字段={k['missing_fields']}")
        if k.get("missing_extra"):
            issues.append(f"klines {k['interval']} 缺扩展字段={k['missing_extra']}")
    derive_cfg = (cfg.get("data") or {}).get("derive") or {}
    derived: Dict[str, dict] = {}
    for kind in DERIVED_KINDS:
        p = hd / "derived" / f"{kind}.jsonl"
        if p.is_file():
            d = _derived_summary(p, kind, with_hash)
            derived[kind] = d
            for key, msg in (("dups", "重复"), ("bad_lines", "坏行")):
                if d.get(key):
                    issues.append(f"derived {kind} {msg}={d[key]}")
            if not d.get("sorted", True):
                issues.append(f"derived {kind} 未按时间排序")
            if d.get("missing_fields"):
                issues.append(f"derived {kind} 缺字段={d['missing_fields']}")
    for kind in REQUIRED_DERIVED:
        if derive_cfg.get(kind) and kind not in derived:
            issues.append(f"缺少必需 derived: {kind}")
        elif derive_cfg.get(kind) and not derived[kind]["rows"]:
            issues.append(f"必需 derived 为空: {kind}")
    # 已声明但 API 无源/不采的项：只作说明，不作为失败
    notes: List[str] = []
    if not derive_cfg.get("liquidations", False):
        notes.append("liquidations: Binance 无公开全市场数据，按缺失处理（feature available=false）")
    for kind in ("taker_long_short_ratio", "top_long_short_accounts"):
        if derive_cfg.get(kind) and kind not in derived:
            notes.append(f"{kind}: 当前根未采集（新根会在下一次 derived 抓取时带上）")
    return {
        "symbol": symbol, "history_dir": str(hd.relative_to(root)) if hd.is_relative_to(root) else str(hd),
        "manifest": manifest, "klines": klines, "derived": derived,
        "ok": not issues, "issues": issues, "notes": notes,
    }


def build_dataset_manifest(root: Optional[Path] = None, cfg: Optional[dict] = None,
                           symbols: Optional[List[str]] = None, with_hash: bool = True,
                           dataset_version: str = "raw_v1") -> dict:
    """生成 dataset manifest（可提交仓库；不含 raw 本体）。"""
    cfg = cfg or load_system_config()
    root = Path(root) if root is not None else Path((cfg.get("data") or {}).get("root") or "backtest")
    if not root.is_absolute():
        from src.utils.path_utils import resolve_project_root
        root = Path(resolve_project_root()) / root
    if symbols is None:
        symbols = sorted(p.name for p in root.iterdir() if p.is_dir() and (p / "history").is_dir()) if root.is_dir() else []
    syms = [summarize_symbol(s, root, cfg, with_hash=with_hash) for s in symbols]
    prof = _profile.active_profile(cfg)
    from src.utils.path_utils import resolve_project_root
    try:
        root_disp = str(root.relative_to(Path(resolve_project_root())))
    except ValueError:
        root_disp = str(root)
    cross = [str(x).upper() for x in ((cfg.get("data") or {}).get("cross_assets") or [])]
    cross_info = {"declared": cross,
                  "present": [s for s in cross if (root / s / "history").is_dir()],
                  "missing": [s for s in cross if not (root / s / "history").is_dir()]}
    return {
        "dataset_version": dataset_version,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "root": root_disp,
        "cross_assets": cross_info,
        "profile": {"id": prof["id"], "legacy": prof["legacy"], "micro": prof["micro"],
                    "macro": prof["macro"], "profile_hash": prof["profile_hash"],
                    "scheme_hash": prof["scheme_hash"]},
        "source": "Binance USDⓈ-M futures (klines + openInterest/LS/takerLS/topLS account ratios + fundingRate)",
        "api_limits": {
            "klines": "1000/req, client paginates; closed bars only; required fields OHLCV+quote_volume+trades+taker_buy",
            "open_interest / long_short_ratio / taker_long_short_ratio / top_long_short_accounts": "~30d retention via REST (29.4d cap); older via Binance Vision archive (scripts/backfill_archive.py)",
            "funding_rate": "<=1000/req, cadence per symbol (8h/4h); no pagination in current derive fetch",
            "liquidations": "NO public market-wide endpoint; intentionally absent (config false); feature marks available=false",
            "orderbook / aggTrades history": "not collected in raw_v1",
        },
        "ok": all(s["ok"] for s in syms),
        "symbols": syms,
    }


def _cli(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Step 1 raw data QA / dataset manifest（只读，不写数据根）")
    ap.add_argument("--root", default=None, help="数据根（默认 cfg.data.root/backtest）")
    ap.add_argument("--symbols", default="", help="逗号分隔（默认根下所有含 history 的 symbol）")
    ap.add_argument("--out", default=None, help="写 dataset manifest JSON（如 docs/notes/data-v1-manifest.json）")
    ap.add_argument("--no-hash", action="store_true", help="跳过 sha256（快速 status 用）")
    ap.add_argument("--json", action="store_true", help="stdout 打印 JSON")
    args = ap.parse_args(argv)
    cfg = load_system_config()
    syms = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or None
    root = Path(args.root) if args.root else None
    man = build_dataset_manifest(root, cfg, syms, with_hash=not args.no_hash)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(man, ensure_ascii=False, indent=2))
    else:
        print(f"dataset={man['dataset_version']} profile={man['profile']['id']} root={man['root']} "
              f"ok={man['ok']} symbols={[s['symbol'] for s in man['symbols']]}")
        for s in man["symbols"]:
            kl = ", ".join(f"{k['interval']}:{k.get('rows', 0)}[{k.get('first','')}..{k.get('last','')}]"
                           for k in s["klines"])
            dv = ", ".join(f"{k}:{v.get('rows', 0)}" for k, v in s["derived"].items())
            print(f"  {s['symbol']}: {kl} | derived: {dv or '-'} | ok={s['ok']}")
            for i in s["issues"]:
                print(f"    ISSUE: {i}")
            for n in s["notes"]:
                print(f"    note: {n}")
    return 0 if man["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(_cli())
