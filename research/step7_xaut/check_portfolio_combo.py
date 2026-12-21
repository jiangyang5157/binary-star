#!/usr/bin/env python3
"""Inspect capitulation_bounce_long stability & test Long+Short portfolio combinations."""
from __future__ import annotations

import json
import numpy as np
import pandas as pd

from lab_v2 import APR, FEE, SLIP, load_xaut_universe, score_trades, simulate_fast


def get_signals(df: pd.DataFrame) -> dict[str, tuple[np.ndarray, str, np.ndarray, np.ndarray]]:
    h_atr = df["h_atr"].to_numpy()
    m_atr = df["m_atr"].to_numpy()
    close = df["m_close"].to_numpy()
    high = df["m_high"].to_numpy()
    h_adx = df["h_adx"].to_numpy()
    h_di = (df["h_plus_di"] - df["h_minus_di"]).to_numpy()
    m_rsi = df["m_rsi14"].to_numpy()
    clv = df["m_clv"].to_numpy()
    atr_p = df["m_atr_percentile"].to_numpy()
    hour = df["hour"].to_numpy()

    # 1. cap_bounce_long
    m_cap = (h_adx >= 40.0) & (h_di < 0) & (m_rsi < 35.0) & (clv > 0.3) & (atr_p >= 30)
    rd_cap = 2.5 * h_atr
    # 2. ny_pdvah_short
    m_nypd = (hour >= 12) & (hour < 17) & (high >= df["pd_vah"].to_numpy() - 0.5 * m_atr) & (close < df["pd_vah"].to_numpy()) & (atr_p >= 40)
    rd_nypd = 2.0 * h_atr
    # 3. macro_vah_short
    m_hvah = (high >= df["h_vah"].to_numpy() - 0.5 * m_atr) & (close < df["h_vah"].to_numpy()) & (atr_p >= 40)
    rd_hvah = 2.0 * h_atr

    return {
        "cap_long": (m_cap, "long", rd_cap, 1.5),
        "ny_pdvah_short": (m_nypd, "short", rd_nypd, 3.0),
        "macro_vah_short": (m_hvah, "short", rd_hvah, 3.0),
    }


def simulate_portfolio_combo(df: pd.DataFrame, filters: list[dict], ordered_strats: list[tuple[str, tuple]]) -> dict:
    """One-position priority portfolio simulation (no-timeout, market next-open, 10% APR)."""
    ts = df["ts"].to_numpy()
    op = df["e_open"].to_numpy()
    hi = df["e_high"].to_numpy()
    lo = df["e_low"].to_numpy()
    qtr = df["quarter"].to_numpy()
    n = len(df)

    # Precompute signal tables
    sig_at = {}
    raw_counts = {name: int(spec[0].sum()) for name, spec in ordered_strats}
    for idx in range(n):
        cands = []
        for name, (mask, side, rd_arr, rr) in ordered_strats:
            if mask[idx]:
                entry = float(op[idx])
                rd = float(rd_arr[idx])
                if not (np.isfinite(rd) and rd > 0):
                    continue
                sl = entry - rd if side == "long" else entry + rd
                tp = entry + rr * rd if side == "long" else entry - rr * rd
                cands.append((name, side, entry, sl, tp))
        if cands:
            sig_at[idx] = cands

    trades = []
    sel_counts = {name: 0 for name, _ in ordered_strats}
    sup_pri = {name: 0 for name, _ in ordered_strats}
    sup_busy = {name: 0 for name, _ in ordered_strats}

    busy_until_i = -1
    for i in sorted(sig_at):
        cands = sig_at[i]
        if i <= busy_until_i:
            for name, *_ in cands:
                sup_busy[name] += 1
            continue
        chosen = cands[0]
        name, side, entry, sl, tp = chosen
        sel_counts[name] += 1
        for loser in cands[1:]:
            sup_pri[loser[0]] += 1

        is_long = (side == "long")
        risk_unit = abs(entry - sl) + SLIP
        exit_p = None; reason = None; close_i = None
        for j in range(i, n):
            o = float(op[j]); h = float(hi[j]); l = float(lo[j])
            if is_long:
                gap_sl = o <= sl
                if gap_sl or l <= sl:
                    exit_p = (o - SLIP) if gap_sl else (sl - SLIP); reason = "sl"; close_i = j; break
                if h >= tp:
                    exit_p = tp; reason = "tp"; close_i = j; break
            else:
                gap_sl = o >= sl
                if gap_sl or h >= sl:
                    exit_p = (o + SLIP) if gap_sl else (sl + SLIP); reason = "sl"; close_i = j; break
                if l <= tp:
                    exit_p = tp; reason = "tp"; close_i = j; break
        if exit_p is None:
            busy_until_i = n
            continue
        busy_until_i = close_i + 1
        fee = 2.0 * FEE * entry
        gross = (exit_p - entry) if is_long else (entry - exit_p)
        net = gross - fee
        bars_held = close_i - i + 1
        sl_frac = abs(entry - sl) / entry
        days = bars_held * 15.0 / 1440.0
        interest_r = (APR * days / 365.0 / sl_frac) if sl_frac > 0 else 0.0
        pnl_r = net / risk_unit
        trades.append({
            "decision_ts": int(ts[i]), "quarter": str(qtr[i]), "owner": name, "side": side,
            "entry": entry, "exit": exit_p, "sl": sl, "tp": tp, "exit_reason": reason,
            "bars_held": bars_held, "pnl_r": pnl_r, "pnl_after": pnl_r - interest_r,
            "fee_r": fee / risk_unit, "interest_r": interest_r,
        })

    tr = pd.DataFrame(trades)
    s = score_trades(tr, filters)
    by_owner = {}
    if len(tr):
        for nm, g in tr.groupby("owner"):
            by_owner[nm] = {"n": len(g), "net_r": round(float(g["pnl_after"].sum()), 2),
                            "win": round(float((g["pnl_r"] > 0).mean()) * 100, 1)}
    return {"stats": s, "by_owner": by_owner, "sel": sel_counts, "sup_pri": sup_pri, "sup_busy": sup_busy, "trades": tr}


