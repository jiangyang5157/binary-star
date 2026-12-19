# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/ema_adx_band_trailing_round2.yaml`; split=full; symbols=['BTCUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## trail_atr2p5_2r_floor1p5_notp / BTCUSDT / full

- strategy=ema_adx_band; hash=`800377e7b8c9`; activate +2R; floor 1.5R; ATR trail 2.5; no TP

- **P&L**：n=30; win=63.3%; **netR=25.545**; grossR=32.356; feeR=6.810; avgR=0.852; avgWin=2.02; avgLoss=-1.16; payoff=1.73; **PF=3.00**; worst=-1.34; maxConsecLoss=2; maxDD=-2.49; TP/SL=0/11
- **Funnel**：enter=34; busy=4; active=30; filled=30; timeout=0; fill_rate=100.0%; signal_fill=88.2%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 34 == 4+30
- ✅ funnel: active == timeout + filled — 30 == 0+30
- ✅ funnel: filled == closed + open_end — 30 == 30+0
- ✅ all trade integrity checks — no errors

### by side（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| long | 16 | 17.964 | 22.136 | 4.172 | 75.0% | 1.123 | 1.90 | -1.21 | 1.57 | 4.72 | -1.30 |
| short | 14 | 7.581 | 10.220 | 2.638 | 50.0% | 0.542 | 2.22 | -1.14 | 1.95 | 1.95 | -1.34 |

### by exit_reason（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 11 | -12.801 | -11.000 | 1.801 | 0.0% | -1.164 | — | -1.16 | — | 0.00 | -1.34 |
| trail | 19 | 38.346 | 43.356 | 5.010 | 100.0% | 2.018 | 2.02 | — | — | — | 1.11 |

### by macro_regime（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend_down | 14 | 7.581 | 10.220 | 2.638 | 50.0% | 0.542 | 2.22 | -1.14 | 1.95 | 1.95 | -1.34 |
| trend_up | 16 | 17.964 | 22.136 | 4.172 | 75.0% | 1.123 | 1.90 | -1.21 | 1.57 | 4.72 | -1.30 |

### by adx_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25-30 | 30 | 25.545 | 32.356 | 6.810 | 63.3% | 0.852 | 2.02 | -1.16 | 1.73 | 3.00 | -1.34 |

### by vol_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 4 | 13.101 | 14.365 | 1.264 | 100.0% | 3.275 | 3.28 | — | — | — | 2.31 |
| expanding | 9 | -0.250 | 1.581 | 1.831 | 44.4% | -0.028 | 1.40 | -1.17 | 1.20 | 0.96 | -1.30 |
| extreme | 2 | 0.169 | 0.494 | 0.325 | 50.0% | 0.084 | 1.36 | -1.19 | 1.14 | 1.14 | -1.19 |
| normal | 15 | 12.526 | 15.917 | 3.390 | 66.7% | 0.835 | 1.83 | -1.15 | 1.59 | 3.17 | -1.34 |

### by squeeze_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 25 | 23.506 | 28.943 | 5.437 | 68.0% | 0.940 | 1.92 | -1.15 | 1.67 | 3.56 | -1.30 |
| squeeze | 5 | 2.040 | 3.413 | 1.373 | 40.0% | 0.408 | 2.82 | -1.20 | 2.35 | 1.57 | -1.34 |

### by fill_wait_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 30 | 25.545 | 32.356 | 6.810 | 63.3% | 0.852 | 2.02 | -1.16 | 1.73 | 3.00 | -1.34 |

### by hold_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 4 | -4.543 | -4.000 | 0.543 | 0.0% | -1.136 | — | -1.14 | — | 0.00 | -1.19 |
| 2-4 | 2 | 0.080 | 0.484 | 0.404 | 50.0% | 0.040 | 1.16 | -1.08 | 1.07 | 1.07 | -1.08 |
| 20+ | 21 | 25.774 | 30.776 | 5.002 | 76.2% | 1.227 | 1.99 | -1.21 | 1.64 | 5.25 | -1.34 |
| 5-9 | 3 | 4.234 | 5.096 | 0.862 | 66.7% | 1.411 | 2.68 | -1.12 | 2.40 | 4.79 | -1.12 |

### by hour_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 6 | 14.748 | 16.787 | 2.039 | 100.0% | 2.458 | 2.46 | — | — | — | 1.12 |
| 16-23 | 11 | 6.940 | 8.961 | 2.021 | 54.5% | 0.631 | 2.13 | -1.16 | 1.83 | 2.19 | -1.30 |
| 8-15 | 13 | 3.857 | 6.607 | 2.750 | 53.8% | 0.297 | 1.55 | -1.16 | 1.33 | 1.55 | -1.34 |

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

