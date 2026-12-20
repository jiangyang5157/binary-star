# BTCUSDT — Trend Pullback Limit (trend-following, long+short) — research asset

- Date: 2026-12-20 (NZ)
- Data: canonical **BTC 720d** `data_15m_720d`, 69,398 obs (2024-12-26 23:45 → 2026-12-19 21:00 UTC), VA84, macro 1h×336.
- Status: **research candidate / asset**; not live-bound; no orders. All 720d was used for diagnosis; period splits are robustness checks, not a pristine holdout.

## Rules

1. Macro regime: 1h EMA alignment = `bullish_stack` (long) or `bearish_stack` (short); additionally `macro_trending` flag (`macro ADX` trending) is required.
2. Direction filter: long price > micro EMA200 and > EMA55; short price < EMA200 and < EMA55.
3. Pullback: long RSI14 < 50 and close > EMA21; short RSI14 > 50 and close < EMA21.
4. **Entry: LIMIT at micro EMA21**; pending timeout 120 min; if not touched within 120m, order expires (busy).
5. SL = 2.5 × micro ATR from limit; TP = 6R (TP distance = 6 × stop distance); 48h timeout; one-position; market or limit; no 5m/partial/trailing.
6. Exit: fixed SL/TP; 48h timeout; fee 0.075%/side; BTC stop slippage buffer 10 USD.

## Results (research audit; fee 0.075%/side)

| period | n | net R | gross R | fee R | avg R | win | PF | maxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dev (<2026-10-16) | 46 | +33.679 | +46.921 | 13.243 | +0.732 | 32.6% | 1.87 | −14.34 |
| val (>=2026-10-16) | 3 | +0.197 | +0.822 | 0.625 | +0.066 | 33.3% | 1.16 | −1.21 |
| **full 720d** | **49** | **+33.876** | **+47.744** | **13.868** | **+0.691** | **32.7%** | **1.85** | **−14.34** |

- early 360d (2024-12→2025-12): n23 **+16.76R**; current 360d (2025-12→2026-12): n26 **+17.12R**.
- **By side**: long n21 **+11.33R** (PF1.58), short n28 **+22.55R** (PF2.11) — **both sides positive**.
- Quarter: Q1'25 +7.46, Q2'25 +9.23, **Q3'25 −7.13**, Q4'25 +5.56, Q1'26 +13.41, Q2'26 +3.23, Q3'26 +1.93, Q4'26 +0.20 → **7/8 positive**.
- TP/SL/TO 12/31/6; avg hold 59 bars (~14.7h); risk 0.5%/trade → maxDD −14.34R ≈ −7.2% equity (research).
- gross > fee; no lookahead: observation at ts uses last closed bar; limit entry on next bars; SL-before-TP; gap stop+slip; timeout as audit.

## Variants / selection context

- Without `macro_trending`: n57 +34.05R, PF1.67, DD−8.2R (lab; early/current both positive; recent weakness).
- With `macro_trending`: n49 +33.88R, PF1.85, DD−14.34R; better PF; both sides positive; val small positive.
- Stop/target: s2.5/t6 is the core; s3.5/t6 with ER-filter subset n28 +32.8R but fewer trades; not chosen.
- All 720d diagnosis: simple market breakout/tight-stop and mean-reversion variants failed after next-open entry corrected; see `research/step5/data/explore*_results.csv` and `explore*.py`.

## Caveats

- n49, win 32.7% — low win / large R trend profile; requires discipline; DD −14.3R; Q3'25 −7.1R.
- **All 720d was used to discover this; no pristine OOS.** Early/current and quarter splits are robustness only; forward/paper needed.
- Short side contributes more; long side positive but thin (n21 +11.33R).
- Limit at EMA21 + 120m pending: some signals expire (69 enters, 19 busy, 49 trades). Need paper fill validation.
- Not live; existing live binding unchanged.

## Files / reproduce

- strategy: `research/step5/strategies/trend_pullback_limit.py:trend_pullback_limit`
- config: `research/step5/configs/btc_trend_pullback_limit_trending.yaml`
- audit JSON: `research/step5/reports/btc-trend-pullback-limit.json`
- CLI:
  ```bash
  python3 scripts/research_audit.py --root data_15m_720d --symbol BTCUSDT \
    --config research/step5/configs/btc_trend_pullback_limit_trending.yaml \
    --sequence-strategy research/step5/strategies/trend_pullback_limit.py:trend_pullback_limit \
    --timeout-hours 48 --split all --out /tmp/btc_tpl.md --json-out /tmp/btc_tpl.json
  ```


## Expanding-window walk-forward

`walkforward.py`: expanding train from 2024-12-27; test quarters 2025Q3–2026Q4; parameter grid (rsi 45/55,48/52,50/50,52/48; stop 2.5/3.5; target 5/6/8; macro_trending false/true). Training picks best net R with n≥8; test is next quarter.

| test fold | selected params | test n | test net R | test PF |
|---|---|---:|---:|---:|
| 2025Q3 | rsi50/50 s2.5 t8 no-trending | 5 | −7.176 | 0.00 |
| 2025Q4 | rsi50/50 s2.5 t8 no-trending | 6 | +0.656 | 1.10 |
| 2026Q1 | rsi50/50 s2.5 t6 no-trending | 6 | +13.788 | 5.06 |
| 2026Q2 | rsi50/50 s2.5 t6 no-trending | 12 | +9.128 | 1.88 |
| 2026Q3 | rsi50/50 s2.5 t6 no-trending | 7 | −3.752 | 0.56 |
| 2026Q4 | rsi50/50 s2.5 t6 no-trending | 4 | −1.276 | 0.61 |

- **Fixed current candidate** (rsi50/50 s2.5 t6 + macro_trending) across the same test folds: n36 **+15.61R**, avg +0.434, PF **1.47**, maxDD −10.6R; Q3'25 −7.18, Q4'25 +5.64, Q1'26 +13.79, Q2'26 +3.47, Q3'26 −0.51, Q4'26 +0.40.
- **Walk-forward-selected** aggregate: n40 **+11.37R**, avg +0.284, PF **1.29**, DD −12.1R.
- Interpretation: the candidate is positive over the walk-forward test period, but Q3'25 is a clear bad quarter and recent 2026Q3/Q4 are slightly negative; edge is not uniform. Candidate remains research asset, not live; all-720d design used; forward/paper needed.

## Timeout sensitivity

See `btc-timeout-sensitivity.md` (exact 24h-multiple sweep): 72h is the best balance (+40.39R, PF1.99, same DD), 96h close (+38.44R); 48h current +33.88R. Post-hoc same-720d evidence; do not switch live/audit without forward; live has no position timeout.
