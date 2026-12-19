# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/ema_adx_band_trailing_round2.yaml`; split=old; symbols=['BTCUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## trail_atr2p5_2r_floor1p5_notp / BTCUSDT / old

- strategy=ema_adx_band; hash=`800377e7b8c9`; activate +2R; floor 1.5R; ATR trail 2.5; no TP

- **P&L**：n=16; win=68.8%; **netR=12.119**; grossR=15.615; feeR=3.496; avgR=0.757; avgWin=1.63; avgLoss=-1.17; payoff=1.39; **PF=3.07**; worst=-1.34; maxConsecLoss=2; maxDD=-2.44; TP/SL=0/5
- **Funnel**：enter=18; busy=2; active=16; filled=16; timeout=0; fill_rate=100.0%; signal_fill=88.9%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 18 == 2+16
- ✅ funnel: active == timeout + filled — 16 == 0+16
- ✅ funnel: filled == closed + open_end — 16 == 16+0
- ✅ all trade integrity checks — no errors

### by side（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| long | 8 | 5.442 | 7.491 | 2.049 | 75.0% | 0.680 | 1.30 | -1.17 | 1.11 | 3.32 | -1.20 |
| short | 8 | 6.677 | 8.123 | 1.446 | 62.5% | 0.835 | 2.04 | -1.17 | 1.74 | 2.90 | -1.34 |

### by exit_reason（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 5 | -5.864 | -5.000 | 0.864 | 0.0% | -1.173 | — | -1.17 | — | 0.00 | -1.34 |
| trail | 11 | 17.983 | 20.615 | 2.632 | 100.0% | 1.635 | 1.63 | — | — | — | 1.16 |

### by macro_regime（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend_down | 8 | 6.677 | 8.123 | 1.446 | 62.5% | 0.835 | 2.04 | -1.17 | 1.74 | 2.90 | -1.34 |
| trend_up | 8 | 5.442 | 7.491 | 2.049 | 75.0% | 0.680 | 1.30 | -1.17 | 1.11 | 3.32 | -1.20 |

### by adx_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25-30 | 16 | 12.119 | 15.615 | 3.496 | 68.8% | 0.757 | 1.63 | -1.17 | 1.39 | 3.07 | -1.34 |

### by vol_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 1 | 2.307 | 2.736 | 0.428 | 100.0% | 2.307 | 2.31 | — | — | — | 2.31 |
| expanding | 4 | 3.280 | 4.104 | 0.823 | 75.0% | 0.820 | 1.49 | -1.20 | 1.25 | 3.74 | -1.20 |
| extreme | 1 | 1.359 | 1.494 | 0.135 | 100.0% | 1.359 | 1.36 | — | — | — | 1.36 |
| normal | 10 | 5.172 | 7.282 | 2.110 | 60.0% | 0.517 | 1.64 | -1.17 | 1.41 | 2.11 | -1.34 |

### by squeeze_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 13 | 13.203 | 15.821 | 2.618 | 76.9% | 1.016 | 1.66 | -1.13 | 1.47 | 4.91 | -1.20 |
| squeeze | 3 | -1.085 | -0.207 | 0.878 | 33.3% | -0.362 | 1.40 | -1.24 | 1.13 | 0.56 | -1.34 |

### by fill_wait_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 16 | 12.119 | 15.615 | 3.496 | 68.8% | 0.757 | 1.63 | -1.17 | 1.39 | 3.07 | -1.34 |

### by hold_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 2 | -2.246 | -2.000 | 0.246 | 0.0% | -1.123 | — | -1.12 | — | 0.00 | -1.14 |
| 2-4 | 2 | 0.080 | 0.484 | 0.404 | 50.0% | 0.040 | 1.16 | -1.08 | 1.07 | 1.07 | -1.08 |
| 20+ | 12 | 14.285 | 17.131 | 2.846 | 83.3% | 1.190 | 1.68 | -1.27 | 1.32 | 6.62 | -1.34 |

