"""Stage 2 (Observation v1)：raw window + derived → 分组观测 JSON（策略无关/方向无关）。

产物：``observation/<ts>_<key>.json``（独立 artifact；不改旧 feature/read/decision key）。
- 窗口/哈希复用 Step 1：``window_at`` / ``window_hashes``；全量 derived + peer klines hash 进 key；
- 版本：observation schema + config/profile hash（见 src/pipeline/observation/config.py）；
- 批处理：``run(..., workers=N)`` 使用 ``HistoryCache``（一次读入全量 raw/derived，再按 ts 切片）+
  ThreadPool；单 ts 也走同一路径（缓存只加载所需文件）；输出与单 ts 构建完全一致。
- 不调 LLM、不拉网络；窗口不足→跳过；缺失可选 derived→null/quality note。
"""
from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import time
from typing import Any, Dict, List, Optional

from src.pipeline.data import load_system_config
from src.pipeline.observation import build_observation
from src.pipeline.observation.config import load_observation_config, observation_config_hash, observation_version
from src.stages import common
from src.store import artifacts, keys
from src.store.history import DERIVED_KINDS, HistoryCache, load_derived, window_at, window_hashes
from src.store.io import write_json
from src.utils.env_switch import add_switch_args, apply_switch_args
from src.utils.run_log import log_event

ALL_DERIVED_KINDS = DERIVED_KINDS   # 单一来源：store.history.DERIVED_KINDS
# Bounded derived lookback matching positioning (168h / 90 funding) + liquidation_estimates (48h)
_DERIVED_OBS_LOOKBACK_MS = {
    "open_interest": 30 * 86_400_000,
    "long_short_ratio": 30 * 86_400_000,
    "taker_long_short_ratio": 30 * 86_400_000,
    "top_long_short_accounts": 30 * 86_400_000,
    "funding_rate": 90 * 86_400_000,
    "liquidations": 30 * 86_400_000,
}


def _all_derived(symbol: str, ts: int, cfg: dict, cache: Optional[HistoryCache] = None) -> Dict[str, List[Any]]:
    """有界 derived 序列（截止 ts，保留 positioning / liquidation_estimates 所需回看，防 O(T×N) 与键失效）。"""
    out: Dict[str, List[Any]] = {}
    for k in ALL_DERIVED_KINDS:
        lb = _DERIVED_OBS_LOOKBACK_MS.get(k, 30 * 86_400_000)
        start_ms = max(0, int(ts) - lb)
        if cache is not None:
            out[k] = cache.derived(symbol, k, cfg, start_ms=start_ms, end_ms=int(ts))
        else:
            out[k] = load_derived(symbol, k, cfg, start_ms=start_ms, end_ms=int(ts))
    return out


def _peer_data(symbol: str, ts: int, cfg: dict, obs_cfg: dict,
               cache: Optional[HistoryCache] = None) -> tuple:
    """跨品种 peer windows + hashes（Step1 同 root 多 symbol raw 对齐；缺失 → None/缺失标记）。"""
    ccfg = obs_cfg.get("cross") or {}
    if ccfg.get("enabled", True) is False:
        return {}, {}                       # 关闭跨品种：不读 peer，也不把 peer hash 纳入 key
    assets = [str(a).upper() for a in (ccfg.get("assets") or (cfg.get("data") or {}).get("cross_assets") or [])]
    windows: Dict[str, Optional[dict]] = {}
    hashes: Dict[str, Optional[str]] = {}
    for peer in assets:
        if peer == symbol.upper():
            continue
        w = window_at(peer, ts, cfg, cache=cache) if peer else None
        if w is not None:
            peer_micro = w.get("micro") or []
            if not peer_micro or int(peer_micro[-1].get("open_time") or -1) != int(ts):
                w = None
        windows[peer] = w
        hashes[peer] = (window_hashes(w)[0] if w is not None else None)
    return windows, hashes


