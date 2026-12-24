# BTCUSDT Blind 20-Point 1v1 Benchmark: Current Model vs DeepSeek Flash

- **Dataset**: 20 uniformly sampled Light-Gate BTC cutoffs from `stage1_v1_with_fc` (frozen `v1` prompt + Step2 Observation + TimesFM forecast, zero lookahead).
- **Evaluator**: `runner.finalize_model_response` + `evaluate_llm_records` (`simulate_selected`, 15m bars, Spot Margin cost model, 72h timeout).

## Head-to-Head Summary

| Metric | DeepSeek Flash (20 pts) | Current Model (20 pts) |
|---|---|---|
| Valid JSON / Schema OK | 20/20 | 20/20 |
| HOLD Rate | 5/20 (25.0%) | 3/20 (15.0%) |
| LIMIT (Long / Short) | 15 (6L / 9S) | 17 (6L / 11S) |
| Hard-Guard Pass Rate | 11/15 (73.3%) | 14/17 (82.3%) |
| Median Stop Distance | 0.705% | 0.901% |
| Median fee_r | 0.213 | 0.166 |
| Median Gross R:R | 1.92 | 2.04 |
| CF Fill Rate (All LIMIT) | 73.3% | 76.5% |
| **CF All Filled** | n=11, net=-1.944R (gross=+0.476R, fee=2.419R), win=36.4%, PF=0.769, maxDD=-4.769R | n=13, net=-3.308R (gross=-0.981R, fee=2.327R), win=30.8%, PF=0.68, maxDD=-6.730R |
| **CF Hard-Guard Filled** | n=8, net=-3.684R (gross=-2.427R, fee=1.258R), win=25.0%, PF=0.466, maxDD=-5.199R | n=10, net=-5.496R (gross=-4.000R, fee=1.496R), win=20.0%, PF=0.392, maxDD=-7.461R |
| **1-Pos Raw** | n=11, net=-1.944R (gross=+0.476R, fee=2.419R), win=36.4%, PF=0.769, maxDD=-4.769R | n=13, net=-3.308R (gross=-0.981R, fee=2.327R), win=30.8%, PF=0.68, maxDD=-6.730R |
| **1-Pos Hard-Guard** | n=8, net=-3.684R (gross=-2.427R, fee=1.258R), win=25.0%, PF=0.466, maxDD=-5.199R | n=10, net=-5.496R (gross=-4.000R, fee=1.496R), win=20.0%, PF=0.392, maxDD=-7.461R |
| Long Side (CF All) | n=5, net=-3.582R (gross=-2.273R, fee=1.309R), win=20.0%, PF=0.297, maxDD=-5.097R | n=4, net=-4.794R (gross=-4.000R, fee=0.794R), win=0.0%, PF=0.0, maxDD=-4.794R |
| Short Side (CF All) | n=6, net=+1.639R (gross=+2.748R, fee=1.110R), win=50.0%, PF=1.494, maxDD=-3.318R | n=9, net=+1.486R (gross=+3.019R, fee=1.533R), win=44.4%, PF=1.268, maxDD=-4.321R |
| Market-Entry Sensitivity (All) | {'n': 0} | {'n': 0} |
| Market-Entry Sensitivity (Guard) | {'n': 0} | {'n': 0} |

## Agreement (20 pts)
- Both HOLD: 2, Same-side LIMIT: 14, Opposite-side LIMIT: 0, DS-only LIMIT: 1, Current-only LIMIT: 3

## Per-Point Breakdown

| # | UTC Cutoff | DeepSeek Flash | Current Model |
|---|---|---|---|
| 0 | 2026-09-01 09:00 | short (BLK, fee=0.33) → tp +1.31R | short (OK, fee=0.23) → tp +1.97R |
| 1 | 2026-09-07 09:00 | short (BLK, fee=0.35) → pending | short (BLK, fee=0.27) → tp +1.46R |
| 2 | 2026-09-13 17:00 | HOLD | HOLD |
| 3 | 2026-09-18 09:00 | long (OK, fee=0.21) → tp +1.51R | long (OK, fee=0.17) → pending |
| 4 | 2026-09-22 01:00 | long (OK, fee=0.21) → pending | long (OK, fee=0.12) → pending |
| 5 | 2026-09-27 09:00 | long (BLK, fee=0.52) → sl -1.52R | long (BLK, fee=0.30) → sl -1.30R |
| 6 | 2026-10-02 05:00 | long (OK, fee=0.18) → sl -1.18R | long (OK, fee=0.16) → sl -1.16R |
| 7 | 2026-10-07 13:00 | short (OK, fee=0.22) → pending | short (OK, fee=0.17) → pending |
| 8 | 2026-10-12 17:00 | HOLD | short (BLK, fee=0.26) → tp +2.03R |
| 9 | 2026-10-19 01:00 | long (OK, fee=0.23) → sl -1.23R | HOLD |
| 10 | 2026-10-26 01:00 | short (BLK, fee=0.31) → tp +1.95R | short (OK, fee=0.22) → sl -1.22R |
| 11 | 2026-10-30 17:00 | short (OK, fee=0.23) → pending | short (OK, fee=0.11) → pending |
| 12 | 2026-11-04 21:00 | long (OK, fee=0.17) → sl -1.17R | long (OK, fee=0.14) → sl -1.14R |
| 13 | 2026-11-10 05:00 | HOLD | short (OK, fee=0.22) → tp +1.58R |
| 14 | 2026-11-15 01:00 | short (OK, fee=0.15) → tp +1.70R | short (OK, fee=0.11) → sl -1.11R |
| 15 | 2026-11-20 17:00 | short (OK, fee=0.12) → sl -1.12R | short (OK, fee=0.08) → sl -1.08R |
| 16 | 2026-11-25 17:00 | short (OK, fee=0.11) → sl -1.11R | short (OK, fee=0.11) → sl -1.11R |
| 17 | 2026-12-02 05:00 | HOLD | long (OK, fee=0.19) → sl -1.19R |
| 18 | 2026-12-05 13:00 | short (OK, fee=0.08) → sl -1.08R | short (OK, fee=0.02) → sl -1.02R |
| 19 | 2026-12-13 13:00 | HOLD | HOLD |
