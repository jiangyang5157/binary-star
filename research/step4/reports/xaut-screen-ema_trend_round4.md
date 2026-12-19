# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round4.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=6.5s.

## Variant `ema_adx28_atr2p5`

H16 — ADX>=28 + ATR stop 2.5

- strategy: `ema_trend`; strategy_hash: `a2ce0b347207`

- XAUTUSDT [full] decisions=12161 enter=22 timeout=0 busy=7 closed=15 win=33.3% netR=-6.270 grossR=-0.407 feeR=5.864 avgR=-0.418 maxDD=-6.80 TP/SL=5/10
- XAUTUSDT [dev] decisions=9092 enter=14 timeout=0 busy=4 closed=10 win=30.0% netR=-5.207 grossR=-1.198 feeR=4.009 avgR=-0.521 maxDD=-5.63 TP/SL=3/7
- XAUTUSDT [val] decisions=3069 enter=8 timeout=0 busy=3 closed=5 win=40.0% netR=-1.063 grossR=0.792 feeR=1.855 avgR=-0.213 maxDD=-2.62 TP/SL=2/3
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=22 timeout=0 busy=7 closed=15 win=33.3% netR=-6.270 grossR=-0.407 feeR=5.864 avgR=-0.418 maxDD=-6.80 TP/SL=5/10

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5 | dev | XAUTUSDT | 10 | 30.0% | -5.207 | -0.521 | -1.198 | 4.009 | 0.40 | 1.61 | -1.43 | 1.12 | 0.48 | -1.60 | 4 | -5.63 | 3/7 |
| ema_adx28_atr2p5 | val | XAUTUSDT | 5 | 40.0% | -1.063 | -0.213 | 0.792 | 1.855 | 0.37 | 1.49 | -1.35 | 1.11 | 0.74 | -1.42 | 2 | -2.62 | 2/3 |
| ema_adx28_atr2p5 | full | XAUTUSDT | 15 | 33.3% | -6.270 | -0.418 | -0.407 | 5.864 | 0.39 | 1.56 | -1.41 | 1.11 | 0.55 | -1.60 | 4 | -6.80 | 5/10 |
| ema_adx28_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_atr2p5 | new | XAUTUSDT | 15 | 33.3% | -6.270 | -0.418 | -0.407 | 5.864 | 0.39 | 1.56 | -1.41 | 1.11 | 0.55 | -1.60 | 4 | -6.80 | 5/10 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5 | dev | XAUTUSDT | 14 | 4 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 71.4% | 1.00 |
| ema_adx28_atr2p5 | val | XAUTUSDT | 8 | 3 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 62.5% | 1.00 |
| ema_adx28_atr2p5 | full | XAUTUSDT | 22 | 7 | 15 | 15 | 15 | 0 | 0 | **100.0%** | 0.0% | 68.2% | 1.00 |
| ema_adx28_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_atr2p5 | new | XAUTUSDT | 22 | 7 | 15 | 15 | 15 | 0 | 0 | **100.0%** | 0.0% | 68.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5 | XAUTUSDT | ema_trend | 22 | 7 | 0 | 15 | 100.0% | 15 | 33.3% | -6.270 | -0.407 | 5.864 | 1.11 | 0.55 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 455, 'risk_gate': 24, 'rr_net_failed': 24, 'trend_ema_filter': 17}}

## Variant `ema_adx30_atr2p0`

H17 — ADX>=30 + ATR stop 2.0

- strategy: `ema_trend`; strategy_hash: `db9c4fdbdcb6`

