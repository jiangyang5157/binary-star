# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round2.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 17373, 'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=20.0s.

## Variant `ema_adx22_atr2p0`

H6 — ADX>=22 + ATR stop 2.0 (trend quality + cost geometry)

- strategy: `ema_trend`; strategy_hash: `6a8f78e730a1`

- BTCUSDT [full] decisions=17373 enter=154 timeout=0 busy=62 closed=92 win=40.2% netR=-11.456 grossR=17.395 feeR=28.851 avgR=-0.125 maxDD=-24.04 TP/SL=37/55
- BTCUSDT [dev] decisions=14304 enter=130 timeout=0 busy=52 closed=78 win=39.7% netR=-11.691 grossR=13.623 feeR=25.315 avgR=-0.150 maxDD=-24.04 TP/SL=31/47
- BTCUSDT [val] decisions=3069 enter=24 timeout=0 busy=10 closed=14 win=42.9% netR=0.235 grossR=3.772 feeR=3.537 avgR=0.017 maxDD=-3.65 TP/SL=6/8
- XAUTUSDT [full] decisions=12161 enter=60 timeout=0 busy=23 closed=37 win=37.8% netR=-13.429 grossR=3.656 feeR=17.085 avgR=-0.363 maxDD=-17.88 TP/SL=14/23
- XAUTUSDT [dev] decisions=9092 enter=43 timeout=0 busy=16 closed=27 win=40.7% netR=-7.697 grossR=5.014 feeR=12.712 avgR=-0.285 maxDD=-10.63 TP/SL=11/16
- XAUTUSDT [val] decisions=3069 enter=17 timeout=0 busy=7 closed=10 win=30.0% netR=-5.732 grossR=-1.358 feeR=4.374 avgR=-0.573 maxDD=-7.26 TP/SL=3/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0 | dev | BTCUSDT | 78 | 39.7% | -11.691 | -0.150 | 13.623 | 25.315 | 0.32 | 1.62 | -1.32 | 1.23 | 0.81 | -1.63 | 7 | -24.04 | 31/47 |
| ema_adx22_atr2p0 | val | BTCUSDT | 14 | 42.9% | 0.235 | 0.017 | 3.772 | 3.537 | 0.25 | 1.69 | -1.24 | 1.36 | 1.02 | -1.59 | 3 | -3.65 | 6/8 |
| ema_adx22_atr2p0 | full | BTCUSDT | 92 | 40.2% | -11.456 | -0.125 | 17.395 | 28.851 | 0.31 | 1.63 | -1.31 | 1.25 | 0.84 | -1.63 | 7 | -24.04 | 37/55 |
| ema_adx22_atr2p0 | dev | XAUTUSDT | 27 | 40.7% | -7.697 | -0.285 | 5.014 | 12.712 | 0.47 | 1.47 | -1.49 | 0.99 | 0.68 | -1.60 | 4 | -10.63 | 11/16 |
| ema_adx22_atr2p0 | val | XAUTUSDT | 10 | 30.0% | -5.732 | -0.573 | -1.358 | 4.374 | 0.44 | 1.42 | -1.43 | 1.00 | 0.43 | -1.60 | 4 | -7.26 | 3/7 |
| ema_adx22_atr2p0 | full | XAUTUSDT | 37 | 37.8% | -13.429 | -0.363 | 3.656 | 17.085 | 0.46 | 1.46 | -1.47 | 0.99 | 0.60 | -1.60 | 6 | -17.88 | 14/23 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0 | dev | BTCUSDT | 130 | 52 | 78 | 78 | 78 | 0 | 0 | **100.0%** | 0.0% | 60.0% | 1.00 |
| ema_adx22_atr2p0 | val | BTCUSDT | 24 | 10 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 58.3% | 1.00 |
| ema_adx22_atr2p0 | full | BTCUSDT | 154 | 62 | 92 | 92 | 92 | 0 | 0 | **100.0%** | 0.0% | 59.7% | 1.00 |
| ema_adx22_atr2p0 | dev | XAUTUSDT | 43 | 16 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 62.8% | 1.00 |
| ema_adx22_atr2p0 | val | XAUTUSDT | 17 | 7 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 58.8% | 1.00 |
| ema_adx22_atr2p0 | full | XAUTUSDT | 60 | 23 | 37 | 37 | 37 | 0 | 0 | **100.0%** | 0.0% | 61.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0 | BTCUSDT | ema_trend | 154 | 62 | 0 | 92 | 100.0% | 92 | 40.2% | -11.456 | 17.395 | 28.851 | 1.25 | 0.84 |
| ema_adx22_atr2p0 | XAUTUSDT | ema_trend | 60 | 23 | 0 | 37 | 100.0% | 37 | 37.8% | -13.429 | 3.656 | 17.085 | 0.99 | 0.60 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 14264, 'macro_filter': 2430, 'micro_adx_low': 490, 'trend_ema_filter': 20, 'risk_gate': 15, 'rr_net_failed': 15}, 'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 368, 'risk_gate': 73, 'rr_net_failed': 73, 'trend_ema_filter': 17}}

