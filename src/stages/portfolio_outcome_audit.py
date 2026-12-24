"""Stage 4b — portfolio_outcome_audit（strategy decision post-trade outcome audit；独立于旧 Stage 6 audit）。

- 输入：`portfolio_decision`（selected；multi）或 single `strategy_decision`（enter）+ 未来 raw bars；
- 输出：resolved `portfolio_outcome_audit/<ts>_<key>.json`（tp/sl outcome；basis=selected_decision, counterfactual=true）；
- 只写 resolved（tp/sl）；hold/pending/open/bad_order 不入最终 audit；同一 source key 幂等；
- **不读取 order management busy/owner/实际成交**；不重算策略；不调 LLM。
"""
from __future__ import annotations

import argparse
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional

from src.pipeline.data import load_system_config
from src.pipeline.strategy_decision.config import cost_model, load_decision_portfolio
from src.pipeline import profile as _profile
from src.pipeline.strategy_decision.outcome_audit import (BASIS, build_outcome_audit_payload,
                                                           selected_from_payload, simulate_selected)
from src.stages import common
from src.store import artifacts, keys
from src.store.history import load_klines
from src.utils.env_switch import add_switch_args, apply_switch_args
from src.utils.run_log import log_event

STAGE = "portfolio_outcome_audit"
SOURCE_STAGES = {"portfolio": "portfolio_decision", "single": "strategy_decision"}


def _latest_by_ts(items: List[dict]) -> List[dict]:
    by: Dict[int, dict] = {}
    for d in items:
        ts = int(d.get("ts") or 0)
        cur = by.get(ts)
        if cur is None or str(d.get("created_at") or "") > str(cur.get("created_at") or ""):
            by[ts] = d
    return [by[k] for k in sorted(by)]


def _choose_source(symbol: str, cfg: dict, source: str) -> str:
    if source in SOURCE_STAGES:
        return source
    if source != "auto":
        raise ValueError(f"source must be auto|portfolio|single: {source!r}")
    p_items = artifacts.list_artifacts("portfolio_decision", symbol, cfg)
    s_items = artifacts.list_artifacts("strategy_decision", symbol, cfg)
    if p_items and s_items:
        p_max = max(int(x.get("ts") or 0) for x in p_items)
        s_max = max(int(x.get("ts") or 0) for x in s_items)
        if s_max > p_max:
            return "single"
        return "portfolio"
    if p_items:
        return "portfolio"
    return "single"


