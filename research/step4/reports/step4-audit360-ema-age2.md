# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/ema_trend_round4.yaml`; split=full; symbols=['BTCUSDT', 'XAUTUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data_360

## ema_adx28_atr2p5_age2 / BTCUSDT / full

- strategy=ema_trend; hash=`83b0190b583e`; H19 — ADX>=28 + ATR 2.5 + fresher cross (age<=2)

- **P&L**：n=21; win=42.9%; **netR=1.006**; grossR=5.701; feeR=4.695; avgR=0.048; avgWin=1.71; avgLoss=-1.20; payoff=1.43; **PF=1.07**; worst=-1.50; maxConsecLoss=4; maxDD=-5.21; TP/SL=9/12
- **Funnel**：enter=22; busy=1; active=21; filled=21; timeout=0; fill_rate=100.0%; signal_fill=95.5%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 22 == 1+21
- ✅ funnel: active == timeout + filled — 21 == 0+21
- ✅ funnel: filled == closed + open_end — 21 == 21+0
- ✅ all trade integrity checks — no errors

### by side（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| long | 12 | 5.538 | 8.785 | 3.247 | 58.3% | 0.461 | 1.72 | -1.29 | 1.33 | 1.86 | -1.50 |
| short | 9 | -4.532 | -3.083 | 1.448 | 22.2% | -0.504 | 1.67 | -1.13 | 1.49 | 0.43 | -1.21 |

### by exit_reason（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 12 | -14.354 | -12.000 | 2.354 | 0.0% | -1.196 | — | -1.20 | — | 0.00 | -1.50 |
| tp | 9 | 15.360 | 17.701 | 2.342 | 100.0% | 1.707 | 1.71 | — | — | — | 1.56 |

### by macro_regime（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend_down | 9 | -4.532 | -3.083 | 1.448 | 22.2% | -0.504 | 1.67 | -1.13 | 1.49 | 0.43 | -1.21 |
| trend_up | 12 | 5.538 | 8.785 | 3.247 | 58.3% | 0.461 | 1.72 | -1.29 | 1.33 | 1.86 | -1.50 |

### by adx_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25-30 | 10 | 5.256 | 7.774 | 2.518 | 60.0% | 0.526 | 1.67 | -1.19 | 1.41 | 2.11 | -1.30 |
| 30+ | 11 | -4.250 | -2.073 | 2.177 | 27.3% | -0.386 | 1.79 | -1.20 | 1.49 | 0.56 | -1.50 |

### by vol_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 4 | 6.851 | 7.856 | 1.005 | 100.0% | 1.713 | 1.71 | — | — | — | 1.56 |
| expanding | 7 | -8.218 | -7.000 | 1.218 | 0.0% | -1.174 | — | -1.17 | — | 0.00 | -1.30 |
| extreme | 2 | 0.631 | 0.983 | 0.352 | 50.0% | 0.316 | 1.82 | -1.19 | 1.53 | 1.53 | -1.19 |
| normal | 8 | 1.743 | 3.862 | 2.120 | 50.0% | 0.218 | 1.67 | -1.24 | 1.35 | 1.35 | -1.50 |

### by squeeze_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 16 | -1.821 | 1.802 | 3.623 | 37.5% | -0.114 | 1.70 | -1.20 | 1.41 | 0.85 | -1.50 |
| squeeze | 5 | 2.827 | 3.900 | 1.072 | 60.0% | 0.565 | 1.72 | -1.17 | 1.47 | 2.21 | -1.21 |

### by fill_wait_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 21 | 1.006 | 5.701 | 4.695 | 42.9% | 0.048 | 1.71 | -1.20 | 1.43 | 1.07 | -1.50 |

