"""Stage 3 — read（LLM 读盘）：feature → MarketRead → 内容寻址产物 ``read/<ts>_<key>.json``。

- read key 覆盖"LLM 看到的全部输入"： ``feature_key + model + prompt_hash + visual_hash + READ_VERSION``
- 幂等 + 成本控制：同一输入只调一次 LLM；已存在直接复用；``dry_run`` 只报"会调 N 次"。
- 读盘失败不落盘（下次可续跑）。
"""
from __future__ import annotations

import argparse
import tempfile
import time
from typing import Any, Dict, List, Optional

from src.utils.env_switch import add_switch_args, apply_switch_args
from src.pipeline.data import RawMarketData, load_system_config
from src.pipeline.distill import load_distill_config
from src.pipeline.read import MarketRead, read_market, rule_market_read
from src.stages import common
from src.stages.feature import ensure_feature, feature_key_at, feature_pack_from_artifact
from src.store import artifacts, keys
from src.store.history import derived_digest_inputs, to_candles, window_at
from src.utils.run_log import log_event


def market_read_from_artifact(rec: dict) -> MarketRead:
    r = rec.get("read") or {}
    return MarketRead(
        macro=r.get("macro", ""), micro=r.get("micro", ""),
        reasoning=r.get("reasoning", ""), raw=r.get("raw"),
        macro_confidence=r.get("macro_confidence"),
    )


def read_key_for(feature_key_str: str, cfg: dict) -> Dict[str, str]:
    from src.pipeline import profile as _profile
    prof = _profile.active_profile(cfg)
    if prof["read_mode"] == "rule_momentum":
        return {
            "key": keys.rule_read_key(feature_key_str, prof["profile_hash"]),
            "model": "rule_momentum", "prompt_hash": "", "visual_hash": "",
            "read_version": keys.RULE_READ_VERSION,
            "profile": prof["key_profile"], "profile_hash": prof["profile_hash"],
            "read_mode": "rule_momentum",
        }
    model = keys.model_of(cfg)
    ph, vh = keys.prompt_hash(), keys.visual_hash()
    return {
        "key": keys.read_key(feature_key_str, model, ph, vh, keys.READ_VERSION,
                             profile_hash=prof["profile_hash"]),
        "model": model, "prompt_hash": ph, "visual_hash": vh,
        "read_version": keys.READ_VERSION,
        "profile": prof["key_profile"], "profile_hash": prof["profile_hash"],
        "read_mode": "llm",
    }


def existing_read(symbol: str, ts: int, cfg: Optional[dict] = None) -> Optional[dict]:
    cfg = cfg or load_system_config()
    info = feature_key_at(symbol, ts, cfg)
    if info is None:
        return None
    _, _, _, fkey = info
    rk = read_key_for(fkey, cfg)
    rec = artifacts.load_artifact("read", symbol, ts, rk["key"], cfg)
    # 旧 fallback read（解析失败/空响应被保守回退）不当作有效缓存 → 允许重试重调
    if rec is not None and (rec.get("read") or {}).get("fallback"):
        return None
    return rec


