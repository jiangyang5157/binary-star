# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/ema_adx_band_trailing_round2.yaml`; split=new; symbols=['BTCUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## trail_atr2p5_2r_floor1p5_notp / BTCUSDT / new

- strategy=ema_adx_band; hash=`800377e7b8c9`; activate +2R; floor 1.5R; ATR trail 2.5; no TP

- **P&L**：n=14; win=57.1%; **netR=13.427**; grossR=16.741; feeR=3.315; avgR=0.959; avgWin=2.55; avgLoss=-1.16; payoff=2.20; **PF=2.94**; worst=-1.30; maxConsecLoss=2; maxDD=-2.49; TP/SL=0/6
- **Funnel**：enter=16; busy=2; active=14; filled=14; timeout=0; fill_rate=100.0%; signal_fill=87.5%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 16 == 2+14
- ✅ funnel: active == timeout + filled — 14 == 0+14
- ✅ funnel: filled == closed + open_end — 14 == 14+0
- ✅ all trade integrity checks — no errors

### by side（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| long | 8 | 12.522 | 14.645 | 2.122 | 75.0% | 1.565 | 2.50 | -1.25 | 2.01 | 6.03 | -1.30 |
| short | 6 | 0.904 | 2.096 | 1.192 | 33.3% | 0.151 | 2.68 | -1.11 | 2.41 | 1.20 | -1.15 |

### by exit_reason（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 6 | -6.937 | -6.000 | 0.937 | 0.0% | -1.156 | — | -1.16 | — | 0.00 | -1.30 |
| trail | 8 | 20.363 | 22.741 | 2.378 | 100.0% | 2.545 | 2.55 | — | — | — | 1.11 |

### by macro_regime（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend_down | 6 | 0.904 | 2.096 | 1.192 | 33.3% | 0.151 | 2.68 | -1.11 | 2.41 | 1.20 | -1.15 |
| trend_up | 8 | 12.522 | 14.645 | 2.122 | 75.0% | 1.565 | 2.50 | -1.25 | 2.01 | 6.03 | -1.30 |

### by adx_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25-30 | 14 | 13.427 | 16.741 | 3.315 | 57.1% | 0.959 | 2.55 | -1.16 | 2.20 | 2.94 | -1.30 |

### by vol_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 3 | 10.793 | 11.629 | 0.836 | 100.0% | 3.598 | 3.60 | — | — | — | 2.44 |
| expanding | 5 | -3.531 | -2.523 | 1.008 | 20.0% | -0.706 | 1.11 | -1.16 | 0.96 | 0.24 | -1.30 |
| extreme | 1 | -1.191 | -1.000 | 0.191 | 0.0% | -1.191 | — | -1.19 | — | 0.00 | -1.19 |
| normal | 5 | 7.354 | 8.635 | 1.281 | 80.0% | 1.471 | 2.11 | -1.11 | 1.91 | 7.65 | -1.11 |

### by squeeze_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 12 | 10.302 | 13.122 | 2.820 | 58.3% | 0.859 | 2.30 | -1.16 | 1.98 | 2.77 | -1.30 |
| squeeze | 2 | 3.124 | 3.619 | 0.495 | 50.0% | 1.562 | 4.24 | -1.12 | 3.80 | 3.80 | -1.12 |

### by fill_wait_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 14 | 13.427 | 16.741 | 3.315 | 57.1% | 0.959 | 2.55 | -1.16 | 2.20 | 2.94 | -1.30 |

### by hold_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 2 | -2.296 | -2.000 | 0.296 | 0.0% | -1.148 | — | -1.15 | — | 0.00 | -1.19 |
| 20+ | 9 | 11.489 | 13.645 | 2.156 | 66.7% | 1.277 | 2.50 | -1.17 | 2.13 | 4.26 | -1.30 |
| 5-9 | 3 | 4.234 | 5.096 | 0.862 | 66.7% | 1.411 | 2.68 | -1.12 | 2.40 | 4.79 | -1.12 |

### by hour_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 3 | 9.475 | 10.447 | 0.972 | 100.0% | 3.158 | 3.16 | — | — | — | 1.12 |
| 16-23 | 4 | 0.556 | 1.523 | 0.967 | 25.0% | 0.139 | 4.19 | -1.21 | 3.46 | 1.15 | -1.30 |
| 8-15 | 7 | 3.395 | 4.771 | 1.376 | 57.1% | 0.485 | 1.67 | -1.10 | 1.52 | 2.03 | -1.12 |

### Trade ledger（BTCUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 01-05 07:00 | long | ema_trend | 92584.30 | 93350.09 | trail | +1.12 | +1.48 | 0.36 | 1 | 32 | 29.04 | trend_up | normal | normal |
| 02-10 15:00 | short | ema_trend | 68604.70 | 69779.68 | sl | -1.12 | -1.00 | 0.12 | 1 | 5 | 28.86 | trend_down | expanding | squeeze |
| 02-11 15:30 | short | ema_trend | 66730.00 | 68472.52 | sl | -1.08 | -1.00 | 0.08 | 1 | 190 | 28.45 | trend_down | expanding | normal |
| 02-28 04:30 | short | ema_trend | 65616.70 | 64013.70 | trail | +4.24 | +4.62 | 0.38 | 1 | 9 | 28.78 | trend_down | compressing | squeeze |
| 03-16 11:00 | long | ema_trend | 73569.30 | 75335.42 | trail | +2.44 | +2.66 | 0.22 | 1 | 60 | 28.33 | trend_up | compressing | normal |
| 05-04 15:00 | long | ema_trend | 80065.90 | 81951.43 | trail | +1.97 | +2.15 | 0.18 | 1 | 184 | 29.22 | trend_up | normal | normal |
| 05-10 22:30 | long | ema_trend | 81849.50 | 80991.40 | sl | -1.19 | -1.00 | 0.19 | 1 | 18 | 29.48 | trend_up | extreme | normal |
| 07-11 17:30 | long | ema_trend | 64329.80 | 63899.86 | sl | -1.30 | -1.00 | 0.30 | 1 | 23 | 28.38 | trend_up | expanding | normal |
| 08-20 04:30 | long | ema_trend | 69339.80 | 71898.86 | trail | +4.11 | +4.35 | 0.24 | 1 | 24 | 29.83 | trend_up | compressing | normal |
| 09-15 18:30 | short | ema_trend | 75745.10 | 76769.91 | sl | -1.15 | -1.00 | 0.15 | 1 | 166 | 29.87 | trend_down | expanding | normal |
| 09-20 22:00 | long | ema_trend | 81256.10 | 83491.60 | trail | +4.19 | +4.52 | 0.33 | 1 | 43 | 28.37 | trend_up | normal | normal |
| 10-01 11:00 | long | ema_trend | 83831.20 | 84643.93 | trail | +1.18 | +1.48 | 0.31 | 1 | 28 | 28.00 | trend_up | normal | normal |
| 10-24 14:30 | short | ema_trend | 80211.30 | 79566.03 | trail | +1.11 | +1.48 | 0.37 | 1 | 5 | 28.08 | trend_down | expanding | normal |
| 12-15 15:00 | short | ema_trend | 44679.60 | 45526.98 | sl | -1.11 | -1.00 | 0.11 | 1 | 12 | 29.99 | trend_down | normal | normal |

