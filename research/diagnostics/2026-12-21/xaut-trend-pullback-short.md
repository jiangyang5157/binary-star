# Diagnostic Digest — xaut-trend-pullback-short

- report: `research/step6/reports/xaut-trend-pullback-short.json`
- symbol: **XAUTUSDT** · timeout: **72.0h**
- n=49 · netR=32.724 · avgR=0.668 · win=0.3878 · PF=1.9483275990059086 · feeR=12.806

## 1. Exit structure

| exit | n | share | avg R |
|---|---:|---:|---:|
| tp | 2 | 4.1% | 15.277 |
| sl | 27 | 55.1% | -1.25 |
| timeout | 20 | 40.8% | 1.796 |

## 2. TP/SL distance & exchange price band

| metric | P50 | P95 | Max |
|---|---:|---:|---:|
| TP distance % | 17.737 | 28.562 | 37.233 |
| SL distance % | 0.887 | 1.428 | 1.862 |

- filters: symbols[XAUTUSDT]; TP exceedance: **16/49**; SL: **0/49**
- approximation: filter check uses trade entry as avgPrice proxy; live preflight uses `/api/v3/avgPrice`.

## 3. Feature slices

- features: `research/step6/data/xaut_features.pkl`; joined 49/49 trades by decision_ts

### atr_percentile

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| m_atr_percentile=50-75 | 24 | 31.38 | 1.307 | 45.8% | 2.88 | 10 | 8.804 |
| m_atr_percentile=75-100 | 25 | 1.344 | 0.054 | 32.0% | 1.08 | 10 | 4.002 |

### h_align

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| h_align=bearish_stack | 49 | 32.724 | 0.668 | 38.8% | 1.95 | 20 | 12.806 |

### f_macro_trending

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| f_macro_trending=False | 14 | 33.382 | 2.384 | 64.3% | 5.94 | 7 | 5.767 |
| f_macro_trending=True | 35 | -0.658 | -0.019 | 28.6% | 0.98 | 13 | 7.038 |

### m_vol_state

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| m_vol_state=compressing | 6 | -1.988 | -0.331 | 16.7% | 0.67 | 1 | 1.303 |
| m_vol_state=expanding | 21 | 6.262 | 0.298 | 28.6% | 1.34 | 6 | 6.602 |
| m_vol_state=extreme | 6 | 19.47 | 3.245 | 50.0% | 8.33 | 3 | 2.511 |
| m_vol_state=normal | 16 | 8.98 | 0.561 | 56.2% | 2.22 | 10 | 2.39 |

### h_adx_state

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| h_adx_state=trending | 30 | -2.912 | -0.097 | 26.7% | 0.88 | 10 | 5.969 |
| h_adx_state=weak | 19 | 35.636 | 1.876 | 57.9% | 4.78 | 10 | 6.837 |

### hour_utc

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| hour=00-06 | 11 | 2.533 | 0.23 | 36.4% | 1.34 | 5 | 1.634 |
| hour=06-12 | 18 | 4.25 | 0.236 | 44.4% | 1.35 | 9 | 4.736 |
| hour=12-18 | 15 | 26.838 | 1.789 | 40.0% | 3.66 | 5 | 5.152 |
| hour=18-24 | 5 | -0.897 | -0.179 | 20.0% | 0.82 | 1 | 1.284 |

## 4. Time stability

| quarter | n | net R | win | PF | timeout |
|---|---:|---:|---:|---:|---:|
| 2026Q2 | 15 | 2.015 | 40.0% | 1.23 | 8 |
| 2026Q3 | 18 | 20.714 | 33.3% | 2.49 | 5 |
| 2026Q4 | 16 | 9.995 | 43.8% | 1.84 | 7 |

- max losing streak: **7**

### Worst 5 trades

| utc | side | exit | pnl R | fee R | bars |
|---|---|---|---:|---:|---:|
| 2026-10-04T17:45:00+00:00 | short | sl | -2.097 | 1.097 | 15 |
| 2026-09-06T07:30:00+00:00 | short | sl | -1.834 | 0.834 | 162 |
| 2026-10-18T10:45:00+00:00 | short | sl | -1.694 | 0.694 | 38 |
| 2026-07-19T22:45:00+00:00 | short | sl | -1.425 | 0.425 | 2 |
| 2026-08-03T10:45:00+00:00 | short | sl | -1.277 | 0.277 | 97 |

## Flags

- timeout share 20/49 > 20%
- TP outside price band: 16/49

_Deterministic diagnostic digest; no LLM; no live execution; read-only._
