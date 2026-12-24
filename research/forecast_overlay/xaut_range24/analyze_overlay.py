#!/usr/bin/env python3
"""Reproduce the XAUT range24 risk-overlay counterfactual."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SEED = 20261224
B = 20000


def _mm(pnl: np.ndarray, mult: np.ndarray) -> dict:
    p = pnl * mult
    cum = np.cumsum(p)
    dd = float((np.r_[0.0, cum] - np.maximum.accumulate(np.r_[0.0, cum])).min())
    return {
        "n": int(len(p)), "net_r": round(float(p.sum()), 3),
        "avg_r": round(float(p.mean()), 3), "mean_multiplier": round(float(mult.mean()), 3),
        "per_unit_risk": round(float(p.sum() / mult.sum()), 3),
        "max_dd_r": round(dd, 3), "net_r_over_dd": round(float(p.sum() / abs(dd)), 2),
        "cut_or_scaled_trades": int((mult < 1).sum()),
    }


def _prepare() -> pd.DataFrame:
    trades = pd.read_csv(HERE / "baseline_trades_full.csv")
    f = pd.read_csv(HERE / "range24_at_trades.csv")
    d = trades.merge(f[["decision_ts", "available", "q50_pct", "q10_pct", "q90_pct"]],
                     on="decision_ts", how="left", validate="one_to_one")
    d["corridor_pct"] = (d.tp - d.sl).abs() / d.entry * 100
    d["atr_pct_proxy"] = (d.sl - d.entry).abs() / d.entry / 3.5 * 100
    q75 = d.loc[d.available, "q50_pct"].quantile(0.75)
    atr75 = d.loc[d.available, "atr_pct_proxy"].quantile(0.75)
    d["ratio_r1"] = np.clip(d.corridor_pct / d.q50_pct, 0.5, 1.0)
    d["r1"] = np.where(d.available, d.ratio_r1, 1.0)
    d["r2"] = np.where(d.available & (d.q50_pct >= q75), 0.5, 1.0)
    d["atr_control"] = np.where(d.available & (d.atr_pct_proxy >= atr75), 0.5, 1.0)
    d["base"] = 1.0
    d["quarter"] = pd.to_datetime(d.decision_ts, unit="ms", utc=True).dt.quarter.astype(str)
    return d


def main() -> int:
    d = _prepare()
    a = d[d.available].copy()
    pnl = a.pnl_r.to_numpy()
    rules = ("base", "r1", "r2", "atr_control")
    out = {
        "schema": "forecast_overlay_results/v1",
        "symbol": "XAUTUSDT", "strategy": "xaut_pdva_short_r1",
        "range_spec": "xaut_log_range24_1h_t1024_h24_v1",
        "note": "Exploratory in-sample counterfactual; no Policy/live change.",
        "rule_parameters": {
            "corridor_pct_definition": "abs(tp-sl)/entry*100",
            "forecast_range_pct": "exp(q50)-1 in percent",
            "r2_q75_pct": float(a.q50_pct.quantile(0.75)),
            "atr_control_q75_pct": float(a.atr_pct_proxy.quantile(0.75)),
        },
        "samples": {
            "all_trades": int(len(d)), "with_forecast": int(a.available.sum()),
            "baseline_all": _mm(d.pnl_r.to_numpy(), np.ones(len(d))),
            "baseline_with_forecast": _mm(pnl, np.ones(len(a))),
        },
        "all79_fallback_rules": {r: _mm(d.pnl_r.to_numpy(), d[r].to_numpy()) for r in rules},
        "valid74_rules": {r: _mm(pnl, a[r].to_numpy()) for r in rules},
        "forecast_quartiles": {},
    }
    # quartiles descriptions
    a = a.assign(fq=pd.qcut(a.q50_pct, 4, labels=["Q1", "Q2", "Q3", "Q4"]))
    for name, g in a.groupby("fq", observed=True):
        out["forecast_quartiles"][str(name)] = {
            "n": int(len(g)), "avg_r": round(float(g.pnl_r.mean()), 3),
            "net_r": round(float(g.pnl_r.sum()), 2),
            "win_rate": round(float((g.pnl_r > 0).mean()), 3),
            "q50_pct_min": round(float(g.q50_pct.min()), 3),
            "q50_pct_max": round(float(g.q50_pct.max()), 3),
        }
    # quarter and dev/val consistency
    split = pd.read_csv(HERE / "baseline_trades_with_splits.csv")
    d["part"] = "other"
    for part in ("dev", "val"):
        ts = set(split.loc[split.split == part, "decision_ts"])
        d.loc[d.decision_ts.isin(ts), "part"] = part
    byq = {}
    for q, g in d.groupby("quarter"):
        byq[q] = {r: round(float((g.pnl_r.to_numpy() * g[r].to_numpy()).sum()), 2) for r in rules}
    outp = {"by_quarter_net_r": byq, "by_split": {}}
    for part in ("dev", "val"):
        g = d[d.part == part]
        outp["by_split"][part] = {"n": int(len(g)), "baseline": _mm(g.pnl_r.to_numpy(), np.ones(len(g))),
                                   "r2": _mm(g.pnl_r.to_numpy(), g.r2.to_numpy())}
    out["consistency"] = outp
    # paired bootstrap on valid74: weighted mean R (per unit risk) and net R
    rng = np.random.default_rng(SEED)
    b = {}
    for r in ("r1", "r2", "atr_control"):
        diff_per = []
        diff_net = []
        for _ in range(B):
            idx = rng.integers(0, len(a), len(a))
            p = pnl[idx]
            mm = a[r].to_numpy()[idx]
            diff_per.append((p * mm).sum() / mm.sum() - p.mean())
            diff_net.append((p * mm).sum() - p.sum())
        b[r] = {"per_unit_risk_diff_ci95": np.round(np.quantile(diff_per, [0.025, 0.975]), 3).tolist(),
                "net_r_diff_ci95": np.round(np.quantile(diff_net, [0.025, 0.975]), 2).tolist()}
    out["bootstrap_valid74"] = {"n": int(len(a)), "replicates": B, "seed": SEED, "results": b}
    # post-hoc dev-fixed q75 validation (do not present as pre-registered)
    ts_dev = set(split.loc[split.split == "dev", "decision_ts"])
    ts_val = set(split.loc[split.split == "val", "decision_ts"])
    dev_q75 = float(d[d.decision_ts.isin(ts_dev) & d.available].q50_pct.quantile(0.75))
    d["dev_fixed_cut"] = np.where(d.available & (d.q50_pct >= dev_q75), 0.5, 1.0)
    val = d[d.decision_ts.isin(ts_val)]
    out["posthoc_dev_fixed_cut"] = {
        "threshold_pct": round(dev_q75, 3),
        "val": {"base": _mm(val.pnl_r.to_numpy(), np.ones(len(val))),
                "cut": _mm(val.pnl_r.to_numpy(), val.dev_fixed_cut.to_numpy())},
        "all79": _mm(d.pnl_r.to_numpy(), d.dev_fixed_cut.to_numpy()),
    }
    (HERE / "results.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
