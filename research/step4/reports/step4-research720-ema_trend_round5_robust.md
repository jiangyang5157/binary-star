# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round5_robust.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT']; observations={'BTCUSDT': 34654}; read_mode=none; fixed SL/TP; elapsed=27.5s.

## Variant `ema_adx28_atr2p5_age2`

reference candidate (control)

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

## Variant `ema_adx28_atr2p5_age1`

neighborhood: age 1

- strategy: `ema_trend`; strategy_hash: `c9a9c7e9f5a2`

- BTCUSDT [full] decisions=34654 enter=30 timeout=0 busy=0 closed=30 win=36.7% netR=-3.928 grossR=2.672 feeR=6.600 avgR=-0.131 maxDD=-9.74 TP/SL=11/19
- BTCUSDT [dev] decisions=31584 enter=29 timeout=0 busy=0 closed=29 win=37.9% netR=-2.823 grossR=3.672 feeR=6.495 avgR=-0.097 maxDD=-9.74 TP/SL=11/18
- BTCUSDT [val] decisions=3070 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.105 grossR=-1.000 feeR=0.105 avgR=-1.105 maxDD=-1.11 TP/SL=0/1
- BTCUSDT [old] decisions=17280 enter=16 timeout=0 busy=0 closed=16 win=43.8% netR=1.261 grossR=4.799 feeR=3.538 avgR=0.079 maxDD=-3.66 TP/SL=7/9
- BTCUSDT [new] decisions=17374 enter=14 timeout=0 busy=0 closed=14 win=28.6% netR=-5.190 grossR=-2.127 feeR=3.062 avgR=-0.371 maxDD=-9.74 TP/SL=4/10

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age1 | dev | BTCUSDT | 29 | 37.9% | -2.823 | -0.097 | 3.672 | 6.495 | 0.22 | 1.69 | -1.19 | 1.42 | 0.87 | -1.50 | 8 | -9.74 | 11/18 |
| ema_adx28_atr2p5_age1 | val | BTCUSDT | 1 | 0.0% | -1.105 | -1.105 | -1.000 | 0.105 | 0.11 | — | -1.11 | — | 0.00 | -1.11 | 1 | -1.11 | 0/1 |
| ema_adx28_atr2p5_age1 | full | BTCUSDT | 30 | 36.7% | -3.928 | -0.131 | 2.672 | 6.600 | 0.22 | 1.69 | -1.18 | 1.43 | 0.83 | -1.50 | 8 | -9.74 | 11/19 |
| ema_adx28_atr2p5_age1 | old | BTCUSDT | 16 | 43.8% | 1.261 | 0.079 | 4.799 | 3.538 | 0.22 | 1.68 | -1.16 | 1.44 | 1.12 | -1.26 | 3 | -3.66 | 7/9 |
| ema_adx28_atr2p5_age1 | new | BTCUSDT | 14 | 28.6% | -5.190 | -0.371 | -2.127 | 3.062 | 0.22 | 1.70 | -1.20 | 1.42 | 0.57 | -1.50 | 8 | -9.74 | 4/10 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age1 | dev | BTCUSDT | 29 | 0 | 29 | 29 | 29 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | val | BTCUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | full | BTCUSDT | 30 | 0 | 30 | 30 | 30 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | old | BTCUSDT | 16 | 0 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | new | BTCUSDT | 14 | 0 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age1 | BTCUSDT | ema_trend | 30 | 0 | 0 | 30 | 100.0% | 30 | 36.7% | -3.928 | 2.672 | 6.600 | 1.43 | 0.83 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 32926, 'macro_filter': 1360, 'micro_adx_low': 333, 'risk_gate': 3, 'rr_net_failed': 3, 'trend_ema_filter': 2}}

## Variant `ema_adx28_atr2p5_age3`

neighborhood: age 3

- strategy: `ema_trend`; strategy_hash: `d337c80d7f09`