def _plan(symbol: str, ts: int, cfg: dict, obs_cfg: dict,
          cache: Optional[HistoryCache] = None) -> Optional[dict]:
    """一次性算出 window/hashes/key/derived/peers（避免重复读盘）。"""
    window = window_at(symbol, ts, cfg, cache=cache)
    if window is None:
        return None
    klines_hash, derived_hash = window_hashes(window)
    derived_all = _all_derived(symbol, ts, cfg, cache=cache)
    peer_windows, peer_hashes = _peer_data(symbol, ts, cfg, obs_cfg, cache=cache)
    extra_hash = keys.H("obs_derived", derived_all, peer_hashes)
    from src.pipeline import profile as _profile
    pid = _profile.profile_id_of(cfg)
    obs_ver = observation_version(obs_cfg, profile_id=pid)
    okey = keys.observation_key(symbol, ts, klines_hash, derived_hash, extra_hash, obs_ver)
    return {"window": window, "klines_hash": klines_hash, "derived_hash": derived_hash,
            "extra_hash": extra_hash, "key": okey, "derived_all": derived_all,
            "peer_windows": peer_windows, "obs_ver": obs_ver}


def observation_key_at(symbol: str, ts: int, cfg: Optional[dict] = None,
                       obs_cfg: Optional[dict] = None,
                       cache: Optional[HistoryCache] = None) -> Optional[tuple]:
    """返回 (window, klines_hash, derived_hash, extra_hash, obs_key, obs_cfg)；窗口不足→None。"""
    from src.pipeline import profile as _profile
    cfg = cfg or load_system_config()
    obs_cfg = obs_cfg or load_observation_config(profile_id=_profile.profile_id_of(cfg))
    p = _plan(symbol, ts, cfg, obs_cfg, cache=cache)
    if p is None:
        return None
    return p["window"], p["klines_hash"], p["derived_hash"], p["extra_hash"], p["key"], obs_cfg


def existing_observation(symbol: str, ts: int, cfg: Optional[dict] = None,
                         obs_cfg: Optional[dict] = None,
                         cache: Optional[HistoryCache] = None) -> Optional[dict]:
    info = observation_key_at(symbol, ts, cfg, obs_cfg, cache=cache)
    if info is None:
        return None
    return artifacts.load_artifact("observation", symbol, ts, info[4], cfg)


def build_one(symbol: str, ts: int, cfg: dict, obs_cfg: dict, *, write: bool = True,
              force: bool = False, cache: Optional[HistoryCache] = None) -> tuple:
    """构建/复用单个 ts；返回 (payload|None, status: built|reused|skipped)。"""
    from src.pipeline import profile as _profile
    symbol = common.resolve(symbol, cfg)
    p = _plan(symbol, int(ts), cfg, obs_cfg, cache=cache)
    if p is None:
        return None, "skipped"
    okey = p["key"]
    path = artifacts.artifact_path("observation", symbol, int(ts), okey, cfg)
    if not force and path.is_file():
        rec = artifacts.load_artifact("observation", symbol, int(ts), okey, cfg)
        if rec is not None:
            return rec, "reused"
    prof = _profile.active_profile(cfg)
    pid = prof["id"]
    ver = {"obs_version": observation_version(obs_cfg, profile_id=pid),
           "config_hash": observation_config_hash(obs_cfg, profile_id=pid),
           "profile": pid, "profile_hash": prof["profile_hash"],
           "klines_hash": p["klines_hash"], "derived_hash": p["derived_hash"], "extra_hash": p["extra_hash"]}
    payload = build_observation(symbol, int(ts), p["window"], p["derived_all"], cfg=obs_cfg, sys_cfg=cfg,
                                version_info=ver, key=okey, peer_windows=p["peer_windows"])
    payload["created_at"] = keys.now_iso()
    if write:
        if force:
            write_json(path, payload)  # atomic overwrite only after successful build
        else:
            artifacts.write_artifact("observation", symbol, int(ts), okey, payload, cfg)
    return payload, "built"


