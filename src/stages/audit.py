"""Stage 6 — audit：拿 decision（有 order）在未来 raw 上模拟 → 只有 **resolved** 才落
``audit/<ts>_<key>.json``。

- audit key = ``H("audit", decision_key, exit_policy_hash, AUDIT_VERSION)``（只对已定结果；
  key 里没有 forward_end → 严格 1（有 order 的）decision : 1 audit）
- ``hold``（无 order）→ 不写 audit；``open``（已成交未碰 TP/SL）/ ``pending``（forward 不够）
  → 不写，按需派生（重跑 audit 幂等：已存在 skip，未定下次再算）
- ``ensure_history`` 先补齐 t1 的 forward raw（可自动拉；不够 = pending）
- 无 post-fill timeout：resolved 只含 tp / sl / no_fill（no_fill 需 fill_window 已走完）
"""
from __future__ import annotations

import argparse
import time
from dataclasses import asdict
from typing import Any, Dict, List, Optional

from src.execution.exit_policy import load_exit_policy, pending_fill_window
from src.pipeline.data import load_system_config
from src.stages import common
from src.stages.simulate import simulate_order
from src.store import artifacts, keys
from src.store.history import ensure_history, load_klines, to_candles
from src.strategies.base import OrderPlan
from src.utils.run_log import log_event

TAKER_FEE = 0.0004        # 审计模拟用的往返手续费率（与既有回测口径一致）
RESOLVED = ("tp", "sl", "no_fill")


def _order_of(decision: dict) -> Optional[OrderPlan]:
    chosen = decision.get("chosen") or {}
    o = chosen.get("order") or {}
    if not o:
        return None
    try:
        return OrderPlan(direction=o["direction"], kind=o["kind"],
                         entry=float(o["entry"]), tp=float(o["tp"]), sl=float(o["sl"]))
    except Exception:
        return None


def _forward_end_ms(forward, result) -> int:
    if not forward:
        return 0
    if result.exit_reason == "no_fill":
        idx = min(len(forward), pending_fill_window()) - 1
    else:
        idx = (result.bars_to_fill or 0) + (result.bars_held or 1) - 1
    idx = max(0, min(idx, len(forward) - 1))
    return int(forward[idx]["open_time"])


def audit_decision(symbol: str, decision: dict, cfg: Optional[dict] = None,
                   client: Any = None, ensure: bool = True, log: bool = True) -> dict:
    """审计一个 decision。返回 ``{decision_key, key, status, written, audit}``。

    status：``hold``（无 order）| ``resolved``（已写/已存在）| ``open``（成交未出场）| ``pending``（数据不够）
    """
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    dkey = decision.get("key")
    ts = int(decision.get("ts") or 0)
    order = _order_of(decision)
    ep_hash = keys.exit_policy_hash(symbol)
    akey = keys.audit_key(dkey, ep_hash, keys.AUDIT_VERSION)
    if order is None:
        return {"decision_key": dkey, "key": akey, "status": "hold", "written": False, "audit": None}
    existing = artifacts.load_artifact("audit", symbol, ts, akey, cfg)
    if existing is not None:
        return {"decision_key": dkey, "key": akey, "status": "resolved", "written": False, "audit": existing}

    micro_iv = cfg["data"]["timeframes"]["micro"]["interval"]
    micro_ms = common.micro_ms_of(cfg)
    if ensure:
        # 补齐 t1 的 forward raw（只拉缺的尾部；不够 = pending）
        ensure_history(symbol, cfg, start_ms=ts + micro_ms, end_ms=None, client=client, log=False)
    forward = load_klines(symbol, micro_iv, cfg, start_ms=ts + micro_ms)
    if not forward:
        return {"decision_key": dkey, "key": akey, "status": "pending", "written": False, "audit": None}
    fwd_candles = to_candles(forward)
    policy = load_exit_policy(symbol=symbol)
    fill_window = pending_fill_window(cfg)
    result = simulate_order(order, fwd_candles, TAKER_FEE, fill_window, exit_policy=policy)
    reason = result.exit_reason
    if reason == "bad_order":
        return {"decision_key": dkey, "key": akey, "status": "pending", "written": False, "audit": None}
    if reason == "no_data":
        return {"decision_key": dkey, "key": akey, "status": "pending", "written": False, "audit": None}
    if reason == "no_fill" and len(forward) < fill_window:
        return {"decision_key": dkey, "key": akey, "status": "pending", "written": False, "audit": None}
    if reason == "open":
        return {"decision_key": dkey, "key": akey, "status": "open", "written": False, "audit": None}
    # resolved：tp / sl / no_fill（fill_window 已走完）
    payload: Dict[str, Any] = {
        "key": akey, "stage": "audit", "symbol": symbol, "ts": ts,
        "decision_key": dkey,
        "decision_ref": f"decision/{keys.ts_name(ts)}_{dkey}.json",
        "exit_policy_hash": ep_hash,
        "audit_version": keys.AUDIT_VERSION,
        "outcome": asdict(result),
        "forward": {"start_ms": int(forward[0]["open_time"]),
                    "end_ms": _forward_end_ms(forward, result)},
        "resolved": True,
        "created_at": keys.now_iso(),
    }
    artifacts.write_artifact("audit", symbol, ts, akey, payload, cfg)
    if log:
        log_event("audit", "outcome", symbol=symbol, ts=ts, decision_key=dkey,
                  exit_reason=reason, pnl_r=result.pnl_r)
    return {"decision_key": dkey, "key": akey, "status": "resolved", "written": True, "audit": payload}


