# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/ema_trend_round7_adxcap.yaml`; split=full; symbols=['BTCUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## ema_adx28_30_atr2p5 / BTCUSDT / full

- strategy=ema_trend; hash=`8ce1caa316ee`; H20 — ADX cap 30 (avoid overextended trend)

- **P&L**：n=30; win=63.3%; **netR=19.629**; grossR=26.440; feeR=6.810; avgR=0.654; avgWin=1.71; avgLoss=-1.16; payoff=1.47; **PF=2.53**; worst=-1.34; maxConsecLoss=2; maxDD=-2.49; TP/SL/trail=19/11/0
- **Funnel**：enter=34; busy=4; active=30; filled=30; timeout=0; fill_rate=100.0%; signal_fill=88.2%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 34 == 4+30
- ✅ funnel: active == timeout + filled — 30 == 0+30
- ✅ funnel: filled == closed + open_end — 30 == 30+0
- ✅ all trade integrity checks — no errors

### by side（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| long | 16 | 15.465 | 19.636 | 4.172 | 75.0% | 0.967 | 1.69 | -1.21 | 1.40 | 4.20 | -1.30 |
| short | 14 | 4.165 | 6.803 | 2.638 | 50.0% | 0.297 | 1.73 | -1.14 | 1.52 | 1.52 | -1.34 |

### by exit_reason（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 11 | -12.801 | -11.000 | 1.801 | 0.0% | -1.164 | — | -1.16 | — | 0.00 | -1.34 |
| tp | 19 | 32.430 | 37.440 | 5.010 | 100.0% | 1.707 | 1.71 | — | — | — | 1.53 |

### by macro_regime（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend_down | 14 | 4.165 | 6.803 | 2.638 | 50.0% | 0.297 | 1.73 | -1.14 | 1.52 | 1.52 | -1.34 |
| trend_up | 16 | 15.465 | 19.636 | 4.172 | 75.0% | 0.967 | 1.69 | -1.21 | 1.40 | 4.20 | -1.30 |

### by adx_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25-30 | 30 | 19.629 | 26.440 | 6.810 | 63.3% | 0.654 | 1.71 | -1.16 | 1.47 | 2.53 | -1.34 |

### by vol_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 4 | 6.574 | 7.837 | 1.264 | 100.0% | 1.643 | 1.64 | — | — | — | 1.53 |
| expanding | 9 | 1.062 | 2.894 | 1.831 | 44.4% | 0.118 | 1.73 | -1.17 | 1.48 | 1.18 | -1.30 |
| extreme | 2 | 0.663 | 0.988 | 0.325 | 50.0% | 0.331 | 1.85 | -1.19 | 1.56 | 1.56 | -1.19 |
| normal | 15 | 11.331 | 14.721 | 3.390 | 66.7% | 0.755 | 1.71 | -1.15 | 1.48 | 2.96 | -1.34 |

### by squeeze_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 25 | 20.093 | 25.531 | 5.437 | 68.0% | 0.804 | 1.72 | -1.15 | 1.50 | 3.18 | -1.30 |
| squeeze | 5 | -0.464 | 0.909 | 1.373 | 40.0% | -0.093 | 1.57 | -1.20 | 1.31 | 0.87 | -1.34 |

### by fill_wait_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 30 | 19.629 | 26.440 | 6.810 | 63.3% | 0.654 | 1.71 | -1.16 | 1.47 | 2.53 | -1.34 |

### by hold_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 5 | -2.812 | -2.034 | 0.778 | 20.0% | -0.562 | 1.73 | -1.14 | 1.52 | 0.38 | -1.19 |
| 2-4 | 3 | 2.151 | 2.922 | 0.771 | 66.7% | 0.717 | 1.61 | -1.08 | 1.50 | 3.00 | -1.08 |
| 20+ | 20 | 19.843 | 24.610 | 4.766 | 75.0% | 0.992 | 1.73 | -1.21 | 1.42 | 4.27 | -1.34 |
| 5-9 | 2 | 0.447 | 0.942 | 0.495 | 50.0% | 0.223 | 1.56 | -1.12 | 1.40 | 1.40 | -1.12 |

### by hour_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 6 | 9.732 | 11.771 | 2.039 | 100.0% | 1.622 | 1.62 | — | — | — | 1.53 |
| 16-23 | 11 | 4.850 | 6.872 | 2.021 | 54.5% | 0.441 | 1.78 | -1.16 | 1.53 | 1.83 | -1.30 |
| 8-15 | 13 | 5.047 | 7.797 | 2.750 | 53.8% | 0.388 | 1.72 | -1.16 | 1.48 | 1.72 | -1.34 |

