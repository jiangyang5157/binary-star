# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round6_side.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT']; observations={'BTCUSDT': 34654}; read_mode=none; fixed SL/TP; elapsed=23.3s.

## Variant `ema_age2_long`

age2 + allow_side=long (exploratory side ablation)

- strategy: `ema_trend`; strategy_hash: `0b33b8e3a1b7`

- BTCUSDT [full] decisions=34654 enter=23 timeout=0 busy=1 closed=22 win=54.5% netR=7.874 grossR=13.646 feeR=5.772 avgR=0.358 maxDD=-4.43 TP/SL=12/10
- BTCUSDT [dev] decisions=31584 enter=23 timeout=0 busy=1 closed=22 win=54.5% netR=7.874 grossR=13.646 feeR=5.772 avgR=0.358 maxDD=-4.43 TP/SL=12/10
- BTCUSDT [val] decisions=3070 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- BTCUSDT [old] decisions=17280 enter=10 timeout=0 busy=0 closed=10 win=50.0% netR=2.336 grossR=4.862 feeR=2.526 avgR=0.234 maxDD=-4.43 TP/SL=5/5
- BTCUSDT [new] decisions=17374 enter=13 timeout=0 busy=1 closed=12 win=58.3% netR=5.538 grossR=8.785 feeR=3.247 avgR=0.461 maxDD=-3.99 TP/SL=7/5

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_age2_long | dev | BTCUSDT | 22 | 54.5% | 7.874 | 0.358 | 13.646 | 5.772 | 0.26 | 1.70 | -1.25 | 1.36 | 1.63 | -1.50 | 3 | -4.43 | 12/10 |
| ema_age2_long | val | BTCUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_age2_long | full | BTCUSDT | 22 | 54.5% | 7.874 | 0.358 | 13.646 | 5.772 | 0.26 | 1.70 | -1.25 | 1.36 | 1.63 | -1.50 | 3 | -4.43 | 12/10 |
| ema_age2_long | old | BTCUSDT | 10 | 50.0% | 2.336 | 0.234 | 4.862 | 2.526 | 0.25 | 1.68 | -1.21 | 1.39 | 1.39 | -1.26 | 3 | -4.43 | 5/5 |
| ema_age2_long | new | BTCUSDT | 12 | 58.3% | 5.538 | 0.461 | 8.785 | 3.247 | 0.27 | 1.72 | -1.29 | 1.33 | 1.86 | -1.50 | 3 | -3.99 | 7/5 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_age2_long | dev | BTCUSDT | 23 | 1 | 22 | 22 | 22 | 0 | 0 | **100.0%** | 0.0% | 95.7% | 1.00 |
| ema_age2_long | val | BTCUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_age2_long | full | BTCUSDT | 23 | 1 | 22 | 22 | 22 | 0 | 0 | **100.0%** | 0.0% | 95.7% | 1.00 |
| ema_age2_long | old | BTCUSDT | 10 | 0 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_age2_long | new | BTCUSDT | 13 | 1 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 92.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_age2_long | BTCUSDT | ema_trend | 23 | 1 | 0 | 22 | 100.0% | 22 | 54.5% | 7.874 | 13.646 | 5.772 | 1.36 | 1.63 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 31374, 'side_filter': 1638, 'macro_filter': 1312, 'micro_adx_low': 299, 'trend_ema_filter': 5, 'risk_gate': 3, 'rr_net_failed': 3}}

## Variant `ema_age2_short`

age2 + allow_side=short

- strategy: `ema_trend`; strategy_hash: `45dd335d4480`

