# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round1.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=17.1s.

## Variant `ema_atr2p0`

H1 — ATR stop 2.0 (cost geometry; reduce fee_R)

- strategy: `ema_trend`; strategy_hash: `d0f9a014f1b4`

- BTCUSDT [full] decisions=8717 enter=286 timeout=0 busy=157 closed=129 win=34.9% netR=-44.314 grossR=3.756 feeR=48.071 avgR=-0.344 maxDD=-54.76 TP/SL=45/84
- BTCUSDT [dev] decisions=5664 enter=166 timeout=0 busy=87 closed=79 win=32.9% netR=-35.949 grossR=-2.458 feeR=33.491 avgR=-0.455 maxDD=-42.01 TP/SL=26/53
- BTCUSDT [val] decisions=3053 enter=120 timeout=0 busy=70 closed=50 win=38.0% netR=-8.366 grossR=6.214 feeR=14.580 avgR=-0.167 maxDD=-20.28 TP/SL=19/31
- XAUTUSDT [full] decisions=8717 enter=127 timeout=0 busy=65 closed=62 win=30.6% netR=-36.227 grossR=-6.990 feeR=29.237 avgR=-0.584 maxDD=-37.73 TP/SL=19/43
- XAUTUSDT [dev] decisions=5664 enter=74 timeout=0 busy=37 closed=37 win=29.7% netR=-23.803 grossR=-5.042 feeR=18.761 avgR=-0.643 maxDD=-25.12 TP/SL=11/26
- XAUTUSDT [val] decisions=3053 enter=53 timeout=0 busy=28 closed=25 win=32.0% netR=-12.424 grossR=-1.949 feeR=10.476 avgR=-0.497 maxDD=-12.61 TP/SL=8/17

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_atr2p0 | dev | BTCUSDT | 79 | 32.9% | -35.949 | -0.455 | -2.458 | 33.491 | 0.42 | 1.54 | -1.44 | 1.08 | 0.53 | -1.71 | 9 | -42.01 | 26/53 |
| ema_atr2p0 | val | BTCUSDT | 50 | 38.0% | -8.366 | -0.167 | 6.214 | 14.580 | 0.29 | 1.70 | -1.31 | 1.30 | 0.79 | -1.60 | 9 | -20.28 | 19/31 |
| ema_atr2p0 | full | BTCUSDT | 129 | 34.9% | -44.314 | -0.344 | 3.756 | 48.071 | 0.37 | 1.61 | -1.39 | 1.16 | 0.62 | -1.71 | 9 | -54.76 | 45/84 |
| ema_atr2p0 | dev | XAUTUSDT | 37 | 29.7% | -23.803 | -0.643 | -5.042 | 18.761 | 0.51 | 1.42 | -1.51 | 0.93 | 0.40 | -1.63 | 8 | -25.12 | 11/26 |
| ema_atr2p0 | val | XAUTUSDT | 25 | 32.0% | -12.424 | -0.497 | -1.949 | 10.476 | 0.42 | 1.44 | -1.41 | 1.02 | 0.48 | -1.63 | 5 | -12.61 | 8/17 |
| ema_atr2p0 | full | XAUTUSDT | 62 | 30.6% | -36.227 | -0.584 | -6.990 | 29.237 | 0.47 | 1.42 | -1.47 | 0.97 | 0.43 | -1.63 | 9 | -37.73 | 19/43 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| ema_atr2p0 | BTCUSDT | ema_trend | 129 | 34.9% | -44.314 | 3.756 | 48.071 | -0.344 |
| ema_atr2p0 | XAUTUSDT | ema_trend | 62 | 30.6% | -36.227 | -6.990 | 29.237 | -0.584 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'risk_gate': 55, 'rr_net_failed': 55, 'trend_ema_filter': 12}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'risk_gate': 258, 'rr_net_failed': 258, 'trend_ema_filter': 13}}

