# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/ema_trend_round3.yaml`; split=full; symbols=['BTCUSDT', 'XAUTUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## ema_adx28_atr2p0 / BTCUSDT / full

- strategy=ema_trend; hash=`bfecdf201fba`; H12 — ADX >= 28

- **P&L**：n=12; win=41.7%; **netR=-0.993**; grossR=2.779; feeR=3.772; avgR=-0.083; avgWin=1.61; avgLoss=-1.29; payoff=1.25; **PF=0.89**; worst=-1.62; maxConsecLoss=3; maxDD=-3.50; TP/SL=5/7
- **Funnel**：enter=18; busy=6; active=12; filled=12; timeout=0; fill_rate=100.0%; signal_fill=66.7%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 18 == 6+12
- ✅ funnel: active == timeout + filled — 12 == 0+12
- ✅ funnel: filled == closed + open_end — 12 == 12+0
- ✅ all trade integrity checks — no errors

### by side（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| long | 6 | 0.472 | 2.866 | 2.394 | 50.0% | 0.079 | 1.60 | -1.45 | 1.11 | 1.11 | -1.62 |
| short | 6 | -1.465 | -0.087 | 1.378 | 33.3% | -0.244 | 1.61 | -1.17 | 1.37 | 0.69 | -1.29 |

### by exit_reason（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 7 | -9.022 | -7.000 | 2.022 | 0.0% | -1.289 | — | -1.29 | — | 0.00 | -1.62 |
| tp | 5 | 8.029 | 9.779 | 1.751 | 100.0% | 1.606 | 1.61 | — | — | — | 1.49 |

### by macro_regime（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend_down | 6 | -1.465 | -0.087 | 1.378 | 33.3% | -0.244 | 1.61 | -1.17 | 1.37 | 0.69 | -1.29 |
| trend_up | 6 | 0.472 | 2.866 | 2.394 | 50.0% | 0.079 | 1.60 | -1.45 | 1.11 | 1.11 | -1.62 |

### by adx_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25-30 | 6 | 0.915 | 2.849 | 1.933 | 50.0% | 0.153 | 1.53 | -1.23 | 1.25 | 1.25 | -1.37 |
| 30+ | 6 | -1.909 | -0.070 | 1.839 | 33.3% | -0.318 | 1.71 | -1.33 | 1.28 | 0.64 | -1.62 |

### by vol_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 2 | 3.425 | 3.930 | 0.505 | 100.0% | 1.713 | 1.71 | — | — | — | 1.69 |
| expanding | 4 | -2.361 | -1.056 | 1.305 | 25.0% | -0.590 | 1.49 | -1.28 | 1.16 | 0.39 | -1.37 |
| normal | 6 | -2.057 | -0.095 | 1.962 | 33.3% | -0.343 | 1.56 | -1.29 | 1.20 | 0.60 | -1.62 |

### by squeeze_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 11 | -2.727 | 0.810 | 3.537 | 36.4% | -0.248 | 1.57 | -1.29 | 1.22 | 0.70 | -1.62 |
| squeeze | 1 | 1.734 | 1.969 | 0.235 | 100.0% | 1.734 | 1.73 | — | — | — | 1.73 |

### by fill_wait_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 12 | -0.993 | 2.779 | 3.772 | 41.7% | -0.083 | 1.61 | -1.29 | 1.25 | 0.89 | -1.62 |

### by hold_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 5 | -0.815 | 0.911 | 1.726 | 40.0% | -0.163 | 1.62 | -1.35 | 1.20 | 0.80 | -1.62 |
| 2-4 | 1 | 1.487 | 1.944 | 0.456 | 100.0% | 1.487 | 1.49 | — | — | — | 1.49 |
| 20+ | 4 | 0.752 | 1.924 | 1.172 | 50.0% | 0.188 | 1.65 | -1.28 | 1.29 | 1.29 | -1.37 |
| 5-9 | 2 | -2.418 | -2.000 | 0.418 | 0.0% | -1.209 | — | -1.21 | — | 0.00 | -1.34 |

### by hour_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 4 | 0.462 | 1.930 | 1.468 | 50.0% | 0.115 | 1.71 | -1.48 | 1.16 | 1.16 | -1.62 |
| 16-23 | 4 | -2.094 | -1.050 | 1.043 | 25.0% | -0.523 | 1.54 | -1.21 | 1.27 | 0.42 | -1.37 |
| 8-15 | 4 | 0.639 | 1.899 | 1.261 | 50.0% | 0.160 | 1.53 | -1.21 | 1.26 | 1.26 | -1.29 |

