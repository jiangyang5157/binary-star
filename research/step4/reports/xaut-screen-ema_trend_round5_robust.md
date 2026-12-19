# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round5_robust.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=8.3s.

## Variant `ema_adx28_atr2p5_age2`

reference candidate (control)

- strategy: `ema_trend`; strategy_hash: `83b0190b583e`

- XAUTUSDT [full] decisions=12161 enter=11 timeout=0 busy=1 closed=10 win=50.0% netR=0.679 grossR=4.593 feeR=3.915 avgR=0.068 maxDD=-4.08 TP/SL=5/5
- XAUTUSDT [dev] decisions=9092 enter=7 timeout=0 busy=1 closed=6 win=50.0% netR=0.572 grossR=2.802 feeR=2.230 avgR=0.095 maxDD=-2.85 TP/SL=3/3
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=0.107 grossR=1.792 feeR=1.685 avgR=0.027 maxDD=-1.49 TP/SL=2/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=11 timeout=0 busy=1 closed=10 win=50.0% netR=0.679 grossR=4.593 feeR=3.915 avgR=0.068 maxDD=-4.08 TP/SL=5/5

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age2 | dev | XAUTUSDT | 6 | 50.0% | 0.572 | 0.095 | 2.802 | 2.230 | 0.37 | 1.61 | -1.42 | 1.13 | 1.13 | -1.47 | 2 | -2.85 | 3/3 |
| ema_adx28_atr2p5_age2 | val | XAUTUSDT | 4 | 50.0% | 0.107 | 0.027 | 1.792 | 1.685 | 0.42 | 1.49 | -1.44 | 1.04 | 1.04 | -1.49 | 1 | -1.49 | 2/2 |
| ema_adx28_atr2p5_age2 | full | XAUTUSDT | 10 | 50.0% | 0.679 | 0.068 | 4.593 | 3.915 | 0.39 | 1.56 | -1.43 | 1.10 | 1.10 | -1.49 | 2 | -4.08 | 5/5 |
| ema_adx28_atr2p5_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_atr2p5_age2 | new | XAUTUSDT | 10 | 50.0% | 0.679 | 0.068 | 4.593 | 3.915 | 0.39 | 1.56 | -1.43 | 1.10 | 1.10 | -1.49 | 2 | -4.08 | 5/5 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age2 | dev | XAUTUSDT | 7 | 1 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |
| ema_adx28_atr2p5_age2 | val | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | full | XAUTUSDT | 11 | 1 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |
| ema_adx28_atr2p5_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_atr2p5_age2 | new | XAUTUSDT | 11 | 1 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age2 | XAUTUSDT | ema_trend | 11 | 1 | 0 | 10 | 100.0% | 10 | 50.0% | 0.679 | 4.593 | 3.915 | 1.10 | 1.10 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 243, 'risk_gate': 11, 'rr_net_failed': 11, 'trend_ema_filter': 6}}

## Variant `ema_adx28_atr2p5_age1`

neighborhood: age 1

- strategy: `ema_trend`; strategy_hash: `c9a9c7e9f5a2`

