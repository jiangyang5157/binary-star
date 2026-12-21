#!/usr/bin/env python3
"""One-position/busy accepted comparison for two Step4 grids (same as v1 audit funnel).

Uses eval_strategy_decision._simulate_symbol (one pending/open; new signals while busy skipped)
and the release decision config for the symbol. Read-only; 0 LLM.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import eval_strategy_decision as E  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.strategy_decision.config import load_decision_config  # noqa: E402
from src.store import artifacts  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402


def _sim(label, root, profile, symbol, lo, hi):
    os.environ["DATA_ROOT"] = str(Path(root).resolve())
    os.environ["TIMEFRAME_PROFILE"] = profile
    cfg = load_system_config()
    recs = [d for d in artifacts.list_artifacts("strategy_decision", symbol, cfg) if lo <= int(d.get("ts") or 0) <= hi]
    sim = E._simulate_symbol(symbol, recs, cfg, load_decision_config(symbol=symbol))
    st = E._stats(sim["trades"])
    return {"label": label, "root": root, "profile": profile, "decisions": len(recs),
            "enter": sim["enter_signals"], "busy": sim["skipped_busy"],
            "pending_timeout": sim["pending_timeout"], "open_end": sim["open_end"],
            "closed_n": st.get("n", 0), "net_r": round(st.get("net_r", 0), 4) if st else 0,
            "avg_r": round(st.get("avg_r", 0), 4) if st else None,
            "win_rate": round(st.get("win_rate", 0), 4) if st else None,
            "pf": round(st.get("pf", 0), 4) if st and st.get("pf") is not None else None,
            "worst_r": round(st.get("worst_trade_r", 0), 4) if st else None,
            "max_dd_r": round(st.get("max_dd_r", 0), 4) if st else None,
            "fee_r": round(st.get("fee", 0), 4) if st else 0,
            "tp": st.get("tp_n", 0) if st else 0, "sl": st.get("sl_n", 0) if st else 0}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default="data"); ap.add_argument("--b", default="data/live_fut_15m")
    ap.add_argument("--a-profile", default="15m_1h"); ap.add_argument("--b-profile", default="15m_1h_m15")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--from", dest="ts_from", required=True); ap.add_argument("--to", dest="ts_to", required=True)
    ap.add_argument("--out-json", default="")
    a = ap.parse_args(argv)
    # parse via profile configs
    from src.stages.common import parse_ts
    cfg = load_system_config(); lo = parse_ts(a.ts_from, cfg); hi = parse_ts(a.ts_to, cfg)
    out = {"window": {"from": lo, "to": hi}, "a": a.a, "b": a.b, "symbols": {}}
    for sym in [x.strip().upper() for x in a.symbols.split(",") if x.strip()]:
        out["symbols"][sym] = {"30m": _sim("30m", a.a, a.a_profile, sym, lo, hi),
                               "15m": _sim("15m", a.b, a.b_profile, sym, lo, hi)}
    if a.out_json:
        Path(a.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out_json).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
