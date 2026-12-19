# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/xaut_round5_macro_filters.yaml`; split=val; symbols=['XAUTUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## xaut_ma1_short_allfilters / XAUTUSDT / val

- strategy=ema_trend; hash=`f06004159e8e`; macro age1 short + exclude extreme vol & squeeze + max_adx30

- **P&L**：n=14; win=50.0%; **netR=1.980**; grossR=5.968; feeR=3.988; avgR=0.141; avgWin=1.63; avgLoss=-1.34; payoff=1.21; **PF=1.21**; worst=-1.76; maxConsecLoss=3; maxDD=-3.63; TP/SL/trail=7/7/0
- **Funnel**：enter=33; busy=18; active=15; filled=15; timeout=0; fill_rate=100.0%; signal_fill=45.5%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 33 == 18+15
- ✅ funnel: active == timeout + filled — 15 == 0+15
- ✅ funnel: filled == closed + open_end — 15 == 14+1
- ✅ all trade integrity checks — no errors

### by side（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| short | 14 | 1.980 | 5.968 | 3.988 | 50.0% | 0.141 | 1.63 | -1.34 | 1.21 | 1.21 | -1.76 |

### by exit_reason（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 7 | -9.411 | -7.000 | 2.411 | 0.0% | -1.344 | — | -1.34 | — | 0.00 | -1.76 |
| tp | 7 | 11.391 | 12.968 | 1.576 | 100.0% | 1.627 | 1.63 | — | — | — | 0.88 |

### by macro_regime（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| range | 10 | 3.779 | 6.788 | 3.009 | 60.0% | 0.378 | 1.57 | -1.42 | 1.11 | 1.67 | -1.76 |
| trend_down | 4 | -1.799 | -0.820 | 0.979 | 25.0% | -0.450 | 1.95 | -1.25 | 1.56 | 0.52 | -1.31 |

### by adx_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20-25 | 2 | 0.498 | 1.180 | 0.681 | 50.0% | 0.249 | 1.95 | -1.45 | 1.34 | 1.34 | -1.45 |
| 25-30 | 3 | 0.882 | 1.554 | 0.672 | 66.7% | 0.294 | 1.03 | -1.18 | 0.87 | 1.75 | -1.18 |
| 30+ | 3 | -4.251 | -3.000 | 1.251 | 0.0% | -1.417 | — | -1.42 | — | 0.00 | -1.76 |
| <20 | 6 | 4.850 | 6.234 | 1.384 | 66.7% | 0.808 | 1.84 | -1.26 | 1.46 | 2.92 | -1.26 |

### by vol_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 2 | 0.490 | 0.988 | 0.499 | 50.0% | 0.245 | 1.75 | -1.26 | 1.39 | 1.39 | -1.26 |
| expanding | 3 | -3.941 | -3.000 | 0.941 | 0.0% | -1.314 | — | -1.31 | — | 0.00 | -1.45 |
| normal | 9 | 5.431 | 7.979 | 2.548 | 66.7% | 0.603 | 1.61 | -1.40 | 1.15 | 2.29 | -1.76 |

### by squeeze_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 14 | 1.980 | 5.968 | 3.988 | 50.0% | 0.141 | 1.63 | -1.34 | 1.21 | 1.21 | -1.76 |

### by fill_wait_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 14 | 1.980 | 5.968 | 3.988 | 50.0% | 0.141 | 1.63 | -1.34 | 1.21 | 1.21 | -1.76 |

### by hold_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 1 | -1.306 | -1.000 | 0.306 | 0.0% | -1.306 | — | -1.31 | — | 0.00 | -1.31 |
| 2-4 | 1 | -1.758 | -1.000 | 0.758 | 0.0% | -1.758 | — | -1.76 | — | 0.00 | -1.76 |
| 20+ | 12 | 5.043 | 7.968 | 2.925 | 58.3% | 0.420 | 1.63 | -1.27 | 1.28 | 1.79 | -1.45 |

### by hour_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 6 | -2.102 | 0.041 | 2.142 | 33.3% | -0.350 | 1.80 | -1.43 | 1.26 | 0.63 | -1.76 |
| 16-23 | 3 | -0.774 | -0.012 | 0.762 | 33.3% | -0.258 | 1.75 | -1.26 | 1.39 | 0.69 | -1.26 |
| 8-15 | 5 | 4.855 | 5.939 | 1.084 | 80.0% | 0.971 | 1.51 | -1.18 | 1.28 | 5.11 | -1.18 |

### Trade ledger（XAUTUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 10-19 14:00 | short | ema_trend | 4141.10 | 4102.39 | tp | +0.88 | +1.12 | 0.24 | 1 | 245 | 28.73 | range | normal | normal |
| 10-27 07:00 | short | ema_trend | 4004.80 | 4022.46 | sl | -1.45 | -1.00 | 0.45 | 1 | 22 | 22.25 | range | expanding | normal |
| 10-28 07:00 | short | ema_trend | 4030.89 | 4041.53 | sl | -1.76 | -1.00 | 0.76 | 1 | 4 | 34.72 | range | normal | normal |
| 10-29 04:00 | short | ema_trend | 4031.06 | 3959.72 | tp | +1.65 | +1.86 | 0.21 | 1 | 128 | 14.79 | range | normal | normal |
| 11-10 10:00 | short | ema_trend | 4067.57 | 4020.96 | tp | +1.18 | +1.43 | 0.25 | 1 | 25 | 25.65 | range | normal | normal |
| 11-16 21:00 | short | ema_trend | 3837.24 | 3866.40 | sl | -1.26 | -1.00 | 0.26 | 1 | 33 | 12.85 | trend_down | normal | normal |
| 11-17 19:00 | short | ema_trend | 3841.62 | 3777.14 | tp | +1.75 | +1.99 | 0.24 | 1 | 33 | 14.46 | range | compressing | normal |
| 11-22 05:00 | short | ema_trend | 3528.89 | 3551.98 | sl | -1.31 | -1.00 | 0.31 | 1 | 19 | 33.34 | trend_down | expanding | normal |
| 11-24 14:00 | short | ema_trend | 3606.40 | 3530.68 | tp | +1.92 | +2.13 | 0.20 | 1 | 44 | 15.64 | range | normal | normal |
| 11-30 08:00 | short | ema_trend | 3646.15 | 3567.42 | tp | +2.05 | +2.26 | 0.21 | 1 | 173 | 15.20 | range | normal | normal |
| 12-04 05:00 | short | ema_trend | 3655.39 | 3694.37 | sl | -1.19 | -1.00 | 0.19 | 1 | 34 | 37.20 | range | normal | normal |
| 12-08 19:30 | short | ema_trend | 3748.27 | 3776.91 | sl | -1.26 | -1.00 | 0.26 | 1 | 77 | 7.83 | range | compressing | normal |
| 12-11 15:00 | short | ema_trend | 3673.01 | 3713.35 | sl | -1.18 | -1.00 | 0.18 | 1 | 209 | 26.33 | trend_down | expanding | normal |
| 12-16 03:00 | short | ema_trend | 3676.00 | 3605.63 | tp | +1.95 | +2.18 | 0.23 | 1 | 51 | 24.55 | trend_down | normal | normal |

