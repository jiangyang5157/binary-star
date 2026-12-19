# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round7_adxcap.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 34654, 'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=34.9s.

## Variant `ema_adx28_30_atr2p5`

H20 — ADX cap 30 (avoid overextended trend)

- strategy: `ema_trend`; strategy_hash: `397339c92a27`

- BTCUSDT [full] decisions=34654 enter=34 timeout=0 busy=4 closed=30 win=63.3% netR=19.629 grossR=26.440 feeR=6.810 avgR=0.654 maxDD=-2.49 TP/SL=19/11
- BTCUSDT [dev] decisions=31584 enter=31 timeout=0 busy=3 closed=28 win=64.3% netR=19.147 grossR=25.485 feeR=6.338 avgR=0.684 maxDD=-2.49 TP/SL=18/10
- BTCUSDT [val] decisions=3070 enter=3 timeout=0 busy=1 closed=2 win=50.0% netR=0.482 grossR=0.955 feeR=0.473 avgR=0.241 maxDD=-1.11 TP/SL=1/1
- BTCUSDT [old] decisions=17280 enter=18 timeout=0 busy=2 closed=16 win=68.8% netR=13.248 grossR=16.744 feeR=3.496 avgR=0.828 maxDD=-2.44 TP/SL=11/5
- BTCUSDT [new] decisions=17374 enter=16 timeout=0 busy=2 closed=14 win=57.1% netR=6.381 grossR=9.695 feeR=3.315 avgR=0.456 maxDD=-2.49 TP/SL=8/6
- XAUTUSDT [full] decisions=12161 enter=11 timeout=0 busy=1 closed=10 win=30.0% netR=-4.900 grossR=-1.258 feeR=3.642 avgR=-0.490 maxDD=-5.29 TP/SL=3/7
- XAUTUSDT [dev] decisions=9092 enter=7 timeout=0 busy=0 closed=7 win=28.6% netR=-3.735 grossR=-1.154 feeR=2.582 avgR=-0.534 maxDD=-4.16 TP/SL=2/5
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=1 closed=3 win=33.3% netR=-1.165 grossR=-0.104 feeR=1.060 avgR=-0.388 maxDD=-1.42 TP/SL=1/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=11 timeout=0 busy=1 closed=10 win=30.0% netR=-4.900 grossR=-1.258 feeR=3.642 avgR=-0.490 maxDD=-5.29 TP/SL=3/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_30_atr2p5 | dev | BTCUSDT | 28 | 64.3% | 19.147 | 0.684 | 25.485 | 6.338 | 0.23 | 1.71 | -1.17 | 1.47 | 2.64 | -1.34 | 2 | -2.49 | 18/10 |
| ema_adx28_30_atr2p5 | val | BTCUSDT | 2 | 50.0% | 0.482 | 0.241 | 0.955 | 0.473 | 0.24 | 1.59 | -1.11 | 1.44 | 1.44 | -1.11 | 1 | -1.11 | 1/1 |
| ema_adx28_30_atr2p5 | full | BTCUSDT | 30 | 63.3% | 19.629 | 0.654 | 26.440 | 6.810 | 0.23 | 1.71 | -1.16 | 1.47 | 2.53 | -1.34 | 2 | -2.49 | 19/11 |
| ema_adx28_30_atr2p5 | old | BTCUSDT | 16 | 68.8% | 13.248 | 0.828 | 16.744 | 3.496 | 0.22 | 1.74 | -1.17 | 1.48 | 3.26 | -1.34 | 2 | -2.44 | 11/5 |
| ema_adx28_30_atr2p5 | new | BTCUSDT | 14 | 57.1% | 6.381 | 0.456 | 9.695 | 3.315 | 0.24 | 1.66 | -1.16 | 1.44 | 1.92 | -1.30 | 2 | -2.49 | 8/6 |
| ema_adx28_30_atr2p5 | dev | XAUTUSDT | 7 | 28.6% | -3.735 | -0.534 | -1.154 | 2.582 | 0.37 | 1.60 | -1.39 | 1.15 | 0.46 | -1.48 | 3 | -4.16 | 2/5 |
| ema_adx28_30_atr2p5 | val | XAUTUSDT | 3 | 33.3% | -1.165 | -0.388 | -0.104 | 1.060 | 0.35 | 1.49 | -1.33 | 1.12 | 0.56 | -1.42 | 1 | -1.42 | 1/2 |
| ema_adx28_30_atr2p5 | full | XAUTUSDT | 10 | 30.0% | -4.900 | -0.490 | -1.258 | 3.642 | 0.36 | 1.56 | -1.37 | 1.14 | 0.49 | -1.48 | 3 | -5.29 | 3/7 |
| ema_adx28_30_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5 | new | XAUTUSDT | 10 | 30.0% | -4.900 | -0.490 | -1.258 | 3.642 | 0.36 | 1.56 | -1.37 | 1.14 | 0.49 | -1.48 | 3 | -5.29 | 3/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5 | dev | BTCUSDT | 31 | 3 | 28 | 28 | 28 | 0 | 0 | **100.0%** | 0.0% | 90.3% | 1.00 |
| ema_adx28_30_atr2p5 | val | BTCUSDT | 3 | 1 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| ema_adx28_30_atr2p5 | full | BTCUSDT | 34 | 4 | 30 | 30 | 30 | 0 | 0 | **100.0%** | 0.0% | 88.2% | 1.00 |
| ema_adx28_30_atr2p5 | old | BTCUSDT | 18 | 2 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 88.9% | 1.00 |
| ema_adx28_30_atr2p5 | new | BTCUSDT | 16 | 2 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 87.5% | 1.00 |
| ema_adx28_30_atr2p5 | dev | XAUTUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5 | val | XAUTUSDT | 4 | 1 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 75.0% | 1.00 |
| ema_adx28_30_atr2p5 | full | XAUTUSDT | 11 | 1 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |
| ema_adx28_30_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5 | new | XAUTUSDT | 11 | 1 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5 | BTCUSDT | ema_trend | 34 | 4 | 0 | 30 | 100.0% | 30 | 63.3% | 19.629 | 26.440 | 6.810 | 1.47 | 2.53 |
| ema_adx28_30_atr2p5 | XAUTUSDT | ema_trend | 11 | 1 | 0 | 10 | 100.0% | 10 | 30.0% | -4.900 | -1.258 | 3.642 | 1.14 | 0.49 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 28479, 'macro_filter': 4839, 'micro_adx_low': 1196, 'micro_adx_high': 58, 'trend_ema_filter': 47, 'risk_gate': 1, 'rr_net_failed': 1}, 'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 455, 'micro_adx_high': 23, 'trend_ema_filter': 17, 'risk_gate': 12, 'rr_net_failed': 12}}