- XAUTUSDT [full] decisions=12161 enter=6 timeout=0 busy=0 closed=6 win=66.7% netR=3.103 grossR=5.588 feeR=2.485 avgR=0.517 maxDD=-1.41 TP/SL=4/2
- XAUTUSDT [dev] decisions=9092 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=0.124 grossR=1.796 feeR=1.673 avgR=0.031 maxDD=-1.41 TP/SL=2/2
- XAUTUSDT [val] decisions=3069 enter=2 timeout=0 busy=0 closed=2 win=100.0% netR=2.980 grossR=3.792 feeR=0.812 avgR=1.490 maxDD=0.00 TP/SL=2/0
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=6 timeout=0 busy=0 closed=6 win=66.7% netR=3.103 grossR=5.588 feeR=2.485 avgR=0.517 maxDD=-1.41 TP/SL=4/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age1 | dev | XAUTUSDT | 4 | 50.0% | 0.124 | 0.031 | 1.796 | 1.673 | 0.42 | 1.46 | -1.40 | 1.04 | 1.04 | -1.41 | 1 | -1.41 | 2/2 |
| ema_adx28_atr2p5_age1 | val | XAUTUSDT | 2 | 100.0% | 2.980 | 1.490 | 3.792 | 0.812 | 0.41 | 1.49 | — | — | — | 1.49 | 0 | 0.00 | 2/0 |
| ema_adx28_atr2p5_age1 | full | XAUTUSDT | 6 | 66.7% | 3.103 | 0.517 | 5.588 | 2.485 | 0.41 | 1.47 | -1.40 | 1.06 | 2.11 | -1.41 | 1 | -1.41 | 4/2 |
| ema_adx28_atr2p5_age1 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_atr2p5_age1 | new | XAUTUSDT | 6 | 66.7% | 3.103 | 0.517 | 5.588 | 2.485 | 0.41 | 1.47 | -1.40 | 1.06 | 2.11 | -1.41 | 1 | -1.41 | 4/2 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age1 | dev | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | full | XAUTUSDT | 6 | 0 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age1 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_atr2p5_age1 | new | XAUTUSDT | 6 | 0 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age1 | XAUTUSDT | ema_trend | 6 | 0 | 0 | 6 | 100.0% | 6 | 66.7% | 3.103 | 5.588 | 2.485 | 1.06 | 2.11 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11515, 'macro_filter': 510, 'micro_adx_low': 124, 'risk_gate': 4, 'rr_net_failed': 4, 'trend_ema_filter': 2}}

## Variant `ema_adx28_atr2p5_age3`

neighborhood: age 3

- strategy: `ema_trend`; strategy_hash: `d337c80d7f09`

- XAUTUSDT [full] decisions=12161 enter=15 timeout=0 busy=4 closed=11 win=45.5% netR=-0.723 grossR=3.593 feeR=4.316 avgR=-0.066 maxDD=-4.08 TP/SL=5/6
- XAUTUSDT [dev] decisions=9092 enter=10 timeout=0 busy=3 closed=7 win=42.9% netR=-0.829 grossR=1.802 feeR=2.631 avgR=-0.118 maxDD=-2.85 TP/SL=3/4
- XAUTUSDT [val] decisions=3069 enter=5 timeout=0 busy=1 closed=4 win=50.0% netR=0.107 grossR=1.792 feeR=1.685 avgR=0.027 maxDD=-1.49 TP/SL=2/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=15 timeout=0 busy=4 closed=11 win=45.5% netR=-0.723 grossR=3.593 feeR=4.316 avgR=-0.066 maxDD=-4.08 TP/SL=5/6

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age3 | dev | XAUTUSDT | 7 | 42.9% | -0.829 | -0.118 | 1.802 | 2.631 | 0.38 | 1.61 | -1.42 | 1.14 | 0.85 | -1.47 | 2 | -2.85 | 3/4 |
| ema_adx28_atr2p5_age3 | val | XAUTUSDT | 4 | 50.0% | 0.107 | 0.027 | 1.792 | 1.685 | 0.42 | 1.49 | -1.44 | 1.04 | 1.04 | -1.49 | 1 | -1.49 | 2/2 |
| ema_adx28_atr2p5_age3 | full | XAUTUSDT | 11 | 45.5% | -0.723 | -0.066 | 3.593 | 4.316 | 0.39 | 1.56 | -1.42 | 1.10 | 0.92 | -1.49 | 2 | -4.08 | 5/6 |
| ema_adx28_atr2p5_age3 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_atr2p5_age3 | new | XAUTUSDT | 11 | 45.5% | -0.723 | -0.066 | 3.593 | 4.316 | 0.39 | 1.56 | -1.42 | 1.10 | 0.92 | -1.49 | 2 | -4.08 | 5/6 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age3 | dev | XAUTUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |
| ema_adx28_atr2p5_age3 | val | XAUTUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_adx28_atr2p5_age3 | full | XAUTUSDT | 15 | 4 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 73.3% | 1.00 |
| ema_adx28_atr2p5_age3 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_atr2p5_age3 | new | XAUTUSDT | 15 | 4 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 73.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age3 | XAUTUSDT | ema_trend | 15 | 4 | 0 | 11 | 100.0% | 11 | 45.5% | -0.723 | 3.593 | 4.316 | 1.10 | 0.92 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10417, 'macro_filter': 1351, 'micro_adx_low': 352, 'risk_gate': 16, 'rr_net_failed': 16, 'trend_ema_filter': 10}}

