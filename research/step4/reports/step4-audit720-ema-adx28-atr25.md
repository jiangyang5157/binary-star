# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/ema_trend_round4.yaml`; split=full; symbols=['BTCUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data_720

## ema_adx28_atr2p5 / BTCUSDT / full

- strategy=ema_trend; hash=`a2ce0b347207`; H16 — ADX>=28 + ATR stop 2.5

- **P&L**：n=56; win=46.4%; **netR=8.326**; grossR=21.229; feeR=12.903; avgR=0.149; avgWin=1.70; avgLoss=-1.19; payoff=1.42; **PF=1.23**; worst=-1.50; maxConsecLoss=4; maxDD=-7.09; TP/SL=26/30
- **Funnel**：enter=89; busy=33; active=56; filled=56; timeout=0; fill_rate=100.0%; signal_fill=62.9%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 89 == 33+56
- ✅ funnel: active == timeout + filled — 56 == 0+56
- ✅ funnel: filled == closed + open_end — 56 == 56+0
- ✅ all trade integrity checks — no errors

### by side（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| long | 26 | 5.970 | 12.622 | 6.653 | 50.0% | 0.230 | 1.70 | -1.24 | 1.37 | 1.37 | -1.50 |
| short | 30 | 2.357 | 8.607 | 6.250 | 43.3% | 0.079 | 1.69 | -1.16 | 1.46 | 1.12 | -1.34 |

### by exit_reason（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 30 | -35.832 | -30.000 | 5.832 | 0.0% | -1.194 | — | -1.19 | — | 0.00 | -1.50 |
| tp | 26 | 44.158 | 51.229 | 7.071 | 100.0% | 1.698 | 1.70 | — | — | — | 1.35 |

### by macro_regime（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend_down | 30 | 2.357 | 8.607 | 6.250 | 43.3% | 0.079 | 1.69 | -1.16 | 1.46 | 1.12 | -1.34 |
| trend_up | 26 | 5.970 | 12.622 | 6.653 | 50.0% | 0.230 | 1.70 | -1.24 | 1.37 | 1.37 | -1.50 |

### by adx_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25-30 | 26 | 21.169 | 27.474 | 6.304 | 69.2% | 0.814 | 1.71 | -1.19 | 1.43 | 3.22 | -1.34 |
| 30+ | 30 | -12.843 | -6.244 | 6.599 | 26.7% | -0.428 | 1.68 | -1.20 | 1.41 | 0.51 | -1.50 |

### by vol_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 7 | 8.773 | 10.777 | 2.005 | 85.7% | 1.253 | 1.67 | -1.24 | 1.34 | 8.05 | -1.24 |
| expanding | 22 | -8.529 | -4.162 | 4.367 | 27.3% | -0.388 | 1.72 | -1.18 | 1.46 | 0.55 | -1.30 |
| extreme | 3 | 2.484 | 2.971 | 0.487 | 66.7% | 0.828 | 1.84 | -1.19 | 1.54 | 3.09 | -1.19 |
| normal | 24 | 5.598 | 11.642 | 6.044 | 50.0% | 0.233 | 1.68 | -1.21 | 1.38 | 1.38 | -1.50 |

### by squeeze_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 45 | 7.360 | 17.414 | 10.054 | 46.7% | 0.164 | 1.72 | -1.20 | 1.44 | 1.26 | -1.50 |
| squeeze | 11 | 0.966 | 3.815 | 2.849 | 45.5% | 0.088 | 1.62 | -1.19 | 1.36 | 1.14 | -1.34 |

### by fill_wait_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 56 | 8.326 | 21.229 | 12.903 | 46.4% | 0.149 | 1.70 | -1.19 | 1.42 | 1.23 | -1.50 |

### by hold_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 12 | -8.273 | -6.064 | 2.209 | 16.7% | -0.689 | 1.72 | -1.17 | 1.47 | 0.29 | -1.50 |
| 2-4 | 7 | -2.610 | -1.078 | 1.532 | 28.6% | -0.373 | 1.61 | -1.17 | 1.38 | 0.55 | -1.26 |
| 20+ | 30 | 16.743 | 23.545 | 6.803 | 60.0% | 0.558 | 1.74 | -1.21 | 1.44 | 2.15 | -1.34 |
| 5-9 | 7 | 2.467 | 4.825 | 2.358 | 57.1% | 0.352 | 1.56 | -1.26 | 1.24 | 1.65 | -1.27 |

### by hour_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 13 | 6.801 | 10.723 | 3.922 | 61.5% | 0.523 | 1.66 | -1.29 | 1.28 | 2.06 | -1.50 |
| 16-23 | 20 | -0.145 | 3.787 | 3.932 | 40.0% | -0.007 | 1.71 | -1.15 | 1.48 | 0.99 | -1.30 |
| 8-15 | 23 | 1.670 | 6.719 | 5.049 | 43.5% | 0.073 | 1.72 | -1.20 | 1.44 | 1.11 | -1.34 |

