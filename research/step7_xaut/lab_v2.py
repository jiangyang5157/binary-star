#!/usr/bin/env python3
"""Fast parity-aligned XAUT research simulator (no-timeout primary + 72h + gate metrics).

Matches `outcome_audit.simulate_selected` and `scripts/experiment_gate.py` semantics:
- Market: next 15m bar open.
- Limit: touch within pending_timeout_min (`low <= limit` long, `high >= limit` short), fill at limit.
- Exits: fixed SL/TP, SL-first, gap-stop + $1 slip; optional timeout.
- Costs: 0.075%/side fee + 10% APR margin borrow interest sensitivity.
- Checks: PERCENT_PRICE_BY_SIDE, bootstrap p05, quarterly positive ratio.
Read-only on data/live_fut_15m/ and research/diagnostics/.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.infrastructure.binance.price_filters import check_percent_price_by_side

FEAT = ROOT / "research/step6/data/xaut_features.pkl"
RAW15 = ROOT / "data/live_fut_15m/XAUTUSDT/history/15m.jsonl"
DERIVED_DIR = ROOT / "data/live_fut_15m/XAUTUSDT/history/derived"
EX_INFO = ROOT / "research/diagnostics/2026-12-21/xaut_exchange_info.json"

FEE = 0.00075
SLIP = 1.0
APR = 0.10


def load_xaut_universe() -> tuple[pd.DataFrame, list[dict]]:
    df = pd.read_pickle(FEAT).sort_values("ts").reset_index(drop=True)
    raw = pd.read_json(RAW15, lines=True)
    raw["ts"] = raw["open_time"].astype("int64")
    raw = raw.sort_values("ts").drop_duplicates("ts").reset_index(drop=True)
    # Next-bar open entry alignment (decision ts = closed bar open_time; entry bar = ts + 900_000)
    raw["ts_dec"] = raw["ts"] - 900_000
    raw = raw.rename(columns={
        "open": "e_open", "high": "e_high", "low": "e_low", "close": "e_close", "volume": "e_volume"
    })
    df = df.merge(
        raw[["ts_dec", "e_open", "e_high", "e_low", "e_close", "e_volume"]],
        left_on="ts", right_on="ts_dec", how="inner"
    ).drop(columns=["ts_dec"]).reset_index(drop=True)

    # Derived features aligned strictly backward at bar close (ts + 900_000)
    df["close_ms"] = df["ts"] + 900_000
    oi = pd.read_json(DERIVED_DIR / "open_interest.jsonl", lines=True).sort_values("ts").drop_duplicates("ts")
    ls = pd.read_json(DERIVED_DIR / "long_short_ratio.jsonl", lines=True).sort_values("ts").drop_duplicates("ts")
    fr = pd.read_json(DERIVED_DIR / "funding_rate.jsonl", lines=True).sort_values("ts").drop_duplicates("ts")
    oi["oi_chg_4h"] = oi["open_interest"].pct_change(4)
    oi["oi_chg_24h"] = oi["open_interest"].pct_change(24)
    oi["oi_z_72h"] = (oi["open_interest"] - oi["open_interest"].rolling(72).mean()) / oi["open_interest"].rolling(72).std()
    ls["ls_z_72h"] = (ls["long_short_ratio"] - ls["long_short_ratio"].rolling(72).mean()) / ls["long_short_ratio"].rolling(72).std()
    fr["fr_z_30"] = (fr["funding_rate"] - fr["funding_rate"].rolling(30).mean()) / fr["funding_rate"].rolling(30).std()

    df = pd.merge_asof(df, oi[["ts", "oi_chg_4h", "oi_chg_24h", "oi_z_72h"]].rename(columns={"ts": "d_ts"}),
                       left_on="close_ms", right_on="d_ts", direction="backward").drop(columns=["d_ts"])
    df = pd.merge_asof(df, ls[["ts", "long_short_ratio", "ls_z_72h"]].rename(columns={"ts": "d_ts"}),
                       left_on="close_ms", right_on="d_ts", direction="backward").drop(columns=["d_ts"])
    df = pd.merge_asof(df, fr[["ts", "funding_rate", "fr_z_30"]].rename(columns={"ts": "d_ts"}),
                       left_on="close_ms", right_on="d_ts", direction="backward").drop(columns=["d_ts"])

    # Session levels (causal up to current bar within UTC day / Asian box 00:00-07:00 UTC)
    dt = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df["date"] = dt.dt.strftime("%Y-%m-%d")
    df["quarter"] = dt.dt.tz_convert(None).dt.to_period("Q").astype(str)
    asia = df[(df["hour"] >= 0) & (df["hour"] < 7)].groupby("date").agg(
        asia_hi=("m_high", "max"), asia_lo=("m_low", "min")
    )
    df = df.merge(asia, on="date", how="left")
    # Only expose asia_hi/asia_lo when hour >= 7 (causal! no lookahead inside Asia session)
    df.loc[df["hour"] < 7, ["asia_hi", "asia_lo"]] = np.nan

    # Rolling 15m swing / Donchian & micro highs/lows (strictly causal)
    df["prev_hi_16"] = df["m_high"].rolling(16).max().shift(1)
    df["prev_lo_16"] = df["m_low"].rolling(16).min().shift(1)
    df["prev_hi_48"] = df["m_high"].rolling(48).max().shift(1)
    df["prev_lo_48"] = df["m_low"].rolling(48).min().shift(1)
    df["prev_hi_96"] = df["m_high"].rolling(96).max().shift(1)
    df["prev_lo_96"] = df["m_low"].rolling(96).min().shift(1)

    ex = json.loads(EX_INFO.read_text(encoding="utf-8"))
    filters = next(s["filters"] for s in ex["symbols"] if s["symbol"] == "XAUTUSDT")
    return df, filters


def simulate_fast(df: pd.DataFrame, idx_mask: np.ndarray, side: str, sl_arr: np.ndarray, tp_arr: np.ndarray,
                  limit_arr: Optional[np.ndarray] = None, pto_min: int = 120,
                  timeout_bars: Optional[int] = None) -> pd.DataFrame:
    """Fast event-driven one-position simulator matching simulate_selected semantics."""
    ts = df["ts"].to_numpy()
    op = df["e_open"].to_numpy()
    hi = df["e_high"].to_numpy()
    lo = df["e_low"].to_numpy()
    qtr = df["quarter"].to_numpy()
    n = len(df)
    is_long = (side == "long")

    sig_indices = set(np.flatnonzero(idx_mask))
    trades = []
    i = 0
    while i < n:
        if i not in sig_indices:
            i += 1
            continue
        sl = float(sl_arr[i]); tp = float(tp_arr[i])
        if not (np.isfinite(sl) and np.isfinite(tp)):
            i += 1
            continue
        dec_ts = int(ts[i])

        if limit_arr is None:
            entry = float(op[i])
            if (is_long and not (sl < entry < tp)) or ((not is_long) and not (tp < entry < sl)):
                i += 1
                continue
            fill_i = i
        else:
            lim = float(limit_arr[i])
            if not np.isfinite(lim) or lim <= 0:
                i += 1
                continue
            if (is_long and not (sl < lim < tp)) or ((not is_long) and not (tp < lim < sl)):
                i += 1
                continue
            deadline_ms = dec_ts + pto_min * 60_000
            fill_i = -1
            j = i
            while j < n:
                bar_open_ms = int(ts[j]) + 900_000
                if bar_open_ms > deadline_ms:
                    break
                if (is_long and lo[j] <= lim) or ((not is_long) and hi[j] >= lim):
                    fill_i = j
                    break
                j += 1
            if fill_i < 0:
                # Pending expired unfilled; advance past deadline
                while i < n and (int(ts[i]) + 900_000) <= deadline_ms:
                    i += 1
                continue
            entry = lim

        risk_unit = abs(entry - sl) + SLIP
        if risk_unit <= 0:
            i += 1
            continue

        exit_p = None; reason = None; close_i = None
        for j in range(fill_i, n):
            if timeout_bars is not None and (j - i) >= timeout_bars:
                exit_p = float(op[j]); reason = "timeout"; close_i = j
                break
            o = float(op[j]); h = float(hi[j]); l = float(lo[j])
            if is_long:
                gap_sl = o <= sl
                if gap_sl or l <= sl:
                    exit_p = (o - SLIP) if gap_sl else (sl - SLIP)
                    reason = "sl"; close_i = j; break
                if h >= tp:
                    exit_p = tp; reason = "tp"; close_i = j; break
            else:
                gap_sl = o >= sl
                if gap_sl or h >= sl:
                    exit_p = (o + SLIP) if gap_sl else (sl + SLIP)
                    reason = "sl"; close_i = j; break
                if l <= tp:
                    exit_p = tp; reason = "tp"; close_i = j; break
        if exit_p is None:
            break

        fee = 2.0 * FEE * entry
        gross = (exit_p - entry) if is_long else (entry - exit_p)
        net = gross - fee
        bars_held = close_i - fill_i + 1
        sl_frac = abs(entry - sl) / entry
        days = bars_held * 15.0 / 1440.0
        interest_r = (APR * days / 365.0 / sl_frac) if sl_frac > 0 else 0.0
        pnl_r = net / risk_unit
        trades.append({
            "decision_ts": dec_ts,
            "quarter": str(qtr[i]),
            "side": side,
            "entry": entry,
            "exit": exit_p,
            "sl": sl,
            "tp": tp,
            "exit_reason": reason,
            "bars_held": bars_held,
            "pnl_r": pnl_r,
            "pnl_after": pnl_r - interest_r,
            "fee_r": fee / risk_unit,
            "interest_r": interest_r,
        })
        # One-position busy until exit bar open_time (ts[close_i] + 900_000 == exit_ts;
        # next decision ts > exit_ts means decision index > close_i + 1; wait:
        # outcome_audit exit_ts = bars[closed_i].open_time = ts[close_i] + 900_000;
        # research.py checks `ts <= busy_until_ts`, so ts > ts[close_i] + 900_000 => index >= close_i + 2)
        i = close_i + 2
    return pd.DataFrame(trades)


def score_trades(tr: pd.DataFrame, filters: list[dict]) -> dict:
    if len(tr) == 0:
        return {"n": 0}
    p = tr["pnl_after"].to_numpy()
    p_raw = tr["pnl_r"].to_numpy()
    wins = p_raw[p_raw > 0]; losses = p_raw[p_raw <= 0]
    pf = float(wins.sum() / abs(losses.sum())) if losses.sum() < 0 else (float("inf") if wins.sum() > 0 else 0.0)
    rng = np.random.default_rng(7)
    means = np.mean(rng.choice(p, size=(1000, len(p)), replace=True), axis=1)
    boot_p05 = float(np.quantile(means, 0.05))
    q_sums = tr.groupby("quarter")["pnl_r"].sum()
    q_ratio = float((q_sums > 0).mean())
    cum = np.cumsum(p); peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))
    max_dd = float((np.concatenate([[0.0], cum]) - peak).min())
    tp_fail = 0; sl_fail = 0
    for r in tr.itertuples():
        ex_side = "SELL" if r.side == "long" else "BUY"
        if not check_percent_price_by_side(filters, ex_side, r.tp, r.entry)[0]:
            tp_fail += 1
        if not check_percent_price_by_side(filters, ex_side, r.sl, r.entry)[0]:
            sl_fail += 1
    return {
        "n": int(len(tr)),
        "net_r": round(float(p.sum()), 2),
        "raw_r": round(float(p_raw.sum()), 2),
        "avg_r": round(float(p.mean()), 3),
        "win": round(float((p_raw > 0).mean()) * 100, 1),
        "pf": round(pf, 2),
        "dd": round(max_dd, 1),
        "boot_p05": round(boot_p05, 3),
        "q_ratio": round(q_ratio, 2),
        "q_str": "/".join(f"{k}:{v:+.1f}" for k, v in q_sums.items()),
        "tp_fail": tp_fail,
        "sl_fail": sl_fail,
        "avg_hold_h": round(float(tr["bars_held"].mean()) * 0.25, 1),
        "tp_n": int((tr["exit_reason"] == "tp").sum()),
        "sl_n": int((tr["exit_reason"] == "sl").sum()),
    }
