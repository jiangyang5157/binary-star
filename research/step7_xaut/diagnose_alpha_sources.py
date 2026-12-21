#!/usr/bin/env python3
"""Stationary alpha-source & microstructure scan for XAUTUSDT (read-only).

Tests:
1. Stationary feature rank-IC vs forward return (bp & normalized by h_atr).
2. Derived positioning (funding_rate, open_interest, long_short_ratio) full-254d IC.
3. Cross-asset (BTC vs XAUT) lead-lag / divergence.
4. Gold intraday session mechanics (Asian range breakout/sweep, London/NY overlap, overnight).
"""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
FEAT = ROOT / "research/step6/data/xaut_features.pkl"
RAW15 = ROOT / "data/live_fut_15m/XAUTUSDT/history/15m.jsonl"
BTC15 = ROOT / "data/live_fut_15m/BTCUSDT/history/15m.jsonl"
DERIVED_DIR = ROOT / "data/live_fut_15m/XAUTUSDT/history/derived"


def load_derived_df() -> pd.DataFrame:
    oi = pd.read_json(DERIVED_DIR / "open_interest.jsonl", lines=True).sort_values("ts").drop_duplicates("ts")
    ls = pd.read_json(DERIVED_DIR / "long_short_ratio.jsonl", lines=True).sort_values("ts").drop_duplicates("ts")
    fr = pd.read_json(DERIVED_DIR / "funding_rate.jsonl", lines=True).sort_values("ts").drop_duplicates("ts")
    # derived ts is exact or hourly; align with merge_asof backward (strictly <= ts, zero lookahead)
    oi["oi_chg_4h"] = oi["open_interest"].pct_change(4)
    oi["oi_chg_24h"] = oi["open_interest"].pct_change(24)
    oi["oi_z_72h"] = (oi["open_interest"] - oi["open_interest"].rolling(72).mean()) / oi["open_interest"].rolling(72).std()
    ls["ls_z_72h"] = (ls["long_short_ratio"] - ls["long_short_ratio"].rolling(72).mean()) / ls["long_short_ratio"].rolling(72).std()
    ls["ls_chg_4h"] = ls["long_short_ratio"].pct_change(4)
    fr["fr_z_30"] = (fr["funding_rate"] - fr["funding_rate"].rolling(30).mean()) / fr["funding_rate"].rolling(30).std()
    return oi, ls, fr


