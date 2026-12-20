# XAUTUSDT — VAH Rejection Short in macro bullish_stack (mean-reversion, high-win; short-only) — research asset

- Date: 2026-12-21 (NZ)
- Data: all available XAUT (254d, 24,414 obs, 2026-04-09→2026-12-19), VA84.
- Status: research asset; **mean-reversion; short-only; high-win/small-R**; no XAUT live binding change; no orders. All 254d diagnosis; period splits robustness only.

## Rules

1. 1h macro alignment = `bullish_stack` (counter-trend fade inside a bullish macro; short only).
2. 15m bar **touches macro VAH** (`high >= macro VAH − 0.25×micro ATR`) and **closes back below VAH**, but above VAL.
3. `ATR percentile >= 30`.
4. Entry: **short market next open**.
5. SL = 5×micro ATR above close; TP = **1.5R** below; 72h research/audit horizon; one-position; fee 0.075%/side; XAUT slip 1 USD; no 5m/partial/trailing.

## Results (research audit; 72h; 254d)

| period | n | net R | gross R | fee R | avg R | win | PF | maxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dev (<2026-10-16) | 13 | +4.330 | +7.529 | 3.198 | +0.333 | 69.2% | 1.85 | −3.16 |
| val (>=2026-10-16) | 9 | +0.833 | +2.365 | 1.532 | +0.093 | 55.6% | 1.17 | −3.86 |
| **full 254d** | **22** | **+5.164** | **+9.894** | **4.730** | **+0.235** | **63.6%** | **1.51** | **−4.21** |

- early (<2026-09-01): n10 **+3.92R**; current: n12 **+1.24R**.
- Quarters: Q2'26 +3.83, Q3'26 +0.10, Q4'26 +1.24 → 3/3 positive (only 3).
- TP/SL/TO: **11/8/3**; avg hold 75 bars (~18.6h); gross > fee.
- Funnel: 94 enter signals → 72 busy → 22 filled/closed; market entries.
- **High-win/small-R**: win **63.6%**, TP 1.5R, DD −4.21R; n22 (small sample).

## Caveats

- n22 only (small); val n9; all 254d used for diagnosis; no pristine OOS.
- Short-only, specifically a **fade inside macro bullish_stack**; in strong up moves stop risk; n small.
- No live binding change; no productionization; no orders; 72h is research/audit horizon only (live no timeout).

## Files

- strategy: `research/step6/strategies/xaut_vah_rejection_short.py:xaut_vah_rejection_short`
- config: `research/step6/configs/xaut_vah_rejection_short.yaml`
- audit JSON: `research/step6/reports/xaut-vah-rejection-short.json`