### by hold_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 6 | -4.193 | -3.031 | 1.162 | 16.7% | -0.699 | 1.75 | -1.19 | 1.47 | 0.29 | -1.50 |
| 2-4 | 1 | -1.133 | -1.000 | 0.133 | 0.0% | -1.133 | — | -1.13 | — | 0.00 | -1.13 |
| 20+ | 12 | 6.042 | 8.791 | 2.749 | 58.3% | 0.503 | 1.72 | -1.20 | 1.43 | 2.01 | -1.30 |
| 5-9 | 2 | 0.290 | 0.942 | 0.651 | 50.0% | 0.145 | 1.56 | -1.27 | 1.23 | 1.23 | -1.27 |

### by hour_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 6 | 3.929 | 5.847 | 1.918 | 66.7% | 0.655 | 1.68 | -1.39 | 1.21 | 2.41 | -1.50 |
| 16-23 | 6 | -4.208 | -3.040 | 1.168 | 16.7% | -0.701 | 1.63 | -1.17 | 1.40 | 0.28 | -1.30 |
| 8-15 | 9 | 1.286 | 2.895 | 1.609 | 44.4% | 0.143 | 1.76 | -1.15 | 1.53 | 1.22 | -1.21 |

### Trade ledger（BTCUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 01-02 15:30 | long | ema_trend | 89711.00 | 91917.79 | tp | +1.82 | +1.98 | 0.16 | 1 | 226 | 31.44 | trend_up | extreme | squeeze |
| 01-05 07:00 | long | ema_trend | 92584.30 | 93598.69 | tp | +1.60 | +1.96 | 0.36 | 1 | 31 | 29.04 | trend_up | normal | normal |
| 02-10 14:30 | short | ema_trend | 68197.00 | 69225.70 | sl | -1.13 | -1.00 | 0.13 | 1 | 3 | 30.86 | trend_down | expanding | normal |
| 02-11 15:00 | short | ema_trend | 66088.00 | 67680.13 | sl | -1.08 | -1.00 | 0.08 | 1 | 17 | 30.69 | trend_down | expanding | normal |
| 02-18 16:00 | short | ema_trend | 67037.70 | 68004.91 | sl | -1.14 | -1.00 | 0.14 | 1 | 151 | 34.40 | trend_down | expanding | squeeze |
| 02-28 04:30 | short | ema_trend | 65616.70 | 64942.94 | tp | +1.56 | +1.94 | 0.38 | 1 | 7 | 28.78 | trend_down | compressing | squeeze |
| 03-16 11:00 | long | ema_trend | 73569.30 | 74876.36 | tp | +1.75 | +1.97 | 0.22 | 1 | 51 | 28.33 | trend_up | compressing | normal |
| 04-06 15:00 | long | ema_trend | 69667.50 | 68989.61 | sl | -1.21 | -1.00 | 0.21 | 1 | 31 | 34.33 | trend_up | expanding | squeeze |
| 05-04 15:00 | long | ema_trend | 80065.90 | 81800.54 | tp | +1.79 | +1.98 | 0.18 | 1 | 166 | 29.22 | trend_up | normal | normal |
| 05-10 22:30 | long | ema_trend | 81849.50 | 80991.40 | sl | -1.19 | -1.00 | 0.19 | 1 | 18 | 29.48 | trend_up | extreme | normal |
| 05-18 14:00 | short | ema_trend | 76667.40 | 77393.52 | sl | -1.21 | -1.00 | 0.21 | 1 | 41 | 31.24 | trend_down | expanding | normal |
| 07-11 17:30 | long | ema_trend | 64329.80 | 63899.86 | sl | -1.30 | -1.00 | 0.30 | 1 | 23 | 28.38 | trend_up | expanding | normal |
| 07-19 05:00 | long | ema_trend | 64765.30 | 64508.23 | sl | -1.50 | -1.00 | 0.50 | 1 | 18 | 42.57 | trend_up | normal | normal |
| 08-20 04:00 | long | ema_trend | 69362.70 | 70625.16 | tp | +1.75 | +1.97 | 0.22 | 1 | 16 | 33.10 | trend_up | compressing | normal |
| 09-15 18:30 | short | ema_trend | 75745.10 | 76769.91 | sl | -1.15 | -1.00 | 0.15 | 1 | 166 | 29.87 | trend_down | expanding | normal |
| 09-20 22:00 | long | ema_trend | 81256.10 | 82224.60 | tp | +1.63 | +1.96 | 0.33 | 1 | 41 | 28.37 | trend_up | normal | normal |
| 10-01 11:00 | long | ema_trend | 83831.20 | 84908.48 | tp | +1.66 | +1.96 | 0.31 | 1 | 26 | 28.00 | trend_up | normal | normal |
| 10-05 07:30 | long | ema_trend | 86346.80 | 85713.91 | sl | -1.27 | -1.00 | 0.27 | 1 | 7 | 32.19 | trend_up | normal | normal |
| 11-06 01:30 | short | ema_trend | 76088.60 | 74497.53 | tp | +1.79 | +1.98 | 0.19 | 1 | 273 | 34.67 | trend_down | compressing | squeeze |
| 12-03 18:00 | short | ema_trend | 52098.00 | 53761.66 | sl | -1.06 | -1.00 | 0.06 | 1 | 13 | 31.22 | trend_down | normal | normal |
| 12-15 15:00 | short | ema_trend | 44679.60 | 45526.98 | sl | -1.11 | -1.00 | 0.11 | 1 | 12 | 29.99 | trend_down | normal | normal |