- XAUTUSDT [full] decisions=12161 enter=10 timeout=0 busy=3 closed=7 win=42.9% netR=-1.741 grossR=1.680 feeR=3.421 avgR=-0.249 maxDD=-1.96 TP/SL=3/4
- XAUTUSDT [dev] decisions=9092 enter=6 timeout=0 busy=1 closed=5 win=40.0% netR=-1.632 grossR=0.809 feeR=2.441 avgR=-0.326 maxDD=-1.85 TP/SL=2/3
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=2 closed=2 win=50.0% netR=-0.109 grossR=0.872 feeR=0.981 avgR=-0.055 maxDD=-1.48 TP/SL=1/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=10 timeout=0 busy=3 closed=7 win=42.9% netR=-1.741 grossR=1.680 feeR=3.421 avgR=-0.249 maxDD=-1.96 TP/SL=3/4

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx30_atr2p0 | dev | XAUTUSDT | 5 | 40.0% | -1.632 | -0.326 | 0.809 | 2.441 | 0.49 | 1.40 | -1.48 | 0.95 | 0.63 | -1.58 | 1 | -1.85 | 2/3 |
| ema_adx30_atr2p0 | val | XAUTUSDT | 2 | 50.0% | -0.109 | -0.055 | 0.872 | 0.981 | 0.49 | 1.37 | -1.48 | 0.93 | 0.93 | -1.48 | 1 | -1.48 | 1/1 |
| ema_adx30_atr2p0 | full | XAUTUSDT | 7 | 42.9% | -1.741 | -0.249 | 1.680 | 3.421 | 0.49 | 1.39 | -1.48 | 0.94 | 0.71 | -1.58 | 1 | -1.96 | 3/4 |
| ema_adx30_atr2p0 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx30_atr2p0 | new | XAUTUSDT | 7 | 42.9% | -1.741 | -0.249 | 1.680 | 3.421 | 0.49 | 1.39 | -1.48 | 0.94 | 0.71 | -1.58 | 1 | -1.96 | 3/4 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p0 | dev | XAUTUSDT | 6 | 1 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 83.3% | 1.00 |
| ema_adx30_atr2p0 | val | XAUTUSDT | 4 | 2 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| ema_adx30_atr2p0 | full | XAUTUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |
| ema_adx30_atr2p0 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx30_atr2p0 | new | XAUTUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p0 | XAUTUSDT | ema_trend | 10 | 3 | 0 | 7 | 100.0% | 7 | 42.9% | -1.741 | 1.680 | 3.421 | 0.94 | 0.71 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 478, 'trend_ema_filter': 17, 'risk_gate': 13, 'rr_net_failed': 13}}

## Variant `ema_adx30_atr2p5`

H18 — ADX>=30 + ATR stop 2.5

- strategy: `ema_trend`; strategy_hash: `bc6f16a93214`

- XAUTUSDT [full] decisions=12161 enter=11 timeout=0 busy=3 closed=8 win=37.5% netR=-2.626 grossR=0.741 feeR=3.367 avgR=-0.328 maxDD=-2.87 TP/SL=3/5
- XAUTUSDT [dev] decisions=9092 enter=7 timeout=0 busy=1 closed=6 win=33.3% netR=-2.727 grossR=-0.155 feeR=2.572 avgR=-0.455 maxDD=-2.87 TP/SL=2/4
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=2 closed=2 win=50.0% netR=0.101 grossR=0.896 feeR=0.795 avgR=0.051 maxDD=-1.39 TP/SL=1/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=11 timeout=0 busy=3 closed=8 win=37.5% netR=-2.626 grossR=0.741 feeR=3.367 avgR=-0.328 maxDD=-2.87 TP/SL=3/5

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx30_atr2p5 | dev | XAUTUSDT | 6 | 33.3% | -2.727 | -0.455 | -0.155 | 2.572 | 0.43 | 1.51 | -1.44 | 1.05 | 0.53 | -1.60 | 2 | -2.87 | 2/4 |
| ema_adx30_atr2p5 | val | XAUTUSDT | 2 | 50.0% | 0.101 | 0.051 | 0.896 | 0.795 | 0.40 | 1.49 | -1.39 | 1.07 | 1.07 | -1.39 | 1 | -1.39 | 1/1 |
| ema_adx30_atr2p5 | full | XAUTUSDT | 8 | 37.5% | -2.626 | -0.328 | 0.741 | 3.367 | 0.42 | 1.51 | -1.43 | 1.05 | 0.63 | -1.60 | 2 | -2.87 | 3/5 |
| ema_adx30_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx30_atr2p5 | new | XAUTUSDT | 8 | 37.5% | -2.626 | -0.328 | 0.741 | 3.367 | 0.42 | 1.51 | -1.43 | 1.05 | 0.63 | -1.60 | 2 | -2.87 | 3/5 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p5 | dev | XAUTUSDT | 7 | 1 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |
| ema_adx30_atr2p5 | val | XAUTUSDT | 4 | 2 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| ema_adx30_atr2p5 | full | XAUTUSDT | 11 | 3 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 72.7% | 1.00 |
| ema_adx30_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx30_atr2p5 | new | XAUTUSDT | 11 | 3 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 72.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p5 | XAUTUSDT | ema_trend | 11 | 3 | 0 | 8 | 100.0% | 8 | 37.5% | -2.626 | 0.741 | 3.367 | 1.05 | 0.63 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 478, 'trend_ema_filter': 17, 'risk_gate': 12, 'rr_net_failed': 12}}

## Variant `ema_adx28_atr2p5_age2`

H19 — ADX>=28 + ATR 2.5 + fresher cross (age<=2)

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

