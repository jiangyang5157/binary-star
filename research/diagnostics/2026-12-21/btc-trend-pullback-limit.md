# Diagnostic Digest — btc-trend-pullback-limit

- report: `research/step5/reports/btc-trend-pullback-limit.json`
- symbol: **BTCUSDT** · timeout: **72.0h**
- n=49 · netR=40.395 · avgR=0.824 · win=0.3265 · PF=1.9944696075494281 · feeR=13.868

## 1. Exit structure

| exit | n | share | avg R |
|---|---:|---:|---:|
| tp | 14 | 28.6% | 5.506 |
| sl | 32 | 65.3% | -1.268 |
| timeout | 3 | 6.1% | 1.294 |

## 2. TP/SL distance & exchange price band

| metric | P50 | P95 | Max |
|---|---:|---:|---:|
| TP distance % | 3.462 | 11.789 | 16.441 |
| SL distance % | 0.577 | 1.965 | 2.74 |

- filters: symbols[BTCUSDT]; TP exceedance: **0/49**; SL: **0/49**
- approximation: filter check uses trade entry as avgPrice proxy; live preflight uses `/api/v3/avgPrice`.

## 3. Feature slices

- features: `research/step5/data/btc_720d_features.pkl`; joined 49/49 trades by decision_ts

### atr_percentile

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| m_atr_percentile=0-25 | 23 | 29.269 | 1.273 | 39.1% | 2.50 | 0 | 8.99 |
| m_atr_percentile=25-50 | 10 | 1.56 | 0.156 | 20.0% | 1.16 | 0 | 2.179 |
| m_atr_percentile=50-75 | 8 | -4.249 | -0.531 | 12.5% | 0.39 | 2 | 1.526 |
| m_atr_percentile=75-100 | 8 | 13.815 | 1.727 | 50.0% | 4.10 | 1 | 1.173 |

### h_align

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| h_align=bearish_stack | 28 | 26.468 | 0.945 | 35.7% | 2.26 | 3 | 7.57 |
| h_align=bullish_stack | 21 | 13.927 | 0.663 | 28.6% | 1.71 | 0 | 6.298 |

### f_macro_trending

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| f_macro_trending=True | 49 | 40.395 | 0.824 | 32.6% | 1.99 | 3 | 13.868 |

### m_vol_state

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| m_vol_state=compressing | 26 | 21.777 | 0.838 | 30.8% | 1.99 | 1 | 8.104 |
| m_vol_state=expanding | 3 | 3.56 | 1.187 | 33.3% | 2.59 | 0 | 0.379 |
| m_vol_state=normal | 20 | 15.058 | 0.753 | 35.0% | 1.92 | 2 | 5.386 |

### h_adx_state

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| h_adx_state=trending | 45 | 38.758 | 0.861 | 33.3% | 2.03 | 2 | 11.665 |
| h_adx_state=weak | 4 | 1.637 | 0.409 | 25.0% | 1.52 | 1 | 2.203 |

### hour_utc

| bucket | n | net R | avg R | win | PF | timeout | feeR |
|---|---:|---:|---:|---:|---:|---:|---:|
| hour=00-06 | 15 | 13.362 | 0.891 | 33.3% | 2.18 | 2 | 4.294 |
| hour=06-12 | 15 | -0.045 | -0.003 | 20.0% | 1.00 | 0 | 5.158 |
| hour=12-18 | 10 | 24.382 | 2.438 | 60.0% | 5.77 | 1 | 2.314 |
| hour=18-24 | 9 | 2.696 | 0.3 | 22.2% | 1.31 | 0 | 2.101 |

## 4. Time stability

| quarter | n | net R | win | PF | timeout |
|---|---:|---:|---:|---:|---:|
| 2025Q1 | 6 | 6.711 | 33.3% | 2.48 | 0 |
| 2025Q2 | 7 | 11.825 | 42.9% | 3.33 | 0 |
| 2025Q3 | 5 | -7.134 | 0.0% | 0.00 | 0 |
| 2025Q4 | 6 | 5.557 | 33.3% | 2.10 | 0 |
| 2026Q1 | 6 | 13.411 | 50.0% | 4.96 | 0 |
| 2026Q2 | 11 | 2.062 | 27.3% | 1.20 | 1 |
| 2026Q3 | 5 | 0.771 | 20.0% | 1.19 | 1 |
| 2026Q4 | 3 | 7.192 | 66.7% | 7.41 | 1 |

- max losing streak: **11**

### Worst 5 trades

| utc | side | exit | pnl R | fee R | bars |
|---|---|---|---:|---:|---:|
| 2025-09-13T07:15:00+00:00 | long | sl | -1.65 | 0.65 | 36 |
| 2025-12-27T10:00:00+00:00 | short | sl | -1.646 | 0.646 | 48 |
| 2026-05-16T20:30:00+00:00 | short | sl | -1.585 | 0.585 | 54 |
| 2025-09-16T13:15:00+00:00 | long | sl | -1.432 | 0.432 | 1 |
| 2025-07-04T01:15:00+00:00 | long | sl | -1.42 | 0.42 | 5 |

## Flags

- negative quarter(s)

_Deterministic diagnostic digest; no LLM; no live execution; read-only._