- BTCUSDT [full] decisions=34654 enter=71 timeout=0 busy=21 closed=50 win=48.0% netR=9.725 grossR=21.275 feeR=11.550 avgR=0.194 maxDD=-5.92 TP/SL=24/26
- BTCUSDT [dev] decisions=31584 enter=66 timeout=0 busy=20 closed=46 win=47.8% netR=8.519 grossR=19.345 feeR=10.826 avgR=0.185 maxDD=-5.92 TP/SL=22/24
- BTCUSDT [val] decisions=3070 enter=5 timeout=0 busy=1 closed=4 win=50.0% netR=1.206 grossR=1.930 feeR=0.724 avgR=0.301 maxDD=-2.17 TP/SL=2/2
- BTCUSDT [old] decisions=17280 enter=37 timeout=0 busy=10 closed=27 win=51.9% netR=8.392 grossR=14.618 feeR=6.226 avgR=0.311 maxDD=-3.39 TP/SL=14/13
- BTCUSDT [new] decisions=17374 enter=34 timeout=0 busy=11 closed=23 win=43.5% netR=1.332 grossR=6.656 feeR=5.324 avgR=0.058 maxDD=-5.92 TP/SL=10/13

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age3 | dev | BTCUSDT | 46 | 47.8% | 8.519 | 0.185 | 19.345 | 10.826 | 0.24 | 1.69 | -1.20 | 1.41 | 1.30 | -1.50 | 4 | -5.92 | 22/24 |
| ema_adx28_atr2p5_age3 | val | BTCUSDT | 4 | 50.0% | 1.206 | 0.301 | 1.930 | 0.724 | 0.18 | 1.69 | -1.08 | 1.56 | 1.56 | -1.11 | 2 | -2.17 | 2/2 |
| ema_adx28_atr2p5_age3 | full | BTCUSDT | 50 | 48.0% | 9.725 | 0.194 | 21.275 | 11.550 | 0.23 | 1.69 | -1.19 | 1.42 | 1.31 | -1.50 | 4 | -5.92 | 24/26 |
| ema_adx28_atr2p5_age3 | old | BTCUSDT | 27 | 51.9% | 8.392 | 0.311 | 14.618 | 6.226 | 0.23 | 1.69 | -1.17 | 1.44 | 1.55 | -1.26 | 2 | -3.39 | 14/13 |
| ema_adx28_atr2p5_age3 | new | BTCUSDT | 23 | 43.5% | 1.332 | 0.058 | 6.656 | 5.324 | 0.23 | 1.69 | -1.20 | 1.41 | 1.09 | -1.50 | 4 | -5.92 | 10/13 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age3 | dev | BTCUSDT | 66 | 20 | 46 | 46 | 46 | 0 | 0 | **100.0%** | 0.0% | 69.7% | 1.00 |
| ema_adx28_atr2p5_age3 | val | BTCUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_adx28_atr2p5_age3 | full | BTCUSDT | 71 | 21 | 50 | 50 | 50 | 0 | 0 | **100.0%** | 0.0% | 70.4% | 1.00 |
| ema_adx28_atr2p5_age3 | old | BTCUSDT | 37 | 10 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 73.0% | 1.00 |
| ema_adx28_atr2p5_age3 | new | BTCUSDT | 34 | 11 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 67.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age3 | BTCUSDT | ema_trend | 71 | 21 | 0 | 50 | 100.0% | 50 | 48.0% | 9.725 | 21.275 | 11.550 | 1.42 | 1.31 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 29881, 'macro_filter': 3755, 'micro_adx_low': 915, 'trend_ema_filter': 28, 'risk_gate': 4, 'rr_net_failed': 4}}

## Variant `ema_adx27_atr2p5_age2`

neighborhood: ADX 27

- strategy: `ema_trend`; strategy_hash: `78b019b363b5`

