"""Paper replay service — run the new execution core over historical micro bars.

This is **paper**, not real-money live: decisions are the existing strategy-decision artifacts
(portfolio_decision.selected or strategy_decision.enter), fills/exits are deterministic
next-open/SL-first/gap paper fills, and everything is recorded in the execution ledger.
The real-money Binance adapter is intentionally not enabled here.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Optional

from src.execution.decision_sources import decision_source_for
from src.execution.execution_runner import ExecutionRunner
from src.execution.exit_policies import FixedSlTpPolicy
from src.execution.ledger import ExecutionLedger
from src.execution.paper_broker import PaperBroker
from src.pipeline.data import load_system_config
from src.pipeline.strategy_decision.config import cost_model
from src.stages import common
from src.store import artifacts
from src.store.history import load_klines
from src.store.paths import data_root_for
from src.utils.run_log import log_event, new_id


def _decision_ts(symbol: str, cfg: dict) -> list[int]:
    out = []
    for stage in ("portfolio_decision", "strategy_decision"):
        out += [int(d.get("ts") or 0) for d in artifacts.list_artifacts(stage, symbol, cfg)]
    return out


def reset_paper_state(symbol: str, cfg: Optional[dict] = None) -> dict:
    """Reset only paper execution artifacts for a fresh deterministic replay.

    Refuses if the ledger/audits contain non-paper (real live) data. This is a paper-only
    operation; live state must never be reset by a replay button.
    """
    cfg = cfg or load_system_config()
    root = data_root_for(cfg)
    led = ExecutionLedger(symbol, root=root)
    ev = led.events()
    if any(e.get("type") == "submitted" and e.get("mode") != "paper" for e in ev):
        raise ValueError("non-paper execution ledger found; refuse to reset paper state")
    audits = artifacts.list_artifacts("execution_outcome_audit", symbol, cfg)
    if any(str((a.get("outcome") or {}).get("mode") or "paper") != "paper" for a in audits):
        raise ValueError("non-paper execution_outcome_audit found; refuse to reset paper state")
    for d in (Path(root) / symbol.upper() / "execution", Path(root) / symbol.upper() / "execution_outcome_audit"):
        if d.is_dir():
            shutil.rmtree(d)
    return {"symbol": symbol.upper(), "reset": True}


def run_paper_replay(symbol: str, cfg: Optional[dict] = None, *,
                     ts_from: Optional[int] = None, ts_to: Optional[int] = None,
                     write_audit: bool = True, cap_usdt: Optional[float] = 100.0,
                     risk_pct_override: Optional[float] = None,
                     balance_usdt: float = 1000.0, fresh: bool = True,
                     run_id: Optional[str] = None, flow_id: Optional[str] = None) -> dict:
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    run_id = run_id or new_id("paper")
    log_event("paper", "start", symbol=symbol, run_id=run_id, flow_id=flow_id,
              fresh=bool(fresh), cap_usdt=cap_usdt, risk_pct_override=risk_pct_override,
              balance_usdt=balance_usdt, ts_from=ts_from, ts_to=ts_to)
    if fresh:
        reset_paper_state(symbol, cfg)
    # Replay reads a static decision set; keep the artifact list cached for the whole run.
    # The live path passes ttl=0/0.5 separately; replay must not re-scan 69k artifacts per bar.
    source = decision_source_for(symbol, cfg, items_ttl=10**9)
    micro = cfg["data"]["timeframes"]["micro"]["interval"]
    bars = load_klines(symbol, micro, cfg)
    dts = _decision_ts(symbol, cfg)
    if ts_from is None:
        ts_from = min(dts) if dts else None
    if ts_to is None:
        ts_to = int(bars[-1]["open_time"]) if bars else None
    window = [b for b in bars
              if (ts_from is None or int(b["open_time"]) >= int(ts_from))
              and (ts_to is None or int(b["open_time"]) <= int(ts_to))]
    cost = cost_model(symbol)
    policy = FixedSlTpPolicy(sl_slippage_buffer=float(cost.get("sl_slippage_buffer") or 0.0))
    broker = PaperBroker(symbol, policy, taker_fee_rate=float(cost.get("taker_fee_rate") or 0.0),
                         sl_slippage_buffer=float(cost.get("sl_slippage_buffer") or 0.0))
    ledger = ExecutionLedger(symbol, root=data_root_for(cfg))
    cfg_exec = None
    try:
        from src.execution.executor import load_executor_config
        cfg_exec = load_executor_config(symbol)
        # execution cost config may differ from legacy symbol config; keep consistent
        cfg_exec.sl_slippage_buffer = float(cost.get("sl_slippage_buffer") or 0.0)
        cfg_exec.taker_fee_rate = float(cost.get("taker_fee_rate") or 0.0)
    except Exception:  # noqa: BLE001
        cfg_exec = None
    runner = ExecutionRunner(symbol, decision_source=source, broker=broker, exit_policy=policy,
                             ledger=ledger, mode="paper", balance_usdt=float(balance_usdt or 1000.0),
                             cap_usdt=cap_usdt, risk_pct_override=risk_pct_override,
                             executor_cfg=cfg_exec, run_id=run_id, flow_id=flow_id,
                             quiet=True)  # replay: suppress per-bar skip logs (keep ledger/audits)
    n = runner.run_bars(window)
    audit_counts = {}
    if write_audit:
        from src.stages.execution_outcome_audit import audit_symbol
        audit_counts = audit_symbol(symbol, cfg, write=True, run_id=run_id, flow_id=flow_id)
    ev = ledger.events()
    out = {"symbol": symbol, "run_id": run_id, "bars": len(window), "from": ts_from, "to": ts_to,
           "closed": len(ledger.closed_trades()),
           "submitted": sum(1 for e in ev if e.get("type") == "submitted"),
           "execution_refs": sorted({e.get("execution_ref") for e in ev if e.get("execution_ref")}),
           "audit": audit_counts, "blocked": runner.status().get("blocked") or "",
           "cap_usdt": runner.status().get("cap_usdt"), "risk_pct_override": risk_pct_override,
           "risk_base_usdt": runner.status().get("risk_base_usdt"),
           "runner": runner.status()}
    log_event("paper", "done", symbol=symbol, run_id=run_id, flow_id=flow_id,
              bars=out["bars"], submitted=out["submitted"], closed=out["closed"],
              blocked=out["blocked"], audit_written=(audit_counts or {}).get("written"),
              audit_reused=(audit_counts or {}).get("reused"),
              cap_usdt=out["cap_usdt"], risk_base_usdt=out["risk_base_usdt"],
              risk_pct_override=risk_pct_override)
    return out
