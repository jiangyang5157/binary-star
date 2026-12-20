# Diagnostic Digest — xaut-val-reclaim-long

- report: `research/step6/reports/xaut-val-reclaim-long.json`
- symbol: **XAUTUSDT** · timeout: **72.0h**
- n=45 · netR=13.565 · avgR=0.301 · win=0.3556 · PF=1.4921738178244548 · feeR=7.644

## 1. Exit structure

| exit | n | share | avg R |
|---|---:|---:|---:|
| tp | 1 | 2.2% | 15.985 |
| sl | 22 | 48.9% | -1.181 |
| timeout | 22 | 48.9% | 1.071 |

## 2. TP/SL distance & exchange price band

| metric | P50 | P95 | Max |
|---|---:|---:|---:|
| TP distance % | 19.88 | 42.034 | 50.121 |
| SL distance % | 0.994 | 2.097 | 2.506 |

- filters: symbols[XAUTUSDT]; TP exceedance: **22/45**; SL: **0/45**
- approximation: filter check uses trade entry as avgPrice proxy; live preflight uses `/api/v3/avgPrice`.

## 3. Feature slices

- features: `research/step6/data/xaut_features.pkl`; joined 45/45 trades by decision_ts

### atr_percentile

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| m_atr_percentile=25-50 | 4 | 15.132 | 3.783 | 50.0% | 7.31 | 1 | 1.581 |
| m_atr_percentile=50-75 | 11 | -0.151 | -0.014 | 36.4% | 0.98 | 5 | 1.689 |
| m_atr_percentile=75-100 | 30 | -1.416 | -0.047 | 33.3% | 0.92 | 16 | 4.375 |

### h_align

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| h_align=bearish_stack | 32 | 17.561 | 0.549 | 37.5% | 1.94 | 16 | 5.38 |
| h_align=mixed | 13 | -3.997 | -0.307 | 30.8% | 0.55 | 6 | 2.265 |

### f_macro_trending

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| f_macro_trending=False | 5 | -6.333 | -1.267 | 0.0% | 0.00 | 0 | 1.333 |
| f_macro_trending=True | 40 | 19.898 | 0.497 | 40.0% | 1.94 | 22 | 6.311 |

### m_vol_state

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| m_vol_state=compressing | 3 | -0.957 | -0.319 | 33.3% | 0.62 | 1 | 0.781 |
| m_vol_state=expanding | 22 | 22.218 | 1.01 | 45.5% | 3.19 | 13 | 3.447 |
| m_vol_state=extreme | 4 | -3.172 | -0.793 | 0.0% | 0.00 | 2 | 0.998 |
| m_vol_state=normal | 16 | -4.525 | -0.283 | 31.2% | 0.61 | 6 | 2.419 |

### h_adx_state

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| h_adx_state=trending | 35 | 24.783 | 0.708 | 45.7% | 2.52 | 21 | 5.438 |
| h_adx_state=weak | 10 | -11.219 | -1.122 | 0.0% | 0.00 | 1 | 2.207 |

### hour_utc

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| hour=00-06 | 9 | 0.291 | 0.032 | 33.3% | 1.05 | 4 | 1.326 |
| hour=06-12 | 8 | -8.312 | -1.039 | 12.5% | 0.01 | 1 | 1.521 |
| hour=12-18 | 22 | 23.919 | 1.087 | 45.5% | 3.67 | 14 | 3.35 |
| hour=18-24 | 6 | -2.334 | -0.389 | 33.3% | 0.43 | 3 | 1.447 |

## 4. Time stability

| quarter | n | net R | win | PF | timeout |
|---|---:|---:|---:|---:|---:|
| 2026Q2 | 17 | -1.648 | 35.3% | 0.85 | 8 |
| 2026Q3 | 10 | 5.952 | 40.0% | 2.63 | 8 |
| 2026Q4 | 18 | 9.261 | 33.3% | 1.70 | 6 |

- max losing streak: **5**

### Worst 5 trades

| utc | side | exit | pnl R | fee R | bars |
|---|---|---|---:|---:|---:|
| 2026-09-27T22:30:00+00:00 | long | sl | -1.509 | 0.509 | 8 |
| 2026-10-05T00:00:00+00:00 | long | sl | -1.334 | 0.334 | 17 |
| 2026-10-26T09:30:00+00:00 | long | sl | -1.279 | 0.279 | 17 |
| 2026-06-03T22:45:00+00:00 | long | sl | -1.224 | 0.224 | 152 |
| 2026-05-27T06:15:00+00:00 | long | sl | -1.202 | 0.202 | 18 |

## Flags

- timeout share 22/45 > 20%
- TP outside price band: 22/45
- negative quarter(s)

_Deterministic diagnostic digest; no LLM; no live execution; read-only._