## Variant `ema_adx27_atr2p5_age2`

neighborhood: ADX 27

- strategy: `ema_trend`; strategy_hash: `78b019b363b5`

- XAUTUSDT [full] decisions=12161 enter=14 timeout=0 busy=1 closed=13 win=38.5% netR=-3.386 grossR=1.593 feeR=4.980 avgR=-0.260 maxDD=-6.80 TP/SL=5/8
- XAUTUSDT [dev] decisions=9092 enter=10 timeout=0 busy=1 closed=9 win=33.3% netR=-3.493 grossR=-0.198 feeR=3.295 avgR=-0.388 maxDD=-5.32 TP/SL=3/6
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=0.107 grossR=1.792 feeR=1.685 avgR=0.027 maxDD=-1.49 TP/SL=2/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=14 timeout=0 busy=1 closed=13 win=38.5% netR=-3.386 grossR=1.593 feeR=4.980 avgR=-0.260 maxDD=-6.80 TP/SL=5/8

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx27_atr2p5_age2 | dev | XAUTUSDT | 9 | 33.3% | -3.493 | -0.388 | -0.198 | 3.295 | 0.37 | 1.61 | -1.39 | 1.16 | 0.58 | -1.54 | 3 | -5.32 | 3/6 |
| ema_adx27_atr2p5_age2 | val | XAUTUSDT | 4 | 50.0% | 0.107 | 0.027 | 1.792 | 1.685 | 0.42 | 1.49 | -1.44 | 1.04 | 1.04 | -1.49 | 1 | -1.49 | 2/2 |
| ema_adx27_atr2p5_age2 | full | XAUTUSDT | 13 | 38.5% | -3.386 | -0.260 | 1.593 | 4.980 | 0.38 | 1.56 | -1.40 | 1.12 | 0.70 | -1.54 | 3 | -6.80 | 5/8 |
| ema_adx27_atr2p5_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx27_atr2p5_age2 | new | XAUTUSDT | 13 | 38.5% | -3.386 | -0.260 | 1.593 | 4.980 | 0.38 | 1.56 | -1.40 | 1.12 | 0.70 | -1.54 | 3 | -6.80 | 5/8 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx27_atr2p5_age2 | dev | XAUTUSDT | 10 | 1 | 9 | 9 | 9 | 0 | 0 | **100.0%** | 0.0% | 90.0% | 1.00 |
| ema_adx27_atr2p5_age2 | val | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx27_atr2p5_age2 | full | XAUTUSDT | 14 | 1 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 92.9% | 1.00 |
| ema_adx27_atr2p5_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx27_atr2p5_age2 | new | XAUTUSDT | 14 | 1 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 92.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx27_atr2p5_age2 | XAUTUSDT | ema_trend | 14 | 1 | 0 | 13 | 100.0% | 13 | 38.5% | -3.386 | 1.593 | 4.980 | 1.12 | 0.70 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 239, 'risk_gate': 12, 'rr_net_failed': 12, 'trend_ema_filter': 6}}

## Variant `ema_adx29_atr2p5_age2`

neighborhood: ADX 29

- strategy: `ema_trend`; strategy_hash: `1de34795d72c`

