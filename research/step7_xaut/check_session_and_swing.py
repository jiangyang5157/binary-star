#!/usr/bin/env python3
"""Check parameter plateau & 4h swing structures on XAUT (no-timeout, 10% APR)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from lab_v2 import load_xaut_universe, score_trades, simulate_fast


def eval_cfg(df, filters, name, mask, side, sl_dist, target_r, limit_arr=None, pto=120):
    m = np.asarray(mask, dtype=bool)
    ref = df["e_open"].to_numpy() if limit_arr is None else np.asarray(limit_arr, dtype=float)
    rd = np.asarray(sl_dist, dtype=float)
    sl = ref - rd if side == "long" else ref + rd
    tp = ref + target_r * rd if side == "long" else ref - target_r * rd
    tr = simulate_fast(df, m, side, sl, tp, limit_arr=limit_arr, pto_min=pto, timeout_bars=None)
    s = score_trades(tr, filters)
    s.update({"name": name, "side": side})
    return s


def main() -> None:
    df, filters = load_xaut_universe()
    h_atr = df["h_atr"].to_numpy()
    m_atr = df["m_atr"].to_numpy()
    close = df["m_close"].to_numpy()
    high = df["m_high"].to_numpy()
    low = df["m_low"].to_numpy()
    atr_p = df["m_atr_percentile"].to_numpy()
    hour = df["hour"].to_numpy()
    clv = df["m_clv"].to_numpy()

    res = []

    # 1. Parameter plateau check for NY Upper-Value Rejection Short (pd_vah / h_vah / union)
    ny = (hour >= 12) & (hour < 17)
    rej_pd = (high >= df["pd_vah"].to_numpy() - 0.5 * m_atr) & (close < df["pd_vah"].to_numpy())
    rej_h = (high >= df["h_vah"].to_numpy() - 0.5 * m_atr) & (close < df["h_vah"].to_numpy())
    rej_any = rej_pd | rej_h

    for label, cond in [("ny_pdvah", ny & rej_pd), ("ny_hvah", ny & rej_h), ("ny_anyvah", ny & rej_any), ("all_hvah", rej_h)]:
        for mult in (1.5, 2.0, 2.5):
            for rr in (2.0, 2.5, 3.0):
                res.append(eval_cfg(df, filters, f"{label}_h{mult}_r{rr}", cond & (atr_p >= 40), "short", mult * h_atr, rr))
                # With bearish close confirmation (clv < 0)
                res.append(eval_cfg(df, filters, f"{label}_clv_h{mult}_r{rr}", cond & (atr_p >= 40) & (clv < 0), "short", mult * h_atr, rr))

    # 2. Check NY Rejection with micro-ATR stops (e.g. 3.5, 4.5, 5.0 * m_atr) — faster resolution, higher n!
    for label, cond in [("ny_pdvah", ny & rej_pd), ("ny_anyvah", ny & rej_any)]:
        for mult in (3.5, 4.5, 5.5):
            for rr in (2.0, 3.0, 4.0):
                res.append(eval_cfg(df, filters, f"{label}_m{mult}_r{rr}", cond & (atr_p >= 40), "short", mult * m_atr, rr))

    # 3. Check 4h Trend / Swing Pullback (Long & Short) using 1h data aggregated cleanly
    # Build causal 4h Donchian breakout (96 bars = 24h, 192 bars = 48h, 288 bars = 72h)
    hi96 = df["m_high"].rolling(96).max().shift(1).to_numpy()
    lo96 = df["m_low"].rolling(96).min().shift(1).to_numpy()
    hi192 = df["m_high"].rolling(192).max().shift(1).to_numpy()
    lo192 = df["m_low"].rolling(192).min().shift(1).to_numpy()
    for mult in (2.0, 3.0):
        for rr in (2.0, 3.0):
            res.append(eval_cfg(df, filters, f"bo96_L_h{mult}_r{rr}", (close > hi96) & (atr_p >= 40), "long", mult * h_atr, rr))
            res.append(eval_cfg(df, filters, f"bo96_S_h{mult}_r{rr}", (close < lo96) & (atr_p >= 40), "short", mult * h_atr, rr))
            res.append(eval_cfg(df, filters, f"bo192_L_h{mult}_r{rr}", (close > hi192) & (atr_p >= 40), "long", mult * h_atr, rr))
            res.append(eval_cfg(df, filters, f"bo192_S_h{mult}_r{rr}", (close < lo192) & (atr_p >= 40), "short", mult * h_atr, rr))

    # 4. Check Long Capitulation Bounce with wider/cleaner variations
    h_adx = df["h_adx"].to_numpy()
    h_di = (df["h_plus_di"] - df["h_minus_di"]).to_numpy()
    m_rsi = df["m_rsi14"].to_numpy()
    for adx_min in (35, 40):
        for mult in (2.0, 2.5, 3.0):
            for rr in (1.5, 2.0, 2.5):
                m = (h_adx >= adx_min) & (h_di < 0) & (m_rsi < 35) & (clv > 0.2) & (atr_p >= 30)
                res.append(eval_cfg(df, filters, f"cap_adx{adx_min}_h{mult}_r{rr}", m, "long", mult * h_atr, rr))

    rdf = pd.DataFrame(res)
    rdf = rdf[rdf["n"] > 0].sort_values(["boot_p05", "net_r"], ascending=False)
    cols = ["name", "side", "n", "net_r", "avg_r", "win", "pf", "dd", "boot_p05", "q_ratio", "tp_fail", "avg_hold_h", "q_str"]

    print("=== ALL CONFIGS CLEARING n>=30 & boot_p05>0 & q_ratio>=0.5 & tp_fail==0 ===")
    p = rdf[(rdf["n"] >= 30) & (rdf["boot_p05"] > 0) & (rdf["q_ratio"] >= 0.5) & (rdf["tp_fail"] == 0)]
    print(f"Count: {len(p)}")
    if len(p):
        print(p[cols].to_string(index=False))

    print("\n=== TOP 20 OVERALL BY BOOTSTRAP P05 ===")
    print(rdf.head(20)[cols].to_string(index=False))


if __name__ == "__main__":
    main()