### Trade ledger（BTCUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 07-11 17:30 | long | ema_trend | 64329.80 | 63983.87 | sl | -1.37 | -1.00 | 0.37 | 1 | 23 | 28.38 | trend_up | expanding | normal |
| 07-19 05:00 | long | ema_trend | 64765.30 | 64557.64 | sl | -1.62 | -1.00 | 0.62 | 1 | 17 | 42.57 | trend_up | normal | normal |
| 08-20 04:00 | long | ema_trend | 69362.70 | 70372.67 | tp | +1.69 | +1.96 | 0.27 | 1 | 16 | 33.10 | trend_up | compressing | normal |
| 09-15 18:30 | short | ema_trend | 75745.10 | 76566.93 | sl | -1.18 | -1.00 | 0.18 | 1 | 123 | 29.87 | trend_down | expanding | normal |
| 09-20 22:00 | long | ema_trend | 81256.10 | 82030.90 | tp | +1.54 | +1.95 | 0.41 | 1 | 13 | 28.37 | trend_up | normal | normal |
| 10-01 11:00 | long | ema_trend | 83831.20 | 84693.04 | tp | +1.57 | +1.96 | 0.38 | 1 | 25 | 28.00 | trend_up | normal | normal |
| 10-05 07:30 | long | ema_trend | 86346.80 | 85838.47 | sl | -1.34 | -1.00 | 0.34 | 1 | 7 | 32.19 | trend_up | normal | normal |
| 10-24 14:30 | short | ema_trend | 80211.30 | 79528.09 | tp | +1.49 | +1.94 | 0.46 | 1 | 2 | 28.08 | trend_down | expanding | normal |
| 11-06 01:30 | short | ema_trend | 76088.60 | 74815.74 | tp | +1.73 | +1.97 | 0.24 | 1 | 54 | 34.67 | trend_down | compressing | squeeze |
| 11-29 09:00 | short | ema_trend | 58745.00 | 59146.79 | sl | -1.29 | -1.00 | 0.29 | 1 | 10 | 30.12 | trend_down | expanding | normal |
| 12-03 18:00 | short | ema_trend | 52098.00 | 53430.93 | sl | -1.08 | -1.00 | 0.08 | 1 | 8 | 31.22 | trend_down | normal | normal |
| 12-15 15:00 | short | ema_trend | 44679.60 | 45359.49 | sl | -1.13 | -1.00 | 0.13 | 1 | 12 | 29.99 | trend_down | normal | normal |

## ema_adx28_atr2p0 / XAUTUSDT / full

- strategy=ema_trend; hash=`bfecdf201fba`; H12 — ADX >= 28

- **P&L**：n=13; win=30.8%; **netR=-7.838**; grossR=-1.467; feeR=6.371; avgR=-0.603; avgWin=1.39; avgLoss=-1.49; payoff=0.93; **PF=0.42**; worst=-1.60; maxConsecLoss=4; maxDD=-7.84; TP/SL=4/9
- **Funnel**：enter=16; busy=3; active=13; filled=13; timeout=0; fill_rate=100.0%; signal_fill=81.2%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 16 == 3+13
- ✅ funnel: active == timeout + filled — 13 == 0+13
- ✅ funnel: filled == closed + open_end — 13 == 13+0
- ✅ all trade integrity checks — no errors

### by side（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| long | 7 | -4.949 | -1.210 | 3.739 | 28.6% | -0.707 | 1.41 | -1.56 | 0.91 | 0.36 | -1.60 |
| short | 6 | -2.889 | -0.257 | 2.632 | 33.3% | -0.481 | 1.37 | -1.41 | 0.97 | 0.49 | -1.51 |

### by exit_reason（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 9 | -13.406 | -9.000 | 4.406 | 0.0% | -1.490 | — | -1.49 | — | 0.00 | -1.60 |
| tp | 4 | 5.569 | 7.533 | 1.964 | 100.0% | 1.392 | 1.39 | — | — | — | 1.24 |

### by macro_regime（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend_down | 6 | -2.889 | -0.257 | 2.632 | 33.3% | -0.481 | 1.37 | -1.41 | 0.97 | 0.49 | -1.51 |
| trend_up | 7 | -4.949 | -1.210 | 3.739 | 28.6% | -0.707 | 1.41 | -1.56 | 0.91 | 0.36 | -1.60 |

### by adx_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25-30 | 8 | -5.883 | -2.203 | 3.680 | 25.0% | -0.735 | 1.48 | -1.47 | 1.00 | 0.33 | -1.60 |
| 30+ | 5 | -1.955 | 0.736 | 2.691 | 40.0% | -0.391 | 1.31 | -1.52 | 0.86 | 0.57 | -1.58 |

