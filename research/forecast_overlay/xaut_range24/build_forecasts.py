#!/usr/bin/env python3
"""Attach the latest as-of range24 forecast to the frozen XAUT PDVA trades.

A trade decision at 15m time t uses the latest completed 1h bar: the bar whose
open is floor(t/1h)*1h - 1h (so its information cutoff is floor(t/1h)*1h).
Only range24 q50/q10/q90 and provenance are exported; full forecast/snapshot
artifacts stay in their canonical immutable directories under data/.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config
from src.pipeline.forecast import build_forecast_input, load_forecast_input_spec, load_forecast_model_profile, run_forecast
from src.store.history import load_klines

OUT = Path(__file__).resolve().parent
SPEC_ID = "xaut_log_range24_1h_t1024_h24_v1"
HOUR = 3_600_000


def origin_for_decision(ts_ms: int) -> int:
    return (int(ts_ms) // HOUR - 1) * HOUR


def main() -> int:
    cfg = load_system_config()
    spec = load_forecast_input_spec(SPEC_ID)
    profile = load_forecast_model_profile("timesfm3_mlx_research")
    bars = load_klines("XAUTUSDT", "1h", cfg)
    trades = pd.read_csv(OUT / "baseline_trades_full.csv")
    out = []
    backend = None
    for r in trades.itertuples(index=False):
        ts = int(r.decision_ts)
        origin = origin_for_decision(ts)
        snap = build_forecast_input(spec, origin, cfg, bars=bars, write=True)
        if snap is None:
            out.append({"decision_ts": ts, "origin_ts": origin, "available": False,
                        "reason": "insufficient_1h_context"})
            continue
        if backend is None:
            from src.pipeline.forecast.backends import make_backend
            backend = make_backend(profile)
        fc, status = run_forecast(snap, profile, backend=backend, cfg=cfg, write=True)
        q = np.asarray(fc["quantiles"], dtype=float)[0, spec.horizon_steps - 1, :]
        out.append({
            "decision_ts": ts, "origin_ts": origin,
            "information_cutoff_ms": int(snap["information_cutoff_ms"]),
            "available": True, "status": status,
            "q10_log": float(q[0]), "q50_log": float(q[4]), "q90_log": float(q[8]),
            "q10_pct": float((np.exp(q[0]) - 1) * 100),
            "q50_pct": float((np.exp(q[4]) - 1) * 100),
            "q90_pct": float((np.exp(q[8]) - 1) * 100),
            "forecast_key": fc.get("key"), "input_key": snap.get("key"),
        })
    out = pd.DataFrame(out)
    out.to_csv(OUT / "range24_at_trades.csv", index=False)
    print("trades", len(trades), "forecast_available", int(out["available"].sum()))
    print(out.groupby("available", dropna=False)["decision_ts"].agg(["count", "min", "max"]).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
