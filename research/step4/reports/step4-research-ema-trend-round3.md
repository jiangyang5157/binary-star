# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round3.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=17.8s.

## Variant `ema_adx22_atr2p5`

H10 — ATR stop 2.5 (fee_R lower)

- strategy: `ema_trend`; strategy_hash: `b10ee334816b`

- BTCUSDT [full] decisions=8717 enter=64 timeout=0 busy=28 closed=36 win=36.1% netR=-8.089 grossR=2.528 feeR=10.617 avgR=-0.225 maxDD=-16.11 TP/SL=13/23
- BTCUSDT [dev] decisions=5664 enter=40 timeout=0 busy=17 closed=23 win=30.4% netR=-10.275 grossR=-2.283 feeR=7.992 avgR=-0.447 maxDD=-16.11 TP/SL=7/16
- BTCUSDT [val] decisions=3053 enter=24 timeout=0 busy=11 closed=13 win=46.2% netR=2.186 grossR=4.812 feeR=2.625 avgR=0.168 maxDD=-2.17 TP/SL=6/7
- XAUTUSDT [full] decisions=8717 enter=49 timeout=0 busy=20 closed=29 win=24.1% netR=-20.432 grossR=-8.567 feeR=11.865 avgR=-0.705 maxDD=-23.78 TP/SL=7/22
- XAUTUSDT [dev] decisions=5664 enter=30 timeout=0 busy=13 closed=17 win=23.5% netR=-12.388 grossR=-5.277 feeR=7.111 avgR=-0.729 maxDD=-14.12 TP/SL=4/13
- XAUTUSDT [val] decisions=3053 enter=19 timeout=0 busy=7 closed=12 win=25.0% netR=-8.045 grossR=-3.290 feeR=4.755 avgR=-0.670 maxDD=-9.66 TP/SL=3/9

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p5 | dev | BTCUSDT | 23 | 30.4% | -10.275 | -0.447 | -2.283 | 7.992 | 0.35 | 1.66 | -1.37 | 1.21 | 0.53 | -1.64 | 6 | -16.11 | 7/16 |
| ema_adx22_atr2p5 | val | BTCUSDT | 13 | 46.2% | 2.186 | 0.168 | 4.812 | 2.625 | 0.20 | 1.75 | -1.19 | 1.47 | 1.26 | -1.47 | 2 | -2.17 | 6/7 |
| ema_adx22_atr2p5 | full | BTCUSDT | 36 | 36.1% | -8.089 | -0.225 | 2.528 | 10.617 | 0.29 | 1.70 | -1.31 | 1.30 | 0.73 | -1.64 | 6 | -16.11 | 13/23 |
| ema_adx22_atr2p5 | dev | XAUTUSDT | 17 | 23.5% | -12.388 | -0.729 | -5.277 | 7.111 | 0.42 | 1.59 | -1.44 | 1.10 | 0.34 | -1.63 | 6 | -14.12 | 4/13 |
| ema_adx22_atr2p5 | val | XAUTUSDT | 12 | 25.0% | -8.045 | -0.670 | -3.290 | 4.755 | 0.40 | 1.53 | -1.40 | 1.09 | 0.36 | -1.62 | 5 | -9.66 | 3/9 |
| ema_adx22_atr2p5 | full | XAUTUSDT | 29 | 24.1% | -20.432 | -0.705 | -8.567 | 11.865 | 0.41 | 1.56 | -1.43 | 1.10 | 0.35 | -1.63 | 10 | -23.78 | 7/22 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p5 | dev | BTCUSDT | 40 | 17 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 57.5% | 1.00 |
| ema_adx22_atr2p5 | val | BTCUSDT | 24 | 11 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 54.2% | 1.00 |
| ema_adx22_atr2p5 | full | BTCUSDT | 64 | 28 | 36 | 36 | 36 | 0 | 0 | **100.0%** | 0.0% | 56.2% | 1.00 |
| ema_adx22_atr2p5 | dev | XAUTUSDT | 30 | 13 | 17 | 17 | 17 | 0 | 0 | **100.0%** | 0.0% | 56.7% | 1.00 |
| ema_adx22_atr2p5 | val | XAUTUSDT | 19 | 7 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 63.2% | 1.00 |
| ema_adx22_atr2p5 | full | XAUTUSDT | 49 | 20 | 29 | 29 | 29 | 0 | 0 | **100.0%** | 0.0% | 59.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p5 | BTCUSDT | ema_trend | 64 | 28 | 0 | 36 | 100.0% | 36 | 36.1% | -8.089 | 2.528 | 10.617 | 1.30 | 0.73 |
| ema_adx22_atr2p5 | XAUTUSDT | ema_trend | 49 | 20 | 0 | 29 | 100.0% | 29 | 24.1% | -20.432 | -8.567 | 11.865 | 1.10 | 0.35 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 272, 'trend_ema_filter': 12, 'risk_gate': 5, 'rr_net_failed': 5}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 282, 'risk_gate': 54, 'rr_net_failed': 54, 'trend_ema_filter': 13}}

