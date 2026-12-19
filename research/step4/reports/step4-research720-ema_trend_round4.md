# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round4.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT']; observations={'BTCUSDT': 34654}; read_mode=none; fixed SL/TP; elapsed=23.4s.

## Variant `ema_adx28_atr2p5`

H16 — ADX>=28 + ATR stop 2.5

- strategy: `ema_trend`; strategy_hash: `a2ce0b347207`

- BTCUSDT [full] decisions=34654 enter=89 timeout=0 busy=33 closed=56 win=46.4% netR=8.326 grossR=21.229 feeR=12.903 avgR=0.149 maxDD=-7.09 TP/SL=26/30
- BTCUSDT [dev] decisions=31584 enter=81 timeout=0 busy=30 closed=51 win=47.1% netR=8.356 grossR=20.299 feeR=11.943 avgR=0.164 maxDD=-7.09 TP/SL=24/27
- BTCUSDT [val] decisions=3070 enter=8 timeout=0 busy=3 closed=5 win=40.0% netR=-0.029 grossR=0.930 feeR=0.959 avgR=-0.006 maxDD=-3.40 TP/SL=2/3
- BTCUSDT [old] decisions=17280 enter=46 timeout=0 busy=16 closed=30 win=50.0% netR=7.716 grossR=14.605 feeR=6.889 avgR=0.257 maxDD=-4.73 TP/SL=15/15
- BTCUSDT [new] decisions=17374 enter=43 timeout=0 busy=17 closed=26 win=42.3% netR=0.610 grossR=6.624 feeR=6.013 avgR=0.023 maxDD=-7.09 TP/SL=11/15

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5 | dev | BTCUSDT | 51 | 47.1% | 8.356 | 0.164 | 20.299 | 11.943 | 0.23 | 1.70 | -1.20 | 1.41 | 1.26 | -1.50 | 4 | -7.09 | 24/27 |
| ema_adx28_atr2p5 | val | BTCUSDT | 5 | 40.0% | -0.029 | -0.006 | 0.930 | 0.959 | 0.19 | 1.69 | -1.13 | 1.49 | 0.99 | -1.24 | 3 | -3.40 | 2/3 |
| ema_adx28_atr2p5 | full | BTCUSDT | 56 | 46.4% | 8.326 | 0.149 | 21.229 | 12.903 | 0.23 | 1.70 | -1.19 | 1.42 | 1.23 | -1.50 | 4 | -7.09 | 26/30 |
| ema_adx28_atr2p5 | old | BTCUSDT | 30 | 50.0% | 7.716 | 0.257 | 14.605 | 6.889 | 0.23 | 1.70 | -1.19 | 1.43 | 1.43 | -1.34 | 2 | -4.73 | 15/15 |
| ema_adx28_atr2p5 | new | BTCUSDT | 26 | 42.3% | 0.610 | 0.023 | 6.624 | 6.013 | 0.23 | 1.69 | -1.20 | 1.41 | 1.03 | -1.50 | 4 | -7.09 | 11/15 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5 | dev | BTCUSDT | 81 | 30 | 51 | 51 | 51 | 0 | 0 | **100.0%** | 0.0% | 63.0% | 1.00 |
| ema_adx28_atr2p5 | val | BTCUSDT | 8 | 3 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 62.5% | 1.00 |
| ema_adx28_atr2p5 | full | BTCUSDT | 89 | 33 | 56 | 56 | 56 | 0 | 0 | **100.0%** | 0.0% | 62.9% | 1.00 |
| ema_adx28_atr2p5 | old | BTCUSDT | 46 | 16 | 30 | 30 | 30 | 0 | 0 | **100.0%** | 0.0% | 65.2% | 1.00 |
| ema_adx28_atr2p5 | new | BTCUSDT | 43 | 17 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 60.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5 | BTCUSDT | ema_trend | 89 | 33 | 0 | 56 | 100.0% | 56 | 46.4% | 8.326 | 21.229 | 12.903 | 1.42 | 1.23 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 28479, 'macro_filter': 4839, 'micro_adx_low': 1196, 'trend_ema_filter': 47, 'risk_gate': 4, 'rr_net_failed': 4}}