## Variant `ema_adx22_target3r`

H7 — ADX>=22 + target 3R (low win / high payoff test)

- strategy: `ema_trend`; strategy_hash: `0f3d2dab7d5c`

- BTCUSDT [full] decisions=17373 enter=164 timeout=0 busy=61 closed=103 win=29.1% netR=-33.172 grossR=14.367 feeR=47.540 avgR=-0.322 maxDD=-49.48 TP/SL=30/73
- BTCUSDT [dev] decisions=14304 enter=140 timeout=0 busy=50 closed=90 win=27.8% netR=-35.467 grossR=7.749 feeR=43.216 avgR=-0.394 maxDD=-49.48 TP/SL=25/65
- BTCUSDT [val] decisions=3069 enter=24 timeout=0 busy=11 closed=13 win=38.5% netR=2.295 grossR=6.618 feeR=4.323 avgR=0.177 maxDD=-3.83 TP/SL=5/8
- XAUTUSDT [full] decisions=12161 enter=80 timeout=0 busy=31 closed=49 win=26.5% netR=-34.197 grossR=-0.049 feeR=34.148 avgR=-0.698 maxDD=-39.36 TP/SL=13/36
- XAUTUSDT [dev] decisions=9092 enter=61 timeout=0 busy=24 closed=37 win=27.0% netR=-25.844 grossR=0.653 feeR=26.497 avgR=-0.698 maxDD=-28.70 TP/SL=10/27
- XAUTUSDT [val] decisions=3069 enter=19 timeout=0 busy=7 closed=12 win=25.0% netR=-8.352 grossR=-0.702 feeR=7.650 avgR=-0.696 maxDD=-10.66 TP/SL=3/9

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_target3r | dev | BTCUSDT | 90 | 27.8% | -35.467 | -0.394 | 7.749 | 43.216 | 0.48 | 2.44 | -1.48 | 1.64 | 0.63 | -2.30 | 16 | -49.48 | 25/65 |
| ema_adx22_target3r | val | BTCUSDT | 13 | 38.5% | 2.295 | 0.177 | 6.618 | 4.323 | 0.33 | 2.56 | -1.32 | 1.95 | 1.22 | -1.77 | 3 | -3.83 | 5/8 |
| ema_adx22_target3r | full | BTCUSDT | 103 | 29.1% | -33.172 | -0.322 | 14.367 | 47.540 | 0.46 | 2.46 | -1.47 | 1.68 | 0.69 | -2.30 | 16 | -49.48 | 30/73 |
| ema_adx22_target3r | dev | XAUTUSDT | 37 | 27.0% | -25.844 | -0.698 | 0.653 | 26.497 | 0.72 | 2.07 | -1.72 | 1.20 | 0.44 | -2.17 | 6 | -28.70 | 10/27 |
| ema_adx22_target3r | val | XAUTUSDT | 12 | 25.0% | -8.352 | -0.696 | -0.702 | 7.650 | 0.64 | 2.17 | -1.65 | 1.31 | 0.44 | -1.98 | 5 | -10.66 | 3/9 |
| ema_adx22_target3r | full | XAUTUSDT | 49 | 26.5% | -34.197 | -0.698 | -0.049 | 34.148 | 0.70 | 2.09 | -1.70 | 1.23 | 0.44 | -2.17 | 11 | -39.36 | 13/36 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_target3r | dev | BTCUSDT | 140 | 50 | 90 | 90 | 90 | 0 | 0 | **100.0%** | 0.0% | 64.3% | 1.00 |
| ema_adx22_target3r | val | BTCUSDT | 24 | 11 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 54.2% | 1.00 |
| ema_adx22_target3r | full | BTCUSDT | 164 | 61 | 103 | 103 | 103 | 0 | 0 | **100.0%** | 0.0% | 62.8% | 1.00 |
| ema_adx22_target3r | dev | XAUTUSDT | 61 | 24 | 37 | 37 | 37 | 0 | 0 | **100.0%** | 0.0% | 60.7% | 1.00 |
| ema_adx22_target3r | val | XAUTUSDT | 19 | 7 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 63.2% | 1.00 |
| ema_adx22_target3r | full | XAUTUSDT | 80 | 31 | 49 | 49 | 49 | 0 | 0 | **100.0%** | 0.0% | 61.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_target3r | BTCUSDT | ema_trend | 164 | 61 | 0 | 103 | 100.0% | 103 | 29.1% | -33.172 | 14.367 | 47.540 | 1.68 | 0.69 |
| ema_adx22_target3r | XAUTUSDT | ema_trend | 80 | 31 | 0 | 49 | 100.0% | 49 | 26.5% | -34.197 | -0.049 | 34.148 | 1.23 | 0.44 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 14264, 'macro_filter': 2430, 'micro_adx_low': 490, 'trend_ema_filter': 20, 'risk_gate': 5, 'rr_net_failed': 5}, 'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 368, 'risk_gate': 53, 'rr_net_failed': 53, 'trend_ema_filter': 17}}

