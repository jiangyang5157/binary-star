# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/xaut_round6_filters2.yaml`; split=full; symbols=['XAUTUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## xaut_ma1_allfilters_maxadx28 / XAUTUSDT / full

- strategy=ema_trend; hash=`77c345933863`; allfilters but max_adx28

- **P&L**：n=55; win=54.5%; **netR=13.917**; grossR=33.438; feeR=19.521; avgR=0.253; avgWin=1.60; avgLoss=-1.36; payoff=1.17; **PF=1.41**; worst=-1.94; maxConsecLoss=3; maxDD=-6.86; TP/SL/trail=30/25/0
- **Funnel**：enter=132; busy=76; active=56; filled=56; timeout=0; fill_rate=100.0%; signal_fill=42.4%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 132 == 76+56
- ✅ funnel: active == timeout + filled — 56 == 0+56
- ✅ funnel: filled == closed + open_end — 56 == 55+1
- ✅ all trade integrity checks — no errors

### by side（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| short | 55 | 13.917 | 33.438 | 19.521 | 54.5% | 0.253 | 1.60 | -1.36 | 1.17 | 1.41 | -1.94 |

### by exit_reason（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 25 | -34.094 | -24.201 | 9.893 | 0.0% | -1.364 | — | -1.36 | — | 0.00 | -1.94 |
| tp | 30 | 48.012 | 57.639 | 9.627 | 100.0% | 1.600 | 1.60 | — | — | — | 1.10 |

### by macro_regime（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| range | 32 | 12.319 | 23.634 | 11.315 | 59.4% | 0.385 | 1.60 | -1.39 | 1.15 | 1.68 | -1.76 |
| trend_down | 23 | 1.598 | 9.804 | 8.206 | 47.8% | 0.069 | 1.60 | -1.33 | 1.20 | 1.10 | -1.94 |

### by adx_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20-25 | 13 | 7.969 | 12.651 | 4.682 | 61.5% | 0.613 | 1.84 | -1.34 | 1.37 | 2.19 | -1.45 |
| 25-30 | 11 | 2.593 | 5.745 | 3.152 | 54.5% | 0.236 | 1.50 | -1.29 | 1.17 | 1.40 | -1.43 |
| 30+ | 10 | 0.608 | 4.649 | 4.041 | 50.0% | 0.061 | 1.55 | -1.43 | 1.09 | 1.09 | -1.76 |
| <20 | 21 | 2.747 | 10.393 | 7.646 | 52.4% | 0.131 | 1.50 | -1.38 | 1.09 | 1.20 | -1.94 |

### by vol_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 11 | 5.766 | 9.187 | 3.421 | 63.6% | 0.524 | 1.56 | -1.29 | 1.21 | 2.12 | -1.35 |
| expanding | 12 | -4.861 | 0.298 | 5.159 | 33.3% | -0.405 | 1.58 | -1.40 | 1.13 | 0.57 | -1.94 |
| normal | 32 | 13.013 | 23.953 | 10.941 | 59.4% | 0.407 | 1.62 | -1.37 | 1.19 | 1.73 | -1.76 |

### by squeeze_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 55 | 13.917 | 33.438 | 19.521 | 54.5% | 0.253 | 1.60 | -1.36 | 1.17 | 1.41 | -1.94 |

### by fill_wait_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 55 | 13.917 | 33.438 | 19.521 | 54.5% | 0.253 | 1.60 | -1.36 | 1.17 | 1.41 | -1.94 |

### by hold_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | -1.937 | -0.201 | 1.736 | 0.0% | -1.937 | — | -1.94 | — | 0.00 | -1.94 |
| 10-19 | 6 | -1.527 | 0.936 | 2.463 | 33.3% | -0.254 | 1.89 | -1.32 | 1.42 | 0.71 | -1.48 |
| 2-4 | 1 | -1.758 | -1.000 | 0.758 | 0.0% | -1.758 | — | -1.76 | — | 0.00 | -1.76 |
| 20+ | 46 | 20.429 | 34.703 | 14.274 | 60.9% | 0.444 | 1.58 | -1.32 | 1.19 | 1.86 | -1.56 |
| 5-9 | 1 | -1.291 | -1.000 | 0.291 | 0.0% | -1.291 | — | -1.29 | — | 0.00 | -1.29 |