- XAUTUSDT [full] decisions=12161 enter=10 timeout=0 busy=1 closed=9 win=44.4% netR=-0.812 grossR=2.698 feeR=3.510 avgR=-0.090 maxDD=-4.08 TP/SL=4/5
- XAUTUSDT [dev] decisions=9092 enter=7 timeout=0 busy=1 closed=6 win=50.0% netR=0.572 grossR=2.802 feeR=2.230 avgR=0.095 maxDD=-2.85 TP/SL=3/3
- XAUTUSDT [val] decisions=3069 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-1.384 grossR=-0.104 feeR=1.280 avgR=-0.461 maxDD=-1.49 TP/SL=1/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=10 timeout=0 busy=1 closed=9 win=44.4% netR=-0.812 grossR=2.698 feeR=3.510 avgR=-0.090 maxDD=-4.08 TP/SL=4/5

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx29_atr2p5_age2 | dev | XAUTUSDT | 6 | 50.0% | 0.572 | 0.095 | 2.802 | 2.230 | 0.37 | 1.61 | -1.42 | 1.13 | 1.13 | -1.47 | 2 | -2.85 | 3/3 |
| ema_adx29_atr2p5_age2 | val | XAUTUSDT | 3 | 33.3% | -1.384 | -0.461 | -0.104 | 1.280 | 0.43 | 1.49 | -1.44 | 1.04 | 0.52 | -1.49 | 1 | -1.49 | 1/2 |
| ema_adx29_atr2p5_age2 | full | XAUTUSDT | 9 | 44.4% | -0.812 | -0.090 | 2.698 | 3.510 | 0.39 | 1.58 | -1.43 | 1.11 | 0.89 | -1.49 | 2 | -4.08 | 4/5 |
| ema_adx29_atr2p5_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx29_atr2p5_age2 | new | XAUTUSDT | 9 | 44.4% | -0.812 | -0.090 | 2.698 | 3.510 | 0.39 | 1.58 | -1.43 | 1.11 | 0.89 | -1.49 | 2 | -4.08 | 4/5 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx29_atr2p5_age2 | dev | XAUTUSDT | 7 | 1 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |
| ema_adx29_atr2p5_age2 | val | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx29_atr2p5_age2 | full | XAUTUSDT | 10 | 1 | 9 | 9 | 9 | 0 | 0 | **100.0%** | 0.0% | 90.0% | 1.00 |
| ema_adx29_atr2p5_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx29_atr2p5_age2 | new | XAUTUSDT | 10 | 1 | 9 | 9 | 9 | 0 | 0 | **100.0%** | 0.0% | 90.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx29_atr2p5_age2 | XAUTUSDT | ema_trend | 10 | 1 | 0 | 9 | 100.0% | 9 | 44.4% | -0.812 | 2.698 | 3.510 | 1.11 | 0.89 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 250, 'trend_ema_filter': 6, 'risk_gate': 5, 'rr_net_failed': 5}}

## Variant `ema_adx28_atr2p25_age2`

neighborhood: ATR 2.25

- strategy: `ema_trend`; strategy_hash: `6c9bbb088c42`

- XAUTUSDT [full] decisions=12161 enter=11 timeout=0 busy=0 closed=11 win=54.5% netR=1.549 grossR=6.429 feeR=4.880 avgR=0.141 maxDD=-2.99 TP/SL=6/5
- XAUTUSDT [dev] decisions=9092 enter=7 timeout=0 busy=0 closed=7 win=57.1% netR=1.640 grossR=4.659 feeR=3.019 avgR=0.234 maxDD=-2.94 TP/SL=4/3
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=-0.091 grossR=1.770 feeR=1.861 avgR=-0.023 maxDD=-1.54 TP/SL=2/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=11 timeout=0 busy=0 closed=11 win=54.5% netR=1.549 grossR=6.429 feeR=4.880 avgR=0.141 maxDD=-2.99 TP/SL=6/5

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p25_age2 | dev | XAUTUSDT | 7 | 57.1% | 1.640 | 0.234 | 4.659 | 3.019 | 0.43 | 1.51 | -1.46 | 1.03 | 1.37 | -1.52 | 2 | -2.94 | 4/3 |
| ema_adx28_atr2p25_age2 | val | XAUTUSDT | 4 | 50.0% | -0.091 | -0.023 | 1.770 | 1.861 | 0.47 | 1.44 | -1.48 | 0.97 | 0.97 | -1.54 | 1 | -1.54 | 2/2 |
| ema_adx28_atr2p25_age2 | full | XAUTUSDT | 11 | 54.5% | 1.549 | 0.141 | 6.429 | 4.880 | 0.44 | 1.48 | -1.47 | 1.01 | 1.21 | -1.54 | 2 | -2.99 | 6/5 |
| ema_adx28_atr2p25_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_atr2p25_age2 | new | XAUTUSDT | 11 | 54.5% | 1.549 | 0.141 | 6.429 | 4.880 | 0.44 | 1.48 | -1.47 | 1.01 | 1.21 | -1.54 | 2 | -2.99 | 6/5 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p25_age2 | dev | XAUTUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p25_age2 | val | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p25_age2 | full | XAUTUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p25_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_atr2p25_age2 | new | XAUTUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p25_age2 | XAUTUSDT | ema_trend | 11 | 0 | 0 | 11 | 100.0% | 11 | 54.5% | 1.549 | 6.429 | 4.880 | 1.01 | 1.21 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 243, 'risk_gate': 11, 'rr_net_failed': 11, 'trend_ema_filter': 6}}

