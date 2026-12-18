"""Stage 2 — feature（蒸馏）：有界窗口 → FeaturePack → 内容寻址产物 ``feature/<ts>_<key>.json``。

- 输入：history 窗口（klines + derived）+ ``distill.yaml``（含 window / 指标 / 阈值）
- 输出：``{key, stage, symbol, ts, window, distill_version, features, created_at}``
- 幂等：同 (symbol, ts, 窗口 hash, distill_version) → 同一个 key；已存在直接复用
- 窗口不完整 / 必要 derived 缺失 → 返回 None（该 ts 不是有效决策点）
"""
from __future__ import annotations

import argparse
import time
from typing import Any, Dict, List, Optional

from src.utils.env_switch import add_switch_args, apply_switch_args
from src.pipeline.data import RawMarketData, load_system_config
from src.pipeline.distill import FeaturePack, distill, load_distill_config
from src.stages import common
from src.store import artifacts, keys
from src.store.history import derived_digest_inputs, to_candles, window_at, window_hashes
from src.utils.run_log import log_event


def feature_pack_from_artifact(rec: dict) -> FeaturePack:
    """feature 产物 → FeaturePack（供读盘 / 决策 / 复盘使用）。"""
    f = rec.get("features") or {}
    return FeaturePack(
        symbol=rec.get("symbol", ""), distilled_at=rec.get("created_at", ""),
        macro=f.get("macro") or {}, micro=f.get("micro") or {},
        regime=f.get("regime") or {}, derived=f.get("derived") or {},
        v2=f.get("v2"),
    )


def feature_key_at(symbol: str, ts: int, cfg: Optional[dict] = None,
                   distill_cfg: Optional[dict] = None) -> Optional[tuple]:
    """(window, klines_hash, derived_hash, feature_key)；窗口不完整 → None。"""
    cfg = cfg or load_system_config()
    window = window_at(symbol, ts, cfg)
    if window is None:
        return None
    klines_hash, derived_hash = window_hashes(window)
    fkey = keys.feature_key(symbol, ts, klines_hash, derived_hash, keys.distill_version())
    return window, klines_hash, derived_hash, fkey


def existing_feature(symbol: str, ts: int, cfg: Optional[dict] = None) -> Optional[dict]:
    """按当前窗口/版本算 key → 若已存在则返回产物（不蒸馏）。"""
    info = feature_key_at(symbol, ts, cfg)
    if info is None:
        return None
    _, _, _, fkey = info
    return artifacts.load_artifact("feature", symbol, ts, fkey, cfg)


def build_feature(symbol: str, ts: int, cfg: Optional[dict] = None,
                  distill_cfg: Optional[dict] = None, write: bool = True) -> Optional[dict]:
    """为一个 ts 产出（或复用）feature 产物；窗口不完整返回 None。"""
    cfg = cfg or load_system_config()
    dcfg = distill_cfg or load_distill_config()
    symbol = common.resolve(symbol, cfg)
    info = feature_key_at(symbol, ts, cfg, dcfg)
    if info is None:
        return None
    window, klines_hash, derived_hash, fkey = info
    rec = artifacts.load_artifact("feature", symbol, ts, fkey, cfg)
    if rec is not None:
        return rec
    raw = RawMarketData(
        symbol=symbol, collected_at=keys.now_iso(),
        macro=to_candles(window["macro"]), micro=to_candles(window["micro"]),
        **derived_digest_inputs(window),
    )
    pack = distill(raw, dcfg)
    meta = window["meta"]
    payload: Dict[str, Any] = {
        "key": fkey, "stage": "feature", "symbol": symbol, "ts": int(ts),
        "window": {
            "macro_bars": meta["macro_bars"], "micro_bars": meta["micro_bars"],
            "klines_hash": klines_hash, "derived_hash": derived_hash,
            "start_ms": meta["start_ms"], "end_ms": meta["end_ms"],
        },
        "distill_version": keys.distill_version(),
        "features": {
            "macro": pack.macro, "micro": pack.micro,
            "regime": pack.regime, "derived": pack.derived,
            **({"v2": pack.v2} if pack.v2 is not None else {}),
        },
        "created_at": keys.now_iso(),
    }
    if write:
        artifacts.write_artifact("feature", symbol, ts, fkey, payload, cfg)
    return payload


def ensure_feature(symbol: str, ts: int, cfg: Optional[dict] = None,
                   distill_cfg: Optional[dict] = None) -> Optional[dict]:
    return build_feature(symbol, ts, cfg, distill_cfg)


def run(symbol: str, ts_list: List[int], cfg: Optional[dict] = None,
        log: bool = True, run_id: Optional[str] = None) -> dict:
    cfg = cfg or load_system_config()
    dcfg = load_distill_config()
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    if log:
        log_event("feature", "start", symbol=symbol, count=len(ts_list), run_id=run_id)
    built = reused = skipped = 0
    for ts in ts_list:
        if existing_feature(symbol, ts, cfg) is not None:
            reused += 1
            continue
        rec = build_feature(symbol, ts, cfg, dcfg)
        if rec is None:
            skipped += 1
        else:
            built += 1
    stats = {"symbol": symbol, "built": built, "reused": reused, "skipped": skipped,
             "elapsed_ms": int((time.monotonic() - t0) * 1000)}
    if log:
        log_event("feature", "done", run_id=run_id, **stats)
    return stats


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 2: feature（蒸馏）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--ts", default="now", help="ts（ms / ISO / now）")
    parser.add_argument("--from", dest="ts_from", default=None)
    parser.add_argument("--to", dest="ts_to", default=None)
    parser.add_argument("--all", action="store_true", help="整个网格")
    parser.add_argument("--step", type=int, default=None)
    add_switch_args(parser)
    args = parser.parse_args(argv)
    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        parser.error(f"timeframe/data-root 无效: {e}")
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    if args.all or args.ts_from or args.ts_to:
        lo = common.parse_ts(args.ts_from, cfg) if args.ts_from else None
        hi = common.parse_ts(args.ts_to, cfg) if args.ts_to else None
        ts_list = common.grid_ts(symbol, cfg, args.step, lo, hi)
    else:
        ts_list = [common.parse_ts(args.ts, cfg)]
    st = run(symbol, ts_list, cfg)
    print(f"{symbol}: built={st['built']} reused={st['reused']} skipped={st['skipped']} ({st['elapsed_ms']}ms)")


if __name__ == "__main__":
    main()