### by hour_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 25 | 11.964 | 20.892 | 8.928 | 64.0% | 0.479 | 1.54 | -1.40 | 1.10 | 1.95 | -1.76 |
| 16-23 | 16 | 0.143 | 6.435 | 6.292 | 43.8% | 0.009 | 1.76 | -1.35 | 1.30 | 1.01 | -1.94 |
| 8-15 | 14 | 1.810 | 6.111 | 4.301 | 50.0% | 0.129 | 1.59 | -1.33 | 1.19 | 1.19 | -1.48 |

### Trade ledger（XAUTUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 04-10 21:00 | short | ema_trend | 4722.41 | 4654.61 | tp | +1.75 | +2.03 | 0.28 | 1 | 196 | 21.53 | range | compressing | normal |
| 04-16 14:00 | short | ema_trend | 4781.64 | 4803.23 | sl | -1.44 | -1.00 | 0.44 | 1 | 91 | 21.40 | range | expanding | normal |
| 04-19 19:00 | short | ema_trend | 4775.83 | 4743.01 | tp | +1.89 | +2.66 | 0.77 | 1 | 12 | 20.06 | range | normal | normal |
| 04-21 05:00 | short | ema_trend | 4767.16 | 4727.51 | tp | +1.39 | +1.83 | 0.44 | 1 | 39 | 39.05 | range | normal | normal |
| 04-22 13:00 | short | ema_trend | 4725.37 | 4682.82 | tp | +1.30 | +1.67 | 0.37 | 1 | 44 | 18.43 | trend_down | normal | normal |
| 04-23 18:00 | short | ema_trend | 4697.29 | 4616.07 | tp | +1.98 | +2.24 | 0.26 | 1 | 439 | 25.52 | trend_down | expanding | normal |
| 05-01 07:00 | short | ema_trend | 4584.15 | 4605.71 | sl | -1.43 | -1.00 | 0.43 | 1 | 27 | 25.20 | trend_down | normal | normal |
| 05-12 07:00 | short | ema_trend | 4686.24 | 4716.57 | sl | -1.31 | -1.00 | 0.31 | 1 | 68 | 30.73 | range | normal | normal |
| 05-13 04:00 | short | ema_trend | 4689.90 | 4631.12 | tp | +1.70 | +2.03 | 0.32 | 1 | 177 | 22.23 | range | normal | normal |
| 05-19 06:00 | short | ema_trend | 4539.52 | 4484.45 | tp | +1.80 | +2.15 | 0.35 | 1 | 30 | 32.77 | range | normal | normal |
| 05-21 11:00 | short | ema_trend | 4510.80 | 4538.53 | sl | -1.33 | -1.00 | 0.33 | 1 | 26 | 18.21 | range | expanding | normal |
| 05-22 06:00 | short | ema_trend | 4514.70 | 4530.88 | sl | -1.56 | -1.00 | 0.56 | 1 | 256 | 19.25 | range | normal | normal |
| 05-26 02:00 | short | ema_trend | 4522.33 | 4482.02 | tp | +1.72 | +2.22 | 0.50 | 1 | 63 | 38.17 | range | expanding | normal |
| 06-02 17:00 | short | ema_trend | 4469.61 | 4416.44 | tp | +1.49 | +1.80 | 0.30 | 1 | 82 | 38.15 | trend_down | normal | normal |
| 06-05 00:00 | short | ema_trend | 4431.08 | 4378.64 | tp | +1.18 | +1.42 | 0.24 | 1 | 54 | 17.96 | trend_down | compressing | normal |
| 06-07 23:30 | short | ema_trend | 4317.18 | 4318.18 | sl | -1.94 | -0.20 | 1.74 | 1 | 1 | 16.82 | trend_down | expanding | normal |
| 06-08 05:00 | short | ema_trend | 4285.12 | 4320.52 | sl | -1.24 | -1.00 | 0.24 | 1 | 34 | 28.71 | trend_down | normal | normal |
| 06-09 15:00 | short | ema_trend | 4276.69 | 4211.97 | tp | +1.42 | +1.63 | 0.22 | 1 | 33 | 19.03 | trend_down | expanding | normal |
| 06-23 02:00 | short | ema_trend | 4139.34 | 4082.95 | tp | +1.19 | +1.40 | 0.21 | 1 | 24 | 19.97 | range | expanding | normal |
| 06-26 03:00 | short | ema_trend | 3991.38 | 4025.71 | sl | -1.23 | -1.00 | 0.23 | 1 | 15 | 16.43 | trend_down | normal | normal |
| 06-30 22:00 | short | ema_trend | 4007.84 | 4037.22 | sl | -1.27 | -1.00 | 0.27 | 1 | 61 | 19.44 | trend_down | compressing | normal |
| 07-07 01:00 | short | ema_trend | 4133.70 | 4158.86 | sl | -1.33 | -1.00 | 0.33 | 1 | 44 | 26.95 | range | normal | normal |
| 07-07 17:00 | short | ema_trend | 4131.38 | 4074.64 | tp | +1.52 | +1.78 | 0.26 | 1 | 61 | 23.05 | range | normal | normal |
| 07-10 09:00 | short | ema_trend | 4087.33 | 4104.53 | sl | -1.48 | -1.00 | 0.48 | 1 | 12 | 35.41 | range | normal | normal |
| 07-16 03:00 | short | ema_trend | 4025.18 | 3969.21 | tp | +1.45 | +1.69 | 0.24 | 1 | 134 | 29.98 | trend_down | normal | normal |
| 07-20 15:00 | short | ema_trend | 4011.70 | 4032.83 | sl | -1.38 | -1.00 | 0.38 | 1 | 41 | 15.86 | range | normal | normal |
| 07-24 22:00 | short | ema_trend | 4051.21 | 4074.65 | sl | -1.35 | -1.00 | 0.35 | 1 | 192 | 20.15 | range | compressing | normal |
| 07-30 08:00 | short | ema_trend | 4045.88 | 4080.23 | sl | -1.24 | -1.00 | 0.24 | 1 | 22 | 23.42 | range | normal | normal |
| 08-18 05:00 | short | ema_trend | 4373.57 | 4327.08 | tp | +1.34 | +1.65 | 0.31 | 1 | 61 | 30.97 | range | compressing | normal |
| 08-27 06:00 | short | ema_trend | 4593.35 | 4531.53 | tp | +1.63 | +1.91 | 0.28 | 1 | 129 | 17.57 | range | normal | normal |
| 09-01 05:00 | short | ema_trend | 4420.60 | 4368.88 | tp | +1.89 | +2.28 | 0.39 | 1 | 14 | 21.76 | trend_down | normal | normal |
| 09-08 08:00 | short | ema_trend | 4385.66 | 4416.10 | sl | -1.29 | -1.00 | 0.29 | 1 | 117 | 32.25 | trend_down | expanding | normal |
| 09-10 11:00 | short | ema_trend | 4380.86 | 4321.21 | tp | +2.16 | +2.54 | 0.37 | 1 | 32 | 21.79 | range | normal | normal |
| 09-11 22:00 | short | ema_trend | 4348.49 | 4265.82 | tp | +1.91 | +2.13 | 0.22 | 1 | 252 | 27.67 | trend_down | compressing | normal |
| 09-15 23:00 | short | ema_trend | 4284.08 | 4314.02 | sl | -1.29 | -1.00 | 0.29 | 1 | 14 | 12.99 | trend_down | compressing | normal |
| 09-22 02:00 | short | ema_trend | 4342.64 | 4286.17 | tp | +1.29 | +1.52 | 0.23 | 1 | 143 | 16.65 | range | normal | normal |
| 09-26 06:00 | short | ema_trend | 4280.33 | 4255.86 | tp | +1.17 | +1.80 | 0.63 | 1 | 168 | 19.33 | trend_down | compressing | normal |
| 09-30 17:00 | short | ema_trend | 4158.99 | 4192.31 | sl | -1.25 | -1.00 | 0.25 | 1 | 148 | 27.20 | trend_down | normal | normal |
| 10-02 16:00 | short | ema_trend | 4141.00 | 4174.64 | sl | -1.25 | -1.00 | 0.25 | 1 | 395 | 21.74 | range | expanding | normal |
| 10-07 04:00 | short | ema_trend | 4143.15 | 4105.67 | tp | +1.39 | +1.79 | 0.39 | 1 | 33 | 28.71 | range | normal | normal |
| 10-08 16:00 | short | ema_trend | 4109.73 | 4138.00 | sl | -1.29 | -1.00 | 0.29 | 1 | 5 | 14.16 | trend_down | normal | normal |
| 10-12 08:00 | short | ema_trend | 4172.59 | 4138.04 | tp | +1.10 | +1.45 | 0.35 | 1 | 204 | 27.45 | range | normal | normal |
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

