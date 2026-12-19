# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round5_robust.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 17373, 'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=22.7s.

## Variant `ema_adx28_atr2p5_age2`

reference candidate (control)

- strategy: `ema_trend`; strategy_hash: `83b0190b583e`

- BTCUSDT [full] decisions=17373 enter=22 timeout=0 busy=1 closed=21 win=42.9% netR=1.006 grossR=5.701 feeR=4.695 avgR=0.048 maxDD=-5.21 TP/SL=9/12
- BTCUSDT [dev] decisions=14304 enter=19 timeout=0 busy=1 closed=18 win=44.4% netR=1.388 grossR=5.726 feeR=4.338 avgR=0.077 maxDD=-5.21 TP/SL=8/10
- BTCUSDT [val] decisions=3069 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.382 grossR=-0.025 feeR=0.357 avgR=-0.127 maxDD=-2.17 TP/SL=1/2
- XAUTUSDT [full] decisions=12161 enter=11 timeout=0 busy=1 closed=10 win=50.0% netR=0.679 grossR=4.593 feeR=3.915 avgR=0.068 maxDD=-4.08 TP/SL=5/5
- XAUTUSDT [dev] decisions=9092 enter=7 timeout=0 busy=1 closed=6 win=50.0% netR=0.572 grossR=2.802 feeR=2.230 avgR=0.095 maxDD=-2.85 TP/SL=3/3
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=0.107 grossR=1.792 feeR=1.685 avgR=0.027 maxDD=-1.49 TP/SL=2/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age2 | dev | BTCUSDT | 18 | 44.4% | 1.388 | 0.077 | 5.726 | 4.338 | 0.24 | 1.70 | -1.22 | 1.39 | 1.11 | -1.50 | 4 | -5.21 | 8/10 |
| ema_adx28_atr2p5_age2 | val | BTCUSDT | 3 | 33.3% | -0.382 | -0.127 | -0.025 | 0.357 | 0.12 | 1.79 | -1.08 | 1.65 | 0.82 | -1.11 | 2 | -2.17 | 1/2 |
| ema_adx28_atr2p5_age2 | full | BTCUSDT | 21 | 42.9% | 1.006 | 0.048 | 5.701 | 4.695 | 0.22 | 1.71 | -1.20 | 1.43 | 1.07 | -1.50 | 4 | -5.21 | 9/12 |
| ema_adx28_atr2p5_age2 | dev | XAUTUSDT | 6 | 50.0% | 0.572 | 0.095 | 2.802 | 2.230 | 0.37 | 1.61 | -1.42 | 1.13 | 1.13 | -1.47 | 2 | -2.85 | 3/3 |
| ema_adx28_atr2p5_age2 | val | XAUTUSDT | 4 | 50.0% | 0.107 | 0.027 | 1.792 | 1.685 | 0.42 | 1.49 | -1.44 | 1.04 | 1.04 | -1.49 | 1 | -1.49 | 2/2 |
| ema_adx28_atr2p5_age2 | full | XAUTUSDT | 10 | 50.0% | 0.679 | 0.068 | 4.593 | 3.915 | 0.39 | 1.56 | -1.43 | 1.10 | 1.10 | -1.49 | 2 | -4.08 | 5/5 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age2 | dev | BTCUSDT | 19 | 1 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 94.7% | 1.00 |
| ema_adx28_atr2p5_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | full | BTCUSDT | 22 | 1 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 95.5% | 1.00 |
| ema_adx28_atr2p5_age2 | dev | XAUTUSDT | 7 | 1 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |
| ema_adx28_atr2p5_age2 | val | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | full | XAUTUSDT | 11 | 1 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age2 | BTCUSDT | ema_trend | 22 | 1 | 0 | 21 | 100.0% | 21 | 42.9% | 1.006 | 5.701 | 4.695 | 1.43 | 1.07 |
| ema_adx28_atr2p5_age2 | XAUTUSDT | ema_trend | 11 | 1 | 0 | 10 | 100.0% | 10 | 50.0% | 0.679 | 4.593 | 3.915 | 1.10 | 1.10 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 15728, 'macro_filter': 1287, 'micro_adx_low': 329, 'trend_ema_filter': 4, 'risk_gate': 3, 'rr_net_failed': 3}, 'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 243, 'risk_gate': 11, 'rr_net_failed': 11, 'trend_ema_filter': 6}}