## Variant `ema_adx25_atr2p0`

H11 — ADX >= 25

- strategy: `ema_trend`; strategy_hash: `bca3a6dc1715`

- BTCUSDT [full] decisions=8717 enter=34 timeout=0 busy=12 closed=22 win=31.8% netR=-8.574 grossR=-1.311 feeR=7.263 avgR=-0.390 maxDD=-8.57 TP/SL=7/15
- BTCUSDT [dev] decisions=5664 enter=22 timeout=0 busy=8 closed=14 win=35.7% netR=-4.390 grossR=0.776 feeR=5.166 avgR=-0.314 maxDD=-8.02 TP/SL=5/9
- BTCUSDT [val] decisions=3053 enter=12 timeout=0 busy=4 closed=8 win=25.0% netR=-4.185 grossR=-2.087 feeR=2.098 avgR=-0.523 maxDD=-5.93 TP/SL=2/6
- XAUTUSDT [full] decisions=8717 enter=27 timeout=0 busy=9 closed=18 win=33.3% netR=-9.271 grossR=-0.691 feeR=8.580 avgR=-0.515 maxDD=-10.79 TP/SL=6/12
- XAUTUSDT [dev] decisions=5664 enter=14 timeout=0 busy=4 closed=10 win=30.0% netR=-6.326 grossR=-1.333 feeR=4.993 avgR=-0.633 maxDD=-6.33 TP/SL=3/7
- XAUTUSDT [val] decisions=3053 enter=13 timeout=0 busy=5 closed=8 win=37.5% netR=-2.945 grossR=0.642 feeR=3.587 avgR=-0.368 maxDD=-4.47 TP/SL=3/5

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx25_atr2p0 | dev | BTCUSDT | 14 | 35.7% | -4.390 | -0.314 | 0.776 | 5.166 | 0.37 | 1.60 | -1.37 | 1.16 | 0.65 | -1.62 | 5 | -8.02 | 5/9 |
| ema_adx25_atr2p0 | val | BTCUSDT | 8 | 25.0% | -4.185 | -0.523 | -2.087 | 2.098 | 0.26 | 1.61 | -1.23 | 1.30 | 0.43 | -1.48 | 5 | -5.93 | 2/6 |
| ema_adx25_atr2p0 | full | BTCUSDT | 22 | 31.8% | -8.574 | -0.390 | -1.311 | 7.263 | 0.33 | 1.60 | -1.32 | 1.21 | 0.57 | -1.62 | 5 | -8.57 | 7/15 |
| ema_adx25_atr2p0 | dev | XAUTUSDT | 10 | 30.0% | -6.326 | -0.633 | -1.333 | 4.993 | 0.50 | 1.40 | -1.51 | 0.93 | 0.40 | -1.60 | 4 | -6.33 | 3/7 |
| ema_adx25_atr2p0 | val | XAUTUSDT | 8 | 37.5% | -2.945 | -0.368 | 0.642 | 3.587 | 0.45 | 1.42 | -1.44 | 0.99 | 0.59 | -1.60 | 3 | -4.47 | 3/5 |
| ema_adx25_atr2p0 | full | XAUTUSDT | 18 | 33.3% | -9.271 | -0.515 | -0.691 | 8.580 | 0.48 | 1.41 | -1.48 | 0.96 | 0.48 | -1.60 | 4 | -10.79 | 6/12 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx25_atr2p0 | dev | BTCUSDT | 22 | 8 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 63.6% | 1.00 |
| ema_adx25_atr2p0 | val | BTCUSDT | 12 | 4 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| ema_adx25_atr2p0 | full | BTCUSDT | 34 | 12 | 22 | 22 | 22 | 0 | 0 | **100.0%** | 0.0% | 64.7% | 1.00 |
| ema_adx25_atr2p0 | dev | XAUTUSDT | 14 | 4 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 71.4% | 1.00 |
| ema_adx25_atr2p0 | val | XAUTUSDT | 13 | 5 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 61.5% | 1.00 |
| ema_adx25_atr2p0 | full | XAUTUSDT | 27 | 9 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx25_atr2p0 | BTCUSDT | ema_trend | 34 | 12 | 0 | 22 | 100.0% | 22 | 31.8% | -8.574 | -1.311 | 7.263 | 1.21 | 0.57 |
| ema_adx25_atr2p0 | XAUTUSDT | ema_trend | 27 | 9 | 0 | 18 | 100.0% | 18 | 33.3% | -9.271 | -0.691 | 8.580 | 0.96 | 0.48 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 301, 'trend_ema_filter': 12, 'risk_gate': 6, 'rr_net_failed': 6}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 316, 'risk_gate': 42, 'rr_net_failed': 42, 'trend_ema_filter': 13}}