### Trade ledger（BTCUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 12-30 22:00 | short | ema_trend | 92537.00 | 93890.11 | sl | -1.14 | -1.00 | 0.14 | 1 | 41 | 32.77 | trend_down | expanding | normal |
| 01-06 02:00 | long | ema_trend | 98999.90 | 100581.14 | tp | +1.73 | +1.98 | 0.25 | 1 | 51 | 28.54 | trend_up | expanding | normal |
| 01-13 17:00 | short | ema_trend | 91700.00 | 93883.27 | sl | -1.08 | -1.00 | 0.08 | 1 | 16 | 40.34 | trend_down | expanding | squeeze |
| 01-15 14:00 | long | ema_trend | 98907.00 | 97911.56 | sl | -1.20 | -1.00 | 0.20 | 1 | 99 | 28.69 | trend_up | expanding | normal |
| 01-18 12:00 | long | ema_trend | 103586.20 | 105238.34 | tp | +1.73 | +1.98 | 0.25 | 1 | 57 | 29.37 | trend_up | normal | normal |
| 01-24 14:30 | long | ema_trend | 106215.30 | 105226.39 | sl | -1.21 | -1.00 | 0.21 | 1 | 3 | 32.83 | trend_up | normal | squeeze |
| 01-27 17:00 | short | ema_trend | 99550.00 | 101504.66 | sl | -1.10 | -1.00 | 0.10 | 1 | 15 | 29.73 | trend_down | normal | normal |
| 02-02 02:00 | short | ema_trend | 100906.80 | 99441.66 | tp | +1.70 | +1.97 | 0.27 | 1 | 5 | 30.11 | trend_down | normal | normal |
| 02-11 23:00 | short | ema_trend | 95740.10 | 96762.31 | sl | -1.19 | -1.00 | 0.19 | 1 | 71 | 37.97 | trend_down | expanding | normal |
| 02-17 08:00 | short | ema_trend | 96153.70 | 96716.65 | sl | -1.34 | -1.00 | 0.34 | 1 | 24 | 28.39 | trend_down | normal | squeeze |
| 02-27 15:00 | short | ema_trend | 85267.10 | 82315.21 | tp | +1.87 | +1.99 | 0.11 | 1 | 42 | 29.75 | trend_down | expanding | normal |
| 03-03 11:00 | long | ema_trend | 92675.10 | 91393.03 | sl | -1.14 | -1.00 | 0.14 | 1 | 14 | 29.04 | trend_up | normal | squeeze |
| 05-08 14:30 | long | ema_trend | 99581.00 | 100781.39 | tp | +1.64 | +1.97 | 0.33 | 1 | 3 | 28.52 | trend_up | normal | normal |
| 05-18 22:30 | long | ema_trend | 105185.20 | 104130.94 | sl | -1.20 | -1.00 | 0.20 | 1 | 18 | 31.36 | trend_up | expanding | normal |
| 05-20 05:00 | long | ema_trend | 106306.60 | 105449.56 | sl | -1.25 | -1.00 | 0.25 | 1 | 5 | 34.11 | trend_up | normal | normal |
| 05-30 07:00 | short | ema_trend | 105491.00 | 104525.46 | tp | +1.53 | +1.96 | 0.43 | 1 | 38 | 28.09 | trend_down | compressing | normal |
| 06-17 21:00 | short | ema_trend | 104368.00 | 105324.39 | sl | -1.22 | -1.00 | 0.22 | 1 | 30 | 33.71 | trend_down | normal | normal |
| 07-11 14:00 | long | ema_trend | 117921.40 | 117014.77 | sl | -1.26 | -1.00 | 0.26 | 1 | 7 | 34.07 | trend_up | normal | normal |
| 08-17 23:30 | short | ema_trend | 117517.50 | 116754.24 | tp | +1.35 | +1.95 | 0.60 | 1 | 7 | 34.39 | trend_down | normal | squeeze |
| 08-24 20:00 | short | ema_trend | 112101.80 | 108792.23 | tp | +1.85 | +1.99 | 0.13 | 1 | 116 | 28.23 | trend_down | extreme | normal |
| 08-29 13:30 | short | ema_trend | 109669.30 | 107926.34 | tp | +1.73 | +1.98 | 0.25 | 1 | 22 | 34.69 | trend_down | expanding | normal |
| 10-02 06:30 | long | ema_trend | 118599.90 | 119790.89 | tp | +1.58 | +1.97 | 0.39 | 1 | 37 | 28.33 | trend_up | normal | squeeze |
| 10-14 15:00 | short | ema_trend | 111132.80 | 112602.62 | sl | -1.15 | -1.00 | 0.15 | 1 | 3 | 34.92 | trend_down | expanding | normal |
| 10-26 22:00 | long | ema_trend | 114576.40 | 116301.30 | tp | +1.71 | +1.98 | 0.26 | 1 | 36 | 29.86 | trend_up | expanding | normal |
| 11-14 19:00 | short | ema_trend | 95365.40 | 92290.29 | tp | +1.86 | +1.99 | 0.12 | 1 | 288 | 28.17 | trend_down | normal | normal |
| 11-20 23:30 | short | ema_trend | 87010.90 | 84244.90 | tp | +1.86 | +1.99 | 0.12 | 1 | 32 | 28.48 | trend_down | normal | normal |
| 11-21 16:00 | short | ema_trend | 82901.20 | 85008.02 | sl | -1.08 | -1.00 | 0.08 | 1 | 4 | 32.12 | trend_down | normal | normal |
| 11-27 16:30 | long | ema_trend | 91246.10 | 92811.71 | tp | +1.74 | +1.97 | 0.23 | 1 | 87 | 28.20 | trend_up | normal | normal |
| 12-01 11:00 | short | ema_trend | 86448.60 | 85412.53 | tp | +1.63 | +1.96 | 0.33 | 1 | 6 | 35.18 | trend_down | compressing | normal |
| 12-16 00:30 | short | ema_trend | 86093.60 | 86799.57 | sl | -1.24 | -1.00 | 0.24 | 1 | 40 | 30.44 | trend_down | compressing | normal |
| 01-02 15:30 | long | ema_trend | 89711.00 | 91917.79 | tp | +1.82 | +1.98 | 0.16 | 1 | 226 | 31.44 | trend_up | extreme | squeeze |
| 01-05 07:00 | long | ema_trend | 92584.30 | 93598.69 | tp | +1.60 | +1.96 | 0.36 | 1 | 31 | 29.04 | trend_up | normal | normal |
| 01-25 16:30 | short | ema_trend | 87898.50 | 86672.10 | tp | +1.69 | +1.97 | 0.28 | 1 | 11 | 30.76 | trend_down | expanding | normal |
| 02-10 14:30 | short | ema_trend | 68197.00 | 69225.70 | sl | -1.13 | -1.00 | 0.13 | 1 | 3 | 30.86 | trend_down | expanding | normal |
| 02-11 15:00 | short | ema_trend | 66088.00 | 67680.13 | sl | -1.08 | -1.00 | 0.08 | 1 | 17 | 30.69 | trend_down | expanding | normal |
| 02-18 16:00 | short | ema_trend | 67037.70 | 68004.91 | sl | -1.14 | -1.00 | 0.14 | 1 | 151 | 34.40 | trend_down | expanding | squeeze |
| 02-28 04:30 | short | ema_trend | 65616.70 | 64942.94 | tp | +1.56 | +1.94 | 0.38 | 1 | 7 | 28.78 | trend_down | compressing | squeeze |
| 03-16 11:00 | long | ema_trend | 73569.30 | 74876.36 | tp | +1.75 | +1.97 | 0.22 | 1 | 51 | 28.33 | trend_up | compressing | normal |
| 04-06 15:00 | long | ema_trend | 69667.50 | 68989.61 | sl | -1.21 | -1.00 | 0.21 | 1 | 31 | 34.33 | trend_up | expanding | squeeze |
| 04-14 14:00 | long | ema_trend | 75516.50 | 74938.97 | sl | -1.26 | -1.00 | 0.26 | 1 | 4 | 31.42 | trend_up | expanding | normal |
| 05-04 02:30 | long | ema_trend | 80129.30 | 79199.66 | sl | -1.17 | -1.00 | 0.17 | 1 | 30 | 30.30 | trend_up | expanding | normal |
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
| 10-24 14:30 | short | ema_trend | 80211.30 | 79357.31 | tp | +1.59 | +1.95 | 0.37 | 1 | 3 | 28.08 | trend_down | expanding | normal |
| 11-06 01:30 | short | ema_trend | 76088.60 | 74497.53 | tp | +1.79 | +1.98 | 0.19 | 1 | 273 | 34.67 | trend_down | compressing | squeeze |
| 11-29 09:00 | short | ema_trend | 58745.00 | 59244.73 | sl | -1.24 | -1.00 | 0.24 | 1 | 17 | 30.12 | trend_down | expanding | normal |
| 12-03 18:00 | short | ema_trend | 52098.00 | 53761.66 | sl | -1.06 | -1.00 | 0.06 | 1 | 13 | 31.22 | trend_down | normal | normal |
| 12-15 15:00 | short | ema_trend | 44679.60 | 45526.98 | sl | -1.11 | -1.00 | 0.11 | 1 | 12 | 29.99 | trend_down | normal | normal |

