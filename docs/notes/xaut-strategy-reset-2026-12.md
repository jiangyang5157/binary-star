# XAUT strategy reset — 2026-12-21

## Scope

- XAUTUSDT, **all available XAUT data**: raw 15m/1h 2026-03-26 → 2026-12-19 (268d); observation 2026-04-09 → 2026-12-19 (**254d, 24,414 obs**; warmup accounts for the rest). 15m decision / 1h macro; canonical `data_15m`; VA84; one-position; fee 0.075%/side; BTC stop slippage buffer 1 USD; no 5m/partial/trailing; no live binding changes.
- Old XAUT strategies (VP/EMA/union) are history only; not benchmarks.
- Goal: long+short, trend-following and mean-reversion assets separately; keep quality assets; no live XAUT changes.

## Diagnosis (all 254d)

- XAUT is in a persistent **down** regime; 1h macro down H96 mean **−2.95 ATR**, above VAH H96 +1.04, below VAL H96 +1.40, aligned_up +0.01.
- Tail risk: ATR percentile <10 has median feeR ~1.49 with 2.5ATR stop; low-vol periods make fees economically huge. Filtering **ATR percentile ≥50** improves feeR to ~0.31 and is a key design requirement.
- Long trend/mean-reversion candidates tested (below VAL, RSI<30, BB lower, VWAP, above VAH) were negative; no long asset yet.
- Short trend-pullback with wide stop works: macro bearish stack + 15m pullback below EMA21 + sell limit at EMA21; 5ATR stop; 20R target (effectively timeout); 72h audit horizon.

## Web research note