- BTCUSDT [full] decisions=34654 enter=50 timeout=0 busy=1 closed=49 win=44.9% netR=5.078 grossR=16.332 feeR=11.254 avgR=0.104 maxDD=-5.56 TP/SL=22/27
- BTCUSDT [dev] decisions=31584 enter=47 timeout=0 busy=1 closed=46 win=45.7% netR=5.460 grossR=16.357 feeR=10.897 avgR=0.119 maxDD=-5.56 TP/SL=21/25
- BTCUSDT [val] decisions=3070 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.382 grossR=-0.025 feeR=0.357 avgR=-0.127 maxDD=-2.17 TP/SL=1/2
- BTCUSDT [old] decisions=17280 enter=26 timeout=0 busy=0 closed=26 win=46.2% netR=3.564 grossR=9.661 feeR=6.097 avgR=0.137 maxDD=-5.56 TP/SL=12/14
- BTCUSDT [new] decisions=17374 enter=24 timeout=0 busy=1 closed=23 win=43.5% netR=1.514 grossR=6.671 feeR=5.157 avgR=0.066 maxDD=-5.21 TP/SL=10/13

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx27_atr2p5_age2 | dev | BTCUSDT | 46 | 45.7% | 5.460 | 0.119 | 16.357 | 10.897 | 0.24 | 1.69 | -1.20 | 1.41 | 1.18 | -1.50 | 4 | -5.56 | 21/25 |
| ema_adx27_atr2p5_age2 | val | BTCUSDT | 3 | 33.3% | -0.382 | -0.127 | -0.025 | 0.357 | 0.12 | 1.79 | -1.08 | 1.65 | 0.82 | -1.11 | 2 | -2.17 | 1/2 |
| ema_adx27_atr2p5_age2 | full | BTCUSDT | 49 | 44.9% | 5.078 | 0.104 | 16.332 | 11.254 | 0.23 | 1.69 | -1.19 | 1.42 | 1.16 | -1.50 | 4 | -5.56 | 22/27 |
| ema_adx27_atr2p5_age2 | old | BTCUSDT | 26 | 46.2% | 3.564 | 0.137 | 9.661 | 6.097 | 0.23 | 1.68 | -1.18 | 1.42 | 1.22 | -1.29 | 3 | -5.56 | 12/14 |
| ema_adx27_atr2p5_age2 | new | BTCUSDT | 23 | 43.5% | 1.514 | 0.066 | 6.671 | 5.157 | 0.22 | 1.71 | -1.20 | 1.43 | 1.10 | -1.50 | 4 | -5.21 | 10/13 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx27_atr2p5_age2 | dev | BTCUSDT | 47 | 1 | 46 | 46 | 46 | 0 | 0 | **100.0%** | 0.0% | 97.9% | 1.00 |
| ema_adx27_atr2p5_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx27_atr2p5_age2 | full | BTCUSDT | 50 | 1 | 49 | 49 | 49 | 0 | 0 | **100.0%** | 0.0% | 98.0% | 1.00 |
| ema_adx27_atr2p5_age2 | old | BTCUSDT | 26 | 0 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx27_atr2p5_age2 | new | BTCUSDT | 24 | 1 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 95.8% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx27_atr2p5_age2 | BTCUSDT | ema_trend | 50 | 1 | 0 | 49 | 100.0% | 49 | 44.9% | 5.078 | 16.332 | 11.254 | 1.42 | 1.16 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 31374, 'macro_filter': 2575, 'micro_adx_low': 640, 'trend_ema_filter': 11, 'risk_gate': 4, 'rr_net_failed': 4}}

## Variant `ema_adx29_atr2p5_age2`

neighborhood: ADX 29

- strategy: `ema_trend`; strategy_hash: `1de34795d72c`

- BTCUSDT [full] decisions=34654 enter=35 timeout=0 busy=1 closed=34 win=29.4% netR=-11.437 grossR=-4.296 feeR=7.141 avgR=-0.336 maxDD=-11.44 TP/SL=10/24
- BTCUSDT [dev] decisions=31584 enter=32 timeout=0 busy=1 closed=31 win=29.0% netR=-11.056 grossR=-4.271 feeR=6.784 avgR=-0.357 maxDD=-11.06 TP/SL=9/22
- BTCUSDT [val] decisions=3070 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.382 grossR=-0.025 feeR=0.357 avgR=-0.127 maxDD=-2.17 TP/SL=1/2
- BTCUSDT [old] decisions=17280 enter=18 timeout=0 busy=0 closed=18 win=27.8% netR=-7.142 grossR=-3.162 feeR=3.980 avgR=-0.397 maxDD=-10.09 TP/SL=5/13
- BTCUSDT [new] decisions=17374 enter=17 timeout=0 busy=1 closed=16 win=31.2% netR=-4.295 grossR=-1.134 feeR=3.161 avgR=-0.268 maxDD=-7.72 TP/SL=5/11

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx29_atr2p5_age2 | dev | BTCUSDT | 31 | 29.0% | -11.056 | -0.357 | -4.271 | 6.784 | 0.22 | 1.68 | -1.19 | 1.41 | 0.58 | -1.50 | 6 | -11.06 | 9/22 |
| ema_adx29_atr2p5_age2 | val | BTCUSDT | 3 | 33.3% | -0.382 | -0.127 | -0.025 | 0.357 | 0.12 | 1.79 | -1.08 | 1.65 | 0.82 | -1.11 | 2 | -2.17 | 1/2 |
| ema_adx29_atr2p5_age2 | full | BTCUSDT | 34 | 29.4% | -11.437 | -0.336 | -4.296 | 7.141 | 0.21 | 1.69 | -1.18 | 1.43 | 0.60 | -1.50 | 6 | -11.44 | 10/24 |
| ema_adx29_atr2p5_age2 | old | BTCUSDT | 18 | 27.8% | -7.142 | -0.397 | -3.162 | 3.980 | 0.22 | 1.63 | -1.17 | 1.38 | 0.53 | -1.26 | 6 | -10.09 | 5/13 |
| ema_adx29_atr2p5_age2 | new | BTCUSDT | 16 | 31.2% | -4.295 | -0.268 | -1.134 | 3.161 | 0.20 | 1.75 | -1.19 | 1.48 | 0.67 | -1.50 | 4 | -7.72 | 5/11 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx29_atr2p5_age2 | dev | BTCUSDT | 32 | 1 | 31 | 31 | 31 | 0 | 0 | **100.0%** | 0.0% | 96.9% | 1.00 |
| ema_adx29_atr2p5_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx29_atr2p5_age2 | full | BTCUSDT | 35 | 1 | 34 | 34 | 34 | 0 | 0 | **100.0%** | 0.0% | 97.1% | 1.00 |
| ema_adx29_atr2p5_age2 | old | BTCUSDT | 18 | 0 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx29_atr2p5_age2 | new | BTCUSDT | 17 | 1 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 94.1% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx29_atr2p5_age2 | BTCUSDT | ema_trend | 35 | 1 | 0 | 34 | 100.0% | 34 | 29.4% | -11.437 | -4.296 | 7.141 | 1.43 | 0.60 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 31374, 'macro_filter': 2575, 'micro_adx_low': 656, 'trend_ema_filter': 11, 'risk_gate': 3, 'rr_net_failed': 3}}

