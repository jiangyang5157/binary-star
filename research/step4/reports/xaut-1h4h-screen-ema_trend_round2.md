# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round2.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 1396}; read_mode=none; fixed SL/TP; elapsed=0.9s.

## Variant `ema_adx22_atr2p0`

H6 — ADX>=22 + ATR stop 2.0 (trend quality + cost geometry)

- strategy: `ema_trend`; strategy_hash: `6a8f78e730a1`

- XAUTUSDT [full] decisions=1396 enter=10 timeout=0 busy=0 closed=10 win=40.0% netR=-1.037 grossR=1.742 feeR=2.779 avgR=-0.104 maxDD=-2.62 TP/SL=4/6
- XAUTUSDT [dev] decisions=1011 enter=7 timeout=0 busy=0 closed=7 win=42.9% netR=-0.088 grossR=1.828 feeR=1.916 avgR=-0.013 maxDD=-2.62 TP/SL=3/4
- XAUTUSDT [val] decisions=385 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.949 grossR=-0.086 feeR=0.863 avgR=-0.316 maxDD=-2.51 TP/SL=1/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=10 timeout=0 busy=0 closed=10 win=40.0% netR=-1.037 grossR=1.742 feeR=2.779 avgR=-0.104 maxDD=-2.62 TP/SL=4/6

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0 | dev | XAUTUSDT | 7 | 42.9% | -0.088 | -0.013 | 1.828 | 1.916 | 0.27 | 1.67 | -1.27 | 1.31 | 0.98 | -1.39 | 2 | -2.62 | 3/4 |
| ema_adx22_atr2p0 | val | XAUTUSDT | 3 | 33.3% | -0.949 | -0.316 | -0.086 | 0.863 | 0.29 | 1.56 | -1.25 | 1.24 | 0.62 | -1.33 | 2 | -2.51 | 1/2 |
| ema_adx22_atr2p0 | full | XAUTUSDT | 10 | 40.0% | -1.037 | -0.104 | 1.742 | 2.779 | 0.28 | 1.64 | -1.27 | 1.30 | 0.86 | -1.39 | 2 | -2.62 | 4/6 |
| ema_adx22_atr2p0 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx22_atr2p0 | new | XAUTUSDT | 10 | 40.0% | -1.037 | -0.104 | 1.742 | 2.779 | 0.28 | 1.64 | -1.27 | 1.30 | 0.86 | -1.39 | 2 | -2.62 | 4/6 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0 | dev | XAUTUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0 | val | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0 | full | XAUTUSDT | 10 | 0 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx22_atr2p0 | new | XAUTUSDT | 10 | 0 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0 | XAUTUSDT | ema_trend | 10 | 0 | 0 | 10 | 100.0% | 10 | 40.0% | -1.037 | 1.742 | 2.779 | 1.30 | 0.86 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'micro_adx_low': 42, 'trend_ema_filter': 2, 'risk_gate': 1, 'rr_net_failed': 1}}

## Variant `ema_adx22_target3r`

H7 — ADX>=22 + target 3R (low win / high payoff test)

- strategy: `ema_trend`; strategy_hash: `0f3d2dab7d5c`