## Variant `ema_adx28_31_atr2p5`

H21 — ADX cap 31

- strategy: `ema_trend`; strategy_hash: `09a2df92ca9f`

- BTCUSDT [full] decisions=34654 enter=46 timeout=0 busy=10 closed=36 win=61.1% netR=21.186 grossR=29.365 feeR=8.179 avgR=0.588 maxDD=-2.49 TP/SL=22/14
- BTCUSDT [dev] decisions=31584 enter=42 timeout=0 busy=9 closed=33 win=63.6% netR=21.939 grossR=29.410 feeR=7.471 avgR=0.665 maxDD=-2.49 TP/SL=21/12
- BTCUSDT [val] decisions=3070 enter=4 timeout=0 busy=1 closed=3 win=33.3% netR=-0.753 grossR=-0.045 feeR=0.708 avgR=-0.251 maxDD=-2.34 TP/SL=1/2
- BTCUSDT [old] decisions=17280 enter=22 timeout=0 busy=4 closed=18 win=66.7% netR=13.706 grossR=17.718 feeR=4.012 avgR=0.761 maxDD=-1.34 TP/SL=12/6
- BTCUSDT [new] decisions=17374 enter=24 timeout=0 busy=6 closed=18 win=55.6% netR=7.480 grossR=11.647 feeR=4.167 avgR=0.416 maxDD=-2.49 TP/SL=10/8
- XAUTUSDT [full] decisions=12161 enter=14 timeout=0 busy=3 closed=11 win=36.4% netR=-3.428 grossR=0.645 feeR=4.073 avgR=-0.312 maxDD=-5.33 TP/SL=4/7
- XAUTUSDT [dev] decisions=9092 enter=9 timeout=0 busy=2 closed=7 win=28.6% netR=-3.780 grossR=-1.154 feeR=2.627 avgR=-0.540 maxDD=-4.16 TP/SL=2/5
- XAUTUSDT [val] decisions=3069 enter=5 timeout=0 busy=1 closed=4 win=50.0% netR=0.352 grossR=1.799 feeR=1.447 avgR=0.088 maxDD=-1.42 TP/SL=2/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=14 timeout=0 busy=3 closed=11 win=36.4% netR=-3.428 grossR=0.645 feeR=4.073 avgR=-0.312 maxDD=-5.33 TP/SL=4/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_31_atr2p5 | dev | BTCUSDT | 33 | 63.6% | 21.939 | 0.665 | 29.410 | 7.471 | 0.23 | 1.72 | -1.18 | 1.46 | 2.55 | -1.34 | 2 | -2.49 | 21/12 |
| ema_adx28_31_atr2p5 | val | BTCUSDT | 3 | 33.3% | -0.753 | -0.251 | -0.045 | 0.708 | 0.24 | 1.59 | -1.17 | 1.36 | 0.68 | -1.24 | 2 | -2.34 | 1/2 |
| ema_adx28_31_atr2p5 | full | BTCUSDT | 36 | 61.1% | 21.186 | 0.588 | 29.365 | 8.179 | 0.23 | 1.71 | -1.18 | 1.45 | 2.29 | -1.34 | 2 | -2.49 | 22/14 |
| ema_adx28_31_atr2p5 | old | BTCUSDT | 18 | 66.7% | 13.706 | 0.761 | 17.718 | 4.012 | 0.22 | 1.73 | -1.18 | 1.46 | 2.93 | -1.34 | 1 | -1.34 | 12/6 |
| ema_adx28_31_atr2p5 | new | BTCUSDT | 18 | 55.6% | 7.480 | 0.416 | 11.647 | 4.167 | 0.23 | 1.68 | -1.17 | 1.44 | 1.80 | -1.30 | 2 | -2.49 | 10/8 |
| ema_adx28_31_atr2p5 | dev | XAUTUSDT | 7 | 28.6% | -3.780 | -0.540 | -1.154 | 2.627 | 0.38 | 1.60 | -1.39 | 1.14 | 0.46 | -1.48 | 3 | -4.16 | 2/5 |
| ema_adx28_31_atr2p5 | val | XAUTUSDT | 4 | 50.0% | 0.352 | 0.088 | 1.799 | 1.447 | 0.36 | 1.50 | -1.33 | 1.13 | 1.13 | -1.42 | 1 | -1.42 | 2/2 |
| ema_adx28_31_atr2p5 | full | XAUTUSDT | 11 | 36.4% | -3.428 | -0.312 | 0.645 | 4.073 | 0.37 | 1.55 | -1.38 | 1.13 | 0.64 | -1.48 | 3 | -5.33 | 4/7 |
| ema_adx28_31_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_31_atr2p5 | new | XAUTUSDT | 11 | 36.4% | -3.428 | -0.312 | 0.645 | 4.073 | 0.37 | 1.55 | -1.38 | 1.13 | 0.64 | -1.48 | 3 | -5.33 | 4/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_31_atr2p5 | dev | BTCUSDT | 42 | 9 | 33 | 33 | 33 | 0 | 0 | **100.0%** | 0.0% | 78.6% | 1.00 |
| ema_adx28_31_atr2p5 | val | BTCUSDT | 4 | 1 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 75.0% | 1.00 |
| ema_adx28_31_atr2p5 | full | BTCUSDT | 46 | 10 | 36 | 36 | 36 | 0 | 0 | **100.0%** | 0.0% | 78.3% | 1.00 |
| ema_adx28_31_atr2p5 | old | BTCUSDT | 22 | 4 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 81.8% | 1.00 |
| ema_adx28_31_atr2p5 | new | BTCUSDT | 24 | 6 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 75.0% | 1.00 |
| ema_adx28_31_atr2p5 | dev | XAUTUSDT | 9 | 2 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 77.8% | 1.00 |
| ema_adx28_31_atr2p5 | val | XAUTUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_adx28_31_atr2p5 | full | XAUTUSDT | 14 | 3 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 78.6% | 1.00 |
| ema_adx28_31_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_31_atr2p5 | new | XAUTUSDT | 14 | 3 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 78.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_31_atr2p5 | BTCUSDT | ema_trend | 46 | 10 | 0 | 36 | 100.0% | 36 | 61.1% | 21.186 | 29.365 | 8.179 | 1.45 | 2.29 |
| ema_adx28_31_atr2p5 | XAUTUSDT | ema_trend | 14 | 3 | 0 | 11 | 100.0% | 11 | 36.4% | -3.428 | 0.645 | 4.073 | 1.13 | 0.64 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 28479, 'macro_filter': 4839, 'micro_adx_low': 1196, 'trend_ema_filter': 47, 'micro_adx_high': 45, 'risk_gate': 2, 'rr_net_failed': 2}, 'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 455, 'micro_adx_high': 18, 'trend_ema_filter': 17, 'risk_gate': 14, 'rr_net_failed': 14}}

