# Step 7 — XAUTUSDT Fresh Long & Short Research (from scratch, 254d)

- **Date:** 2026-12-21
- **Scope:** Fresh bottom-up diagnosis and hypothesis testing on XAUTUSDT (`24,414` obs, `2026-04-09 → 2026-12-19`, `-23.12%` macro drift), ignoring old Step6 strategies.
- **Isolation:** Read-only on `data_15m/XAUTUSDT/`; zero writes to `data_15m/`, `config/`, or `src/`. BTC live untouched.
- **Evaluation standard:** Official `scripts/experiment_gate.py` (`72h` + `--timeout-hours 0`, `0.075%/side` fee, `$1` SL slip, `10% APR` margin borrow sensitivity, `PERCENT_PRICE_BY_SIDE` filter check, `n >= 30`, `bootstrap_p05 > 0`, `quarter_ratio >= 0.5`).

## 1. Key Microstructure Findings

1. **Cost vs Volatility Floor:** Median 15m ATR is only `$5.2–$6.5` (`0.12%–0.15%`) in normal hours and `$1.98` (`0.046%`) in bottom quartile hours (`feeR@3ATR = 0.90`). Median 1h ATR is `~0.29%`. Under Spot Margin (`0.15%` round-trip taker fee + `$1` slip + `10% APR` borrow), intraday tight-stop setups face `0.30–0.45R` friction per trade.
2. **Intraday Gold Seasonality (UTC):**
   - `12:00–17:00 UTC` (London PM / NY Open overlap): volume spikes `3–4x` (`vol_med 75–111`), median bar range doubles (`17–22 bp`).
   - NY session (`13:00–21:00 UTC`) accounts for the dominant bearish drift (`mean = -9.64 bp/day` vs London `+1.43 bp/day`, Asia `-2.11 bp/day`).
3. **ADX Regime Asymmetry (48h/72h forward return):**
   - `h_adx < 20`: strong downward drift regardless of DI (`-93.3 bp` / `-41.7 bp` over 48h).
   - `h_adx >= 45` & bearish DI (`prior 72h -343 bp`): capitulation exhaustion bounce (`+59.8 bp` over 48h, `+75.2 bp` over 72h).
4. **Full-Sample Derived Data (`funding_rate`, `open_interest`, `long_short_ratio`):** All cover the full 268d history; `fr_z_30` (`+0.068` 16h IC) and `ls_z_72h` (`-0.043` 16h IC) show directional consistency, though standalone setups do not clear the 15bp fee hurdle.

## 2. Hypothesis Families Tested (~260 configs, no-timeout + 10% APR)

- **F1 Session Mechanics** (Asian range breakout & sweep fade) — Negative (`Long -62R`, `Short -20R`).
- **F2 Mean-Reversion** (RSI extremes, VWAP24 fade, PD sweep, weak-ADX VP fade) — Long negative; Short upper-value rejection positive in NY/weak-ADX (`PF 1.45–2.36`).
- **F3 1h-ATR Trend Pullback** (Market & Limit at EMA21/EMA55) — Long negative (`n` tiny or `-17R` to `-85R`); Short marginal (`-2R` to `+1.7R`, high hold time).
- **F4 Volatility Squeeze Breakouts** — Negative (`-39R` to `-47R`).
- **F5 Derivatives Positioning (`ls_z`, `fr_z`, `oi_chg`, `h_cvd`)** — Negative (`-9R` to `-31R`).
- **F6 Cross-Asset BTC Divergence** — Negative (`-10R`).
- **L_Cap Capitulation Reversal (`h_adx >= 40` + bear DI + `m_rsi < 35`)** — Positive across 3/3 quarters (`+6.11R`), borderline sample (`n=32`).

## 3. Official Phase 2 Gate Benchmarks (`--no-ledger`)

| Candidate | Side | n (no-TO) | net R (after int.) | PF | maxDD | TP/SL fail | Q ratio | boot_p05 | Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `ny_pdvah_rejection_short` (`12–17 UTC`, `2×h_atr`, `3R`) | short | 49 | **+17.896R** | 1.58 | -9.42R | 0 / 0 | 1.00 (3/3) | -0.0958 | **REJECT** (`boot_p05`) |
| `macro_vah_rejection_short` (`24h`, `2×h_atr`, `3R`) | short | 33 | **+13.095R** | 1.64 | -5.51R | 0 / 0 | 1.00 (3/3) | -0.1406 | **REJECT** (`boot_p05`) |
| `capitulation_bounce_long` (`h_adx>=40`, `2.5×h_atr`, `1.5R`) | long | 32 | **+6.110R** | 1.43 | -4.73R | 0 / 0 | 1.00 (3/3) | -0.1884 | **REJECT** (`boot_p05`) |

## 4. Conclusion

- **Zero PASS candidates under the current Phase 2 Hard Gate** (`bootstrap_p05 > 0` after `10% APR` interest, `no-timeout`, and `0.15%` round-trip taker fee).
- We deliberately **refuse to p-hack** micro-filters onto `n=32–49` samples just to nudge `bootstrap_p05` above zero.
- **Why:** XAUT's low intraday ATR vs Spot Margin taker+borrow friction (`~0.20–0.35R` per trade) plus only 254 days of data requires `~+0.75R` gross per trade over `45+` trades to clear 95% bootstrap significance.
- **Recommendation:** Keep XAUT paused for live Spot Margin trading. Retain `ny_pdvah_rejection_short` and `capitulation_bounce_long` as clean research benchmarks to re-test once XAUT accumulates 18–24+ months of data (or if traded on lower-fee maker/futures rails).
