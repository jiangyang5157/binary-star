# Step4 research run（0 LLM）

> variants=`research/step4/configs/vp_regime_round2.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT']; observations={'BTCUSDT': 34654}; read_mode=none; fixed SL/TP; elapsed=24.1s.

## Variant `vp_trend_wide1p5_adx22`

H6 — range off; trend stop 1.5 ATR + macro ADX>=22

- strategy: `vp_regime`; strategy_hash: `e00f601435fa`

- BTCUSDT [full] decisions=34654 enter=181 timeout=43 busy=43 closed=94 win=33.0% netR=-47.502 grossR=-6.592 feeR=40.909 avgR=-0.505 maxDD=-50.88 TP/SL=31/63
- BTCUSDT [dev] decisions=31584 enter=161 timeout=39 busy=38 closed=84 win=32.1% netR=-45.073 grossR=-7.322 feeR=37.751 avgR=-0.537 maxDD=-50.88 TP/SL=27/57
- BTCUSDT [val] decisions=3070 enter=20 timeout=4 busy=5 closed=10 win=40.0% netR=-2.429 grossR=0.729 feeR=3.159 avgR=-0.243 maxDD=-7.61 TP/SL=4/6
- BTCUSDT [old] decisions=17280 enter=67 timeout=15 busy=16 closed=36 win=22.2% netR=-29.172 grossR=-13.436 feeR=15.735 avgR=-0.810 maxDD=-29.17 TP/SL=8/28
- BTCUSDT [new] decisions=17374 enter=114 timeout=28 busy=27 closed=58 win=39.7% netR=-18.330 grossR=6.844 feeR=25.174 avgR=-0.316 maxDD=-21.70 TP/SL=23/35

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_adx22 | dev | BTCUSDT | 84 | 32.1% | -45.073 | -0.537 | -7.322 | 37.751 | 0.45 | 1.43 | -1.47 | 0.98 | 0.46 | -2.29 | 7 | -50.88 | 27/57 |
| vp_trend_wide1p5_adx22 | val | BTCUSDT | 10 | 40.0% | -2.429 | -0.243 | 0.729 | 3.159 | 0.32 | 1.30 | -1.27 | 1.02 | 0.68 | -1.40 | 6 | -7.61 | 4/6 |
| vp_trend_wide1p5_adx22 | full | BTCUSDT | 94 | 33.0% | -47.502 | -0.505 | -6.592 | 40.909 | 0.44 | 1.42 | -1.45 | 0.98 | 0.48 | -2.29 | 7 | -50.88 | 31/63 |
| vp_trend_wide1p5_adx22 | old | BTCUSDT | 36 | 22.2% | -29.172 | -0.810 | -13.436 | 15.735 | 0.44 | 1.40 | -1.44 | 0.97 | 0.28 | -1.83 | 7 | -29.17 | 8/28 |
| vp_trend_wide1p5_adx22 | new | BTCUSDT | 58 | 39.7% | -18.330 | -0.316 | 6.844 | 25.174 | 0.43 | 1.42 | -1.46 | 0.98 | 0.64 | -2.29 | 7 | -21.70 | 23/35 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22 | dev | BTCUSDT | 161 | 38 | 123 | 84 | 84 | 0 | 39 | **68.3%** | 31.7% | 52.2% | 2.87 |
| vp_trend_wide1p5_adx22 | val | BTCUSDT | 20 | 5 | 15 | 11 | 10 | 1 | 4 | **73.3%** | 26.7% | 55.0% | 2.20 |
| vp_trend_wide1p5_adx22 | full | BTCUSDT | 181 | 43 | 138 | 95 | 94 | 1 | 43 | **68.8%** | 31.2% | 52.5% | 2.80 |
| vp_trend_wide1p5_adx22 | old | BTCUSDT | 67 | 16 | 51 | 36 | 36 | 0 | 15 | **70.6%** | 29.4% | 53.7% | 2.81 |
| vp_trend_wide1p5_adx22 | new | BTCUSDT | 114 | 27 | 87 | 59 | 58 | 1 | 28 | **67.8%** | 32.2% | 51.8% | 2.79 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22 | BTCUSDT | trend | 181 | 43 | 43 | 95 | 68.8% | 94 | 33.0% | -47.502 | -6.592 | 40.909 | 0.98 | 0.48 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 10626, 'rr_net_failed': 9695, 'rr_failed': 7575, 'no_trigger': 6317, 'branch_disabled': 5312, 'regime_ambiguous': 5086, 'entry_distance_failed': 3650, 'no_regime': 3582, 'macro_adx_low': 3550}}

## Variant `vp_trend_wide1p5_no_bos`

H7 — range off; trend stop 1.5 ATR + no BOS trigger (CHoCH/pattern only)

- strategy: `vp_regime`; strategy_hash: `f3f58d2916fe`

- BTCUSDT [full] decisions=34654 enter=184 timeout=44 busy=35 closed=104 win=35.6% netR=-47.754 grossR=-0.553 feeR=47.201 avgR=-0.459 maxDD=-52.92 TP/SL=37/67
- BTCUSDT [dev] decisions=31584 enter=166 timeout=41 busy=32 closed=93 win=35.5% netR=-43.945 grossR=0.020 feeR=43.966 avgR=-0.473 maxDD=-49.76 TP/SL=33/60
- BTCUSDT [val] decisions=3070 enter=18 timeout=3 busy=3 closed=11 win=36.4% netR=-3.809 grossR=-0.574 feeR=3.235 avgR=-0.346 maxDD=-8.91 TP/SL=4/7
- BTCUSDT [old] decisions=17280 enter=68 timeout=15 busy=15 closed=38 win=31.6% netR=-21.654 grossR=-4.541 feeR=17.113 avgR=-0.570 maxDD=-25.60 TP/SL=12/26
- BTCUSDT [new] decisions=17374 enter=116 timeout=29 busy=20 closed=66 win=37.9% netR=-26.100 grossR=3.987 feeR=30.087 avgR=-0.395 maxDD=-28.63 TP/SL=25/41

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_no_bos | dev | BTCUSDT | 93 | 35.5% | -43.945 | -0.473 | 0.020 | 43.966 | 0.47 | 1.42 | -1.51 | 0.94 | 0.52 | -2.57 | 7 | -49.76 | 33/60 |
| vp_trend_wide1p5_no_bos | val | BTCUSDT | 11 | 36.4% | -3.809 | -0.346 | -0.574 | 3.235 | 0.29 | 1.28 | -1.27 | 1.00 | 0.57 | -1.40 | 7 | -8.91 | 4/7 |
| vp_trend_wide1p5_no_bos | full | BTCUSDT | 104 | 35.6% | -47.754 | -0.459 | -0.553 | 47.201 | 0.45 | 1.40 | -1.49 | 0.94 | 0.52 | -2.57 | 7 | -52.92 | 37/67 |
| vp_trend_wide1p5_no_bos | old | BTCUSDT | 38 | 31.6% | -21.654 | -0.570 | -4.541 | 17.113 | 0.45 | 1.37 | -1.46 | 0.93 | 0.43 | -2.37 | 5 | -25.60 | 12/26 |
| vp_trend_wide1p5_no_bos | new | BTCUSDT | 66 | 37.9% | -26.100 | -0.395 | 3.987 | 30.087 | 0.46 | 1.42 | -1.50 | 0.94 | 0.58 | -2.57 | 7 | -28.63 | 25/41 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_no_bos | dev | BTCUSDT | 166 | 32 | 134 | 93 | 93 | 0 | 41 | **69.4%** | 30.6% | 56.0% | 2.85 |
| vp_trend_wide1p5_no_bos | val | BTCUSDT | 18 | 3 | 15 | 12 | 11 | 1 | 3 | **80.0%** | 20.0% | 66.7% | 2.73 |
| vp_trend_wide1p5_no_bos | full | BTCUSDT | 184 | 35 | 149 | 105 | 104 | 1 | 44 | **70.5%** | 29.5% | 57.1% | 2.84 |
| vp_trend_wide1p5_no_bos | old | BTCUSDT | 68 | 15 | 53 | 38 | 38 | 0 | 15 | **71.7%** | 28.3% | 55.9% | 2.68 |
| vp_trend_wide1p5_no_bos | new | BTCUSDT | 116 | 20 | 96 | 67 | 66 | 1 | 29 | **69.8%** | 30.2% | 57.8% | 2.92 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_no_bos | BTCUSDT | trend | 184 | 35 | 44 | 105 | 70.5% | 104 | 35.6% | -47.754 | -0.553 | 47.201 | 0.94 | 0.52 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 11374, 'rr_net_failed': 10409, 'no_trigger': 8358, 'rr_failed': 8092, 'branch_disabled': 5312, 'regime_ambiguous': 5086, 'entry_distance_failed': 3895, 'no_regime': 3582, 'macro_adx_low': 758}}

## Variant `vp_trend_wide1p5_adx22_no_bos`

H8 — range off; trend stop 1.5 ATR + ADX>=22 + no BOS

- strategy: `vp_regime`; strategy_hash: `e06db84bb05d`

- BTCUSDT [full] decisions=34654 enter=153 timeout=36 busy=33 closed=83 win=33.7% netR=-39.196 grossR=-4.324 feeR=34.872 avgR=-0.472 maxDD=-41.84 TP/SL=28/55
- BTCUSDT [dev] decisions=31584 enter=138 timeout=34 busy=30 closed=74 win=33.8% netR=-35.486 grossR=-3.254 feeR=32.231 avgR=-0.480 maxDD=-41.23 TP/SL=25/49
- BTCUSDT [val] decisions=3070 enter=15 timeout=2 busy=3 closed=9 win=33.3% netR=-3.710 grossR=-1.069 feeR=2.641 avgR=-0.412 maxDD=-7.61 TP/SL=3/6
- BTCUSDT [old] decisions=17280 enter=60 timeout=14 busy=15 closed=31 win=29.0% netR=-18.646 grossR=-5.752 feeR=12.894 avgR=-0.601 maxDD=-19.96 TP/SL=9/22
- BTCUSDT [new] decisions=17374 enter=93 timeout=22 busy=18 closed=52 win=36.5% netR=-20.550 grossR=1.428 feeR=21.978 avgR=-0.395 maxDD=-21.88 TP/SL=19/33

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_adx22_no_bos | dev | BTCUSDT | 74 | 33.8% | -35.486 | -0.480 | -3.254 | 32.231 | 0.44 | 1.43 | -1.45 | 0.98 | 0.50 | -2.29 | 7 | -41.23 | 25/49 |
| vp_trend_wide1p5_adx22_no_bos | val | BTCUSDT | 9 | 33.3% | -3.710 | -0.412 | -1.069 | 2.641 | 0.29 | 1.30 | -1.27 | 1.03 | 0.51 | -1.40 | 6 | -7.61 | 3/6 |
| vp_trend_wide1p5_adx22_no_bos | full | BTCUSDT | 83 | 33.7% | -39.196 | -0.472 | -4.324 | 34.872 | 0.42 | 1.42 | -1.43 | 0.99 | 0.50 | -2.29 | 7 | -41.84 | 28/55 |
| vp_trend_wide1p5_adx22_no_bos | old | BTCUSDT | 31 | 29.0% | -18.646 | -0.601 | -5.752 | 12.894 | 0.42 | 1.39 | -1.42 | 0.98 | 0.40 | -1.74 | 5 | -19.96 | 9/22 |
| vp_trend_wide1p5_adx22_no_bos | new | BTCUSDT | 52 | 36.5% | -20.550 | -0.395 | 1.428 | 21.978 | 0.42 | 1.43 | -1.45 | 0.99 | 0.57 | -2.29 | 7 | -21.88 | 19/33 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22_no_bos | dev | BTCUSDT | 138 | 30 | 108 | 74 | 74 | 0 | 34 | **68.5%** | 31.5% | 53.6% | 2.93 |
| vp_trend_wide1p5_adx22_no_bos | val | BTCUSDT | 15 | 3 | 12 | 10 | 9 | 1 | 2 | **83.3%** | 16.7% | 66.7% | 2.22 |
| vp_trend_wide1p5_adx22_no_bos | full | BTCUSDT | 153 | 33 | 120 | 84 | 83 | 1 | 36 | **70.0%** | 30.0% | 54.9% | 2.86 |
| vp_trend_wide1p5_adx22_no_bos | old | BTCUSDT | 60 | 15 | 45 | 31 | 31 | 0 | 14 | **68.9%** | 31.1% | 51.7% | 2.77 |
| vp_trend_wide1p5_adx22_no_bos | new | BTCUSDT | 93 | 18 | 75 | 53 | 52 | 1 | 22 | **70.7%** | 29.3% | 57.0% | 2.90 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22_no_bos | BTCUSDT | trend | 153 | 33 | 36 | 84 | 70.0% | 83 | 33.7% | -39.196 | -4.324 | 34.872 | 0.99 | 0.50 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 9773, 'rr_net_failed': 8938, 'no_trigger': 7198, 'rr_failed': 6976, 'branch_disabled': 5312, 'regime_ambiguous': 5086, 'no_regime': 3582, 'macro_adx_low': 3550, 'entry_distance_failed': 3333}}

## Variant `vp_trend_wide2p0`

H9 — range off; trend stop 2.0 ATR (further reduce fee_R; cost geometry)

- strategy: `vp_regime`; strategy_hash: `27f8eb899ea7`

- BTCUSDT [full] decisions=34654 enter=50 timeout=12 busy=9 closed=29 win=27.6% netR=-20.009 grossR=-6.556 feeR=13.454 avgR=-0.690 maxDD=-20.21 TP/SL=8/21
- BTCUSDT [dev] decisions=31584 enter=47 timeout=11 busy=9 closed=27 win=29.6% netR=-17.522 grossR=-4.556 feeR=12.966 avgR=-0.649 maxDD=-19.31 TP/SL=8/19
- BTCUSDT [val] decisions=3070 enter=3 timeout=1 busy=0 closed=2 win=0.0% netR=-2.487 grossR=-2.000 feeR=0.487 avgR=-1.244 maxDD=-2.49 TP/SL=0/2
- BTCUSDT [old] decisions=17280 enter=10 timeout=3 busy=1 closed=6 win=16.7% netR=-5.820 grossR=-3.204 feeR=2.616 avgR=-0.970 maxDD=-6.02 TP/SL=1/5
- BTCUSDT [new] decisions=17374 enter=40 timeout=9 busy=8 closed=23 win=30.4% netR=-14.189 grossR=-3.352 feeR=10.837 avgR=-0.617 maxDD=-14.23 TP/SL=7/16

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide2p0 | dev | BTCUSDT | 27 | 29.6% | -17.522 | -0.649 | -4.556 | 12.966 | 0.48 | 1.40 | -1.51 | 0.92 | 0.39 | -2.21 | 7 | -19.31 | 8/19 |
| vp_trend_wide2p0 | val | BTCUSDT | 2 | 0.0% | -2.487 | -1.244 | -2.000 | 0.487 | 0.24 | — | -1.24 | — | 0.00 | -1.31 | 2 | -2.49 | 0/2 |
| vp_trend_wide2p0 | full | BTCUSDT | 29 | 27.6% | -20.009 | -0.690 | -6.556 | 13.454 | 0.46 | 1.40 | -1.48 | 0.94 | 0.36 | -2.21 | 7 | -20.21 | 8/21 |
| vp_trend_wide2p0 | old | BTCUSDT | 6 | 16.7% | -5.820 | -0.970 | -3.204 | 2.616 | 0.44 | 1.43 | -1.45 | 0.99 | 0.20 | -1.86 | 4 | -6.02 | 1/5 |
| vp_trend_wide2p0 | new | BTCUSDT | 23 | 30.4% | -14.189 | -0.617 | -3.352 | 10.837 | 0.47 | 1.39 | -1.50 | 0.93 | 0.41 | -2.21 | 7 | -14.23 | 7/16 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide2p0 | dev | BTCUSDT | 47 | 9 | 38 | 27 | 27 | 0 | 11 | **71.1%** | 28.9% | 57.4% | 2.11 |
| vp_trend_wide2p0 | val | BTCUSDT | 3 | 0 | 3 | 2 | 2 | 0 | 1 | **66.7%** | 33.3% | 66.7% | 1.50 |
| vp_trend_wide2p0 | full | BTCUSDT | 50 | 9 | 41 | 29 | 29 | 0 | 12 | **70.7%** | 29.3% | 58.0% | 2.07 |
| vp_trend_wide2p0 | old | BTCUSDT | 10 | 1 | 9 | 6 | 6 | 0 | 3 | **66.7%** | 33.3% | 60.0% | 2.50 |
| vp_trend_wide2p0 | new | BTCUSDT | 40 | 8 | 32 | 23 | 23 | 0 | 9 | **71.9%** | 28.1% | 57.5% | 1.96 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide2p0 | BTCUSDT | trend | 50 | 9 | 12 | 29 | 70.7% | 29 | 27.6% | -20.009 | -6.556 | 13.454 | 0.94 | 0.36 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 12595, 'rr_net_failed': 12004, 'rr_failed': 11075, 'no_trigger': 7271, 'branch_disabled': 5312, 'regime_ambiguous': 5086, 'entry_distance_failed': 4275, 'no_regime': 3582, 'macro_adx_low': 758}}