## Variant `ema_adx28_atr2p5_age1`

neighborhood: age 1

- strategy: `ema_trend`; strategy_hash: `c9a9c7e9f5a2`

- BTCUSDT [full] decisions=17373 enter=14 timeout=0 busy=0 closed=14 win=28.6% netR=-5.190 grossR=-2.127 feeR=3.062 avgR=-0.371 maxDD=-9.74 TP/SL=4/10
- BTCUSDT [dev] decisions=14304 enter=13 timeout=0 busy=0 closed=13 win=30.8% netR=-4.084 grossR=-1.127 feeR=2.957 avgR=-0.314 maxDD=-9.74 TP/SL=4/9
- BTCUSDT [val] decisions=3069 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.105 grossR=-1.000 feeR=0.105 avgR=-1.105 maxDD=-1.11 TP/SL=0/1
- XAUTUSDT [full] decisions=12161 enter=6 timeout=0 busy=0 closed=6 win=66.7% netR=3.103 grossR=5.588 feeR=2.485 avgR=0.517 maxDD=-1.41 TP/SL=4/2
- XAUTUSDT [dev] decisions=9092 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=0.124 grossR=1.796 feeR=1.673 avgR=0.031 maxDD=-1.41 TP/SL=2/2
- XAUTUSDT [val] decisions=3069 enter=2 timeout=0 busy=0 closed=2 win=100.0% netR=2.980 grossR=3.792 feeR=0.812 avgR=1.490 maxDD=0.00 TP/SL=2/0

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age1 | dev | BTCUSDT | 13 | 30.8% | -4.084 | -0.314 | -1.127 | 2.957 | 0.23 | 1.70 | -1.21 | 1.41 | 0.63 | -1.50 | 8 | -9.74 | 4/9 |
| ema_adx28_atr2p5_age1 | val | BTCUSDT | 1 | 0.0% | -1.105 | -1.105 | -1.000 | 0.105 | 0.11 | — | -1.11 | — | 0.00 | -1.11 | 1 | -1.11 | 0/1 |
| ema_adx28_atr2p5_age1 | full | BTCUSDT | 14 | 28.6% | -5.190 | -0.371 | -2.127 | 3.062 | 0.22 | 1.70 | -1.20 | 1.42 | 0.57 | -1.50 | 8 | -9.74 | 4/10 |
| ema_adx28_atr2p5_age1 | dev | XAUTUSDT | 4 | 50.0% | 0.124 | 0.031 | 1.796 | 1.673 | 0.42 | 1.46 | -1.40 | 1.04 | 1.04 | -1.41 | 1 | -1.41 | 2/2 |
| ema_adx28_atr2p5_age1 | val | XAUTUSDT | 2 | 100.0% | 2.980 | 1.490 | 3.792 | 0.812 | 0.41 | 1.49 | — | — | — | 1.49 | 0 | 0.00 | 2/0 |
| ema_adx28_atr2p5_age1 | full | XAUTUSDT | 6 | 66.7% | 3.103 | 0.517 | 5.588 | 2.485 | 0.41 | 1.47 | -1.40 | 1.06 | 2.11 | -1.41 | 1 | -1.41 | 4/2 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age1 | dev | BTCUSDT | 13 | 0 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | val | BTCUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | full | BTCUSDT | 14 | 0 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | dev | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | full | XAUTUSDT | 6 | 0 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age1 | BTCUSDT | ema_trend | 14 | 0 | 0 | 14 | 100.0% | 14 | 28.6% | -5.190 | -2.127 | 3.062 | 1.42 | 0.57 |
| ema_adx28_atr2p5_age1 | XAUTUSDT | ema_trend | 6 | 0 | 0 | 6 | 100.0% | 6 | 66.7% | 3.103 | 5.588 | 2.485 | 1.06 | 2.11 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 16519, 'macro_filter': 676, 'micro_adx_low': 160, 'risk_gate': 3, 'rr_net_failed': 3, 'trend_ema_filter': 1}, 'XAUTUSDT': {'no_cross': 11515, 'macro_filter': 510, 'micro_adx_low': 124, 'risk_gate': 4, 'rr_net_failed': 4, 'trend_ema_filter': 2}}

