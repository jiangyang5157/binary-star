# Step4 research run（0 LLM）

> variants=`research/step4/configs/xaut_1h4h_round1.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 1396}; read_mode=none; fixed SL/TP; elapsed=1.5s.

## Variant `xaut_1h4h_micro_short`

1h_4h: micro 1h cross short-only, ADX0, ATR2.0, TP2R

- strategy: `ema_trend`; strategy_hash: `ae5bc5383211`

- XAUTUSDT [full] decisions=1396 enter=37 timeout=0 busy=6 closed=30 win=40.0% netR=-3.802 grossR=5.156 feeR=8.958 avgR=-0.127 maxDD=-9.92 TP/SL=12/18
- XAUTUSDT [dev] decisions=1011 enter=26 timeout=0 busy=5 closed=21 win=38.1% netR=-3.711 grossR=2.480 feeR=6.191 avgR=-0.177 maxDD=-6.67 TP/SL=8/13
- XAUTUSDT [val] decisions=385 enter=11 timeout=0 busy=1 closed=9 win=44.4% netR=-0.091 grossR=2.676 feeR=2.767 avgR=-0.010 maxDD=-4.82 TP/SL=4/5
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=37 timeout=0 busy=6 closed=30 win=40.0% netR=-3.802 grossR=5.156 feeR=8.958 avgR=-0.127 maxDD=-9.92 TP/SL=12/18

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_1h4h_micro_short | dev | XAUTUSDT | 21 | 38.1% | -3.711 | -0.177 | 2.480 | 6.191 | 0.29 | 1.65 | -1.30 | 1.27 | 0.78 | -1.44 | 4 | -6.67 | 8/13 |
| xaut_1h4h_micro_short | val | XAUTUSDT | 9 | 44.4% | -0.091 | -0.010 | 2.676 | 2.767 | 0.31 | 1.61 | -1.30 | 1.23 | 0.99 | -1.38 | 3 | -4.82 | 4/5 |
| xaut_1h4h_micro_short | full | XAUTUSDT | 30 | 40.0% | -3.802 | -0.127 | 5.156 | 8.958 | 0.30 | 1.63 | -1.30 | 1.26 | 0.84 | -1.44 | 4 | -9.92 | 12/18 |
| xaut_1h4h_micro_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_1h4h_micro_short | new | XAUTUSDT | 30 | 40.0% | -3.802 | -0.127 | 5.156 | 8.958 | 0.30 | 1.63 | -1.30 | 1.26 | 0.84 | -1.44 | 4 | -9.92 | 12/18 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_micro_short | dev | XAUTUSDT | 26 | 5 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 80.8% | 1.00 |
| xaut_1h4h_micro_short | val | XAUTUSDT | 11 | 1 | 10 | 10 | 9 | 1 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |
| xaut_1h4h_micro_short | full | XAUTUSDT | 37 | 6 | 31 | 31 | 30 | 1 | 0 | **100.0%** | 0.0% | 83.8% | 1.00 |
| xaut_1h4h_micro_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_1h4h_micro_short | new | XAUTUSDT | 37 | 6 | 31 | 31 | 30 | 1 | 0 | **100.0%** | 0.0% | 83.8% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_micro_short | XAUTUSDT | ema_trend | 37 | 6 | 0 | 31 | 100.0% | 30 | 40.0% | -3.802 | 5.156 | 8.958 | 1.26 | 0.84 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'side_filter': 109, 'macro_filter': 61, 'risk_gate': 10, 'rr_net_failed': 10, 'trend_ema_filter': 1}}

## Variant `xaut_1h4h_micro_both`

1h_4h: micro 1h cross both, ADX0, ATR2.0, TP2R

- strategy: `ema_trend`; strategy_hash: `e3dc6af57940`

- XAUTUSDT [full] decisions=1396 enter=42 timeout=0 busy=6 closed=35 win=40.0% netR=-4.264 grossR=6.028 feeR=10.292 avgR=-0.122 maxDD=-9.15 TP/SL=14/21
- XAUTUSDT [dev] decisions=1011 enter=31 timeout=0 busy=5 closed=26 win=38.5% netR=-4.173 grossR=3.352 feeR=7.526 avgR=-0.161 maxDD=-5.90 TP/SL=10/16
- XAUTUSDT [val] decisions=385 enter=11 timeout=0 busy=1 closed=9 win=44.4% netR=-0.091 grossR=2.676 feeR=2.767 avgR=-0.010 maxDD=-4.82 TP/SL=4/5
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=42 timeout=0 busy=6 closed=35 win=40.0% netR=-4.264 grossR=6.028 feeR=10.292 avgR=-0.122 maxDD=-9.15 TP/SL=14/21

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_1h4h_micro_both | dev | XAUTUSDT | 26 | 38.5% | -4.173 | -0.161 | 3.352 | 7.526 | 0.29 | 1.65 | -1.29 | 1.28 | 0.80 | -1.44 | 4 | -5.90 | 10/16 |
| xaut_1h4h_micro_both | val | XAUTUSDT | 9 | 44.4% | -0.091 | -0.010 | 2.676 | 2.767 | 0.31 | 1.61 | -1.30 | 1.23 | 0.99 | -1.38 | 3 | -4.82 | 4/5 |
| xaut_1h4h_micro_both | full | XAUTUSDT | 35 | 40.0% | -4.264 | -0.122 | 6.028 | 10.292 | 0.29 | 1.64 | -1.29 | 1.26 | 0.84 | -1.44 | 4 | -9.15 | 14/21 |
| xaut_1h4h_micro_both | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_1h4h_micro_both | new | XAUTUSDT | 35 | 40.0% | -4.264 | -0.122 | 6.028 | 10.292 | 0.29 | 1.64 | -1.29 | 1.26 | 0.84 | -1.44 | 4 | -9.15 | 14/21 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_micro_both | dev | XAUTUSDT | 31 | 5 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 83.9% | 1.00 |
| xaut_1h4h_micro_both | val | XAUTUSDT | 11 | 1 | 10 | 10 | 9 | 1 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |
| xaut_1h4h_micro_both | full | XAUTUSDT | 42 | 6 | 36 | 36 | 35 | 1 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |
| xaut_1h4h_micro_both | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_1h4h_micro_both | new | XAUTUSDT | 42 | 6 | 36 | 36 | 35 | 1 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_micro_both | XAUTUSDT | ema_trend | 42 | 6 | 0 | 36 | 100.0% | 35 | 40.0% | -4.264 | 6.028 | 10.292 | 1.26 | 0.84 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'risk_gate': 11, 'rr_net_failed': 11, 'trend_ema_filter': 2}}

## Variant `xaut_1h4h_macro_age1_short`

1h_4h: macro 4h cross age1 short, ADX0, ATR2.0, TP2R

- strategy: `ema_trend`; strategy_hash: `488d0fc4ae43`

- XAUTUSDT [full] decisions=1396 enter=29 timeout=0 busy=2 closed=26 win=42.3% netR=-0.939 grossR=4.567 feeR=5.505 avgR=-0.036 maxDD=-9.11 TP/SL=11/15
- XAUTUSDT [dev] decisions=1011 enter=21 timeout=0 busy=1 closed=20 win=40.0% netR=-2.342 grossR=2.033 feeR=4.375 avgR=-0.117 maxDD=-9.11 TP/SL=8/12
- XAUTUSDT [val] decisions=385 enter=8 timeout=0 busy=1 closed=6 win=50.0% netR=1.404 grossR=2.534 feeR=1.130 avgR=0.234 maxDD=-2.24 TP/SL=3/3
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=29 timeout=0 busy=2 closed=26 win=42.3% netR=-0.939 grossR=4.567 feeR=5.505 avgR=-0.036 maxDD=-9.11 TP/SL=11/15

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_1h4h_macro_age1_short | dev | XAUTUSDT | 20 | 40.0% | -2.342 | -0.117 | 2.033 | 4.375 | 0.22 | 1.53 | -1.21 | 1.26 | 0.84 | -1.37 | 5 | -9.11 | 8/12 |
| xaut_1h4h_macro_age1_short | val | XAUTUSDT | 6 | 50.0% | 1.404 | 0.234 | 2.534 | 1.130 | 0.19 | 1.65 | -1.19 | 1.39 | 1.39 | -1.32 | 2 | -2.24 | 3/3 |
| xaut_1h4h_macro_age1_short | full | XAUTUSDT | 26 | 42.3% | -0.939 | -0.036 | 4.567 | 5.505 | 0.21 | 1.56 | -1.21 | 1.29 | 0.95 | -1.37 | 5 | -9.11 | 11/15 |
| xaut_1h4h_macro_age1_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_1h4h_macro_age1_short | new | XAUTUSDT | 26 | 42.3% | -0.939 | -0.036 | 4.567 | 5.505 | 0.21 | 1.56 | -1.21 | 1.29 | 0.95 | -1.37 | 5 | -9.11 | 11/15 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_macro_age1_short | dev | XAUTUSDT | 21 | 1 | 20 | 20 | 20 | 0 | 0 | **100.0%** | 0.0% | 95.2% | 1.00 |
| xaut_1h4h_macro_age1_short | val | XAUTUSDT | 8 | 1 | 7 | 7 | 6 | 1 | 0 | **100.0%** | 0.0% | 87.5% | 1.00 |
| xaut_1h4h_macro_age1_short | full | XAUTUSDT | 29 | 2 | 27 | 27 | 26 | 1 | 0 | **100.0%** | 0.0% | 93.1% | 1.00 |
| xaut_1h4h_macro_age1_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_1h4h_macro_age1_short | new | XAUTUSDT | 29 | 2 | 27 | 27 | 26 | 1 | 0 | **100.0%** | 0.0% | 93.1% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_macro_age1_short | XAUTUSDT | ema_trend | 29 | 2 | 0 | 27 | 100.0% | 26 | 42.3% | -0.939 | 4.567 | 5.505 | 1.29 | 0.95 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1332, 'side_filter': 32, 'trend_ema_filter': 3}}

## Variant `xaut_1h4h_macro_age4_short`

1h_4h: macro 4h cross age4 short, ADX0, ATR2.0, TP2R

- strategy: `ema_trend`; strategy_hash: `27302d037c9b`

- XAUTUSDT [full] decisions=1396 enter=96 timeout=0 busy=66 closed=29 win=44.8% netR=0.593 grossR=6.835 feeR=6.242 avgR=0.020 maxDD=-7.37 TP/SL=13/16
- XAUTUSDT [dev] decisions=1011 enter=68 timeout=0 busy=45 closed=23 win=43.5% netR=-0.811 grossR=4.301 feeR=5.112 avgR=-0.035 maxDD=-7.37 TP/SL=10/13
- XAUTUSDT [val] decisions=385 enter=28 timeout=0 busy=21 closed=6 win=50.0% netR=1.404 grossR=2.534 feeR=1.130 avgR=0.234 maxDD=-2.24 TP/SL=3/3
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=96 timeout=0 busy=66 closed=29 win=44.8% netR=0.593 grossR=6.835 feeR=6.242 avgR=0.020 maxDD=-7.37 TP/SL=13/16

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_1h4h_macro_age4_short | dev | XAUTUSDT | 23 | 43.5% | -0.811 | -0.035 | 4.301 | 5.112 | 0.22 | 1.52 | -1.23 | 1.23 | 0.95 | -1.43 | 5 | -7.37 | 10/13 |
| xaut_1h4h_macro_age4_short | val | XAUTUSDT | 6 | 50.0% | 1.404 | 0.234 | 2.534 | 1.130 | 0.19 | 1.65 | -1.19 | 1.39 | 1.39 | -1.32 | 2 | -2.24 | 3/3 |
| xaut_1h4h_macro_age4_short | full | XAUTUSDT | 29 | 44.8% | 0.593 | 0.020 | 6.835 | 6.242 | 0.22 | 1.55 | -1.22 | 1.27 | 1.03 | -1.43 | 5 | -7.37 | 13/16 |
| xaut_1h4h_macro_age4_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_1h4h_macro_age4_short | new | XAUTUSDT | 29 | 44.8% | 0.593 | 0.020 | 6.835 | 6.242 | 0.22 | 1.55 | -1.22 | 1.27 | 1.03 | -1.43 | 5 | -7.37 | 13/16 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_macro_age4_short | dev | XAUTUSDT | 68 | 45 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 33.8% | 1.00 |
| xaut_1h4h_macro_age4_short | val | XAUTUSDT | 28 | 21 | 7 | 7 | 6 | 1 | 0 | **100.0%** | 0.0% | 25.0% | 1.00 |
| xaut_1h4h_macro_age4_short | full | XAUTUSDT | 96 | 66 | 30 | 30 | 29 | 1 | 0 | **100.0%** | 0.0% | 31.2% | 1.00 |
| xaut_1h4h_macro_age4_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_1h4h_macro_age4_short | new | XAUTUSDT | 96 | 66 | 30 | 30 | 29 | 1 | 0 | **100.0%** | 0.0% | 31.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_macro_age4_short | XAUTUSDT | ema_trend | 96 | 66 | 0 | 30 | 100.0% | 29 | 44.8% | 0.593 | 6.835 | 6.242 | 1.27 | 1.03 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1163, 'side_filter': 117, 'trend_ema_filter': 20}}

## Variant `xaut_1h4h_macro_age4_both`

1h_4h: macro 4h cross age4 both, ADX0, ATR2.0, TP2R

- strategy: `ema_trend`; strategy_hash: `bc1ea14c4774`

- XAUTUSDT [full] decisions=1396 enter=183 timeout=0 busy=149 closed=33 win=39.4% netR=-3.487 grossR=2.910 feeR=6.397 avgR=-0.106 maxDD=-7.15 TP/SL=13/20
- XAUTUSDT [dev] decisions=1011 enter=134 timeout=0 busy=108 closed=26 win=38.5% netR=-3.812 grossR=1.544 feeR=5.356 avgR=-0.147 maxDD=-5.66 TP/SL=10/16
- XAUTUSDT [val] decisions=385 enter=49 timeout=0 busy=41 closed=7 win=42.9% netR=0.324 grossR=1.366 feeR=1.041 avgR=0.046 maxDD=-2.19 TP/SL=3/4
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=183 timeout=0 busy=149 closed=33 win=39.4% netR=-3.487 grossR=2.910 feeR=6.397 avgR=-0.106 maxDD=-7.15 TP/SL=13/20

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_1h4h_macro_age4_both | dev | XAUTUSDT | 26 | 38.5% | -3.812 | -0.147 | 1.544 | 5.356 | 0.21 | 1.55 | -1.21 | 1.28 | 0.80 | -1.57 | 5 | -5.66 | 10/16 |
| xaut_1h4h_macro_age4_both | val | XAUTUSDT | 7 | 42.9% | 0.324 | 0.046 | 1.366 | 1.041 | 0.15 | 1.64 | -1.15 | 1.43 | 1.07 | -1.22 | 2 | -2.19 | 3/4 |
| xaut_1h4h_macro_age4_both | full | XAUTUSDT | 33 | 39.4% | -3.487 | -0.106 | 2.910 | 6.397 | 0.19 | 1.57 | -1.20 | 1.31 | 0.85 | -1.57 | 6 | -7.15 | 13/20 |
| xaut_1h4h_macro_age4_both | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_1h4h_macro_age4_both | new | XAUTUSDT | 33 | 39.4% | -3.487 | -0.106 | 2.910 | 6.397 | 0.19 | 1.57 | -1.20 | 1.31 | 0.85 | -1.57 | 6 | -7.15 | 13/20 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_macro_age4_both | dev | XAUTUSDT | 134 | 108 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 19.4% | 1.00 |
| xaut_1h4h_macro_age4_both | val | XAUTUSDT | 49 | 41 | 8 | 8 | 7 | 1 | 0 | **100.0%** | 0.0% | 16.3% | 1.00 |
| xaut_1h4h_macro_age4_both | full | XAUTUSDT | 183 | 149 | 34 | 34 | 33 | 1 | 0 | **100.0%** | 0.0% | 18.6% | 1.00 |
| xaut_1h4h_macro_age4_both | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_1h4h_macro_age4_both | new | XAUTUSDT | 183 | 149 | 34 | 34 | 33 | 1 | 0 | **100.0%** | 0.0% | 18.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_macro_age4_both | XAUTUSDT | ema_trend | 183 | 149 | 0 | 34 | 100.0% | 33 | 39.4% | -3.487 | 2.910 | 6.397 | 1.31 | 0.85 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1163, 'trend_ema_filter': 50}}

## Variant `xaut_1h4h_macro_age1_both`

1h_4h: macro 4h cross age1 both, ADX0, ATR2.0, TP2R

- strategy: `ema_trend`; strategy_hash: `1874ba7d39f9`

- XAUTUSDT [full] decisions=1396 enter=54 timeout=0 busy=24 closed=29 win=41.4% netR=-0.683 grossR=4.634 feeR=5.317 avgR=-0.024 maxDD=-6.88 TP/SL=12/17
- XAUTUSDT [dev] decisions=1011 enter=40 timeout=0 busy=17 closed=23 win=39.1% netR=-2.493 grossR=1.991 feeR=4.484 avgR=-0.108 maxDD=-5.90 TP/SL=9/14
- XAUTUSDT [val] decisions=385 enter=14 timeout=0 busy=7 closed=6 win=50.0% netR=1.810 grossR=2.644 feeR=0.833 avgR=0.302 maxDD=-2.39 TP/SL=3/3
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=54 timeout=0 busy=24 closed=29 win=41.4% netR=-0.683 grossR=4.634 feeR=5.317 avgR=-0.024 maxDD=-6.88 TP/SL=12/17

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_1h4h_macro_age1_both | dev | XAUTUSDT | 23 | 39.1% | -2.493 | -0.108 | 1.991 | 4.484 | 0.19 | 1.57 | -1.19 | 1.32 | 0.85 | -1.31 | 5 | -5.90 | 9/14 |
| xaut_1h4h_macro_age1_both | val | XAUTUSDT | 6 | 50.0% | 1.810 | 0.302 | 2.644 | 0.833 | 0.14 | 1.76 | -1.16 | 1.52 | 1.52 | -1.22 | 2 | -2.39 | 3/3 |
| xaut_1h4h_macro_age1_both | full | XAUTUSDT | 29 | 41.4% | -0.683 | -0.024 | 4.634 | 5.317 | 0.18 | 1.62 | -1.18 | 1.37 | 0.97 | -1.31 | 5 | -6.88 | 12/17 |
| xaut_1h4h_macro_age1_both | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_1h4h_macro_age1_both | new | XAUTUSDT | 29 | 41.4% | -0.683 | -0.024 | 4.634 | 5.317 | 0.18 | 1.62 | -1.18 | 1.37 | 0.97 | -1.31 | 5 | -6.88 | 12/17 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_macro_age1_both | dev | XAUTUSDT | 40 | 17 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 57.5% | 1.00 |
| xaut_1h4h_macro_age1_both | val | XAUTUSDT | 14 | 7 | 7 | 7 | 6 | 1 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| xaut_1h4h_macro_age1_both | full | XAUTUSDT | 54 | 24 | 30 | 30 | 29 | 1 | 0 | **100.0%** | 0.0% | 55.6% | 1.00 |
| xaut_1h4h_macro_age1_both | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_1h4h_macro_age1_both | new | XAUTUSDT | 54 | 24 | 30 | 30 | 29 | 1 | 0 | **100.0%** | 0.0% | 55.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_1h4h_macro_age1_both | XAUTUSDT | ema_trend | 54 | 24 | 0 | 30 | 100.0% | 29 | 41.4% | -0.683 | 4.634 | 5.317 | 1.37 | 0.97 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1332, 'trend_ema_filter': 10}}

