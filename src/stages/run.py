"""one-off driver：``run_one(symbol, ts)`` = ensure_history → feature → read → decision（1–4 链）。

所有"跑一次"（live one-off / live loop / 手动 Run / backtest 网格）都走同一套 stage 函数；
bulk 就是对这些 ts 的循环（``--all`` / ``--from --to``）。
"""
from __future__ import annotations

import argparse
import re
import time
from typing import Any, Dict, List, Optional

from src.utils.env_switch import add_switch_args, apply_switch_args
from src.pipeline.data import load_system_config
from src.stages import audit as audit_stage
from src.stages import common, decision, feature, read
from src.store import artifacts, keys
from src.store.history import ensure_history, load_klines, window_bars
from src.utils.run_log import log_event


def ensure_window_history(symbol: str, ts: int, cfg: dict, client: Any = None,
                          log: bool = False) -> dict:
    """确保 [ts - 窗口跨度, ts] 的 raw 在 history 里（只拉缺的）。"""
    w_micro, w_macro = window_bars(cfg)
    span = max(w_micro * common.micro_ms_of(cfg), w_macro * common.macro_ms_of(cfg))
    micro_ms = common.micro_ms_of(cfg)
    # end_ms = ts + micro_ms → 最后一根"已收盘"的 bar 正好是 ts
    return ensure_history(symbol, cfg, start_ms=ts - span, end_ms=ts + micro_ms,
                          client=client, log=log)


def run_one(symbol: str, ts: int, strategies: Optional[List[str]] = None,
            cfg: Optional[dict] = None, client: Any = None, ensure: bool = True,
            do_audit: bool = False, single: bool = False) -> Dict[str, Any]:
    """跑一次 one-off（1→4；可选 6）。返回该 ts 的产物摘要。"""
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    names = common.parse_strategies(strategies or common.default_strategies(symbol))
    if single and len(names) != 1:
        raise ValueError(f"单策略 run 要求恰好 1 个策略，收到 {names}")
    ts = int(ts)
    if ensure:
        ensure_window_history(symbol, ts, cfg, client=client)
    had_feature = feature.existing_feature(symbol, ts, cfg) is not None
    had_read = read.existing_read(symbol, ts, cfg) is not None
    had_decision = decision.existing_decision(symbol, ts, names, cfg) is not None
    feat = feature.build_feature(symbol, ts, cfg)
    if feat is None:
        return {"symbol": symbol, "ts": ts, "error": "feature window incomplete",
                "feature_key": None, "read_key": None, "decision_key": None,
                "chosen": None, "actions": [],
                "reused": {"feature": False, "read": False, "decision": False},
                "llm_called": False, "would_call_llm": 0}
    from src.pipeline import profile as _profile
    _rule_mode = _profile.active_profile(cfg)["read_mode"] != "llm"
    rd = read.build_read(symbol, ts, cfg, client=client)
    dec = decision.build_decision(symbol, ts, names, cfg, client=client, single=single)
    out: Dict[str, Any] = {
        "symbol": symbol, "ts": ts,
        "feature_key": feat.get("key"),
        "read_key": (rd or {}).get("key"),
        "read": (rd or {}).get("read"),
        "decision_key": (dec or {}).get("key"),
        "decision": dec,
        "chosen": (dec or {}).get("chosen"),
        "actions": (dec or {}).get("actions") or [],
        # 复用/新建：本次是否用了已有产物；llm_called = 本次真的调了 LLM
        "reused": {"feature": had_feature, "read": had_read, "decision": had_decision},
        "llm_called": bool(rd is not None and not had_read and not _rule_mode),
        "would_call_llm": 0 if (had_read or _rule_mode) else 1,
    }
    if do_audit and dec is not None:
        out["audit"] = audit_stage.audit_decision(symbol, dec, cfg, client=client)
    return out