## Variant `ema_adx28_atr2p5_age3`

neighborhood: age 3

- strategy: `ema_trend`; strategy_hash: `d337c80d7f09`

- BTCUSDT [full] decisions=17373 enter=34 timeout=0 busy=11 closed=23 win=43.5% netR=1.332 grossR=6.656 feeR=5.324 avgR=0.058 maxDD=-5.92 TP/SL=10/13
- BTCUSDT [dev] decisions=14304 enter=29 timeout=0 busy=10 closed=19 win=42.1% netR=0.127 grossR=4.726 feeR=4.600 avgR=0.007 maxDD=-5.92 TP/SL=8/11
- BTCUSDT [val] decisions=3069 enter=5 timeout=0 busy=1 closed=4 win=50.0% netR=1.206 grossR=1.930 feeR=0.724 avgR=0.301 maxDD=-2.17 TP/SL=2/2
- XAUTUSDT [full] decisions=12161 enter=15 timeout=0 busy=4 closed=11 win=45.5% netR=-0.723 grossR=3.593 feeR=4.316 avgR=-0.066 maxDD=-4.08 TP/SL=5/6
- XAUTUSDT [dev] decisions=9092 enter=10 timeout=0 busy=3 closed=7 win=42.9% netR=-0.829 grossR=1.802 feeR=2.631 avgR=-0.118 maxDD=-2.85 TP/SL=3/4
- XAUTUSDT [val] decisions=3069 enter=5 timeout=0 busy=1 closed=4 win=50.0% netR=0.107 grossR=1.792 feeR=1.685 avgR=0.027 maxDD=-1.49 TP/SL=2/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age3 | dev | BTCUSDT | 19 | 42.1% | 0.127 | 0.007 | 4.726 | 4.600 | 0.24 | 1.70 | -1.22 | 1.39 | 1.01 | -1.50 | 4 | -5.92 | 8/11 |
| ema_adx28_atr2p5_age3 | val | BTCUSDT | 4 | 50.0% | 1.206 | 0.301 | 1.930 | 0.724 | 0.18 | 1.69 | -1.08 | 1.56 | 1.56 | -1.11 | 2 | -2.17 | 2/2 |
| ema_adx28_atr2p5_age3 | full | BTCUSDT | 23 | 43.5% | 1.332 | 0.058 | 6.656 | 5.324 | 0.23 | 1.69 | -1.20 | 1.41 | 1.09 | -1.50 | 4 | -5.92 | 10/13 |
| ema_adx28_atr2p5_age3 | dev | XAUTUSDT | 7 | 42.9% | -0.829 | -0.118 | 1.802 | 2.631 | 0.38 | 1.61 | -1.42 | 1.14 | 0.85 | -1.47 | 2 | -2.85 | 3/4 |
| ema_adx28_atr2p5_age3 | val | XAUTUSDT | 4 | 50.0% | 0.107 | 0.027 | 1.792 | 1.685 | 0.42 | 1.49 | -1.44 | 1.04 | 1.04 | -1.49 | 1 | -1.49 | 2/2 |
| ema_adx28_atr2p5_age3 | full | XAUTUSDT | 11 | 45.5% | -0.723 | -0.066 | 3.593 | 4.316 | 0.39 | 1.56 | -1.42 | 1.10 | 0.92 | -1.49 | 2 | -4.08 | 5/6 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age3 | dev | BTCUSDT | 29 | 10 | 19 | 19 | 19 | 0 | 0 | **100.0%** | 0.0% | 65.5% | 1.00 |
| ema_adx28_atr2p5_age3 | val | BTCUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_adx28_atr2p5_age3 | full | BTCUSDT | 34 | 11 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 67.6% | 1.00 |
| ema_adx28_atr2p5_age3 | dev | XAUTUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |
| ema_adx28_atr2p5_age3 | val | XAUTUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_adx28_atr2p5_age3 | full | XAUTUSDT | 15 | 4 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 73.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age3 | BTCUSDT | ema_trend | 34 | 11 | 0 | 23 | 100.0% | 23 | 43.5% | 1.332 | 6.656 | 5.324 | 1.41 | 1.09 |
| ema_adx28_atr2p5_age3 | XAUTUSDT | ema_trend | 15 | 4 | 0 | 11 | 100.0% | 11 | 45.5% | -0.723 | 3.593 | 4.316 | 1.10 | 0.92 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 14998, 'macro_filter': 1871, 'micro_adx_low': 455, 'trend_ema_filter': 11, 'risk_gate': 4, 'rr_net_failed': 4}, 'XAUTUSDT': {'no_cross': 10417, 'macro_filter': 1351, 'micro_adx_low': 352, 'risk_gate': 16, 'rr_net_failed': 16, 'trend_ema_filter': 10}}