## Variant `ema_adx28_atr2p0`

H12 — ADX >= 28

- strategy: `ema_trend`; strategy_hash: `bfecdf201fba`

- BTCUSDT [full] decisions=8717 enter=18 timeout=0 busy=6 closed=12 win=41.7% netR=-0.993 grossR=2.779 feeR=3.772 avgR=-0.083 maxDD=-3.50 TP/SL=5/7
- BTCUSDT [dev] decisions=5664 enter=10 timeout=0 busy=3 closed=7 win=42.9% netR=-0.712 grossR=1.866 feeR=2.578 avgR=-0.102 maxDD=-3.00 TP/SL=3/4
- BTCUSDT [val] decisions=3053 enter=8 timeout=0 busy=3 closed=5 win=40.0% netR=-0.281 grossR=0.913 feeR=1.194 avgR=-0.056 maxDD=-3.50 TP/SL=2/3
- XAUTUSDT [full] decisions=8717 enter=16 timeout=0 busy=3 closed=13 win=30.8% netR=-7.838 grossR=-1.467 feeR=6.371 avgR=-0.603 maxDD=-7.84 TP/SL=4/9
- XAUTUSDT [dev] decisions=5664 enter=8 timeout=0 busy=1 closed=7 win=28.6% netR=-4.692 grossR=-1.210 feeR=3.482 avgR=-0.670 maxDD=-6.01 TP/SL=2/5
- XAUTUSDT [val] decisions=3053 enter=8 timeout=0 busy=2 closed=6 win=33.3% netR=-3.146 grossR=-0.257 feeR=2.889 avgR=-0.524 maxDD=-3.15 TP/SL=2/4

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p0 | dev | BTCUSDT | 7 | 42.9% | -0.712 | -0.102 | 1.866 | 2.578 | 0.37 | 1.60 | -1.38 | 1.16 | 0.87 | -1.62 | 2 | -3.00 | 3/4 |
| ema_adx28_atr2p0 | val | BTCUSDT | 5 | 40.0% | -0.281 | -0.056 | 0.913 | 1.194 | 0.24 | 1.61 | -1.17 | 1.38 | 0.92 | -1.29 | 3 | -3.50 | 2/3 |
| ema_adx28_atr2p0 | full | BTCUSDT | 12 | 41.7% | -0.993 | -0.083 | 2.779 | 3.772 | 0.31 | 1.61 | -1.29 | 1.25 | 0.89 | -1.62 | 3 | -3.50 | 5/7 |
| ema_adx28_atr2p0 | dev | XAUTUSDT | 7 | 28.6% | -4.692 | -0.670 | -1.210 | 3.482 | 0.50 | 1.41 | -1.50 | 0.94 | 0.38 | -1.60 | 4 | -6.01 | 2/5 |
| ema_adx28_atr2p0 | val | XAUTUSDT | 6 | 33.3% | -3.146 | -0.524 | -0.257 | 2.889 | 0.48 | 1.37 | -1.47 | 0.93 | 0.47 | -1.60 | 2 | -3.15 | 2/4 |
| ema_adx28_atr2p0 | full | XAUTUSDT | 13 | 30.8% | -7.838 | -0.603 | -1.467 | 6.371 | 0.49 | 1.39 | -1.49 | 0.93 | 0.42 | -1.60 | 4 | -7.84 | 4/9 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p0 | dev | BTCUSDT | 10 | 3 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 70.0% | 1.00 |
| ema_adx28_atr2p0 | val | BTCUSDT | 8 | 3 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 62.5% | 1.00 |
| ema_adx28_atr2p0 | full | BTCUSDT | 18 | 6 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| ema_adx28_atr2p0 | dev | XAUTUSDT | 8 | 1 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 87.5% | 1.00 |
| ema_adx28_atr2p0 | val | XAUTUSDT | 8 | 2 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 75.0% | 1.00 |
| ema_adx28_atr2p0 | full | XAUTUSDT | 16 | 3 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 81.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p0 | BTCUSDT | ema_trend | 18 | 6 | 0 | 12 | 100.0% | 12 | 41.7% | -0.993 | 2.779 | 3.772 | 1.25 | 0.89 |
| ema_adx28_atr2p0 | XAUTUSDT | ema_trend | 16 | 3 | 0 | 13 | 100.0% | 13 | 30.8% | -7.838 | -1.467 | 6.371 | 0.93 | 0.42 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 319, 'trend_ema_filter': 12, 'risk_gate': 4, 'rr_net_failed': 4}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 346, 'risk_gate': 23, 'rr_net_failed': 23, 'trend_ema_filter': 13}}

