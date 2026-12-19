# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/xaut_round4_macro_age1.yaml`; split=full; symbols=['XAUTUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## xaut_macro_age1_short_atr2p0 / XAUTUSDT / full

- strategy=ema_trend; hash=`488d0fc4ae43`; control: macro 1h age1 short, ADX0, ATR2.0, TP2R

- **P&L**：n=70; win=50.0%; **netR=2.968**; grossR=30.522; feeR=27.554; avgR=0.042; avgWin=1.54; avgLoss=-1.45; payoff=1.06; **PF=1.06**; worst=-4.48; maxConsecLoss=4; maxDD=-14.10; TP/SL/trail=35/35/0
- **Funnel**：enter=176; busy=105; active=71; filled=71; timeout=0; fill_rate=100.0%; signal_fill=40.3%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 176 == 105+71
- ✅ funnel: active == timeout + filled — 71 == 0+71
- ✅ funnel: filled == closed + open_end — 71 == 70+1
- ✅ all trade integrity checks — no errors

### by side（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| short | 70 | 2.968 | 30.522 | 27.554 | 50.0% | 0.042 | 1.54 | -1.45 | 1.06 | 1.06 | -4.48 |

### by exit_reason（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 35 | -50.817 | -35.000 | 15.817 | 0.0% | -1.452 | — | -1.45 | — | 0.00 | -4.48 |
| tp | 35 | 53.785 | 65.522 | 11.737 | 100.0% | 1.537 | 1.54 | — | — | — | 0.81 |

### by macro_regime（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| range | 44 | 5.943 | 24.050 | 18.106 | 54.5% | 0.135 | 1.50 | -1.51 | 1.00 | 1.20 | -4.48 |
| trend_down | 26 | -2.975 | 6.472 | 9.447 | 42.3% | -0.114 | 1.61 | -1.38 | 1.17 | 0.86 | -2.71 |

### by adx_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20-25 | 13 | 2.093 | 6.710 | 4.616 | 46.2% | 0.161 | 1.89 | -1.32 | 1.43 | 1.23 | -1.45 |
| 25-30 | 19 | 5.895 | 11.749 | 5.854 | 57.9% | 0.310 | 1.46 | -1.27 | 1.15 | 1.58 | -1.43 |
| 30+ | 14 | -7.645 | 0.649 | 8.294 | 35.7% | -0.546 | 1.55 | -1.71 | 0.91 | 0.50 | -4.48 |
| <20 | 24 | 2.625 | 11.414 | 8.789 | 54.2% | 0.109 | 1.44 | -1.46 | 0.98 | 1.16 | -2.71 |

### by vol_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 10 | 3.957 | 7.029 | 3.072 | 60.0% | 0.396 | 1.52 | -1.29 | 1.18 | 1.77 | -1.35 |
| expanding | 13 | -0.086 | 4.150 | 4.237 | 46.2% | -0.007 | 1.53 | -1.32 | 1.16 | 0.99 | -1.45 |
| extreme | 9 | -8.039 | -0.555 | 7.484 | 33.3% | -0.893 | 1.36 | -2.02 | 0.67 | 0.34 | -4.48 |
| normal | 38 | 7.136 | 19.897 | 12.761 | 52.6% | 0.188 | 1.57 | -1.35 | 1.16 | 1.29 | -1.76 |

### by squeeze_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 64 | 9.844 | 33.797 | 23.953 | 53.1% | 0.154 | 1.55 | -1.43 | 1.09 | 1.23 | -4.48 |
| squeeze | 6 | -6.876 | -3.275 | 3.601 | 16.7% | -1.146 | 1.18 | -1.61 | 0.73 | 0.15 | -2.71 |

### by fill_wait_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 70 | 2.968 | 30.522 | 27.554 | 50.0% | 0.042 | 1.54 | -1.45 | 1.06 | 1.06 | -4.48 |