- BTCUSDT [full] decisions=34654 enter=22 timeout=0 busy=0 closed=22 win=31.8% netR=-5.460 grossR=-1.237 feeR=4.223 avgR=-0.248 maxDD=-5.78 TP/SL=7/15
- BTCUSDT [dev] decisions=31584 enter=19 timeout=0 busy=0 closed=19 win=31.6% netR=-5.078 grossR=-1.212 feeR=3.866 avgR=-0.267 maxDD=-5.39 TP/SL=6/13
- BTCUSDT [val] decisions=3070 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.382 grossR=-0.025 feeR=0.357 avgR=-0.127 maxDD=-2.17 TP/SL=1/2
- BTCUSDT [old] decisions=17280 enter=13 timeout=0 busy=0 closed=13 win=38.5% netR=-0.928 grossR=1.847 feeR=2.775 avgR=-0.071 maxDD=-4.03 TP/SL=5/8
- BTCUSDT [new] decisions=17374 enter=9 timeout=0 busy=0 closed=9 win=22.2% netR=-4.532 grossR=-3.083 feeR=1.448 avgR=-0.504 maxDD=-4.53 TP/SL=2/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_age2_short | dev | BTCUSDT | 19 | 31.6% | -5.078 | -0.267 | -1.212 | 3.866 | 0.20 | 1.64 | -1.15 | 1.43 | 0.66 | -1.24 | 4 | -5.39 | 6/13 |
| ema_age2_short | val | BTCUSDT | 3 | 33.3% | -0.382 | -0.127 | -0.025 | 0.357 | 0.12 | 1.79 | -1.08 | 1.65 | 0.82 | -1.11 | 2 | -2.17 | 1/2 |
| ema_age2_short | full | BTCUSDT | 22 | 31.8% | -5.460 | -0.248 | -1.237 | 4.223 | 0.19 | 1.66 | -1.14 | 1.46 | 0.68 | -1.24 | 4 | -5.78 | 7/15 |
| ema_age2_short | old | BTCUSDT | 13 | 38.5% | -0.928 | -0.071 | 1.847 | 2.775 | 0.21 | 1.65 | -1.15 | 1.44 | 0.90 | -1.24 | 3 | -4.03 | 5/8 |
| ema_age2_short | new | BTCUSDT | 9 | 22.2% | -4.532 | -0.504 | -3.083 | 1.448 | 0.16 | 1.67 | -1.13 | 1.49 | 0.43 | -1.21 | 3 | -4.53 | 2/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_age2_short | dev | BTCUSDT | 19 | 0 | 19 | 19 | 19 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_age2_short | val | BTCUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_age2_short | full | BTCUSDT | 22 | 0 | 22 | 22 | 22 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_age2_short | old | BTCUSDT | 13 | 0 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_age2_short | new | BTCUSDT | 9 | 0 | 9 | 9 | 9 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_age2_short | BTCUSDT | ema_trend | 22 | 0 | 0 | 22 | 100.0% | 22 | 31.8% | -5.460 | -1.237 | 4.223 | 1.46 | 0.68 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 31374, 'side_filter': 1642, 'macro_filter': 1263, 'micro_adx_low': 347, 'trend_ema_filter': 6}}

## Variant `ema_wide_long_age4`

exploratory: long-only, age<=4, ADX28, ATR2.5

- strategy: `ema_trend`; strategy_hash: `7379003c54a7`

- BTCUSDT [full] decisions=34654 enter=40 timeout=0 busy=14 closed=26 win=50.0% netR=5.970 grossR=12.622 feeR=6.653 avgR=0.230 maxDD=-5.84 TP/SL=13/13
- BTCUSDT [dev] decisions=31584 enter=40 timeout=0 busy=14 closed=26 win=50.0% netR=5.970 grossR=12.622 feeR=6.653 avgR=0.230 maxDD=-5.84 TP/SL=13/13
- BTCUSDT [val] decisions=3070 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- BTCUSDT [old] decisions=17280 enter=18 timeout=0 busy=6 closed=12 win=50.0% netR=2.866 grossR=5.838 feeR=2.972 avgR=0.239 maxDD=-4.43 TP/SL=6/6
- BTCUSDT [new] decisions=17374 enter=22 timeout=0 busy=8 closed=14 win=50.0% netR=3.104 grossR=6.785 feeR=3.681 avgR=0.222 maxDD=-5.84 TP/SL=7/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_wide_long_age4 | dev | BTCUSDT | 26 | 50.0% | 5.970 | 0.230 | 12.622 | 6.653 | 0.26 | 1.70 | -1.24 | 1.37 | 1.37 | -1.50 | 3 | -5.84 | 13/13 |
| ema_wide_long_age4 | val | BTCUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_wide_long_age4 | full | BTCUSDT | 26 | 50.0% | 5.970 | 0.230 | 12.622 | 6.653 | 0.26 | 1.70 | -1.24 | 1.37 | 1.37 | -1.50 | 3 | -5.84 | 13/13 |
| ema_wide_long_age4 | old | BTCUSDT | 12 | 50.0% | 2.866 | 0.239 | 5.838 | 2.972 | 0.25 | 1.69 | -1.21 | 1.39 | 1.39 | -1.26 | 3 | -4.43 | 6/6 |
| ema_wide_long_age4 | new | BTCUSDT | 14 | 50.0% | 3.104 | 0.222 | 6.785 | 3.681 | 0.26 | 1.72 | -1.27 | 1.35 | 1.35 | -1.50 | 3 | -5.84 | 7/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_wide_long_age4 | dev | BTCUSDT | 40 | 14 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 65.0% | 1.00 |
| ema_wide_long_age4 | val | BTCUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_wide_long_age4 | full | BTCUSDT | 40 | 14 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 65.0% | 1.00 |
| ema_wide_long_age4 | old | BTCUSDT | 18 | 6 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| ema_wide_long_age4 | new | BTCUSDT | 22 | 8 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 63.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_wide_long_age4 | BTCUSDT | ema_trend | 40 | 14 | 0 | 26 | 100.0% | 26 | 50.0% | 5.970 | 12.622 | 6.653 | 1.37 | 1.37 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 28479, 'side_filter': 3089, 'macro_filter': 2468, 'micro_adx_low': 555, 'trend_ema_filter': 19, 'risk_gate': 4, 'rr_net_failed': 4}}