### Trade ledger（BTCUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 01-06 02:00 | long | ema_trend | 98999.90 | 100581.14 | tp | +1.73 | +1.98 | 0.25 | 1 | 51 | 28.54 | trend_up | expanding | normal |
| 01-15 14:00 | long | ema_trend | 98907.00 | 97911.56 | sl | -1.20 | -1.00 | 0.20 | 1 | 99 | 28.69 | trend_up | expanding | normal |
| 01-18 12:00 | long | ema_trend | 103586.20 | 105238.34 | tp | +1.73 | +1.98 | 0.25 | 1 | 57 | 29.37 | trend_up | normal | normal |
| 01-27 17:00 | short | ema_trend | 99550.00 | 101504.66 | sl | -1.10 | -1.00 | 0.10 | 1 | 15 | 29.73 | trend_down | normal | normal |
| 02-17 08:00 | short | ema_trend | 96153.70 | 96716.65 | sl | -1.34 | -1.00 | 0.34 | 1 | 24 | 28.39 | trend_down | normal | squeeze |
| 02-27 15:00 | short | ema_trend | 85267.10 | 82315.21 | tp | +1.87 | +1.99 | 0.11 | 1 | 42 | 29.75 | trend_down | expanding | normal |
| 03-03 11:00 | long | ema_trend | 92675.10 | 91393.03 | sl | -1.14 | -1.00 | 0.14 | 1 | 14 | 29.04 | trend_up | normal | squeeze |
| 05-08 14:30 | long | ema_trend | 99581.00 | 100781.39 | tp | +1.64 | +1.97 | 0.33 | 1 | 3 | 28.52 | trend_up | normal | normal |
| 05-30 07:00 | short | ema_trend | 105491.00 | 104525.46 | tp | +1.53 | +1.96 | 0.43 | 1 | 38 | 28.09 | trend_down | compressing | normal |
| 08-24 20:00 | short | ema_trend | 112101.80 | 108792.23 | tp | +1.85 | +1.99 | 0.13 | 1 | 116 | 28.23 | trend_down | extreme | normal |
| 10-02 06:30 | long | ema_trend | 118599.90 | 119790.89 | tp | +1.58 | +1.97 | 0.39 | 1 | 37 | 28.33 | trend_up | normal | squeeze |
| 10-26 22:00 | long | ema_trend | 114576.40 | 116301.30 | tp | +1.71 | +1.98 | 0.26 | 1 | 36 | 29.86 | trend_up | expanding | normal |
| 11-14 19:00 | short | ema_trend | 95365.40 | 92290.29 | tp | +1.86 | +1.99 | 0.12 | 1 | 288 | 28.17 | trend_down | normal | normal |
| 11-20 23:30 | short | ema_trend | 87010.90 | 84244.90 | tp | +1.86 | +1.99 | 0.12 | 1 | 32 | 28.48 | trend_down | normal | normal |
| 11-21 16:30 | short | ema_trend | 83339.40 | 85498.19 | sl | -1.08 | -1.00 | 0.08 | 1 | 2 | 29.20 | trend_down | normal | normal |
| 11-27 16:30 | long | ema_trend | 91246.10 | 92811.71 | tp | +1.74 | +1.97 | 0.23 | 1 | 87 | 28.20 | trend_up | normal | normal |
| 01-05 07:00 | long | ema_trend | 92584.30 | 93598.69 | tp | +1.60 | +1.96 | 0.36 | 1 | 31 | 29.04 | trend_up | normal | normal |
| 02-10 15:00 | short | ema_trend | 68604.70 | 69779.68 | sl | -1.12 | -1.00 | 0.12 | 1 | 5 | 28.86 | trend_down | expanding | squeeze |
| 02-11 15:30 | short | ema_trend | 66730.00 | 68472.52 | sl | -1.08 | -1.00 | 0.08 | 1 | 190 | 28.45 | trend_down | expanding | normal |
| 02-28 04:30 | short | ema_trend | 65616.70 | 64942.94 | tp | +1.56 | +1.94 | 0.38 | 1 | 7 | 28.78 | trend_down | compressing | squeeze |
| 03-16 11:00 | long | ema_trend | 73569.30 | 74876.36 | tp | +1.75 | +1.97 | 0.22 | 1 | 51 | 28.33 | trend_up | compressing | normal |
| 05-04 15:00 | long | ema_trend | 80065.90 | 81800.54 | tp | +1.79 | +1.98 | 0.18 | 1 | 166 | 29.22 | trend_up | normal | normal |
| 05-10 22:30 | long | ema_trend | 81849.50 | 80991.40 | sl | -1.19 | -1.00 | 0.19 | 1 | 18 | 29.48 | trend_up | extreme | normal |
| 07-11 17:30 | long | ema_trend | 64329.80 | 63899.86 | sl | -1.30 | -1.00 | 0.30 | 1 | 23 | 28.38 | trend_up | expanding | normal |
| 08-20 04:30 | long | ema_trend | 69339.80 | 70497.09 | tp | +1.73 | +1.97 | 0.24 | 1 | 14 | 29.83 | trend_up | compressing | normal |
| 09-15 18:30 | short | ema_trend | 75745.10 | 76769.91 | sl | -1.15 | -1.00 | 0.15 | 1 | 166 | 29.87 | trend_down | expanding | normal |
| 09-20 22:00 | long | ema_trend | 81256.10 | 82224.60 | tp | +1.63 | +1.96 | 0.33 | 1 | 41 | 28.37 | trend_up | normal | normal |
| 10-01 11:00 | long | ema_trend | 83831.20 | 84908.48 | tp | +1.66 | +1.96 | 0.31 | 1 | 26 | 28.00 | trend_up | normal | normal |
| 10-24 14:30 | short | ema_trend | 80211.30 | 79357.31 | tp | +1.59 | +1.95 | 0.37 | 1 | 3 | 28.08 | trend_down | expanding | normal |
| 12-15 15:00 | short | ema_trend | 44679.60 | 45526.98 | sl | -1.11 | -1.00 | 0.11 | 1 | 12 | 29.99 | trend_down | normal | normal |

