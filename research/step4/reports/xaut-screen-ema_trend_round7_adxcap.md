# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round7_adxcap.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=7.2s.

## Variant `ema_adx28_30_atr2p5`

H20 — ADX cap 30 (avoid overextended trend)

- strategy: `ema_trend`; strategy_hash: `397339c92a27`

- XAUTUSDT [full] decisions=12161 enter=11 timeout=0 busy=1 closed=10 win=30.0% netR=-4.900 grossR=-1.258 feeR=3.642 avgR=-0.490 maxDD=-5.29 TP/SL=3/7
- XAUTUSDT [dev] decisions=9092 enter=7 timeout=0 busy=0 closed=7 win=28.6% netR=-3.735 grossR=-1.154 feeR=2.582 avgR=-0.534 maxDD=-4.16 TP/SL=2/5
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=1 closed=3 win=33.3% netR=-1.165 grossR=-0.104 feeR=1.060 avgR=-0.388 maxDD=-1.42 TP/SL=1/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=11 timeout=0 busy=1 closed=10 win=30.0% netR=-4.900 grossR=-1.258 feeR=3.642 avgR=-0.490 maxDD=-5.29 TP/SL=3/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_30_atr2p5 | dev | XAUTUSDT | 7 | 28.6% | -3.735 | -0.534 | -1.154 | 2.582 | 0.37 | 1.60 | -1.39 | 1.15 | 0.46 | -1.48 | 3 | -4.16 | 2/5 |
| ema_adx28_30_atr2p5 | val | XAUTUSDT | 3 | 33.3% | -1.165 | -0.388 | -0.104 | 1.060 | 0.35 | 1.49 | -1.33 | 1.12 | 0.56 | -1.42 | 1 | -1.42 | 1/2 |
| ema_adx28_30_atr2p5 | full | XAUTUSDT | 10 | 30.0% | -4.900 | -0.490 | -1.258 | 3.642 | 0.36 | 1.56 | -1.37 | 1.14 | 0.49 | -1.48 | 3 | -5.29 | 3/7 |
| ema_adx28_30_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5 | new | XAUTUSDT | 10 | 30.0% | -4.900 | -0.490 | -1.258 | 3.642 | 0.36 | 1.56 | -1.37 | 1.14 | 0.49 | -1.48 | 3 | -5.29 | 3/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5 | dev | XAUTUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5 | val | XAUTUSDT | 4 | 1 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 75.0% | 1.00 |
| ema_adx28_30_atr2p5 | full | XAUTUSDT | 11 | 1 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |
| ema_adx28_30_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5 | new | XAUTUSDT | 11 | 1 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5 | XAUTUSDT | ema_trend | 11 | 1 | 0 | 10 | 100.0% | 10 | 30.0% | -4.900 | -1.258 | 3.642 | 1.14 | 0.49 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 455, 'micro_adx_high': 23, 'trend_ema_filter': 17, 'risk_gate': 12, 'rr_net_failed': 12}}

## Variant `ema_adx28_31_atr2p5`

H21 — ADX cap 31

- strategy: `ema_trend`; strategy_hash: `09a2df92ca9f`

- XAUTUSDT [full] decisions=12161 enter=14 timeout=0 busy=3 closed=11 win=36.4% netR=-3.428 grossR=0.645 feeR=4.073 avgR=-0.312 maxDD=-5.33 TP/SL=4/7
- XAUTUSDT [dev] decisions=9092 enter=9 timeout=0 busy=2 closed=7 win=28.6% netR=-3.780 grossR=-1.154 feeR=2.627 avgR=-0.540 maxDD=-4.16 TP/SL=2/5
- XAUTUSDT [val] decisions=3069 enter=5 timeout=0 busy=1 closed=4 win=50.0% netR=0.352 grossR=1.799 feeR=1.447 avgR=0.088 maxDD=-1.42 TP/SL=2/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=14 timeout=0 busy=3 closed=11 win=36.4% netR=-3.428 grossR=0.645 feeR=4.073 avgR=-0.312 maxDD=-5.33 TP/SL=4/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_31_atr2p5 | dev | XAUTUSDT | 7 | 28.6% | -3.780 | -0.540 | -1.154 | 2.627 | 0.38 | 1.60 | -1.39 | 1.14 | 0.46 | -1.48 | 3 | -4.16 | 2/5 |
| ema_adx28_31_atr2p5 | val | XAUTUSDT | 4 | 50.0% | 0.352 | 0.088 | 1.799 | 1.447 | 0.36 | 1.50 | -1.33 | 1.13 | 1.13 | -1.42 | 1 | -1.42 | 2/2 |
| ema_adx28_31_atr2p5 | full | XAUTUSDT | 11 | 36.4% | -3.428 | -0.312 | 0.645 | 4.073 | 0.37 | 1.55 | -1.38 | 1.13 | 0.64 | -1.48 | 3 | -5.33 | 4/7 |
| ema_adx28_31_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_31_atr2p5 | new | XAUTUSDT | 11 | 36.4% | -3.428 | -0.312 | 0.645 | 4.073 | 0.37 | 1.55 | -1.38 | 1.13 | 0.64 | -1.48 | 3 | -5.33 | 4/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_31_atr2p5 | dev | XAUTUSDT | 9 | 2 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 77.8% | 1.00 |
| ema_adx28_31_atr2p5 | val | XAUTUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_adx28_31_atr2p5 | full | XAUTUSDT | 14 | 3 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 78.6% | 1.00 |
| ema_adx28_31_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_31_atr2p5 | new | XAUTUSDT | 14 | 3 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 78.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_31_atr2p5 | XAUTUSDT | ema_trend | 14 | 3 | 0 | 11 | 100.0% | 11 | 36.4% | -3.428 | 0.645 | 4.073 | 1.13 | 0.64 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 455, 'micro_adx_high': 18, 'trend_ema_filter': 17, 'risk_gate': 14, 'rr_net_failed': 14}}