## Variant `ema_adx27_atr2p5_age2`

neighborhood: ADX 27

- strategy: `ema_trend`; strategy_hash: `78b019b363b5`

- BTCUSDT [full] decisions=17373 enter=24 timeout=0 busy=1 closed=23 win=43.5% netR=1.514 grossR=6.671 feeR=5.157 avgR=0.066 maxDD=-5.21 TP/SL=10/13
- BTCUSDT [dev] decisions=14304 enter=21 timeout=0 busy=1 closed=20 win=45.0% netR=1.896 grossR=6.696 feeR=4.800 avgR=0.095 maxDD=-5.21 TP/SL=9/11
- BTCUSDT [val] decisions=3069 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.382 grossR=-0.025 feeR=0.357 avgR=-0.127 maxDD=-2.17 TP/SL=1/2
- XAUTUSDT [full] decisions=12161 enter=14 timeout=0 busy=1 closed=13 win=38.5% netR=-3.386 grossR=1.593 feeR=4.980 avgR=-0.260 maxDD=-6.80 TP/SL=5/8
- XAUTUSDT [dev] decisions=9092 enter=10 timeout=0 busy=1 closed=9 win=33.3% netR=-3.493 grossR=-0.198 feeR=3.295 avgR=-0.388 maxDD=-5.32 TP/SL=3/6
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=0.107 grossR=1.792 feeR=1.685 avgR=0.027 maxDD=-1.49 TP/SL=2/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx27_atr2p5_age2 | dev | BTCUSDT | 20 | 45.0% | 1.896 | 0.095 | 6.696 | 4.800 | 0.24 | 1.70 | -1.22 | 1.39 | 1.14 | -1.50 | 4 | -5.21 | 9/11 |
| ema_adx27_atr2p5_age2 | val | BTCUSDT | 3 | 33.3% | -0.382 | -0.127 | -0.025 | 0.357 | 0.12 | 1.79 | -1.08 | 1.65 | 0.82 | -1.11 | 2 | -2.17 | 1/2 |
| ema_adx27_atr2p5_age2 | full | BTCUSDT | 23 | 43.5% | 1.514 | 0.066 | 6.671 | 5.157 | 0.22 | 1.71 | -1.20 | 1.43 | 1.10 | -1.50 | 4 | -5.21 | 10/13 |
| ema_adx27_atr2p5_age2 | dev | XAUTUSDT | 9 | 33.3% | -3.493 | -0.388 | -0.198 | 3.295 | 0.37 | 1.61 | -1.39 | 1.16 | 0.58 | -1.54 | 3 | -5.32 | 3/6 |
| ema_adx27_atr2p5_age2 | val | XAUTUSDT | 4 | 50.0% | 0.107 | 0.027 | 1.792 | 1.685 | 0.42 | 1.49 | -1.44 | 1.04 | 1.04 | -1.49 | 1 | -1.49 | 2/2 |
| ema_adx27_atr2p5_age2 | full | XAUTUSDT | 13 | 38.5% | -3.386 | -0.260 | 1.593 | 4.980 | 0.38 | 1.56 | -1.40 | 1.12 | 0.70 | -1.54 | 3 | -6.80 | 5/8 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx27_atr2p5_age2 | dev | BTCUSDT | 21 | 1 | 20 | 20 | 20 | 0 | 0 | **100.0%** | 0.0% | 95.2% | 1.00 |
| ema_adx27_atr2p5_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx27_atr2p5_age2 | full | BTCUSDT | 24 | 1 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 95.8% | 1.00 |
| ema_adx27_atr2p5_age2 | dev | XAUTUSDT | 10 | 1 | 9 | 9 | 9 | 0 | 0 | **100.0%** | 0.0% | 90.0% | 1.00 |
| ema_adx27_atr2p5_age2 | val | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx27_atr2p5_age2 | full | XAUTUSDT | 14 | 1 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 92.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx27_atr2p5_age2 | BTCUSDT | ema_trend | 24 | 1 | 0 | 23 | 100.0% | 23 | 43.5% | 1.514 | 6.671 | 5.157 | 1.43 | 1.10 |
| ema_adx27_atr2p5_age2 | XAUTUSDT | ema_trend | 14 | 1 | 0 | 13 | 100.0% | 13 | 38.5% | -3.386 | 1.593 | 4.980 | 1.12 | 0.70 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 15728, 'macro_filter': 1287, 'micro_adx_low': 326, 'risk_gate': 4, 'rr_net_failed': 4, 'trend_ema_filter': 4}, 'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 239, 'risk_gate': 12, 'rr_net_failed': 12, 'trend_ema_filter': 6}}