## Variant `ema_adx28_atr2p25_age2`

neighborhood: ATR 2.25

- strategy: `ema_trend`; strategy_hash: `6c9bbb088c42`

- BTCUSDT [full] decisions=34654 enter=45 timeout=0 busy=1 closed=44 win=38.6% netR=-4.660 grossR=6.427 feeR=11.087 avgR=-0.106 maxDD=-11.80 TP/SL=17/27
- BTCUSDT [dev] decisions=31584 enter=42 timeout=0 busy=1 closed=41 win=39.0% netR=-4.236 grossR=6.454 feeR=10.690 avgR=-0.103 maxDD=-11.69 TP/SL=16/25
- BTCUSDT [val] decisions=3070 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.424 grossR=-0.028 feeR=0.396 avgR=-0.141 maxDD=-2.19 TP/SL=1/2
- BTCUSDT [old] decisions=17280 enter=23 timeout=0 busy=0 closed=23 win=47.8% netR=3.775 grossR=9.655 feeR=5.881 avgR=0.164 maxDD=-4.59 TP/SL=11/12
- BTCUSDT [new] decisions=17374 enter=22 timeout=0 busy=1 closed=21 win=28.6% netR=-8.434 grossR=-3.228 feeR=5.206 avgR=-0.402 maxDD=-11.80 TP/SL=6/15

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p25_age2 | dev | BTCUSDT | 41 | 39.0% | -4.236 | -0.103 | 6.454 | 10.690 | 0.26 | 1.64 | -1.22 | 1.35 | 0.86 | -1.56 | 7 | -11.69 | 16/25 |
| ema_adx28_atr2p25_age2 | val | BTCUSDT | 3 | 33.3% | -0.424 | -0.141 | -0.028 | 0.396 | 0.13 | 1.76 | -1.09 | 1.61 | 0.81 | -1.12 | 2 | -2.19 | 1/2 |
| ema_adx28_atr2p25_age2 | full | BTCUSDT | 44 | 38.6% | -4.660 | -0.106 | 6.427 | 11.087 | 0.25 | 1.65 | -1.21 | 1.36 | 0.86 | -1.56 | 7 | -11.80 | 17/27 |
| ema_adx28_atr2p25_age2 | old | BTCUSDT | 23 | 47.8% | 3.775 | 0.164 | 9.655 | 5.881 | 0.26 | 1.64 | -1.19 | 1.38 | 1.26 | -1.29 | 3 | -4.59 | 11/12 |
| ema_adx28_atr2p25_age2 | new | BTCUSDT | 21 | 28.6% | -8.434 | -0.402 | -3.228 | 5.206 | 0.25 | 1.66 | -1.23 | 1.36 | 0.54 | -1.56 | 7 | -11.80 | 6/15 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p25_age2 | dev | BTCUSDT | 42 | 1 | 41 | 41 | 41 | 0 | 0 | **100.0%** | 0.0% | 97.6% | 1.00 |
| ema_adx28_atr2p25_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p25_age2 | full | BTCUSDT | 45 | 1 | 44 | 44 | 44 | 0 | 0 | **100.0%** | 0.0% | 97.8% | 1.00 |
| ema_adx28_atr2p25_age2 | old | BTCUSDT | 23 | 0 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p25_age2 | new | BTCUSDT | 22 | 1 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 95.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p25_age2 | BTCUSDT | ema_trend | 45 | 1 | 0 | 44 | 100.0% | 44 | 38.6% | -4.660 | 6.427 | 11.087 | 1.36 | 0.86 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 31374, 'macro_filter': 2575, 'micro_adx_low': 646, 'trend_ema_filter': 11, 'risk_gate': 3, 'rr_net_failed': 3}}