### by hour_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 3 | 5.273 | 6.340 | 1.067 | 100.0% | 1.758 | 1.76 | — | — | — | 1.40 |
| 16-23 | 7 | 6.384 | 7.438 | 1.055 | 71.4% | 0.912 | 1.71 | -1.09 | 1.57 | 3.93 | -1.10 |
| 8-15 | 6 | 0.463 | 1.836 | 1.374 | 50.0% | 0.077 | 1.38 | -1.23 | 1.13 | 1.13 | -1.34 |

### Trade ledger（BTCUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 01-06 02:00 | long | ema_trend | 98999.90 | 100449.43 | trail | +1.56 | +1.81 | 0.25 | 1 | 52 | 28.54 | trend_up | expanding | normal |
| 01-15 14:00 | long | ema_trend | 98907.00 | 97911.56 | sl | -1.20 | -1.00 | 0.20 | 1 | 99 | 28.69 | trend_up | expanding | normal |
| 01-18 12:00 | long | ema_trend | 103586.20 | 104830.31 | trail | +1.24 | +1.49 | 0.25 | 1 | 59 | 29.37 | trend_up | normal | normal |
| 01-27 17:00 | short | ema_trend | 99550.00 | 101504.66 | sl | -1.10 | -1.00 | 0.10 | 1 | 15 | 29.73 | trend_down | normal | normal |
| 02-17 08:00 | short | ema_trend | 96153.70 | 96716.65 | sl | -1.34 | -1.00 | 0.34 | 1 | 24 | 28.39 | trend_down | normal | squeeze |
| 02-27 15:00 | short | ema_trend | 85267.10 | 82496.10 | trail | +1.75 | +1.86 | 0.11 | 1 | 43 | 29.75 | trend_down | expanding | normal |
| 03-03 11:00 | long | ema_trend | 92675.10 | 91393.03 | sl | -1.14 | -1.00 | 0.14 | 1 | 14 | 29.04 | trend_up | normal | squeeze |
| 05-08 14:30 | long | ema_trend | 99581.00 | 100486.29 | trail | +1.16 | +1.48 | 0.33 | 1 | 4 | 28.52 | trend_up | normal | normal |
| 05-30 07:00 | short | ema_trend | 105491.00 | 104142.97 | trail | +2.31 | +2.74 | 0.43 | 1 | 40 | 28.09 | trend_down | compressing | normal |
| 08-24 20:00 | short | ema_trend | 112101.80 | 109614.62 | trail | +1.36 | +1.49 | 0.13 | 1 | 117 | 28.23 | trend_down | extreme | normal |
| 10-02 06:30 | long | ema_trend | 118599.90 | 119685.55 | trail | +1.40 | +1.79 | 0.39 | 1 | 40 | 28.33 | trend_up | normal | squeeze |
| 10-26 22:00 | long | ema_trend | 114576.40 | 115822.40 | trail | +1.17 | +1.43 | 0.26 | 1 | 37 | 29.86 | trend_up | expanding | normal |
| 11-14 19:00 | short | ema_trend | 95365.40 | 90559.55 | trail | +2.98 | +3.11 | 0.12 | 1 | 340 | 28.17 | trend_down | normal | normal |
| 11-20 23:30 | short | ema_trend | 87010.90 | 84331.30 | trail | +1.80 | +1.92 | 0.12 | 1 | 33 | 28.48 | trend_down | normal | normal |
| 11-21 16:30 | short | ema_trend | 83339.40 | 85498.19 | sl | -1.08 | -1.00 | 0.08 | 1 | 2 | 29.20 | trend_down | normal | normal |
| 11-27 16:30 | long | ema_trend | 91246.10 | 92425.31 | trail | +1.26 | +1.49 | 0.23 | 1 | 88 | 28.20 | trend_up | normal | normal |

