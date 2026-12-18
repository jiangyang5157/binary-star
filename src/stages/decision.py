"""Stage 4 — decision：read + 策略组 → actions / chosen / order → ``decision/<ts>_<key>.json``。

- decision key = ``H("decision", read_key, strategy_versions, DECISION_VERSION)``
- 改策略 → 新 strategy_versions → 新 key → 新 decision（**零 LLM**：复用已有 read）
- decision 不写 source：同一 (read, 策略版本) 就是同一个 decision（live / backtest 统一）
"""
from __future__ import annotations

import argparse
import time
from typing import Any, Dict, List, Optional

from src.utils.env_switch import add_switch_args, apply_switch_args
from src.pipeline.arbitrate import arbitrate
from src.pipeline.data import RawMarketData, load_system_config
from src.stages import common
from src.stages.feature import feature_pack_from_artifact
from src.stages.read import build_read, market_read_from_artifact
from src.store import artifacts, keys
from src.store.history import derived_digest_inputs, to_candles, window_at
from src.strategies.base import MarketContext, load_strategies, order_dict
from src.utils.run_log import log_event


def _action_dict(a) -> dict:
    return {
        "strategy_id": a.strategy_id,
        "strategy_version": a.strategy_version,
        "hold": bool(a.is_hold),
        "direction": a.direction,
        "order": order_dict(a.order) if a.order is not None else None,
        "reference_price": a.reference_price,
        "reason": (a.meta or {}).get("reason", ""),
    }


def _chosen_dict(a) -> Optional[dict]:
    if a is None or a.order is None:
        return None
    return {
        "strategy_id": a.strategy_id,
        "strategy_version": a.strategy_version,
        "direction": a.direction,
        "reference_price": a.reference_price,
        "order": order_dict(a.order),
    }


def decision_key_for(symbol: str, ts: int, names: List[str], cfg: Optional[dict] = None) -> Optional[str]:
    """按当前 read（feature+model/prompt/visual/read_version）与当前策略版本算 decision key。"""
    from src.stages.feature import feature_key_at
    from src.stages.read import read_key_for

    cfg = cfg or load_system_config()
    info = feature_key_at(symbol, ts, cfg)
    if info is None:
        return None
    _, _, _, fkey = info
    rkey = read_key_for(fkey, cfg)["key"]
    return keys.decision_key(rkey, keys.strategy_versions(names, symbol))


def existing_decision(symbol: str, ts: int, names: Optional[List[str]] = None,
                      cfg: Optional[dict] = None) -> Optional[dict]:
    cfg = cfg or load_system_config()
    names = names or common.default_strategies(symbol)
    dkey = decision_key_for(symbol, ts, names, cfg)
    if dkey is None:
        return None
    return artifacts.load_artifact("decision", symbol, ts, dkey, cfg)