## Variant `ema_adx22_atr2p0_age2`

H13 — cross_max_age 2 (fresher cross only)

- strategy: `ema_trend`; strategy_hash: `faca6e147dd4`

- BTCUSDT [full] decisions=8717 enter=27 timeout=0 busy=1 closed=26 win=38.5% netR=-5.152 grossR=3.560 feeR=8.712 avgR=-0.198 maxDD=-6.94 TP/SL=10/16
- BTCUSDT [dev] decisions=5664 enter=16 timeout=0 busy=1 closed=15 win=40.0% netR=-3.408 grossR=2.679 feeR=6.087 avgR=-0.227 maxDD=-6.94 TP/SL=6/9
- BTCUSDT [val] decisions=3053 enter=11 timeout=0 busy=0 closed=11 win=36.4% netR=-1.744 grossR=0.880 feeR=2.624 avgR=-0.159 maxDD=-4.14 TP/SL=4/7
- XAUTUSDT [full] decisions=8717 enter=19 timeout=0 busy=0 closed=19 win=36.8% netR=-7.432 grossR=1.365 feeR=8.797 avgR=-0.391 maxDD=-10.23 TP/SL=7/12
- XAUTUSDT [dev] decisions=5664 enter=11 timeout=0 busy=0 closed=11 win=45.5% netR=-1.557 grossR=3.622 feeR=5.179 avgR=-0.142 maxDD=-4.36 TP/SL=5/6
- XAUTUSDT [val] decisions=3053 enter=8 timeout=0 busy=0 closed=8 win=25.0% netR=-5.875 grossR=-2.257 feeR=3.618 avgR=-0.734 maxDD=-5.88 TP/SL=2/6

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0_age2 | dev | BTCUSDT | 15 | 40.0% | -3.408 | -0.227 | 2.679 | 6.087 | 0.41 | 1.54 | -1.41 | 1.10 | 0.73 | -1.62 | 4 | -6.94 | 6/9 |
| ema_adx22_atr2p0_age2 | val | BTCUSDT | 11 | 36.4% | -1.744 | -0.159 | 0.880 | 2.624 | 0.24 | 1.75 | -1.25 | 1.40 | 0.80 | -1.59 | 3 | -4.14 | 4/7 |
| ema_adx22_atr2p0_age2 | full | BTCUSDT | 26 | 38.5% | -5.152 | -0.198 | 3.560 | 8.712 | 0.34 | 1.63 | -1.34 | 1.22 | 0.76 | -1.62 | 4 | -6.94 | 10/16 |
| ema_adx22_atr2p0_age2 | dev | XAUTUSDT | 11 | 45.5% | -1.557 | -0.142 | 3.622 | 5.179 | 0.47 | 1.46 | -1.48 | 0.99 | 0.82 | -1.58 | 3 | -4.36 | 5/6 |
| ema_adx22_atr2p0_age2 | val | XAUTUSDT | 8 | 25.0% | -5.875 | -0.734 | -2.257 | 3.618 | 0.45 | 1.37 | -1.44 | 0.95 | 0.32 | -1.60 | 4 | -5.88 | 2/6 |
| ema_adx22_atr2p0_age2 | full | XAUTUSDT | 19 | 36.8% | -7.432 | -0.391 | 1.365 | 8.797 | 0.46 | 1.44 | -1.46 | 0.99 | 0.58 | -1.60 | 5 | -10.23 | 7/12 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_age2 | dev | BTCUSDT | 16 | 1 | 15 | 15 | 15 | 0 | 0 | **100.0%** | 0.0% | 93.8% | 1.00 |
| ema_adx22_atr2p0_age2 | val | BTCUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0_age2 | full | BTCUSDT | 27 | 1 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 96.3% | 1.00 |
| ema_adx22_atr2p0_age2 | dev | XAUTUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0_age2 | val | XAUTUSDT | 8 | 0 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0_age2 | full | XAUTUSDT | 19 | 0 | 19 | 19 | 19 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_age2 | BTCUSDT | ema_trend | 27 | 1 | 0 | 26 | 100.0% | 26 | 38.5% | -5.152 | 3.560 | 8.712 | 1.22 | 0.76 |
| ema_adx22_atr2p0_age2 | XAUTUSDT | ema_trend | 19 | 0 | 0 | 19 | 100.0% | 19 | 36.8% | -7.432 | 1.365 | 8.797 | 0.99 | 0.58 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7870, 'macro_filter': 658, 'micro_adx_low': 153, 'risk_gate': 6, 'rr_net_failed': 6, 'trend_ema_filter': 3}, 'XAUTUSDT': {'no_cross': 7848, 'macro_filter': 662, 'micro_adx_low': 155, 'risk_gate': 30, 'rr_net_failed': 30, 'trend_ema_filter': 3}}

