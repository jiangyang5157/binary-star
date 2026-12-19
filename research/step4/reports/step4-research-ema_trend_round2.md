# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round2.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=16.1s.

## Variant `ema_adx22_atr2p0`

H6 — ADX>=22 + ATR stop 2.0 (trend quality + cost geometry)

- strategy: `ema_trend`; strategy_hash: `6a8f78e730a1`

- BTCUSDT [full] decisions=8717 enter=60 timeout=0 busy=24 closed=36 win=38.9% netR=-6.948 grossR=5.372 feeR=12.321 avgR=-0.193 maxDD=-12.59 TP/SL=14/22
- BTCUSDT [dev] decisions=5664 enter=36 timeout=0 busy=14 closed=22 win=36.4% netR=-7.183 grossR=1.601 feeR=8.784 avgR=-0.327 maxDD=-12.59 TP/SL=8/14
- BTCUSDT [val] decisions=3053 enter=24 timeout=0 busy=10 closed=14 win=42.9% netR=0.235 grossR=3.772 feeR=3.537 avgR=0.017 maxDD=-3.65 TP/SL=6/8
- XAUTUSDT [full] decisions=8717 enter=40 timeout=0 busy=15 closed=25 win=36.0% netR=-10.535 grossR=1.141 feeR=11.676 avgR=-0.421 maxDD=-15.00 TP/SL=9/16
- XAUTUSDT [dev] decisions=5664 enter=23 timeout=0 busy=8 closed=15 win=40.0% netR=-4.804 grossR=2.499 feeR=7.303 avgR=-0.320 maxDD=-7.75 TP/SL=6/9
- XAUTUSDT [val] decisions=3053 enter=17 timeout=0 busy=7 closed=10 win=30.0% netR=-5.732 grossR=-1.358 feeR=4.374 avgR=-0.573 maxDD=-7.26 TP/SL=3/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0 | dev | BTCUSDT | 22 | 36.4% | -7.183 | -0.327 | 1.601 | 8.784 | 0.40 | 1.58 | -1.42 | 1.12 | 0.64 | -1.63 | 5 | -12.59 | 8/14 |
| ema_adx22_atr2p0 | val | BTCUSDT | 14 | 42.9% | 0.235 | 0.017 | 3.772 | 3.537 | 0.25 | 1.69 | -1.24 | 1.36 | 1.02 | -1.59 | 3 | -3.65 | 6/8 |
| ema_adx22_atr2p0 | full | BTCUSDT | 36 | 38.9% | -6.948 | -0.193 | 5.372 | 12.321 | 0.34 | 1.63 | -1.35 | 1.20 | 0.77 | -1.63 | 5 | -12.59 | 14/22 |
| ema_adx22_atr2p0 | dev | XAUTUSDT | 15 | 40.0% | -4.804 | -0.320 | 2.499 | 7.303 | 0.49 | 1.45 | -1.50 | 0.97 | 0.64 | -1.60 | 4 | -7.75 | 6/9 |
| ema_adx22_atr2p0 | val | XAUTUSDT | 10 | 30.0% | -5.732 | -0.573 | -1.358 | 4.374 | 0.44 | 1.42 | -1.43 | 1.00 | 0.43 | -1.60 | 4 | -7.26 | 3/7 |
| ema_adx22_atr2p0 | full | XAUTUSDT | 25 | 36.0% | -10.535 | -0.421 | 1.141 | 11.676 | 0.47 | 1.44 | -1.47 | 0.98 | 0.55 | -1.60 | 6 | -15.00 | 9/16 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0 | dev | BTCUSDT | 36 | 14 | 22 | 22 | 22 | 0 | 0 | **100.0%** | 0.0% | 61.1% | 1.00 |
| ema_adx22_atr2p0 | val | BTCUSDT | 24 | 10 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 58.3% | 1.00 |
| ema_adx22_atr2p0 | full | BTCUSDT | 60 | 24 | 36 | 36 | 36 | 0 | 0 | **100.0%** | 0.0% | 60.0% | 1.00 |
| ema_adx22_atr2p0 | dev | XAUTUSDT | 23 | 8 | 15 | 15 | 15 | 0 | 0 | **100.0%** | 0.0% | 65.2% | 1.00 |
| ema_adx22_atr2p0 | val | XAUTUSDT | 17 | 7 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 58.8% | 1.00 |
| ema_adx22_atr2p0 | full | XAUTUSDT | 40 | 15 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 62.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0 | BTCUSDT | ema_trend | 60 | 24 | 0 | 36 | 100.0% | 36 | 38.9% | -6.948 | 5.372 | 12.321 | 1.20 | 0.77 |
| ema_adx22_atr2p0 | XAUTUSDT | ema_trend | 40 | 15 | 0 | 25 | 100.0% | 25 | 36.0% | -10.535 | 1.141 | 11.676 | 0.98 | 0.55 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 272, 'trend_ema_filter': 12, 'risk_gate': 9, 'rr_net_failed': 9}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 282, 'risk_gate': 63, 'rr_net_failed': 63, 'trend_ema_filter': 13}}