### by hold_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 7 | -2.794 | -0.064 | 2.731 | 28.6% | -0.399 | 1.89 | -1.31 | 1.44 | 0.57 | -1.48 |
| 2-4 | 3 | -5.706 | -3.000 | 2.706 | 0.0% | -1.902 | — | -1.90 | — | 0.00 | -2.71 |
| 20+ | 58 | 11.832 | 33.490 | 21.658 | 55.2% | 0.204 | 1.53 | -1.43 | 1.07 | 1.32 | -4.48 |
| 5-9 | 2 | -0.364 | 0.096 | 0.459 | 50.0% | -0.182 | 0.95 | -1.31 | 0.72 | 0.72 | -1.31 |

### by hour_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 33 | 6.589 | 21.735 | 15.145 | 57.6% | 0.200 | 1.51 | -1.58 | 0.96 | 1.30 | -4.48 |
| 16-23 | 16 | -3.269 | 2.852 | 6.121 | 37.5% | -0.204 | 1.80 | -1.40 | 1.28 | 0.77 | -2.71 |
| 8-15 | 21 | -0.352 | 5.935 | 6.288 | 47.6% | -0.017 | 1.43 | -1.33 | 1.07 | 0.98 | -1.48 |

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
| 06-07 23:00 | short | ema_trend | 4309.18 | 4314.21 | sl | -2.71 | -1.00 | 1.71 | 1 | 2 | 17.09 | trend_down | extreme | squeeze |
| 06-08 05:00 | short | ema_trend | 4285.12 | 4320.52 | sl | -1.24 | -1.00 | 0.24 | 1 | 34 | 28.71 | trend_down | normal | normal |
| 06-09 15:00 | short | ema_trend | 4276.69 | 4211.97 | tp | +1.42 | +1.63 | 0.22 | 1 | 33 | 19.03 | trend_down | expanding | normal |
| 06-17 20:00 | short | ema_trend | 4240.02 | 4271.70 | sl | -1.27 | -1.00 | 0.27 | 1 | 16 | 29.96 | trend_down | extreme | normal |
| 06-23 02:00 | short | ema_trend | 4139.34 | 4082.95 | tp | +1.19 | +1.40 | 0.21 | 1 | 24 | 19.97 | range | expanding | normal |
| 06-26 03:00 | short | ema_trend | 3991.38 | 4025.71 | sl | -1.23 | -1.00 | 0.23 | 1 | 15 | 16.43 | trend_down | normal | normal |
| 06-30 22:00 | short | ema_trend | 4007.84 | 4037.22 | sl | -1.27 | -1.00 | 0.27 | 1 | 61 | 19.44 | trend_down | compressing | normal |
| 07-06 05:00 | short | ema_trend | 4141.38 | 4109.30 | tp | +0.81 | +1.10 | 0.28 | 1 | 152 | 26.21 | range | expanding | normal |
| 07-10 09:00 | short | ema_trend | 4087.33 | 4104.53 | sl | -1.48 | -1.00 | 0.48 | 1 | 12 | 35.41 | range | normal | normal |
| 07-15 04:00 | short | ema_trend | 4028.24 | 4056.06 | sl | -1.29 | -1.00 | 0.29 | 1 | 34 | 24.29 | trend_down | normal | normal |
| 07-16 03:00 | short | ema_trend | 4025.18 | 3969.21 | tp | +1.45 | +1.69 | 0.24 | 1 | 134 | 29.98 | trend_down | normal | normal |
| 07-20 15:00 | short | ema_trend | 4011.70 | 4032.83 | sl | -1.38 | -1.00 | 0.38 | 1 | 41 | 15.86 | range | normal | normal |
| 07-23 08:00 | short | ema_trend | 4086.95 | 4039.07 | tp | +1.33 | +1.61 | 0.27 | 1 | 20 | 26.33 | range | normal | normal |
| 07-24 22:00 | short | ema_trend | 4051.21 | 4074.65 | sl | -1.35 | -1.00 | 0.35 | 1 | 192 | 20.15 | range | compressing | normal |
| 07-30 08:00 | short | ema_trend | 4045.88 | 4080.23 | sl | -1.24 | -1.00 | 0.24 | 1 | 22 | 23.42 | range | normal | normal |
| 08-03 09:00 | short | ema_trend | 4046.08 | 4068.26 | sl | -1.36 | -1.00 | 0.36 | 1 | 107 | 18.73 | range | normal | squeeze |
| 08-10 00:00 | short | ema_trend | 4325.75 | 4328.23 | sl | -4.48 | -1.00 | 3.48 | 1 | 23 | 30.30 | range | extreme | normal |
| 08-18 05:00 | short | ema_trend | 4373.57 | 4327.08 | tp | +1.34 | +1.65 | 0.31 | 1 | 61 | 30.97 | range | compressing | normal |
| 08-25 05:00 | short | ema_trend | 4619.60 | 4648.39 | sl | -1.32 | -1.00 | 0.32 | 1 | 57 | 38.30 | range | normal | normal |
| 08-27 06:00 | short | ema_trend | 4593.35 | 4531.53 | tp | +1.63 | +1.91 | 0.28 | 1 | 129 | 17.57 | range | normal | normal |
| 08-28 15:00 | short | ema_trend | 4549.76 | 4481.06 | tp | +0.95 | +1.10 | 0.15 | 1 | 5 | 19.77 | range | extreme | normal |
| 09-01 05:00 | short | ema_trend | 4420.60 | 4368.88 | tp | +1.89 | +2.28 | 0.39 | 1 | 14 | 21.76 | trend_down | normal | normal |
| 09-04 13:00 | short | ema_trend | 4390.99 | 4428.67 | sl | -1.23 | -1.00 | 0.23 | 1 | 3 | 22.96 | trend_down | extreme | normal |
| 09-08 08:00 | short | ema_trend | 4385.66 | 4416.10 | sl | -1.29 | -1.00 | 0.29 | 1 | 117 | 32.25 | trend_down | expanding | normal |
| 09-10 11:00 | short | ema_trend | 4380.86 | 4321.21 | tp | +2.16 | +2.54 | 0.37 | 1 | 32 | 21.79 | range | normal | normal |
| 09-11 22:00 | short | ema_trend | 4348.49 | 4265.82 | tp | +1.91 | +2.13 | 0.22 | 1 | 252 | 27.67 | trend_down | compressing | normal |
| 09-15 23:00 | short | ema_trend | 4284.08 | 4314.02 | sl | -1.29 | -1.00 | 0.29 | 1 | 14 | 12.99 | trend_down | compressing | normal |
| 09-16 20:00 | short | ema_trend | 4269.99 | 4326.09 | sl | -1.15 | -1.00 | 0.15 | 1 | 45 | 26.32 | range | extreme | normal |
| 09-21 03:00 | short | ema_trend | 4363.45 | 4336.06 | tp | +1.18 | +1.72 | 0.55 | 1 | 44 | 15.01 | range | extreme | squeeze |
| 09-22 02:00 | short | ema_trend | 4342.64 | 4286.17 | tp | +1.29 | +1.52 | 0.23 | 1 | 143 | 16.65 | range | normal | normal |
| 09-26 06:00 | short | ema_trend | 4280.33 | 4255.86 | tp | +1.17 | +1.80 | 0.63 | 1 | 168 | 19.33 | trend_down | compressing | normal |
| 09-30 17:00 | short | ema_trend | 4158.99 | 4192.31 | sl | -1.25 | -1.00 | 0.25 | 1 | 148 | 27.20 | trend_down | normal | normal |
| 10-02 16:00 | short | ema_trend | 4141.00 | 4174.64 | sl | -1.25 | -1.00 | 0.25 | 1 | 395 | 21.74 | range | expanding | normal |
| 10-07 04:00 | short | ema_trend | 4143.15 | 4105.67 | tp | +1.39 | +1.79 | 0.39 | 1 | 33 | 28.71 | range | normal | normal |
| 10-08 13:00 | short | ema_trend | 4125.68 | 4145.57 | sl | -1.41 | -1.00 | 0.41 | 1 | 48 | 11.32 | trend_down | normal | squeeze |
| 10-12 08:00 | short | ema_trend | 4172.59 | 4138.04 | tp | +1.10 | +1.45 | 0.35 | 1 | 204 | 27.45 | range | normal | normal |
| 10-19 14:00 | short | ema_trend | 4141.10 | 4102.39 | tp | +0.88 | +1.12 | 0.24 | 1 | 245 | 28.73 | range | normal | normal |
| 10-27 07:00 | short | ema_trend | 4004.80 | 4022.46 | sl | -1.45 | -1.00 | 0.45 | 1 | 22 | 22.25 | range | expanding | normal |
| 10-28 07:00 | short | ema_trend | 4030.89 | 4041.53 | sl | -1.76 | -1.00 | 0.76 | 1 | 4 | 34.72 | range | normal | normal |
| 10-29 04:00 | short | ema_trend | 4031.06 | 3959.72 | tp | +1.65 | +1.86 | 0.21 | 1 | 128 | 14.79 | range | normal | normal |
| 11-03 07:00 | short | ema_trend | 3902.21 | 3928.84 | sl | -1.29 | -1.00 | 0.29 | 1 | 24 | 27.27 | range | normal | normal |
| 11-10 10:00 | short | ema_trend | 4067.57 | 4020.96 | tp | +1.18 | +1.43 | 0.25 | 1 | 25 | 25.65 | range | normal | normal |
| 11-16 21:00 | short | ema_trend | 3837.24 | 3866.40 | sl | -1.26 | -1.00 | 0.26 | 1 | 33 | 12.85 | trend_down | normal | normal |
| 11-17 14:00 | short | ema_trend | 3845.11 | 3869.58 | sl | -1.31 | -1.00 | 0.31 | 1 | 6 | 27.00 | range | normal | squeeze |
| 11-17 19:00 | short | ema_trend | 3841.62 | 3777.14 | tp | +1.75 | +1.99 | 0.24 | 1 | 33 | 14.46 | range | compressing | normal |
| 11-22 05:00 | short | ema_trend | 3528.89 | 3551.98 | sl | -1.31 | -1.00 | 0.31 | 1 | 19 | 33.34 | trend_down | expanding | normal |
| 11-24 14:00 | short | ema_trend | 3606.40 | 3530.68 | tp | +1.92 | +2.13 | 0.20 | 1 | 44 | 15.64 | range | normal | normal |
| 11-30 08:00 | short | ema_trend | 3646.15 | 3567.42 | tp | +2.05 | +2.26 | 0.21 | 1 | 173 | 15.20 | range | normal | normal |
| 12-04 05:00 | short | ema_trend | 3655.39 | 3694.37 | sl | -1.19 | -1.00 | 0.19 | 1 | 34 | 37.20 | range | normal | normal |
| 12-07 03:00 | short | ema_trend | 3741.00 | 3769.76 | sl | -1.26 | -1.00 | 0.26 | 1 | 81 | 41.50 | range | extreme | normal |
| 12-08 19:00 | short | ema_trend | 3745.99 | 3776.91 | sl | -1.24 | -1.00 | 0.24 | 1 | 79 | 8.55 | range | compressing | squeeze |
| 12-11 15:00 | short | ema_trend | 3673.01 | 3713.35 | sl | -1.18 | -1.00 | 0.18 | 1 | 209 | 26.33 | trend_down | expanding | normal |
| 12-14 02:00 | short | ema_trend | 3695.64 | 3666.98 | tp | +1.95 | +2.62 | 0.68 | 1 | 33 | 27.36 | trend_down | extreme | normal |
| 12-16 03:00 | short | ema_trend | 3676.00 | 3605.63 | tp | +1.95 | +2.18 | 0.23 | 1 | 51 | 24.55 | trend_down | normal | normal |

