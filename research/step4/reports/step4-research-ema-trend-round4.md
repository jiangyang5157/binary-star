# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round4.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=16.1s.

## Variant `ema_adx28_atr2p5`

H16 — ADX>=28 + ATR stop 2.5

- strategy: `ema_trend`; strategy_hash: `a2ce0b347207`

- BTCUSDT [full] decisions=8717 enter=18 timeout=0 busy=6 closed=12 win=41.7% netR=-0.211 grossR=2.823 feeR=3.034 avgR=-0.018 maxDD=-3.40 TP/SL=5/7
- BTCUSDT [dev] decisions=5664 enter=10 timeout=0 busy=3 closed=7 win=42.9% netR=-0.182 grossR=1.892 feeR=2.075 avgR=-0.026 maxDD=-2.80 TP/SL=3/4
- BTCUSDT [val] decisions=3053 enter=8 timeout=0 busy=3 closed=5 win=40.0% netR=-0.029 grossR=0.930 feeR=0.959 avgR=-0.006 maxDD=-3.40 TP/SL=2/3
- XAUTUSDT [full] decisions=8717 enter=16 timeout=0 busy=5 closed=11 win=27.3% netR=-6.442 grossR=-2.268 feeR=4.174 avgR=-0.586 maxDD=-6.80 TP/SL=3/8
- XAUTUSDT [dev] decisions=5664 enter=8 timeout=0 busy=2 closed=6 win=16.7% netR=-5.378 grossR=-3.060 feeR=2.319 avgR=-0.896 maxDD=-5.63 TP/SL=1/5
- XAUTUSDT [val] decisions=3053 enter=8 timeout=0 busy=3 closed=5 win=40.0% netR=-1.063 grossR=0.792 feeR=1.855 avgR=-0.213 maxDD=-2.62 TP/SL=2/3

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5 | dev | BTCUSDT | 7 | 42.9% | -0.182 | -0.026 | 1.892 | 2.075 | 0.30 | 1.68 | -1.31 | 1.29 | 0.97 | -1.50 | 2 | -2.80 | 3/4 |
| ema_adx28_atr2p5 | val | BTCUSDT | 5 | 40.0% | -0.029 | -0.006 | 0.930 | 0.959 | 0.19 | 1.69 | -1.13 | 1.49 | 0.99 | -1.24 | 3 | -3.40 | 2/3 |
| ema_adx28_atr2p5 | full | BTCUSDT | 12 | 41.7% | -0.211 | -0.018 | 2.823 | 3.034 | 0.25 | 1.68 | -1.23 | 1.37 | 0.98 | -1.50 | 3 | -3.40 | 5/7 |
| ema_adx28_atr2p5 | dev | XAUTUSDT | 6 | 16.7% | -5.378 | -0.896 | -3.060 | 2.319 | 0.39 | 1.66 | -1.41 | 1.18 | 0.24 | -1.48 | 4 | -5.63 | 1/5 |
| ema_adx28_atr2p5 | val | XAUTUSDT | 5 | 40.0% | -1.063 | -0.213 | 0.792 | 1.855 | 0.37 | 1.49 | -1.35 | 1.11 | 0.74 | -1.42 | 2 | -2.62 | 2/3 |
| ema_adx28_atr2p5 | full | XAUTUSDT | 11 | 27.3% | -6.442 | -0.586 | -2.268 | 4.174 | 0.38 | 1.55 | -1.39 | 1.12 | 0.42 | -1.48 | 4 | -6.80 | 3/8 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5 | dev | BTCUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |
| ema_adx28_atr2p5 | val | BTCUSDT | 8 | 3 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 62.5% | 1.00 |
| ema_adx28_atr2p5 | full | BTCUSDT | 18 | 6 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| ema_adx28_atr2p5 | dev | XAUTUSDT | 8 | 2 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 75.0% | 1.00 |
| ema_adx28_atr2p5 | val | XAUTUSDT | 8 | 3 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 62.5% | 1.00 |
| ema_adx28_atr2p5 | full | XAUTUSDT | 16 | 5 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 68.8% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5 | BTCUSDT | ema_trend | 18 | 6 | 0 | 12 | 100.0% | 12 | 41.7% | -0.211 | 2.823 | 3.034 | 1.37 | 0.98 |
| ema_adx28_atr2p5 | XAUTUSDT | ema_trend | 16 | 5 | 0 | 11 | 100.0% | 11 | 27.3% | -6.442 | -2.268 | 4.174 | 1.12 | 0.42 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 319, 'trend_ema_filter': 12, 'risk_gate': 4, 'rr_net_failed': 4}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 346, 'risk_gate': 23, 'rr_net_failed': 23, 'trend_ema_filter': 13}}