## Variant `ema_wide_long_adx25`

exploratory: long-only, age<=4, ADX25, ATR2.5

- strategy: `ema_trend`; strategy_hash: `ecf7b5fac391`

- BTCUSDT [full] decisions=34654 enter=80 timeout=0 busy=32 closed=48 win=37.5% netR=-6.993 grossR=5.460 feeR=12.453 avgR=-0.146 maxDD=-11.32 TP/SL=18/30
- BTCUSDT [dev] decisions=31584 enter=80 timeout=0 busy=32 closed=48 win=37.5% netR=-6.993 grossR=5.460 feeR=12.453 avgR=-0.146 maxDD=-11.32 TP/SL=18/30
- BTCUSDT [val] decisions=3070 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- BTCUSDT [old] decisions=17280 enter=38 timeout=0 busy=13 closed=25 win=36.0% netR=-4.051 grossR=1.769 feeR=5.820 avgR=-0.162 maxDD=-10.02 TP/SL=9/16
- BTCUSDT [new] decisions=17374 enter=42 timeout=0 busy=19 closed=23 win=39.1% netR=-2.942 grossR=3.692 feeR=6.633 avgR=-0.128 maxDD=-11.32 TP/SL=9/14

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_wide_long_adx25 | dev | BTCUSDT | 48 | 37.5% | -6.993 | -0.146 | 5.460 | 12.453 | 0.26 | 1.70 | -1.25 | 1.36 | 0.81 | -1.58 | 7 | -11.32 | 18/30 |
| ema_wide_long_adx25 | val | BTCUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_wide_long_adx25 | full | BTCUSDT | 48 | 37.5% | -6.993 | -0.146 | 5.460 | 12.453 | 0.26 | 1.70 | -1.25 | 1.36 | 0.81 | -1.58 | 7 | -11.32 | 18/30 |
| ema_wide_long_adx25 | old | BTCUSDT | 25 | 36.0% | -4.051 | -0.162 | 1.769 | 5.820 | 0.23 | 1.71 | -1.21 | 1.41 | 0.79 | -1.32 | 7 | -10.02 | 9/16 |
| ema_wide_long_adx25 | new | BTCUSDT | 23 | 39.1% | -2.942 | -0.128 | 3.692 | 6.633 | 0.29 | 1.69 | -1.30 | 1.30 | 0.84 | -1.58 | 7 | -11.32 | 9/14 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_wide_long_adx25 | dev | BTCUSDT | 80 | 32 | 48 | 48 | 48 | 0 | 0 | **100.0%** | 0.0% | 60.0% | 1.00 |
| ema_wide_long_adx25 | val | BTCUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_wide_long_adx25 | full | BTCUSDT | 80 | 32 | 48 | 48 | 48 | 0 | 0 | **100.0%** | 0.0% | 60.0% | 1.00 |
| ema_wide_long_adx25 | old | BTCUSDT | 38 | 13 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 65.8% | 1.00 |
| ema_wide_long_adx25 | new | BTCUSDT | 42 | 19 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 54.8% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_wide_long_adx25 | BTCUSDT | ema_trend | 80 | 32 | 0 | 48 | 100.0% | 48 | 37.5% | -6.993 | 5.460 | 12.453 | 1.36 | 0.81 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 28479, 'side_filter': 3089, 'macro_filter': 2468, 'micro_adx_low': 514, 'trend_ema_filter': 19, 'risk_gate': 5, 'rr_net_failed': 5}}

