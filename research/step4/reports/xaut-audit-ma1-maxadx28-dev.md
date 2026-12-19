# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/xaut_round6_filters2.yaml`; split=dev; symbols=['XAUTUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## xaut_ma1_allfilters_maxadx28 / XAUTUSDT / dev

- strategy=ema_trend; hash=`37bf046923ba`; allfilters but max_adx28

- **P&L**：n=42; win=54.8%; **netR=9.801**; grossR=25.432; feeR=15.631; avgR=0.233; avgWin=1.55; avgLoss=-1.36; payoff=1.14; **PF=1.38**; worst=-1.94; maxConsecLoss=3; maxDD=-6.86; TP/SL/trail=23/19/0
- **Funnel**：enter=103; busy=61; active=42; filled=42; timeout=0; fill_rate=100.0%; signal_fill=40.8%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 103 == 61+42
- ✅ funnel: active == timeout + filled — 42 == 0+42
- ✅ funnel: filled == closed + open_end — 42 == 42+0
- ✅ all trade integrity checks — no errors

### by side（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| short | 42 | 9.801 | 25.432 | 15.631 | 54.8% | 0.233 | 1.55 | -1.36 | 1.14 | 1.38 | -1.94 |

### by exit_reason（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 19 | -25.870 | -18.201 | 7.669 | 0.0% | -1.362 | — | -1.36 | — | 0.00 | -1.94 |
| tp | 23 | 35.672 | 43.633 | 7.961 | 100.0% | 1.551 | 1.55 | — | — | — | 1.10 |

### by macro_regime（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| range | 24 | 8.233 | 16.965 | 8.733 | 58.3% | 0.343 | 1.56 | -1.36 | 1.15 | 1.60 | -1.56 |
| trend_down | 18 | 1.569 | 8.467 | 6.898 | 50.0% | 0.087 | 1.53 | -1.36 | 1.13 | 1.13 | -1.94 |

### by adx_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20-25 | 10 | 5.642 | 9.314 | 3.672 | 60.0% | 0.564 | 1.82 | -1.32 | 1.38 | 2.07 | -1.44 |
| 25-30 | 9 | 2.591 | 5.310 | 2.719 | 55.6% | 0.288 | 1.57 | -1.31 | 1.20 | 1.49 | -1.43 |
| 30+ | 8 | 3.671 | 6.649 | 2.978 | 62.5% | 0.459 | 1.55 | -1.36 | 1.14 | 1.90 | -1.48 |
| <20 | 15 | -2.103 | 4.158 | 6.262 | 46.7% | -0.140 | 1.31 | -1.41 | 0.93 | 0.81 | -1.94 |

### by vol_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 8 | 3.448 | 6.041 | 2.593 | 62.5% | 0.431 | 1.47 | -1.30 | 1.13 | 1.88 | -1.35 |
| expanding | 9 | -0.920 | 3.298 | 4.218 | 44.4% | -0.102 | 1.58 | -1.45 | 1.09 | 0.87 | -1.94 |
| normal | 25 | 7.273 | 16.093 | 8.820 | 56.0% | 0.291 | 1.57 | -1.34 | 1.17 | 1.49 | -1.56 |

### by squeeze_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 42 | 9.801 | 25.432 | 15.631 | 54.8% | 0.233 | 1.55 | -1.36 | 1.14 | 1.38 | -1.94 |

### by fill_wait_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 42 | 9.801 | 25.432 | 15.631 | 54.8% | 0.233 | 1.55 | -1.36 | 1.14 | 1.38 | -1.94 |

### by hold_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | -1.937 | -0.201 | 1.736 | 0.0% | -1.937 | — | -1.94 | — | 0.00 | -1.94 |
| 10-19 | 5 | -0.221 | 1.936 | 2.157 | 40.0% | -0.044 | 1.89 | -1.33 | 1.42 | 0.94 | -1.48 |
| 20+ | 35 | 13.250 | 24.697 | 11.447 | 60.0% | 0.379 | 1.52 | -1.33 | 1.14 | 1.71 | -1.56 |
| 5-9 | 1 | -1.291 | -1.000 | 0.291 | 0.0% | -1.291 | — | -1.29 | — | 0.00 | -1.29 |

### by hour_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 19 | 11.050 | 17.694 | 6.644 | 68.4% | 0.582 | 1.47 | -1.35 | 1.09 | 2.36 | -1.56 |
| 16-23 | 13 | 0.917 | 6.447 | 5.530 | 46.2% | 0.071 | 1.76 | -1.38 | 1.28 | 1.10 | -1.94 |
| 8-15 | 10 | -2.165 | 1.292 | 3.457 | 40.0% | -0.217 | 1.50 | -1.36 | 1.10 | 0.73 | -1.48 |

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