Brief web/literature check (gold/ XAUT intraday): common ideas are trend pullbacks, RSI-based pullback entries, ATR stops, session filters, and low-volatility/gap caution. Examples: [Gold RSI Trend Pullback M15](https://il.tradingview.com/script/MRHOUa7H-Gold-RSI-Trend-Pullback-M15/#1), [Trend Pullback Lab](https://in.tradingview.com/script/uaz7VSVr-Trend-Pullback-Lab-11-Methods/#1), [XAUUSD pullback window](https://github.com/ilahuerta-IA/backtrader-pullback-window-xauusd#1). These are inspirations only; no external backtest was used as evidence.

## Asset 1 — XAUT Trend Pullback Short (short-only; trend-following)

- Rules:
  1. 1h macro alignment = `bearish_stack`.
  2. micro `ATR percentile >= 50`.
  3. micro close < EMA55 and close < EMA21 (pullback).
  4. **SELL LIMIT at micro EMA21**; pending 120m.
  5. SL = 5×micro ATR above limit; TP = 20R below (effectively timeout); **72h research/audit horizon**; live no timeout rule (not bound).
  6. one-position; fee 0.075%/side; XAUT stop slippage 1 USD.
- Results (research audit, 72h; 254d):
  - n=49, **net +32.724R**, avg +0.668, win 38.8%, PF **1.95**, maxDD −11.06R, gross 45.53/fee 12.81; TP/SL/TO 2/27/20.
  - dev +16.051 n38 / val +16.673 n11; early (before 2026-09-01) +10.53 n25 / current +22.20 n24.
  - Q2 +2.02, Q3 +20.71, Q4 +9.99 — all 3 quarters positive (only 3).
  - Funnel: 2957 enter signals → 2856 busy skipped → 52 pending-timeout unfilled → **49 filled/closed**; **101 limit orders placed**; fill rate 49/101 (48.5%).
  - 48h variant: n58 +31.35R, PF1.85, DD−9.48; 72h chosen for consistency/PF/val.
- **Short-only**; long mirror negative; no long asset; no live binding change.
- Caveats: all 254d used for diagnosis; no pristine OOS; n49; high DD; 72h is research/audit horizon only; **live no timeout** (not bound; old XAUT live strategy unchanged); limit fill/pending risk must be paper-validated.

## Mean reversion

No quality high-win/small-R XAUT asset found. Long MR families (below VAL/RSI/BB/VWAP) all negative; short overbought `h_rsi>70` at ATR≥60 s4 t20 is weakly positive (n64 +20.0R, PF1.48, DD−19.1) but low quality/not high-win; not promoted. Report `research/step6/reports/xaut-mean-reversion-negative.md`.

## Status

- Active XAUT research asset: **XAUT Trend Pullback Short**, short-only, research only.
- **No XAUT live binding change**; old XAUT binding remains `ema_trend` / `ema_macro_trend_xaut_v1`.
- BTC Trend live binding unchanged.
- No live orders; full paper replay not done.


## Walk-forward (XAUT short trend)

- fixed candidate: Q3'26 +19.67R (n19), Q4'26 +8.58R (n17), aggregate n36 **+28.25R**, PF2.01, DD−9.6R (lab semantics; 72h).
- walk-forward-selected: n35 +11.52R, PF1.41, DD−9.6R.
- only 2 folds / 254d; all data diagnosis; not pristine OOS.
- no long/MR quality asset; long MR recheck best macro RSI<20 only n27 +4.20R and current/val negative; documented.


## Additional negative checks

- Long strong-trend (f_macro_trend_strong/trending/bull_flow + ATR filters etc, 2,304 configs): only n77 +1.50R (PF1.02), no long asset.
- Sweep/VWAP/CVD/wick/volume-climax/PD-sweep families (explore9/13/14): strongly negative; no mean-reversion asset.
- XAUT short trend-pullback remains only retained asset; no long/MR asset yet.


## Additional XAUT assets (2026-12-21): VP mean-reversion

- **XAUT VAL Reclaim Long** (mean-reversion, long-only): low<=macro VAL+0.5ATR, close back in VA, ATR>=30, 5ATR stop, 20R target, 72h; n45 +13.565R, PF1.49, DD−6.78; early+4.22/current+9.35; Q2−1.65/Q3+5.95/Q4+9.26.
- **XAUT VAH Rejection Short** (mean-reversion, short-only, high-win): macro bullish_stack, high>=VAH−0.25ATR, close back below VAH, ATR>=30, 5ATR stop, 1.5R target, 72h; n22 +5.164R, win63.6%, PF1.51, DD−4.21; early+3.92/current+1.24; Q2/Q3/Q4 positive.
- Now XAUT has trend short + mean-reversion long + mean-reversion short assets; all research only; no XAUT live binding change.


## Current XAUT assets (final 2026-12-21)

1. **XAUT Trend Pullback Short** — short-only trend-following; n49 +32.724R, PF1.95, DD−11.06; WF fixed OOS n36 +28.25R PF2.01.
2. **XAUT VAL Reclaim Long** — long-only mean-reversion (macro VAL sweep/reclaim); n45 +13.565R, PF1.49, DD−6.78; early+4.22/current+9.35; Q2 −1.65/Q3 +5.95/Q4 +9.26.
3. **XAUT VAH Rejection Short** — short-only mean-reversion high-win (macro VAH rejection in bullish_stack); n22 +5.164R, win63.6%, PF1.51, DD−4.21; all 3 quarters positive.

- Long+short coverage: yes (trend short; MR long + MR short); multi-strategy.
- All research only; **no XAUT live binding change**; old XAUT binding remains `ema_trend` / `ema_macro_trend_xaut_v1`; no orders.
- All 254d used for diagnosis; early/current/quarter/WF are robustness, not pristine OOS; forward/paper still required.
- XAUT old strategies are history only; BTC Trend live binding unchanged.


## XAUT live binding (2026-12-21, user request)

- BTC binding remains `trend_pullback_limit` / `btc_trend_pullback_limit_r1`.
- XAUT binding set to **two strategies** in `config/strategy_decision.yaml`:
  - priority 10: `xaut_trend_pullback_short` / `xaut_trend_pullback_short_r1` (limit)
  - priority 20: `xaut_val_reclaim_long` / `xaut_val_reclaim_long_r1` (market)
  - portfolio: max_positions=1, selection=priority.
- Production evaluators added; entry parity: trend 2957/2957 and VAL 559/559 research enter signals; config_validate 0/0; tests 228.
- VAH Rejection Short remains research satellite only; not bound.
- **No live loop/start; no orders**; full paper replay pending; live has no position timeout (72h research/audit only).
- Dashboard live card is per-symbol config-driven; strategy list is fixed in config (no per-strategy UI checkbox/composition control); two XAUT strategies share one position/priority.