## Variant `ema_adx30_atr2p0`

H17 — ADX>=30 + ATR stop 2.0

- strategy: `ema_trend`; strategy_hash: `db9c4fdbdcb6`

- BTCUSDT [full] decisions=34654 enter=54 timeout=0 busy=19 closed=35 win=34.3% netR=-9.070 grossR=0.547 feeR=9.617 avgR=-0.259 maxDD=-11.35 TP/SL=12/23
- BTCUSDT [dev] decisions=31584 enter=49 timeout=0 busy=17 closed=32 win=34.4% netR=-8.433 grossR=0.578 feeR=9.011 avgR=-0.264 maxDD=-10.72 TP/SL=11/21
- BTCUSDT [val] decisions=3070 enter=5 timeout=0 busy=2 closed=3 win=33.3% netR=-0.637 grossR=-0.031 feeR=0.606 avgR=-0.212 maxDD=-2.37 TP/SL=1/2
- BTCUSDT [old] decisions=17280 enter=27 timeout=0 busy=10 closed=17 win=41.2% netR=-1.103 grossR=3.753 feeR=4.856 avgR=-0.065 maxDD=-4.16 TP/SL=7/10
- BTCUSDT [new] decisions=17374 enter=27 timeout=0 busy=9 closed=18 win=27.8% netR=-7.967 grossR=-3.206 feeR=4.761 avgR=-0.443 maxDD=-11.35 TP/SL=5/13

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx30_atr2p0 | dev | BTCUSDT | 32 | 34.4% | -8.433 | -0.264 | 0.578 | 9.011 | 0.28 | 1.61 | -1.24 | 1.29 | 0.68 | -1.62 | 6 | -10.72 | 11/21 |
| ema_adx30_atr2p0 | val | BTCUSDT | 3 | 33.3% | -0.637 | -0.212 | -0.031 | 0.606 | 0.20 | 1.73 | -1.19 | 1.46 | 0.73 | -1.29 | 2 | -2.37 | 1/2 |
| ema_adx30_atr2p0 | full | BTCUSDT | 35 | 34.3% | -9.070 | -0.259 | 0.547 | 9.617 | 0.27 | 1.62 | -1.24 | 1.31 | 0.68 | -1.62 | 6 | -11.35 | 12/23 |
| ema_adx30_atr2p0 | old | BTCUSDT | 17 | 41.2% | -1.103 | -0.065 | 3.753 | 4.856 | 0.29 | 1.60 | -1.23 | 1.30 | 0.91 | -1.32 | 3 | -4.16 | 7/10 |
| ema_adx30_atr2p0 | new | BTCUSDT | 18 | 27.8% | -7.967 | -0.443 | -3.206 | 4.761 | 0.26 | 1.65 | -1.25 | 1.32 | 0.51 | -1.62 | 6 | -11.35 | 5/13 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p0 | dev | BTCUSDT | 49 | 17 | 32 | 32 | 32 | 0 | 0 | **100.0%** | 0.0% | 65.3% | 1.00 |
| ema_adx30_atr2p0 | val | BTCUSDT | 5 | 2 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 60.0% | 1.00 |
| ema_adx30_atr2p0 | full | BTCUSDT | 54 | 19 | 35 | 35 | 35 | 0 | 0 | **100.0%** | 0.0% | 64.8% | 1.00 |
| ema_adx30_atr2p0 | old | BTCUSDT | 27 | 10 | 17 | 17 | 17 | 0 | 0 | **100.0%** | 0.0% | 63.0% | 1.00 |
| ema_adx30_atr2p0 | new | BTCUSDT | 27 | 9 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p0 | BTCUSDT | ema_trend | 54 | 19 | 0 | 35 | 100.0% | 35 | 34.3% | -9.070 | 0.547 | 9.617 | 1.31 | 0.68 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 28479, 'macro_filter': 4839, 'micro_adx_low': 1231, 'trend_ema_filter': 47, 'risk_gate': 4, 'rr_net_failed': 4}}

