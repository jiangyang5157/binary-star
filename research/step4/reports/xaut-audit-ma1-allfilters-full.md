# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/xaut_round5_macro_filters.yaml`; split=full; symbols=['XAUTUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## xaut_ma1_short_allfilters / XAUTUSDT / full

- strategy=ema_trend; hash=`f06004159e8e`; macro age1 short + exclude extreme vol & squeeze + max_adx30

- **P&L**：n=59; win=52.5%; **netR=11.195**; grossR=31.955; feeR=20.759; avgR=0.190; avgWin=1.58; avgLoss=-1.35; payoff=1.17; **PF=1.30**; worst=-1.94; maxConsecLoss=3; maxDD=-8.15; TP/SL/trail=31/28/0
- **Funnel**：enter=141; busy=81; active=60; filled=60; timeout=0; fill_rate=100.0%; signal_fill=42.6%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 141 == 81+60
- ✅ funnel: active == timeout + filled — 60 == 0+60
- ✅ funnel: filled == closed + open_end — 60 == 59+1
- ✅ all trade integrity checks — no errors

### by side（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| short | 59 | 11.195 | 31.955 | 20.759 | 52.5% | 0.190 | 1.58 | -1.35 | 1.17 | 1.30 | -1.94 |

### by exit_reason（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 28 | -37.892 | -27.201 | 10.691 | 0.0% | -1.353 | — | -1.35 | — | 0.00 | -1.94 |
| tp | 31 | 49.088 | 59.156 | 10.068 | 100.0% | 1.583 | 1.58 | — | — | — | 0.88 |

### by macro_regime（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| range | 36 | 12.716 | 25.308 | 12.593 | 58.3% | 0.353 | 1.59 | -1.38 | 1.15 | 1.62 | -1.76 |
| trend_down | 23 | -1.520 | 6.646 | 8.167 | 43.5% | -0.066 | 1.57 | -1.33 | 1.19 | 0.91 | -1.94 |

### by adx_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20-25 | 13 | 4.851 | 9.494 | 4.643 | 53.8% | 0.373 | 1.84 | -1.34 | 1.38 | 1.61 | -1.45 |
| 25-30 | 13 | 5.498 | 9.419 | 3.921 | 61.5% | 0.423 | 1.49 | -1.29 | 1.16 | 1.86 | -1.43 |
| 30+ | 12 | -1.901 | 2.649 | 4.550 | 41.7% | -0.158 | 1.55 | -1.38 | 1.12 | 0.80 | -1.76 |
| <20 | 21 | 2.747 | 10.393 | 7.646 | 52.4% | 0.131 | 1.50 | -1.38 | 1.09 | 1.20 | -1.94 |

### by vol_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 10 | 3.938 | 7.029 | 3.092 | 60.0% | 0.394 | 1.52 | -1.29 | 1.17 | 1.76 | -1.35 |
| expanding | 13 | -2.836 | 2.853 | 5.689 | 38.5% | -0.218 | 1.67 | -1.40 | 1.19 | 0.75 | -1.94 |
| normal | 36 | 10.094 | 22.072 | 11.978 | 55.6% | 0.280 | 1.58 | -1.35 | 1.17 | 1.47 | -1.76 |

### by squeeze_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 59 | 11.195 | 31.955 | 20.759 | 52.5% | 0.190 | 1.58 | -1.35 | 1.17 | 1.30 | -1.94 |

### by fill_wait_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 59 | 11.195 | 31.955 | 20.759 | 52.5% | 0.190 | 1.58 | -1.35 | 1.17 | 1.30 | -1.94 |

### by hold_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | -1.937 | -0.201 | 1.736 | 0.0% | -1.937 | — | -1.94 | — | 0.00 | -1.94 |
| 10-19 | 6 | -1.527 | 0.936 | 2.463 | 33.3% | -0.254 | 1.89 | -1.32 | 1.42 | 0.71 | -1.48 |
| 2-4 | 1 | -1.758 | -1.000 | 0.758 | 0.0% | -1.758 | — | -1.76 | — | 0.00 | -1.76 |
| 20+ | 50 | 17.707 | 33.220 | 15.512 | 58.0% | 0.354 | 1.56 | -1.31 | 1.19 | 1.64 | -1.56 |
| 5-9 | 1 | -1.291 | -1.000 | 0.291 | 0.0% | -1.291 | — | -1.29 | — | 0.00 | -1.29 |

### by hour_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 28 | 8.362 | 18.289 | 9.927 | 57.1% | 0.299 | 1.55 | -1.37 | 1.13 | 1.51 | -1.76 |
| 16-23 | 16 | 0.143 | 6.435 | 6.292 | 43.8% | 0.009 | 1.76 | -1.35 | 1.30 | 1.01 | -1.94 |
| 8-15 | 15 | 2.690 | 7.230 | 4.541 | 53.3% | 0.179 | 1.50 | -1.33 | 1.13 | 1.29 | -1.48 |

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
| 05-04 03:00 | short | ema_trend | 4602.24 | 4557.86 | tp | +2.03 | +2.55 | 0.53 | 1 | 28 | 25.36 | range | expanding | normal |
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
| 07-15 04:00 | short | ema_trend | 4028.24 | 4056.06 | sl | -1.29 | -1.00 | 0.29 | 1 | 34 | 24.29 | trend_down | normal | normal |
| 07-16 03:00 | short | ema_trend | 4025.18 | 3969.21 | tp | +1.45 | +1.69 | 0.24 | 1 | 134 | 29.98 | trend_down | normal | normal |
| 07-20 15:00 | short | ema_trend | 4011.70 | 4032.83 | sl | -1.38 | -1.00 | 0.38 | 1 | 41 | 15.86 | range | normal | normal |
| 07-24 22:00 | short | ema_trend | 4051.21 | 4074.65 | sl | -1.35 | -1.00 | 0.35 | 1 | 192 | 20.15 | range | compressing | normal |
| 07-30 08:00 | short | ema_trend | 4045.88 | 4080.23 | sl | -1.24 | -1.00 | 0.24 | 1 | 22 | 23.42 | range | normal | normal |
| 08-18 05:00 | short | ema_trend | 4373.57 | 4327.08 | tp | +1.34 | +1.65 | 0.31 | 1 | 61 | 30.97 | range | compressing | normal |
| 08-25 05:00 | short | ema_trend | 4619.60 | 4648.39 | sl | -1.32 | -1.00 | 0.32 | 1 | 57 | 38.30 | range | normal | normal |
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