## Variant `ema_adx22_target3r`

H7 — ADX>=22 + target 3R (low win / high payoff test)

- strategy: `ema_trend`; strategy_hash: `0f3d2dab7d5c`

- BTCUSDT [full] decisions=8717 enter=65 timeout=0 busy=26 closed=39 win=23.1% netR=-23.852 grossR=-3.718 feeR=20.134 avgR=-0.612 maxDD=-33.55 TP/SL=9/30
- BTCUSDT [dev] decisions=5664 enter=41 timeout=0 busy=15 closed=26 win=15.4% netR=-26.147 grossR=-10.336 feeR=15.810 avgR=-1.006 maxDD=-33.55 TP/SL=4/22
- BTCUSDT [val] decisions=3053 enter=24 timeout=0 busy=11 closed=13 win=38.5% netR=2.295 grossR=6.618 feeR=4.323 avgR=0.177 maxDD=-3.83 TP/SL=5/8
- XAUTUSDT [full] decisions=8717 enter=54 timeout=0 busy=20 closed=34 win=26.5% netR=-24.434 grossR=-0.040 feeR=24.394 avgR=-0.719 maxDD=-29.57 TP/SL=9/25
- XAUTUSDT [dev] decisions=5664 enter=35 timeout=0 busy=13 closed=22 win=27.3% netR=-16.082 grossR=0.662 feeR=16.744 avgR=-0.731 maxDD=-18.91 TP/SL=6/16
- XAUTUSDT [val] decisions=3053 enter=19 timeout=0 busy=7 closed=12 win=25.0% netR=-8.352 grossR=-0.702 feeR=7.650 avgR=-0.696 maxDD=-10.66 TP/SL=3/9

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_target3r | dev | BTCUSDT | 26 | 15.4% | -26.147 | -1.006 | -10.336 | 15.810 | 0.61 | 2.49 | -1.64 | 1.52 | 0.28 | -2.24 | 16 | -33.55 | 4/22 |
| ema_adx22_target3r | val | BTCUSDT | 13 | 38.5% | 2.295 | 0.177 | 6.618 | 4.323 | 0.33 | 2.56 | -1.32 | 1.95 | 1.22 | -1.77 | 3 | -3.83 | 5/8 |
| ema_adx22_target3r | full | BTCUSDT | 39 | 23.1% | -23.852 | -0.612 | -3.718 | 20.134 | 0.52 | 2.53 | -1.55 | 1.63 | 0.49 | -2.24 | 16 | -33.55 | 9/30 |
| ema_adx22_target3r | dev | XAUTUSDT | 22 | 27.3% | -16.082 | -0.731 | 0.662 | 16.744 | 0.76 | 2.08 | -1.78 | 1.17 | 0.44 | -2.17 | 6 | -18.91 | 6/16 |
| ema_adx22_target3r | val | XAUTUSDT | 12 | 25.0% | -8.352 | -0.696 | -0.702 | 7.650 | 0.64 | 2.17 | -1.65 | 1.31 | 0.44 | -1.98 | 5 | -10.66 | 3/9 |
| ema_adx22_target3r | full | XAUTUSDT | 34 | 26.5% | -24.434 | -0.719 | -0.040 | 24.394 | 0.72 | 2.11 | -1.74 | 1.21 | 0.44 | -2.17 | 11 | -29.57 | 9/25 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_target3r | dev | BTCUSDT | 41 | 15 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 63.4% | 1.00 |
| ema_adx22_target3r | val | BTCUSDT | 24 | 11 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 54.2% | 1.00 |
| ema_adx22_target3r | full | BTCUSDT | 65 | 26 | 39 | 39 | 39 | 0 | 0 | **100.0%** | 0.0% | 60.0% | 1.00 |
| ema_adx22_target3r | dev | XAUTUSDT | 35 | 13 | 22 | 22 | 22 | 0 | 0 | **100.0%** | 0.0% | 62.9% | 1.00 |
| ema_adx22_target3r | val | XAUTUSDT | 19 | 7 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 63.2% | 1.00 |
| ema_adx22_target3r | full | XAUTUSDT | 54 | 20 | 34 | 34 | 34 | 0 | 0 | **100.0%** | 0.0% | 63.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_target3r | BTCUSDT | ema_trend | 65 | 26 | 0 | 39 | 100.0% | 39 | 23.1% | -23.852 | -3.718 | 20.134 | 1.63 | 0.49 |
| ema_adx22_target3r | XAUTUSDT | ema_trend | 54 | 20 | 0 | 34 | 100.0% | 34 | 26.5% | -24.434 | -0.040 | 24.394 | 1.21 | 0.44 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 272, 'trend_ema_filter': 12, 'risk_gate': 4, 'rr_net_failed': 4}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 282, 'risk_gate': 49, 'rr_net_failed': 49, 'trend_ema_filter': 13}}