## Variant `ema_adx22_atr2p0_target3r`

H8 — ADX>=22 + ATR 2.0 + target 3R

- strategy: `ema_trend`; strategy_hash: `eda527df7d44`

- BTCUSDT [full] decisions=17373 enter=165 timeout=0 busy=71 closed=94 win=29.8% netR=-17.737 grossR=16.018 feeR=33.756 avgR=-0.189 maxDD=-29.56 TP/SL=28/66
- BTCUSDT [dev] decisions=14304 enter=141 timeout=0 busy=60 closed=81 win=29.6% netR=-17.216 grossR=13.273 feeR=30.489 avgR=-0.213 maxDD=-29.56 TP/SL=24/57
- BTCUSDT [val] decisions=3069 enter=24 timeout=0 busy=11 closed=13 win=30.8% netR=-0.521 grossR=2.746 feeR=3.267 avgR=-0.040 maxDD=-6.06 TP/SL=4/9
- XAUTUSDT [full] decisions=12161 enter=81 timeout=0 busy=36 closed=45 win=22.2% netR=-30.712 grossR=-6.653 feeR=24.059 avgR=-0.682 maxDD=-36.61 TP/SL=10/35
- XAUTUSDT [dev] decisions=9092 enter=62 timeout=0 busy=29 closed=33 win=21.2% netR=-24.310 grossR=-6.115 feeR=18.195 avgR=-0.737 maxDD=-27.74 TP/SL=7/26
- XAUTUSDT [val] decisions=3069 enter=19 timeout=0 busy=7 closed=12 win=25.0% netR=-6.402 grossR=-0.537 feeR=5.864 avgR=-0.533 maxDD=-8.87 TP/SL=3/9

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0_target3r | dev | BTCUSDT | 81 | 29.6% | -17.216 | -0.213 | 13.273 | 30.489 | 0.38 | 2.56 | -1.38 | 1.86 | 0.78 | -2.35 | 8 | -29.56 | 24/57 |
| ema_adx22_atr2p0_target3r | val | BTCUSDT | 13 | 30.8% | -0.521 | -0.040 | 2.746 | 3.267 | 0.25 | 2.63 | -1.23 | 2.14 | 0.95 | -1.59 | 5 | -6.06 | 4/9 |
| ema_adx22_atr2p0_target3r | full | BTCUSDT | 94 | 29.8% | -17.737 | -0.189 | 16.018 | 33.756 | 0.36 | 2.57 | -1.36 | 1.89 | 0.80 | -2.35 | 8 | -29.56 | 28/66 |
| ema_adx22_atr2p0_target3r | dev | XAUTUSDT | 33 | 21.2% | -24.310 | -0.737 | -6.115 | 18.195 | 0.55 | 2.36 | -1.57 | 1.50 | 0.40 | -2.04 | 11 | -27.74 | 7/26 |
| ema_adx22_atr2p0_target3r | val | XAUTUSDT | 12 | 25.0% | -6.402 | -0.533 | -0.537 | 5.864 | 0.49 | 2.36 | -1.50 | 1.58 | 0.53 | -1.76 | 5 | -8.87 | 3/9 |
| ema_adx22_atr2p0_target3r | full | XAUTUSDT | 45 | 22.2% | -30.712 | -0.682 | -6.653 | 24.059 | 0.53 | 2.36 | -1.55 | 1.52 | 0.43 | -2.04 | 16 | -36.61 | 10/35 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_target3r | dev | BTCUSDT | 141 | 60 | 81 | 81 | 81 | 0 | 0 | **100.0%** | 0.0% | 57.4% | 1.00 |
| ema_adx22_atr2p0_target3r | val | BTCUSDT | 24 | 11 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 54.2% | 1.00 |
| ema_adx22_atr2p0_target3r | full | BTCUSDT | 165 | 71 | 94 | 94 | 94 | 0 | 0 | **100.0%** | 0.0% | 57.0% | 1.00 |
| ema_adx22_atr2p0_target3r | dev | XAUTUSDT | 62 | 29 | 33 | 33 | 33 | 0 | 0 | **100.0%** | 0.0% | 53.2% | 1.00 |
| ema_adx22_atr2p0_target3r | val | XAUTUSDT | 19 | 7 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 63.2% | 1.00 |
| ema_adx22_atr2p0_target3r | full | XAUTUSDT | 81 | 36 | 45 | 45 | 45 | 0 | 0 | **100.0%** | 0.0% | 55.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_target3r | BTCUSDT | ema_trend | 165 | 71 | 0 | 94 | 100.0% | 94 | 29.8% | -17.737 | 16.018 | 33.756 | 1.89 | 0.80 |
| ema_adx22_atr2p0_target3r | XAUTUSDT | ema_trend | 81 | 36 | 0 | 45 | 100.0% | 45 | 22.2% | -30.712 | -6.653 | 24.059 | 1.52 | 0.43 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 14264, 'macro_filter': 2430, 'micro_adx_low': 490, 'trend_ema_filter': 20, 'risk_gate': 4, 'rr_net_failed': 4}, 'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 368, 'risk_gate': 52, 'rr_net_failed': 52, 'trend_ema_filter': 17}}

