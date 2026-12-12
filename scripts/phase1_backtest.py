#!/usr/bin/env python3
"""Offline backtest of the Phase-1 deterministic strategy.

Replays every stored audit observation through the PRODUCTION modules
(geometry_builder + veto_chain), then estimates the *forward* outcome of each
viable plan using the audit's recorded market window (window_high / window_low
/ final close). This is read-only and network-free.

Caveats (honest, because the data is not a perfect simulator):
  * the window is the OLD session's horizon, not a uniform forward horizon;
  * when both TP and SL are reachable within the window we cannot reconstruct
    the intra-window order, so we count it as BOTH (excluded from win-rate);
  * this measures plan QUALITY (fill + direction + RR), not realised PnL.

Run:  python3 scripts/phase1_backtest.py
"""
from __future__ import annotations

import glob
import json
import statistics
from collections import Counter, defaultdict

from src.utils.pipeline_utils import load_config
from src.config.loader import load_regime_config, load_risk_config
from src.analyzer.geometry_builder import DIRECTIONAL_TEMPLATES, build_geometry
from src.analyzer.veto_chain import apply_vetoes


def _outcome(g, f) -> str:
    """Estimate a plan's outcome from the audit window (read-only)."""
    entry, tp, sl = g.entry, g.take_profit, g.stop_loss
    hi = f.get("window_high_price")
    lo = f.get("window_low_price")
    if hi is None or lo is None:
        return "NODATA"

    if g.direction == "BULLISH":
        filled = float(lo) <= entry
        tp_hit = float(hi) >= tp
        sl_hit = float(lo) <= sl
    else:
        filled = float(hi) >= entry
        tp_hit = float(lo) <= tp
        sl_hit = float(hi) >= sl

    if not filled:
        return "UNFILLED"
    if tp_hit and sl_hit:
        return "BOTH"
    if tp_hit:
        return "TP"
    if sl_hit:
        return "SL"
    return "OPEN"


def main() -> None:
    cfg = load_config()
    regime_cfg = load_regime_config(cfg)
    risk_cfg = load_risk_config(cfg)

    files = sorted(glob.glob("data/prod/**/audits/*_audit_*.json", recursive=True))
    per_template = defaultdict(Counter)
    rr_by_template = defaultdict(list)
    total_obs = 0
    viable_obs = 0

    for f in files:
        try:
            d = json.load(open(f))
        except Exception:
            continue
        obs = d.get("session", {}).get("observation")
        if not obs:
            continue
        forensics = (d.get("market_outcome", {}) or {}).get("market_forensics", {}) or {}
        total_obs += 1

        got_viable = False
        for direction in ("BULLISH", "BEARISH"):
            for template in DIRECTIONAL_TEMPLATES:
                geom = build_geometry(direction, template, obs, regime_cfg, risk_cfg)
                if geom.geometry is None:
                    continue
                veto = apply_vetoes(direction, template, geom.geometry, obs, regime_cfg, risk_cfg)
                if not veto.passed:
                    continue
                got_viable = True
                g = geom.geometry
                per_template[template]["viable"] += 1
                per_template[template][_outcome(g, forensics)] += 1
                rr_by_template[template].append(g.rr_ratio)
        viable_obs += int(got_viable)

    print(f"observations: {total_obs} | observations with >=1 viable plan: {viable_obs}\n")
    header = (f"{'template':<20}{'viable':>7}{'fill%':>8}{'TP':>5}{'SL':>5}"
              f"{'BOTH':>6}{'OPEN':>6}{'win%':>8}{'rr_p50':>8}")
    print(header)
    print("-" * len(header))
    for template in DIRECTIONAL_TEMPLATES:
        c = per_template[template]
        n = c["viable"]
        if n == 0:
            print(f"{template:<20}{0:>7}")
            continue
        fill = c["TP"] + c["SL"] + c["BOTH"] + c["OPEN"]
        tp, sl = c["TP"], c["SL"]
        win = tp / (tp + sl) * 100 if (tp + sl) > 0 else 0.0
        rrs = rr_by_template[template]
        p50 = statistics.median(rrs)
        print(f"{template:<20}{n:>7}{fill/n*100:>7.1f}%{tp:>5}{sl:>5}"
              f"{c['BOTH']:>6}{c['OPEN']:>6}{win:>7.1f}%{p50:>8.2f}")

    # Aggregate across templates (a proxy for the whole strategy's selectivity/quality)
    print("\nper-template fill/win counts exclude NODATA windows; both-TP-SL (BOTH) is "
          "excluded from win% because intra-window order is not reconstructable.")


if __name__ == "__main__":
    main()
