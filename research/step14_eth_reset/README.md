# Step14 — ETH fresh long+short R&D (EMA21/55 default; EMA8 optional; EMA200 excluded)

**Status: initial scan only; no Gate PASS yet; ETH live `eth_funding_short` untouched.**

## Setup

- ETH 720d futures observations: 68,150; features `research/step9_eth_fut/data/eth_fut_funding_features.pkl` (68,149 rows).
- No raw re-pull/obs rebuild; 21/55 default; 8 optional; 200 not used.
- Families: breakout (BRK), pullback (PB), prior-day VAH/VAL (PDVA), funding extremes (FUND); long+short; session/ATR/volume/VP/trend.

## Initial scan highlights

| family/candidate | no-timeout | notes |
|---|---|---|
| FUND ma2_px55 london_ny atr60 s5 t4 | n52 +38.62R PF2.11 DD−6.97 boot +0.178 | lab looked strong; **exact Gate below rejected** |
| BRK ma3_slope weekday n96 atr40 vr1.2 s3 t4 | n233 +54.44R PF1.29 DD−20.52; long +21.13 / short +33.31 | high n, both sides; not Gate |
| PDVA ma2 all atr20 s5 t4 | n110 +60.10R PF1.76 DD−11.79; long +37.48 / short +22.62 | both sides; std boot likely weak |
| PDVA ma2 london_ny atr60 s5 t4 | n52 +44.48R PF2.32 DD−5.35; long +17.12 / short +27.36 | both sides |
| FUND ma2_px55 ny_overlap atr20 s5 t4 | n45 +35.57R PF2.19 DD−5.48; long +12.38 / short +23.18 | lab only |

`scan_results.csv`, `std_top_results.csv`.

## Gate attempt: funding-extreme candidate REJECT

Candidate: EMA21>EMA55 & close>EMA55 long (mirror short), London/NY weekdays 07–21 UTC, funding 90-event percentile ≤15 long / >85 short, ATR pct≥60, stop 5×micro ATR, TP 4R, market, no timeout.

- `reports/eth-fund-extreme-ma2px55-london-atr60-s5-t4.*` — **Gate REJECT**:
  - standard: n64, net **+19.215R**, PF1.56, boot **−0.0379**, quarter .875;
  - no-timeout: n49, net **+15.149R**, PF1.46, boot **−0.1895**, quarter .625;
  - tp/sl fail 0/0.
- Lab scan had shown n52/+38.6R/boot+.178; **lab not authoritative**.

### Root cause of lab vs Gate mismatch (funding)

`eth_fut_funding_features.pkl`'s `f_pct90` does **not** equal observation `positioning.funding_rate.percentile_90e` on the same bars:
- 68,149 common rows; max diff 35.56 percentile points; **29,182 rows differ by >1**; corr 0.989.
- Exact Gate/release path reads observation `percentile_90e`; scans used `f_pct90`; therefore funding-family lab results are not reliable until merged to the observation field.
- Need re-run funding scan with observation `percentile_90e` (or rebuild a research feature from observations) before judging funding candidates.

## Current state

- No ETH Gate-ready long or short yet.
- **ETH live `eth_funding_short_r1` unchanged** (old 200-based strategy); no live/binding changes; no orders.
- Next: fix funding feature (merge observation percentile_90e), re-scan FUND; dual-horizon screen BRK/PDVA; Gate top candidates.
