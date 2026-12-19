# Step4 research run（0 LLM）

> variants=`research/step4/configs/vp_regime_round2.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=16.5s.

## Variant `vp_trend_wide1p5_adx22`

H6 — range off; trend stop 1.5 ATR + macro ADX>=22

- strategy: `vp_regime`; strategy_hash: `e00f601435fa`

- BTCUSDT [full] decisions=8717 enter=50 timeout=13 busy=12 closed=25 win=44.0% netR=-5.255 grossR=6.197 feeR=11.452 avgR=-0.210 maxDD=-8.63 TP/SL=11/14
- BTCUSDT [dev] decisions=5664 enter=31 timeout=9 busy=7 closed=15 win=46.7% netR=-2.826 grossR=5.467 feeR=8.294 avgR=-0.188 maxDD=-8.63 TP/SL=7/8
- BTCUSDT [val] decisions=3053 enter=19 timeout=4 busy=5 closed=10 win=40.0% netR=-2.429 grossR=0.729 feeR=3.159 avgR=-0.243 maxDD=-7.61 TP/SL=4/6
- XAUTUSDT [full] decisions=8717 enter=111 timeout=22 busy=35 closed=54 win=25.9% netR=-34.758 grossR=-1.402 feeR=33.357 avgR=-0.644 maxDD=-38.97 TP/SL=14/40
- XAUTUSDT [dev] decisions=5664 enter=56 timeout=8 busy=18 closed=30 win=30.0% netR=-16.645 grossR=3.272 feeR=19.917 avgR=-0.555 maxDD=-20.86 TP/SL=9/21
- XAUTUSDT [val] decisions=3053 enter=55 timeout=14 busy=17 closed=24 win=20.8% netR=-18.114 grossR=-4.674 feeR=13.440 avgR=-0.755 maxDD=-19.78 TP/SL=5/19

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_adx22 | dev | BTCUSDT | 15 | 46.7% | -2.826 | -0.188 | 5.467 | 8.294 | 0.55 | 1.41 | -1.59 | 0.89 | 0.78 | -2.29 | 3 | -8.63 | 7/8 |
| vp_trend_wide1p5_adx22 | val | BTCUSDT | 10 | 40.0% | -2.429 | -0.243 | 0.729 | 3.159 | 0.32 | 1.30 | -1.27 | 1.02 | 0.68 | -1.40 | 6 | -7.61 | 4/6 |
| vp_trend_wide1p5_adx22 | full | BTCUSDT | 25 | 44.0% | -5.255 | -0.210 | 6.197 | 11.452 | 0.46 | 1.37 | -1.45 | 0.94 | 0.74 | -2.29 | 6 | -8.63 | 11/14 |
| vp_trend_wide1p5_adx22 | dev | XAUTUSDT | 30 | 30.0% | -16.645 | -0.555 | 3.272 | 19.917 | 0.66 | 2.13 | -1.71 | 1.25 | 0.54 | -2.12 | 4 | -20.86 | 9/21 |
| vp_trend_wide1p5_adx22 | val | XAUTUSDT | 24 | 20.8% | -18.114 | -0.755 | -4.674 | 13.440 | 0.56 | 2.21 | -1.53 | 1.44 | 0.38 | -1.86 | 8 | -19.78 | 5/19 |
| vp_trend_wide1p5_adx22 | full | XAUTUSDT | 54 | 25.9% | -34.758 | -0.644 | -1.402 | 33.357 | 0.62 | 2.16 | -1.63 | 1.33 | 0.47 | -2.12 | 8 | -38.97 | 14/40 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22 | dev | BTCUSDT | 31 | 7 | 24 | 15 | 15 | 0 | 9 | **62.5%** | 37.5% | 48.4% | 3.33 |
| vp_trend_wide1p5_adx22 | val | BTCUSDT | 19 | 5 | 14 | 10 | 10 | 0 | 4 | **71.4%** | 28.6% | 52.6% | 2.20 |
| vp_trend_wide1p5_adx22 | full | BTCUSDT | 50 | 12 | 38 | 25 | 25 | 0 | 13 | **65.8%** | 34.2% | 50.0% | 2.88 |
| vp_trend_wide1p5_adx22 | dev | XAUTUSDT | 56 | 18 | 38 | 30 | 30 | 0 | 8 | **78.9%** | 21.1% | 53.6% | 2.37 |
| vp_trend_wide1p5_adx22 | val | XAUTUSDT | 55 | 17 | 38 | 24 | 24 | 0 | 14 | **63.2%** | 36.8% | 43.6% | 2.54 |
| vp_trend_wide1p5_adx22 | full | XAUTUSDT | 111 | 35 | 76 | 54 | 54 | 0 | 22 | **71.1%** | 28.9% | 48.6% | 2.44 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22 | BTCUSDT | trend | 50 | 12 | 13 | 25 | 65.8% | 25 | 44.0% | -5.255 | 6.197 | 11.452 | 0.94 | 0.74 |
| vp_trend_wide1p5_adx22 | XAUTUSDT | trend | 111 | 35 | 22 | 54 | 71.1% | 54 | 25.9% | -34.758 | -1.402 | 33.357 | 1.33 | 0.47 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2649, 'rr_net_failed': 2418, 'rr_failed': 1870, 'no_trigger': 1536, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'macro_adx_low': 1002, 'entry_distance_failed': 908, 'no_regime': 900}, 'XAUTUSDT': {'risk_gate': 2526, 'rr_net_failed': 2294, 'no_trigger': 1618, 'rr_failed': 1503, 'branch_disabled': 1390, 'regime_ambiguous': 1186, 'entry_distance_failed': 1095, 'no_regime': 944, 'macro_adx_low': 935, 'no_target': 7}}

## Variant `vp_trend_wide1p5_no_bos`

H7 — range off; trend stop 1.5 ATR + no BOS trigger (CHoCH/pattern only)

- strategy: `vp_regime`; strategy_hash: `f3f58d2916fe`

- BTCUSDT [full] decisions=8717 enter=55 timeout=15 busy=9 closed=31 win=38.7% netR=-12.027 grossR=3.302 feeR=15.329 avgR=-0.388 maxDD=-14.55 TP/SL=12/19
- BTCUSDT [dev] decisions=5664 enter=38 timeout=12 busy=6 closed=20 win=40.0% netR=-8.218 grossR=3.875 feeR=12.094 avgR=-0.411 maxDD=-11.40 TP/SL=8/12
- BTCUSDT [val] decisions=3053 enter=17 timeout=3 busy=3 closed=11 win=36.4% netR=-3.809 grossR=-0.574 feeR=3.235 avgR=-0.346 maxDD=-8.91 TP/SL=4/7
- XAUTUSDT [full] decisions=8717 enter=110 timeout=26 busy=28 closed=56 win=21.4% netR=-51.398 grossR=-12.657 feeR=38.740 avgR=-0.918 maxDD=-51.40 TP/SL=12/44
- XAUTUSDT [dev] decisions=5664 enter=62 timeout=10 busy=17 closed=35 win=22.9% netR=-32.183 grossR=-7.751 feeR=24.431 avgR=-0.920 maxDD=-32.18 TP/SL=8/27
- XAUTUSDT [val] decisions=3053 enter=48 timeout=16 busy=11 closed=21 win=19.0% netR=-19.215 grossR=-4.906 feeR=14.309 avgR=-0.915 maxDD=-19.22 TP/SL=4/17

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_no_bos | dev | BTCUSDT | 20 | 40.0% | -8.218 | -0.411 | 3.875 | 12.094 | 0.60 | 1.50 | -1.68 | 0.89 | 0.59 | -2.57 | 4 | -11.40 | 8/12 |
| vp_trend_wide1p5_no_bos | val | BTCUSDT | 11 | 36.4% | -3.809 | -0.346 | -0.574 | 3.235 | 0.29 | 1.28 | -1.27 | 1.00 | 0.57 | -1.40 | 7 | -8.91 | 4/7 |
| vp_trend_wide1p5_no_bos | full | BTCUSDT | 31 | 38.7% | -12.027 | -0.388 | 3.302 | 15.329 | 0.49 | 1.42 | -1.53 | 0.93 | 0.59 | -2.57 | 7 | -14.55 | 12/19 |
| vp_trend_wide1p5_no_bos | dev | XAUTUSDT | 35 | 22.9% | -32.183 | -0.920 | -7.751 | 24.431 | 0.70 | 1.83 | -1.73 | 1.06 | 0.31 | -2.12 | 6 | -32.18 | 8/27 |
| vp_trend_wide1p5_no_bos | val | XAUTUSDT | 21 | 19.0% | -19.215 | -0.915 | -4.906 | 14.309 | 0.68 | 2.23 | -1.65 | 1.35 | 0.32 | -3.15 | 8 | -19.22 | 4/17 |
| vp_trend_wide1p5_no_bos | full | XAUTUSDT | 56 | 21.4% | -51.398 | -0.918 | -12.657 | 38.740 | 0.69 | 1.96 | -1.70 | 1.15 | 0.31 | -3.15 | 8 | -51.40 | 12/44 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_no_bos | dev | BTCUSDT | 38 | 6 | 32 | 20 | 20 | 0 | 12 | **62.5%** | 37.5% | 52.6% | 3.35 |
| vp_trend_wide1p5_no_bos | val | BTCUSDT | 17 | 3 | 14 | 11 | 11 | 0 | 3 | **78.6%** | 21.4% | 64.7% | 2.73 |
| vp_trend_wide1p5_no_bos | full | BTCUSDT | 55 | 9 | 46 | 31 | 31 | 0 | 15 | **67.4%** | 32.6% | 56.4% | 3.13 |
| vp_trend_wide1p5_no_bos | dev | XAUTUSDT | 62 | 17 | 45 | 35 | 35 | 0 | 10 | **77.8%** | 22.2% | 56.5% | 2.49 |
| vp_trend_wide1p5_no_bos | val | XAUTUSDT | 48 | 11 | 37 | 21 | 21 | 0 | 16 | **56.8%** | 43.2% | 43.8% | 2.19 |
| vp_trend_wide1p5_no_bos | full | XAUTUSDT | 110 | 28 | 82 | 56 | 56 | 0 | 26 | **68.3%** | 31.7% | 50.9% | 2.38 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_no_bos | BTCUSDT | trend | 55 | 9 | 15 | 31 | 67.4% | 31 | 38.7% | -12.027 | 3.302 | 15.329 | 0.93 | 0.59 |
| vp_trend_wide1p5_no_bos | XAUTUSDT | trend | 110 | 28 | 26 | 56 | 68.3% | 56 | 21.4% | -51.398 | -12.657 | 38.740 | 1.15 | 0.31 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2843, 'rr_net_failed': 2601, 'no_trigger': 2069, 'rr_failed': 2013, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'entry_distance_failed': 979, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2659, 'rr_net_failed': 2431, 'no_trigger': 2144, 'rr_failed': 1587, 'branch_disabled': 1390, 'regime_ambiguous': 1186, 'entry_distance_failed': 1146, 'no_regime': 944, 'macro_adx_low': 276, 'no_target': 8}}

## Variant `vp_trend_wide1p5_adx22_no_bos`

H8 — range off; trend stop 1.5 ATR + ADX>=22 + no BOS

- strategy: `vp_regime`; strategy_hash: `e06db84bb05d`

- BTCUSDT [full] decisions=8717 enter=38 timeout=9 busy=7 closed=22 win=40.9% netR=-5.982 grossR=3.617 feeR=9.599 avgR=-0.272 maxDD=-7.61 TP/SL=9/13
- BTCUSDT [dev] decisions=5664 enter=24 timeout=7 busy=4 closed=13 win=46.2% netR=-2.272 grossR=4.686 feeR=6.958 avgR=-0.175 maxDD=-6.70 TP/SL=6/7
- BTCUSDT [val] decisions=3053 enter=14 timeout=2 busy=3 closed=9 win=33.3% netR=-3.710 grossR=-1.069 feeR=2.641 avgR=-0.412 maxDD=-7.61 TP/SL=3/6
- XAUTUSDT [full] decisions=8717 enter=83 timeout=20 busy=21 closed=42 win=26.2% netR=-29.715 grossR=-1.860 feeR=27.855 avgR=-0.708 maxDD=-29.72 TP/SL=11/31
- XAUTUSDT [dev] decisions=5664 enter=46 timeout=7 busy=13 closed=26 win=26.9% netR=-20.175 grossR=-1.954 feeR=18.220 avgR=-0.776 maxDD=-20.17 TP/SL=7/19
- XAUTUSDT [val] decisions=3053 enter=37 timeout=13 busy=8 closed=16 win=25.0% netR=-9.541 grossR=0.094 feeR=9.635 avgR=-0.596 maxDD=-12.36 TP/SL=4/12

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide1p5_adx22_no_bos | dev | BTCUSDT | 13 | 46.2% | -2.272 | -0.175 | 4.686 | 6.958 | 0.54 | 1.45 | -1.56 | 0.92 | 0.79 | -2.29 | 4 | -6.70 | 6/7 |
| vp_trend_wide1p5_adx22_no_bos | val | BTCUSDT | 9 | 33.3% | -3.710 | -0.412 | -1.069 | 2.641 | 0.29 | 1.30 | -1.27 | 1.03 | 0.51 | -1.40 | 6 | -7.61 | 3/6 |
| vp_trend_wide1p5_adx22_no_bos | full | BTCUSDT | 22 | 40.9% | -5.982 | -0.272 | 3.617 | 9.599 | 0.44 | 1.40 | -1.43 | 0.98 | 0.68 | -2.29 | 6 | -7.61 | 9/13 |
| vp_trend_wide1p5_adx22_no_bos | dev | XAUTUSDT | 26 | 26.9% | -20.175 | -0.776 | -1.954 | 18.220 | 0.70 | 1.86 | -1.75 | 1.07 | 0.39 | -2.12 | 4 | -20.17 | 7/19 |
| vp_trend_wide1p5_adx22_no_bos | val | XAUTUSDT | 16 | 25.0% | -9.541 | -0.596 | 0.094 | 9.635 | 0.60 | 2.23 | -1.54 | 1.45 | 0.48 | -1.86 | 8 | -12.36 | 4/12 |
| vp_trend_wide1p5_adx22_no_bos | full | XAUTUSDT | 42 | 26.2% | -29.715 | -0.708 | -1.860 | 27.855 | 0.66 | 2.00 | -1.67 | 1.20 | 0.42 | -2.12 | 8 | -29.72 | 11/31 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22_no_bos | dev | BTCUSDT | 24 | 4 | 20 | 13 | 13 | 0 | 7 | **65.0%** | 35.0% | 54.2% | 3.69 |
| vp_trend_wide1p5_adx22_no_bos | val | BTCUSDT | 14 | 3 | 11 | 9 | 9 | 0 | 2 | **81.8%** | 18.2% | 64.3% | 2.22 |
| vp_trend_wide1p5_adx22_no_bos | full | BTCUSDT | 38 | 7 | 31 | 22 | 22 | 0 | 9 | **71.0%** | 29.0% | 57.9% | 3.09 |
| vp_trend_wide1p5_adx22_no_bos | dev | XAUTUSDT | 46 | 13 | 33 | 26 | 26 | 0 | 7 | **78.8%** | 21.2% | 56.5% | 2.54 |
| vp_trend_wide1p5_adx22_no_bos | val | XAUTUSDT | 37 | 8 | 29 | 16 | 16 | 0 | 13 | **55.2%** | 44.8% | 43.2% | 2.38 |
| vp_trend_wide1p5_adx22_no_bos | full | XAUTUSDT | 83 | 21 | 62 | 42 | 42 | 0 | 20 | **67.7%** | 32.3% | 50.6% | 2.48 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide1p5_adx22_no_bos | BTCUSDT | trend | 38 | 7 | 9 | 22 | 71.0% | 22 | 40.9% | -5.982 | 3.617 | 9.599 | 0.98 | 0.68 |
| vp_trend_wide1p5_adx22_no_bos | XAUTUSDT | trend | 83 | 21 | 20 | 42 | 67.7% | 42 | 26.2% | -29.715 | -1.860 | 27.855 | 1.20 | 0.42 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2431, 'rr_net_failed': 2221, 'no_trigger': 1766, 'rr_failed': 1718, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'macro_adx_low': 1002, 'no_regime': 900, 'entry_distance_failed': 826}, 'XAUTUSDT': {'risk_gate': 2308, 'rr_net_failed': 2114, 'no_trigger': 1864, 'branch_disabled': 1390, 'rr_failed': 1382, 'regime_ambiguous': 1186, 'entry_distance_failed': 997, 'no_regime': 944, 'macro_adx_low': 935, 'no_target': 7}}

## Variant `vp_trend_wide2p0`

H9 — range off; trend stop 2.0 ATR (further reduce fee_R; cost geometry)

- strategy: `vp_regime`; strategy_hash: `27f8eb899ea7`

- BTCUSDT [full] decisions=8717 enter=26 timeout=6 busy=7 closed=13 win=23.1% netR=-11.522 grossR=-4.220 feeR=7.301 avgR=-0.886 maxDD=-13.04 TP/SL=3/10
- BTCUSDT [dev] decisions=5664 enter=23 timeout=5 busy=7 closed=11 win=27.3% netR=-9.034 grossR=-2.220 feeR=6.814 avgR=-0.821 maxDD=-12.14 TP/SL=3/8
- BTCUSDT [val] decisions=3053 enter=3 timeout=1 busy=0 closed=2 win=0.0% netR=-2.487 grossR=-2.000 feeR=0.487 avgR=-1.244 maxDD=-2.49 TP/SL=0/2
- XAUTUSDT [full] decisions=8717 enter=112 timeout=19 busy=39 closed=54 win=25.9% netR=-34.859 grossR=-5.973 feeR=28.887 avgR=-0.646 maxDD=-36.47 TP/SL=14/40
- XAUTUSDT [dev] decisions=5664 enter=54 timeout=8 busy=17 closed=29 win=31.0% netR=-15.482 grossR=1.238 feeR=16.720 avgR=-0.534 maxDD=-17.09 TP/SL=9/20
- XAUTUSDT [val] decisions=3053 enter=58 timeout=11 busy=22 closed=25 win=20.0% netR=-19.377 grossR=-7.210 feeR=12.167 avgR=-0.775 maxDD=-23.28 TP/SL=5/20

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide2p0 | dev | BTCUSDT | 11 | 27.3% | -9.034 | -0.821 | -2.220 | 6.814 | 0.62 | 1.48 | -1.68 | 0.88 | 0.33 | -2.21 | 7 | -12.14 | 3/8 |
| vp_trend_wide2p0 | val | BTCUSDT | 2 | 0.0% | -2.487 | -1.244 | -2.000 | 0.487 | 0.24 | — | -1.24 | — | 0.00 | -1.31 | 2 | -2.49 | 0/2 |
| vp_trend_wide2p0 | full | BTCUSDT | 13 | 23.1% | -11.522 | -0.886 | -4.220 | 7.301 | 0.56 | 1.48 | -1.60 | 0.93 | 0.28 | -2.21 | 7 | -13.04 | 3/10 |
| vp_trend_wide2p0 | dev | XAUTUSDT | 29 | 31.0% | -15.482 | -0.534 | 1.238 | 16.720 | 0.58 | 1.88 | -1.62 | 1.16 | 0.52 | -2.85 | 4 | -17.09 | 9/20 |
| vp_trend_wide2p0 | val | XAUTUSDT | 25 | 20.0% | -19.377 | -0.775 | -7.210 | 12.167 | 0.49 | 2.05 | -1.48 | 1.38 | 0.35 | -2.73 | 6 | -23.28 | 5/20 |
| vp_trend_wide2p0 | full | XAUTUSDT | 54 | 25.9% | -34.859 | -0.646 | -5.973 | 28.887 | 0.53 | 1.94 | -1.55 | 1.25 | 0.44 | -2.85 | 6 | -36.47 | 14/40 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide2p0 | dev | BTCUSDT | 23 | 7 | 16 | 11 | 11 | 0 | 5 | **68.8%** | 31.2% | 47.8% | 2.36 |
| vp_trend_wide2p0 | val | BTCUSDT | 3 | 0 | 3 | 2 | 2 | 0 | 1 | **66.7%** | 33.3% | 66.7% | 1.50 |
| vp_trend_wide2p0 | full | BTCUSDT | 26 | 7 | 19 | 13 | 13 | 0 | 6 | **68.4%** | 31.6% | 50.0% | 2.23 |
| vp_trend_wide2p0 | dev | XAUTUSDT | 54 | 17 | 37 | 29 | 29 | 0 | 8 | **78.4%** | 21.6% | 53.7% | 2.38 |
| vp_trend_wide2p0 | val | XAUTUSDT | 58 | 22 | 36 | 25 | 25 | 0 | 11 | **69.4%** | 30.6% | 43.1% | 2.36 |
| vp_trend_wide2p0 | full | XAUTUSDT | 112 | 39 | 73 | 54 | 54 | 0 | 19 | **74.0%** | 26.0% | 48.2% | 2.37 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide2p0 | BTCUSDT | trend | 26 | 7 | 6 | 13 | 68.4% | 13 | 23.1% | -11.522 | -4.220 | 7.301 | 0.93 | 0.28 |
| vp_trend_wide2p0 | XAUTUSDT | trend | 112 | 39 | 19 | 54 | 74.0% | 54 | 25.9% | -34.859 | -5.973 | 28.887 | 1.25 | 0.44 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 3159, 'rr_net_failed': 3009, 'rr_failed': 2775, 'no_trigger': 1782, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'entry_distance_failed': 1077, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2948, 'rr_net_failed': 2747, 'rr_failed': 2261, 'no_trigger': 1853, 'branch_disabled': 1390, 'entry_distance_failed': 1265, 'regime_ambiguous': 1186, 'no_regime': 944, 'macro_adx_low': 276, 'no_target': 8}}

