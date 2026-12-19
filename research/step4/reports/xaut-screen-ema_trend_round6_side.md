# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round6_side.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=6.6s.

## Variant `ema_age2_long`

age2 + allow_side=long (exploratory side ablation)

- strategy: `ema_trend`; strategy_hash: `0b33b8e3a1b7`

- XAUTUSDT [full] decisions=12161 enter=5 timeout=0 busy=1 closed=4 win=25.0% netR=-2.680 grossR=-1.060 feeR=1.620 avgR=-0.670 maxDD=-2.87 TP/SL=1/3
- XAUTUSDT [dev] decisions=9092 enter=3 timeout=0 busy=1 closed=2 win=50.0% netR=0.193 grossR=0.940 feeR=0.747 avgR=0.097 maxDD=-1.47 TP/SL=1/1
- XAUTUSDT [val] decisions=3069 enter=2 timeout=0 busy=0 closed=2 win=0.0% netR=-2.873 grossR=-2.000 feeR=0.873 avgR=-1.436 maxDD=-2.87 TP/SL=0/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=5 timeout=0 busy=1 closed=4 win=25.0% netR=-2.680 grossR=-1.060 feeR=1.620 avgR=-0.670 maxDD=-2.87 TP/SL=1/3

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_age2_long | dev | XAUTUSDT | 2 | 50.0% | 0.193 | 0.097 | 0.940 | 0.747 | 0.37 | 1.66 | -1.47 | 1.13 | 1.13 | -1.47 | 1 | -1.47 | 1/1 |
| ema_age2_long | val | XAUTUSDT | 2 | 0.0% | -2.873 | -1.436 | -2.000 | 0.873 | 0.44 | — | -1.44 | — | 0.00 | -1.49 | 2 | -2.87 | 0/2 |
| ema_age2_long | full | XAUTUSDT | 4 | 25.0% | -2.680 | -0.670 | -1.060 | 1.620 | 0.40 | 1.66 | -1.45 | 1.15 | 0.38 | -1.49 | 2 | -2.87 | 1/3 |
| ema_age2_long | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_age2_long | new | XAUTUSDT | 4 | 25.0% | -2.680 | -0.670 | -1.060 | 1.620 | 0.40 | 1.66 | -1.45 | 1.15 | 0.38 | -1.49 | 2 | -2.87 | 1/3 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_age2_long | dev | XAUTUSDT | 3 | 1 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| ema_age2_long | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_age2_long | full | XAUTUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_age2_long | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_age2_long | new | XAUTUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_age2_long | XAUTUSDT | ema_trend | 5 | 1 | 0 | 4 | 100.0% | 4 | 25.0% | -2.680 | -1.060 | 1.620 | 1.15 | 0.38 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10972, 'side_filter': 599, 'macro_filter': 486, 'micro_adx_low': 89, 'risk_gate': 6, 'rr_net_failed': 6, 'trend_ema_filter': 4}}

## Variant `ema_age2_short`

age2 + allow_side=short

- strategy: `ema_trend`; strategy_hash: `45dd335d4480`

- XAUTUSDT [full] decisions=12161 enter=6 timeout=0 busy=0 closed=6 win=66.7% netR=3.358 grossR=5.653 feeR=2.295 avgR=0.560 maxDD=-2.79 TP/SL=4/2
- XAUTUSDT [dev] decisions=9092 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=0.379 grossR=1.862 feeR=1.483 avgR=0.095 maxDD=-2.79 TP/SL=2/2
- XAUTUSDT [val] decisions=3069 enter=2 timeout=0 busy=0 closed=2 win=100.0% netR=2.980 grossR=3.792 feeR=0.812 avgR=1.490 maxDD=0.00 TP/SL=2/0
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=6 timeout=0 busy=0 closed=6 win=66.7% netR=3.358 grossR=5.653 feeR=2.295 avgR=0.560 maxDD=-2.79 TP/SL=4/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_age2_short | dev | XAUTUSDT | 4 | 50.0% | 0.379 | 0.095 | 1.862 | 1.483 | 0.37 | 1.59 | -1.40 | 1.14 | 1.14 | -1.41 | 2 | -2.79 | 2/2 |
| ema_age2_short | val | XAUTUSDT | 2 | 100.0% | 2.980 | 1.490 | 3.792 | 0.812 | 0.41 | 1.49 | — | — | — | 1.49 | 0 | 0.00 | 2/0 |
| ema_age2_short | full | XAUTUSDT | 6 | 66.7% | 3.358 | 0.560 | 5.653 | 2.295 | 0.38 | 1.54 | -1.40 | 1.10 | 2.20 | -1.41 | 2 | -2.79 | 4/2 |
| ema_age2_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_age2_short | new | XAUTUSDT | 6 | 66.7% | 3.358 | 0.560 | 5.653 | 2.295 | 0.38 | 1.54 | -1.40 | 1.10 | 2.20 | -1.41 | 2 | -2.79 | 4/2 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_age2_short | dev | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_age2_short | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_age2_short | full | XAUTUSDT | 6 | 0 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_age2_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_age2_short | new | XAUTUSDT | 6 | 0 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_age2_short | XAUTUSDT | ema_trend | 6 | 0 | 0 | 6 | 100.0% | 6 | 66.7% | 3.358 | 5.653 | 2.295 | 1.10 | 2.20 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10972, 'side_filter': 590, 'macro_filter': 432, 'micro_adx_low': 154, 'risk_gate': 5, 'rr_net_failed': 5, 'trend_ema_filter': 2}}

## Variant `ema_wide_long_age4`

exploratory: long-only, age<=4, ADX28, ATR2.5

- strategy: `ema_trend`; strategy_hash: `7379003c54a7`