## Variant `ema_adx28_32_atr2p5`

H22 — ADX cap 32

- strategy: `ema_trend`; strategy_hash: `29340af3348c`

- BTCUSDT [full] decisions=34654 enter=57 timeout=0 busy=15 closed=42 win=52.4% netR=14.014 grossR=23.364 feeR=9.349 avgR=0.334 maxDD=-4.34 TP/SL=22/20
- BTCUSDT [dev] decisions=31584 enter=52 timeout=0 busy=14 closed=38 win=55.3% netR=15.830 grossR=24.409 feeR=8.579 avgR=0.417 maxDD=-4.34 TP/SL=21/17
- BTCUSDT [val] decisions=3070 enter=5 timeout=0 busy=1 closed=4 win=25.0% netR=-1.816 grossR=-1.045 feeR=0.770 avgR=-0.454 maxDD=-3.40 TP/SL=1/3
- BTCUSDT [old] decisions=17280 enter=26 timeout=0 busy=6 closed=20 win=60.0% netR=11.374 grossR=15.718 feeR=4.344 avgR=0.569 maxDD=-1.34 TP/SL=12/8
- BTCUSDT [new] decisions=17374 enter=31 timeout=0 busy=9 closed=22 win=45.5% netR=2.640 grossR=7.646 feeR=5.005 avgR=0.120 maxDD=-4.34 TP/SL=10/12
- XAUTUSDT [full] decisions=12161 enter=16 timeout=0 busy=5 closed=11 win=36.4% netR=-3.457 grossR=0.638 feeR=4.095 avgR=-0.314 maxDD=-5.33 TP/SL=4/7
- XAUTUSDT [dev] decisions=9092 enter=10 timeout=0 busy=3 closed=7 win=28.6% netR=-3.780 grossR=-1.154 feeR=2.627 avgR=-0.540 maxDD=-4.16 TP/SL=2/5
- XAUTUSDT [val] decisions=3069 enter=6 timeout=0 busy=2 closed=4 win=50.0% netR=0.324 grossR=1.792 feeR=1.468 avgR=0.081 maxDD=-1.42 TP/SL=2/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=16 timeout=0 busy=5 closed=11 win=36.4% netR=-3.457 grossR=0.638 feeR=4.095 avgR=-0.314 maxDD=-5.33 TP/SL=4/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_32_atr2p5 | dev | BTCUSDT | 38 | 55.3% | 15.830 | 0.417 | 24.409 | 8.579 | 0.23 | 1.72 | -1.19 | 1.44 | 1.78 | -1.34 | 3 | -4.34 | 21/17 |
| ema_adx28_32_atr2p5 | val | BTCUSDT | 4 | 25.0% | -1.816 | -0.454 | -1.045 | 0.770 | 0.19 | 1.59 | -1.13 | 1.40 | 0.47 | -1.24 | 3 | -3.40 | 1/3 |
| ema_adx28_32_atr2p5 | full | BTCUSDT | 42 | 52.4% | 14.014 | 0.334 | 23.364 | 9.349 | 0.22 | 1.71 | -1.18 | 1.45 | 1.59 | -1.34 | 3 | -4.34 | 22/20 |
| ema_adx28_32_atr2p5 | old | BTCUSDT | 20 | 60.0% | 11.374 | 0.569 | 15.718 | 4.344 | 0.22 | 1.73 | -1.18 | 1.47 | 2.20 | -1.34 | 1 | -1.34 | 12/8 |
| ema_adx28_32_atr2p5 | new | BTCUSDT | 22 | 45.5% | 2.640 | 0.120 | 7.646 | 5.005 | 0.23 | 1.68 | -1.18 | 1.42 | 1.19 | -1.30 | 3 | -4.34 | 10/12 |
| ema_adx28_32_atr2p5 | dev | XAUTUSDT | 7 | 28.6% | -3.780 | -0.540 | -1.154 | 2.627 | 0.38 | 1.60 | -1.39 | 1.14 | 0.46 | -1.48 | 3 | -4.16 | 2/5 |
| ema_adx28_32_atr2p5 | val | XAUTUSDT | 4 | 50.0% | 0.324 | 0.081 | 1.792 | 1.468 | 0.37 | 1.49 | -1.33 | 1.12 | 1.12 | -1.42 | 1 | -1.42 | 2/2 |
| ema_adx28_32_atr2p5 | full | XAUTUSDT | 11 | 36.4% | -3.457 | -0.314 | 0.638 | 4.095 | 0.37 | 1.54 | -1.38 | 1.12 | 0.64 | -1.48 | 3 | -5.33 | 4/7 |
| ema_adx28_32_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_32_atr2p5 | new | XAUTUSDT | 11 | 36.4% | -3.457 | -0.314 | 0.638 | 4.095 | 0.37 | 1.54 | -1.38 | 1.12 | 0.64 | -1.48 | 3 | -5.33 | 4/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_32_atr2p5 | dev | BTCUSDT | 52 | 14 | 38 | 38 | 38 | 0 | 0 | **100.0%** | 0.0% | 73.1% | 1.00 |
| ema_adx28_32_atr2p5 | val | BTCUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_adx28_32_atr2p5 | full | BTCUSDT | 57 | 15 | 42 | 42 | 42 | 0 | 0 | **100.0%** | 0.0% | 73.7% | 1.00 |
| ema_adx28_32_atr2p5 | old | BTCUSDT | 26 | 6 | 20 | 20 | 20 | 0 | 0 | **100.0%** | 0.0% | 76.9% | 1.00 |
| ema_adx28_32_atr2p5 | new | BTCUSDT | 31 | 9 | 22 | 22 | 22 | 0 | 0 | **100.0%** | 0.0% | 71.0% | 1.00 |
| ema_adx28_32_atr2p5 | dev | XAUTUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |
| ema_adx28_32_atr2p5 | val | XAUTUSDT | 6 | 2 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| ema_adx28_32_atr2p5 | full | XAUTUSDT | 16 | 5 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 68.8% | 1.00 |
| ema_adx28_32_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_32_atr2p5 | new | XAUTUSDT | 16 | 5 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 68.8% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_32_atr2p5 | BTCUSDT | ema_trend | 57 | 15 | 0 | 42 | 100.0% | 42 | 52.4% | 14.014 | 23.364 | 9.349 | 1.45 | 1.59 |
| ema_adx28_32_atr2p5 | XAUTUSDT | ema_trend | 16 | 5 | 0 | 11 | 100.0% | 11 | 36.4% | -3.457 | 0.638 | 4.095 | 1.12 | 0.64 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 28479, 'macro_filter': 4839, 'micro_adx_low': 1196, 'trend_ema_filter': 47, 'micro_adx_high': 33, 'risk_gate': 3, 'rr_net_failed': 3}, 'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 455, 'risk_gate': 18, 'rr_net_failed': 18, 'trend_ema_filter': 17, 'micro_adx_high': 12}}

