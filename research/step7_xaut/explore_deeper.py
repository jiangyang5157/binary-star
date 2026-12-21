#!/usr/bin/env python3
"""Deep inspection of XAUT h_adx, m_va_width_atr, exhaustion, and swing-horizon setups."""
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
    df["ret_24h_bp"] = (df["m_close"] / df["m_close"].shift(96) - 1.0) * 10000.0
    df["ret_72h_bp"] = (df["m_close"] / df["m_close"].shift(288) - 1.0) * 10000.0
    df["fwd_24h_bp"] = (df["m_close"].shift(-96) / df["e_open"] - 1.0) * 10000.0
    df["fwd_48h_bp"] = (df["m_close"].shift(-192) / df["e_open"] - 1.0) * 10000.0
    df["fwd_72h_bp"] = (df["m_close"].shift(-288) / df["e_open"] - 1.0) * 10000.0

    # 1. Inspect h_adx x direction
    print("=== 1. h_adx x h_di_diff (DIRECTIONAL 48h/72h BP) ===")
    df["adx_bin"] = pd.cut(df["h_adx"], bins=[0, 20, 30, 45, 100], labels=["<20", "20-30", "30-45", "45+"])
    df["dir_bin"] = np.where(df["h_di_diff"] > 0, "bull_DI", "bear_DI")
    g = df.groupby(["adx_bin", "dir_bin"], observed=True).agg(
        n=("fwd_48h_bp", "count"),
        ret72_prior=("ret_72h_bp", "mean"),
        fwd24=("fwd_24h_bp", "mean"),
        fwd48=("fwd_48h_bp", "mean"),
        fwd72=("fwd_72h_bp", "mean"),
        h_atr_pct=("h_atr_pct", "median"),
    )
    print(g.round(2).to_string())

    # 2. Inspect m_va_width_atr x h_align
    print("\n=== 2. m_va_width_atr x h_align (48h BP) ===")
    df["va_bin"] = pd.qcut(df["m_va_width_atr"], 4, labels=["VA_Q1(tight)", "VA_Q2", "VA_Q3", "VA_Q4(wide)"])
    g2 = df.groupby(["va_bin", "h_align"], observed=True).agg(
        n=("fwd_48h_bp", "count"),
        fwd24=("fwd_24h_bp", "mean"),
        fwd48=("fwd_48h_bp", "mean"),
        m_atr_pct=("m_atr_pct", "median"),
    )
    print(g2.round(2).to_string())

    # 3. Test targeted Long & Short swing setups (1h ATR stops 2.5 - 4.0, targets 2.0 - 4.0R)
    h_atr = df["h_atr"].to_numpy()
    m_atr = df["m_atr"].to_numpy()
    close = df["m_close"].to_numpy()
    high = df["m_high"].to_numpy()
    low = df["m_low"].to_numpy()
    h_adx = df["h_adx"].to_numpy()
    h_di = df["h_di_diff"].to_numpy()
    h_rsi = df["h_rsi14"].to_numpy()
    m_rsi = df["m_rsi14"].to_numpy()
    va_w = df["m_va_width_atr"].to_numpy()
    atr_p = df["m_atr_percentile"].to_numpy()
    h_atr_p = df["h_atr_percentile"].to_numpy()
    h_cvd = df["h_cvd_ratio24"].to_numpy()
    ls_z = df["ls_z_72h"].to_numpy()
    fr_z = df["fr_z_30"].to_numpy()
    oi_z = df["oi_z_72h"].to_numpy()
    ret72 = df["ret_72h_bp"].to_numpy()
    ret24 = df["ret_24h_bp"].to_numpy()

    res = []

    # --- LONG HYPOTHESES ---
    # L1: Capitulation / Extreme Oversold Bounce (high h_adx + bear_DI or deep 72h selloff + micro stabilization)
    for adx_min in (30, 35, 40):
        for mult in (2.5, 3.5):
            for rr in (2.0, 3.0, 4.0):
                # L1a: Bearish exhaustion bounce (high ADX, bear DI or RSI<35, close > EMA8 or bullish candle)
                m = (h_adx >= adx_min) & (h_di < 0) & (h_rsi < 40) & (close > df["m_ema21"].to_numpy()) & (atr_p >= 30)
                res.append(eval_cfg(df, filters, "L1_CapBounce", f"cap_adx{adx_min}_h{mult}_r{rr}", m, "long", mult * h_atr, rr))
                # L1b: Deep 72h drop + micro VWAP/EMA reclaim
                m2 = (ret72 <= -300) & (h_rsi < 35) & (close > df["m_ema21"].to_numpy()) & (df["m_clv"].to_numpy() > 0.2) & (atr_p >= 30)
                res.append(eval_cfg(df, filters, "L1_CapBounce", f"drop72_adx{adx_min}_h{mult}_r{rr}", m2, "long", mult * h_atr, rr))

    # L2: Bullish High-ADX Trend Continuation / Pullback (h_adx >= 25, h_di > 0)
    for mult in (2.0, 3.0, 4.0):
        for rr in (2.0, 3.0, 4.0):
            # Pullback to m_ema21 limit
            m = (h_adx >= 25) & (h_di > 0) & (df["h_ema21"].to_numpy() > df["h_ema55"].to_numpy()) & (close > df["m_ema21"].to_numpy()) & (m_rsi < 50) & (atr_p >= 30)
            res.append(eval_cfg(df, filters, "L2_BullTrend", f"bull_lim21_h{mult}_r{rr}", m, "long", mult * h_atr, rr, limit_arr=df["m_ema21"].to_numpy(), pto=180))
            # Pullback to h_ema21 limit
            m2 = (h_adx >= 25) & (h_di > 0) & (close > df["h_ema21"].to_numpy()) & (atr_p >= 30)
            res.append(eval_cfg(df, filters, "L2_BullTrend", f"bull_hlim21_h{mult}_r{rr}", m2, "long", mult * h_atr, rr, limit_arr=df["h_ema21"].to_numpy(), pto=240))
            # High VA width + bull DI
            m3 = (va_w >= 4.0) & (h_di > 0) & (close > df["m_ema55"].to_numpy()) & (atr_p >= 30)
            res.append(eval_cfg(df, filters, "L2_BullTrend", f"vaw_bull_h{mult}_r{rr}", m3, "long", mult * h_atr, rr))

    # L3: Macro Below-VAL Reclaim with 1h-ATR stop (check if 1h-ATR stop beats 5*m_atr on no-timeout!)
    for mult in (2.5, 3.5):
        for rr in (2.0, 3.0, 4.0):
            m = (low <= df["h_val"].to_numpy() + 0.5 * m_atr) & (close > df["h_val"].to_numpy()) & (close < df["h_vah"].to_numpy()) & (atr_p >= 30)
            res.append(eval_cfg(df, filters, "L3_VAL", f"val_1hatr_h{mult}_r{rr}", m, "long", mult * h_atr, rr))
            # With h_adx >= 25 or trending
            res.append(eval_cfg(df, filters, "L3_VAL", f"val_adx25_h{mult}_r{rr}", m & (h_adx >= 25), "long", mult * h_atr, rr))

    # --- SHORT HYPOTHESES ---
    # S1: Weak-ADX Bearish Drift / Breakdown / VAH Rejection (from our diagnostic: ADX<25 bleeds -76.6bp/48h!)
    for mult in (2.0, 3.0, 4.0):
        for rr in (2.0, 3.0, 4.0):
            # S1a: Weak ADX + VAH / upper VA rejection (wider touch tolerance)
            m = (h_adx < 25) & (high >= df["h_vah"].to_numpy() - 0.5 * m_atr) & (close < df["h_vah"].to_numpy()) & (atr_p >= 40)
            res.append(eval_cfg(df, filters, "S1_WeakShort", f"weak_vah_h{mult}_r{rr}", m, "short", mult * h_atr, rr))
            # S1b: Weak ADX + bearish micro breakdown (close < m_ema21 & < m_ema55 & m_va_width tight)
            m2 = (h_adx < 22) & (df["h_align"].to_numpy() == "bearish_stack") & (close < df["m_ema21"].to_numpy()) & (atr_p >= 40)
            res.append(eval_cfg(df, filters, "S1_WeakShort", f"weak_bear_lim_h{mult}_r{rr}", m2, "short", mult * h_atr, rr, limit_arr=df["m_ema21"].to_numpy(), pto=180))
            # S1c: Bearish stack + tight micro VA (Q1 va_width = -50bp/48h!) + breakdown
            m3 = (va_w <= 2.5) & (close < df["m_ema21"].to_numpy()) & (close < df["m_ema55"].to_numpy()) & (df["h_align"].to_numpy() != "bullish_stack") & (atr_p >= 40)
            res.append(eval_cfg(df, filters, "S1_WeakShort", f"tightva_dn_h{mult}_r{rr}", m3, "short", mult * h_atr, rr))
            # S1d: Negative 1h CVD + weak/bear macro + pullback limit
            m4 = (h_cvd < -0.15) & (h_di < 0) & (close < df["m_ema21"].to_numpy()) & (atr_p >= 40)
            res.append(eval_cfg(df, filters, "S1_WeakShort", f"negcvd_lim_h{mult}_r{rr}", m4, "short", mult * h_atr, rr, limit_arr=df["m_ema21"].to_numpy(), pto=180))

    # S2: NY Session Bearish Drift / Overbought Fade in NY hours (NY = -9.64bp/day!)
    ny_open = ((df["hour"] >= 12) & (df["hour"] < 17)).to_numpy()
    for mult in (2.0, 3.0):
        for rr in (2.0, 3.0, 4.0):
            # S2a: NY session fade when extended above VWAP24 or RSI > 60 in bear macro
            m = ny_open & (df["h_ema21"].to_numpy() < df["h_ema55"].to_numpy()) & (m_rsi > 55) & (df["m_clv"].to_numpy() < -0.2) & (atr_p >= 40)
            res.append(eval_cfg(df, filters, "S2_NYShort", f"ny_bear_pb_h{mult}_r{rr}", m, "short", mult * h_atr, rr))
            # S2b: NY session VAH/PD-high rejection
            m2 = ny_open & (high >= df["pd_vah"].to_numpy() - 0.5 * m_atr) & (close < df["pd_vah"].to_numpy()) & (atr_p >= 40)
            res.append(eval_cfg(df, filters, "S2_NYShort", f"ny_pdvah_h{mult}_r{rr}", m2, "short", mult * h_atr, rr))

    # S3: Trend Pullback Short with ATR 50-75 cap? Or 1h-ATR stop + Limit at 1h EMA21 / micro EMA55
    for mult in (2.0, 3.0, 4.0):
        for rr in (2.0, 3.0, 4.0):
            m = (df["h_align"].to_numpy() == "bearish_stack") & (close < df["m_ema55"].to_numpy()) & (atr_p >= 50)
            res.append(eval_cfg(df, filters, "S3_Trend1h", f"lim_m55_h{mult}_r{rr}", m, "short", mult * h_atr, rr, limit_arr=df["m_ema55"].to_numpy(), pto=240))
            res.append(eval_cfg(df, filters, "S3_Trend1h", f"lim_h21_h{mult}_r{rr}", m & (close < df["h_ema21"].to_numpy()), "short", mult * h_atr, rr, limit_arr=df["h_ema21"].to_numpy(), pto=240))

    rdf = pd.DataFrame(res)
    rdf = rdf[rdf["n"] > 0].sort_values(["boot_p05", "net_r"], ascending=False)
    cols = ["family", "name", "n", "net_r", "avg_r", "win", "pf", "dd", "boot_p05", "q_ratio", "tp_fail", "avg_hold_h", "q_str"]

    print("\n=== TOP 15 LONG (NO-TIMEOUT, AFTER 10% APR INTEREST) ===")
    print(rdf[rdf["side"] == "long"].head(15)[cols].to_string(index=False))

    print("\n=== TOP 15 SHORT (NO-TIMEOUT, AFTER 10% APR INTEREST) ===")
    print(rdf[rdf["side"] == "short"].head(15)[cols].to_string(index=False))


if __name__ == "__main__":
    main()
