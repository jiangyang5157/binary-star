# Step4 research run（0 LLM）

> variants=`research/step4/configs/vp_regime_round2.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 17373, 'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=20.5s.

## Variant `vp_trend_wide1p5_adx22`

H6 — range off; trend stop 1.5 ATR + macro ADX>=22

- strategy: `vp_regime`; strategy_hash: `e00f601435fa`

- BTCUSDT [full] decisions=17373 enter=114 timeout=28 busy=27 closed=58 win=39.7% netR=-18.330 grossR=6.844 feeR=25.174 avgR=-0.316 maxDD=-21.70 TP/SL=23/35
- BTCUSDT [dev] decisions=14304 enter=94 timeout=24 busy=22 closed=48 win=39.6% netR=-15.901 grossR=6.115 feeR=22.015 avgR=-0.331 maxDD=-21.70 TP/SL=19/29
- BTCUSDT [val] decisions=3069 enter=20 timeout=4 busy=5 closed=10 win=40.0% netR=-2.429 grossR=0.729 feeR=3.159 avgR=-0.243 maxDD=-7.61 TP/SL=4/6
- XAUTUSDT [full] decisions=12161 enter=156 timeout=30 busy=50 closed=76 win=28.9% netR=-42.244 grossR=6.497 feeR=48.741 avgR=-0.556 maxDD=-42.24 TP/SL=22/54
- XAUTUSDT [dev] decisions=9092 enter=101 timeout=16 busy=33 closed=52 win=32.7% netR=-24.130 grossR=11.171 feeR=35.302 avgR=-0.464 maxDD=-24.13 TP/SL=17/35
- XAUTUSDT [val] decisions=3069 enter=55 timeout=14 busy=17 closed=24 win=20.8% netR=-18.114 grossR=-4.674 feeR=13.440 avgR=-0.755 maxDD=-19.78 TP/SL=5/19

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_adx22 | dev | BTCUSDT | 48 | 39.6% | -15.901 | -0.331 | 6.115 | 22.015 | 0.46 | 1.45 | -1.50 | 0.97 | 0.63 | -2.29 | 7 | -21.70 | 19/29 |
| vp_trend_wide1p5_adx22 | val | BTCUSDT | 10 | 40.0% | -2.429 | -0.243 | 0.729 | 3.159 | 0.32 | 1.30 | -1.27 | 1.02 | 0.68 | -1.40 | 6 | -7.61 | 4/6 |
| vp_trend_wide1p5_adx22 | full | BTCUSDT | 58 | 39.7% | -18.330 | -0.316 | 6.844 | 25.174 | 0.43 | 1.42 | -1.46 | 0.98 | 0.64 | -2.29 | 7 | -21.70 | 23/35 |
| vp_trend_wide1p5_adx22 | dev | XAUTUSDT | 52 | 32.7% | -24.130 | -0.464 | 11.171 | 35.302 | 0.68 | 2.11 | -1.72 | 1.23 | 0.60 | -2.51 | 4 | -24.13 | 17/35 |
| vp_trend_wide1p5_adx22 | val | XAUTUSDT | 24 | 20.8% | -18.114 | -0.755 | -4.674 | 13.440 | 0.56 | 2.21 | -1.53 | 1.44 | 0.38 | -1.86 | 8 | -19.78 | 5/19 |
| vp_trend_wide1p5_adx22 | full | XAUTUSDT | 76 | 28.9% | -42.244 | -0.556 | 6.497 | 48.741 | 0.64 | 2.13 | -1.65 | 1.29 | 0.53 | -2.51 | 8 | -42.24 | 22/54 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22 | dev | BTCUSDT | 94 | 22 | 72 | 48 | 48 | 0 | 24 | **66.7%** | 33.3% | 51.1% | 2.92 |
| vp_trend_wide1p5_adx22 | val | BTCUSDT | 20 | 5 | 15 | 11 | 10 | 1 | 4 | **73.3%** | 26.7% | 55.0% | 2.20 |
| vp_trend_wide1p5_adx22 | full | BTCUSDT | 114 | 27 | 87 | 59 | 58 | 1 | 28 | **67.8%** | 32.2% | 51.8% | 2.79 |
| vp_trend_wide1p5_adx22 | dev | XAUTUSDT | 101 | 33 | 68 | 52 | 52 | 0 | 16 | **76.5%** | 23.5% | 51.5% | 2.52 |
| vp_trend_wide1p5_adx22 | val | XAUTUSDT | 55 | 17 | 38 | 24 | 24 | 0 | 14 | **63.2%** | 36.8% | 43.6% | 2.54 |
| vp_trend_wide1p5_adx22 | full | XAUTUSDT | 156 | 50 | 106 | 76 | 76 | 0 | 30 | **71.7%** | 28.3% | 48.7% | 2.53 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22 | BTCUSDT | trend | 114 | 27 | 28 | 59 | 67.8% | 58 | 39.7% | -18.330 | 6.844 | 25.174 | 0.98 | 0.64 |
| vp_trend_wide1p5_adx22 | XAUTUSDT | trend | 156 | 50 | 30 | 76 | 71.7% | 76 | 28.9% | -42.244 | 6.497 | 48.741 | 1.29 | 0.53 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 5412, 'rr_net_failed': 4927, 'rr_failed': 3844, 'no_trigger': 3200, 'branch_disabled': 2628, 'regime_ambiguous': 2593, 'entry_distance_failed': 1863, 'macro_adx_low': 1792, 'no_regime': 1634}, 'XAUTUSDT': {'risk_gate': 3548, 'rr_net_failed': 3201, 'no_trigger': 2221, 'rr_failed': 2118, 'branch_disabled': 1948, 'regime_ambiguous': 1660, 'entry_distance_failed': 1532, 'macro_adx_low': 1381, 'no_regime': 1240, 'no_target': 7}}

## Variant `vp_trend_wide1p5_no_bos`

H7 — range off; trend stop 1.5 ATR + no BOS trigger (CHoCH/pattern only)

- strategy: `vp_regime`; strategy_hash: `f3f58d2916fe`

- BTCUSDT [full] decisions=17373 enter=116 timeout=29 busy=20 closed=66 win=37.9% netR=-26.100 grossR=3.987 feeR=30.087 avgR=-0.395 maxDD=-28.63 TP/SL=25/41
- BTCUSDT [dev] decisions=14304 enter=98 timeout=26 busy=17 closed=55 win=38.2% netR=-22.291 grossR=4.561 feeR=26.852 avgR=-0.405 maxDD=-25.47 TP/SL=21/34
- BTCUSDT [val] decisions=3069 enter=18 timeout=3 busy=3 closed=11 win=36.4% netR=-3.809 grossR=-0.574 feeR=3.235 avgR=-0.346 maxDD=-8.91 TP/SL=4/7
- XAUTUSDT [full] decisions=12161 enter=144 timeout=33 busy=37 closed=74 win=27.0% netR=-49.590 grossR=1.687 feeR=51.276 avgR=-0.670 maxDD=-53.11 TP/SL=20/54
- XAUTUSDT [dev] decisions=9092 enter=96 timeout=17 busy=26 closed=53 win=30.2% netR=-30.374 grossR=6.593 feeR=36.967 avgR=-0.573 maxDD=-33.89 TP/SL=16/37
- XAUTUSDT [val] decisions=3069 enter=48 timeout=16 busy=11 closed=21 win=19.0% netR=-19.215 grossR=-4.906 feeR=14.309 avgR=-0.915 maxDD=-19.22 TP/SL=4/17

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_no_bos | dev | BTCUSDT | 55 | 38.2% | -22.291 | -0.405 | 4.561 | 26.852 | 0.49 | 1.45 | -1.55 | 0.93 | 0.58 | -2.57 | 7 | -25.47 | 21/34 |
| vp_trend_wide1p5_no_bos | val | BTCUSDT | 11 | 36.4% | -3.809 | -0.346 | -0.574 | 3.235 | 0.29 | 1.28 | -1.27 | 1.00 | 0.57 | -1.40 | 7 | -8.91 | 4/7 |
| vp_trend_wide1p5_no_bos | full | BTCUSDT | 66 | 37.9% | -26.100 | -0.395 | 3.987 | 30.087 | 0.46 | 1.42 | -1.50 | 0.94 | 0.58 | -2.57 | 7 | -28.63 | 25/41 |
| vp_trend_wide1p5_no_bos | dev | XAUTUSDT | 53 | 30.2% | -30.374 | -0.573 | 6.593 | 36.967 | 0.70 | 2.08 | -1.72 | 1.21 | 0.52 | -2.47 | 7 | -33.89 | 16/37 |
| vp_trend_wide1p5_no_bos | val | XAUTUSDT | 21 | 19.0% | -19.215 | -0.915 | -4.906 | 14.309 | 0.68 | 2.23 | -1.65 | 1.35 | 0.32 | -3.15 | 8 | -19.22 | 4/17 |
| vp_trend_wide1p5_no_bos | full | XAUTUSDT | 74 | 27.0% | -49.590 | -0.670 | 1.687 | 51.276 | 0.69 | 2.11 | -1.70 | 1.24 | 0.46 | -3.15 | 8 | -53.11 | 20/54 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_no_bos | dev | BTCUSDT | 98 | 17 | 81 | 55 | 55 | 0 | 26 | **67.9%** | 32.1% | 56.1% | 2.96 |
| vp_trend_wide1p5_no_bos | val | BTCUSDT | 18 | 3 | 15 | 12 | 11 | 1 | 3 | **80.0%** | 20.0% | 66.7% | 2.73 |
| vp_trend_wide1p5_no_bos | full | BTCUSDT | 116 | 20 | 96 | 67 | 66 | 1 | 29 | **69.8%** | 30.2% | 57.8% | 2.92 |
| vp_trend_wide1p5_no_bos | dev | XAUTUSDT | 96 | 26 | 70 | 53 | 53 | 0 | 17 | **75.7%** | 24.3% | 55.2% | 2.53 |
| vp_trend_wide1p5_no_bos | val | XAUTUSDT | 48 | 11 | 37 | 21 | 21 | 0 | 16 | **56.8%** | 43.2% | 43.8% | 2.19 |
| vp_trend_wide1p5_no_bos | full | XAUTUSDT | 144 | 37 | 107 | 74 | 74 | 0 | 33 | **69.2%** | 30.8% | 51.4% | 2.43 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_no_bos | BTCUSDT | trend | 116 | 20 | 29 | 67 | 69.8% | 66 | 37.9% | -26.100 | 3.987 | 30.087 | 0.94 | 0.58 |
| vp_trend_wide1p5_no_bos | XAUTUSDT | trend | 144 | 37 | 33 | 74 | 69.2% | 74 | 27.0% | -49.590 | 1.687 | 51.276 | 1.24 | 0.46 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 5747, 'rr_net_failed': 5240, 'no_trigger': 4225, 'rr_failed': 4093, 'branch_disabled': 2628, 'regime_ambiguous': 2593, 'entry_distance_failed': 1982, 'no_regime': 1634, 'macro_adx_low': 430}, 'XAUTUSDT': {'risk_gate': 3741, 'rr_net_failed': 3404, 'no_trigger': 2966, 'rr_failed': 2239, 'branch_disabled': 1948, 'regime_ambiguous': 1660, 'entry_distance_failed': 1603, 'no_regime': 1240, 'macro_adx_low': 454, 'no_target': 8}}

## Variant `vp_trend_wide1p5_adx22_no_bos`

H8 — range off; trend stop 1.5 ATR + ADX>=22 + no BOS

- strategy: `vp_regime`; strategy_hash: `e06db84bb05d`

- BTCUSDT [full] decisions=17373 enter=93 timeout=22 busy=18 closed=52 win=36.5% netR=-20.550 grossR=1.428 feeR=21.978 avgR=-0.395 maxDD=-21.88 TP/SL=19/33
- BTCUSDT [dev] decisions=14304 enter=78 timeout=20 busy=15 closed=43 win=37.2% netR=-16.840 grossR=2.497 feeR=19.337 avgR=-0.392 maxDD=-21.27 TP/SL=16/27
- BTCUSDT [val] decisions=3069 enter=15 timeout=2 busy=3 closed=9 win=33.3% netR=-3.710 grossR=-1.069 feeR=2.641 avgR=-0.412 maxDD=-7.61 TP/SL=3/6
- XAUTUSDT [full] decisions=12161 enter=115 timeout=26 busy=30 closed=59 win=30.5% netR=-32.108 grossR=7.324 feeR=39.431 avgR=-0.544 maxDD=-32.11 TP/SL=18/41
- XAUTUSDT [dev] decisions=9092 enter=78 timeout=13 busy=22 closed=43 win=32.6% netR=-22.567 grossR=7.230 feeR=29.796 avgR=-0.525 maxDD=-22.57 TP/SL=14/29
- XAUTUSDT [val] decisions=3069 enter=37 timeout=13 busy=8 closed=16 win=25.0% netR=-9.541 grossR=0.094 feeR=9.635 avgR=-0.596 maxDD=-12.36 TP/SL=4/12

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_adx22_no_bos | dev | BTCUSDT | 43 | 37.2% | -16.840 | -0.392 | 2.497 | 19.337 | 0.45 | 1.45 | -1.49 | 0.98 | 0.58 | -2.29 | 7 | -21.27 | 16/27 |
| vp_trend_wide1p5_adx22_no_bos | val | BTCUSDT | 9 | 33.3% | -3.710 | -0.412 | -1.069 | 2.641 | 0.29 | 1.30 | -1.27 | 1.03 | 0.51 | -1.40 | 6 | -7.61 | 3/6 |
| vp_trend_wide1p5_adx22_no_bos | full | BTCUSDT | 52 | 36.5% | -20.550 | -0.395 | 1.428 | 21.978 | 0.42 | 1.43 | -1.45 | 0.99 | 0.57 | -2.29 | 7 | -21.88 | 19/33 |
| vp_trend_wide1p5_adx22_no_bos | dev | XAUTUSDT | 43 | 32.6% | -22.567 | -0.525 | 7.230 | 29.796 | 0.69 | 1.96 | -1.72 | 1.14 | 0.55 | -2.47 | 5 | -22.57 | 14/29 |
| vp_trend_wide1p5_adx22_no_bos | val | XAUTUSDT | 16 | 25.0% | -9.541 | -0.596 | 0.094 | 9.635 | 0.60 | 2.23 | -1.54 | 1.45 | 0.48 | -1.86 | 8 | -12.36 | 4/12 |
| vp_trend_wide1p5_adx22_no_bos | full | XAUTUSDT | 59 | 30.5% | -32.108 | -0.544 | 7.324 | 39.431 | 0.67 | 2.02 | -1.67 | 1.21 | 0.53 | -2.47 | 8 | -32.11 | 18/41 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22_no_bos | dev | BTCUSDT | 78 | 15 | 63 | 43 | 43 | 0 | 20 | **68.3%** | 31.7% | 55.1% | 3.05 |
| vp_trend_wide1p5_adx22_no_bos | val | BTCUSDT | 15 | 3 | 12 | 10 | 9 | 1 | 2 | **83.3%** | 16.7% | 66.7% | 2.22 |
| vp_trend_wide1p5_adx22_no_bos | full | BTCUSDT | 93 | 18 | 75 | 53 | 52 | 1 | 22 | **70.7%** | 29.3% | 57.0% | 2.90 |
| vp_trend_wide1p5_adx22_no_bos | dev | XAUTUSDT | 78 | 22 | 56 | 43 | 43 | 0 | 13 | **76.8%** | 23.2% | 55.1% | 2.60 |
| vp_trend_wide1p5_adx22_no_bos | val | XAUTUSDT | 37 | 8 | 29 | 16 | 16 | 0 | 13 | **55.2%** | 44.8% | 43.2% | 2.38 |
| vp_trend_wide1p5_adx22_no_bos | full | XAUTUSDT | 115 | 30 | 85 | 59 | 59 | 0 | 26 | **69.4%** | 30.6% | 51.3% | 2.54 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22_no_bos | BTCUSDT | trend | 93 | 18 | 22 | 53 | 70.7% | 52 | 36.5% | -20.550 | 1.428 | 21.978 | 0.99 | 0.57 |
| vp_trend_wide1p5_adx22_no_bos | XAUTUSDT | trend | 115 | 30 | 26 | 59 | 69.4% | 59 | 30.5% | -32.108 | 7.324 | 39.431 | 1.21 | 0.53 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 4964, 'rr_net_failed': 4525, 'no_trigger': 3669, 'rr_failed': 3535, 'branch_disabled': 2628, 'regime_ambiguous': 2593, 'macro_adx_low': 1792, 'entry_distance_failed': 1702, 'no_regime': 1634}, 'XAUTUSDT': {'risk_gate': 3239, 'rr_net_failed': 2950, 'no_trigger': 2571, 'rr_failed': 1949, 'branch_disabled': 1948, 'regime_ambiguous': 1660, 'entry_distance_failed': 1392, 'macro_adx_low': 1381, 'no_regime': 1240, 'no_target': 7}}

## Variant `vp_trend_wide2p0`

H9 — range off; trend stop 2.0 ATR (further reduce fee_R; cost geometry)

- strategy: `vp_regime`; strategy_hash: `27f8eb899ea7`

- BTCUSDT [full] decisions=17373 enter=40 timeout=9 busy=8 closed=23 win=30.4% netR=-14.189 grossR=-3.352 feeR=10.837 avgR=-0.617 maxDD=-14.23 TP/SL=7/16
- BTCUSDT [dev] decisions=14304 enter=37 timeout=8 busy=8 closed=21 win=33.3% netR=-11.702 grossR=-1.352 feeR=10.350 avgR=-0.557 maxDD=-13.34 TP/SL=7/14
- BTCUSDT [val] decisions=3069 enter=3 timeout=1 busy=0 closed=2 win=0.0% netR=-2.487 grossR=-2.000 feeR=0.487 avgR=-1.244 maxDD=-2.49 TP/SL=0/2
- XAUTUSDT [full] decisions=12161 enter=148 timeout=25 busy=54 closed=69 win=29.0% netR=-36.019 grossR=1.307 feeR=37.326 avgR=-0.522 maxDD=-36.47 TP/SL=20/49
- XAUTUSDT [dev] decisions=9092 enter=90 timeout=14 busy=32 closed=44 win=34.1% netR=-16.642 grossR=8.517 feeR=25.159 avgR=-0.378 maxDD=-17.09 TP/SL=15/29
- XAUTUSDT [val] decisions=3069 enter=58 timeout=11 busy=22 closed=25 win=20.0% netR=-19.377 grossR=-7.210 feeR=12.167 avgR=-0.775 maxDD=-23.28 TP/SL=5/20

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide2p0 | dev | BTCUSDT | 21 | 33.3% | -11.702 | -0.557 | -1.352 | 10.350 | 0.49 | 1.39 | -1.53 | 0.91 | 0.45 | -2.21 | 7 | -13.34 | 7/14 |
| vp_trend_wide2p0 | val | BTCUSDT | 2 | 0.0% | -2.487 | -1.244 | -2.000 | 0.487 | 0.24 | — | -1.24 | — | 0.00 | -1.31 | 2 | -2.49 | 0/2 |
| vp_trend_wide2p0 | full | BTCUSDT | 23 | 30.4% | -14.189 | -0.617 | -3.352 | 10.837 | 0.47 | 1.39 | -1.50 | 0.93 | 0.41 | -2.21 | 7 | -14.23 | 7/16 |
| vp_trend_wide2p0 | dev | XAUTUSDT | 44 | 34.1% | -16.642 | -0.378 | 8.517 | 25.159 | 0.57 | 1.99 | -1.60 | 1.24 | 0.64 | -2.85 | 5 | -17.09 | 15/29 |
| vp_trend_wide2p0 | val | XAUTUSDT | 25 | 20.0% | -19.377 | -0.775 | -7.210 | 12.167 | 0.49 | 2.05 | -1.48 | 1.38 | 0.35 | -2.73 | 6 | -23.28 | 5/20 |
| vp_trend_wide2p0 | full | XAUTUSDT | 69 | 29.0% | -36.019 | -0.522 | 1.307 | 37.326 | 0.54 | 2.01 | -1.55 | 1.29 | 0.53 | -2.85 | 6 | -36.47 | 20/49 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide2p0 | dev | BTCUSDT | 37 | 8 | 29 | 21 | 21 | 0 | 8 | **72.4%** | 27.6% | 56.8% | 2.00 |
| vp_trend_wide2p0 | val | BTCUSDT | 3 | 0 | 3 | 2 | 2 | 0 | 1 | **66.7%** | 33.3% | 66.7% | 1.50 |
| vp_trend_wide2p0 | full | BTCUSDT | 40 | 8 | 32 | 23 | 23 | 0 | 9 | **71.9%** | 28.1% | 57.5% | 1.96 |
| vp_trend_wide2p0 | dev | XAUTUSDT | 90 | 32 | 58 | 44 | 44 | 0 | 14 | **75.9%** | 24.1% | 48.9% | 2.45 |
| vp_trend_wide2p0 | val | XAUTUSDT | 58 | 22 | 36 | 25 | 25 | 0 | 11 | **69.4%** | 30.6% | 43.1% | 2.36 |
| vp_trend_wide2p0 | full | XAUTUSDT | 148 | 54 | 94 | 69 | 69 | 0 | 25 | **73.4%** | 26.6% | 46.6% | 2.42 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide2p0 | BTCUSDT | trend | 40 | 8 | 9 | 23 | 71.9% | 23 | 30.4% | -14.189 | -3.352 | 10.837 | 0.93 | 0.41 |
| vp_trend_wide2p0 | XAUTUSDT | trend | 148 | 54 | 25 | 69 | 73.4% | 69 | 29.0% | -36.019 | 1.307 | 37.326 | 1.29 | 0.53 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 6394, 'rr_net_failed': 6082, 'rr_failed': 5614, 'no_trigger': 3654, 'branch_disabled': 2628, 'regime_ambiguous': 2593, 'entry_distance_failed': 2169, 'no_regime': 1634, 'macro_adx_low': 430}, 'XAUTUSDT': {'risk_gate': 4146, 'rr_net_failed': 3843, 'rr_failed': 3169, 'no_trigger': 2557, 'branch_disabled': 1948, 'entry_distance_failed': 1771, 'regime_ambiguous': 1660, 'no_regime': 1240, 'macro_adx_low': 454, 'no_target': 8}}