## Variant `ema_adx29_atr2p5_age2`

neighborhood: ADX 29

- strategy: `ema_trend`; strategy_hash: `1de34795d72c`

- BTCUSDT [full] decisions=17373 enter=17 timeout=0 busy=1 closed=16 win=31.2% netR=-4.295 grossR=-1.134 feeR=3.161 avgR=-0.268 maxDD=-7.72 TP/SL=5/11
- BTCUSDT [dev] decisions=14304 enter=14 timeout=0 busy=1 closed=13 win=30.8% netR=-3.914 grossR=-1.109 feeR=2.804 avgR=-0.301 maxDD=-7.34 TP/SL=4/9
- BTCUSDT [val] decisions=3069 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.382 grossR=-0.025 feeR=0.357 avgR=-0.127 maxDD=-2.17 TP/SL=1/2
- XAUTUSDT [full] decisions=12161 enter=10 timeout=0 busy=1 closed=9 win=44.4% netR=-0.812 grossR=2.698 feeR=3.510 avgR=-0.090 maxDD=-4.08 TP/SL=4/5
- XAUTUSDT [dev] decisions=9092 enter=7 timeout=0 busy=1 closed=6 win=50.0% netR=0.572 grossR=2.802 feeR=2.230 avgR=0.095 maxDD=-2.85 TP/SL=3/3
- XAUTUSDT [val] decisions=3069 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-1.384 grossR=-0.104 feeR=1.280 avgR=-0.461 maxDD=-1.49 TP/SL=1/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx29_atr2p5_age2 | dev | BTCUSDT | 13 | 30.8% | -3.914 | -0.301 | -1.109 | 2.804 | 0.22 | 1.74 | -1.21 | 1.44 | 0.64 | -1.50 | 4 | -7.34 | 4/9 |
| ema_adx29_atr2p5_age2 | val | BTCUSDT | 3 | 33.3% | -0.382 | -0.127 | -0.025 | 0.357 | 0.12 | 1.79 | -1.08 | 1.65 | 0.82 | -1.11 | 2 | -2.17 | 1/2 |
| ema_adx29_atr2p5_age2 | full | BTCUSDT | 16 | 31.2% | -4.295 | -0.268 | -1.134 | 3.161 | 0.20 | 1.75 | -1.19 | 1.48 | 0.67 | -1.50 | 4 | -7.72 | 5/11 |
| ema_adx29_atr2p5_age2 | dev | XAUTUSDT | 6 | 50.0% | 0.572 | 0.095 | 2.802 | 2.230 | 0.37 | 1.61 | -1.42 | 1.13 | 1.13 | -1.47 | 2 | -2.85 | 3/3 |
| ema_adx29_atr2p5_age2 | val | XAUTUSDT | 3 | 33.3% | -1.384 | -0.461 | -0.104 | 1.280 | 0.43 | 1.49 | -1.44 | 1.04 | 0.52 | -1.49 | 1 | -1.49 | 1/2 |
| ema_adx29_atr2p5_age2 | full | XAUTUSDT | 9 | 44.4% | -0.812 | -0.090 | 2.698 | 3.510 | 0.39 | 1.58 | -1.43 | 1.11 | 0.89 | -1.49 | 2 | -4.08 | 4/5 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx29_atr2p5_age2 | dev | BTCUSDT | 14 | 1 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 92.9% | 1.00 |
| ema_adx29_atr2p5_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx29_atr2p5_age2 | full | BTCUSDT | 17 | 1 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 94.1% | 1.00 |
| ema_adx29_atr2p5_age2 | dev | XAUTUSDT | 7 | 1 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |
| ema_adx29_atr2p5_age2 | val | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx29_atr2p5_age2 | full | XAUTUSDT | 10 | 1 | 9 | 9 | 9 | 0 | 0 | **100.0%** | 0.0% | 90.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx29_atr2p5_age2 | BTCUSDT | ema_trend | 17 | 1 | 0 | 16 | 100.0% | 16 | 31.2% | -4.295 | -1.134 | 3.161 | 1.48 | 0.67 |
| ema_adx29_atr2p5_age2 | XAUTUSDT | ema_trend | 10 | 1 | 0 | 9 | 100.0% | 9 | 44.4% | -0.812 | 2.698 | 3.510 | 1.11 | 0.89 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 15728, 'macro_filter': 1287, 'micro_adx_low': 334, 'trend_ema_filter': 4, 'risk_gate': 3, 'rr_net_failed': 3}, 'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 250, 'trend_ema_filter': 6, 'risk_gate': 5, 'rr_net_failed': 5}}

