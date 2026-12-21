#!/usr/bin/env python3
"""Read-only deep microstructure & forward-return diagnosis for XAUTUSDT (254d).

Does NOT touch data/live_fut_15m writes or logs; reads xaut_features.pkl + raw 15m klines + derived.
"""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
FEAT = ROOT / "research/step6/data/xaut_features.pkl"
RAW15 = ROOT / "data/live_fut_15m/XAUTUSDT/history/15m.jsonl"
DERIVED_DIR = ROOT / "data/live_fut_15m/XAUTUSDT/history/derived"

FEE = 0.00075
SLIP = 1.0


def main() -> None:
    df = pd.read_pickle(FEAT).sort_values("ts").reset_index(drop=True)
    raw = pd.read_json(RAW15, lines=True)
    raw["ts"] = raw["open_time"].astype("int64")
    raw = raw.sort_values("ts").drop_duplicates("ts").reset_index(drop=True)
    # Next-bar open entry alignment
    raw["ts_dec"] = raw["ts"] - 900_000
    raw = raw.rename(columns={"open": "e_open", "high": "e_high", "low": "e_low", "close": "e_close", "volume": "e_volume"})
    df = df.merge(raw[["ts_dec", "e_open", "e_high", "e_low", "e_close", "e_volume"]],
                  left_on="ts", right_on="ts_dec", how="inner").drop(columns=["ts_dec"]).reset_index(drop=True)

    dt = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df["month"] = dt.dt.strftime("%Y-%m")
    df["quarter"] = dt.dt.tz_convert(None).dt.to_period("Q").astype(str)

    print("=== 1. XAUT MACRO REGIME & MONTHLY DRIFT ===")
    print(f"Obs bars: {len(df)}, start={dt.iloc[0]}, end={dt.iloc[-1]}")
    print(f"Start close={df['m_close'].iloc[0]:.2f}, End close={df['m_close'].iloc[-1]:.2f}, "
          f"Total return={(df['m_close'].iloc[-1]/df['m_close'].iloc[0]-1)*100:.2f}%")
    print(f"Min close={df['m_close'].min():.2f}, Max close={df['m_close'].max():.2f}")
    m_grp = df.groupby("month").agg(
        bars=("m_close", "count"),
        open_c=("m_close", "first"),
        close_c=("m_close", "last"),
        atr_pct_med=("m_atr_pct", "median"),
        vol_med=("m_volume", "median"),
    )
    m_grp["ret_pct"] = (m_grp["close_c"] / m_grp["open_c"] - 1) * 100
    print(m_grp.to_string())

    print("\n=== 2. DERIVED DATA COVERAGE ===")
    for p in sorted(DERIVED_DIR.glob("*.jsonl")):
        rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
        if rows:
            t0 = pd.to_datetime(rows[0].get("ts") or rows[0].get("timestamp"), unit="ms", utc=True)
            t1 = pd.to_datetime(rows[-1].get("ts") or rows[-1].get("timestamp"), unit="ms", utc=True)
            print(f"  {p.name}: n={len(rows)}, {t0} -> {t1}")
        else:
            print(f"  {p.name}: EMPTY")

    print("\n=== 3. VOLATILITY & ECONOMIC COST FLOOR (fee=0.075%/side, slip=$1) ===")
    df["atr_pct_val"] = df["m_atr"] / df["m_close"] * 100.0
    for lo, hi in [(0, 25), (25, 50), (50, 75), (75, 100)]:
        sub = df[(df["m_atr_percentile"] >= lo) & (df["m_atr_percentile"] < hi + (0.01 if hi == 100 else 0))]
        med_atr = sub["m_atr"].median()
        med_px = sub["m_close"].median()
        med_pct = sub["atr_pct_val"].median()
        fee_r_2 = (2 * FEE * med_px) / (2.0 * med_atr + SLIP)
        fee_r_3 = (2 * FEE * med_px) / (3.0 * med_atr + SLIP)
        fee_r_4 = (2 * FEE * med_px) / (4.0 * med_atr + SLIP)
        print(f"  ATR_pct [{lo:2d},{hi:3d}): n={len(sub):5d}, med_px={med_px:.1f}, med_ATR={med_atr:.2f} ({med_pct:.3f}%), "
              f"feeR@2ATR={fee_r_2:.3f}, @3ATR={fee_r_3:.3f}, @4ATR={fee_r_4:.3f}")

    print("\n=== 4. INTRADAY SEASONALITY (UTC HOURS) ===")
    # 1-bar forward return = (next close / next open - 1) and volatility
    df["fwd_1b_bp"] = (df["e_close"] / df["e_open"] - 1.0) * 10000.0
    df["fwd_1b_range_bp"] = (df["e_high"] - df["e_low"]) / df["e_open"] * 10000.0
    hr = df.groupby("hour").agg(
        n=("fwd_1b_bp", "count"),
        mean_bp=("fwd_1b_bp", "mean"),
        t_stat=("fwd_1b_bp", lambda x: x.mean() / (x.std() / np.sqrt(len(x))) if x.std() > 0 else 0),
        range_bp=("fwd_1b_range_bp", "median"),
        vol_med=("e_volume", "median"),
    )
    print(hr.round(3).to_string())

    print("\n=== 5. FORWARD RETURN (NEXT OPEN -> +H BARS CLOSE, IN ATR & BP) ===")
    for h_bars, label in [(4, "1h"), (16, "4h"), (32, "8h"), (64, "16h"), (96, "24h"), (192, "48h")]:
        fwd_c = df["m_close"].shift(-h_bars)
        df[f"ret_{label}_bp"] = (fwd_c / df["e_open"] - 1.0) * 10000.0
        df[f"ret_{label}_atr"] = (fwd_c - df["e_open"]) / df["m_atr"]
        print(f"  {label:3s} unconditional: mean={df[f'ret_{label}_bp'].mean():+.2f}bp ({df[f'ret_{label}_atr'].mean():+.3f} ATR), "
              f"std={df[f'ret_{label}_bp'].std():.1f}bp, pos_rate={(df[f'ret_{label}_bp']>0).mean():.3f}")

    print("\n=== 6. REGIME & FEATURE PREDICTIVE POWER (FORWARD 4h, 16h, 48h IN ATR) ===")
    # Check macro regimes
    for col in ("h_align", "m_align", "h_vol_state", "m_vol_state", "h_price_loc", "m_cvd_state"):
        if col not in df.columns:
            continue
        g = df.groupby(col, dropna=False).agg(
            n=("ret_4h_atr", "count"),
            r4h=("ret_4h_atr", "mean"),
            r16h=("ret_16h_atr", "mean"),
            r48h=("ret_48h_atr", "mean"),
            atr_pct=("m_atr_percentile", "median"),
        )
        print(f"\n  [{col}]")
        print(g.round(3).to_string())

    # Numerical feature rank correlations (Spearman-like via rank) with 4h, 16h, 48h forward ATR return
    num_cols = [c for c in df.columns if df[c].dtype in (np.float64, np.float32, np.int64, np.bool_)
                and not c.startswith("ret_") and not c.startswith("fwd_") and not c.startswith("e_")
                and c not in ("ts", "hour", "dow")]
    corrs = []
    for c in num_cols:
        s = df[c].astype(float)
        if s.nunique() < 3:
            continue
        c4 = s.corr(df["ret_4h_atr"], method="spearman")
        c16 = s.corr(df["ret_16h_atr"], method="spearman")
        c48 = s.corr(df["ret_48h_atr"], method="spearman")
        corrs.append((c, c4, c16, c48, max(abs(c4 or 0), abs(c16 or 0), abs(c48 or 0))))
    corrs.sort(key=lambda x: x[4], reverse=True)
    print("\n=== 7. TOP 25 FEATURES BY SPEARMAN CORR WITH FORWARD ATR RETURN ===")
    for c, c4, c16, c48, _ in corrs[:25]:
        print(f"  {c:34s}: 4h={c4:+.4f}  16h={c16:+.4f}  48h={c48:+.4f}")


if __name__ == "__main__":
    main()
