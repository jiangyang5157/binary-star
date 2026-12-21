#!/usr/bin/env python3
"""Production-decision → paper replay parity check for BTC Trend Pullback Limit (paper only).

Uses the production evaluator/release on 720d observations, writes strategy_decision artifacts
into the research root, then runs the existing PaperBroker/ExecutionRunner replay. Does NOT
touch live binding or place real orders.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/research/btc_fut_15m_720d")
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--from-ts", type=int, default=None)
    ap.add_argument("--to-ts", type=int, default=None)
    a = ap.parse_args()
    root = (ROOT / a.root).resolve()
    os.environ["DATA_ROOT"] = str(root)
    from src.pipeline.data import load_system_config
    from src.pipeline.strategy_decision.config import cost_model
    from src.pipeline.strategy_decision.builder import build_decision_artifact
    from src.execution.paper_replay import run_paper_replay
    from src.store import artifacts

    cfg = load_system_config()
    rel = __import__("yaml").safe_load((ROOT / "config/strategies/btc_trend_pullback_limit_r1.yaml").read_text())
    dec_cfg = {"schema": 1, "strategy": "trend_pullback_limit", "release": rel["release"],
               "trend_pullback_limit": rel["params"], "risk": rel["risk"], "read": rel["read"],
               "read_mode": "none", "read_support": ["none"],
               "order_types": rel["order_types"], "default_order_type": rel["default_order_type"],
               "allow_side": rel["params"].get("allow_side", "both")}
    files = sorted(glob.glob(str(root / "BTCUSDT" / "observation" / "*.json")))
    if not a.skip_build:
        t0 = time.time(); n = 0
        for f in files:
            o = json.loads(Path(f).read_text())
            ts = int(o["ts"])
            if a.from_ts is not None and ts < a.from_ts: continue
            if a.to_ts is not None and ts > a.to_ts: continue
            build_decision_artifact("BTCUSDT", ts, o, cfg, dec_cfg, cost=cost_model("BTCUSDT"),
                                    pending_timeout_min=120, read_mode="none", write=True)
            n += 1
        print(f"built strategy_decision artifacts: {n} in {time.time()-t0:.1f}s")
    out = run_paper_replay("BTCUSDT", cfg, ts_from=a.from_ts, ts_to=a.to_ts, write_audit=False,
                           cap_usdt=100000.0, balance_usdt=1000.0, fresh=True)
    print(json.dumps({k: v for k, v in out.items() if k != "execution_refs"}, ensure_ascii=False, indent=2, default=str))
    from src.execution.ledger import ExecutionLedger
    led = ExecutionLedger("BTCUSDT", root=root)
    ct = led.closed_trades()
    print("ledger closed trades:", len(ct))
    if ct:
        print("sample closed keys:", sorted(ct[0].keys())[:30])
        print("first:", {k: ct[0].get(k) for k in ("entry_ref","entry","exit","exit_reason","pnl_r","r","bars_held","release")})
        print("last:", {k: ct[-1].get(k) for k in ("entry_ref","entry","exit","exit_reason","pnl_r","r","bars_held","release")})


if __name__ == "__main__":
    main()