def build_read(symbol: str, ts: int, cfg: Optional[dict] = None, client: Any = None,
               force: bool = False, dry_run: bool = False) -> Optional[dict]:
    cfg = cfg or load_system_config()
    dcfg = load_distill_config()
    symbol = common.resolve(symbol, cfg)
    feat = ensure_feature(symbol, ts, cfg, dcfg)
    if feat is None:
        return None
    fkey = feat["key"]
    rk = read_key_for(fkey, cfg)
    rkey = rk["key"]
    rec = artifacts.load_artifact("read", symbol, ts, rkey, cfg)
    if rec is not None and not force and not (rec.get("read") or {}).get("fallback"):
        return rec
    from src.pipeline import profile as _profile
    prof = _profile.active_profile(cfg)
    is_rule = prof["read_mode"] == "rule_momentum"
    if dry_run:
        return {"dry_run": True, "would_call_llm": (not is_rule), "read_mode": prof["read_mode"],
                "ts": int(ts), "feature_key": fkey, "key": rkey, "model": rk["model"]}
    if is_rule:
        t0 = time.monotonic()
        pack = feature_pack_from_artifact(feat)
        read = rule_market_read(pack, variant="rule_momentum")
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        payload: Dict[str, Any] = {
            "key": rkey, "stage": "read", "symbol": symbol, "ts": int(ts),
            "feature_key": fkey, "feature_ref": f"feature/{keys.ts_name(ts)}_{fkey}.json",
            "read": {"macro": read.macro, "micro": read.micro,
                     "macro_confidence": read.macro_confidence, "reasoning": read.reasoning,
                     "fallback": False},
            "model": "rule_momentum", "prompt_hash": "", "visual_hash": "",
            "read_version": keys.RULE_READ_VERSION, "read_mode": "rule_momentum",
            "profile": rk.get("profile", ""), "profile_hash": rk.get("profile_hash", ""),
            "distill_version": keys.distill_version(),
            "elapsed_ms": elapsed_ms, "created_at": keys.now_iso(),
        }
        artifacts.write_artifact("read", symbol, ts, rkey, payload, cfg)
        return payload
    window = window_at(symbol, ts, cfg)
    if window is None:
        return None
    raw = RawMarketData(
        symbol=symbol, collected_at=keys.now_iso(),
        macro=to_candles(window["macro"]), micro=to_candles(window["micro"]),
        **derived_digest_inputs(window),
    )
    pack = feature_pack_from_artifact(feat)
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="read-") as tmp:
        # 延迟导入：只有真正读盘渲染快照时才拉起 matplotlib 链（server/audit/decision/策略不需要）
        from src.pipeline.chart import load_visual_config, render_snapshots
        bundle = render_snapshots(symbol, raw, cfg, dcfg, vis_cfg=load_visual_config(), out_dir=tmp)
        read = read_market(pack, bundle, cfg, client=client)
    elapsed_ms = int((time.monotonic() - t0) * 1000)
    payload: Dict[str, Any] = {
        "key": rkey, "stage": "read", "symbol": symbol, "ts": int(ts),
        "feature_key": fkey,
        "feature_ref": f"feature/{keys.ts_name(ts)}_{fkey}.json",
        "read": {
            "macro": read.macro, "micro": read.micro,
            "macro_confidence": read.macro_confidence, "reasoning": read.reasoning,
            "fallback": bool(read.fallback), "fallback_reason": read.fallback_reason,
        },
        # LLM 原始可观测性（派生元数据；不进 read_key；旧 reads 无此块 → 兼容）
        "llm": {
            "raw_text": read.raw_text,
            "reasoning_content": read.reasoning_content,
            "usage": read.usage,
            "finish_reason": read.finish_reason,
            "attempts": read.attempts,
            "prompt_text": read.prompt_text,
            "prompt_chars": len(read.prompt_text or ""),
            "temperature": 0.3,
            "response_format": "json_object",
            "params_note": "temperature/response_format 是 read.py 代码常量；当前不进 read_key（改动需 bump READ_VERSION）；trace 仅新 reads 有",
        },
        "model": rk["model"], "prompt_hash": rk["prompt_hash"],
        "visual_hash": rk["visual_hash"], "read_version": rk.get("read_version", keys.READ_VERSION),
        "read_mode": "llm",
        "profile": rk.get("profile", ""), "profile_hash": rk.get("profile_hash", ""),
        "distill_version": keys.distill_version(),     # 输入 feature 的蒸馏版本（数据集新鲜度检查用）
        "elapsed_ms": elapsed_ms, "created_at": keys.now_iso(),
    }
    artifacts.write_artifact("read", symbol, ts, rkey, payload, cfg)
    return payload


def run(symbol: str, ts_list: List[int], cfg: Optional[dict] = None, client: Any = None,
        dry_run: bool = False, force: bool = False, log: bool = True,
        run_id: Optional[str] = None) -> dict:
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    if log:
        log_event("read", "start", symbol=symbol, count=len(ts_list), dry_run=dry_run, run_id=run_id)
    built = reused = skipped = would_call = failed = 0
    for ts in ts_list:
        if not force and existing_read(symbol, ts, cfg) is not None:
            reused += 1
            continue
        if dry_run:
            info = feature_key_at(symbol, ts, cfg)
            if info is None:
                skipped += 1
            else:
                would_call += 1
            continue
        try:
            rec = build_read(symbol, ts, cfg, client=client, force=force)
        except Exception as exc:  # noqa: BLE001 - 单点失败不中断；下次补
            failed += 1
            log_event("read", "error", level="error", symbol=symbol, decision_ts=int(ts), error=str(exc)[:300])
            continue
        if rec is None:
            skipped += 1
        else:
            built += 1
    stats = {"symbol": symbol, "built": built, "reused": reused, "skipped": skipped,
             "would_call": would_call, "failed": failed, "dry_run": dry_run,
             "elapsed_ms": int((time.monotonic() - t0) * 1000)}
    if log:
        log_event("read", "done", run_id=run_id, **stats)
    return stats


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 3: read（LLM 或 rule_momentum；由 profile.read.mode 决定）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--ts", default="now")
    parser.add_argument("--from", dest="ts_from", default=None)
    parser.add_argument("--to", dest="ts_to", default=None)
    parser.add_argument("--all", action="store_true", help="整个网格")
    parser.add_argument("--step", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true", help="只报会新建多少个 read（rule 模式不调 LLM）")
    parser.add_argument("--force", action="store_true")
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
    st = run(symbol, ts_list, cfg, dry_run=args.dry_run, force=args.force)
    print(f"{symbol}: built={st['built']} reused={st['reused']} skipped={st['skipped']} "
          f"would_call={st['would_call']} failed={st['failed']} ({st['elapsed_ms']}ms)")


if __name__ == "__main__":
    main()