## Variant `ema_adx28_atr2p75_age2`

neighborhood: ATR 2.75

- strategy: `ema_trend`; strategy_hash: `5d5ea0f2b03c`

- BTCUSDT [full] decisions=34654 enter=45 timeout=0 busy=1 closed=44 win=40.9% netR=0.384 grossR=9.484 feeR=9.100 avgR=0.009 maxDD=-7.11 TP/SL=18/26
- BTCUSDT [dev] decisions=31584 enter=42 timeout=0 busy=1 closed=41 win=41.5% netR=0.731 grossR=9.506 feeR=8.775 avgR=0.018 maxDD=-7.11 TP/SL=17/24
- BTCUSDT [val] decisions=3070 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.347 grossR=-0.023 feeR=0.325 avgR=-0.116 maxDD=-2.15 TP/SL=1/2
- BTCUSDT [old] decisions=17280 enter=23 timeout=0 busy=0 closed=23 win=39.1% netR=-1.069 grossR=3.756 feeR=4.825 avgR=-0.046 maxDD=-7.11 TP/SL=9/14
- BTCUSDT [new] decisions=17374 enter=22 timeout=0 busy=1 closed=21 win=42.9% netR=1.452 grossR=5.728 feeR=4.276 avgR=0.069 maxDD=-5.10 TP/SL=9/12

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p75_age2 | dev | BTCUSDT | 41 | 41.5% | 0.731 | 0.018 | 9.506 | 8.775 | 0.21 | 1.71 | -1.18 | 1.45 | 1.03 | -1.46 | 4 | -7.11 | 17/24 |
| ema_adx28_atr2p75_age2 | val | BTCUSDT | 3 | 33.3% | -0.347 | -0.116 | -0.023 | 0.325 | 0.11 | 1.81 | -1.08 | 1.68 | 0.84 | -1.10 | 2 | -2.15 | 1/2 |
| ema_adx28_atr2p75_age2 | full | BTCUSDT | 44 | 40.9% | 0.384 | 0.009 | 9.484 | 9.100 | 0.21 | 1.71 | -1.17 | 1.46 | 1.01 | -1.46 | 4 | -7.11 | 18/26 |
| ema_adx28_atr2p75_age2 | old | BTCUSDT | 23 | 39.1% | -1.069 | -0.046 | 3.756 | 4.825 | 0.21 | 1.69 | -1.16 | 1.45 | 0.93 | -1.24 | 4 | -7.11 | 9/14 |
| ema_adx28_atr2p75_age2 | new | BTCUSDT | 21 | 42.9% | 1.452 | 0.069 | 5.728 | 4.276 | 0.20 | 1.73 | -1.18 | 1.47 | 1.10 | -1.46 | 4 | -5.10 | 9/12 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p75_age2 | dev | BTCUSDT | 42 | 1 | 41 | 41 | 41 | 0 | 0 | **100.0%** | 0.0% | 97.6% | 1.00 |
| ema_adx28_atr2p75_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p75_age2 | full | BTCUSDT | 45 | 1 | 44 | 44 | 44 | 0 | 0 | **100.0%** | 0.0% | 97.8% | 1.00 |
| ema_adx28_atr2p75_age2 | old | BTCUSDT | 23 | 0 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p75_age2 | new | BTCUSDT | 22 | 1 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 95.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p75_age2 | BTCUSDT | ema_trend | 45 | 1 | 0 | 44 | 100.0% | 44 | 40.9% | 0.384 | 9.484 | 9.100 | 1.46 | 1.01 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 31374, 'macro_filter': 2575, 'micro_adx_low': 646, 'trend_ema_filter': 11, 'risk_gate': 3, 'rr_net_failed': 3}}