## Variant `ema_adx22_atr2p0_trend200`

H14 — trend EMA 200 instead of 55

- strategy: `ema_trend`; strategy_hash: `d22273c4db36`

- BTCUSDT [full] decisions=8717 enter=61 timeout=0 busy=24 closed=37 win=37.8% netR=-8.582 grossR=4.372 feeR=12.955 avgR=-0.232 maxDD=-14.22 TP/SL=14/23
- BTCUSDT [dev] decisions=5664 enter=37 timeout=0 busy=14 closed=23 win=34.8% netR=-8.818 grossR=0.601 feeR=9.418 avgR=-0.383 maxDD=-14.22 TP/SL=8/15
- BTCUSDT [val] decisions=3053 enter=24 timeout=0 busy=10 closed=14 win=42.9% netR=0.235 grossR=3.772 feeR=3.537 avgR=0.017 maxDD=-3.65 TP/SL=6/8
- XAUTUSDT [full] decisions=8717 enter=40 timeout=0 busy=15 closed=25 win=36.0% netR=-10.535 grossR=1.141 feeR=11.676 avgR=-0.421 maxDD=-15.00 TP/SL=9/16
- XAUTUSDT [dev] decisions=5664 enter=23 timeout=0 busy=8 closed=15 win=40.0% netR=-4.804 grossR=2.499 feeR=7.303 avgR=-0.320 maxDD=-7.75 TP/SL=6/9
- XAUTUSDT [val] decisions=3053 enter=17 timeout=0 busy=7 closed=10 win=30.0% netR=-5.732 grossR=-1.358 feeR=4.374 avgR=-0.573 maxDD=-7.26 TP/SL=3/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0_trend200 | dev | BTCUSDT | 23 | 34.8% | -8.818 | -0.383 | 0.601 | 9.418 | 0.41 | 1.58 | -1.43 | 1.11 | 0.59 | -1.63 | 5 | -14.22 | 8/15 |
| ema_adx22_atr2p0_trend200 | val | BTCUSDT | 14 | 42.9% | 0.235 | 0.017 | 3.772 | 3.537 | 0.25 | 1.69 | -1.24 | 1.36 | 1.02 | -1.59 | 3 | -3.65 | 6/8 |
| ema_adx22_atr2p0_trend200 | full | BTCUSDT | 37 | 37.8% | -8.582 | -0.232 | 4.372 | 12.955 | 0.35 | 1.63 | -1.37 | 1.19 | 0.73 | -1.63 | 5 | -14.22 | 14/23 |
| ema_adx22_atr2p0_trend200 | dev | XAUTUSDT | 15 | 40.0% | -4.804 | -0.320 | 2.499 | 7.303 | 0.49 | 1.45 | -1.50 | 0.97 | 0.64 | -1.60 | 4 | -7.75 | 6/9 |
| ema_adx22_atr2p0_trend200 | val | XAUTUSDT | 10 | 30.0% | -5.732 | -0.573 | -1.358 | 4.374 | 0.44 | 1.42 | -1.43 | 1.00 | 0.43 | -1.60 | 4 | -7.26 | 3/7 |
| ema_adx22_atr2p0_trend200 | full | XAUTUSDT | 25 | 36.0% | -10.535 | -0.421 | 1.141 | 11.676 | 0.47 | 1.44 | -1.47 | 0.98 | 0.55 | -1.60 | 6 | -15.00 | 9/16 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_trend200 | dev | BTCUSDT | 37 | 14 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 62.2% | 1.00 |
| ema_adx22_atr2p0_trend200 | val | BTCUSDT | 24 | 10 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 58.3% | 1.00 |
| ema_adx22_atr2p0_trend200 | full | BTCUSDT | 61 | 24 | 37 | 37 | 37 | 0 | 0 | **100.0%** | 0.0% | 60.7% | 1.00 |
| ema_adx22_atr2p0_trend200 | dev | XAUTUSDT | 23 | 8 | 15 | 15 | 15 | 0 | 0 | **100.0%** | 0.0% | 65.2% | 1.00 |
| ema_adx22_atr2p0_trend200 | val | XAUTUSDT | 17 | 7 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 58.8% | 1.00 |
| ema_adx22_atr2p0_trend200 | full | XAUTUSDT | 40 | 15 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 62.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_trend200 | BTCUSDT | ema_trend | 61 | 24 | 0 | 37 | 100.0% | 37 | 37.8% | -8.582 | 4.372 | 12.955 | 1.19 | 0.73 |
| ema_adx22_atr2p0_trend200 | XAUTUSDT | ema_trend | 40 | 15 | 0 | 25 | 100.0% | 25 | 36.0% | -10.535 | 1.141 | 11.676 | 0.98 | 0.55 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 278, 'risk_gate': 10, 'rr_net_failed': 10, 'trend_ema_filter': 4}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 288, 'risk_gate': 66, 'rr_net_failed': 66, 'trend_ema_filter': 4}}

