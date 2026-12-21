#!/usr/bin/env python3
"""Screen 6 hypothesis families for XAUT Long & Short under strict no-timeout + gate metrics."""
from __future__ import annotations

import numpy as np
import pandas as pd

from lab_v2 import load_xaut_universe, score_trades, simulate_fast


def eval_cfg(df, filters, family, name, mask, side, sl_dist, target_r, limit_arr=None, pto=120):
    m = np.asarray(mask, dtype=bool)
    if limit_arr is None:
        ref = df["e_open"].to_numpy()
    else:
        ref = np.asarray(limit_arr, dtype=float)
    rd = np.asarray(sl_dist, dtype=float)
    if side == "long":
        sl = ref - rd
        tp = ref + target_r * rd
    else:
        sl = ref + rd
        tp = ref - target_r * rd
    tr = simulate_fast(df, m, side, sl, tp, limit_arr=limit_arr, pto_min=pto, timeout_bars=None)
    s = score_trades(tr, filters)
    s.update({"family": family, "name": name, "side": side, "raw_signals": int(m.sum())})
    return s


def main() -> None:
    df, filters = load_xaut_universe()
    # Add BTC returns for Family 6
    btc = pd.read_json("data/live_fut_15m/BTCUSDT/history/15m.jsonl", lines=True)
    btc["ts"] = btc["open_time"].astype("int64")
    btc = btc.sort_values("ts").drop_duplicates("ts")
    btc["btc_ret_4h"] = btc["close"].pct_change(16) * 100.0
    btc["btc_ret_24h"] = btc["close"].pct_change(96) * 100.0
    df = df.merge(btc[["ts", "btc_ret_4h", "btc_ret_24h"]], on="ts", how="left")
    df["xaut_ret_24h"] = df["m_close"].pct_change(96) * 100.0
    df["rel_btc_24h"] = df["xaut_ret_24h"] - df["btc_ret_24h"]

    m_atr = df["m_atr"].to_numpy()
    h_atr = df["h_atr"].to_numpy()
    close = df["m_close"].to_numpy()
    high = df["m_high"].to_numpy()
    low = df["m_low"].to_numpy()
    atr_ok40 = (df["m_atr_percentile"] >= 40).to_numpy()
    atr_ok50 = (df["m_atr_percentile"] >= 50).to_numpy()

    results = []

    # --- FAMILY 1: Gold Session Mechanics (Asian Range Breakout & Sweep Fade) ---
    lon_ny = ((df["hour"] >= 7) & (df["hour"] < 17)).to_numpy()
    asia_hi = df["asia_hi"].to_numpy(); asia_lo = df["asia_lo"].to_numpy()
    for rr in (2.0, 3.0, 4.0):
        for mult in (1.5, 2.0):
            # 1a: Asian range breakout
            results.append(eval_cfg(df, filters, "F1_Session", f"asia_bo_L_h{mult}_r{rr}",
                lon_ny & atr_ok40 & (close > asia_hi) & (df["m_vol_ratio"].to_numpy() >= 1.2),
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F1_Session", f"asia_bo_S_h{mult}_r{rr}",
                lon_ny & atr_ok40 & (close < asia_lo) & (df["m_vol_ratio"].to_numpy() >= 1.2),
                "short", mult * h_atr, rr))
            # 1b: Asian range fakeout / liquidity sweep reversal
            results.append(eval_cfg(df, filters, "F1_Session", f"asia_sweep_L_h{mult}_r{rr}",
                lon_ny & atr_ok40 & (low < asia_lo) & (close > asia_lo),
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F1_Session", f"asia_sweep_S_h{mult}_r{rr}",
                lon_ny & atr_ok40 & (high > asia_hi) & (close < asia_hi),
                "short", mult * h_atr, rr))

    # --- FAMILY 2: Exhaustion & Mean-Reversion (VWAP / RSI / Prior Day / 1h VA) ---
    for rr in (2.0, 3.0, 4.0):
        for mult in (1.5, 2.0):
            # 2a: RSI extreme + rejection wick/CLV
            results.append(eval_cfg(df, filters, "F2_MR", f"rsi_rev_L_h{mult}_r{rr}",
                atr_ok40 & (df["m_rsi14"].to_numpy() < 30) & (df["m_clv"].to_numpy() > 0.4),
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F2_MR", f"rsi_rev_S_h{mult}_r{rr}",
                atr_ok40 & (df["m_rsi14"].to_numpy() > 70) & (df["m_clv"].to_numpy() < -0.4),
                "short", mult * h_atr, rr))
            # 2b: VWAP24 extreme fade
            results.append(eval_cfg(df, filters, "F2_MR", f"vwap24_fade_L_h{mult}_r{rr}",
                atr_ok40 & (df["m_vwap24_dist_atr"].to_numpy() <= -2.0) & (df["m_clv"].to_numpy() > 0.2),
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F2_MR", f"vwap24_fade_S_h{mult}_r{rr}",
                atr_ok40 & (df["m_vwap24_dist_atr"].to_numpy() >= 2.0) & (df["m_clv"].to_numpy() < -0.2),
                "short", mult * h_atr, rr))
            # 2c: Prior-day high/low sweep reclaim
            results.append(eval_cfg(df, filters, "F2_MR", f"pd_sweep_L_h{mult}_r{rr}",
                atr_ok40 & (low < df["pd_low"].to_numpy()) & (close > df["pd_low"].to_numpy()),
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F2_MR", f"pd_sweep_S_h{mult}_r{rr}",
                atr_ok40 & (high > df["pd_high"].to_numpy()) & (close < df["pd_high"].to_numpy()),
                "short", mult * h_atr, rr))
            # 2d: 1h VP boundary fade in non-trending macro
            weak_h = (df["h_adx"].to_numpy() < 25)
            results.append(eval_cfg(df, filters, "F2_MR", f"vp_weak_L_h{mult}_r{rr}",
                atr_ok40 & weak_h & (low <= df["h_val"].to_numpy()) & (close > df["h_val"].to_numpy()),
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F2_MR", f"vp_weak_S_h{mult}_r{rr}",
                atr_ok40 & weak_h & (high >= df["h_vah"].to_numpy()) & (close < df["h_vah"].to_numpy()),
                "short", mult * h_atr, rr))

    # --- FAMILY 3: 1h-ATR Trend Continuation & Pullback (Market & Limit) ---
    h_up = (df["h_ema21"].to_numpy() > df["h_ema55"].to_numpy()) & (df["h_close"].to_numpy() > df["h_ema55"].to_numpy())
    h_dn = (df["h_ema21"].to_numpy() < df["h_ema55"].to_numpy()) & (df["h_close"].to_numpy() < df["h_ema55"].to_numpy())
    h_bull = (df["h_align"].to_numpy() == "bullish_stack")
    h_bear = (df["h_align"].to_numpy() == "bearish_stack")
    for rr in (2.5, 3.5, 5.0):
        for mult in (1.5, 2.0):
            # 3a: Market pullback bounce (15m RSI dip + close > EMA21)
            results.append(eval_cfg(df, filters, "F3_Trend", f"mkt_pb_L_h{mult}_r{rr}",
                atr_ok40 & h_up & (df["m_rsi14"].to_numpy() < 45) & (close > df["m_ema55"].to_numpy()) & (df["m_clv"].to_numpy() > 0.3),
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F3_Trend", f"mkt_pb_S_h{mult}_r{rr}",
                atr_ok40 & h_dn & (df["m_rsi14"].to_numpy() > 55) & (close < df["m_ema55"].to_numpy()) & (df["m_clv"].to_numpy() < -0.3),
                "short", mult * h_atr, rr))
            # 3b: Limit pullback at EMA21 with 1h-ATR stop (shorter hold, lower feeR!)
            results.append(eval_cfg(df, filters, "F3_Trend", f"lim21_pb_L_h{mult}_r{rr}",
                atr_ok40 & h_bull & (close > df["m_ema21"].to_numpy()) & (df["m_rsi14"].to_numpy() < 55),
                "long", mult * h_atr, rr, limit_arr=df["m_ema21"].to_numpy(), pto=120))
            results.append(eval_cfg(df, filters, "F3_Trend", f"lim21_pb_S_h{mult}_r{rr}",
                atr_ok40 & h_bear & (close < df["m_ema21"].to_numpy()) & (df["m_rsi14"].to_numpy() > 45),
                "short", mult * h_atr, rr, limit_arr=df["m_ema21"].to_numpy(), pto=120))
            # 3c: Limit pullback at EMA21 without RSI restriction (wider macro dn)
            results.append(eval_cfg(df, filters, "F3_Trend", f"lim21_broad_L_h{mult}_r{rr}",
                atr_ok50 & h_up & (close > df["m_ema21"].to_numpy()) & (close > df["m_ema55"].to_numpy()),
                "long", mult * h_atr, rr, limit_arr=df["m_ema21"].to_numpy(), pto=120))
            results.append(eval_cfg(df, filters, "F3_Trend", f"lim21_broad_S_h{mult}_r{rr}",
                atr_ok50 & h_dn & (close < df["m_ema21"].to_numpy()) & (close < df["m_ema55"].to_numpy()),
                "short", mult * h_atr, rr, limit_arr=df["m_ema21"].to_numpy(), pto=120))

    # --- FAMILY 4: Volatility Compression / Squeeze Breakout ---
    sq = df["f_micro_squeeze"].to_numpy() | (df["h_vol_state"].to_numpy() == "compressing")
    vol_surge = (df["m_vol_ratio"].to_numpy() >= 1.5)
    for rr in (2.5, 3.5):
        for mult in (1.5, 2.0):
            results.append(eval_cfg(df, filters, "F4_Squeeze", f"sq_bo48_L_h{mult}_r{rr}",
                atr_ok40 & (close > df["prev_hi_48"].to_numpy()) & vol_surge & h_up,
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F4_Squeeze", f"sq_bo48_S_h{mult}_r{rr}",
                atr_ok40 & (close < df["prev_lo_48"].to_numpy()) & vol_surge & h_dn,
                "short", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F4_Squeeze", f"sq_bo16_L_h{mult}_r{rr}",
                sq & (close > df["prev_hi_16"].to_numpy()) & vol_surge,
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F4_Squeeze", f"sq_bo16_S_h{mult}_r{rr}",
                sq & (close < df["prev_lo_16"].to_numpy()) & vol_surge,
                "short", mult * h_atr, rr))

    # --- FAMILY 5: Derivatives Positioning / Funding / OI / CVD ---
    ls_z = df["ls_z_72h"].to_numpy(); fr_z = df["fr_z_30"].to_numpy()
    oi_chg = df["oi_chg_24h"].to_numpy(); h_cvd = df["h_cvd_ratio24"].to_numpy()
    for rr in (2.5, 3.5):
        for mult in (1.5, 2.0):
            # 5a: Retail crowded short squeeze Long
            results.append(eval_cfg(df, filters, "F5_Deriv", f"crowd_sq_L_h{mult}_r{rr}",
                atr_ok40 & (ls_z <= -1.0) & (h_cvd > 0.05) & (close > df["m_ema21"].to_numpy()),
                "long", mult * h_atr, rr))
            # 5b: Retail crowded long unwind Short
            results.append(eval_cfg(df, filters, "F5_Deriv", f"crowd_unw_S_h{mult}_r{rr}",
                atr_ok40 & (ls_z >= 1.0) & (h_cvd < -0.05) & (close < df["m_ema21"].to_numpy()),
                "short", mult * h_atr, rr))
            # 5c: Funding extreme reversion
            results.append(eval_cfg(df, filters, "F5_Deriv", f"fr_pos_L_h{mult}_r{rr}",
                atr_ok40 & (fr_z >= 1.0) & (oi_chg > 0) & (close > df["m_ema55"].to_numpy()),
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F5_Deriv", f"fr_neg_S_h{mult}_r{rr}",
                atr_ok40 & (fr_z <= -1.0) & (oi_chg > 0) & (close < df["m_ema55"].to_numpy()),
                "short", mult * h_atr, rr))

    # --- FAMILY 6: Cross-Asset BTC/XAUT Divergence ---
    btc4 = df["btc_ret_4h"].to_numpy(); rel24 = df["rel_btc_24h"].to_numpy()
    for rr in (2.5, 3.5):
        for mult in (1.5, 2.0):
            results.append(eval_cfg(df, filters, "F6_Cross", f"btc_crash_L_h{mult}_r{rr}",
                atr_ok40 & (btc4 <= -2.5) & (df["m_clv"].to_numpy() > 0.2),
                "long", mult * h_atr, rr))
            results.append(eval_cfg(df, filters, "F6_Cross", f"xaut_lag_S_h{mult}_r{rr}",
                atr_ok40 & (rel24 >= 3.0) & (df["m_clv"].to_numpy() < -0.2),
                "short", mult * h_atr, rr))

    res_df = pd.DataFrame(results)
    res_df = res_df[res_df["n"] > 0].sort_values(["boot_p05", "net_r"], ascending=False)

    print(f"Total configs evaluated: {len(results)}, with trades: {len(res_df)}")
    print("\n=== SUMMARY BY FAMILY & SIDE (BEST & POSITIVE COUNT) ===")
    for (fam, side), g in res_df.groupby(["family", "side"]):
        pos = g[g["net_r"] > 0]
        top = g.iloc[0]
        print(f"  {fam:12s} {side:5s}: total={len(g):2d}, net>0={len(pos):2d}, n>=30&net>0={len(pos[pos['n']>=30]):2d} | "
              f"best={top['name']} n={top['n']} net={top['net_r']:+.2f} PF={top['pf']:.2f} boot05={top['boot_p05']:+.3f} q={top['q_ratio']}")

    print("\n=== TOP 20 LONG CANDIDATES (NO-TIMEOUT, AFTER 10% APR INTEREST) ===")
    longs = res_df[res_df["side"] == "long"].head(20)
    cols = ["family", "name", "n", "net_r", "avg_r", "win", "pf", "dd", "boot_p05", "q_ratio", "tp_fail", "avg_hold_h", "q_str"]
    print(longs[cols].to_string(index=False))

    print("\n=== TOP 20 SHORT CANDIDATES (NO-TIMEOUT, AFTER 10% APR INTEREST) ===")
    shorts = res_df[res_df["side"] == "short"].head(20)
    print(shorts[cols].to_string(index=False))


if __name__ == "__main__":
    main()
