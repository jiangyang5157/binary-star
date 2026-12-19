"""Stage 3 — observation_read（LLM、strategy-agnostic 的方向/情景/风险 Read；非权威，不产 order）。

- 输入：Step2 Observation（source of truth；缺失时内存构建、不写）+ 两周期 overlay PNG（runtime 临时；不落盘）；
- 产物：``<root>/<SYM>/observation_read/<UTC ts>_<key>.json``（immutable；独立旧 read/read_key）；
- key = observation_key + model + prompt_hash + read_config_hash + image_preset + visual_hash + version；
- 失败（API/空响应/JSON/schema 不合法）重试 `retries` 次后不落盘、不缓存；required 策略由 Step4 fail-closed；
- 本 stage 不调用策略/不产 OrderIntent；0-LLM lane 不依赖本 stage。
"""
from __future__ import annotations

import argparse
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.pipeline.data import load_system_config
from src.pipeline.observation.config import load_observation_config
from src.pipeline.observation_read import (
    SCHEMA, ObservationReadError, build_read_prompt, load_read_config,
    read_config_hash, read_observation, validate_read_config, validate_read_payload,
)
from src.stages import common
from src.stages import observation as obs_stage
from src.store import artifacts, keys
from src.store.history import window_at
from src.utils.env_switch import add_switch_args, apply_switch_args
from src.utils.run_log import log_event


def _obs_for(symbol: str, ts: int, cfg: dict, obs_cfg: dict) -> tuple:
    """读已有 Step2 Observation；缺失时内存构建（write=False；不替 Step2 落盘）。"""
    rec = obs_stage.existing_observation(symbol, int(ts), cfg, obs_cfg)
    if rec is not None:
        return rec, False
    rec = obs_stage.build_observation_artifact(symbol, int(ts), cfg, obs_cfg, write=False)
    return rec, rec is not None


def _identity(symbol: str, ts: int, cfg: dict, read_cfg: dict, observation: dict) -> dict:
    from src.pipeline import profile as _profile
    prof = _profile.active_profile(cfg)
    prompt = build_read_prompt(observation, read_cfg, symbol=symbol, ts=int(ts), profile=prof["id"])
    ph = keys.canon_hash(prompt)
    ch = read_config_hash(read_cfg)
    vh = keys.visual_hash()
    model = keys.model_of(cfg)
    rkey = keys.observation_read_key(str(observation.get("key") or ""), model, ph, ch,
                                     read_cfg["image_preset"], vh)
    return {"key": rkey, "prompt": prompt, "prompt_hash": ph, "read_config_hash": ch,
            "visual_hash": vh, "model": model, "profile": prof["id"],
            "profile_hash": prof["profile_hash"], "image_preset": read_cfg["image_preset"]}


def _valid_cached(rec: Optional[dict], ident: dict) -> Optional[dict]:
    if not isinstance(rec, dict):
        return None
    try:
        if rec.get("key") != ident["key"] or rec.get("schema") != SCHEMA:
            return None
        if rec.get("read_version") != keys.OBSERVATION_READ_VERSION:
            return None
        if rec.get("prompt_hash") != ident["prompt_hash"] or rec.get("read_config_hash") != ident["read_config_hash"]:
            return None
        validate_read_payload(rec.get("read"))
        return rec
    except Exception:  # noqa: BLE001
        return None


def existing_observation_read(symbol: str, ts: int, cfg: Optional[dict] = None,
                              read_cfg: Optional[dict] = None) -> Optional[dict]:
    cfg = cfg or load_system_config()
    read_cfg = validate_read_config(read_cfg or load_read_config())
    symbol = common.resolve(symbol, cfg)
    obs_cfg = load_observation_config()
    obs, _ = _obs_for(symbol, int(ts), cfg, obs_cfg)
    if obs is None:
        return None
    ident = _identity(symbol, int(ts), cfg, read_cfg, obs)
    rec = artifacts.load_artifact("observation_read", symbol, int(ts), ident["key"], cfg)
    return _valid_cached(rec, ident)