def run_plan(symbol: str, ts: Optional[int] = None, strategies: Optional[List[str]] = None,
             cfg: Optional[dict] = None) -> Dict[str, Any]:
    """预检（**本地、不拉网络**）：这次 one-off 会复用/新建什么、会调几次 LLM。

    窗口不足（需补 history）时返回 ``window_ok=False, needs_history=True``（不猜 key）。
    """
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    names = common.parse_strategies(strategies or common.default_strategies(symbol))
    ts = int(ts if ts is not None else common.last_closed_ts(cfg))
    from src.pipeline import profile as _profile
    _rule_mode = _profile.active_profile(cfg)["read_mode"] != "llm"
    out: Dict[str, Any] = {
        "symbol": symbol, "ts": ts, "ts_iso": keys.iso_of(ts), "strategies": names,
        "window_ok": False, "needs_history": False, "would_call_llm": None,
        "feature": None, "read": None, "decision": None,
    }
    info = feature.feature_key_at(symbol, ts, cfg)
    if info is None:
        out["needs_history"] = True
        out["note"] = "本地窗口数据不足：运行时会先补 history（需网络），随后新建 feature → read（约 1 次 LLM）"
        return out
    # 本地 history 是否覆盖到 ts：没覆盖 → run 会先补 history，窗口/键可能变（预检不猜）
    micro_iv = (cfg.get("data") or {}).get("timeframes", {}).get("micro", {}).get("interval", "15m")
    bars = load_klines(symbol, micro_iv, cfg, end_ms=ts)
    if not bars or int(bars[-1]["open_time"]) != int(ts):
        out["needs_history"] = True
        out["note"] = "本地 history 没覆盖到该 ts：运行时会先补 history（需网络），届时按真实窗口重建 feature/read"
        return out
    _, _, _, fkey = info
    rk = read.read_key_for(fkey, cfg)
    rkey = rk["key"]
    dkey = keys.decision_key(rkey, keys.strategy_versions(names, symbol))
    r_exists = artifacts.has_artifact("read", symbol, ts, rkey, cfg)
    out.update({
        "window_ok": True,
        "feature": {"key": fkey, "exists": artifacts.has_artifact("feature", symbol, ts, fkey, cfg)},
        "read": {"key": rkey, "exists": r_exists, "model": rk["model"]},
        "decision": {"key": dkey, "exists": artifacts.has_artifact("decision", symbol, ts, dkey, cfg)},
        "would_call_llm": 0 if (r_exists or _rule_mode) else 1,
    })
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


# 凭据 / 认证类错误：整批跑下去没有意义（每条都会同样失败）→ 立即中止
_FATAL_RE = re.compile(
    r"(DEEPSEEK_API_KEY|API[_ ]?KEY not found|invalid api key|"
    r"unauthorized|authentication|\b401\b|\b403\b)", re.I)


def _fatal_error(exc: BaseException) -> bool:
    return bool(_FATAL_RE.search(str(exc or "")))


