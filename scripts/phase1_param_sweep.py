#!/usr/bin/env python3
"""Parameter sweep for the Phase-1 deterministic strategy.

Replays 238 historical audit observations through geometry_builder + veto_chain
under a grid of (min_rr_ranging, structural_buffer_atr, max_entry_distance_atr)
and reports the *expectancy* of each template and of the whole strategy.

Expectancy is measured in R units per viable signal:
    (sum of planned RR of TP winners) - (count of SL losers)
    ----------------------------------------------------------
                     count of viable plans
where BOTH / OPEN / UNFILLED contribute 0 (no resolution / no trade).

Run:  python3 scripts/phase1_param_sweep.py
"""
from __future__ import annotations

import glob
import json
from dataclasses import replace
from collections import defaultdict

from src.utils.pipeline_utils import load_config
from src.config.loader import load_regime_config, load_risk_config
from src.analyzer.geometry_builder import DIRECTIONAL_TEMPLATES, build_geometry
from src.analyzer.veto_chain import apply_vetoes


def _outcome(g, f) -> str:
    entry, tp, sl = g.entry, g.take_profit, g.stop_loss
    hi, lo = f.get("window_high_price"), f.get("window_low_price")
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


def _evaluate(regime_cfg, risk_cfg, files):
    per = defaultdict(lambda: {"viable": 0, "tp_rr": 0.0, "sl": 0})
    for f in files:
        try:
            d = json.load(open(f))
        except Exception:
            continue
        obs = d.get("session", {}).get("observation")
        if not obs:
            continue
        forensics = (d.get("market_outcome", {}) or {}).get("market_forensics", {}) or {}
        for direction in ("BULLISH", "BEARISH"):
            for template in DIRECTIONAL_TEMPLATES:
                geom = build_geometry(direction, template, obs, regime_cfg, risk_cfg)
                if geom.geometry is None:
                    continue
                veto = apply_vetoes(direction, template, geom.geometry, obs, regime_cfg, risk_cfg)
                if not veto.passed:
                    continue
                g = geom.geometry
                per[template]["viable"] += 1
                out = _outcome(g, forensics)
                if out == "TP":
                    per[template]["tp_rr"] += g.rr_ratio
                elif out == "SL":
                    per[template]["sl"] += 1
    return per


def _expectancy(stats) -> float:
    return (stats["tp_rr"] - stats["sl"]) / stats["viable"] if stats["viable"] else 0.0


def main() -> None:
    cfg = load_config()
    base_regime = load_regime_config(cfg)
    base_risk = load_risk_config(cfg)
    files = sorted(glob.glob("data/prod/**/audits/*_audit_*.json", recursive=True))

    grid = [
        (min_rr_ranging, buf, max_dist)
        for min_rr_ranging in (1.0, 1.2, 1.5)
        for buf in (0.5, 0.75, 1.0, 1.25, 1.5)
        for max_dist in (0.6, 1.0, 1.2)
    ]

    results = []
    for min_rr_ranging, buf, max_dist in grid:
        risk_cfg = replace(
            base_risk,
            min_rr_ranging=min_rr_ranging,
            min_rr_trending=min_rr_ranging + 0.2,
            structural_buffer_atr=buf,
            max_entry_distance_atr=max_dist,
        )
        per = _evaluate(base_regime, risk_cfg, files)
        agg = {"viable": 0, "tp_rr": 0.0, "sl": 0}
        for t, s in per.items():
            for k in ("viable", "tp_rr", "sl"):
                agg[k] += s[k]
        results.append({
            "min_rr": min_rr_ranging, "buf": buf, "max_dist": max_dist,
            "agg": _expectancy(agg),
            "agg_viable": agg["viable"],
            "pullback": _expectancy(per["pullback"]),
            "dle": _expectancy(per["dle_mean_reversion"]),
            "pullback_viable": per["pullback"]["viable"],
            "dle_viable": per["dle_mean_reversion"]["viable"],
        })

    # Sort by aggregate expectancy (the whole strategy's edge per viable signal).
    results.sort(key=lambda r: r["agg"], reverse=True)

    print(f"{'min_rr':>6}{'buf':>6}{'max_d':>7}{'aggE':>8}{'aggN':>7}{'pbE':>8}{'pbN':>7}{'dleE':>8}{'dleN':>7}")
    print("-" * 72)
    for r in results[:20]:
        print(f"{r['min_rr']:>6}{r['buf']:>6}{r['max_dist']:>7}"
              f"{r['agg']:>8.3f}{r['agg_viable']:>7}"
              f"{r['pullback']:>8.3f}{r['pullback_viable']:>7}"
              f"{r['dle']:>8.3f}{r['dle_viable']:>7}")

    print("\n(baseline: min_rr=1.0, buf=1.0, max_dist=1.2)")

    # Also show the top dle-only and pullback-only combos.
    best_dle = max(results, key=lambda r: r["dle"])
    best_pb = max(results, key=lambda r: r["pullback"])
    print(f"\nbest dle  : min_rr={best_dle['min_rr']} buf={best_dle['buf']} "
          f"max_dist={best_dle['max_dist']} -> dleE={best_dle['dle']:.3f} (n={best_dle['dle_viable']})")
    print(f"best pullback: min_rr={best_pb['min_rr']} buf={best_pb['buf']} "
          f"max_dist={best_pb['max_dist']} -> pbE={best_pb['pullback']:.3f} (n={best_pb['pullback_viable']})")


if __name__ == "__main__":
    main()
