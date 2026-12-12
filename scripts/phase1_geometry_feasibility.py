#!/usr/bin/env python3
"""Phase 1 feasibility spike — can Python deterministically build valid trade
geometry from (observation, template)?

Compares two entry/target selection modes:
  strict   — nearest HVN/POC only; NEUTRAL when the anchor is out of range.
  fallback — adds liquidation clusters to the anchor pool, and in a strong
             trend falls back to a market entry + Kinetic Shield when every
             structural anchor is beyond max_entry_distance_atr.

This is ANALYSIS ONLY. It does not import or touch the production flow.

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
        "trend_strong": float(rp["trend"]["trend_intensity_strong"]),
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

    clusters = ss.get("liquidation_clusters", {}) or {}
    long_liq = [node_price(c) for c in (clusters.get("long_liquidation") or [])]
    short_liq = [node_price(c) for c in (clusters.get("short_liquidation") or [])]

    return {
        "P": P, "A": A, "vol_exp": vol_exp, "trend": trend,
        "vah": float(vp.get("vah", 0) or 0),
        "val": float(vp.get("val", 0) or 0),
        "poc": float(vp.get("poc", 0) or 0),
        "above": above, "below": below,
        "long_liq": [x for x in long_liq if 0 < x < P],
        "short_liq": [x for x in short_liq if x > P],
    }


def build(obs, direction, template, c, use_fallback=False):
    """Return (geometry dict | None, reason). Deterministic, risk-first."""
    x = _prices(obs)
    P, A = x["P"], x["A"]
    if not (P > 0 and A > 0):
        return None, "no_price_or_atr"
    rr_min = _min_rr(x["trend"], x["vol_exp"], c)
    buf = c["buf"]
    trend_strong = abs(x["trend"]) >= c["trend_strong"]

    if direction == "BULLISH":
        targets = sorted([v for v in ([x["vah"]] + x["above"]) if v > P])
        if not targets:
            return None, "no_target"
        tp = targets[0]
        if template == "momentum":
            entry = P
            sl = entry - max(1.0, buf) * A
        else:
            pool = [v for v in ([x["poc"]] + x["below"]) if 0 < v < P]
            if use_fallback:
                pool += [v for v in x["long_liq"] if 0 < v < P]
            if not pool:
                return None, "no_anchor"
            entry = sorted(pool, reverse=True)[0]
            if abs(entry - P) / A > c["max_entry_dist"]:
                if use_fallback and trend_strong:
                    entry = P
                    sl = entry - max(1.0, buf) * A
                else:
                    return None, "too_far"
            else:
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
            if use_fallback:
                pool += [v for v in x["short_liq"] if v > P]
            if not pool:
                return None, "no_anchor"
            entry = sorted(pool)[0]
            if abs(entry - P) / A > c["max_entry_dist"]:
                if use_fallback and trend_strong:
                    entry = P
                    sl = entry + max(1.0, buf) * A
                else:
                    return None, "too_far"
            else:
                sl = entry + buf * A
        if not (sl > entry > tp):
            return None, "physics"
        if abs(entry - P) / A > c["max_entry_dist"]:
            return None, "too_far"
        rr = (entry - tp) / (sl - entry)

    if rr < rr_min:
        return None, "rr_low"
    return {"entry": entry, "sl": sl, "tp": tp, "rr": round(rr, 2)}, None


def _evaluate(use_fallback):
    c = _load_consts()
    files = sorted(glob.glob("data/prod/**/audits/*_audit_*.json", recursive=True))
    templates = ("momentum", "pullback", "dle_mean_reversion")
    valid = Counter()
    reasons = defaultdict(Counter)
    rrs = defaultdict(list)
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
        got = False
        for direction in ("BULLISH", "BEARISH"):
            for tpl in templates:
                g, why = build(obs, direction, tpl, c, use_fallback=use_fallback)
                if g:
                    valid[tpl] += 1
                    rrs[tpl].append(g["rr"])
                    got = True
                else:
                    reasons[tpl][why] += 1
        any_valid += int(got)

    label = "fallback" if use_fallback else "strict"
    print(f"[{label}] observations={total} | any-valid={any_valid} "
          f"({any_valid/total*100:.1f}%)")
    for tpl in templates:
        n = valid[tpl]
        rr = rrs[tpl]
        p50 = statistics.median(rr) if rr else 0
        p90 = statistics.quantiles(rr, n=10)[-1] if len(rr) >= 10 else 0
        top = ", ".join(f"{k}:{v}" for k, v in reasons[tpl].most_common(3))
        print(f"  {tpl:<22}{n:>6}/{total*2:<6}{n/(total*2)*100:>6.1f}%  "
              f"rr_p50={p50:>5.2f} p90={p90:>5.2f}  {top}")
    print()


def main():
    _evaluate(use_fallback=False)
    _evaluate(use_fallback=True)


if __name__ == "__main__":
    main()