## Variant `ema_atr2p0_target3r`

H9 — ATR 2.0 + target 3R (no ADX)

- strategy: `ema_trend`; strategy_hash: `41cb81a1b6e7`

- BTCUSDT [full] decisions=17373 enter=652 timeout=0 busy=389 closed=263 win=29.3% netR=-69.072 grossR=38.340 feeR=107.411 avgR=-0.263 maxDD=-88.60 TP/SL=77/186
- BTCUSDT [dev] decisions=14304 enter=520 timeout=0 busy=305 closed=215 win=28.4% netR=-68.051 grossR=23.495 feeR=91.546 avgR=-0.317 maxDD=-79.07 TP/SL=61/154
- BTCUSDT [val] decisions=3069 enter=132 timeout=0 busy=84 closed=48 win=33.3% netR=-1.020 grossR=14.845 feeR=15.865 avgR=-0.021 maxDD=-17.12 TP/SL=16/32
- XAUTUSDT [full] decisions=12161 enter=306 timeout=0 busy=184 closed=122 win=24.6% netR=-84.732 grossR=-8.465 feeR=76.267 avgR=-0.695 maxDD=-88.07 TP/SL=30/92
- XAUTUSDT [dev] decisions=9092 enter=233 timeout=0 busy=138 closed=95 win=24.2% netR=-70.006 grossR=-8.113 feeR=61.892 avgR=-0.737 maxDD=-70.87 TP/SL=23/72
- XAUTUSDT [val] decisions=3069 enter=73 timeout=0 busy=46 closed=27 win=25.9% netR=-14.726 grossR=-0.352 feeR=14.374 avgR=-0.545 maxDD=-17.20 TP/SL=7/20

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_atr2p0_target3r | dev | BTCUSDT | 215 | 28.4% | -68.051 | -0.317 | 23.495 | 91.546 | 0.43 | 2.46 | -1.42 | 1.74 | 0.69 | -2.38 | 13 | -79.07 | 61/154 |
| ema_atr2p0_target3r | val | BTCUSDT | 48 | 33.3% | -1.020 | -0.021 | 14.845 | 15.865 | 0.33 | 2.61 | -1.34 | 1.95 | 0.98 | -1.94 | 9 | -17.12 | 16/32 |
| ema_atr2p0_target3r | full | BTCUSDT | 263 | 29.3% | -69.072 | -0.263 | 38.340 | 107.411 | 0.41 | 2.49 | -1.40 | 1.78 | 0.74 | -2.38 | 13 | -88.60 | 77/186 |
| ema_atr2p0_target3r | dev | XAUTUSDT | 95 | 24.2% | -70.006 | -0.737 | -8.113 | 61.892 | 0.65 | 2.09 | -1.64 | 1.27 | 0.41 | -2.17 | 14 | -70.87 | 23/72 |
| ema_atr2p0_target3r | val | XAUTUSDT | 27 | 25.9% | -14.726 | -0.545 | -0.352 | 14.374 | 0.53 | 2.32 | -1.55 | 1.50 | 0.52 | -2.20 | 5 | -17.20 | 7/20 |
| ema_atr2p0_target3r | full | XAUTUSDT | 122 | 24.6% | -84.732 | -0.695 | -8.465 | 76.267 | 0.63 | 2.14 | -1.62 | 1.32 | 0.43 | -2.20 | 17 | -88.07 | 30/92 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_atr2p0_target3r | dev | BTCUSDT | 520 | 305 | 215 | 215 | 215 | 0 | 0 | **100.0%** | 0.0% | 41.3% | 1.00 |
| ema_atr2p0_target3r | val | BTCUSDT | 132 | 84 | 48 | 48 | 48 | 0 | 0 | **100.0%** | 0.0% | 36.4% | 1.00 |
| ema_atr2p0_target3r | full | BTCUSDT | 652 | 389 | 263 | 263 | 263 | 0 | 0 | **100.0%** | 0.0% | 40.3% | 1.00 |
| ema_atr2p0_target3r | dev | XAUTUSDT | 233 | 138 | 95 | 95 | 95 | 0 | 0 | **100.0%** | 0.0% | 40.8% | 1.00 |
| ema_atr2p0_target3r | val | XAUTUSDT | 73 | 46 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 37.0% | 1.00 |
| ema_atr2p0_target3r | full | XAUTUSDT | 306 | 184 | 122 | 122 | 122 | 0 | 0 | **100.0%** | 0.0% | 39.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_atr2p0_target3r | BTCUSDT | ema_trend | 652 | 389 | 0 | 263 | 100.0% | 263 | 29.3% | -69.072 | 38.340 | 107.411 | 1.78 | 0.74 |
| ema_atr2p0_target3r | XAUTUSDT | ema_trend | 306 | 184 | 0 | 122 | 100.0% | 122 | 24.6% | -84.732 | -8.465 | 76.267 | 1.32 | 0.43 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 14264, 'macro_filter': 2430, 'trend_ema_filter': 20, 'risk_gate': 7, 'rr_net_failed': 7}, 'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'risk_gate': 195, 'rr_net_failed': 195, 'trend_ema_filter': 17}}