## Variant `ema_21x55`

H2 — slower 21x55 cross, trend EMA 200 (20/80 proxy; fewer, bigger trends)

- strategy: `ema_trend`; strategy_hash: `4e5b38948899`

- BTCUSDT [full] decisions=8717 enter=80 timeout=0 busy=32 closed=48 win=16.7% netR=-45.009 grossR=-24.528 feeR=20.481 avgR=-0.938 maxDD=-45.01 TP/SL=8/40
- BTCUSDT [dev] decisions=5664 enter=47 timeout=0 busy=17 closed=30 win=13.3% netR=-32.126 grossR=-18.345 feeR=13.781 avgR=-1.071 maxDD=-32.13 TP/SL=4/26
- BTCUSDT [val] decisions=3053 enter=33 timeout=0 busy=15 closed=18 win=22.2% netR=-12.883 grossR=-6.183 feeR=6.700 avgR=-0.716 maxDD=-12.88 TP/SL=4/14
- XAUTUSDT [full] decisions=8717 enter=14 timeout=0 busy=5 closed=9 win=33.3% netR=-4.788 grossR=-0.412 feeR=4.376 avgR=-0.532 maxDD=-6.16 TP/SL=3/6
- XAUTUSDT [dev] decisions=5664 enter=5 timeout=0 busy=2 closed=3 win=33.3% netR=-1.754 grossR=-0.119 feeR=1.635 avgR=-0.585 maxDD=-1.75 TP/SL=1/2
- XAUTUSDT [val] decisions=3053 enter=9 timeout=0 busy=3 closed=6 win=33.3% netR=-3.034 grossR=-0.293 feeR=2.741 avgR=-0.506 maxDD=-4.41 TP/SL=2/4

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_21x55 | dev | BTCUSDT | 30 | 13.3% | -32.126 | -1.071 | -18.345 | 13.781 | 0.46 | 1.33 | -1.44 | 0.93 | 0.14 | -1.68 | 16 | -32.13 | 4/26 |
| ema_21x55 | val | BTCUSDT | 18 | 22.2% | -12.883 | -0.716 | -6.183 | 6.700 | 0.37 | 1.63 | -1.39 | 1.18 | 0.34 | -1.63 | 5 | -12.88 | 4/14 |
| ema_21x55 | full | BTCUSDT | 48 | 16.7% | -45.009 | -0.938 | -24.528 | 20.481 | 0.43 | 1.48 | -1.42 | 1.04 | 0.21 | -1.68 | 16 | -45.01 | 8/40 |
| ema_21x55 | dev | XAUTUSDT | 3 | 33.3% | -1.754 | -0.585 | -0.119 | 1.635 | 0.55 | 1.35 | -1.55 | 0.87 | 0.44 | -1.63 | 1 | -1.75 | 1/2 |
| ema_21x55 | val | XAUTUSDT | 6 | 33.3% | -3.034 | -0.506 | -0.293 | 2.741 | 0.46 | 1.30 | -1.41 | 0.92 | 0.46 | -1.55 | 2 | -4.41 | 2/4 |
| ema_21x55 | full | XAUTUSDT | 9 | 33.3% | -4.788 | -0.532 | -0.412 | 4.376 | 0.49 | 1.32 | -1.46 | 0.90 | 0.45 | -1.63 | 3 | -6.16 | 3/6 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| ema_21x55 | BTCUSDT | ema_trend | 48 | 16.7% | -45.009 | -24.528 | 20.481 | -0.938 |
| ema_21x55 | XAUTUSDT | ema_trend | 9 | 33.3% | -4.788 | -0.412 | 4.376 | -0.532 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 8112, 'macro_filter': 485, 'risk_gate': 34, 'rr_net_failed': 34, 'trend_ema_filter': 6}, 'XAUTUSDT': {'no_cross': 8084, 'macro_filter': 524, 'risk_gate': 93, 'rr_net_failed': 93, 'trend_ema_filter': 2}}

