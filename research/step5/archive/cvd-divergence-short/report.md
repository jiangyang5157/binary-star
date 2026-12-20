# BTCUSDT — CVD Divergence Short (mean-reversion / exhaustion; short-only) — research asset

- Date: 2026-12-21 (NZ)
- Data: canonical BTC 720d `data_15m_720d`, 69,398 obs (2024-12-26 23:45 → 2026-12-19 21:00 UTC), VA84.
- Status: **research asset / short-only mean-reversion/exhaustion**; not live-bound; no orders. All 720d used for diagnosis; period splits are robustness checks, not pristine OOS.
- Style: **mean-reversion / absorption short** — not high-win/small-R; win 47.6%, target 2.5R; low-med win, moderate R.

## Rules

1. At each 15m decision, use the just-closed bar.
2. New high: current bar `high >= max(previous 40 bars' high)`.
3. Flow divergence: micro `CVD state == bear` (price strength into negative flow).
4. Exhaustion: `upper_wick_ratio >= 0.3`.
5. Entry: **short market at next 15m open**.
6. SL = 4.0 × micro ATR above signal close; TP = 2.5R below; 48h timeout; one-position; fee 0.075%/side; BTC stop slippage buffer 10 USD; no 5m/partial/trailing.
7. Short-only (long mirror new-low + CVD bull was negative; not promoted).

## Results (research audit; fee 0.075%/side)

| period | n | net R | avg R | win | PF | maxDD | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---|
| dev (<2026-10-16) | 60 | +18.736 | +0.312 | 50.0% | 1.52 | −8.94 | 21/30/9 |
| val (>=2026-10-16) | 3 | +3.260 | +1.087 | 66.7% | 3.90 | −1.12 | 2/1/0 |
| **full 720d** | **63** | **+21.996** | **+0.349** | **47.6%** | **1.59** | **−8.94** | 23/31/9 |

- early 360d: n36 **+13.49R**; current 360d: n27 **+8.50R** (both positive).
- Quarter: Q1'25 −0.87, Q2'25 +2.31, Q3'25 +3.64, Q4'25 +9.45, **Q1'26 −4.17**, Q2'26 +6.72, Q3'26 +1.65, Q4'26 +3.26 → **6/8 positive**.
- avg hold 71 bars (~17.8h); short-only; gross > fee; DD −8.94R (≈4.5% at 0.5% risk).
- Without upper-wick filter: n87 +20.837R, PF1.39, DD−9.02 (broader sample, lower PF); wick filter improves PF/DD while retaining early/current positivity.

## Variants / caveats

- **Not high-win/small-R**: 47.6% win, 2.5R target; it is a short exhaustion/divergence mean-reversion asset, not the high-win small-R style. High-win/small-R mean reversion remains not found (see `mean-reversion-negative.md`).
- Short-only; no long mean-reversion asset (long mirror negative).
- All 720d used for diagnosis; quarter/early/current are robustness not pristine OOS; forward/paper needed.
- n63, ~1 trade/11.4d; Q1'26 −4.17R; selection risk after many mean-reversion tests.
- Not live; existing live binding unchanged.

## Files / reproduce

- strategy: `research/step5/strategies/extreme_cvd_short.py:extreme_cvd_short`
- config: `research/step5/configs/btc_extreme_cvd_short_wick.yaml`
- audit JSON: `research/step5/reports/btc-cvd-divergence-short.json`
- base config (no wick): `research/step5/configs/btc_extreme_cvd_short.yaml`
- CLI:
  ```bash
  python3 scripts/research_audit.py --root data_15m_720d --symbol BTCUSDT \
    --config research/step5/configs/btc_extreme_cvd_short_wick.yaml \
    --sequence-strategy research/step5/strategies/extreme_cvd_short.py:extreme_cvd_short \
    --timeout-hours 48 --split all --out /tmp/btc_cvd.md --json-out /tmp/btc_cvd.json
  ```