def audit_symbol(symbol: str, cfg: Optional[dict] = None, *, source: str = "auto",
                 ts_from: Optional[int] = None, ts_to: Optional[int] = None,
                 all_versions: bool = False, write: bool = True, log: bool = True) -> dict:
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()
    src = _choose_source(symbol, cfg, source)
    src_stage = SOURCE_STAGES[src]
    items = artifacts.list_artifacts(src_stage, symbol, cfg)
    if ts_from is not None:
        items = [d for d in items if int(d.get("ts") or 0) >= int(ts_from)]
    if ts_to is not None:
        items = [d for d in items if int(d.get("ts") or 0) <= int(ts_to)]
    if not all_versions:
        items = _latest_by_ts(items)
    items.sort(key=lambda d: int(d.get("ts") or 0))
    cost = cost_model(symbol); aph_base = keys.audit_params_hash(symbol)
    # timeout: release override > profile audit.timeout_macro_bars (macro-relative; not fixed seconds)
    try:
        _port = load_decision_portfolio(symbol)
        _rel_cfg = {str(x.get("release")): x for x in _port["strategies"]}
    except Exception:  # noqa: BLE001
        _rel_cfg = {}
    _prof = _profile.active_profile(cfg)
    _profile_timeout = _prof.get("audit_timeout_macro_bars")
    _macro_minutes = int(_prof.get("macro_minutes") or 60)
    micro_iv = str(cfg["data"]["timeframes"]["micro"]["interval"])
    bars = load_klines(symbol, micro_iv, cfg) if items else []
    counts = {"source": src, "source_stage": src_stage, "decisions": len(items),
              "hold": 0, "resolved": 0, "open": 0, "pending": 0, "bad_order": 0,
              "written": 0, "reused": 0, "failed": 0}
    if log:
        log_event(STAGE, "start", symbol=symbol, source=src_stage, count=len(items))
    for d in items:
        try:
            ts = int(d.get("ts") or 0)
            selected = selected_from_payload(d)
            if selected is None:
                counts["hold"] += 1
                continue
            _rc = _rel_cfg.get(str(selected.get("release"))) or {}
            _timeout = _rc.get("audit_timeout_macro_bars", _profile_timeout)
            _timeout = int(_timeout) if _timeout is not None else None
            aph = keys.canon_hash({"audit_params": aph_base, "audit_timeout_macro_bars": _timeout,
                                   "macro_minutes": _macro_minutes})
            sim = simulate_selected(symbol, ts, selected, bars, cost,
                                    timeout_macro_bars=_timeout, macro_minutes=_macro_minutes)
            st = str(sim.get("status") or "")
            if st != "resolved":
                counts[st] = counts.get(st, 0) + 1
                if log and st in ("open", "pending", "bad_order"):
                    log_event(STAGE, st, symbol=symbol, decision_ts=ts,
                              source_key=str(d.get("key") or ""),
                              release=selected.get("release"), side=selected.get("side"),
                              reason=sim.get("reason"), entry=sim.get("entry"))
                continue
            payload = build_outcome_audit_payload(symbol, ts, d, selected, sim, cost, aph)
            akey = payload["key"]
            existing = artifacts.load_artifact(STAGE, symbol, ts, akey, cfg)
            if existing is not None:
                counts["reused"] += 1
                counts["resolved"] += 1
                if log:
                    o = payload.get("outcome") or {}
                    log_event(STAGE, "outcome", symbol=symbol, decision_ts=ts, key=akey,
                              source_key=str(d.get("key") or ""), release=selected.get("release"),
                              side=selected.get("side"), exit_reason=o.get("exit_reason"),
                              pnl_r=o.get("pnl_r"), written=False)
                continue
            if write:
                artifacts.write_artifact(STAGE, symbol, ts, akey, payload, cfg)
            counts["written"] += 1
            counts["resolved"] += 1
            if log:
                o = payload.get("outcome") or {}
                log_event(STAGE, "outcome", symbol=symbol, decision_ts=ts, key=akey,
                          source_key=str(d.get("key") or ""), release=selected.get("release"),
                          side=selected.get("side"), exit_reason=o.get("exit_reason"),
                          pnl_r=o.get("pnl_r"), written=True)
        except Exception as exc:  # noqa: BLE001
            counts["failed"] += 1
            if log:
                log_event(STAGE, "error", level="error", symbol=symbol, decision_ts=d.get("ts"), error=str(exc)[:300])
    counts["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
    if log:
        log_event(STAGE, "done", symbol=symbol, **counts)
    return counts


def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="portfolio_outcome_audit（post-trade outcome audit；0 LLM；不读 order mgmt 状态）")
    ap.add_argument("symbol", help="如 BTC / BTCUSDT")
    ap.add_argument("--source", choices=["auto", "portfolio", "single"], default="auto",
                    help="auto=已有 portfolio_decision 则优先 portfolio，否则 single strategy_decision")
    ap.add_argument("--ts-from", default=None, help="ISO 或 ms；默认全部")
    ap.add_argument("--ts-to", default=None)
    ap.add_argument("--all-versions", action="store_true", help="不按 ts 取最新，审计全部 artifact 版本")
    ap.add_argument("--no-write", action="store_true")
    add_switch_args(ap)
    args = ap.parse_args(argv)
    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        ap.error(f"timeframe/data-root 无效: {e}")
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    lo = common.parse_ts(args.ts_from, cfg) if args.ts_from else None
    hi = common.parse_ts(args.ts_to, cfg) if args.ts_to else None
    st = audit_symbol(symbol, cfg, source=args.source, ts_from=lo, ts_to=hi,
                      all_versions=args.all_versions, write=not args.no_write)
    print("{symbol}: source={source_stage} decisions={decisions} hold={hold} resolved={resolved} "
          "open={open} pending={pending} bad_order={bad_order} written={written} reused={reused} failed={failed} "
          "({elapsed_ms}ms)".format(symbol=symbol, **st))
    if st.get("failed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