## Variant `ema_no_macro`

H3 — drop macro alignment filter (micro cross + EMA55 only; more signals)

- strategy: `ema_trend`; strategy_hash: `6078793d5be6`

- BTCUSDT [full] decisions=8717 enter=818 timeout=0 busy=445 closed=373 win=33.0% netR=-167.655 grossR=-11.359 feeR=156.296 avgR=-0.449 maxDD=-176.28 TP/SL=123/250
- BTCUSDT [dev] decisions=5664 enter=491 timeout=0 busy=267 closed=224 win=34.4% netR=-101.470 grossR=2.231 feeR=103.701 avgR=-0.453 maxDD=-106.25 TP/SL=77/147
- BTCUSDT [val] decisions=3053 enter=327 timeout=0 busy=177 closed=150 win=30.7% netR=-67.924 grossR=-14.590 feeR=53.334 avgR=-0.453 maxDD=-76.54 TP/SL=46/104
- XAUTUSDT [full] decisions=8717 enter=300 timeout=0 busy=134 closed=166 win=34.3% netR=-90.196 grossR=-2.481 feeR=87.715 avgR=-0.543 maxDD=-92.74 TP/SL=57/109
- XAUTUSDT [dev] decisions=5664 enter=167 timeout=0 busy=74 closed=93 win=34.4% netR=-52.717 grossR=-1.225 feeR=51.492 avgR=-0.567 maxDD=-54.00 TP/SL=32/61
- XAUTUSDT [val] decisions=3053 enter=133 timeout=0 busy=60 closed=73 win=34.2% netR=-37.479 grossR=-1.256 feeR=36.223 avgR=-0.513 maxDD=-38.74 TP/SL=25/48

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_no_macro | dev | BTCUSDT | 224 | 34.4% | -101.470 | -0.453 | 2.231 | 103.701 | 0.46 | 1.49 | -1.47 | 1.01 | 0.53 | -1.69 | 13 | -106.25 | 77/147 |
| ema_no_macro | val | BTCUSDT | 150 | 30.7% | -67.924 | -0.453 | -14.590 | 53.334 | 0.36 | 1.59 | -1.36 | 1.17 | 0.52 | -1.70 | 14 | -76.54 | 46/104 |
| ema_no_macro | full | BTCUSDT | 373 | 33.0% | -167.655 | -0.449 | -11.359 | 156.296 | 0.42 | 1.53 | -1.42 | 1.07 | 0.53 | -1.70 | 14 | -176.28 | 123/250 |
| ema_no_macro | dev | XAUTUSDT | 93 | 34.4% | -52.717 | -0.567 | -1.225 | 51.492 | 0.55 | 1.31 | -1.55 | 0.84 | 0.44 | -1.66 | 6 | -54.00 | 32/61 |
| ema_no_macro | val | XAUTUSDT | 73 | 34.2% | -37.479 | -0.513 | -1.256 | 36.223 | 0.50 | 1.40 | -1.51 | 0.93 | 0.48 | -1.64 | 10 | -38.74 | 25/48 |
| ema_no_macro | full | XAUTUSDT | 166 | 34.3% | -90.196 | -0.543 | -2.481 | 87.715 | 0.53 | 1.35 | -1.53 | 0.88 | 0.46 | -1.66 | 10 | -92.74 | 57/109 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| ema_no_macro | BTCUSDT | ema_trend | 373 | 33.0% | -167.655 | -11.359 | 156.296 | -0.449 |
| ema_no_macro | XAUTUSDT | ema_trend | 166 | 34.3% | -90.196 | -2.481 | 87.715 | -0.543 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'trend_ema_filter': 398, 'risk_gate': 381, 'rr_net_failed': 381}, 'XAUTUSDT': {'no_cross': 7091, 'risk_gate': 944, 'rr_net_failed': 944, 'trend_ema_filter': 382}}

