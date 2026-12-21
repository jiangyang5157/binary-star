#!/usr/bin/env python3
"""Fast research lab for ETH 720d spot (research only; no artifacts/orders).

Signals are generated from Observation-derived features at decision ts; entry is the raw
15m bar open at that ts (next-open after the last closed bar). One-position, fixed SL/TP,
48h timeout, fee 0.075%/side, BTC stop slippage buffer 10 USD.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "research/step9_eth_fut/data/eth_fut_features.pkl"
RAW = ROOT / "data/research/eth_fut_15m_720d/ETHUSDT/history/15m.jsonl"

FEE = 0.00075
SLIP = 1.0
# ETH live has no position timeout; default exploration = no timeout (Gate also runs 72h)
TIMEOUT = 10**9


def load():
    df = pd.read_pickle(DATA).sort_values("ts").reset_index(drop=True)
    raw = pd.read_json(RAW, lines=True)
    raw["ts"] = raw["open_time"].astype("int64")
    raw = raw.sort_values("ts").drop_duplicates("ts").reset_index(drop=True)
    # Observation at ts uses the bar with open_time == ts (just closed); entry is the NEXT
    # 15m bar open at ts + 15m.  Shift raw bars so row ts carries the entry bar and its OHLC.
    raw["ts_dec"] = raw["ts"] - 900000
    raw = raw.rename(columns={"open": "e_open", "high": "e_high", "low": "e_low", "close": "e_close", "volume": "e_volume"})
    df = df.merge(raw[["ts_dec", "e_open", "e_high", "e_low", "e_close", "e_volume"]], left_on="ts", right_on="ts_dec", how="inner")
    return df.drop(columns=["ts_dec"]).reset_index(drop=True)


def simulate(df: pd.DataFrame, signals: pd.DataFrame, *, timeout=TIMEOUT) -> pd.DataFrame:
    """One-position, next-open market OR limit entry with pending timeout.

    signals columns: ts (decision ts), side, sl, tp, optional limit (NaN => market),
    optional pending_timeout_min (default 120). Limit fill: low<=limit (long) /
    high>=limit (short) within [ts, ts+pto_min]; fill at limit (conservative); pending
    order is busy until fill or expiry. Stops include BTC slippage buffer; SL-before-TP;
    gap stop at open; timeout exit at first open after 48h deadline.
    """
    sig_df = signals.sort_values("ts")
    sig = {}
    for r in sig_df.itertuples():
        if not (np.isfinite(r.sl) and np.isfinite(r.tp)):
            continue
        lim = float(r.limit) if hasattr(r, "limit") and np.isfinite(getattr(r, "limit")) else None
        pto = int(getattr(r, "pending_timeout_min", 120) or 120) if lim is not None else 0
        sig[int(r.ts)] = {"side": r.side, "sl": float(r.sl), "tp": float(r.tp), "limit": lim,
                          "pto": pto, "branch": getattr(r, "branch", "")}
    trades = []
    pos = None; pending = None
    ts = df["ts"].to_numpy(); op = df["e_open"].to_numpy(); hi = df["e_high"].to_numpy(); lo = df["e_low"].to_numpy()
    n = len(df)

    def close_pos(i, exitp, reason):
        nonlocal pos
        side = pos["side"]; risk = abs(pos["entry"] - pos["sl"]) + SLIP
        gross = (exitp - pos["entry"]) * (1 if side == "long" else -1) / risk
        fee = 2 * FEE * pos["entry"] / risk
        trades.append({"entry_ts": pos["ts"], "exit_ts": int(ts[i]) + 900000, "side": side,
                       "branch": pos.get("branch", ""), "entry": pos["entry"], "exit": exitp,
                       "sl": pos["sl"], "tp": pos["tp"], "exit_reason": reason,
                       "bars_held": i - pos["i"] + 1, "risk_unit": risk,
                       "gross_r": gross, "fee_r": fee, "pnl_r": gross - fee,
                       "entry_i": pos["i"], "exit_i": i})
        pos = None

    for i in range(n):
        t = int(ts[i])
        # pending limit order (busy until filled or expired; new signals are skipped)
        if pos is None and pending is not None:
            lim = pending["limit"]; side = pending["side"]
            fillable = (lo[i] <= lim) if side == "long" else (hi[i] >= lim)
            deadline = pending["ts"] + pending["pto"] * 60000
            bar_open_time = t + 900000
            if fillable and bar_open_time <= deadline:
                pos = {"ts": pending["ts"], "i": i, "side": side, "sl": pending["sl"], "tp": pending["tp"],
                       "entry": lim, "branch": pending["branch"]}
                pending = None
            elif bar_open_time > deadline or not fillable and bar_open_time >= deadline:
                pending = None  # expired; allow a new signal at this or later bars
        # market entry only if flat and no pending at the bar open
        if pos is None and pending is None and t in sig:
            r = sig[t]
            if r["limit"] is None:
                pos = {"ts": t, "i": i, "side": r["side"], "sl": r["sl"], "tp": r["tp"],
                       "entry": float(op[i]), "branch": r["branch"]}
            else:
                pending = {"ts": t, "side": r["side"], "sl": r["sl"], "tp": r["tp"],
                           "limit": r["limit"], "pto": r["pto"], "branch": r["branch"]}
        # evaluate exits for an existing/just-filled position on this bar
        if pos is not None:
            side = pos["side"]; held = i - pos["i"]
            gap = op[i]; reason = None; exitp = None
            if held > 0:
                if side == "long":
                    if gap <= pos["sl"]: exitp = gap - SLIP; reason = "sl"
                    elif gap >= pos["tp"]: exitp = gap; reason = "tp"
                else:
                    if gap >= pos["sl"]: exitp = gap + SLIP; reason = "sl"
                    elif gap <= pos["tp"]: exitp = gap; reason = "tp"
            if reason is None:
                if side == "long":
                    if lo[i] <= pos["sl"]: exitp = pos["sl"] - SLIP; reason = "sl"
                    elif hi[i] >= pos["tp"]: exitp = pos["tp"]; reason = "tp"
                else:
                    if hi[i] >= pos["sl"]: exitp = pos["sl"] + SLIP; reason = "sl"
                    elif lo[i] <= pos["tp"]: exitp = pos["tp"]; reason = "tp"
            if reason is None and held >= timeout:
                exitp = op[i]; reason = "timeout"
            if reason is not None:
                close_pos(i, exitp, reason)
    return pd.DataFrame(trades)

def stats(tr: pd.DataFrame, start=None, end=None, _side=False):
    x = tr
    if start is not None: x = x[x["entry_ts"] >= start]
    if end is not None: x = x[x["entry_ts"] < end]
    if len(x) == 0: return {"n": 0}
    r = x["pnl_r"].to_numpy(); cum = np.cumsum(r); peak = np.maximum.accumulate(np.concatenate([[0], cum])); dd = (np.concatenate([[0], cum]) - peak).min()
    wins = r[r > 0]; losses = r[r <= 0]
    out = {"n": len(r), "net_r": float(r.sum()), "gross_r": float(x.gross_r.sum()), "fee_r": float(x.fee_r.sum()),
           "avg_r": float(r.mean()), "win_rate": float((r > 0).mean()), "pf": float(wins.sum() / abs(losses.sum())) if losses.sum() != 0 else None,
           "max_dd_r": float(dd), "tp_n": int((x.exit_reason == "tp").sum()), "sl_n": int((x.exit_reason == "sl").sum()), "to_n": int((x.exit_reason == "timeout").sum())}
    if not _side:
        for side in ("long", "short"):
            s = stats(x[x.side == side], _side=True) if (x.side == side).any() else {"n": 0}
            out[side] = s
    return out


def fmt(s):
    if not s or not s.get("n"): return "n=0"
    return f'n={s["n"]:3d} net={s["net_r"]:+6.2f} avg={s["avg_r"]:+.3f} win={s["win_rate"]*100:4.1f}% PF={s["pf"] or 0:.2f} DD={s["max_dd_r"]:.1f}'