def main() -> None:
    df, filters = load_xaut_universe()
    sigs = get_signals(df)

    # 1. Inspect cap_bounce_long sensitivity around ADX/RSI/CLV/Stop/TP
    print("=== 1. CAPITULATION BOUNCE LONG — SENSITIVITY AROUND (ADX40, RSI<35, CLV>0.3, 2.5hATR, 1.5R) ===")
    h_atr = df["h_atr"].to_numpy(); close = df["m_close"].to_numpy()
    h_adx = df["h_adx"].to_numpy(); h_di = (df["h_plus_di"] - df["h_minus_di"]).to_numpy()
    m_rsi = df["m_rsi14"].to_numpy(); clv = df["m_clv"].to_numpy(); atr_p = df["m_atr_percentile"].to_numpy()
    for adx_th in (30, 35, 38, 40, 42, 45):
        m = (h_adx >= adx_th) & (h_di < 0) & (m_rsi < 35.0) & (clv > 0.3) & (atr_p >= 30)
        rd = 2.5 * h_atr
        tr = simulate_fast(df, m, "long", df["e_open"].to_numpy() - rd, df["e_open"].to_numpy() + 1.5 * rd)
        s = score_trades(tr, filters)
        print(f"  adx>={adx_th:2d}: n={s['n']:2d} net={s['net_r']:+6.2f}R avg={s['avg_r']:+.3f} win={s['win']:4.1f}% PF={s['pf']:.2f} boot05={s['boot_p05']:+.3f} {s['q_str']}")

    print("\n=== 2. CAPITULATION BOUNCE LONG — STOP/TP GRID AT ADX>=40 ===")
    m40 = (h_adx >= 40) & (h_di < 0) & (m_rsi < 35.0) & (clv > 0.3) & (atr_p >= 30)
    for mult in (2.0, 2.5, 3.0):
        for rr in (1.2, 1.5, 2.0, 2.5):
            rd = mult * h_atr
            tr = simulate_fast(df, m40, "long", df["e_open"].to_numpy() - rd, df["e_open"].to_numpy() + rr * rd)
            s = score_trades(tr, filters)
            print(f"  sl={mult}hATR tp={rr}R: n={s['n']:2d} net={s['net_r']:+6.2f}R avg={s['avg_r']:+.3f} win={s['win']:4.1f}% PF={s['pf']:.2f} boot05={s['boot_p05']:+.3f} {s['q_str']}")

    # 3. Portfolio combinations (one-position, priority arbitration)
    print("\n=== 3. PORTFOLIO COMBINATIONS (1-POSITION PRIORITY ARBITRATION, NO-TIMEOUT, 10% APR) ===")
    combos = [
        ("A1: ny_pdvah_short (pri 10) + cap_long (pri 20)", [("ny_pdvah_short", sigs["ny_pdvah_short"]), ("cap_long", sigs["cap_long"])]),
        ("A2: cap_long (pri 10) + ny_pdvah_short (pri 20)", [("cap_long", sigs["cap_long"]), ("ny_pdvah_short", sigs["ny_pdvah_short"])]),
        ("B1: macro_vah_short (pri 10) + cap_long (pri 20)", [("macro_vah_short", sigs["macro_vah_short"]), ("cap_long", sigs["cap_long"])]),
        ("B2: cap_long (pri 10) + macro_vah_short (pri 20)", [("cap_long", sigs["cap_long"]), ("macro_vah_short", sigs["macro_vah_short"])]),
        ("C1: ny_pdvah(10) + macro_vah(20) + cap_long(30)", [("ny_pdvah_short", sigs["ny_pdvah_short"]), ("macro_vah_short", sigs["macro_vah_short"]), ("cap_long", sigs["cap_long"])]),
        ("C2: macro_vah(10) + ny_pdvah(20) + cap_long(30)", [("macro_vah_short", sigs["macro_vah_short"]), ("ny_pdvah_short", sigs["ny_pdvah_short"]), ("cap_long", sigs["cap_long"])]),
        ("C3: cap_long(10) + ny_pdvah(20) + macro_vah(30)", [("cap_long", sigs["cap_long"]), ("ny_pdvah_short", sigs["ny_pdvah_short"]), ("macro_vah_short", sigs["macro_vah_short"])]),
    ]
    for title, order in combos:
        res = simulate_portfolio_combo(df, filters, order)
        s = res["stats"]
        print(f"\n[{title}]")
        print(f"  TOTAL: n={s['n']}, net={s['net_r']:+.2f}R, avg={s['avg_r']:+.3f}R, win={s['win']}%, PF={s['pf']:.2f}, DD={s['dd']}R, "
              f"boot_p05={s['boot_p05']:+.3f}, q_ratio={s['q_ratio']}, tp_fail={s['tp_fail']}, avg_hold={s['avg_hold_h']}h")
        print(f"  Quarters: {s['q_str']}")
        print(f"  By owner: {res['by_owner']}")
        print(f"  Suppressed(pri): {res['sup_pri']} | Suppressed(busy): {res['sup_busy']}")


if __name__ == "__main__":
    main()