def build_observation_read(symbol: str, ts: int, cfg: Optional[dict] = None,
                           read_cfg: Optional[dict] = None, client: Any = None,
                           write: bool = True, force: bool = False,
                           observation: Optional[dict] = None) -> Optional[dict]:
    """构建/复用一条 observation_read；observation 窗口不足→None；LLM/校验失败抛 ObservationReadError。"""
    cfg = cfg or load_system_config()
    read_cfg = validate_read_config(read_cfg or load_read_config())
    obs_cfg = load_observation_config()
    symbol = common.resolve(symbol, cfg)
    ts = int(ts)
    if observation is None:
        observation, _ = _obs_for(symbol, ts, cfg, obs_cfg)
    if observation is None:
        return None
    ident = _identity(symbol, ts, cfg, read_cfg, observation)
    path = artifacts.artifact_path("observation_read", symbol, ts, ident["key"], cfg)
    if path.is_file() and not force:
        rec = _valid_cached(artifacts.load_artifact("observation_read", symbol, ts, ident["key"], cfg), ident)
        if rec is not None:
            return rec
    win = window_at(symbol, ts, cfg)
    if win is None:
        return None
    # 两周期 overlay PNG 只在 runtime 临时目录生成；用完即删，不落数据根。
    from src.pipeline.obs_chart import render_observation_chart
    with tempfile.TemporaryDirectory(prefix="obs-read-") as tmp:
        chart = render_observation_chart(symbol, ts, win, observation, preset=read_cfg["image_preset"], out_dir=tmp)
        image_bytes: Dict[str, bytes] = {}
        for tfn in ("macro", "micro"):
            p = chart.get(tfn)
            if not p or not Path(p).is_file():
                raise ObservationReadError(f"PNG 生成失败: {tfn}")
            image_bytes[tfn] = Path(p).read_bytes()
        res = read_observation(symbol, ts, observation, read_cfg, cfg, image_bytes,
                               client=client, profile=ident["profile"])
    obs_persisted = bool(observation.get("key")) and artifacts.has_artifact(
        "observation", symbol, ts, str(observation.get("key")), cfg)
    payload: Dict[str, Any] = {
        "key": res["read_key"], "stage": "observation_read", "schema": SCHEMA,
        "symbol": symbol, "ts": ts,
        "observation_key": observation.get("key"),
        "observation_ref": f"observation/{keys.ts_name(ts)}_{observation.get('key')}.json",
        "observation_persisted": obs_persisted,
        "read_version": keys.OBSERVATION_READ_VERSION,
        "model": res["model"], "prompt_hash": res["prompt_hash"],
        "read_config_hash": res["read_config_hash"], "visual_hash": res["visual_hash"],
        "image_preset": res["image_preset"], "images": res["images"],
        "profile": ident["profile"], "profile_hash": ident["profile_hash"],
        "read": res["read"], "llm": res["llm"],
        "elapsed_ms": res["elapsed_ms"], "created_at": keys.now_iso(),
    }
    if write:
        if path.is_file():
            path.unlink()                # 新结果已通过 grounding；替换旧的 force/损坏缓存
        artifacts.write_artifact("observation_read", symbol, ts, res["read_key"], payload, cfg)
    return payload


def run(symbol: str, ts_list: List[int], cfg: Optional[dict] = None,
        read_cfg: Optional[dict] = None, client: Any = None,
        write: bool = True, force: bool = False, dry_run: bool = False,
        log: bool = True, run_id: Optional[str] = None) -> dict:
    cfg = cfg or load_system_config()
    read_cfg = validate_read_config(read_cfg or load_read_config())
    obs_cfg = load_observation_config()
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    if log:
        log_event("observation_read", "start", symbol=symbol, count=len(ts_list), dry_run=dry_run,
                  run_id=run_id, read_config_hash=read_config_hash(read_cfg))
    built = reused = skipped = failed = would_call = 0
    for ts in ts_list:
        ts = int(ts)
        obs, _ = _obs_for(symbol, ts, cfg, obs_cfg)
        if obs is None:
            skipped += 1
            continue
        ident = _identity(symbol, ts, cfg, read_cfg, obs)
        rec = _valid_cached(artifacts.load_artifact("observation_read", symbol, ts, ident["key"], cfg), ident)
        if rec is not None and not force:
            reused += 1
            continue
        if dry_run:
            would_call += 1
            continue
        try:
            payload = build_observation_read(symbol, ts, cfg, read_cfg, client=client,
                                             write=write, force=force, observation=obs)
        except Exception as exc:  # noqa: BLE001 - 单点失败不中断；不写失败 artifact
            failed += 1
            log_event("observation_read", "error", level="error", symbol=symbol, decision_ts=int(ts), error=str(exc)[:300], run_id=run_id)
            continue
        if payload is None:
            skipped += 1
        else:
            built += 1
    stats = {"symbol": symbol, "built": built, "reused": reused, "skipped": skipped,
             "would_call": would_call, "failed": failed, "dry_run": dry_run,
             "elapsed_ms": int((time.monotonic() - t0) * 1000)}
    if log:
        log_event("observation_read", "done", run_id=run_id, **stats)
    return stats


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 3: observation_read（LLM strategy-agnostic 方向/情景/风险 Read；非权威，不产 order）")
    parser.add_argument("symbol", help="如 BTC / BTCUSDT")
    parser.add_argument("--ts", default="now", help="ts（ms / ISO / now）")
    parser.add_argument("--from", dest="ts_from", default=None)
    parser.add_argument("--to", dest="ts_to", default=None)
    parser.add_argument("--all", action="store_true", help="整个网格")
    parser.add_argument("--step", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true", help="只报会新建多少条 read（不调 LLM）")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-write", action="store_true", help="调用/校验但不写 observation_read artifact（调试）")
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
    st = run(symbol, ts_list, cfg, client=None, write=not args.no_write,
             force=args.force, dry_run=args.dry_run)
    print(f"{symbol}: built={st['built']} reused={st['reused']} skipped={st['skipped']} "
          f"would_call={st['would_call']} failed={st['failed']} ({st['elapsed_ms']}ms)")
    if st["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
