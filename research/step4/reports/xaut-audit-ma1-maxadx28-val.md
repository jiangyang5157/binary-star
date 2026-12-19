# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/xaut_round6_filters2.yaml`; split=val; symbols=['XAUTUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## xaut_ma1_allfilters_maxadx28 / XAUTUSDT / val

- strategy=ema_trend; hash=`37bf046923ba`; allfilters but max_adx28

- **P&L**：n=13; win=53.8%; **netR=4.116**; grossR=8.006; feeR=3.890; avgR=0.317; avgWin=1.76; avgLoss=-1.37; payoff=1.29; **PF=1.50**; worst=-1.76; maxConsecLoss=2; maxDD=-3.21; TP/SL/trail=7/6/0
- **Funnel**：enter=29; busy=15; active=14; filled=14; timeout=0; fill_rate=100.0%; signal_fill=48.3%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 29 == 15+14
- ✅ funnel: active == timeout + filled — 14 == 0+14
- ✅ funnel: filled == closed + open_end — 14 == 13+1
- ✅ all trade integrity checks — no errors

### by side（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| short | 13 | 4.116 | 8.006 | 3.890 | 53.8% | 0.317 | 1.76 | -1.37 | 1.29 | 1.50 | -1.76 |

### by exit_reason（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 6 | -8.224 | -6.000 | 2.224 | 0.0% | -1.371 | — | -1.37 | — | 0.00 | -1.76 |
| tp | 7 | 12.340 | 14.006 | 1.666 | 100.0% | 1.763 | 1.76 | — | — | — | 1.18 |

### by macro_regime（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| range | 8 | 4.087 | 6.669 | 2.582 | 62.5% | 0.511 | 1.71 | -1.49 | 1.15 | 1.91 | -1.76 |
| trend_down | 5 | 0.030 | 1.337 | 1.307 | 40.0% | 0.006 | 1.89 | -1.25 | 1.51 | 1.01 | -1.31 |

### by adx_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20-25 | 3 | 2.327 | 3.337 | 1.010 | 66.7% | 0.776 | 1.89 | -1.45 | 1.30 | 2.60 | -1.45 |
| 25-30 | 2 | 0.002 | 0.434 | 0.432 | 50.0% | 0.001 | 1.18 | -1.18 | 1.00 | 1.00 | -1.18 |
| 30+ | 2 | -3.063 | -2.000 | 1.063 | 0.0% | -1.532 | — | -1.53 | — | 0.00 | -1.76 |
| <20 | 6 | 4.850 | 6.234 | 1.384 | 66.7% | 0.808 | 1.84 | -1.26 | 1.46 | 2.92 | -1.26 |

### by vol_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 3 | 2.318 | 3.146 | 0.827 | 66.7% | 0.773 | 1.79 | -1.26 | 1.42 | 2.84 | -1.26 |
| expanding | 3 | -3.941 | -3.000 | 0.941 | 0.0% | -1.314 | — | -1.31 | — | 0.00 | -1.45 |
| normal | 7 | 5.739 | 7.860 | 2.121 | 71.4% | 0.820 | 1.75 | -1.51 | 1.16 | 2.90 | -1.76 |

### by squeeze_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 13 | 4.116 | 8.006 | 3.890 | 53.8% | 0.317 | 1.76 | -1.37 | 1.29 | 1.50 | -1.76 |

### by fill_wait_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 13 | 4.116 | 8.006 | 3.890 | 53.8% | 0.317 | 1.76 | -1.37 | 1.29 | 1.50 | -1.76 |

### by hold_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 1 | -1.306 | -1.000 | 0.306 | 0.0% | -1.306 | — | -1.31 | — | 0.00 | -1.31 |
| 2-4 | 1 | -1.758 | -1.000 | 0.758 | 0.0% | -1.758 | — | -1.76 | — | 0.00 | -1.76 |
| 20+ | 11 | 7.179 | 10.006 | 2.826 | 63.6% | 0.653 | 1.76 | -1.29 | 1.37 | 2.39 | -1.45 |

### by hour_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 6 | 0.914 | 3.198 | 2.284 | 50.0% | 0.152 | 1.81 | -1.51 | 1.20 | 1.20 | -1.76 |
| 16-23 | 3 | -0.774 | -0.012 | 0.762 | 33.3% | -0.258 | 1.75 | -1.26 | 1.39 | 0.69 | -1.26 |
| 8-15 | 4 | 3.975 | 4.820 | 0.844 | 75.0% | 0.994 | 1.72 | -1.18 | 1.45 | 4.36 | -1.18 |

### Trade ledger（XAUTUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 10-22 01:00 | short | ema_trend | 4115.12 | 4061.12 | tp | +1.83 | +2.16 | 0.33 | 1 | 41 | 22.31 | trend_down | compressing | normal |
| 10-27 07:00 | short | ema_trend | 4004.80 | 4022.46 | sl | -1.45 | -1.00 | 0.45 | 1 | 22 | 22.25 | range | expanding | normal |
| 10-28 07:00 | short | ema_trend | 4030.89 | 4041.53 | sl | -1.76 | -1.00 | 0.76 | 1 | 4 | 34.72 | range | normal | normal |
| 10-29 04:00 | short | ema_trend | 4031.06 | 3959.72 | tp | +1.65 | +1.86 | 0.21 | 1 | 128 | 14.79 | range | normal | normal |
| 11-10 10:00 | short | ema_trend | 4067.57 | 4020.96 | tp | +1.18 | +1.43 | 0.25 | 1 | 25 | 25.65 | range | normal | normal |
| 11-16 21:00 | short | ema_trend | 3837.24 | 3866.40 | sl | -1.26 | -1.00 | 0.26 | 1 | 33 | 12.85 | trend_down | normal | normal |
| 11-17 19:00 | short | ema_trend | 3841.62 | 3777.14 | tp | +1.75 | +1.99 | 0.24 | 1 | 33 | 14.46 | range | compressing | normal |
| 11-22 05:00 | short | ema_trend | 3528.89 | 3551.98 | sl | -1.31 | -1.00 | 0.31 | 1 | 19 | 33.34 | trend_down | expanding | normal |
| 11-24 14:00 | short | ema_trend | 3606.40 | 3530.68 | tp | +1.92 | +2.13 | 0.20 | 1 | 44 | 15.64 | range | normal | normal |
| 11-30 08:00 | short | ema_trend | 3646.15 | 3567.42 | tp | +2.05 | +2.26 | 0.21 | 1 | 173 | 15.20 | range | normal | normal |
| 12-08 19:30 | short | ema_trend | 3748.27 | 3776.91 | sl | -1.26 | -1.00 | 0.26 | 1 | 77 | 7.83 | range | compressing | normal |
| 12-11 15:00 | short | ema_trend | 3673.01 | 3713.35 | sl | -1.18 | -1.00 | 0.18 | 1 | 209 | 26.33 | trend_down | expanding | normal |
| 12-16 03:00 | short | ema_trend | 3676.00 | 3605.63 | tp | +1.95 | +2.18 | 0.23 | 1 | 51 | 24.55 | trend_down | normal | normal |