## ema_adx28_atr2p5_age2 / XAUTUSDT / full

- strategy=ema_trend; hash=`83b0190b583e`; H19 — ADX>=28 + ATR 2.5 + fresher cross (age<=2)

- **P&L**：n=10; win=50.0%; **netR=0.679**; grossR=4.593; feeR=3.915; avgR=0.068; avgWin=1.56; avgLoss=-1.43; payoff=1.10; **PF=1.10**; worst=-1.49; maxConsecLoss=2; maxDD=-4.08; TP/SL=5/5
- **Funnel**：enter=11; busy=1; active=10; filled=10; timeout=0; fill_rate=100.0%; signal_fill=90.9%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 11 == 1+10
- ✅ funnel: active == timeout + filled — 10 == 0+10
- ✅ funnel: filled == closed + open_end — 10 == 10+0
- ✅ all trade integrity checks — no errors

### by side（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| long | 4 | -2.680 | -1.060 | 1.620 | 25.0% | -0.670 | 1.66 | -1.45 | 1.15 | 0.38 | -1.49 |
| short | 6 | 3.358 | 5.653 | 2.295 | 66.7% | 0.560 | 1.54 | -1.40 | 1.10 | 2.20 | -1.41 |

### by exit_reason（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 5 | -7.136 | -5.000 | 2.136 | 0.0% | -1.427 | — | -1.43 | — | 0.00 | -1.49 |
| tp | 5 | 7.815 | 9.593 | 1.779 | 100.0% | 1.563 | 1.56 | — | — | — | 1.49 |

### by macro_regime（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend_down | 6 | 3.358 | 5.653 | 2.295 | 66.7% | 0.560 | 1.54 | -1.40 | 1.10 | 2.20 | -1.41 |
| trend_up | 4 | -2.680 | -1.060 | 1.620 | 25.0% | -0.670 | 1.66 | -1.45 | 1.15 | 0.38 | -1.49 |

### by adx_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25-30 | 5 | 1.818 | 3.742 | 1.924 | 60.0% | 0.364 | 1.56 | -1.43 | 1.09 | 1.63 | -1.49 |
| 30+ | 5 | -1.140 | 0.851 | 1.991 | 40.0% | -0.228 | 1.57 | -1.42 | 1.10 | 0.73 | -1.47 |

### by vol_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| expanding | 1 | 1.488 | 1.896 | 0.408 | 100.0% | 1.488 | 1.49 | — | — | — | 1.49 |
| extreme | 4 | 0.335 | 1.846 | 1.512 | 50.0% | 0.084 | 1.60 | -1.43 | 1.12 | 1.12 | -1.47 |
| normal | 5 | -1.144 | 0.851 | 1.995 | 40.0% | -0.229 | 1.57 | -1.43 | 1.10 | 0.73 | -1.49 |

