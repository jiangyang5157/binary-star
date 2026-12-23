#!/usr/bin/env python3
"""Build a lightweight feature table from ETH 720d spot Observation JSONs (research only)."""
from __future__ import annotations
import glob, json, sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ROOT_DIR = ROOT / "data/research/eth_fut_15m_720d"
OUT = ROOT / "research" / "step9_eth_fut" / "data"

def g(d, *keys, default=None):
    cur = d
    for k in keys:
        if not isinstance(cur, dict): return default
        cur = cur.get(k)
        if cur is None: return default
    return cur

def main():
    files = sorted(glob.glob(str(ROOT_DIR / "ETHUSDT" / "observation" / "*.json")))
    rows = []
    for i, f in enumerate(files):
        o = json.loads(Path(f).read_text())
        ma = o["timeframes"]["macro"]; mi = o["timeframes"]["micro"]
        row = {"ts": int(o["ts"])}
        for name, t in (("m", mi), ("h", ma)):
            p = t.get("price") or {}; tr = t.get("trend") or {}; mo = t.get("momentum") or {}; vo = t.get("volatility") or {}; vu = t.get("volume") or {}; vp = t.get("vp") or {}
            row[f"{name}_open"] = p.get("open"); row[f"{name}_high"] = p.get("high"); row[f"{name}_low"] = p.get("low"); row[f"{name}_close"] = p.get("close"); row[f"{name}_volume"] = p.get("volume")
            row[f"{name}_ret1"] = p.get("return_1_pct")
            row[f"{name}_clv"] = p.get("clv"); row[f"{name}_body_ratio"] = p.get("body_ratio"); row[f"{name}_upper_wick"] = p.get("upper_wick_ratio"); row[f"{name}_lower_wick"] = p.get("lower_wick_ratio")
            for per in ("8", "21", "55", "200"):
                row[f"{name}_ema{per}"] = g(tr, "ema", per, "value")
                row[f"{name}_ema{per}_dist_atr"] = g(tr, "ema", per, "dist_atr")
                row[f"{name}_ema{per}_slope"] = g(tr, "ema", per, "slope_atr")
            row[f"{name}_stack"] = tr.get("ema_stack")
            row[f"{name}_align"] = tr.get("alignment")
            row[f"{name}_adx"] = g(tr, "adx", "value"); row[f"{name}_adx_state"] = g(tr, "adx", "state"); row[f"{name}_adx_dir"] = g(tr, "adx", "direction")
            row[f"{name}_plus_di"] = g(tr, "adx", "plus_di"); row[f"{name}_minus_di"] = g(tr, "adx", "minus_di")
            row[f"{name}_er"] = tr.get("efficiency_ratio")
            row[f"{name}_rsi14"] = g(mo, "rsi", "14", "value"); row[f"{name}_rsi7"] = g(mo, "rsi", "7", "value")
            row[f"{name}_atr"] = g(vo, "atr", "value"); row[f"{name}_atr_pct"] = g(vo, "atr", "pct_of_price"); row[f"{name}_atr_percentile"] = g(vo, "atr", "percentile"); row[f"{name}_atr_z"] = g(vo, "atr", "z")
            row[f"{name}_vol_state"] = vo.get("state")
            row[f"{name}_vol_ratio"] = g(vu, "volume", "ratio_vs_ma"); row[f"{name}_vol_pct"] = g(vu, "volume", "percentile")
            row[f"{name}_cvd_state"] = g(vu, "cvd", "state"); row[f"{name}_cvd_ratio4"] = g(vu, "cvd", "ratio", "4")
            row[f"{name}_cvd_ratio8"] = g(vu, "cvd", "ratio", "8"); row[f"{name}_cvd_ratio24"] = g(vu, "cvd", "ratio", "24")
            row[f"{name}_taker_buy"] = g(vu, "volume", "taker_buy_ratio")
            row[f"{name}_vwap_utc"] = g(vu, "vwap", "utc_day", "value"); row[f"{name}_vwap6_dist_atr"] = g(vu, "vwap", "6h", "dist_atr"); row[f"{name}_vwap24_dist_atr"] = g(vu, "vwap", "24h", "dist_atr")
            row[f"{name}_poc"] = vp.get("poc"); row[f"{name}_vah"] = vp.get("vah"); row[f"{name}_val"] = vp.get("val")
            row[f"{name}_price_loc"] = vp.get("price_location"); row[f"{name}_dist_poc_atr"] = vp.get("dist_poc_atr"); row[f"{name}_va_width_atr"] = vp.get("va_width_atr")
        flags = (o.get("regime") or {}).get("flags") or {}
        for k, v in flags.items(): row[f"f_{k}"] = bool(v)
        cta = (o.get("regime") or {}).get("cross_timeframe") or {}
        row["xt_trend_align"] = g(cta, "trend_alignment"); row["xt_vol_align"] = g(cta, "volatility_alignment"); row["xt_struct_align"] = g(cta, "structure_alignment")
        lv = o.get("levels") or {}
        ns = lv.get("nearest_support") or {}; nr = lv.get("nearest_resistance") or {}
        row["near_support_center"] = ns.get("center"); row["near_support_low"] = ns.get("low"); row["near_support_high"] = ns.get("high"); row["near_support_role"] = ns.get("role")
        row["near_resistance_center"] = nr.get("center"); row["near_resistance_low"] = nr.get("low"); row["near_resistance_high"] = nr.get("high"); row["near_resistance_role"] = nr.get("role")
        pd_ = lv.get("prior_day") or {}
        for k in ("poc", "vah", "val", "high", "low"): row[f"pd_{k}"] = pd_.get(k)
        row["hour"] = pd.Timestamp(row["ts"], unit="ms", tz="UTC").hour
        row["dow"] = pd.Timestamp(row["ts"], unit="ms", tz="UTC").dayofweek
        rows.append(row)
        if (i+1) % 10000 == 0: print(i+1, flush=True)
    df = pd.DataFrame(rows).sort_values("ts").reset_index(drop=True)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_pickle(OUT / "eth_fut_features.pkl")
    print("saved", len(df), df.shape, "to", OUT / "eth_fut_features.pkl")

if __name__ == "__main__":
    main()
