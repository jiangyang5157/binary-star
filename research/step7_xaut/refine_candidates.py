#!/usr/bin/env python3
"""Principled refinement of XAUT Long & Short hypothesis veins under no-timeout + gate checks."""
from __future__ import annotations

import numpy as np
import pandas as pd

from lab_v2 import load_xaut_universe, score_trades, simulate_fast


def eval_cfg(df, filters, family, name, mask, side, sl_dist, target_r, limit_arr=None, pto=120):
    m = np.asarray(mask, dtype=bool)
    ref = df["e_open"].to_numpy() if limit_arr is None else np.asarray(limit_arr, dtype=float)
    rd = np.asarray(sl_dist, dtype=float)
    sl = ref - rd if side == "long" else ref + rd
    tp = ref + target_r * rd if side == "long" else ref - target_r * rd
    tr = simulate_fast(df, m, side, sl, tp, limit_arr=limit_arr, pto_min=pto, timeout_bars=None)
    s = score_trades(tr, filters)
    s.update({"family": family, "name": name, "side": side, "raw_signals": int(m.sum())})
    return s


def main() -> None:
    df, filters = load_xaut_universe()
    df["h_di_diff"] = df["h_plus_di"] - df["h_minus_di"]
    df["ret_72h_bp"] = (df["m_close"] / df["m_close"].shift(288) - 1.0) * 10000.0
    df["ret_24h_bp"] = (df["m_close"] / df["m_close"].shift(96) - 1.0) * 10000.0

    h_atr = df["h_atr"].to_numpy()
    m_atr = df["m_atr"].to_numpy()
    close = df["m_close"].to_numpy()
    high = df["m_high"].to_numpy()
    low = df["m_low"].to_numpy()
    h_adx = df["h_adx"].to_numpy()
    h_di = df["h_di_diff"].to_numpy()
    h_rsi = df["h_rsi14"].to_numpy()
    m_rsi = df["m_rsi14"].to_numpy()
    atr_p = df["m_atr_percentile"].to_numpy()
    clv = df["m_clv"].to_numpy()
    hour = df["hour"].to_numpy()

    res = []

    # ========= LONG HYPOTHESES =========
    # L_Cap: Capitulation reversal (h_adx >= 35/40 & bear_DI, or deep 72h selloff)
    for adx_min in (35, 40, 45):
        for mult in (2.0, 2.5, 3.0):
            for rr in (1.5, 2.0, 2.5):
                # Reversal candle on 15m while macro oversold/capitulated
                m1 = (h_adx >= adx_min) & (h_di < 0) & (m_rsi < 35) & (clv > 0.3) & (atr_p >= 30)
                res.append(eval_cfg(df, filters, "L_Cap", f"cap_rsi_adx{adx_min}_h{mult}_r{rr}", m1, "long", mult * h_atr, rr))
                # Limit at m_ema8/low on capitulation
                m2 = (h_adx >= adx_min) & (h_di < 0) & (h_rsi < 35) & (atr_p >= 30)
                res.append(eval_cfg(df, filters, "L_Cap", f"cap_lim21_adx{adx_min}_h{mult}_r{rr}", m2 & (close > df["m_ema21"].to_numpy()), "long", mult * h_atr, rr, limit_arr=df["m_ema21"].to_numpy(), pto=120))

    # L_MicroBull: BTC-style micro pullback limit in 1h bullish_stack (with m_atr stops)
    h_bull = (df["h_align"].to_numpy() == "bullish_stack")
    for mult in (2.5, 3.5, 4.5):
        for rr in (2.0, 3.0, 4.0):
            m = h_bull & (close > df["m_ema55"].to_numpy()) & (close > df["m_ema21"].to_numpy()) & (m_rsi < 50) & (atr_p >= 40)
            res.append(eval_cfg(df, filters, "L_MicroBull", f"bull_m_lim21_m{mult}_r{rr}", m, "long", mult * m_atr, rr, limit_arr=df["m_ema21"].to_numpy(), pto=120))

    # L_London: London morning dip/momentum (06:00-12:00 UTC)
    lon = (hour >= 6) & (hour < 12)
    for mult in (1.5, 2.0):
        for rr in (2.0, 3.0):
            m1 = lon & (low <= df["pd_val"].to_numpy() + 0.5 * m_atr) & (close > df["pd_val"].to_numpy()) & (atr_p >= 30)
            res.append(eval_cfg(df, filters, "L_London", f"lon_pdval_h{mult}_r{rr}", m1, "long", mult * h_atr, rr))
            m2 = lon & (h_di > 0) & (m_rsi < 40) & (clv > 0.3) & (atr_p >= 30)
            res.append(eval_cfg(df, filters, "L_London", f"lon_pb_h{mult}_r{rr}", m2, "long", mult * h_atr, rr))

    # ========= SHORT HYPOTHESES =========
    # S_SessionSweep: London/NY Session Upper-Value Rejection (pd_vah / pd_high / h_vah)
    sess_windows = [
        ("ny12_17", (hour >= 12) & (hour < 17)),
        ("lon_ny07_17", (hour >= 7) & (hour < 17)),
        ("ny12_20", (hour >= 12) & (hour < 20)),
        ("all_24h", np.ones(len(df), dtype=bool)),
    ]
    for sname, smask in sess_windows:
        for mult in (1.5, 2.0, 2.5):
            for rr in (2.0, 2.5, 3.0):
                # Rejection at Prior Day VAH
                m_pdvah = smask & (high >= df["pd_vah"].to_numpy() - 0.5 * m_atr) & (close < df["pd_vah"].to_numpy()) & (atr_p >= 40)
                res.append(eval_cfg(df, filters, "S_SessSweep", f"{sname}_pdvah_h{mult}_r{rr}", m_pdvah, "short", mult * h_atr, rr))
                # Rejection at Prior Day High
                m_pdhi = smask & (high >= df["pd_high"].to_numpy() - 0.5 * m_atr) & (close < df["pd_high"].to_numpy()) & (atr_p >= 40)
                res.append(eval_cfg(df, filters, "S_SessSweep", f"{sname}_pdhi_h{mult}_r{rr}", m_pdhi, "short", mult * h_atr, rr))
                # Rejection at 1h Macro VAH
                m_hvah = smask & (high >= df["h_vah"].to_numpy() - 0.5 * m_atr) & (close < df["h_vah"].to_numpy()) & (atr_p >= 40)
                res.append(eval_cfg(df, filters, "S_SessSweep", f"{sname}_hvah_h{mult}_r{rr}", m_hvah, "short", mult * h_atr, rr))
                # Limit sell at pd_vah when close just below pd_vah (within 0.5 h_atr)
                m_lim = smask & (close < df["pd_vah"].to_numpy()) & (close >= df["pd_vah"].to_numpy() - 0.5 * h_atr) & (atr_p >= 40)
                res.append(eval_cfg(df, filters, "S_SessSweep", f"{sname}_pdvah_lim_h{mult}_r{rr}", m_lim, "short", mult * h_atr, rr, limit_arr=df["pd_vah"].to_numpy(), pto=120))

    # S_WeakRegime: Low-ADX breakdown / rejection (h_adx < 25)
    for adx_max in (22, 25):
        for mult in (1.5, 2.0, 2.5):
            for rr in (2.0, 2.5, 3.0):
                # Limit at m_ema21 in weak ADX + bear stack
                m1 = (h_adx < adx_max) & (df["h_align"].to_numpy() == "bearish_stack") & (close < df["m_ema21"].to_numpy()) & (atr_p >= 40)
                res.append(eval_cfg(df, filters, "S_Weak", f"weak{adx_max}_lim21_h{mult}_r{rr}", m1, "short", mult * h_atr, rr, limit_arr=df["m_ema21"].to_numpy(), pto=120))
                # Market rejection at m_ema55/h_vah in weak ADX
                m2 = (h_adx < adx_max) & (high >= df["h_vah"].to_numpy() - 0.5 * m_atr) & (close < df["h_vah"].to_numpy()) & (atr_p >= 40)
                res.append(eval_cfg(df, filters, "S_Weak", f"weak{adx_max}_hvah_h{mult}_r{rr}", m2, "short", mult * h_atr, rr))

    rdf = pd.DataFrame(res)
    rdf = rdf[rdf["n"] > 0].sort_values(["boot_p05", "net_r"], ascending=False)
    cols = ["family", "name", "n", "net_r", "avg_r", "win", "pf", "dd", "boot_p05", "q_ratio", "tp_fail", "avg_hold_h", "q_str"]

    print("=== TOP 15 LONG (NO-TIMEOUT, AFTER INTEREST) ===")
    print(rdf[rdf["side"] == "long"].head(15)[cols].to_string(index=False))

    print("\n=== TOP 25 SHORT (NO-TIMEOUT, AFTER INTEREST) ===")
    print(rdf[rdf["side"] == "short"].head(25)[cols].to_string(index=False))

    # Filter specifically for n >= 30 & boot_p05 > 0
    passers = rdf[(rdf["n"] >= 30) & (rdf["boot_p05"] > 0) & (rdf["q_ratio"] >= 0.5) & (rdf["tp_fail"] == 0)]
    print(f"\n=== CANDIDATES CLEARING n>=30 & boot_p05>0 & q>=0.5 & tp_fail==0: {len(passers)} ===")
    if len(passers):
        print(passers[cols].to_string(index=False))


if __name__ == "__main__":
    main()