### by squeeze_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 10 | 0.679 | 4.593 | 3.915 | 50.0% | 0.068 | 1.56 | -1.43 | 1.10 | 1.10 | -1.49 |

### by fill_wait_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 10 | 0.679 | 4.593 | 3.915 | 50.0% | 0.068 | 1.56 | -1.43 | 1.10 | 1.10 | -1.49 |

### by hold_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | -1.471 | -1.000 | 0.471 | 0.0% | -1.471 | — | -1.47 | — | 0.00 | -1.47 |
| 10-19 | 1 | -1.412 | -1.000 | 0.412 | 0.0% | -1.412 | — | -1.41 | — | 0.00 | -1.41 |
| 2-4 | 2 | 0.043 | 0.906 | 0.864 | 50.0% | 0.021 | 1.53 | -1.49 | 1.03 | 1.03 | -1.49 |
| 20+ | 4 | 6.286 | 7.687 | 1.401 | 100.0% | 1.572 | 1.57 | — | — | — | 1.49 |
| 5-9 | 2 | -2.767 | -2.000 | 0.767 | 0.0% | -1.384 | — | -1.38 | — | 0.00 | -1.39 |

### by hour_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 7 | 1.804 | 4.638 | 2.835 | 57.1% | 0.258 | 1.54 | -1.46 | 1.06 | 1.41 | -1.49 |
| 16-23 | 1 | -1.387 | -1.000 | 0.387 | 0.0% | -1.387 | — | -1.39 | — | 0.00 | -1.39 |
| 8-15 | 2 | 0.262 | 0.955 | 0.693 | 50.0% | 0.131 | 1.64 | -1.38 | 1.19 | 1.19 | -1.38 |

### Trade ledger（XAUTUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 05-18 00:00 | short | ema_trend | 4522.62 | 4476.99 | tp | +1.53 | +1.91 | 0.38 | 1 | 2 | 29.78 | trend_down | extreme | normal |
| 06-10 08:00 | short | ema_trend | 4153.89 | 4101.97 | tp | +1.64 | +1.96 | 0.31 | 1 | 31 | 36.26 | trend_down | normal | normal |
| 06-23 12:00 | short | ema_trend | 4101.02 | 4122.60 | sl | -1.38 | -1.00 | 0.38 | 1 | 7 | 29.24 | trend_down | normal | normal |
| 08-24 00:00 | long | ema_trend | 4617.50 | 4597.89 | sl | -1.47 | -1.00 | 0.47 | 1 | 1 | 35.62 | trend_up | extreme | normal |
| 08-24 01:00 | long | ema_trend | 4601.20 | 4665.94 | tp | +1.66 | +1.94 | 0.28 | 1 | 92 | 29.91 | trend_up | extreme | normal |
| 09-11 02:30 | short | ema_trend | 4318.87 | 4339.83 | sl | -1.41 | -1.00 | 0.41 | 1 | 12 | 30.70 | trend_down | normal | normal |
| 11-10 01:30 | long | ema_trend | 4116.00 | 4099.05 | sl | -1.49 | -1.00 | 0.49 | 1 | 4 | 29.49 | trend_up | normal | normal |
| 11-12 02:00 | short | ema_trend | 3978.34 | 3941.34 | tp | +1.49 | +1.90 | 0.41 | 1 | 25 | 31.79 | trend_down | expanding | normal |
| 11-13 06:00 | short | ema_trend | 3884.08 | 3847.68 | tp | +1.49 | +1.90 | 0.40 | 1 | 133 | 28.13 | trend_down | normal | normal |
| 11-29 23:30 | long | ema_trend | 3678.17 | 3659.17 | sl | -1.39 | -1.00 | 0.39 | 1 | 5 | 37.85 | trend_up | extreme | normal |

