# XAUTUSDT — Trend Pullback Short (short-only trend-following) — research asset

- Date: 2026-12-21 (NZ)
- Data: **all available XAUT** in canonical `data_15m`: 24,414 observations, 2026-04-09 13:45 → 2026-12-19 20:45 UTC (254d; raw 268d with 14d warmup), VA84, 1h macro×336 / 15m micro×240.
- Status: research asset only; **short-only**; no XAUT live binding change; no orders. All 254d used for diagnosis; split/quarter robustness only, not pristine OOS.
- Research/audit horizon: 72h (config `audit_timeout_macro_bars: 72`); live no timeout (not bound).

## Rules

1. 1h macro EMA alignment = `bearish_stack`.
2. micro `ATR percentile >= 50` (avoid low-vol periods where fee/ATR is huge).
3. micro close < EMA55 and close < EMA21 (pullback / below structure).
4. **SELL LIMIT at micro EMA21**; pending 120m; if not filled within 120m → expire, no chase.
5. SL = 5×micro ATR above limit; TP = 20R below (effectively far; exits mostly timeout/SL).
6. 72h **research/audit** horizon; live would only have SL/TP (no position timeout) — XAUT not live-bound.
7. one-position; fee 0.075%/side; XAUT stop slippage 1 USD; no 5m/partial/trailing.

## Results (research audit; 72h; fee 0.075%/side)

| period | n | net R | gross R | fee R | avg R | win | PF | maxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dev (<2026-10-16) | 38 | +16.051 | — | — | +0.422 | 39.5% | 1.55 | −11.06 |
| val (>=2026-10-16) | 11 | +16.673 | — | — | +1.516 | 45.5% | 4.20 | −1.93 |
| **full 254d** | **49** | **+32.724** | **+45.529** | **12.806** | **+0.668** | **38.8%** | **1.95** | **−11.06** |

- early (before 2026-09-01): n25 **+10.53R**; current: n24 **+22.20R**.
- Quarters: Q2'26 +2.02, Q3'26 +20.71, Q4'26 +9.99 — 3/3 positive (only 3 quarters).
- TP/SL/TO: **2/27/20**; avg hold 174 bars (~43.6h; timeout-driven).
- Cost: gross +45.53 > fee 12.81; feeR is high because XAUT ATR is small; ATR percentile filter is essential.
- Funnel: 2,957 enter signals → 2,856 busy skipped → **52 pending-timeout unfilled** → **49 filled/closed**; **101 limit orders placed**; fill rate 49/101 ≈ 48.5%.
- 48h variant: n58 +31.35R, PF1.85, DD−9.48; 72h chosen for consistency/PF/val.

## Variants / exploration

- `explore_trend.py` tested 2,880 configs (short/long, macro stack/flag, ATR filter, stop 2.5–5, target 3–20R, market/limit). Short trend with ATR≥50, limit EMA21, s5/t20 is the retained candidate; all long trend variants negative.
- ATR percentile <50 periods have median feeR ~0.42–1.49 with 2.5ATR stop; filter to ≥50 brings median feeR to ~0.31.
- Web scan (gold/XAUT intraday): trend-pullback/RSI/ATR-stop ideas are common; no external backtest used as evidence.

## Caveats

- **Short-only**; no long trend asset; XAUT 254d is a persistent down period. Separate mean-reversion assets now exist: VAL Reclaim Long and VAH Rejection Short (see `xaut-val-reclaim-long.md`, `xaut-vah-rejection-short.md`).
- **All 254d used for diagnosis; no pristine OOS.** early/current/quarters are robustness only.
- n49; maxDD −11.06R; 20 timeouts / 27 SL / 2 TP; 72h horizon influences exits; live has no timeout.
- Limit fill risk: 52/101 orders expired unfilled; 120m pending.
- No XAUT live binding change; old XAUT `ema_trend` stays; no orders; full paper replay pending.

## Files / reproduce

- strategy: `research/step6/strategies/xaut_trend_pullback_short.py:xaut_trend_pullback_short`
- config: `research/step6/configs/xaut_trend_pullback_short.yaml`
- audit JSON: `research/step6/reports/xaut-trend-pullback-short.json`
- CLI:
  ```bash
  python3 scripts/research_audit.py --root data_15m --symbol XAUTUSDT \
    --config research/step6/configs/xaut_trend_pullback_short.yaml \
    --sequence-strategy research/step6/strategies/xaut_trend_pullback_short.py:xaut_trend_pullback_short \
    --split all --out /tmp/xaut_trend.md --json-out /tmp/xaut_trend.json
  ```
  (default timeout 72 via config `audit_timeout_macro_bars: 72`)


## Walk-forward (expanding; 72h lab horizon)

`walkforward.py`: train before test; test folds 2026Q3 and 2026Q4; grid ATR 40/50/60, stop 4/5, target 10/20, below55 false/true. Training picks best net with n≥5.

| fold | chosen | train n | test n | test net | test PF |
|---|---|---:|---:|---:|---:|
| 2026Q3 | atr60 s4 t10 no-below55 | 17 | 18 | +2.93R | 1.19 |
| 2026Q4 | atr50 s5 t20 below55 | 34 | 17 | +8.58R | 1.66 |

- fixed current candidate across folds: n36 **+28.25R**, avg +0.785, PF **2.01**, DD−9.6R (Q3 +19.67 / Q4 +8.58; lab semantics).
- walk-forward-selected aggregate: n35 **+11.52R**, avg +0.329, PF1.41, DD−9.6R.
- Interpretation: candidate is positive in both test quarters, but only 2 folds / 254d; all data used for diagnosis; not pristine OOS; forward/paper needed.

## Production / live binding (2026-12-21)

- Production evaluator `src/pipeline/strategy_decision/xaut_trend_pullback_short.py`; release `config/strategies/xaut_trend_pullback_short_r1.yaml`.
- XAUT live binding set to two strategies: `xaut_trend_pullback_short_r1` (priority 10) + `xaut_val_reclaim_long_r1` (priority 20); one-position/priority; no live loop/orders started.
- Production entry parity: **2957/2957** research enter signals (trend short); **559/559** for VAL reclaim long; config_validate 0/0; tests 228.
- Live exits only SL/TP (no position timeout); 72h is research/audit only. Full paper replay not completed.
