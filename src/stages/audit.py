"""Stage 6 — audit：拿 decision（有 order）在未来 raw 上模拟 → 只有 **resolved** 才落
``audit/<ts>_<key>.json``。

- audit key = ``H("audit", decision_key, exit_policy_hash, audit_params_hash(symbol), AUDIT_VERSION)``（只对已定结果；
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

from src.utils.env_switch import add_switch_args, apply_switch_args
from src.execution.exit_policy import audit_cost_params, audit_params, load_exit_policy, pending_fill_window
from src.pipeline.data import load_system_config
from src.stages import common
from src.stages.simulate import simulate_order
from src.store import artifacts, keys
from src.store.history import ensure_history, load_klines, to_candles
from src.strategies.base import OrderPlan
from src.utils.run_log import log_event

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


def _forward_end_ms(forward, result, cfg: Optional[dict] = None) -> int:
    if not forward:
        return 0
    if result.exit_reason == "no_fill":
        idx = min(len(forward), pending_fill_window(cfg)) - 1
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
    fee_rate, sl_buffer = audit_cost_params(symbol)      # 成本口径：fee 每边来自 execution.yaml + SL buffer
    ap = audit_params(symbol)
    akey = keys.audit_key(dkey, ep_hash, keys.AUDIT_VERSION, symbol=symbol)
    if order is None:
        return {"decision_key": dkey, "key": akey, "status": "hold", "written": False, "audit": None}
    existing = artifacts.load_artifact("audit", symbol, ts, akey, cfg)
    if existing is not None:
        return {"decision_key": dkey, "key": akey, "status": "resolved", "written": False, "audit": existing}

    micro_iv = cfg["data"]["timeframes"]["micro"]["interval"]
    micro_ms = common.micro_ms_of(cfg)
    policy = load_exit_policy(symbol=symbol)
    fill_window = pending_fill_window(cfg)

    def _forward() -> List[dict]:
        return load_klines(symbol, micro_iv, cfg, start_ms=ts + micro_ms)

    def _eval(forward: List[dict]):
        """→ (result | None, status)：resolved（tp/sl/no_fill 且 fill_window 已走完）| open | pending。"""
        if not forward:
            return None, "pending"
        result = simulate_order(order, to_candles(forward), fee_rate, fill_window,
                                exit_policy=policy, sl_slippage_buffer=sl_buffer)
        reason = result.exit_reason
        if reason in ("bad_order", "no_data"):
            return result, "pending"
        if reason == "no_fill":
            return result, ("resolved" if len(forward) >= fill_window else "pending")
        if reason == "open":
            return result, "open"
        return result, "resolved"          # tp / sl

    # 先用本地 forward 定结果（能定就不拉网络）；定不了（open / pending）且 ensure 时才补缺的尾部再试
    forward = _forward()
    result, status = _eval(forward)
    if ensure and status != "resolved":
        ensure_history(symbol, cfg, start_ms=ts + micro_ms, end_ms=None, client=client, log=False)
        forward = _forward()
        result, status = _eval(forward)
    if status != "resolved" or result is None:
        return {"decision_key": dkey, "key": akey, "status": status, "written": False, "audit": None}
    # resolved：tp / sl / no_fill（fill_window 已走完）
    payload: Dict[str, Any] = {
        "key": akey, "stage": "audit", "symbol": symbol, "ts": ts,
        "decision_key": dkey,
        "decision_ref": f"decision/{keys.ts_name(ts)}_{dkey}.json",
        "exit_policy_hash": ep_hash,
        "audit_version": keys.AUDIT_VERSION,
        "cost_model": {"taker_fee_rate": fee_rate, "fee_per_side": True,
                       "sl_slippage_buffer": sl_buffer,
                       "pending_timeout_minutes": ap["pending_timeout_minutes"],
                       "fill_window": ap["fill_window"],
                       "profile": ap["profile"], "profile_hash": ap["profile_hash"],
                       "funding": 0.0, "borrow_interest": "not_modeled"},
        "outcome": asdict(result),
        "forward": {"start_ms": int(forward[0]["open_time"]),
                    "end_ms": _forward_end_ms(forward, result, cfg)},
        "resolved": True,
        "created_at": keys.now_iso(),
    }
    artifacts.write_artifact("audit", symbol, ts, akey, payload, cfg)
    if log:
        log_event("audit", "outcome", symbol=symbol, decision_ts=ts, decision_key=dkey,
                  exit_reason=result.exit_reason, pnl_r=result.pnl_r)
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
                    log: bool = True, run_id: Optional[str] = None,
                    progress: bool = False) -> dict:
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
    total = len(decisions)
    for i, d in enumerate(decisions):
        try:
            res = audit_decision(symbol, d, cfg, client=client, ensure=ensure, log=log)
        except Exception as exc:  # noqa: BLE001 - 单点失败不中断
            counts["failed"] += 1
            log_event("audit", "error", level="error", symbol=symbol,
                      decision_key=d.get("key"), error=str(exc)[:300])
            if progress:
                print(f"[{i + 1}/{total}] {keys.ts_name(int(d.get('ts') or 0))} {d.get('key')} error", flush=True)
            continue
        st = res["status"]
        counts[st] = counts.get(st, 0) + 1
        if res["written"]:
            counts["written"] += 1
        elif st == "resolved":
            counts["reused"] += 1
        if progress:
            reason = ""
            if res.get("audit"):
                reason = " " + str((res["audit"].get("outcome") or {}).get("exit_reason") or "")
            print(f"[{i + 1}/{total}] {keys.ts_name(int(d.get('ts') or 0))} {d.get('key')} {st}{reason}",
                  flush=True)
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
    parser.add_argument("--decision-key", default=None, help="只审计指定 decision key（逗号分隔）")
    add_switch_args(parser)
    args = parser.parse_args(argv)
    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        parser.error(f"timeframe/data-root 无效: {e}")
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    ts_from = common.parse_ts(args.ts, cfg) if args.ts else (common.parse_ts(args.ts_from, cfg) if args.ts_from else None)
    ts_to = common.parse_ts(args.ts, cfg) if args.ts else (common.parse_ts(args.ts_to, cfg) if args.ts_to else None)
    dkeys = [k.strip() for k in (args.decision_key or "").split(",") if k.strip()] or None
    st = audit_selection(symbol, cfg, ts_from=ts_from, ts_to=ts_to, decision_keys=dkeys,
                         all_versions=args.all_versions, ensure=not args.no_fetch, progress=True)
    print(f"{symbol}: " + " ".join(f"{k}={v}" for k, v in st.items() if k != "symbol"))


if __name__ == "__main__":
    main()