- XAUTUSDT [full] decisions=12161 enter=10 timeout=0 busy=3 closed=7 win=14.3% netR=-7.100 grossR=-4.060 feeR=3.040 avgR=-1.014 maxDD=-7.10 TP/SL=1/6
- XAUTUSDT [dev] decisions=9092 enter=6 timeout=0 busy=1 closed=5 win=20.0% netR=-4.289 grossR=-2.060 feeR=2.229 avgR=-0.858 maxDD=-5.95 TP/SL=1/4
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=2 closed=2 win=0.0% netR=-2.810 grossR=-2.000 feeR=0.810 avgR=-1.405 maxDD=-2.81 TP/SL=0/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=10 timeout=0 busy=3 closed=7 win=14.3% netR=-7.100 grossR=-4.060 feeR=3.040 avgR=-1.014 maxDD=-7.10 TP/SL=1/6

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_wide_long_age4 | dev | XAUTUSDT | 5 | 20.0% | -4.289 | -0.858 | -2.060 | 2.229 | 0.45 | 1.66 | -1.49 | 1.12 | 0.28 | -1.60 | 4 | -5.95 | 1/4 |
| ema_wide_long_age4 | val | XAUTUSDT | 2 | 0.0% | -2.810 | -1.405 | -2.000 | 0.810 | 0.41 | — | -1.41 | — | 0.00 | -1.42 | 2 | -2.81 | 0/2 |
| ema_wide_long_age4 | full | XAUTUSDT | 7 | 14.3% | -7.100 | -1.014 | -4.060 | 3.040 | 0.43 | 1.66 | -1.46 | 1.14 | 0.19 | -1.60 | 4 | -7.10 | 1/6 |
| ema_wide_long_age4 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_wide_long_age4 | new | XAUTUSDT | 7 | 14.3% | -7.100 | -1.014 | -4.060 | 3.040 | 0.43 | 1.66 | -1.46 | 1.14 | 0.19 | -1.60 | 4 | -7.10 | 1/6 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_wide_long_age4 | dev | XAUTUSDT | 6 | 1 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 83.3% | 1.00 |
| ema_wide_long_age4 | val | XAUTUSDT | 4 | 2 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| ema_wide_long_age4 | full | XAUTUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |
| ema_wide_long_age4 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_wide_long_age4 | new | XAUTUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_wide_long_age4 | XAUTUSDT | ema_trend | 10 | 3 | 0 | 7 | 100.0% | 7 | 14.3% | -7.100 | -4.060 | 3.040 | 1.14 | 0.19 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'side_filter': 1125, 'macro_filter': 903, 'micro_adx_low': 168, 'risk_gate': 12, 'rr_net_failed': 12, 'trend_ema_filter': 7}}

## Variant `ema_wide_long_adx25`

exploratory: long-only, age<=4, ADX25, ATR2.5

- strategy: `ema_trend`; strategy_hash: `ecf7b5fac391`

- XAUTUSDT [full] decisions=12161 enter=17 timeout=0 busy=7 closed=10 win=10.0% netR=-11.561 grossR=-7.060 feeR=4.501 avgR=-1.156 maxDD=-11.56 TP/SL=1/9
- XAUTUSDT [dev] decisions=9092 enter=13 timeout=0 busy=5 closed=8 win=12.5% netR=-8.751 grossR=-5.060 feeR=3.691 avgR=-1.094 maxDD=-8.75 TP/SL=1/7
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=2 closed=2 win=0.0% netR=-2.810 grossR=-2.000 feeR=0.810 avgR=-1.405 maxDD=-2.81 TP/SL=0/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=17 timeout=0 busy=7 closed=10 win=10.0% netR=-11.561 grossR=-7.060 feeR=4.501 avgR=-1.156 maxDD=-11.56 TP/SL=1/9

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_wide_long_adx25 | dev | XAUTUSDT | 8 | 12.5% | -8.751 | -1.094 | -5.060 | 3.691 | 0.46 | 1.66 | -1.49 | 1.12 | 0.16 | -1.63 | 5 | -8.75 | 1/7 |
| ema_wide_long_adx25 | val | XAUTUSDT | 2 | 0.0% | -2.810 | -1.405 | -2.000 | 0.810 | 0.41 | — | -1.41 | — | 0.00 | -1.42 | 2 | -2.81 | 0/2 |
| ema_wide_long_adx25 | full | XAUTUSDT | 10 | 10.0% | -11.561 | -1.156 | -7.060 | 4.501 | 0.45 | 1.66 | -1.47 | 1.13 | 0.13 | -1.63 | 5 | -11.56 | 1/9 |
| ema_wide_long_adx25 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_wide_long_adx25 | new | XAUTUSDT | 10 | 10.0% | -11.561 | -1.156 | -7.060 | 4.501 | 0.45 | 1.66 | -1.47 | 1.13 | 0.13 | -1.63 | 5 | -11.56 | 1/9 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_wide_long_adx25 | dev | XAUTUSDT | 13 | 5 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 61.5% | 1.00 |
| ema_wide_long_adx25 | val | XAUTUSDT | 4 | 2 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| ema_wide_long_adx25 | full | XAUTUSDT | 17 | 7 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 58.8% | 1.00 |
| ema_wide_long_adx25 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_wide_long_adx25 | new | XAUTUSDT | 17 | 7 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 58.8% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_wide_long_adx25 | XAUTUSDT | ema_trend | 17 | 7 | 0 | 10 | 100.0% | 10 | 10.0% | -11.561 | -7.060 | 4.501 | 1.13 | 0.13 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'side_filter': 1125, 'macro_filter': 903, 'micro_adx_low': 156, 'risk_gate': 17, 'rr_net_failed': 17, 'trend_ema_filter': 7}}

