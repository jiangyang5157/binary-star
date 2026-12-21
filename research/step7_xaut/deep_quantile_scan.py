#!/usr/bin/env python3
"""Quantile forward-return scan (in basis points) vs the 15bp round-trip fee hurdle."""
from __future__ import annotations

import numpy as np
import pandas as pd

from lab_v2 import load_xaut_universe


def quantile_table(df: pd.DataFrame, col: str, horizon_bars: int = 64, label: str = "16h") -> None:
    s = pd.to_numeric(df[col], errors="coerce")
    fwd = (df["m_close"].shift(-horizon_bars) / df["e_open"] - 1.0) * 10000.0
    sub = pd.DataFrame({"x": s, "fwd_bp": fwd, "ts": df["ts"]}).dropna()
    if len(sub) < 500 or sub["x"].nunique() < 10:
        return
    try:
        sub["q"] = pd.qcut(sub["x"], 5, labels=["Q1(low)", "Q2", "Q3", "Q4", "Q5(high)"], duplicates="drop")
    except Exception:
        return
    mid = len(sub) // 2
    sub["half"] = np.where(np.arange(len(sub)) < mid, "early", "late")
    g = sub.groupby("q", observed=True)["fwd_bp"].agg(["count", "mean", "median"])
    g_e = sub[sub["half"] == "early"].groupby("q", observed=True)["fwd_bp"].mean()
    g_l = sub[sub["half"] == "late"].groupby("q", observed=True)["fwd_bp"].mean()
    g["early_bp"] = g_e
    g["late_bp"] = g_l
    spread = g["mean"].iloc[-1] - g["mean"].iloc[0]
    if abs(spread) < 12 and max(abs(g["mean"].max()), abs(g["mean"].min())) < 18:
        return
    print(f"\n[{col}] -> fwd {label} (round-trip fee = 15bp):")
    print(g.round(2).to_string())


def main() -> None:
    df, _ = load_xaut_universe()
    # Resample/build 4h swing features from 1h/15m causally
    df["h_ema21_dist"] = df["h_ema21_dist_atr"]
    df["h_ema55_dist"] = df["h_ema55_dist_atr"]
    df["h_di_diff"] = df["h_plus_di"] - df["h_minus_di"]
    df["m_di_diff"] = df["m_plus_di"] - df["m_minus_di"]
    df["h_va_pos"] = (df["m_close"] - df["h_val"]) / (df["h_vah"] - df["h_val"]).replace(0, np.nan)
    df["pd_va_pos"] = (df["m_close"] - df["pd_val"]) / (df["pd_vah"] - df["pd_val"]).replace(0, np.nan)
    df["ret_4h_bp"] = (df["m_close"] / df["m_close"].shift(16) - 1.0) * 10000.0
    df["ret_24h_bp"] = (df["m_close"] / df["m_close"].shift(96) - 10000.0 / 10000.0) * 10000.0
    df["ret_24h_bp"] = (df["m_close"] / df["m_close"].shift(96) - 1.0) * 10000.0
    df["ret_72h_bp"] = (df["m_close"] / df["m_close"].shift(288) - 1.0) * 10000.0

    # Sample every 4 bars (1h grid) to avoid excessive autocorrelation when printing
    df1h = df.iloc[::4].reset_index(drop=True)
    features = [
        "m_va_width_atr", "h_va_width_atr", "h_adx", "h_di_diff", "h_rsi14",
        "h_ema21_dist", "h_ema55_dist", "h_ema200_dist_atr", "h_ema55_slope",
        "h_va_pos", "pd_va_pos", "h_dist_poc_atr", "m_vwap24_dist_atr", "h_vwap24_dist_atr",
        "m_atr_percentile", "h_atr_percentile", "h_cvd_ratio24", "m_cvd_ratio24",
        "oi_z_72h", "ls_z_72h", "fr_z_30", "ret_4h_bp", "ret_24h_bp", "ret_72h_bp",
    ]
    print("=== 16H FORWARD RETURN QUANTILES (15bp fee hurdle) ===")
    for f in features:
        quantile_table(df, f, horizon_bars=64, label="16h")
    print("\n=== 48H FORWARD RETURN QUANTILES (15bp fee hurdle) ===")
    for f in features:
        quantile_table(df, f, horizon_bars=192, label="48h")


if __name__ == "__main__":
    main()