## Variant `ema_adx30_atr2p0`

H17 — ADX>=30 + ATR stop 2.0

- strategy: `ema_trend`; strategy_hash: `db9c4fdbdcb6`

- BTCUSDT [full] decisions=8717 enter=10 timeout=0 busy=3 closed=7 win=28.6% netR=-3.068 grossR=-1.070 feeR=1.998 avgR=-0.438 maxDD=-3.14 TP/SL=2/5
- BTCUSDT [dev] decisions=5664 enter=5 timeout=0 busy=1 closed=4 win=25.0% netR=-2.431 grossR=-1.039 feeR=1.392 avgR=-0.608 maxDD=-2.50 TP/SL=1/3
- BTCUSDT [val] decisions=3053 enter=5 timeout=0 busy=2 closed=3 win=33.3% netR=-0.637 grossR=-0.031 feeR=0.606 avgR=-0.212 maxDD=-2.37 TP/SL=1/2
- XAUTUSDT [full] decisions=8717 enter=7 timeout=0 busy=2 closed=5 win=40.0% netR=-1.955 grossR=0.736 feeR=2.691 avgR=-0.391 maxDD=-1.96 TP/SL=2/3
- XAUTUSDT [dev] decisions=5664 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-1.846 grossR=-0.136 feeR=1.710 avgR=-0.615 maxDD=-1.85 TP/SL=1/2
- XAUTUSDT [val] decisions=3053 enter=4 timeout=0 busy=2 closed=2 win=50.0% netR=-0.109 grossR=0.872 feeR=0.981 avgR=-0.055 maxDD=-1.48 TP/SL=1/1

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx30_atr2p0 | dev | BTCUSDT | 4 | 25.0% | -2.431 | -0.608 | -1.039 | 1.392 | 0.35 | 1.69 | -1.37 | 1.23 | 0.41 | -1.62 | 2 | -2.50 | 1/3 |
| ema_adx30_atr2p0 | val | BTCUSDT | 3 | 33.3% | -0.637 | -0.212 | -0.031 | 0.606 | 0.20 | 1.73 | -1.19 | 1.46 | 0.73 | -1.29 | 2 | -2.37 | 1/2 |
| ema_adx30_atr2p0 | full | BTCUSDT | 7 | 28.6% | -3.068 | -0.438 | -1.070 | 1.998 | 0.29 | 1.71 | -1.30 | 1.32 | 0.53 | -1.62 | 2 | -3.14 | 2/5 |
| ema_adx30_atr2p0 | dev | XAUTUSDT | 3 | 33.3% | -1.846 | -0.615 | -0.136 | 1.710 | 0.57 | 1.24 | -1.55 | 0.81 | 0.40 | -1.58 | 1 | -1.85 | 1/2 |
| ema_adx30_atr2p0 | val | XAUTUSDT | 2 | 50.0% | -0.109 | -0.055 | 0.872 | 0.981 | 0.49 | 1.37 | -1.48 | 0.93 | 0.93 | -1.48 | 1 | -1.48 | 1/1 |
| ema_adx30_atr2p0 | full | XAUTUSDT | 5 | 40.0% | -1.955 | -0.391 | 0.736 | 2.691 | 0.54 | 1.31 | -1.52 | 0.86 | 0.57 | -1.58 | 1 | -1.96 | 2/3 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p0 | dev | BTCUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_adx30_atr2p0 | val | BTCUSDT | 5 | 2 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 60.0% | 1.00 |
| ema_adx30_atr2p0 | full | BTCUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |
| ema_adx30_atr2p0 | dev | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx30_atr2p0 | val | XAUTUSDT | 4 | 2 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| ema_adx30_atr2p0 | full | XAUTUSDT | 7 | 2 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 71.4% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p0 | BTCUSDT | ema_trend | 10 | 3 | 0 | 7 | 100.0% | 7 | 28.6% | -3.068 | -1.070 | 1.998 | 1.32 | 0.53 |
| ema_adx30_atr2p0 | XAUTUSDT | ema_trend | 7 | 2 | 0 | 5 | 100.0% | 5 | 40.0% | -1.955 | 0.736 | 2.691 | 0.86 | 0.57 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 328, 'trend_ema_filter': 12, 'risk_gate': 3, 'rr_net_failed': 3}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 367, 'trend_ema_filter': 13, 'risk_gate': 11, 'rr_net_failed': 11}}