## Variant `ema_adx22_atr2p0_target3r`

H8 — ADX>=22 + ATR 2.0 + target 3R

- strategy: `ema_trend`; strategy_hash: `eda527df7d44`

- BTCUSDT [full] decisions=8717 enter=65 timeout=0 busy=28 closed=37 win=27.0% netR=-11.842 grossR=2.293 feeR=14.135 avgR=-0.320 maxDD=-20.32 TP/SL=10/27
- BTCUSDT [dev] decisions=5664 enter=41 timeout=0 busy=17 closed=24 win=25.0% netR=-11.320 grossR=-0.452 feeR=10.868 avgR=-0.472 maxDD=-20.32 TP/SL=6/18
- BTCUSDT [val] decisions=3053 enter=24 timeout=0 busy=11 closed=13 win=30.8% netR=-0.521 grossR=2.746 feeR=3.267 avgR=-0.040 maxDD=-6.06 TP/SL=4/9
- XAUTUSDT [full] decisions=8717 enter=55 timeout=0 busy=23 closed=32 win=18.8% netR=-26.894 grossR=-9.102 feeR=17.792 avgR=-0.840 maxDD=-32.70 TP/SL=6/26
- XAUTUSDT [dev] decisions=5664 enter=36 timeout=0 busy=16 closed=20 win=15.0% netR=-20.492 grossR=-8.565 feeR=11.927 avgR=-1.025 maxDD=-23.83 TP/SL=3/17
- XAUTUSDT [val] decisions=3053 enter=19 timeout=0 busy=7 closed=12 win=25.0% netR=-6.402 grossR=-0.537 feeR=5.864 avgR=-0.533 maxDD=-8.87 TP/SL=3/9

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0_target3r | dev | BTCUSDT | 24 | 25.0% | -11.320 | -0.472 | -0.452 | 10.868 | 0.45 | 2.56 | -1.48 | 1.73 | 0.58 | -1.95 | 7 | -20.32 | 6/18 |
| ema_adx22_atr2p0_target3r | val | BTCUSDT | 13 | 30.8% | -0.521 | -0.040 | 2.746 | 3.267 | 0.25 | 2.63 | -1.23 | 2.14 | 0.95 | -1.59 | 5 | -6.06 | 4/9 |
| ema_adx22_atr2p0_target3r | full | BTCUSDT | 37 | 27.0% | -11.842 | -0.320 | 2.293 | 14.135 | 0.38 | 2.59 | -1.40 | 1.85 | 0.69 | -1.95 | 7 | -20.32 | 10/27 |
| ema_adx22_atr2p0_target3r | dev | XAUTUSDT | 20 | 15.0% | -20.492 | -1.025 | -8.565 | 11.927 | 0.60 | 2.21 | -1.59 | 1.38 | 0.24 | -2.04 | 11 | -23.83 | 3/17 |
| ema_adx22_atr2p0_target3r | val | XAUTUSDT | 12 | 25.0% | -6.402 | -0.533 | -0.537 | 5.864 | 0.49 | 2.36 | -1.50 | 1.58 | 0.53 | -1.76 | 5 | -8.87 | 3/9 |
| ema_adx22_atr2p0_target3r | full | XAUTUSDT | 32 | 18.8% | -26.894 | -0.840 | -9.102 | 17.792 | 0.56 | 2.28 | -1.56 | 1.46 | 0.34 | -2.04 | 16 | -32.70 | 6/26 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_target3r | dev | BTCUSDT | 41 | 17 | 24 | 24 | 24 | 0 | 0 | **100.0%** | 0.0% | 58.5% | 1.00 |
| ema_adx22_atr2p0_target3r | val | BTCUSDT | 24 | 11 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 54.2% | 1.00 |
| ema_adx22_atr2p0_target3r | full | BTCUSDT | 65 | 28 | 37 | 37 | 37 | 0 | 0 | **100.0%** | 0.0% | 56.9% | 1.00 |
| ema_adx22_atr2p0_target3r | dev | XAUTUSDT | 36 | 16 | 20 | 20 | 20 | 0 | 0 | **100.0%** | 0.0% | 55.6% | 1.00 |
| ema_adx22_atr2p0_target3r | val | XAUTUSDT | 19 | 7 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 63.2% | 1.00 |
| ema_adx22_atr2p0_target3r | full | XAUTUSDT | 55 | 23 | 32 | 32 | 32 | 0 | 0 | **100.0%** | 0.0% | 58.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_target3r | BTCUSDT | ema_trend | 65 | 28 | 0 | 37 | 100.0% | 37 | 27.0% | -11.842 | 2.293 | 14.135 | 1.85 | 0.69 |
| ema_adx22_atr2p0_target3r | XAUTUSDT | ema_trend | 55 | 23 | 0 | 32 | 100.0% | 32 | 18.8% | -26.894 | -9.102 | 17.792 | 1.46 | 0.34 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'micro_adx_low': 272, 'trend_ema_filter': 12, 'risk_gate': 4, 'rr_net_failed': 4}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'micro_adx_low': 282, 'risk_gate': 48, 'rr_net_failed': 48, 'trend_ema_filter': 13}}