def main() -> None:
    df = pd.read_pickle(FEAT).sort_values("ts").reset_index(drop=True)
    raw = pd.read_json(RAW15, lines=True)
    raw["ts"] = raw["open_time"].astype("int64")
    raw = raw.sort_values("ts").drop_duplicates("ts").reset_index(drop=True)
    raw["ts_dec"] = raw["ts"] - 900_000
    raw = raw.rename(columns={"open": "e_open", "high": "e_high", "low": "e_low", "close": "e_close"})
    df = df.merge(raw[["ts_dec", "e_open", "e_high", "e_low", "e_close"]],
                  left_on="ts", right_on="ts_dec", how="inner").drop(columns=["ts_dec"]).reset_index(drop=True)

    # Stationary derived features via backward merge_asof (bar close = ts + 900_000)
    df["close_ms"] = df["ts"] + 900_000
    oi, ls, fr = load_derived_df()
    df = pd.merge_asof(df, oi[["ts", "open_interest", "oi_chg_4h", "oi_chg_24h", "oi_z_72h"]].rename(columns={"ts": "d_ts"}),
                       left_on="close_ms", right_on="d_ts", direction="backward").drop(columns=["d_ts"])
    df = pd.merge_asof(df, ls[["ts", "long_short_ratio", "ls_z_72h", "ls_chg_4h"]].rename(columns={"ts": "d_ts"}),
                       left_on="close_ms", right_on="d_ts", direction="backward").drop(columns=["d_ts"])
    df = pd.merge_asof(df, fr[["ts", "funding_rate", "fr_z_30"]].rename(columns={"ts": "d_ts"}),
                       left_on="close_ms", right_on="d_ts", direction="backward").drop(columns=["d_ts"])

    # BTC cross-asset stationary returns
    btc = pd.read_json(BTC15, lines=True)
    btc["ts"] = btc["open_time"].astype("int64")
    btc = btc.sort_values("ts").drop_duplicates("ts").reset_index(drop=True)
    btc["btc_ret_1h"] = btc["close"].pct_change(4) * 100.0
    btc["btc_ret_4h"] = btc["close"].pct_change(16) * 100.0
    btc["btc_ret_24h"] = btc["close"].pct_change(96) * 100.0
    df = df.merge(btc[["ts", "btc_ret_1h", "btc_ret_4h", "btc_ret_24h"]], on="ts", how="left")
    df["xaut_ret_4h"] = df["m_close"].pct_change(16) * 100.0
    df["xaut_ret_24h"] = df["m_close"].pct_change(96) * 100.0
    df["rel_btc_4h"] = df["xaut_ret_4h"] - df["btc_ret_4h"]
    df["rel_btc_24h"] = df["xaut_ret_24h"] - df["btc_ret_24h"]
    df["h_di_diff"] = df["h_plus_di"] - df["h_minus_di"]
    df["m_di_diff"] = df["m_plus_di"] - df["m_minus_di"]
    df["pd_pos_atr"] = (df["m_close"] - df["pd_poc"]) / df["h_atr"]
    df["h_va_pos"] = (df["m_close"] - df["h_val"]) / (df["h_vah"] - df["h_val"]).replace(0, np.nan)

    # Forward returns in bp and in 1h ATR (h_atr is much cleaner than m_atr)
    for h_bars, lbl in [(4, "1h"), (16, "4h"), (32, "8h"), (64, "16h"), (96, "24h"), (192, "48h")]:
        fwd_c = df["m_close"].shift(-h_bars)
        df[f"fwd_{lbl}_bp"] = (fwd_c / df["e_open"] - 1.0) * 10000.0
        df[f"fwd_{lbl}_hatr"] = (fwd_c - df["e_open"]) / df["h_atr"]

    # Strictly stationary feature list (exclude raw price levels!)
    price_level_cols = {
        "ts", "close_ms", "hour", "dow", "open_interest",
        "m_open", "m_high", "m_low", "m_close", "m_ema8", "m_ema21", "m_ema55", "m_ema200",
        "m_vwap_utc", "m_poc", "m_vah", "m_val", "m_atr",
        "h_open", "h_high", "h_low", "h_close", "h_ema8", "h_ema21", "h_ema55", "h_ema200",
        "h_vwap_utc", "h_poc", "h_vah", "h_val", "h_atr",
        "pd_poc", "pd_vah", "pd_val", "pd_high", "pd_low",
        "near_support_center", "near_support_low", "near_support_high",
        "near_resistance_center", "near_resistance_low", "near_resistance_high",
    }
    cand_cols = [c for c in df.columns if c not in price_level_cols
                 and not c.startswith("fwd_") and not c.startswith("e_")
                 and df[c].dtype in (np.float64, np.float32, np.int64, np.bool_)]

    # Split early / late to check sign consistency!
    mid = len(df) // 2
    df1, df2 = df.iloc[:mid], df.iloc[mid:]
    rows = []
    for c in cand_cols:
        s = df[c].astype(float)
        if s.nunique() < 3:
            continue
        c4 = s.corr(df["fwd_4h_bp"], method="spearman")
        c16 = s.corr(df["fwd_16h_bp"], method="spearman")
        c48 = s.corr(df["fwd_48h_bp"], method="spearman")
        # early vs late 16h consistency
        c16_e = df1[c].astype(float).corr(df1["fwd_16h_bp"], method="spearman")
        c16_l = df2[c].astype(float).corr(df2["fwd_16h_bp"], method="spearman")
        c4_e = df1[c].astype(float).corr(df1["fwd_4h_bp"], method="spearman")
        c4_l = df2[c].astype(float).corr(df2["fwd_4h_bp"], method="spearman")
        score = max(abs(c4 or 0), abs(c16 or 0), abs(c48 or 0))
        rows.append((c, c4, c16, c48, c4_e, c4_l, c16_e, c16_l, score))
    rows.sort(key=lambda x: x[8], reverse=True)
    print("=== TOP 30 STATIONARY FEATURES (SPEARMAN IC ON FORWARD BP, WITH EARLY/LATE SPLIT) ===")
    print(f"{'feature':34s} | {'IC_4h':>7s} {'(e/l)':>13s} | {'IC_16h':>7s} {'(e/l)':>13s} | {'IC_48h':>7s}")
    for c, c4, c16, c48, c4e, c4l, c16e, c16l, _ in rows[:30]:
        print(f"{c:34s} | {c4:+.4f} ({c4e:+.3f}/{c4l:+.3f}) | {c16:+.4f} ({c16e:+.3f}/{c16l:+.3f}) | {c48:+.4f}")

    # Test derived features specifically
    print("\n=== DERIVED & CROSS-ASSET FEATURES (4h, 16h, 48h IC + EARLY/LATE) ===")
    for c, c4, c16, c48, c4e, c4l, c16e, c16l, _ in [r for r in rows if r[0] in (
        "funding_rate", "fr_z_30", "oi_chg_4h", "oi_chg_24h", "oi_z_72h",
        "long_short_ratio", "ls_z_72h", "ls_chg_4h",
        "btc_ret_1h", "btc_ret_4h", "btc_ret_24h", "rel_btc_4h", "rel_btc_24h"
    )]:
        print(f"{c:34s} | {c4:+.4f} ({c4e:+.3f}/{c4l:+.3f}) | {c16:+.4f} ({c16e:+.3f}/{c16l:+.3f}) | {c48:+.4f}")

    # Session analysis: Asian range (00:00 - 07:00 UTC) breakout vs fade!
    print("\n=== GOLD SESSION / ASIAN RANGE ANALYSIS ===")
    dt = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df["date"] = dt.dt.strftime("%Y-%m-%d")
    asia = df[(df["hour"] >= 0) & (df["hour"] < 7)].groupby("date").agg(
        asia_hi=("m_high", "max"), asia_lo=("m_low", "min"), asia_open=("m_open", "first"), asia_close=("m_close", "last")
    )
    asia["asia_rng_bp"] = (asia["asia_hi"] - asia["asia_lo"]) / asia["asia_open"] * 10000.0
    london = df[(df["hour"] >= 7) & (df["hour"] < 13)].groupby("date").agg(
        lon_open=("m_open", "first"), lon_hi=("m_high", "max"), lon_lo=("m_low", "min"), lon_close=("m_close", "last")
    )
    ny = df[(df["hour"] >= 13) & (df["hour"] < 21)].groupby("date").agg(
        ny_open=("m_open", "first"), ny_hi=("m_high", "max"), ny_lo=("m_low", "min"), ny_close=("m_close", "last")
    )
    sess = asia.join(london, how="inner").join(ny, how="inner")
    sess["asia_ret_bp"] = (sess["asia_close"] / sess["asia_open"] - 1) * 10000
    sess["lon_ret_bp"] = (sess["lon_close"] / sess["lon_open"] - 1) * 10000
    sess["ny_ret_bp"] = (sess["ny_close"] / sess["ny_open"] - 1) * 10000
    sess["overnight_ret_bp"] = (sess["ny_open"] / sess["asia_open"] - 1) * 10000
    print(f"Days={len(sess)}, Asia mean={sess['asia_ret_bp'].mean():+.2f}bp, London mean={sess['lon_ret_bp'].mean():+.2f}bp, NY mean={sess['ny_ret_bp'].mean():+.2f}bp")
    print(f"Corr(Asia ret, London ret) = {sess['asia_ret_bp'].corr(sess['lon_ret_bp']):+.4f}")
    print(f"Corr(London ret, NY ret)   = {sess['lon_ret_bp'].corr(sess['ny_ret_bp']):+.4f}")
    print(f"Corr(Asia+Lon ret, NY ret) = {sess['overnight_ret_bp'].corr(sess['ny_ret_bp']):+.4f}")
    # Breakout of Asia high/low during London/NY
    lon_up = sess["lon_hi"] > sess["asia_hi"]
    lon_dn = sess["lon_lo"] < sess["asia_lo"]
    print(f"London broke Asia high: n={lon_up.sum()}, mean London ret={sess.loc[lon_up, 'lon_ret_bp'].mean():+.2f}bp, mean NY ret={sess.loc[lon_up, 'ny_ret_bp'].mean():+.2f}bp")
    print(f"London broke Asia low : n={lon_dn.sum()}, mean London ret={sess.loc[lon_dn, 'lon_ret_bp'].mean():+.2f}bp, mean NY ret={sess.loc[lon_dn, 'ny_ret_bp'].mean():+.2f}bp")


if __name__ == "__main__":
    main()
