"""one-off driver：``run_one(symbol, ts)`` = ensure_history → feature → read → decision（1–4 链）。

所有"跑一次"（live one-off / live loop / 手动 Run / backtest 网格）都走同一套 stage 函数；
bulk 就是对这些 ts 的循环（``--all`` / ``--from --to``）。
"""
from __future__ import annotations

import argparse
import time
from typing import Any, Dict, List, Optional

from src.pipeline.data import load_system_config
from src.stages import audit as audit_stage
from src.stages import common, decision, feature, read
from src.store import keys
from src.store.history import ensure_history, window_bars
from src.utils.run_log import log_event


def ensure_window_history(symbol: str, ts: int, cfg: dict, client: Any = None,
                          log: bool = False) -> dict:
    """确保 [ts - 窗口跨度, ts] 的 raw 在 history 里（只拉缺的）。"""
    w_micro, w_macro = window_bars()
    span = max(w_micro * common.micro_ms_of(cfg), w_macro * common.macro_ms_of(cfg))
    micro_ms = common.micro_ms_of(cfg)
    # end_ms = ts + micro_ms → 最后一根"已收盘"的 bar 正好是 ts
    return ensure_history(symbol, cfg, start_ms=ts - span, end_ms=ts + micro_ms,
                          client=client, log=log)


def run_one(symbol: str, ts: int, strategies: Optional[List[str]] = None,
            cfg: Optional[dict] = None, client: Any = None, ensure: bool = True,
            do_audit: bool = False) -> Dict[str, Any]:
    """跑一次 one-off（1→4；可选 6）。返回该 ts 的产物摘要。"""
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    names = common.parse_strategies(strategies or common.default_strategies())
    ts = int(ts)
    if ensure:
        ensure_window_history(symbol, ts, cfg, client=client)
    feat = feature.build_feature(symbol, ts, cfg)
    if feat is None:
        return {"symbol": symbol, "ts": ts, "error": "feature window incomplete",
                "feature_key": None, "read_key": None, "decision_key": None,
                "chosen": None, "actions": []}
    rd = read.build_read(symbol, ts, cfg, client=client)
    dec = decision.build_decision(symbol, ts, names, cfg, client=client)
    out: Dict[str, Any] = {
        "symbol": symbol, "ts": ts,
        "feature_key": feat.get("key"),
        "read_key": (rd or {}).get("key"),
        "read": (rd or {}).get("read"),
        "decision_key": (dec or {}).get("key"),
        "decision": dec,
        "chosen": (dec or {}).get("chosen"),
        "actions": (dec or {}).get("actions") or [],
    }
    if do_audit and dec is not None:
        out["audit"] = audit_stage.audit_decision(symbol, dec, cfg, client=client)
    return out


def decide_action(symbol: str, strategies: Optional[List[str]] = None,
                  cfg: Optional[dict] = None, client: Any = None,
                  ensure: bool = True):
    """live / loop 用：对"最后一根已收盘 micro bar"跑一次 one-off → Action（chosen 或带原因的 hold）。"""
    from src.strategies.base import Action, OrderPlan

    cfg = cfg or load_system_config()
    ts = common.last_closed_ts(cfg)
    res = run_one(symbol, ts, strategies, cfg, client=client, ensure=ensure)
    chosen = res.get("chosen")
    if chosen:
        o = chosen.get("order") or {}
        plan = OrderPlan(direction=o["direction"], kind=o["kind"],
                         entry=float(o["entry"]), tp=float(o["tp"]), sl=float(o["sl"]))
        action = Action(
            strategy_id=chosen["strategy_id"], direction=chosen["direction"],
            order=plan, reference_price=chosen.get("reference_price"),
            strategy_version=chosen.get("strategy_version", ""),
            meta={"decision_key": res.get("decision_key"), "decision_ts": res.get("ts")},
        )
        return action, res
    reasons = [f"{a['strategy_id']}: {a.get('reason')}"
               for a in (res.get("actions") or []) if a.get("reason")]
    return Action.hold("arbitrate", " · ".join(reasons) or "no setup"), res


def run_many(symbol: str, ts_list: List[int], strategies: Optional[List[str]] = None,
             cfg: Optional[dict] = None, client: Any = None, do_audit: bool = False,
             log: bool = True, run_id: Optional[str] = None) -> dict:
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    names = common.parse_strategies(strategies or common.default_strategies())
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    if log:
        log_event("decision", "start", symbol=symbol, count=len(ts_list),
                  strategies=names, run_id=run_id)
    built = reused = skipped = failed = 0
    for ts in ts_list:
        try:
            if feature.existing_feature(symbol, ts, cfg) is not None and \
                    read.existing_read(symbol, ts, cfg) is not None and \
                    decision.existing_decision(symbol, ts, names, cfg) is not None:
                reused += 1
                if do_audit:
                    dec = decision.existing_decision(symbol, ts, names, cfg)
                    audit_stage.audit_decision(symbol, dec, cfg, client=client)
                continue
            res = run_one(symbol, ts, names, cfg, client=client, do_audit=do_audit)
        except Exception as exc:  # noqa: BLE001 - 单点失败不中断
            failed += 1
            log_event("decision", "error", level="error", symbol=symbol, ts=int(ts), error=str(exc)[:300])
            continue
        if res.get("decision_key") is None:
            skipped += 1
        else:
            built += 1
    stats = {"symbol": symbol, "built": built, "reused": reused, "skipped": skipped,
             "failed": failed, "elapsed_ms": int((time.monotonic() - t0) * 1000)}
    if log:
        log_event("decision", "done", run_id=run_id, **stats)
    return stats


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="one-off run：1→4（+可选 audit）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--strategies", default=None, help="逗号分隔（默认 config 中 enabled 的）")
    parser.add_argument("--ts", default="now", help="ts（ms / ISO / now）")
    parser.add_argument("--from", dest="ts_from", default=None)
    parser.add_argument("--to", dest="ts_to", default=None)
    parser.add_argument("--all", action="store_true", help="整个网格（bulk）")
    parser.add_argument("--step", type=int, default=None)
    parser.add_argument("--audit", action="store_true", help="同时审计（6）")
    parser.add_argument("--no-fetch", action="store_true", help="不向市场补 history")
    args = parser.parse_args(argv)
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    names = common.parse_strategies(args.strategies or common.default_strategies())
    if args.all or args.ts_from or args.ts_to:
        lo = common.parse_ts(args.ts_from, cfg) if args.ts_from else None
        hi = common.parse_ts(args.ts_to, cfg) if args.ts_to else None
        ts_list = common.grid_ts(symbol, cfg, args.step, lo, hi)
        st = run_many(symbol, ts_list, names, cfg, do_audit=args.audit, log=not args.no_fetch)
        print(f"{symbol}: built={st['built']} reused={st['reused']} skipped={st['skipped']} "
              f"failed={st['failed']} ({st['elapsed_ms']}ms)")
    else:
        ts = common.parse_ts(args.ts, cfg)
        res = run_one(symbol, ts, names, cfg, ensure=not args.no_fetch, do_audit=args.audit)
        print(f"{symbol} @ {keys.ts_name(ts)}: feature={res.get('feature_key')} "
              f"read={res.get('read_key')} decision={res.get('decision_key')} "
              f"chosen={'yes' if res.get('chosen') else 'hold'}")
        if res.get("chosen"):
            print("  chosen:", res["chosen"])


if __name__ == "__main__":
    main()
