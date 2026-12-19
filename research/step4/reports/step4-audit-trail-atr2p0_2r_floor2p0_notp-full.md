# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）

> variants=`research/step4/configs/ema_adx_band_trailing_round2.yaml`; split=full; symbols=['BTCUSDT']; read_mode=none; fixed SL/TP; source data root=/Users/yangjiang/workspace/binary-star/data

## trail_atr2p0_2r_floor2p0_notp / BTCUSDT / full

- strategy=ema_adx_band; hash=`800377e7b8c9`; activate +2R; floor 2R; ATR trail 2.0; no TP

- **P&L**：n=30; win=63.3%; **netR=23.852**; grossR=30.662; feeR=6.810; avgR=0.795; avgWin=1.93; avgLoss=-1.16; payoff=1.66; **PF=2.86**; worst=-1.34; maxConsecLoss=2; maxDD=-2.49; TP/SL=0/11
- **Funnel**：enter=34; busy=4; active=30; filled=30; timeout=0; fill_rate=100.0%; signal_fill=88.2%; avgWait=1.00

### Integrity checks

- ✅ funnel: enter == busy + active — 34 == 4+30
- ✅ funnel: active == timeout + filled — 30 == 0+30
- ✅ funnel: filled == closed + open_end — 30 == 30+0
- ✅ all trade integrity checks — no errors

### by side（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| long | 16 | 16.544 | 20.716 | 4.172 | 75.0% | 1.034 | 1.78 | -1.21 | 1.47 | 4.42 | -1.30 |
| short | 14 | 7.308 | 9.946 | 2.638 | 50.0% | 0.522 | 2.18 | -1.14 | 1.92 | 1.92 | -1.34 |

### by exit_reason（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sl | 11 | -12.801 | -11.000 | 1.801 | 0.0% | -1.164 | — | -1.16 | — | 0.00 | -1.34 |
| trail | 19 | 36.652 | 41.662 | 5.010 | 100.0% | 1.929 | 1.93 | — | — | — | 1.17 |

### by macro_regime（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trend_down | 14 | 7.308 | 9.946 | 2.638 | 50.0% | 0.522 | 2.18 | -1.14 | 1.92 | 1.92 | -1.34 |
| trend_up | 16 | 16.544 | 20.716 | 4.172 | 75.0% | 1.034 | 1.78 | -1.21 | 1.47 | 4.42 | -1.30 |

### by adx_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 25-30 | 30 | 23.852 | 30.662 | 6.810 | 63.3% | 0.795 | 1.93 | -1.16 | 1.66 | 2.86 | -1.34 |

### by vol_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| compressing | 4 | 12.837 | 14.101 | 1.264 | 100.0% | 3.209 | 3.21 | — | — | — | 1.80 |
| expanding | 9 | 0.447 | 2.278 | 1.831 | 44.4% | 0.050 | 1.57 | -1.17 | 1.35 | 1.08 | -1.30 |
| extreme | 2 | 0.312 | 0.637 | 0.325 | 50.0% | 0.156 | 1.50 | -1.19 | 1.26 | 1.26 | -1.19 |
| normal | 15 | 10.256 | 13.646 | 3.390 | 66.7% | 0.684 | 1.60 | -1.15 | 1.39 | 2.78 | -1.34 |

### by squeeze_state（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | 25 | 21.622 | 27.060 | 5.437 | 68.0% | 0.865 | 1.81 | -1.15 | 1.58 | 3.35 | -1.30 |
| squeeze | 5 | 2.230 | 3.603 | 1.373 | 40.0% | 0.446 | 2.92 | -1.20 | 2.43 | 1.62 | -1.34 |

### by fill_wait_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 30 | 23.852 | 30.662 | 6.810 | 63.3% | 0.795 | 1.93 | -1.16 | 1.66 | 2.86 | -1.34 |

### by hold_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-19 | 4 | -4.543 | -4.000 | 0.543 | 0.0% | -1.136 | — | -1.14 | — | 0.00 | -1.19 |
| 2-4 | 3 | 1.856 | 2.626 | 0.771 | 66.7% | 0.619 | 1.47 | -1.08 | 1.36 | 2.72 | -1.08 |
| 20+ | 21 | 23.415 | 28.417 | 5.002 | 76.2% | 1.115 | 1.84 | -1.21 | 1.52 | 4.86 | -1.34 |
| 5-9 | 2 | 3.124 | 3.619 | 0.495 | 50.0% | 1.562 | 4.24 | -1.12 | 3.80 | 3.80 | -1.12 |

### by hour_bucket（BTCUSDT）

| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0-7 | 6 | 15.572 | 17.611 | 2.039 | 100.0% | 2.595 | 2.60 | — | — | — | 1.18 |
| 16-23 | 11 | 3.846 | 5.868 | 2.021 | 54.5% | 0.350 | 1.61 | -1.16 | 1.38 | 1.66 | -1.30 |
| 8-15 | 13 | 4.433 | 7.183 | 2.750 | 53.8% | 0.341 | 1.63 | -1.16 | 1.40 | 1.63 | -1.34 |

### Trade ledger（BTCUSDT；前 200 笔）

| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|
| 01-06 02:00 | long | ema_trend | 98999.90 | 100607.54 | trail | +1.76 | +2.01 | 0.25 | 1 | 52 | 28.54 | trend_up | expanding | normal |
| 01-15 14:00 | long | ema_trend | 98907.00 | 97911.56 | sl | -1.20 | -1.00 | 0.20 | 1 | 99 | 28.69 | trend_up | expanding | normal |
| 01-18 12:00 | long | ema_trend | 103586.20 | 105155.70 | trail | +1.63 | +1.88 | 0.25 | 1 | 58 | 29.37 | trend_up | normal | normal |
| 01-27 17:00 | short | ema_trend | 99550.00 | 101504.66 | sl | -1.10 | -1.00 | 0.10 | 1 | 15 | 29.73 | trend_down | normal | normal |
| 02-17 08:00 | short | ema_trend | 96153.70 | 96716.65 | sl | -1.34 | -1.00 | 0.34 | 1 | 24 | 28.39 | trend_down | normal | squeeze |
| 02-27 15:00 | short | ema_trend | 85267.10 | 82496.10 | trail | +1.75 | +1.86 | 0.11 | 1 | 43 | 29.75 | trend_down | expanding | normal |
| 03-03 11:00 | long | ema_trend | 92675.10 | 91393.03 | sl | -1.14 | -1.00 | 0.14 | 1 | 14 | 29.04 | trend_up | normal | squeeze |
| 05-08 14:30 | long | ema_trend | 99581.00 | 100587.40 | trail | +1.32 | +1.65 | 0.33 | 1 | 4 | 28.52 | trend_up | normal | normal |
| 05-30 07:00 | short | ema_trend | 105491.00 | 104046.41 | trail | +2.50 | +2.93 | 0.43 | 1 | 40 | 28.09 | trend_down | compressing | normal |
| 08-24 20:00 | short | ema_trend | 112101.80 | 109375.90 | trail | +1.50 | +1.64 | 0.13 | 1 | 117 | 28.23 | trend_down | extreme | normal |
| 10-02 06:30 | long | ema_trend | 118599.90 | 119800.59 | trail | +1.59 | +1.98 | 0.39 | 1 | 38 | 28.33 | trend_up | normal | squeeze |
| 10-26 22:00 | long | ema_trend | 114576.40 | 115822.40 | trail | +1.17 | +1.43 | 0.26 | 1 | 37 | 29.86 | trend_up | expanding | normal |
| 11-14 19:00 | short | ema_trend | 95365.40 | 92282.10 | trail | +1.87 | +1.99 | 0.12 | 1 | 289 | 28.17 | trend_down | normal | normal |
| 11-20 23:30 | short | ema_trend | 87010.90 | 84331.30 | trail | +1.80 | +1.92 | 0.12 | 1 | 33 | 28.48 | trend_down | normal | normal |
| 11-21 16:30 | short | ema_trend | 83339.40 | 85498.19 | sl | -1.08 | -1.00 | 0.08 | 1 | 2 | 29.20 | trend_down | normal | normal |
| 11-27 16:30 | long | ema_trend | 91246.10 | 92821.71 | trail | +1.76 | +1.99 | 0.23 | 1 | 88 | 28.20 | trend_up | normal | normal |
| 01-05 07:00 | long | ema_trend | 92584.30 | 93379.90 | trail | +1.18 | +1.54 | 0.36 | 1 | 32 | 29.04 | trend_up | normal | normal |
| 02-10 15:00 | short | ema_trend | 68604.70 | 69779.68 | sl | -1.12 | -1.00 | 0.12 | 1 | 5 | 28.86 | trend_down | expanding | squeeze |
| 02-11 15:30 | short | ema_trend | 66730.00 | 68472.52 | sl | -1.08 | -1.00 | 0.08 | 1 | 190 | 28.45 | trend_down | expanding | normal |
| 02-28 04:30 | short | ema_trend | 65616.70 | 64013.70 | trail | +4.24 | +4.62 | 0.38 | 1 | 9 | 28.78 | trend_down | compressing | squeeze |
| 03-16 11:00 | long | ema_trend | 73569.30 | 74909.11 | trail | +1.80 | +2.02 | 0.22 | 1 | 53 | 28.33 | trend_up | compressing | normal |
| 05-04 15:00 | long | ema_trend | 80065.90 | 81656.60 | trail | +1.63 | +1.81 | 0.18 | 1 | 167 | 29.22 | trend_up | normal | normal |
| 05-10 22:30 | long | ema_trend | 81849.50 | 80991.40 | sl | -1.19 | -1.00 | 0.19 | 1 | 18 | 29.48 | trend_up | extreme | normal |
| 07-11 17:30 | long | ema_trend | 64329.80 | 63899.86 | sl | -1.30 | -1.00 | 0.30 | 1 | 23 | 28.38 | trend_up | expanding | normal |
| 08-20 04:30 | long | ema_trend | 69339.80 | 72006.50 | trail | +4.29 | +4.53 | 0.24 | 1 | 24 | 29.83 | trend_up | compressing | normal |
| 09-15 18:30 | short | ema_trend | 75745.10 | 76769.91 | sl | -1.15 | -1.00 | 0.15 | 1 | 166 | 29.87 | trend_down | expanding | normal |
| 09-20 22:00 | long | ema_trend | 81256.10 | 82194.70 | trail | +1.57 | +1.90 | 0.33 | 1 | 42 | 28.37 | trend_up | normal | normal |
| 10-01 11:00 | long | ema_trend | 83831.20 | 84918.18 | trail | +1.68 | +1.98 | 0.31 | 1 | 27 | 28.00 | trend_up | normal | normal |
| 10-24 14:30 | short | ema_trend | 80211.30 | 79347.61 | trail | +1.61 | +1.98 | 0.37 | 1 | 4 | 28.08 | trend_down | expanding | normal |
| 12-15 15:00 | short | ema_trend | 44679.60 | 45526.98 | sl | -1.11 | -1.00 | 0.11 | 1 | 12 | 29.99 | trend_down | normal | normal |