def build_observation_artifact(symbol: str, ts: int, cfg: Optional[dict] = None,
                               obs_cfg: Optional[dict] = None, write: bool = True,
                               force: bool = False,
                               cache: Optional[HistoryCache] = None) -> Optional[dict]:
    from src.pipeline import profile as _profile
    cfg = cfg or load_system_config()
    obs_cfg = obs_cfg or load_observation_config(profile_id=_profile.profile_id_of(cfg))
    rec, _ = build_one(symbol, ts, cfg, obs_cfg, write=write, force=force, cache=cache)
    return rec


def ensure_observation(symbol: str, ts: int, cfg: Optional[dict] = None,
                       obs_cfg: Optional[dict] = None, write: bool = True) -> Optional[dict]:
    return build_observation_artifact(symbol, ts, cfg, obs_cfg, write=write)


def _chunk_worker(args: tuple) -> dict:
    """子进程 worker：每个进程加载一次 HistoryCache，顺序处理一段 ts。"""
    symbol, chunk, cfg, obs_cfg, write, force = args
    cache = HistoryCache(cfg)
    counts = {"built": 0, "reused": 0, "skipped": 0, "failed": 0}
    errors: List[str] = []
    skipped_ts: List[int] = []
    for ts in chunk:
        try:
            _, status = build_one(symbol, ts, cfg, obs_cfg, write=write, force=force, cache=cache)
            counts[status] = counts.get(status, 0) + 1
            if status == "skipped":
                skipped_ts.append(int(ts))
        except Exception as e:  # noqa: BLE001
            counts["failed"] += 1
            errors.append(f"{int(ts)}: {type(e).__name__}: {e}")
    return {"counts": counts, "errors": errors, "skipped_ts": skipped_ts,
            "cache": {"hits": cache.hits, "misses": cache.misses,
                      "klines_loaded": len(cache._klines), "derived_loaded": len(cache._derived)}}


def _fork_available() -> bool:
    try:
        mp.get_context("fork")
        return hasattr(os, "fork")
    except Exception:  # noqa: BLE001
        return False