## Variant `ema_adx28_atr2p25_age2`

neighborhood: ATR 2.25

- strategy: `ema_trend`; strategy_hash: `6c9bbb088c42`

- BTCUSDT [full] decisions=17373 enter=22 timeout=0 busy=1 closed=21 win=28.6% netR=-8.434 grossR=-3.228 feeR=5.206 avgR=-0.402 maxDD=-11.80 TP/SL=6/15
- BTCUSDT [dev] decisions=14304 enter=19 timeout=0 busy=1 closed=18 win=27.8% netR=-8.011 grossR=-3.201 feeR=4.810 avgR=-0.445 maxDD=-11.69 TP/SL=5/13
- BTCUSDT [val] decisions=3069 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.424 grossR=-0.028 feeR=0.396 avgR=-0.141 maxDD=-2.19 TP/SL=1/2
- XAUTUSDT [full] decisions=12161 enter=11 timeout=0 busy=0 closed=11 win=54.5% netR=1.549 grossR=6.429 feeR=4.880 avgR=0.141 maxDD=-2.99 TP/SL=6/5
- XAUTUSDT [dev] decisions=9092 enter=7 timeout=0 busy=0 closed=7 win=57.1% netR=1.640 grossR=4.659 feeR=3.019 avgR=0.234 maxDD=-2.94 TP/SL=4/3
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=-0.091 grossR=1.770 feeR=1.861 avgR=-0.023 maxDD=-1.54 TP/SL=2/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p25_age2 | dev | BTCUSDT | 18 | 27.8% | -8.011 | -0.445 | -3.201 | 4.810 | 0.27 | 1.65 | -1.25 | 1.32 | 0.51 | -1.56 | 7 | -11.69 | 5/13 |
| ema_adx28_atr2p25_age2 | val | BTCUSDT | 3 | 33.3% | -0.424 | -0.141 | -0.028 | 0.396 | 0.13 | 1.76 | -1.09 | 1.61 | 0.81 | -1.12 | 2 | -2.19 | 1/2 |
| ema_adx28_atr2p25_age2 | full | BTCUSDT | 21 | 28.6% | -8.434 | -0.402 | -3.228 | 5.206 | 0.25 | 1.66 | -1.23 | 1.36 | 0.54 | -1.56 | 7 | -11.80 | 6/15 |
| ema_adx28_atr2p25_age2 | dev | XAUTUSDT | 7 | 57.1% | 1.640 | 0.234 | 4.659 | 3.019 | 0.43 | 1.51 | -1.46 | 1.03 | 1.37 | -1.52 | 2 | -2.94 | 4/3 |
| ema_adx28_atr2p25_age2 | val | XAUTUSDT | 4 | 50.0% | -0.091 | -0.023 | 1.770 | 1.861 | 0.47 | 1.44 | -1.48 | 0.97 | 0.97 | -1.54 | 1 | -1.54 | 2/2 |
| ema_adx28_atr2p25_age2 | full | XAUTUSDT | 11 | 54.5% | 1.549 | 0.141 | 6.429 | 4.880 | 0.44 | 1.48 | -1.47 | 1.01 | 1.21 | -1.54 | 2 | -2.99 | 6/5 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p25_age2 | dev | BTCUSDT | 19 | 1 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 94.7% | 1.00 |
| ema_adx28_atr2p25_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p25_age2 | full | BTCUSDT | 22 | 1 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 95.5% | 1.00 |
| ema_adx28_atr2p25_age2 | dev | XAUTUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p25_age2 | val | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p25_age2 | full | XAUTUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p25_age2 | BTCUSDT | ema_trend | 22 | 1 | 0 | 21 | 100.0% | 21 | 28.6% | -8.434 | -3.228 | 5.206 | 1.36 | 0.54 |
| ema_adx28_atr2p25_age2 | XAUTUSDT | ema_trend | 11 | 0 | 0 | 11 | 100.0% | 11 | 54.5% | 1.549 | 6.429 | 4.880 | 1.01 | 1.21 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 15728, 'macro_filter': 1287, 'micro_adx_low': 329, 'trend_ema_filter': 4, 'risk_gate': 3, 'rr_net_failed': 3}, 'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 243, 'risk_gate': 11, 'rr_net_failed': 11, 'trend_ema_filter': 6}}

