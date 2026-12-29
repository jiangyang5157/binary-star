"""Actual execution outcome audit stage — execution ledger → execution_outcome_audit artifacts."""
from __future__ import annotations

import argparse
from pathlib import Path
import time
from typing import Any, Optional

from src.execution.ledger import ExecutionLedger
from src.store.paths import data_root_for
from src.pipeline.data import load_system_config
from src.pipeline.execution_outcome_audit import actual_audit_payloads
from src.stages import common
from src.store import artifacts
from src.utils.env_switch import add_switch_args, apply_switch_args
from src.utils.run_log import log_event

STAGE = "execution_outcome_audit"


def audit_symbol(symbol: str, cfg: Optional[dict] = None, *, write: bool = True,
                 run_id: Optional[str] = None, flow_id: Optional[str] = None,
                 ledger_root=None) -> dict:
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()
    explicit_root = Path(ledger_root) if ledger_root is not None else None
    root = explicit_root if explicit_root is not None else data_root_for(cfg)
    ledger = ExecutionLedger(symbol, root=root)
    closed = ledger.closed_trades()
    payloads = actual_audit_payloads(symbol, root=root, cfg=cfg)
    counts: dict[str, Any] = {"symbol": symbol, "closed": len(closed), "resolved": len(payloads),
                               "written": 0, "reused": 0, "failed": 0}
    log_event(STAGE, "start", symbol=symbol, run_id=run_id, flow_id=flow_id, closed=len(closed))
    for p in payloads:
        try:
            ts = int(p["ts"]); key = p["key"]
            # Pass explicit_root so Paper Live audits ALWAYS stay isolated under ledger_root even when DATA_ROOT env var is set
            existed = artifacts.load_artifact(STAGE, symbol, ts, key, cfg, root=explicit_root) is not None
            if existed:
                counts["reused"] += 1
            else:
                if write:
                    artifacts.write_artifact(STAGE, symbol, ts, key, p, cfg, root=explicit_root)
                counts["written"] += 1
            o = p.get("outcome") or {}
            log_event(STAGE, "actual", symbol=symbol, run_id=run_id, flow_id=flow_id,
                      execution_ref=p.get("execution_ref"), decision_ref=p.get("decision_ref"),
                      decision_ts=ts, exit_reason=o.get("exit_reason"), pnl_r=o.get("pnl_r"),
                      written=(not existed), key=key)
        except Exception as exc:  # noqa: BLE001
            counts["failed"] += 1
            log_event(STAGE, "error", level="error", symbol=symbol, error=str(exc)[:300])
    counts["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
    _log_counts: dict[str, Any] = {k: v for k, v in counts.items() if k != "symbol"}
    log_event(STAGE, "done", run_id=run_id, flow_id=flow_id, symbol=symbol, **_log_counts)
    return counts


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="execution_outcome_audit — actual fills → actual outcome audit（0 LLM）")
    ap.add_argument("symbol", help="如 BTC / XAUT")
    ap.add_argument("--no-write", action="store_true")
    add_switch_args(ap)
    args = ap.parse_args(argv)
    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        ap.error(f"timeframe/data-root 无效: {e}")
    cfg = load_system_config()
    st = audit_symbol(args.symbol, cfg, write=not args.no_write)
    print("{symbol}: closed={closed} resolved={resolved} written={written} reused={reused} failed={failed} ({elapsed_ms}ms)".format(**st))
    if st.get("failed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