## Variant `ema_adx28_32_atr2p5`

H22 — ADX cap 32

- strategy: `ema_trend`; strategy_hash: `29340af3348c`

- XAUTUSDT [full] decisions=12161 enter=16 timeout=0 busy=5 closed=11 win=36.4% netR=-3.457 grossR=0.638 feeR=4.095 avgR=-0.314 maxDD=-5.33 TP/SL=4/7
- XAUTUSDT [dev] decisions=9092 enter=10 timeout=0 busy=3 closed=7 win=28.6% netR=-3.780 grossR=-1.154 feeR=2.627 avgR=-0.540 maxDD=-4.16 TP/SL=2/5
- XAUTUSDT [val] decisions=3069 enter=6 timeout=0 busy=2 closed=4 win=50.0% netR=0.324 grossR=1.792 feeR=1.468 avgR=0.081 maxDD=-1.42 TP/SL=2/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=16 timeout=0 busy=5 closed=11 win=36.4% netR=-3.457 grossR=0.638 feeR=4.095 avgR=-0.314 maxDD=-5.33 TP/SL=4/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_32_atr2p5 | dev | XAUTUSDT | 7 | 28.6% | -3.780 | -0.540 | -1.154 | 2.627 | 0.38 | 1.60 | -1.39 | 1.14 | 0.46 | -1.48 | 3 | -4.16 | 2/5 |
| ema_adx28_32_atr2p5 | val | XAUTUSDT | 4 | 50.0% | 0.324 | 0.081 | 1.792 | 1.468 | 0.37 | 1.49 | -1.33 | 1.12 | 1.12 | -1.42 | 1 | -1.42 | 2/2 |
| ema_adx28_32_atr2p5 | full | XAUTUSDT | 11 | 36.4% | -3.457 | -0.314 | 0.638 | 4.095 | 0.37 | 1.54 | -1.38 | 1.12 | 0.64 | -1.48 | 3 | -5.33 | 4/7 |
| ema_adx28_32_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_32_atr2p5 | new | XAUTUSDT | 11 | 36.4% | -3.457 | -0.314 | 0.638 | 4.095 | 0.37 | 1.54 | -1.38 | 1.12 | 0.64 | -1.48 | 3 | -5.33 | 4/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_32_atr2p5 | dev | XAUTUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |
| ema_adx28_32_atr2p5 | val | XAUTUSDT | 6 | 2 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| ema_adx28_32_atr2p5 | full | XAUTUSDT | 16 | 5 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 68.8% | 1.00 |
| ema_adx28_32_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_32_atr2p5 | new | XAUTUSDT | 16 | 5 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 68.8% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_32_atr2p5 | XAUTUSDT | ema_trend | 16 | 5 | 0 | 11 | 100.0% | 11 | 36.4% | -3.457 | 0.638 | 4.095 | 1.12 | 0.64 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 455, 'risk_gate': 18, 'rr_net_failed': 18, 'trend_ema_filter': 17, 'micro_adx_high': 12}}

## Variant `ema_adx28_30_atr2p5_age2`

H23 — ADX cap 30 + age2

- strategy: `ema_trend`; strategy_hash: `1ebf842a813c`