## Variant `ema_adx30_atr2p5`

H18 — ADX>=30 + ATR stop 2.5

- strategy: `ema_trend`; strategy_hash: `bc6f16a93214`

- BTCUSDT [full] decisions=8717 enter=10 timeout=0 busy=3 closed=7 win=28.6% netR=-2.663 grossR=-1.056 feeR=1.607 avgR=-0.380 maxDD=-2.91 TP/SL=2/5
- BTCUSDT [dev] decisions=5664 enter=5 timeout=0 busy=1 closed=4 win=25.0% netR=-2.152 grossR=-1.031 feeR=1.121 avgR=-0.538 maxDD=-2.40 TP/SL=1/3
- BTCUSDT [val] decisions=3053 enter=5 timeout=0 busy=2 closed=3 win=33.3% netR=-0.511 grossR=-0.025 feeR=0.487 avgR=-0.170 maxDD=-2.30 TP/SL=1/2
- XAUTUSDT [full] decisions=8717 enter=7 timeout=0 busy=2 closed=5 win=40.0% netR=-1.395 grossR=0.786 feeR=2.181 avgR=-0.279 maxDD=-1.50 TP/SL=2/3
- XAUTUSDT [dev] decisions=5664 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-1.496 grossR=-0.110 feeR=1.386 avgR=-0.499 maxDD=-1.50 TP/SL=1/2
- XAUTUSDT [val] decisions=3053 enter=4 timeout=0 busy=2 closed=2 win=50.0% netR=0.101 grossR=0.896 feeR=0.795 avgR=0.051 maxDD=-1.39 TP/SL=1/1

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx30_atr2p5 | dev | BTCUSDT | 4 | 25.0% | -2.152 | -0.538 | -1.031 | 1.121 | 0.28 | 1.75 | -1.30 | 1.35 | 0.45 | -1.50 | 2 | -2.40 | 1/3 |
| ema_adx30_atr2p5 | val | BTCUSDT | 3 | 33.3% | -0.511 | -0.170 | -0.025 | 0.487 | 0.16 | 1.79 | -1.15 | 1.55 | 0.78 | -1.24 | 2 | -2.30 | 1/2 |
| ema_adx30_atr2p5 | full | BTCUSDT | 7 | 28.6% | -2.663 | -0.380 | -1.056 | 1.607 | 0.23 | 1.77 | -1.24 | 1.43 | 0.57 | -1.50 | 2 | -2.91 | 2/5 |
| ema_adx30_atr2p5 | dev | XAUTUSDT | 3 | 33.3% | -1.496 | -0.499 | -0.110 | 1.386 | 0.46 | 1.39 | -1.44 | 0.96 | 0.48 | -1.47 | 1 | -1.50 | 1/2 |
| ema_adx30_atr2p5 | val | XAUTUSDT | 2 | 50.0% | 0.101 | 0.051 | 0.896 | 0.795 | 0.40 | 1.49 | -1.39 | 1.07 | 1.07 | -1.39 | 1 | -1.39 | 1/1 |
| ema_adx30_atr2p5 | full | XAUTUSDT | 5 | 40.0% | -1.395 | -0.279 | 0.786 | 2.181 | 0.44 | 1.44 | -1.42 | 1.01 | 0.67 | -1.47 | 1 | -1.50 | 2/3 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p5 | dev | BTCUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_adx30_atr2p5 | val | BTCUSDT | 5 | 2 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 60.0% | 1.00 |
| ema_adx30_atr2p5 | full | BTCUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |
| ema_adx30_atr2p5 | dev | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx30_atr2p5 | val | XAUTUSDT | 4 | 2 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| ema_adx30_atr2p5 | full | XAUTUSDT | 7 | 2 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 71.4% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p5 | BTCUSDT | ema_trend | 10 | 3 | 0 | 7 | 100.0% | 7 | 28.6% | -2.663 | -1.056 | 1.607 | 1.43 | 0.57 |
| ema_adx30_atr2p5 | XAUTUSDT | ema_trend | 7 | 2 | 0 | 5 | 100.0% | 5 | 40.0% | -1.395 | 0.786 | 2.181 | 1.01 | 0.67 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 328, 'trend_ema_filter': 12, 'risk_gate': 3, 'rr_net_failed': 3}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 367, 'trend_ema_filter': 13, 'risk_gate': 11, 'rr_net_failed': 11}}