def run_many(symbol: str, ts_list: List[int], strategies: Optional[List[str]] = None,
             cfg: Optional[dict] = None, client: Any = None, do_audit: bool = False,
             log: bool = True, run_id: Optional[str] = None,
             progress: bool = False, single: bool = False) -> dict:
    """批量跑 1→4（可选 6）。幂等：已全链存在的 ts 直接复用。

    - ``progress=True``：每 ts 打一行 ``[i/N] <ts_name> reused|built [llm]|...``（给 Run 页进度）。
    - 凭据/认证类错误 → fast-fail：记一条 fatal error 日志、停止剩余 ts（不刷 N 条噪音）。
    """
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    names = common.parse_strategies(strategies or common.default_strategies(symbol))
    if single and len(names) != 1:
        raise ValueError(f"单策略 run 要求恰好 1 个策略，收到 {names}")
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    if log:
        log_event("decision", "start", symbol=symbol, count=len(ts_list),
                  strategies=names, run_id=run_id)
    built = reused = skipped = failed = 0
    fatal: Optional[str] = None
    total = len(ts_list)
    for i, ts in enumerate(ts_list):
        tsn = keys.ts_name(ts)
        try:
            if feature.existing_feature(symbol, ts, cfg) is not None and \
                    read.existing_read(symbol, ts, cfg) is not None and \
                    decision.existing_decision(symbol, ts, names, cfg) is not None:
                reused += 1
                if do_audit:
                    dec = decision.existing_decision(symbol, ts, names, cfg)
                    audit_stage.audit_decision(symbol, dec, cfg, client=client)
                if progress:
                    print(f"[{i + 1}/{total}] {tsn} reused", flush=True)
                continue
            res = run_one(symbol, ts, names, cfg, client=client, do_audit=do_audit, single=single)
        except Exception as exc:  # noqa: BLE001 - 单点失败不中断
            failed += 1
            log_event("decision", "error", level="error", symbol=symbol,
                      decision_ts=int(ts), error=str(exc)[:300])
            if _fatal_error(exc):
                fatal = str(exc)[:300]
                if progress:
                    print(f"[{i + 1}/{total}] {tsn} FATAL: {str(exc)[:160]}", flush=True)
                break
            if progress:
                print(f"[{i + 1}/{total}] {tsn} error: {str(exc)[:120]}", flush=True)
            continue
        if res.get("decision_key") is None:
            skipped += 1
            if progress:
                print(f"[{i + 1}/{total}] {tsn} skipped", flush=True)
        else:
            built += 1
            if progress:
                print(f"[{i + 1}/{total}] {tsn} built" +
                      (" llm" if res.get("llm_called") else " cached"), flush=True)
    stats = {"symbol": symbol, "built": built, "reused": reused, "skipped": skipped,
             "failed": failed, "elapsed_ms": int((time.monotonic() - t0) * 1000)}
    if fatal:
        stats["fatal"] = fatal
    if log:
        log_event("decision", "done", run_id=run_id, **stats)
    return stats


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="one-off run：1→4（+可选 audit）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--strategy", default=None, help="P2 单策略：本次 run 的唯一策略；省略时按 enabled 唯一策略解析（多个 enabled → 必须显式）")
    parser.add_argument("--ts", default="now", help="ts（ms / ISO / now）")
    parser.add_argument("--from", dest="ts_from", default=None)
    parser.add_argument("--to", dest="ts_to", default=None)
    parser.add_argument("--all", action="store_true", help="整个网格（bulk）")
    parser.add_argument("--step", type=int, default=None)
    parser.add_argument("--audit", action="store_true", help="同时审计（6）")
    parser.add_argument("--progress", action="store_true", help="批量时每 ts 打一行进度（i/N）")
    parser.add_argument("--no-fetch", action="store_true", help="不向市场补 history")
    add_switch_args(parser)
    args = parser.parse_args(argv)
    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        parser.error(f"timeframe/data-root 无效: {e}")
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    names = [common.resolve_strategy(symbol, args.strategy)]
    single = True
    if args.all or args.ts_from or args.ts_to:
        lo = common.parse_ts(args.ts_from, cfg) if args.ts_from else None
        hi = common.parse_ts(args.ts_to, cfg) if args.ts_to else None
        ts_list = common.grid_ts(symbol, cfg, args.step, lo, hi)
        st = run_many(symbol, ts_list, names, cfg, do_audit=args.audit, log=not args.no_fetch,
                      progress=args.progress, single=single)
        print(f"{symbol}: built={st['built']} reused={st['reused']} skipped={st['skipped']} "
              f"failed={st['failed']} ({st['elapsed_ms']}ms)")
        if st.get("fatal"):
            print(f"FATAL: {st['fatal']}")
            raise SystemExit(2)
    else:
        ts = common.parse_ts(args.ts, cfg)
        res = run_one(symbol, ts, names, cfg, ensure=not args.no_fetch, do_audit=args.audit, single=single)
        print(f"{symbol} @ {keys.ts_name(ts)}: feature={res.get('feature_key')} "
              f"read={res.get('read_key')} decision={res.get('decision_key')} "
              f"chosen={'yes' if res.get('chosen') else 'hold'}")
        if res.get("chosen"):
            print("  chosen:", res["chosen"])


if __name__ == "__main__":
    main()