## Variant `ema_adx22`

H4 — micro ADX >= 22 filter (trend strength)

- strategy: `ema_trend`; strategy_hash: `9a3f1bae319f`

- BTCUSDT [full] decisions=8717 enter=54 timeout=0 busy=22 closed=32 win=34.4% netR=-12.435 grossR=0.391 feeR=12.826 avgR=-0.389 maxDD=-15.67 TP/SL=11/21
- BTCUSDT [dev] decisions=5664 enter=31 timeout=0 busy=13 closed=18 win=33.3% netR=-8.643 grossR=-0.354 feeR=8.289 avgR=-0.480 maxDD=-14.67 TP/SL=6/12
- BTCUSDT [val] decisions=3053 enter=23 timeout=0 busy=9 closed=14 win=35.7% netR=-3.791 grossR=0.745 feeR=4.537 avgR=-0.271 maxDD=-4.18 TP/SL=5/9
- XAUTUSDT [full] decisions=8717 enter=26 timeout=0 busy=8 closed=18 win=38.9% netR=-7.660 grossR=2.231 feeR=9.891 avgR=-0.426 maxDD=-11.34 TP/SL=7/11
- XAUTUSDT [dev] decisions=5664 enter=15 timeout=0 busy=4 closed=11 win=45.5% netR=-2.812 grossR=3.521 feeR=6.333 avgR=-0.256 maxDD=-5.12 TP/SL=5/6
- XAUTUSDT [val] decisions=3053 enter=11 timeout=0 busy=4 closed=7 win=28.6% netR=-4.848 grossR=-1.290 feeR=3.558 avgR=-0.693 maxDD=-6.22 TP/SL=2/5

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22 | dev | BTCUSDT | 18 | 33.3% | -8.643 | -0.480 | -0.354 | 8.289 | 0.46 | 1.50 | -1.47 | 1.02 | 0.51 | -1.65 | 7 | -14.67 | 6/12 |
| ema_adx22 | val | BTCUSDT | 14 | 35.7% | -3.791 | -0.271 | 0.745 | 4.537 | 0.32 | 1.59 | -1.30 | 1.22 | 0.68 | -1.63 | 3 | -4.18 | 5/9 |
| ema_adx22 | full | BTCUSDT | 32 | 34.4% | -12.435 | -0.389 | 0.391 | 12.826 | 0.40 | 1.54 | -1.40 | 1.10 | 0.58 | -1.65 | 7 | -15.67 | 11/21 |
| ema_adx22 | dev | XAUTUSDT | 11 | 45.5% | -2.812 | -0.256 | 3.521 | 6.333 | 0.58 | 1.33 | -1.58 | 0.84 | 0.70 | -1.63 | 3 | -5.12 | 5/6 |
| ema_adx22 | val | XAUTUSDT | 7 | 28.6% | -4.848 | -0.693 | -1.290 | 3.558 | 0.51 | 1.30 | -1.49 | 0.87 | 0.35 | -1.62 | 4 | -6.22 | 2/5 |
| ema_adx22 | full | XAUTUSDT | 18 | 38.9% | -7.660 | -0.426 | 2.231 | 9.891 | 0.55 | 1.32 | -1.54 | 0.86 | 0.55 | -1.63 | 4 | -11.34 | 7/11 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| ema_adx22 | BTCUSDT | ema_trend | 32 | 34.4% | -12.435 | 0.391 | 12.826 | -0.389 |
| ema_adx22 | XAUTUSDT | ema_trend | 18 | 38.9% | -7.660 | 2.231 | 9.891 | -0.426 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 272, 'risk_gate': 15, 'rr_net_failed': 15, 'trend_ema_filter': 12}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 282, 'risk_gate': 77, 'rr_net_failed': 77, 'trend_ema_filter': 13}}

## Variant `ema_target3r`