def latest_decisions(decisions: List[dict]) -> List[dict]:
    """按 ts 分组，取 created_at 最新的一个 decision。"""
    by_ts: Dict[int, dict] = {}
    for d in decisions:
        ts = int(d.get("ts") or 0)
        cur = by_ts.get(ts)
        if cur is None or str(d.get("created_at") or "") > str(cur.get("created_at") or ""):
            by_ts[ts] = d
    return [by_ts[k] for k in sorted(by_ts)]


def audit_selection(symbol: str, cfg: Optional[dict] = None, ts_from: Optional[int] = None,
                    ts_to: Optional[int] = None, decision_keys: Optional[List[str]] = None,
                    all_versions: bool = False, ensure: bool = True, client: Any = None,
                    log: bool = True, run_id: Optional[str] = None) -> dict:
    """对一组 decision 做审计（默认：每个 ts 的最新 decision）。"""
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    decisions = artifacts.list_artifacts("decision", symbol, cfg)
    if decision_keys:
        want = set(decision_keys)
        decisions = [d for d in decisions if d.get("key") in want]
    if ts_from is not None:
        decisions = [d for d in decisions if int(d.get("ts") or 0) >= ts_from]
    if ts_to is not None:
        decisions = [d for d in decisions if int(d.get("ts") or 0) <= ts_to]
    if not all_versions:
        decisions = latest_decisions(decisions)
    if log:
        log_event("audit", "start", symbol=symbol, count=len(decisions), run_id=run_id)
    counts = {"hold": 0, "resolved": 0, "open": 0, "pending": 0, "written": 0, "reused": 0, "failed": 0}
    for d in decisions:
        try:
            res = audit_decision(symbol, d, cfg, client=client, ensure=ensure, log=log)
        except Exception as exc:  # noqa: BLE001 - 单点失败不中断
            counts["failed"] += 1
            log_event("audit", "error", level="error", symbol=symbol,
                      decision_key=d.get("key"), error=str(exc)[:300])
            continue
        st = res["status"]
        counts[st] = counts.get(st, 0) + 1
        if res["written"]:
            counts["written"] += 1
        elif st == "resolved":
            counts["reused"] += 1
    counts["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
    counts["symbol"] = symbol
    if log:
        log_event("audit", "done", run_id=run_id, **counts)
    return counts


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 6: audit（decision → outcome；只 resolved）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--ts", default=None, help="单个 ts（ms / ISO）")
    parser.add_argument("--from", dest="ts_from", default=None)
    parser.add_argument("--to", dest="ts_to", default=None)
    parser.add_argument("--all", action="store_true", help="全部 decision")
    parser.add_argument("--all-versions", action="store_true", help="同一 ts 的多个版本都审计")
    parser.add_argument("--no-fetch", action="store_true", help="不向市场补 forward raw")
    args = parser.parse_args(argv)
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    ts_from = common.parse_ts(args.ts, cfg) if args.ts else (common.parse_ts(args.ts_from, cfg) if args.ts_from else None)
    ts_to = common.parse_ts(args.ts, cfg) if args.ts else (common.parse_ts(args.ts_to, cfg) if args.ts_to else None)
    st = audit_selection(symbol, cfg, ts_from=ts_from, ts_to=ts_to,
                         all_versions=args.all_versions, ensure=not args.no_fetch)
    print(f"{symbol}: " + " ".join(f"{k}={v}" for k, v in st.items() if k != "symbol"))


if __name__ == "__main__":
    main()