## Variant `ema_adx28_30_atr2p5_age2`

H23 — ADX cap 30 + age2

- strategy: `ema_trend`; strategy_hash: `1ebf842a813c`

- BTCUSDT [full] decisions=34654 enter=18 timeout=0 busy=0 closed=18 win=66.7% netR=13.273 grossR=17.622 feeR=4.348 avgR=0.737 maxDD=-3.64 TP/SL=12/6
- BTCUSDT [dev] decisions=31584 enter=17 timeout=0 busy=0 closed=17 win=70.6% netR=14.379 grossR=18.622 feeR=4.243 avgR=0.846 maxDD=-3.64 TP/SL=12/5
- BTCUSDT [val] decisions=3070 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.105 grossR=-1.000 feeR=0.105 avgR=-1.105 maxDD=-1.11 TP/SL=0/1
- BTCUSDT [old] decisions=17280 enter=8 timeout=0 busy=0 closed=8 win=75.0% netR=8.017 grossR=9.847 feeR=1.830 avgR=1.002 maxDD=-2.25 TP/SL=6/2
- BTCUSDT [new] decisions=17374 enter=10 timeout=0 busy=0 closed=10 win=60.0% netR=5.256 grossR=7.774 feeR=2.518 avgR=0.526 maxDD=-3.64 TP/SL=6/4
- XAUTUSDT [full] decisions=12161 enter=5 timeout=0 busy=0 closed=5 win=60.0% netR=1.818 grossR=3.742 feeR=1.924 avgR=0.364 maxDD=-1.49 TP/SL=3/2
- XAUTUSDT [dev] decisions=9092 enter=3 timeout=0 busy=0 closed=3 win=66.7% netR=1.813 grossR=2.846 feeR=1.034 avgR=0.604 maxDD=-1.38 TP/SL=2/1
- XAUTUSDT [val] decisions=3069 enter=2 timeout=0 busy=0 closed=2 win=50.0% netR=0.006 grossR=0.896 feeR=0.890 avgR=0.003 maxDD=-1.49 TP/SL=1/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=5 timeout=0 busy=0 closed=5 win=60.0% netR=1.818 grossR=3.742 feeR=1.924 avgR=0.364 maxDD=-1.49 TP/SL=3/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_30_atr2p5_age2 | dev | BTCUSDT | 17 | 70.6% | 14.379 | 0.846 | 18.622 | 4.243 | 0.25 | 1.69 | -1.18 | 1.43 | 3.44 | -1.30 | 3 | -3.64 | 12/5 |
| ema_adx28_30_atr2p5_age2 | val | BTCUSDT | 1 | 0.0% | -1.105 | -1.105 | -1.000 | 0.105 | 0.11 | — | -1.11 | — | 0.00 | -1.11 | 1 | -1.11 | 0/1 |
| ema_adx28_30_atr2p5_age2 | full | BTCUSDT | 18 | 66.7% | 13.273 | 0.737 | 17.622 | 4.348 | 0.24 | 1.69 | -1.16 | 1.45 | 2.90 | -1.30 | 3 | -3.64 | 12/6 |
| ema_adx28_30_atr2p5_age2 | old | BTCUSDT | 8 | 75.0% | 8.017 | 1.002 | 9.847 | 1.830 | 0.23 | 1.71 | -1.12 | 1.52 | 4.57 | -1.14 | 2 | -2.25 | 6/2 |
| ema_adx28_30_atr2p5_age2 | new | BTCUSDT | 10 | 60.0% | 5.256 | 0.526 | 7.774 | 2.518 | 0.25 | 1.67 | -1.19 | 1.41 | 2.11 | -1.30 | 3 | -3.64 | 6/4 |
| ema_adx28_30_atr2p5_age2 | dev | XAUTUSDT | 3 | 66.7% | 1.813 | 0.604 | 2.846 | 1.034 | 0.34 | 1.60 | -1.38 | 1.16 | 2.31 | -1.38 | 1 | -1.38 | 2/1 |
| ema_adx28_30_atr2p5_age2 | val | XAUTUSDT | 2 | 50.0% | 0.006 | 0.003 | 0.896 | 0.890 | 0.45 | 1.49 | -1.49 | 1.00 | 1.00 | -1.49 | 1 | -1.49 | 1/1 |
| ema_adx28_30_atr2p5_age2 | full | XAUTUSDT | 5 | 60.0% | 1.818 | 0.364 | 3.742 | 1.924 | 0.38 | 1.56 | -1.43 | 1.09 | 1.63 | -1.49 | 1 | -1.49 | 3/2 |
| ema_adx28_30_atr2p5_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5_age2 | new | XAUTUSDT | 5 | 60.0% | 1.818 | 0.364 | 3.742 | 1.924 | 0.38 | 1.56 | -1.43 | 1.09 | 1.63 | -1.49 | 1 | -1.49 | 3/2 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age2 | dev | BTCUSDT | 17 | 0 | 17 | 17 | 17 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | val | BTCUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | full | BTCUSDT | 18 | 0 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | old | BTCUSDT | 8 | 0 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | new | BTCUSDT | 10 | 0 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | dev | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | full | XAUTUSDT | 5 | 0 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5_age2 | new | XAUTUSDT | 5 | 0 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age2 | BTCUSDT | ema_trend | 18 | 0 | 0 | 18 | 100.0% | 18 | 66.7% | 13.273 | 17.622 | 4.348 | 1.45 | 2.90 |
| ema_adx28_30_atr2p5_age2 | XAUTUSDT | ema_trend | 5 | 0 | 0 | 5 | 100.0% | 5 | 60.0% | 1.818 | 3.742 | 1.924 | 1.09 | 1.63 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 31374, 'macro_filter': 2575, 'micro_adx_low': 646, 'micro_adx_high': 29, 'trend_ema_filter': 11, 'risk_gate': 1, 'rr_net_failed': 1}, 'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 243, 'micro_adx_high': 11, 'trend_ema_filter': 6, 'risk_gate': 6, 'rr_net_failed': 6}}

