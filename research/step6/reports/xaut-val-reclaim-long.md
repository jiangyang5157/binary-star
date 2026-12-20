# XAUTUSDT — VAL Reclaim Long (mean-reversion; long-only) — research asset

- Date: 2026-12-21 (NZ)
- Data: all available XAUT canonical `data_15m`: 24,414 obs, 2026-04-09→2026-12-19 (254d), VA84.
- Status: **research asset; mean-reversion; long-only**; no XAUT live binding change; no orders. All 254d used for diagnosis; period splits are robustness only, not pristine OOS.
- Research/audit horizon: 72h (`audit_timeout_macro_bars: 72`); live no timeout (not bound).

## Rules

1. Macro VP (1h×336, VA84): price sweeps lower boundary **VAL**.
   - `micro low <= macro VAL + 0.5×micro ATR`
   - `micro close > macro VAL` and `micro close < macro VAH` (close back inside VA)
2. **ATR percentile >= 30** (avoid lowest-vol periods where fee/ATR is huge).
3. Entry: **long market next open**.
4. SL = 5×micro ATR below close; TP = 20R above (effectively timeout); 72h research/audit horizon; one-position; fee 0.075%/side; XAUT slip 1 USD; no 5m/partial/trailing.
5. No macro trend alignment filter (all regimes); long-only.

## Results (research audit; 72h; 254d)

| period | n | net R | gross R | fee R | avg R | win | PF | maxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dev (<2026-10-16) | 31 | +5.217 | +10.070 | 4.854 | +0.168 | 38.7% | 1.31 | −6.78 |
| val (>=2026-10-16) | 14 | +8.348 | +11.139 | 2.791 | +0.596 | 28.6% | 1.78 | −5.64 |
| **full 254d** | **45** | **+13.565** | **+21.209** | **7.644** | **+0.301** | **35.6%** | **1.49** | **−6.78** |

- early (<2026-09-01): n20 **+4.22R**; current: n25 **+9.35R**.
- Quarters: Q2'26 −1.65, Q3'26 +5.95, Q4'26 +9.26 → 2/3 positive.
- TP/SL/TO: **1/22/22**; avg hold 188 bars (~47h; timeout-driven); gross > fee.
- Funnel: 559 enter signals → 514 busy → 45 filled/closed; no pending timeout (market).
- Long-only; **mean-reversion** from lower boundary; target 20R effectively timeout; DD −6.78R.

## Caveats

- n45; win 35.6%; low win/large R (not high-win/small-R); Q2'26 negative; all 254d diagnosis; no pristine OOS.
- Long-only; no short hedge; depends on mean reversion from macro VAL.
- No live binding change; no productionization; no orders; 72h is research/audit only.

## Files

- strategy: `research/step6/strategies/xaut_val_reclaim_long.py:xaut_val_reclaim_long`
- config: `research/step6/configs/xaut_val_reclaim_long.yaml`
- audit JSON: `research/step6/reports/xaut-val-reclaim-long.json`

## Production / live binding (2026-12-21)

- Production evaluator `src/pipeline/strategy_decision/xaut_val_reclaim_long.py`; release `config/strategies/xaut_val_reclaim_long_r1.yaml`.
- XAUT live binding now lists both XAUT assets: trend short (priority 10) + VAL reclaim long (priority 20); one-position/priority; no live loop/orders started.
- Production entry parity: **559/559** research enter signals; config_validate 0/0; tests 228. Live no position timeout; 72h research/audit only.
