#!/usr/bin/env python3
"""Phase 1 feasibility spike — can Python deterministically build valid trade
geometry from (observation, template)?

This is ANALYSIS ONLY. It does not import or touch the production flow. It
replays historical audit observations, derives a candidate geometry for each
(core) template, and checks the hard constraints from the Phase 1 design:
order physics, entry proximity, and minimum RR.

Run:  python3 scripts/phase1_geometry_feasibility.py
"""
from __future__ import annotations

import glob
import json
import statistics
from collections import Counter, defaultdict

from src.utils.pipeline_utils import load_config


def _load_consts():
    cfg = load_config()
    rm = cfg["risk_management"]
    rp = cfg["regime_parameters"]
    return {
        "min_rr_ranging": float(rm["min_rr_ranging"]),
        "min_rr_trending": float(rm["min_rr_trending"]),
        "chaos_discount": float(rm["chaos_rr_discount"]),
        "max_entry_dist": float(rm["max_entry_distance_atr"]),
        "buf": float(rm["structural_buffer_atr"]),
        "frontrun": float(rp["structural"]["breakout_frontrun_atr"]),
        "trend_th": float(rp["trend"]["trend_intensity_threshold"]),
        "chaos_th": float(rp["volatility"]["volatility_extreme_ratio"]),
    }


def _min_rr(trend, vol_exp, c):
    base = c["min_rr_trending"] if abs(trend) >= c["trend_th"] else c["min_rr_ranging"]
    if vol_exp > c["chaos_th"]:
        base *= (1.0 - c["chaos_discount"])
    return base


def _prices(obs):
    m = obs.get("quantitative_metrics", {})
    pd = m.get("price_dynamics", {})
    vp = m.get("volume_profile", {})
    mr = m.get("market_regime", {})
    ss = m.get("sentiment_signals", {})
    P = float(pd.get("current_price", 0) or 0)
    A = float(pd.get("atr_macro", 0) or 0)
    vol_exp = float(pd.get("volatility_expansion_index", 1.0) or 1.0)
    trend = float(mr.get("trend_intensity", 0.0) or 0.0)

    def node_price(n):
        try:
            return float(n.get("price", 0) or 0)
        except Exception:
            return 0.0

    above = [node_price(n) for n in (vp.get("anchors_above") or [])]
    below = [node_price(n) for n in (vp.get("anchors_below") or [])]
    above = [x for x in above if x > P]
    below = [x for x in below if 0 < x < P]
    return {
        "P": P, "A": A, "vol_exp": vol_exp, "trend": trend,
        "vah": float(vp.get("vah", 0) or 0),
        "val": float(vp.get("val", 0) or 0),
        "poc": float(vp.get("poc", 0) or 0),
        "above": above, "below": below,
    }


def build(obs, direction, template, c):
    """Return (geometry dict | None, reason). Deterministic, risk-first."""
    x = _prices(obs)
    P, A = x["P"], x["A"]
    if not (P > 0 and A > 0):
        return None, "no_price_or_atr"
    rr_min = _min_rr(x["trend"], x["vol_exp"], c)
    buf = c["buf"]

    if direction == "BULLISH":
        targets = sorted([v for v in ([x["vah"]] + x["above"]) if v > P])
        if not targets:
            return None, "no_target"
        tp = targets[0]
        if template == "momentum":
            entry = P
            sl = entry - max(1.0, buf) * A
        else:  # pullback / dle_mean_reversion
            pool = [v for v in ([x["poc"]] + x["below"]) if 0 < v < P]
            if not pool:
                return None, "no_anchor"
            entry = sorted(pool, reverse=True)[0]
            sl = entry - buf * A
        if not (tp > entry > sl):
            return None, "physics"
        if abs(entry - P) / A > c["max_entry_dist"]:
            return None, "too_far"
        rr = (tp - entry) / (entry - sl)
    else:  # BEARISH
        targets = sorted([v for v in ([x["val"]] + x["below"]) if 0 < v < P], reverse=True)
        if not targets:
            return None, "no_target"
        tp = targets[0]
        if template == "momentum":
            entry = P
            sl = entry + max(1.0, buf) * A
        else:
            pool = [v for v in ([x["poc"]] + x["above"]) if v > P]
            if not pool:
                return None, "no_anchor"
            entry = sorted(pool)[0]
            sl = entry + buf * A
        if not (sl > entry > tp):
            return None, "physics"
        if abs(entry - P) / A > c["max_entry_dist"]:
            return None, "too_far"
        rr = (entry - tp) / (sl - entry)

    if rr < rr_min:
        return None, "rr_low"
    return {"entry": entry, "sl": sl, "tp": tp, "rr": round(rr, 2)}, None


def main():
    c = _load_consts()
    files = sorted(glob.glob("data/prod/**/audits/*_audit_*.json", recursive=True))
    templates = ("momentum", "pullback", "dle_mean_reversion")
    per_template_valid = Counter()
    per_template_reason = defaultdict(Counter)
    rr_by_template = defaultdict(list)
    any_valid = 0
    total = 0

    for f in files:
        try:
            d = json.load(open(f))
        except Exception:
            continue
        obs = d.get("session", {}).get("observation")
        if not obs:
            continue
        total += 1
        got_one = False
        for direction in ("BULLISH", "BEARISH"):
            for tpl in templates:
                g, why = build(obs, direction, tpl, c)
                if g:
                    per_template_valid[tpl] += 1
                    rr_by_template[tpl].append(g["rr"])
                    got_one = True
                else:
                    per_template_reason[tpl][why] += 1
        any_valid += int(got_one)

    print(f"observations: {total}")
    print(f"at least one valid (direction,template) geometry: {any_valid} "
          f"({any_valid/total*100:.1f}%)")
    print()
    print(f"{'template':<22}{'valid':>7}{'rate':>9}{'rr_p50':>9}{'rr_p90':>9}  top-blocking-reasons")
    for tpl in templates:
        n = per_template_valid[tpl]
        denom = total * 2  # both directions
        rrs = rr_by_template[tpl]
        p50 = statistics.median(rrs) if rrs else 0
        p90 = statistics.quantiles(rrs, n=10)[-1] if len(rrs) >= 10 else 0
        reasons = ", ".join(f"{k}:{v}" for k, v in per_template_reason[tpl].most_common(4))
        print(f"{tpl:<22}{n:>7}{n/denom*100:>8.1f}%{p50:>9.2f}{p90:>9.2f}  {reasons}")


if __name__ == "__main__":
    main()