## Variant `ema_adx22_atr2p0_no_trend`

H15 — drop price-vs-EMA-trend filter

- strategy: `ema_trend`; strategy_hash: `de25faaaf05b`

- BTCUSDT [full] decisions=8717 enter=61 timeout=0 busy=24 closed=37 win=37.8% netR=-8.582 grossR=4.372 feeR=12.955 avgR=-0.232 maxDD=-14.22 TP/SL=14/23
- BTCUSDT [dev] decisions=5664 enter=37 timeout=0 busy=14 closed=23 win=34.8% netR=-8.818 grossR=0.601 feeR=9.418 avgR=-0.383 maxDD=-14.22 TP/SL=8/15
- BTCUSDT [val] decisions=3053 enter=24 timeout=0 busy=10 closed=14 win=42.9% netR=0.235 grossR=3.772 feeR=3.537 avgR=0.017 maxDD=-3.65 TP/SL=6/8
- XAUTUSDT [full] decisions=8717 enter=40 timeout=0 busy=15 closed=25 win=36.0% netR=-10.535 grossR=1.141 feeR=11.676 avgR=-0.421 maxDD=-15.00 TP/SL=9/16
- XAUTUSDT [dev] decisions=5664 enter=23 timeout=0 busy=8 closed=15 win=40.0% netR=-4.804 grossR=2.499 feeR=7.303 avgR=-0.320 maxDD=-7.75 TP/SL=6/9
- XAUTUSDT [val] decisions=3053 enter=17 timeout=0 busy=7 closed=10 win=30.0% netR=-5.732 grossR=-1.358 feeR=4.374 avgR=-0.573 maxDD=-7.26 TP/SL=3/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0_no_trend | dev | BTCUSDT | 23 | 34.8% | -8.818 | -0.383 | 0.601 | 9.418 | 0.41 | 1.58 | -1.43 | 1.11 | 0.59 | -1.63 | 5 | -14.22 | 8/15 |
| ema_adx22_atr2p0_no_trend | val | BTCUSDT | 14 | 42.9% | 0.235 | 0.017 | 3.772 | 3.537 | 0.25 | 1.69 | -1.24 | 1.36 | 1.02 | -1.59 | 3 | -3.65 | 6/8 |
| ema_adx22_atr2p0_no_trend | full | BTCUSDT | 37 | 37.8% | -8.582 | -0.232 | 4.372 | 12.955 | 0.35 | 1.63 | -1.37 | 1.19 | 0.73 | -1.63 | 5 | -14.22 | 14/23 |
| ema_adx22_atr2p0_no_trend | dev | XAUTUSDT | 15 | 40.0% | -4.804 | -0.320 | 2.499 | 7.303 | 0.49 | 1.45 | -1.50 | 0.97 | 0.64 | -1.60 | 4 | -7.75 | 6/9 |
| ema_adx22_atr2p0_no_trend | val | XAUTUSDT | 10 | 30.0% | -5.732 | -0.573 | -1.358 | 4.374 | 0.44 | 1.42 | -1.43 | 1.00 | 0.43 | -1.60 | 4 | -7.26 | 3/7 |
| ema_adx22_atr2p0_no_trend | full | XAUTUSDT | 25 | 36.0% | -10.535 | -0.421 | 1.141 | 11.676 | 0.47 | 1.44 | -1.47 | 0.98 | 0.55 | -1.60 | 6 | -15.00 | 9/16 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_no_trend | dev | BTCUSDT | 37 | 14 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 62.2% | 1.00 |
| ema_adx22_atr2p0_no_trend | val | BTCUSDT | 24 | 10 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 58.3% | 1.00 |
| ema_adx22_atr2p0_no_trend | full | BTCUSDT | 61 | 24 | 37 | 37 | 37 | 0 | 0 | **100.0%** | 0.0% | 60.7% | 1.00 |
| ema_adx22_atr2p0_no_trend | dev | XAUTUSDT | 23 | 8 | 15 | 15 | 15 | 0 | 0 | **100.0%** | 0.0% | 65.2% | 1.00 |
| ema_adx22_atr2p0_no_trend | val | XAUTUSDT | 17 | 7 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 58.8% | 1.00 |
| ema_adx22_atr2p0_no_trend | full | XAUTUSDT | 40 | 15 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 62.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_no_trend | BTCUSDT | ema_trend | 61 | 24 | 0 | 37 | 100.0% | 37 | 37.8% | -8.582 | 4.372 | 12.955 | 1.19 | 0.73 |
| ema_adx22_atr2p0_no_trend | XAUTUSDT | ema_trend | 40 | 15 | 0 | 25 | 100.0% | 25 | 36.0% | -10.535 | 1.141 | 11.676 | 0.98 | 0.55 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 282, 'risk_gate': 10, 'rr_net_failed': 10}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 292, 'risk_gate': 66, 'rr_net_failed': 66}}