H5 — target 3R (let winners run; fewer TP, higher avg win)

- strategy: `ema_trend`; strategy_hash: `7228e4c3344d`

- BTCUSDT [full] decisions=8717 enter=317 timeout=0 busy=169 closed=148 win=27.7% netR=-69.076 grossR=11.443 feeR=80.519 avgR=-0.467 maxDD=-87.34 TP/SL=41/107
- BTCUSDT [dev] decisions=5664 enter=189 timeout=0 busy=94 closed=95 win=24.2% netR=-64.198 grossR=-5.866 feeR=58.332 avgR=-0.676 maxDD=-75.95 TP/SL=23/72
- BTCUSDT [val] decisions=3053 enter=128 timeout=0 busy=75 closed=53 win=34.0% netR=-4.877 grossR=17.309 feeR=22.187 avgR=-0.092 maxDD=-23.27 TP/SL=18/35
- XAUTUSDT [full] decisions=8717 enter=194 timeout=0 busy=98 closed=96 win=24.0% netR=-83.494 grossR=-9.753 feeR=73.741 avgR=-0.870 maxDD=-88.47 TP/SL=23/73
- XAUTUSDT [dev] decisions=5664 enter=128 timeout=0 busy=63 closed=65 win=20.0% netR=-70.063 grossR=-16.263 feeR=53.800 avgR=-1.078 maxDD=-72.73 TP/SL=13/52
- XAUTUSDT [val] decisions=3053 enter=66 timeout=0 busy=35 closed=31 win=32.3% netR=-13.431 grossR=6.510 feeR=19.942 avgR=-0.433 maxDD=-16.18 TP/SL=10/21

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_target3r | dev | BTCUSDT | 95 | 24.2% | -64.198 | -0.676 | -5.866 | 58.332 | 0.61 | 2.29 | -1.62 | 1.41 | 0.45 | -2.46 | 16 | -75.95 | 23/72 |
| ema_target3r | val | BTCUSDT | 53 | 34.0% | -4.877 | -0.092 | 17.309 | 22.187 | 0.42 | 2.49 | -1.42 | 1.75 | 0.90 | -2.23 | 11 | -23.27 | 18/35 |
| ema_target3r | full | BTCUSDT | 148 | 27.7% | -69.076 | -0.467 | 11.443 | 80.519 | 0.54 | 2.38 | -1.56 | 1.53 | 0.59 | -2.46 | 16 | -87.34 | 41/107 |
| ema_target3r | dev | XAUTUSDT | 65 | 20.0% | -70.063 | -1.078 | -16.263 | 53.800 | 0.83 | 1.99 | -1.85 | 1.08 | 0.27 | -2.33 | 10 | -72.73 | 13/52 |
| ema_target3r | val | XAUTUSDT | 31 | 32.3% | -13.431 | -0.433 | 6.510 | 19.942 | 0.64 | 2.14 | -1.66 | 1.29 | 0.61 | -2.18 | 5 | -16.18 | 10/21 |
| ema_target3r | full | XAUTUSDT | 96 | 24.0% | -83.494 | -0.870 | -9.753 | 73.741 | 0.77 | 2.06 | -1.79 | 1.15 | 0.36 | -2.33 | 10 | -88.47 | 23/73 |

### Branch（full）

| variant | symbol | branch | closed | win | net R | gross R | fee R | avg R |
|---|---|---|---:|---:|---:|---:|---:|---:|
| ema_target3r | BTCUSDT | ema_trend | 148 | 27.7% | -69.076 | 11.443 | 80.519 | -0.467 |
| ema_target3r | XAUTUSDT | ema_trend | 96 | 24.0% | -83.494 | -9.753 | 73.741 | -0.870 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'risk_gate': 24, 'rr_net_failed': 24, 'trend_ema_filter': 12}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'risk_gate': 191, 'rr_net_failed': 191, 'trend_ema_filter': 13}}