- XAUTUSDT [full] decisions=12161 enter=5 timeout=0 busy=0 closed=5 win=60.0% netR=1.818 grossR=3.742 feeR=1.924 avgR=0.364 maxDD=-1.49 TP/SL=3/2
- XAUTUSDT [dev] decisions=9092 enter=3 timeout=0 busy=0 closed=3 win=66.7% netR=1.813 grossR=2.846 feeR=1.034 avgR=0.604 maxDD=-1.38 TP/SL=2/1
- XAUTUSDT [val] decisions=3069 enter=2 timeout=0 busy=0 closed=2 win=50.0% netR=0.006 grossR=0.896 feeR=0.890 avgR=0.003 maxDD=-1.49 TP/SL=1/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=5 timeout=0 busy=0 closed=5 win=60.0% netR=1.818 grossR=3.742 feeR=1.924 avgR=0.364 maxDD=-1.49 TP/SL=3/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_30_atr2p5_age2 | dev | XAUTUSDT | 3 | 66.7% | 1.813 | 0.604 | 2.846 | 1.034 | 0.34 | 1.60 | -1.38 | 1.16 | 2.31 | -1.38 | 1 | -1.38 | 2/1 |
| ema_adx28_30_atr2p5_age2 | val | XAUTUSDT | 2 | 50.0% | 0.006 | 0.003 | 0.896 | 0.890 | 0.45 | 1.49 | -1.49 | 1.00 | 1.00 | -1.49 | 1 | -1.49 | 1/1 |
| ema_adx28_30_atr2p5_age2 | full | XAUTUSDT | 5 | 60.0% | 1.818 | 0.364 | 3.742 | 1.924 | 0.38 | 1.56 | -1.43 | 1.09 | 1.63 | -1.49 | 1 | -1.49 | 3/2 |
| ema_adx28_30_atr2p5_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5_age2 | new | XAUTUSDT | 5 | 60.0% | 1.818 | 0.364 | 3.742 | 1.924 | 0.38 | 1.56 | -1.43 | 1.09 | 1.63 | -1.49 | 1 | -1.49 | 3/2 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age2 | dev | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | full | XAUTUSDT | 5 | 0 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5_age2 | new | XAUTUSDT | 5 | 0 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age2 | XAUTUSDT | ema_trend | 5 | 0 | 0 | 5 | 100.0% | 5 | 60.0% | 1.818 | 3.742 | 1.924 | 1.09 | 1.63 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 243, 'micro_adx_high': 11, 'trend_ema_filter': 6, 'risk_gate': 6, 'rr_net_failed': 6}}

## Variant `ema_adx28_30_atr2p5_age3`

H24 — ADX cap 30 + age3

- strategy: `ema_trend`; strategy_hash: `439e2739f395`

- XAUTUSDT [full] decisions=12161 enter=7 timeout=0 busy=0 closed=7 win=42.9% netR=-0.950 grossR=1.742 feeR=2.692 avgR=-0.136 maxDD=-2.85 TP/SL=3/4
- XAUTUSDT [dev] decisions=9092 enter=5 timeout=0 busy=0 closed=5 win=40.0% netR=-0.955 grossR=0.846 feeR=1.802 avgR=-0.191 maxDD=-1.40 TP/SL=2/3
- XAUTUSDT [val] decisions=3069 enter=2 timeout=0 busy=0 closed=2 win=50.0% netR=0.006 grossR=0.896 feeR=0.890 avgR=0.003 maxDD=-1.49 TP/SL=1/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=7 timeout=0 busy=0 closed=7 win=42.9% netR=-0.950 grossR=1.742 feeR=2.692 avgR=-0.136 maxDD=-2.85 TP/SL=3/4

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_30_atr2p5_age3 | dev | XAUTUSDT | 5 | 40.0% | -0.955 | -0.191 | 0.846 | 1.802 | 0.36 | 1.60 | -1.38 | 1.15 | 0.77 | -1.40 | 1 | -1.40 | 2/3 |
| ema_adx28_30_atr2p5_age3 | val | XAUTUSDT | 2 | 50.0% | 0.006 | 0.003 | 0.896 | 0.890 | 0.45 | 1.49 | -1.49 | 1.00 | 1.00 | -1.49 | 1 | -1.49 | 1/1 |
| ema_adx28_30_atr2p5_age3 | full | XAUTUSDT | 7 | 42.9% | -0.950 | -0.136 | 1.742 | 2.692 | 0.38 | 1.56 | -1.41 | 1.11 | 0.83 | -1.49 | 2 | -2.85 | 3/4 |
| ema_adx28_30_atr2p5_age3 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5_age3 | new | XAUTUSDT | 7 | 42.9% | -0.950 | -0.136 | 1.742 | 2.692 | 0.38 | 1.56 | -1.41 | 1.11 | 0.83 | -1.49 | 2 | -2.85 | 3/4 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age3 | dev | XAUTUSDT | 5 | 0 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age3 | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age3 | full | XAUTUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age3 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5_age3 | new | XAUTUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age3 | XAUTUSDT | ema_trend | 7 | 0 | 0 | 7 | 100.0% | 7 | 42.9% | -0.950 | 1.742 | 2.692 | 1.11 | 0.83 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10417, 'macro_filter': 1351, 'micro_adx_low': 352, 'micro_adx_high': 17, 'trend_ema_filter': 10, 'risk_gate': 7, 'rr_net_failed': 7}}