def run(symbol: str, ts_list: List[int], cfg: Optional[dict] = None,
        obs_cfg: Optional[dict] = None, write: bool = True, log: bool = True,
        run_id: Optional[str] = None, workers: int = 1, force: bool = False) -> dict:
    """批量构建：一次缓存 raw/derived + 可选多进程并行；每 ts 独立、输出与单 ts 完全一致。

    - ``workers``：并发进程数（fork；每个 worker 加载一次缓存后顺序处理一段 ts）；默认 1；
      批处理建议 2–4；小批量（<2*workers 个 ts）或非 POSIX 环境自动退回单进程（缓存仍生效）。
    - 缓存生命周期仅本次 run；不跨 run 复用（避免 raw 更新后陈旧）。
    - 单 ts 异常不拖垮全批：计入 ``failed/errors``；CLI 有失败时退出码 1。
    """
    from src.pipeline import profile as _profile
    cfg = cfg or load_system_config()
    obs_cfg = obs_cfg or load_observation_config(profile_id=_profile.profile_id_of(cfg))
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    n_workers = max(1, int(workers or 1))
    ts_list = list(ts_list)
    use_proc = n_workers > 1 and len(ts_list) >= max(2 * n_workers, 6) and _fork_available()
    if log:
        log_event("observation", "start", symbol=symbol, count=len(ts_list), run_id=run_id,
                  workers=n_workers, parallel_mode=("process" if use_proc else "sequential"), cached=True)
    errors: List[str] = []
    skipped_ts: List[int] = []
    counts = {"built": 0, "reused": 0, "skipped": 0, "failed": 0}
    cache_stats = {"hits": 0, "misses": 0, "klines_loaded": 0, "derived_loaded": 0}
    if use_proc:
        n_chunks = min(n_workers, len(ts_list))
        chunks = [ts_list[i::n_chunks] for i in range(n_chunks)]
        ctx = mp.get_context("fork")
        try:
            with ctx.Pool(processes=n_chunks) as pool:
                res = pool.map(_chunk_worker, [(symbol, ch, cfg, obs_cfg, write, force) for ch in chunks])
            for r in res:
                for k in counts:
                    counts[k] += int(r["counts"].get(k, 0))
                errors.extend(r.get("errors") or [])
                skipped_ts.extend(r.get("skipped_ts") or [])
                for k in cache_stats:
                    cache_stats[k] += int((r.get("cache") or {}).get(k, 0))
            mode = "process"
        except Exception as e:  # noqa: BLE001 - 极端环境（fork 不可用/进程池失败）退回单进程
            errors.append(f"process pool fallback: {type(e).__name__}: {e}")
            use_proc = False
    if not use_proc:
        cache = HistoryCache(cfg)
        mode = "sequential"
        for ts in ts_list:
            try:
                payload, status = build_one(symbol, ts, cfg, obs_cfg, write=write, force=force, cache=cache)
                counts[status] = counts.get(status, 0) + 1
                if status == "skipped":
                    skipped_ts.append(int(ts))
                if log and len(ts_list) <= 8:
                    log_event("observation", "item", symbol=symbol, run_id=run_id, decision_ts=int(ts),
                              status=status, key=(payload or {}).get("key") if isinstance(payload, dict) else None,
                              obs_ref=("observation/" + keys.ts_name(int(ts)) + "_" + str((payload or {}).get("key")) + ".json") if isinstance(payload, dict) and payload.get("key") else None)
            except Exception as e:  # noqa: BLE001
                counts["failed"] += 1
                errors.append(f"{int(ts)}: {type(e).__name__}: {e}")
                if log:
                    log_event("observation", "error", level="error", symbol=symbol, error=str(e)[:300],
                              run_id=run_id, decision_ts=int(ts))
        cache_stats = {"hits": cache.hits, "misses": cache.misses,
                       "klines_loaded": len(cache._klines), "derived_loaded": len(cache._derived)}
    stats = {"symbol": symbol, "built": counts["built"], "reused": counts["reused"],
             "skipped": counts["skipped"], "failed": counts["failed"],
             "errors": errors[:10], "skipped_ts": skipped_ts[:20],
             "elapsed_ms": int((time.monotonic() - t0) * 1000),
             "workers": n_workers if use_proc else 1, "parallel_mode": mode,
             "cache": cache_stats}
    if log:
        done_fields: dict[str, Any] = {k: v for k, v in stats.items() if k != "errors"}
        log_event("observation", "done", run_id=run_id, **done_fields)
    return stats


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 2: observation（策略无关市场观测；Step 2 v1）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--ts", default="now", help="ts（ms / ISO / now）")
    parser.add_argument("--from", dest="ts_from", default=None)
    parser.add_argument("--to", dest="ts_to", default=None)
    parser.add_argument("--all", action="store_true", help="整个网格")
    parser.add_argument("--step", type=int, default=None)
    parser.add_argument("--workers", type=int, default=4, help="批处理并发进程数（默认 4；单 ts 自动 1）")
    parser.add_argument("--no-write", action="store_true", help="只构建/校验，不写 artifact（演示/测试）")
    parser.add_argument("--force", action="store_true", help="忽略已有 observation 重新构建")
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
    obs_cfg = load_observation_config()
    st = run(symbol, ts_list, cfg, obs_cfg, write=not args.no_write, workers=args.workers, force=args.force)
    print(f"{symbol}: built={st['built']} reused={st['reused']} skipped={st['skipped']} failed={st['failed']} "
          f"({st['elapsed_ms']}ms, workers={st['workers']}, cache={st['cache']})")
    for err in st.get("errors") or []:
        print("ERROR", err)
    if st["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
