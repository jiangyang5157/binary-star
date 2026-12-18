"""Stage 2 (Observation v1)：raw window + derived → 分组观测 JSON（策略无关/方向无关）。

产物：``observation/<ts>_<key>.json``（独立 artifact；不改旧 feature/read/decision key）。
- 窗口/哈希复用 Step 1：``window_at`` / ``window_hashes``；额外比例类（taker/top LS）单独进 key；
- 版本：observation schema + config/profile hash（见 src/pipeline/observation/config.py）；
- 不调 LLM、不拉网络；窗口不足→跳过；缺失可选 derived→null/quality note。
"""
from __future__ import annotations

import argparse
import time
from typing import Any, Dict, List, Optional

from src.pipeline.data import load_system_config
from src.pipeline.observation import build_observation
from src.pipeline.observation.config import load_observation_config, observation_config_hash, observation_version
from src.stages import common
from src.store import artifacts, keys
from src.store.history import load_derived, window_at, window_hashes
from src.utils.env_switch import add_switch_args, apply_switch_args
from src.utils.run_log import log_event

ALL_DERIVED_KINDS = ("open_interest", "long_short_ratio", "funding_rate",
                    "taker_long_short_ratio", "top_long_short_accounts", "liquidations")


def _all_derived(symbol: str, ts: int, cfg: dict) -> Dict[str, List[Any]]:
    """全量 derived 序列（截止 ts；用于 positioning 的 delta/z/percentile 与 content hash）。

    注意：window_at 的 derived 只为 legacy 窗口摘要（lookback 很短）；positioning 需要完整历史，
    因此 observation 单独读取全量 derived，并把其 hash 纳入 observation key。
    """
    return {k: load_derived(symbol, k, cfg, end_ms=ts) for k in ALL_DERIVED_KINDS}


def _peer_data(symbol: str, ts: int, cfg: dict, obs_cfg: dict) -> tuple:
    """跨品种 peer windows + hashes（Step1 同 root 多 symbol raw 对齐；缺失 → None/缺失标记）。"""
    ccfg = obs_cfg.get("cross") or {}
    assets = [str(a).upper() for a in (ccfg.get("assets") or (cfg.get("data") or {}).get("cross_assets") or [])]
    windows: Dict[str, Optional[dict]] = {}
    hashes: Dict[str, Optional[str]] = {}
    for peer in assets:
        if peer == symbol.upper():
            continue
        w = window_at(peer, ts, cfg) if peer else None
        windows[peer] = w
        hashes[peer] = (window_hashes(w)[0] if w is not None else None)
    return windows, hashes


def observation_key_at(symbol: str, ts: int, cfg: Optional[dict] = None,
                       obs_cfg: Optional[dict] = None) -> Optional[tuple]:
    """返回 (window, klines_hash, derived_hash, extra_hash, obs_key, obs_cfg)；窗口不足→None。"""
    cfg = cfg or load_system_config()
    obs_cfg = obs_cfg or load_observation_config()
    window = window_at(symbol, ts, cfg)
    if window is None:
        return None
    klines_hash, derived_hash = window_hashes(window)
    derived_all = _all_derived(symbol, ts, cfg)
    _, peer_hashes = _peer_data(symbol, ts, cfg, obs_cfg)
    extra_hash = keys.H("obs_derived", derived_all, peer_hashes)
    obs_ver = observation_version(obs_cfg)
    okey = keys.observation_key(symbol, ts, klines_hash, derived_hash, extra_hash, obs_ver)
    return window, klines_hash, derived_hash, extra_hash, okey, obs_cfg


def existing_observation(symbol: str, ts: int, cfg: Optional[dict] = None,
                         obs_cfg: Optional[dict] = None) -> Optional[dict]:
    info = observation_key_at(symbol, ts, cfg, obs_cfg)
    if info is None:
        return None
    return artifacts.load_artifact("observation", symbol, ts, info[4], cfg)


def build_observation_artifact(symbol: str, ts: int, cfg: Optional[dict] = None,
                               obs_cfg: Optional[dict] = None, write: bool = True,
                               force: bool = False) -> Optional[dict]:
    from src.pipeline import profile as _profile
    cfg = cfg or load_system_config()
    obs_cfg = obs_cfg or load_observation_config()
    symbol = common.resolve(symbol, cfg)
    info = observation_key_at(symbol, ts, cfg, obs_cfg)
    if info is None:
        return None
    window, klines_hash, derived_hash, extra_hash, okey, obs_cfg = info
    if not force:
        rec = artifacts.load_artifact("observation", symbol, ts, okey, cfg)
        if rec is not None:
            return rec
    prof = _profile.active_profile()
    derived = _all_derived(symbol, ts, cfg)
    peer_windows, _ = _peer_data(symbol, ts, cfg, obs_cfg)
    ver = {"obs_version": observation_version(obs_cfg), "config_hash": observation_config_hash(obs_cfg),
           "profile": prof["id"], "profile_hash": prof["profile_hash"],
           "klines_hash": klines_hash, "derived_hash": derived_hash, "extra_hash": extra_hash}
    payload = build_observation(symbol, int(ts), window, derived, cfg=obs_cfg, sys_cfg=cfg,
                                version_info=ver, key=okey, peer_windows=peer_windows)
    payload["created_at"] = keys.now_iso()
    if write:
        artifacts.write_artifact("observation", symbol, int(ts), okey, payload, cfg)
    return payload


def ensure_observation(symbol: str, ts: int, cfg: Optional[dict] = None,
                       obs_cfg: Optional[dict] = None, write: bool = True) -> Optional[dict]:
    return build_observation_artifact(symbol, ts, cfg, obs_cfg, write=write)


def run(symbol: str, ts_list: List[int], cfg: Optional[dict] = None,
        obs_cfg: Optional[dict] = None, write: bool = True, log: bool = True,
        run_id: Optional[str] = None) -> dict:
    cfg = cfg or load_system_config()
    obs_cfg = obs_cfg or load_observation_config()
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    if log:
        log_event("observation", "start", symbol=symbol, count=len(ts_list), run_id=run_id)
    built = reused = skipped = 0
    for ts in ts_list:
        if existing_observation(symbol, ts, cfg, obs_cfg) is not None:
            reused += 1
            continue
        rec = build_observation_artifact(symbol, ts, cfg, obs_cfg, write=write)
        if rec is None:
            skipped += 1
        else:
            built += 1
    stats = {"symbol": symbol, "built": built, "reused": reused, "skipped": skipped,
             "elapsed_ms": int((time.monotonic() - t0) * 1000)}
    if log:
        log_event("observation", "done", run_id=run_id, **stats)
    return stats


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 2: observation（策略无关市场观测；Step 2 v1）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--ts", default="now", help="ts（ms / ISO / now）")
    parser.add_argument("--from", dest="ts_from", default=None)
    parser.add_argument("--to", dest="ts_to", default=None)
    parser.add_argument("--all", action="store_true", help="整个网格")
    parser.add_argument("--step", type=int, default=None)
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
    if args.force:
        for ts in ts_list:
            info = observation_key_at(symbol, ts, cfg, obs_cfg)
            if info is not None:
                p = artifacts.artifact_path("observation", symbol, ts, info[4], cfg)
                if p.is_file():
                    p.unlink()
    st = run(symbol, ts_list, cfg, obs_cfg, write=not args.no_write)
    print(f"{symbol}: built={st['built']} reused={st['reused']} skipped={st['skipped']} ({st['elapsed_ms']}ms)")


if __name__ == "__main__":
    main()