## Variant `ema_adx30_atr2p5`

H18 — ADX>=30 + ATR stop 2.5

- strategy: `ema_trend`; strategy_hash: `bc6f16a93214`

- BTCUSDT [full] decisions=34654 enter=55 timeout=0 busy=20 closed=35 win=28.6% netR=-13.100 grossR=-5.329 feeR=7.771 avgR=-0.374 maxDD=-13.70 TP/SL=10/25
- BTCUSDT [dev] decisions=31584 enter=50 timeout=0 busy=18 closed=32 win=28.1% netR=-12.589 grossR=-5.304 feeR=7.285 avgR=-0.393 maxDD=-13.19 TP/SL=9/23
- BTCUSDT [val] decisions=3070 enter=5 timeout=0 busy=2 closed=3 win=33.3% netR=-0.511 grossR=-0.025 feeR=0.487 avgR=-0.170 maxDD=-2.30 TP/SL=1/2
- BTCUSDT [old] decisions=17280 enter=28 timeout=0 busy=11 closed=17 win=29.4% netR=-6.108 grossR=-2.163 feeR=3.945 avgR=-0.359 maxDD=-7.10 TP/SL=5/12
- BTCUSDT [new] decisions=17374 enter=27 timeout=0 busy=9 closed=18 win=27.8% netR=-6.992 grossR=-3.166 feeR=3.826 avgR=-0.388 maxDD=-10.50 TP/SL=5/13

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx30_atr2p5 | dev | BTCUSDT | 32 | 28.1% | -12.589 | -0.393 | -5.304 | 7.285 | 0.23 | 1.66 | -1.20 | 1.39 | 0.54 | -1.50 | 6 | -13.19 | 9/23 |
| ema_adx30_atr2p5 | val | BTCUSDT | 3 | 33.3% | -0.511 | -0.170 | -0.025 | 0.487 | 0.16 | 1.79 | -1.15 | 1.55 | 0.78 | -1.24 | 2 | -2.30 | 1/2 |
| ema_adx30_atr2p5 | full | BTCUSDT | 35 | 28.6% | -13.100 | -0.374 | -5.329 | 7.771 | 0.22 | 1.67 | -1.19 | 1.40 | 0.56 | -1.50 | 6 | -13.70 | 10/25 |
| ema_adx30_atr2p5 | old | BTCUSDT | 17 | 29.4% | -6.108 | -0.359 | -2.163 | 3.945 | 0.23 | 1.63 | -1.19 | 1.37 | 0.57 | -1.26 | 5 | -7.10 | 5/12 |
| ema_adx30_atr2p5 | new | BTCUSDT | 18 | 27.8% | -6.992 | -0.388 | -3.166 | 3.826 | 0.21 | 1.72 | -1.20 | 1.43 | 0.55 | -1.50 | 6 | -10.50 | 5/13 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p5 | dev | BTCUSDT | 50 | 18 | 32 | 32 | 32 | 0 | 0 | **100.0%** | 0.0% | 64.0% | 1.00 |
| ema_adx30_atr2p5 | val | BTCUSDT | 5 | 2 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 60.0% | 1.00 |
| ema_adx30_atr2p5 | full | BTCUSDT | 55 | 20 | 35 | 35 | 35 | 0 | 0 | **100.0%** | 0.0% | 63.6% | 1.00 |
| ema_adx30_atr2p5 | old | BTCUSDT | 28 | 11 | 17 | 17 | 17 | 0 | 0 | **100.0%** | 0.0% | 60.7% | 1.00 |
| ema_adx30_atr2p5 | new | BTCUSDT | 27 | 9 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p5 | BTCUSDT | ema_trend | 55 | 20 | 0 | 35 | 100.0% | 35 | 28.6% | -13.100 | -5.329 | 7.771 | 1.40 | 0.56 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 28479, 'macro_filter': 4839, 'micro_adx_low': 1231, 'trend_ema_filter': 47, 'risk_gate': 3, 'rr_net_failed': 3}}