## Variant `ema_adx28_30_atr2p5_age3`

H24 — ADX cap 30 + age3

- strategy: `ema_trend`; strategy_hash: `439e2739f395`

- BTCUSDT [full] decisions=34654 enter=29 timeout=0 busy=2 closed=27 win=66.7% netR=20.306 grossR=26.452 feeR=6.147 avgR=0.752 maxDD=-2.49 TP/SL=18/9
- BTCUSDT [dev] decisions=31584 enter=26 timeout=0 busy=1 closed=25 win=68.0% netR=19.823 grossR=25.498 feeR=5.674 avgR=0.793 maxDD=-2.49 TP/SL=17/8
- BTCUSDT [val] decisions=3070 enter=3 timeout=0 busy=1 closed=2 win=50.0% netR=0.482 grossR=0.955 feeR=0.473 avgR=0.241 maxDD=-1.11 TP/SL=1/1
- BTCUSDT [old] decisions=17280 enter=14 timeout=0 busy=1 closed=13 win=76.9% netR=13.925 grossR=16.757 feeR=2.832 avgR=1.071 maxDD=-1.14 TP/SL=10/3
- BTCUSDT [new] decisions=17374 enter=15 timeout=0 busy=1 closed=14 win=57.1% netR=6.381 grossR=9.695 feeR=3.315 avgR=0.456 maxDD=-2.49 TP/SL=8/6
- XAUTUSDT [full] decisions=12161 enter=7 timeout=0 busy=0 closed=7 win=42.9% netR=-0.950 grossR=1.742 feeR=2.692 avgR=-0.136 maxDD=-2.85 TP/SL=3/4
- XAUTUSDT [dev] decisions=9092 enter=5 timeout=0 busy=0 closed=5 win=40.0% netR=-0.955 grossR=0.846 feeR=1.802 avgR=-0.191 maxDD=-1.40 TP/SL=2/3
- XAUTUSDT [val] decisions=3069 enter=2 timeout=0 busy=0 closed=2 win=50.0% netR=0.006 grossR=0.896 feeR=0.890 avgR=0.003 maxDD=-1.49 TP/SL=1/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=7 timeout=0 busy=0 closed=7 win=42.9% netR=-0.950 grossR=1.742 feeR=2.692 avgR=-0.136 maxDD=-2.85 TP/SL=3/4

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_30_atr2p5_age3 | dev | BTCUSDT | 25 | 68.0% | 19.823 | 0.793 | 25.498 | 5.674 | 0.23 | 1.70 | -1.14 | 1.49 | 3.17 | -1.30 | 2 | -2.49 | 17/8 |
| ema_adx28_30_atr2p5_age3 | val | BTCUSDT | 2 | 50.0% | 0.482 | 0.241 | 0.955 | 0.473 | 0.24 | 1.59 | -1.11 | 1.44 | 1.44 | -1.11 | 1 | -1.11 | 1/1 |
| ema_adx28_30_atr2p5_age3 | full | BTCUSDT | 27 | 66.7% | 20.306 | 0.752 | 26.452 | 6.147 | 0.23 | 1.70 | -1.14 | 1.49 | 2.98 | -1.30 | 2 | -2.49 | 18/9 |
| ema_adx28_30_atr2p5_age3 | old | BTCUSDT | 13 | 76.9% | 13.925 | 1.071 | 16.757 | 2.832 | 0.22 | 1.72 | -1.11 | 1.56 | 5.19 | -1.14 | 1 | -1.14 | 10/3 |
| ema_adx28_30_atr2p5_age3 | new | BTCUSDT | 14 | 57.1% | 6.381 | 0.456 | 9.695 | 3.315 | 0.24 | 1.66 | -1.16 | 1.44 | 1.92 | -1.30 | 2 | -2.49 | 8/6 |
| ema_adx28_30_atr2p5_age3 | dev | XAUTUSDT | 5 | 40.0% | -0.955 | -0.191 | 0.846 | 1.802 | 0.36 | 1.60 | -1.38 | 1.15 | 0.77 | -1.40 | 1 | -1.40 | 2/3 |
| ema_adx28_30_atr2p5_age3 | val | XAUTUSDT | 2 | 50.0% | 0.006 | 0.003 | 0.896 | 0.890 | 0.45 | 1.49 | -1.49 | 1.00 | 1.00 | -1.49 | 1 | -1.49 | 1/1 |
| ema_adx28_30_atr2p5_age3 | full | XAUTUSDT | 7 | 42.9% | -0.950 | -0.136 | 1.742 | 2.692 | 0.38 | 1.56 | -1.41 | 1.11 | 0.83 | -1.49 | 2 | -2.85 | 3/4 |
| ema_adx28_30_atr2p5_age3 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5_age3 | new | XAUTUSDT | 7 | 42.9% | -0.950 | -0.136 | 1.742 | 2.692 | 0.38 | 1.56 | -1.41 | 1.11 | 0.83 | -1.49 | 2 | -2.85 | 3/4 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age3 | dev | BTCUSDT | 26 | 1 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 96.2% | 1.00 |
| ema_adx28_30_atr2p5_age3 | val | BTCUSDT | 3 | 1 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| ema_adx28_30_atr2p5_age3 | full | BTCUSDT | 29 | 2 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 93.1% | 1.00 |
| ema_adx28_30_atr2p5_age3 | old | BTCUSDT | 14 | 1 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 92.9% | 1.00 |
| ema_adx28_30_atr2p5_age3 | new | BTCUSDT | 15 | 1 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 93.3% | 1.00 |
| ema_adx28_30_atr2p5_age3 | dev | XAUTUSDT | 5 | 0 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age3 | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age3 | full | XAUTUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age3 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5_age3 | new | XAUTUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age3 | BTCUSDT | ema_trend | 29 | 2 | 0 | 27 | 100.0% | 27 | 66.7% | 20.306 | 26.452 | 6.147 | 1.49 | 2.98 |
| ema_adx28_30_atr2p5_age3 | XAUTUSDT | ema_trend | 7 | 0 | 0 | 7 | 100.0% | 7 | 42.9% | -0.950 | 1.742 | 2.692 | 1.11 | 0.83 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 29881, 'macro_filter': 3755, 'micro_adx_low': 915, 'micro_adx_high': 45, 'trend_ema_filter': 28, 'risk_gate': 1, 'rr_net_failed': 1}, 'XAUTUSDT': {'no_cross': 10417, 'macro_filter': 1351, 'micro_adx_low': 352, 'micro_adx_high': 17, 'trend_ema_filter': 10, 'risk_gate': 7, 'rr_net_failed': 7}}