- XAUTUSDT [full] decisions=1396 enter=11 timeout=0 busy=0 closed=11 win=27.3% netR=-3.952 grossR=0.572 feeR=4.524 avgR=-0.359 maxDD=-4.96 TP/SL=3/8
- XAUTUSDT [dev] decisions=1011 enter=8 timeout=0 busy=0 closed=8 win=25.0% netR=-3.647 grossR=-0.259 feeR=3.388 avgR=-0.456 maxDD=-4.96 TP/SL=2/6
- XAUTUSDT [val] decisions=385 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-0.305 grossR=0.831 feeR=1.136 avgR=-0.102 maxDD=-2.67 TP/SL=1/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=11 timeout=0 busy=0 closed=11 win=27.3% netR=-3.952 grossR=0.572 feeR=4.524 avgR=-0.359 maxDD=-4.96 TP/SL=3/8

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_target3r | dev | XAUTUSDT | 8 | 25.0% | -3.647 | -0.456 | -0.259 | 3.388 | 0.42 | 2.49 | -1.44 | 1.73 | 0.58 | -1.86 | 3 | -4.96 | 2/6 |
| ema_adx22_target3r | val | XAUTUSDT | 3 | 33.3% | -0.305 | -0.102 | 0.831 | 1.136 | 0.38 | 2.36 | -1.33 | 1.77 | 0.89 | -1.43 | 2 | -2.67 | 1/2 |
| ema_adx22_target3r | full | XAUTUSDT | 11 | 27.3% | -3.952 | -0.359 | 0.572 | 4.524 | 0.41 | 2.45 | -1.41 | 1.73 | 0.65 | -1.86 | 3 | -4.96 | 3/8 |
| ema_adx22_target3r | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx22_target3r | new | XAUTUSDT | 11 | 27.3% | -3.952 | -0.359 | 0.572 | 4.524 | 0.41 | 2.45 | -1.41 | 1.73 | 0.65 | -1.86 | 3 | -4.96 | 3/8 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_target3r | dev | XAUTUSDT | 8 | 0 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_target3r | val | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_target3r | full | XAUTUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_target3r | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx22_target3r | new | XAUTUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_target3r | XAUTUSDT | ema_trend | 11 | 0 | 0 | 11 | 100.0% | 11 | 27.3% | -3.952 | 0.572 | 4.524 | 1.73 | 0.65 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'micro_adx_low': 42, 'trend_ema_filter': 2}}

## Variant `ema_adx22_atr2p0_target3r`

H8 — ADX>=22 + ATR 2.0 + target 3R

- strategy: `ema_trend`; strategy_hash: `eda527df7d44`

- XAUTUSDT [full] decisions=1396 enter=11 timeout=0 busy=0 closed=11 win=36.4% netR=1.170 grossR=4.610 feeR=3.440 avgR=0.106 maxDD=-4.28 TP/SL=4/7
- XAUTUSDT [dev] decisions=1011 enter=8 timeout=0 busy=0 closed=8 win=37.5% netR=1.162 grossR=3.739 feeR=2.577 avgR=0.145 maxDD=-4.28 TP/SL=3/5
- XAUTUSDT [val] decisions=385 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=0.009 grossR=0.871 feeR=0.863 avgR=0.003 maxDD=-2.51 TP/SL=1/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=11 timeout=0 busy=0 closed=11 win=36.4% netR=1.170 grossR=4.610 feeR=3.440 avgR=0.106 maxDD=-4.28 TP/SL=4/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0_target3r | dev | XAUTUSDT | 8 | 37.5% | 1.162 | 0.145 | 3.739 | 2.577 | 0.32 | 2.64 | -1.35 | 1.95 | 1.17 | -1.66 | 3 | -4.28 | 3/5 |
| ema_adx22_atr2p0_target3r | val | XAUTUSDT | 3 | 33.3% | 0.009 | 0.003 | 0.871 | 0.863 | 0.29 | 2.52 | -1.25 | 2.01 | 1.00 | -1.33 | 2 | -2.51 | 1/2 |
| ema_adx22_atr2p0_target3r | full | XAUTUSDT | 11 | 36.4% | 1.170 | 0.106 | 4.610 | 3.440 | 0.31 | 2.61 | -1.32 | 1.97 | 1.13 | -1.66 | 3 | -4.28 | 4/7 |
| ema_adx22_atr2p0_target3r | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx22_atr2p0_target3r | new | XAUTUSDT | 11 | 36.4% | 1.170 | 0.106 | 4.610 | 3.440 | 0.31 | 2.61 | -1.32 | 1.97 | 1.13 | -1.66 | 3 | -4.28 | 4/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_target3r | dev | XAUTUSDT | 8 | 0 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0_target3r | val | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0_target3r | full | XAUTUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0_target3r | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx22_atr2p0_target3r | new | XAUTUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_target3r | XAUTUSDT | ema_trend | 11 | 0 | 0 | 11 | 100.0% | 11 | 36.4% | 1.170 | 4.610 | 3.440 | 1.97 | 1.13 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'micro_adx_low': 42, 'trend_ema_filter': 2}}