## Variant `ema_adx28_atr2p75_age2`

neighborhood: ATR 2.75

- strategy: `ema_trend`; strategy_hash: `5d5ea0f2b03c`

- XAUTUSDT [full] decisions=12161 enter=12 timeout=0 busy=1 closed=11 win=36.4% netR=-3.502 grossR=0.714 feeR=4.217 avgR=-0.318 maxDD=-5.22 TP/SL=4/7
- XAUTUSDT [dev] decisions=9092 enter=8 timeout=0 busy=1 closed=7 win=28.6% netR=-3.773 grossR=-1.095 feeR=2.677 avgR=-0.539 maxDD=-4.09 TP/SL=2/5
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=0.270 grossR=1.810 feeR=1.539 avgR=0.068 maxDD=-1.44 TP/SL=2/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=12 timeout=0 busy=1 closed=11 win=36.4% netR=-3.502 grossR=0.714 feeR=4.217 avgR=-0.318 maxDD=-5.22 TP/SL=4/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p75_age2 | dev | XAUTUSDT | 7 | 28.6% | -3.773 | -0.539 | -1.095 | 2.677 | 0.38 | 1.68 | -1.43 | 1.18 | 0.47 | -1.64 | 2 | -4.09 | 2/5 |
| ema_adx28_atr2p75_age2 | val | XAUTUSDT | 4 | 50.0% | 0.270 | 0.068 | 1.810 | 1.539 | 0.38 | 1.53 | -1.40 | 1.10 | 1.10 | -1.44 | 1 | -1.44 | 2/2 |
| ema_adx28_atr2p75_age2 | full | XAUTUSDT | 11 | 36.4% | -3.502 | -0.318 | 0.714 | 4.217 | 0.38 | 1.61 | -1.42 | 1.13 | 0.65 | -1.64 | 2 | -5.22 | 4/7 |
| ema_adx28_atr2p75_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_atr2p75_age2 | new | XAUTUSDT | 11 | 36.4% | -3.502 | -0.318 | 0.714 | 4.217 | 0.38 | 1.61 | -1.42 | 1.13 | 0.65 | -1.64 | 2 | -5.22 | 4/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p75_age2 | dev | XAUTUSDT | 8 | 1 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 87.5% | 1.00 |
| ema_adx28_atr2p75_age2 | val | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p75_age2 | full | XAUTUSDT | 12 | 1 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 91.7% | 1.00 |
| ema_adx28_atr2p75_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_atr2p75_age2 | new | XAUTUSDT | 12 | 1 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 91.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p75_age2 | XAUTUSDT | ema_trend | 12 | 1 | 0 | 11 | 100.0% | 11 | 36.4% | -3.502 | 0.714 | 4.217 | 1.13 | 0.65 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 243, 'risk_gate': 10, 'rr_net_failed': 10, 'trend_ema_filter': 6}}