def build_decision(symbol: str, ts: int, strategies: Optional[List[str]] = None,
                   cfg: Optional[dict] = None, client: Any = None, single: bool = False) -> Optional[dict]:
    """确保 read 存在 → 策略评估 → 仲裁 → decision 产物（已存在直接复用）。"""
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    names = common.parse_strategies(strategies or common.default_strategies(symbol))
    if single and len(names) != 1:
        raise ValueError(f"单策略 decision 要求恰好 1 个策略，收到 {names}")
    dkey = decision_key_for(symbol, ts, names, cfg)
    if dkey is None:
        return None
    rec = artifacts.load_artifact("decision", symbol, ts, dkey, cfg)
    if rec is not None:
        return rec
    read_art = build_read(symbol, ts, cfg, client=client)
    if read_art is None:
        return None
    fkey = read_art["feature_key"]
    rkey = read_art["key"]
    dkey = keys.decision_key(rkey, keys.strategy_versions(names, symbol))
    rec = artifacts.load_artifact("decision", symbol, ts, dkey, cfg)
    if rec is not None:
        return rec
    feat = artifacts.load_artifact("feature", symbol, ts, fkey, cfg)
    window = window_at(symbol, ts, cfg)
    if feat is None or window is None:
        return None
    raw = RawMarketData(
        symbol=symbol, collected_at=keys.now_iso(),
        macro=to_candles(window["macro"]), micro=to_candles(window["micro"]),
        **derived_digest_inputs(window),
    )
    pack = feature_pack_from_artifact(feat)
    read = market_read_from_artifact(read_art)
    ctx = MarketContext(symbol=symbol, raw=raw, features=pack, read=read)
    actions = []
    for strategy in load_strategies(names, symbol):
        action = strategy.evaluate(ctx)
        action.strategy_version = getattr(strategy, "version", "")
        actions.append(action)
    # 单策略：action 直接作为 chosen（不经过跨策略仲裁）；旧多策略 build_decision 仍走 legacy arbitrate
    if single and len(actions) == 1:
        chosen = actions[0] if actions[0].order is not None else None
    else:
        chosen = arbitrate(actions)
    payload: Dict[str, Any] = {
        "key": dkey, "stage": "decision", "symbol": symbol, "ts": int(ts),
        "read_key": rkey, "feature_key": fkey,
        "read_ref": f"read/{keys.ts_name(ts)}_{rkey}.json",
        "feature_ref": f"feature/{keys.ts_name(ts)}_{fkey}.json",
        "strategies": keys.strategy_versions(names, symbol),
        "decision_version": keys.DECISION_VERSION,
        "actions": [_action_dict(a) for a in actions],
        "chosen": _chosen_dict(chosen),
        **({"strategy": names[0], "mode": "single"} if single else {}),
        "created_at": keys.now_iso(),
    }
    artifacts.write_artifact("decision", symbol, ts, dkey, payload, cfg)
    return payload


def run(symbol: str, ts_list: List[int], strategies: Optional[List[str]] = None,
        cfg: Optional[dict] = None, client: Any = None, log: bool = True,
        run_id: Optional[str] = None, strategy: Optional[str] = None) -> dict:
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    single = bool(strategy)
    names = [common.resolve_strategy(symbol, strategy)] if strategy else common.parse_strategies(strategies or common.default_strategies(symbol))
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    if log:
        log_event("decision", "start", symbol=symbol, strategies=names, count=len(ts_list), run_id=run_id)
    built = reused = skipped = failed = 0
    for ts in ts_list:
        if existing_decision(symbol, ts, names, cfg) is not None:
            reused += 1
            continue
        try:
            rec = build_decision(symbol, ts, names, cfg, client=client, single=single)
        except Exception as exc:  # noqa: BLE001 - 单点失败不中断
            failed += 1
            log_event("decision", "error", level="error", symbol=symbol, decision_ts=int(ts), error=str(exc)[:300])
            continue
        if rec is None:
            skipped += 1
        else:
            built += 1
    stats = {"symbol": symbol, "built": built, "reused": reused, "skipped": skipped,
             "failed": failed, "elapsed_ms": int((time.monotonic() - t0) * 1000)}
    if log:
        log_event("decision", "done", run_id=run_id, **stats)
    return stats


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 4: decision（read + 策略 → decision）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--strategy", default=None, help="P2 单策略（省略时按 enabled 唯一策略解析；多个 enabled 必须显式）")
    parser.add_argument("--ts", default="now")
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
    name = common.resolve_strategy(symbol, args.strategy)
    names = [name]
    if args.all or args.ts_from or args.ts_to:
        lo = common.parse_ts(args.ts_from, cfg) if args.ts_from else None
        hi = common.parse_ts(args.ts_to, cfg) if args.ts_to else None
        ts_list = common.grid_ts(symbol, cfg, args.step, lo, hi)
    else:
        ts_list = [common.parse_ts(args.ts, cfg)]
    st = run(symbol, ts_list, names, cfg, strategy=name)
    print(f"{symbol}: built={st['built']} reused={st['reused']} skipped={st['skipped']} "
          f"failed={st['failed']} ({st['elapsed_ms']}ms)")


if __name__ == "__main__":
    main()