### by vol_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 1 | 1.244 | 1.864 | 0.620 | 100.0% | 1.244 | 1.24 | — | — | — | 1.24 |
| expanding | 3 | -1.287 | -0.128 | 1.158 | 33.3% | -0.429 | 1.37 | -1.33 | 1.03 | 0.52 | -1.37 |
| extreme | 4 | -3.073 | -1.074 | 1.998 | 25.0% | -0.768 | 1.58 | -1.55 | 1.02 | 0.34 | -1.60 |
| normal | 5 | -4.723 | -2.129 | 2.594 | 20.0% | -0.945 | 1.37 | -1.52 | 0.90 | 0.23 | -1.60 |

### by squeeze_state（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 13 | -7.838 | -1.467 | 6.371 | 30.8% | -0.603 | 1.39 | -1.49 | 0.93 | 0.42 | -1.60 |

### by fill_wait_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 13 | -7.838 | -1.467 | 6.371 | 30.8% | -0.603 | 1.39 | -1.49 | 0.93 | 0.42 | -1.60 |

### by hold_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | -1.581 | -1.000 | 0.581 | 0.0% | -1.581 | — | -1.58 | — | 0.00 | -1.58 |
| 10-19 | 3 | -1.787 | -0.136 | 1.651 | 33.3% | -0.596 | 1.24 | -1.52 | 0.82 | 0.41 | -1.52 |
| 2-4 | 3 | -4.673 | -3.000 | 1.673 | 0.0% | -1.558 | — | -1.56 | — | 0.00 | -1.60 |
| 20+ | 3 | 4.324 | 5.669 | 1.344 | 100.0% | 1.441 | 1.44 | — | — | — | 1.37 |
| 5-9 | 3 | -4.120 | -3.000 | 1.120 | 0.0% | -1.373 | — | -1.37 | — | 0.00 | -1.47 |

### by hour_bucket（XAUTUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 8 | -3.250 | 0.669 | 3.919 | 37.5% | -0.406 | 1.44 | -1.51 | 0.95 | 0.57 | -1.60 |
| 16-23 | 3 | -1.756 | -0.136 | 1.620 | 33.3% | -0.585 | 1.24 | -1.50 | 0.83 | 0.41 | -1.52 |
| 8-15 | 2 | -2.832 | -2.000 | 0.832 | 0.0% | -1.416 | — | -1.42 | — | 0.00 | -1.47 |

### Trade ledger（XAUTUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 06-23 12:00 | short | ema_trend | 4101.02 | 4118.65 | sl | -1.47 | -1.00 | 0.47 | 1 | 7 | 29.24 | trend_down | normal | normal |
| 07-16 13:00 | short | ema_trend | 3992.40 | 4014.17 | sl | -1.37 | -1.00 | 0.37 | 1 | 9 | 28.21 | trend_down | expanding | normal |
| 08-17 01:00 | long | ema_trend | 4385.90 | 4371.21 | sl | -1.60 | -1.00 | 0.60 | 1 | 3 | 28.92 | trend_up | extreme | normal |
| 08-24 00:00 | long | ema_trend | 4617.50 | 4601.61 | sl | -1.58 | -1.00 | 0.58 | 1 | 1 | 35.62 | trend_up | extreme | normal |
| 08-24 01:00 | long | ema_trend | 4601.20 | 4652.99 | tp | +1.58 | +1.93 | 0.34 | 1 | 48 | 29.91 | trend_up | extreme | normal |
| 08-24 21:00 | long | ema_trend | 4633.46 | 4661.33 | tp | +1.24 | +1.86 | 0.62 | 1 | 11 | 30.93 | trend_up | compressing | normal |
| 09-11 02:30 | short | ema_trend | 4318.87 | 4335.84 | sl | -1.51 | -1.00 | 0.51 | 1 | 10 | 30.70 | trend_down | normal | normal |
| 11-09 20:30 | long | ema_trend | 4118.92 | 4103.15 | sl | -1.52 | -1.00 | 0.52 | 1 | 16 | 28.20 | trend_up | normal | normal |
| 11-10 01:30 | long | ema_trend | 4116.00 | 4102.24 | sl | -1.60 | -1.00 | 0.60 | 1 | 4 | 29.49 | trend_up | normal | normal |
| 11-12 02:00 | short | ema_trend | 3978.34 | 3948.74 | tp | +1.37 | +1.87 | 0.50 | 1 | 22 | 31.79 | trend_down | expanding | normal |
| 11-13 06:00 | short | ema_trend | 3884.08 | 3854.96 | tp | +1.37 | +1.87 | 0.50 | 1 | 131 | 28.13 | trend_down | normal | normal |
| 11-19 03:30 | short | ema_trend | 3703.88 | 3729.58 | sl | -1.29 | -1.00 | 0.29 | 1 | 8 | 29.72 | trend_down | expanding | normal |
| 11-29 23:30 | long | ema_trend | 3678.17 | 3662.77 | sl | -1.48 | -1.00 | 0.48 | 1 | 4 | 37.85 | trend_up | extreme | normal |

