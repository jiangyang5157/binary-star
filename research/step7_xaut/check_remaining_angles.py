#!/usr/bin/env python3
"""Check remaining XAUT angles: limit-retest VAH, 1h confirmation, and ADX-regime setups."""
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
    s.update({"name": name, "side": side, "raw": int(m.sum())})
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
    h_adx = df["h_adx"].to_numpy()
    h_di = (df["h_plus_di"] - df["h_minus_di"]).to_numpy()
    m_rsi = df["m_rsi14"].to_numpy()

    res = []

    # Angle A1: Limit-retest at pd_vah / h_vah after rejection (within NY 12-17 or London+NY 07-17 or 24h)
    ny = (hour >= 12) & (hour < 17)
    lon_ny = (hour >= 7) & (hour < 17)
    rej_pd = (high >= df["pd_vah"].to_numpy() - 0.25 * m_atr) & (close < df["pd_vah"].to_numpy())
    rej_h = (high >= df["h_vah"].to_numpy() - 0.25 * m_atr) & (close < df["h_vah"].to_numpy())
    for sname, smask in [("ny", ny), ("lonny", lon_ny), ("24h", np.ones(len(df), dtype=bool))]:
        for mult in (1.5, 2.0):
            for rr in (2.0, 2.5, 3.0):
                res.append(eval_cfg(df, filters, f"lim_pdvah_{sname}_h{mult}_r{rr}",
                    smask & rej_pd & (atr_p >= 30), "short", mult * h_atr, rr,
                    limit_arr=df["pd_vah"].to_numpy(), pto=120))
                res.append(eval_cfg(df, filters, f"lim_hvah_{sname}_h{mult}_r{rr}",
                    smask & rej_h & (atr_p >= 30), "short", mult * h_atr, rr,
                    limit_arr=df["h_vah"].to_numpy(), pto=120))

    # Angle A2: 1h candle rejection at pd_vah / h_vah (sampled on 1h bar closes, hour%1==0 i.e. minute==45)
    dt = pd.to_datetime(df["ts"], unit="ms", utc=True)
    is_1h_close = (dt.dt.minute == 45).to_numpy()
    h_high = df["h_high"].to_numpy(); h_close = df["h_close"].to_numpy()
    h_rej_pd = is_1h_close & (h_high >= df["pd_vah"].to_numpy() - 0.25 * h_atr) & (h_close < df["pd_vah"].to_numpy())
    h_rej_h = is_1h_close & (h_high >= df["h_vah"].to_numpy() - 0.25 * h_atr) & (h_close < df["h_vah"].to_numpy())
    for mult in (1.5, 2.0, 2.5):
        for rr in (2.0, 2.5, 3.0):
            res.append(eval_cfg(df, filters, f"1h_pdvah_ny_h{mult}_r{rr}", ny & h_rej_pd & (atr_p >= 30), "short", mult * h_atr, rr))
            res.append(eval_cfg(df, filters, f"1h_pdvah_24h_h{mult}_r{rr}", h_rej_pd & (atr_p >= 30), "short", mult * h_atr, rr))
            res.append(eval_cfg(df, filters, f"1h_hvah_24h_h{mult}_r{rr}", h_rej_h & (atr_p >= 30), "short", mult * h_atr, rr))

    # Angle C1: Weak ADX (<25) + upper VWAP24 / EMA55 / VAH fade Short (both market & limit)
    weak = (h_adx < 25) & (atr_p >= 40)
    for mult in (1.5, 2.0, 2.5):
        for rr in (2.0, 2.5, 3.0):
            # Overextended above VWAP24 in weak ADX -> fade back
            m_vw = weak & (df["m_vwap24_dist_atr"].to_numpy() >= 1.5) & (clv < -0.2)
            res.append(eval_cfg(df, filters, f"weak_vwap_S_h{mult}_r{rr}", m_vw, "short", mult * h_atr, rr))
            # Bearish DI + weak ADX + pullback limit at m_ema21 (using h_atr instead of m_atr)
            m_e21 = weak & (h_di < 0) & (close < df["m_ema21"].to_numpy()) & (close < df["m_ema55"].to_numpy())
            res.append(eval_cfg(df, filters, f"weak_lim21_S_h{mult}_r{rr}", m_e21, "short", mult * h_atr, rr,
                                limit_arr=df["m_ema21"].to_numpy(), pto=120))
            # NY session + h_adx < 28 + upper value/pd_vah rejection
            m_ny_w = ny & (h_adx < 28) & rej_pd & (atr_p >= 30)
            res.append(eval_cfg(df, filters, f"ny_weak28_pdvah_h{mult}_r{rr}", m_ny_w, "short", mult * h_atr, rr))

    # Angle C2: Long — Extreme Capitulation + VWAP/VAL reclaim OR Limit buy at dip
    for adx_min in (30, 35, 40):
        for mult in (2.0, 2.5):
            for rr in (1.5, 2.0):
                # Sharp drop + reclaim of VWAP6 or EMA8
                m_l1 = (h_adx >= adx_min) & (h_di < 0) & (df["m_vwap6_dist_atr"].to_numpy() > 0) & (df["m_vwap24_dist_atr"].to_numpy() < -1.0) & (atr_p >= 30)
                res.append(eval_cfg(df, filters, f"cap_vwap6_L_adx{adx_min}_h{mult}_r{rr}", m_l1, "long", mult * h_atr, rr))
                # Macro VAL reclaim ONLY when h_adx >= 30 (filtering out weak-ADX bleed!)
                m_l2 = (h_adx >= adx_min) & (low <= df["h_val"].to_numpy() + 0.5 * m_atr) & (close > df["h_val"].to_numpy()) & (atr_p >= 30)
                res.append(eval_cfg(df, filters, f"val_adx{adx_min}_L_h{mult}_r{rr}", m_l2, "long", mult * h_atr, rr))

    # Angle B: London/NY time-of-day momentum/reversion
    # 06:00 UTC long open when h_di > 0 vs 13:00 UTC short when h_di < 0
    for mult in (1.5, 2.0):
        for rr in (1.5, 2.0, 2.5):
            m_06 = (hour == 6) & is_1h_close & (h_di > 0) & (atr_p >= 30)
            res.append(eval_cfg(df, filters, f"h06_bull_L_h{mult}_r{rr}", m_06, "long", mult * h_atr, rr))
            m_13 = (hour == 13) & is_1h_close & (h_di < 0) & (atr_p >= 40)
            res.append(eval_cfg(df, filters, f"h13_bear_S_h{mult}_r{rr}", m_13, "short", mult * h_atr, rr))

    rdf = pd.DataFrame(res)
    rdf = rdf[rdf["n"] > 0].sort_values(["boot_p05", "net_r"], ascending=False)
    cols = ["name", "side", "n", "net_r", "avg_r", "win", "pf", "dd", "boot_p05", "q_ratio", "tp_fail", "avg_hold_h", "q_str"]

    p = rdf[(rdf["n"] >= 30) & (rdf["boot_p05"] > 0) & (rdf["q_ratio"] >= 0.5) & (rdf["tp_fail"] == 0)]
    print(f"=== PASSING ALL GATE CRITERIA (n>=30, boot_p05>0, q>=0.5, tp_fail==0): {len(p)} ===")
    if len(p):
        print(p[cols].to_string(index=False))

    print("\n=== TOP 15 LONG ===")
    print(rdf[rdf["side"] == "long"].head(15)[cols].to_string(index=False))

    print("\n=== TOP 25 SHORT ===")
    print(rdf[rdf["side"] == "short"].head(25)[cols].to_string(index=False))


if __name__ == "__main__":
    main()