## Variant `ema_atr2p0_target3r`

H9 — ATR 2.0 + target 3R (no ADX)

- strategy: `ema_trend`; strategy_hash: `41cb81a1b6e7`

- XAUTUSDT [full] decisions=1396 enter=48 timeout=0 busy=17 closed=30 win=33.3% netR=-1.931 grossR=8.719 feeR=10.650 avgR=-0.064 maxDD=-6.62 TP/SL=10/20
- XAUTUSDT [dev] decisions=1011 enter=37 timeout=0 busy=15 closed=22 win=36.4% netR=0.796 grossR=8.939 feeR=8.144 avgR=0.036 maxDD=-6.50 TP/SL=8/14
- XAUTUSDT [val] decisions=385 enter=11 timeout=0 busy=2 closed=8 win=25.0% netR=-2.727 grossR=-0.220 feeR=2.507 avgR=-0.341 maxDD=-5.24 TP/SL=2/6
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=48 timeout=0 busy=17 closed=30 win=33.3% netR=-1.931 grossR=8.719 feeR=10.650 avgR=-0.064 maxDD=-6.62 TP/SL=10/20

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_atr2p0_target3r | dev | XAUTUSDT | 22 | 36.4% | 0.796 | 0.036 | 8.939 | 8.144 | 0.37 | 2.48 | -1.36 | 1.82 | 1.04 | -1.98 | 5 | -6.50 | 8/14 |
| ema_atr2p0_target3r | val | XAUTUSDT | 8 | 25.0% | -2.727 | -0.341 | -0.220 | 2.507 | 0.31 | 2.60 | -1.32 | 1.97 | 0.66 | -1.40 | 3 | -5.24 | 2/6 |
| ema_atr2p0_target3r | full | XAUTUSDT | 30 | 33.3% | -1.931 | -0.064 | 8.719 | 10.650 | 0.36 | 2.50 | -1.35 | 1.86 | 0.93 | -1.98 | 5 | -6.62 | 10/20 |
| ema_atr2p0_target3r | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_atr2p0_target3r | new | XAUTUSDT | 30 | 33.3% | -1.931 | -0.064 | 8.719 | 10.650 | 0.36 | 2.50 | -1.35 | 1.86 | 0.93 | -1.98 | 5 | -6.62 | 10/20 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_atr2p0_target3r | dev | XAUTUSDT | 37 | 15 | 22 | 22 | 22 | 0 | 0 | **100.0%** | 0.0% | 59.5% | 1.00 |
| ema_atr2p0_target3r | val | XAUTUSDT | 11 | 2 | 9 | 9 | 8 | 1 | 0 | **100.0%** | 0.0% | 81.8% | 1.00 |
| ema_atr2p0_target3r | full | XAUTUSDT | 48 | 17 | 31 | 31 | 30 | 1 | 0 | **100.0%** | 0.0% | 64.6% | 1.00 |
| ema_atr2p0_target3r | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_atr2p0_target3r | new | XAUTUSDT | 48 | 17 | 31 | 31 | 30 | 1 | 0 | **100.0%** | 0.0% | 64.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_atr2p0_target3r | XAUTUSDT | ema_trend | 48 | 17 | 0 | 31 | 100.0% | 30 | 33.3% | -1.931 | 8.719 | 10.650 | 1.86 | 0.93 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'risk_gate': 5, 'rr_net_failed': 5, 'trend_ema_filter': 2}}