## Variant `ema_adx28_atr2p5_age2`

H19 — ADX>=28 + ATR 2.5 + fresher cross (age<=2)

- strategy: `ema_trend`; strategy_hash: `83b0190b583e`

- BTCUSDT [full] decisions=8717 enter=10 timeout=0 busy=0 closed=10 win=40.0% netR=-0.564 grossR=1.868 feeR=2.432 avgR=-0.056 maxDD=-2.80 TP/SL=4/6
- BTCUSDT [dev] decisions=5664 enter=7 timeout=0 busy=0 closed=7 win=42.9% netR=-0.182 grossR=1.892 feeR=2.075 avgR=-0.026 maxDD=-2.80 TP/SL=3/4
- BTCUSDT [val] decisions=3053 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.382 grossR=-0.025 feeR=0.357 avgR=-0.127 maxDD=-2.17 TP/SL=1/2
- XAUTUSDT [full] decisions=8717 enter=9 timeout=0 busy=1 closed=8 win=37.5% netR=-2.492 grossR=0.732 feeR=3.224 avgR=-0.312 maxDD=-4.08 TP/SL=3/5
- XAUTUSDT [dev] decisions=5664 enter=5 timeout=0 busy=1 closed=4 win=25.0% netR=-2.599 grossR=-1.060 feeR=1.539 avgR=-0.650 maxDD=-2.85 TP/SL=1/3
- XAUTUSDT [val] decisions=3053 enter=4 timeout=0 busy=0 closed=4 win=50.0% netR=0.107 grossR=1.792 feeR=1.685 avgR=0.027 maxDD=-1.49 TP/SL=2/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age2 | dev | BTCUSDT | 7 | 42.9% | -0.182 | -0.026 | 1.892 | 2.075 | 0.30 | 1.68 | -1.31 | 1.29 | 0.97 | -1.50 | 2 | -2.80 | 3/4 |
| ema_adx28_atr2p5_age2 | val | BTCUSDT | 3 | 33.3% | -0.382 | -0.127 | -0.025 | 0.357 | 0.12 | 1.79 | -1.08 | 1.65 | 0.82 | -1.11 | 2 | -2.17 | 1/2 |
| ema_adx28_atr2p5_age2 | full | BTCUSDT | 10 | 40.0% | -0.564 | -0.056 | 1.868 | 2.432 | 0.24 | 1.71 | -1.23 | 1.39 | 0.92 | -1.50 | 2 | -2.80 | 4/6 |
| ema_adx28_atr2p5_age2 | dev | XAUTUSDT | 4 | 25.0% | -2.599 | -0.650 | -1.060 | 1.539 | 0.38 | 1.66 | -1.42 | 1.17 | 0.39 | -1.47 | 2 | -2.85 | 1/3 |
| ema_adx28_atr2p5_age2 | val | XAUTUSDT | 4 | 50.0% | 0.107 | 0.027 | 1.792 | 1.685 | 0.42 | 1.49 | -1.44 | 1.04 | 1.04 | -1.49 | 1 | -1.49 | 2/2 |
| ema_adx28_atr2p5_age2 | full | XAUTUSDT | 8 | 37.5% | -2.492 | -0.312 | 0.732 | 3.224 | 0.40 | 1.55 | -1.43 | 1.08 | 0.65 | -1.49 | 2 | -4.08 | 3/5 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age2 | dev | BTCUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | full | BTCUSDT | 10 | 0 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | dev | XAUTUSDT | 5 | 1 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| ema_adx28_atr2p5_age2 | val | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | full | XAUTUSDT | 9 | 1 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 88.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age2 | BTCUSDT | ema_trend | 10 | 0 | 0 | 10 | 100.0% | 10 | 40.0% | -0.564 | 1.868 | 2.432 | 1.39 | 0.92 |
| ema_adx28_atr2p5_age2 | XAUTUSDT | ema_trend | 9 | 1 | 0 | 8 | 100.0% | 8 | 37.5% | -2.492 | 0.732 | 3.224 | 1.08 | 0.65 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7870, 'macro_filter': 658, 'micro_adx_low': 173, 'trend_ema_filter': 3, 'risk_gate': 3, 'rr_net_failed': 3}, 'XAUTUSDT': {'no_cross': 7848, 'macro_filter': 662, 'micro_adx_low': 185, 'risk_gate': 10, 'rr_net_failed': 10, 'trend_ema_filter': 3}}