## Variant `ema_atr2p0_target3r`

H9 — ATR 2.0 + target 3R (no ADX)

- strategy: `ema_trend`; strategy_hash: `41cb81a1b6e7`

- BTCUSDT [full] decisions=8717 enter=334 timeout=0 busy=197 closed=137 win=26.3% netR=-55.871 grossR=3.734 feeR=59.605 avgR=-0.408 maxDD=-70.64 TP/SL=36/101
- BTCUSDT [dev] decisions=5664 enter=202 timeout=0 busy=113 closed=89 win=22.5% netR=-54.851 grossR=-11.111 feeR=43.740 avgR=-0.616 maxDD=-61.11 TP/SL=20/69
- BTCUSDT [val] decisions=3053 enter=132 timeout=0 busy=84 closed=48 win=33.3% netR=-1.020 grossR=14.845 feeR=15.865 avgR=-0.021 maxDD=-17.12 TP/SL=16/32
- XAUTUSDT [full] decisions=8717 enter=210 timeout=0 busy=129 closed=81 win=22.2% netR=-62.048 grossR=-12.933 feeR=49.116 avgR=-0.766 maxDD=-68.86 TP/SL=18/63
- XAUTUSDT [dev] decisions=5664 enter=137 timeout=0 busy=83 closed=54 win=20.4% netR=-47.322 grossR=-12.581 feeR=34.741 avgR=-0.876 maxDD=-51.66 TP/SL=11/43
- XAUTUSDT [val] decisions=3053 enter=73 timeout=0 busy=46 closed=27 win=25.9% netR=-14.726 grossR=-0.352 feeR=14.374 avgR=-0.545 maxDD=-17.20 TP/SL=7/20

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_atr2p0_target3r | dev | BTCUSDT | 89 | 22.5% | -54.851 | -0.616 | -11.111 | 43.740 | 0.49 | 2.40 | -1.49 | 1.61 | 0.47 | -2.38 | 13 | -61.11 | 20/69 |
| ema_atr2p0_target3r | val | BTCUSDT | 48 | 33.3% | -1.020 | -0.021 | 14.845 | 15.865 | 0.33 | 2.61 | -1.34 | 1.95 | 0.98 | -1.94 | 9 | -17.12 | 16/32 |
| ema_atr2p0_target3r | full | BTCUSDT | 137 | 26.3% | -55.871 | -0.408 | 3.734 | 59.605 | 0.44 | 2.49 | -1.44 | 1.73 | 0.62 | -2.38 | 13 | -70.64 | 36/101 |
| ema_atr2p0_target3r | dev | XAUTUSDT | 54 | 20.4% | -47.322 | -0.876 | -12.581 | 34.741 | 0.64 | 2.06 | -1.63 | 1.27 | 0.32 | -2.04 | 14 | -51.66 | 11/43 |
| ema_atr2p0_target3r | val | XAUTUSDT | 27 | 25.9% | -14.726 | -0.545 | -0.352 | 14.374 | 0.53 | 2.32 | -1.55 | 1.50 | 0.52 | -2.20 | 5 | -17.20 | 7/20 |
| ema_atr2p0_target3r | full | XAUTUSDT | 81 | 22.2% | -62.048 | -0.766 | -12.933 | 49.116 | 0.61 | 2.17 | -1.60 | 1.35 | 0.39 | -2.20 | 17 | -68.86 | 18/63 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_atr2p0_target3r | dev | BTCUSDT | 202 | 113 | 89 | 89 | 89 | 0 | 0 | **100.0%** | 0.0% | 44.1% | 1.00 |
| ema_atr2p0_target3r | val | BTCUSDT | 132 | 84 | 48 | 48 | 48 | 0 | 0 | **100.0%** | 0.0% | 36.4% | 1.00 |
| ema_atr2p0_target3r | full | BTCUSDT | 334 | 197 | 137 | 137 | 137 | 0 | 0 | **100.0%** | 0.0% | 41.0% | 1.00 |
| ema_atr2p0_target3r | dev | XAUTUSDT | 137 | 83 | 54 | 54 | 54 | 0 | 0 | **100.0%** | 0.0% | 39.4% | 1.00 |
| ema_atr2p0_target3r | val | XAUTUSDT | 73 | 46 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 37.0% | 1.00 |
| ema_atr2p0_target3r | full | XAUTUSDT | 210 | 129 | 81 | 81 | 81 | 0 | 0 | **100.0%** | 0.0% | 38.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_atr2p0_target3r | BTCUSDT | ema_trend | 334 | 197 | 0 | 137 | 100.0% | 137 | 26.3% | -55.871 | 3.734 | 59.605 | 1.73 | 0.62 |
| ema_atr2p0_target3r | XAUTUSDT | ema_trend | 210 | 129 | 0 | 81 | 100.0% | 81 | 22.2% | -62.048 | -12.933 | 49.116 | 1.35 | 0.39 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'trend_ema_filter': 12, 'risk_gate': 7, 'rr_net_failed': 7}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'risk_gate': 175, 'rr_net_failed': 175, 'trend_ema_filter': 13}}