## Variant `ema_adx28_atr2p5_age2`

H19 — ADX>=28 + ATR 2.5 + fresher cross (age<=2)

- strategy: `ema_trend`; strategy_hash: `83b0190b583e`

- BTCUSDT [full] decisions=34654 enter=45 timeout=0 busy=1 closed=44 win=43.2% netR=2.414 grossR=12.410 feeR=9.996 avgR=0.055 maxDD=-7.32 TP/SL=19/25
- BTCUSDT [dev] decisions=31584 enter=42 timeout=0 busy=1 closed=41 win=43.9% netR=2.796 grossR=12.435 feeR=9.639 avgR=0.068 maxDD=-7.32 TP/SL=18/23
- BTCUSDT [val] decisions=3070 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.382 grossR=-0.025 feeR=0.357 avgR=-0.127 maxDD=-2.17 TP/SL=1/2
- BTCUSDT [old] decisions=17280 enter=23 timeout=0 busy=0 closed=23 win=43.5% netR=1.408 grossR=6.708 feeR=5.300 avgR=0.061 maxDD=-7.32 TP/SL=10/13
- BTCUSDT [new] decisions=17374 enter=22 timeout=0 busy=1 closed=21 win=42.9% netR=1.006 grossR=5.701 feeR=4.695 avgR=0.048 maxDD=-5.21 TP/SL=9/12

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age2 | dev | BTCUSDT | 41 | 43.9% | 2.796 | 0.068 | 12.435 | 9.639 | 0.24 | 1.68 | -1.19 | 1.41 | 1.10 | -1.50 | 4 | -7.32 | 18/23 |
| ema_adx28_atr2p5_age2 | val | BTCUSDT | 3 | 33.3% | -0.382 | -0.127 | -0.025 | 0.357 | 0.12 | 1.79 | -1.08 | 1.65 | 0.82 | -1.11 | 2 | -2.17 | 1/2 |
| ema_adx28_atr2p5_age2 | full | BTCUSDT | 44 | 43.2% | 2.414 | 0.055 | 12.410 | 9.996 | 0.23 | 1.69 | -1.18 | 1.42 | 1.08 | -1.50 | 4 | -7.32 | 19/25 |
| ema_adx28_atr2p5_age2 | old | BTCUSDT | 23 | 43.5% | 1.408 | 0.061 | 6.708 | 5.300 | 0.23 | 1.67 | -1.17 | 1.42 | 1.09 | -1.26 | 4 | -7.32 | 10/13 |
| ema_adx28_atr2p5_age2 | new | BTCUSDT | 21 | 42.9% | 1.006 | 0.048 | 5.701 | 4.695 | 0.22 | 1.71 | -1.20 | 1.43 | 1.07 | -1.50 | 4 | -5.21 | 9/12 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age2 | dev | BTCUSDT | 42 | 1 | 41 | 41 | 41 | 0 | 0 | **100.0%** | 0.0% | 97.6% | 1.00 |
| ema_adx28_atr2p5_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | full | BTCUSDT | 45 | 1 | 44 | 44 | 44 | 0 | 0 | **100.0%** | 0.0% | 97.8% | 1.00 |
| ema_adx28_atr2p5_age2 | old | BTCUSDT | 23 | 0 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | new | BTCUSDT | 22 | 1 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 95.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age2 | BTCUSDT | ema_trend | 45 | 1 | 0 | 44 | 100.0% | 44 | 43.2% | 2.414 | 12.410 | 9.996 | 1.42 | 1.08 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 31374, 'macro_filter': 2575, 'micro_adx_low': 646, 'trend_ema_filter': 11, 'risk_gate': 3, 'rr_net_failed': 3}}