## Variant `ema_adx28_atr2p75_age2`

neighborhood: ATR 2.75

- strategy: `ema_trend`; strategy_hash: `5d5ea0f2b03c`

- BTCUSDT [full] decisions=17373 enter=22 timeout=0 busy=1 closed=21 win=42.9% netR=1.452 grossR=5.728 feeR=4.276 avgR=0.069 maxDD=-5.10 TP/SL=9/12
- BTCUSDT [dev] decisions=14304 enter=19 timeout=0 busy=1 closed=18 win=44.4% netR=1.800 grossR=5.751 feeR=3.951 avgR=0.100 maxDD=-5.10 TP/SL=8/10
- BTCUSDT [val] decisions=3069 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.347 grossR=-0.023 feeR=0.325 avgR=-0.116 maxDD=-2.15 TP/SL=1/2
- XAUTUSDT [full] decisions=12161 enter=12 timeout=0 busy=1 closed=11 win=36.4% netR=-3.502 grossR=0.714 feeR=4.217 avgR=-0.318 maxDD=-5.22 TP/SL=4/7
- XAUTUSDT [dev] decisions=9092 enter=8 timeout=0 busy=1 closed=7 win=28.6% netR=-3.773 grossR=-1.095 feeR=2.677 avgR=-0.539 maxDD=-4.09 TP/SL=2/5
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=0.270 grossR=1.810 feeR=1.539 avgR=0.068 maxDD=-1.44 TP/SL=2/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p75_age2 | dev | BTCUSDT | 18 | 44.4% | 1.800 | 0.100 | 5.751 | 3.951 | 0.22 | 1.72 | -1.20 | 1.44 | 1.15 | -1.46 | 4 | -5.10 | 8/10 |
| ema_adx28_atr2p75_age2 | val | BTCUSDT | 3 | 33.3% | -0.347 | -0.116 | -0.023 | 0.325 | 0.11 | 1.81 | -1.08 | 1.68 | 0.84 | -1.10 | 2 | -2.15 | 1/2 |
| ema_adx28_atr2p75_age2 | full | BTCUSDT | 21 | 42.9% | 1.452 | 0.069 | 5.728 | 4.276 | 0.20 | 1.73 | -1.18 | 1.47 | 1.10 | -1.46 | 4 | -5.10 | 9/12 |
| ema_adx28_atr2p75_age2 | dev | XAUTUSDT | 7 | 28.6% | -3.773 | -0.539 | -1.095 | 2.677 | 0.38 | 1.68 | -1.43 | 1.18 | 0.47 | -1.64 | 2 | -4.09 | 2/5 |
| ema_adx28_atr2p75_age2 | val | XAUTUSDT | 4 | 50.0% | 0.270 | 0.068 | 1.810 | 1.539 | 0.38 | 1.53 | -1.40 | 1.10 | 1.10 | -1.44 | 1 | -1.44 | 2/2 |
| ema_adx28_atr2p75_age2 | full | XAUTUSDT | 11 | 36.4% | -3.502 | -0.318 | 0.714 | 4.217 | 0.38 | 1.61 | -1.42 | 1.13 | 0.65 | -1.64 | 2 | -5.22 | 4/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p75_age2 | dev | BTCUSDT | 19 | 1 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 94.7% | 1.00 |
| ema_adx28_atr2p75_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p75_age2 | full | BTCUSDT | 22 | 1 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 95.5% | 1.00 |
| ema_adx28_atr2p75_age2 | dev | XAUTUSDT | 8 | 1 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 87.5% | 1.00 |
| ema_adx28_atr2p75_age2 | val | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p75_age2 | full | XAUTUSDT | 12 | 1 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 91.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p75_age2 | BTCUSDT | ema_trend | 22 | 1 | 0 | 21 | 100.0% | 21 | 42.9% | 1.452 | 5.728 | 4.276 | 1.47 | 1.10 |
| ema_adx28_atr2p75_age2 | XAUTUSDT | ema_trend | 12 | 1 | 0 | 11 | 100.0% | 11 | 36.4% | -3.502 | 0.714 | 4.217 | 1.13 | 0.65 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 15728, 'macro_filter': 1287, 'micro_adx_low': 329, 'trend_ema_filter': 4, 'risk_gate': 3, 'rr_net_failed': 3}, 'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 243, 'risk_gate': 10, 'rr_net_failed': 10, 'trend_ema_filter': 6}}

