# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round7_adxcap.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 1396}; read_mode=none; fixed SL/TP; elapsed=1.2s.

## Variant `ema_adx28_30_atr2p5`

H20 — ADX cap 30 (avoid overextended trend)

- strategy: `ema_trend`; strategy_hash: `397339c92a27`

- XAUTUSDT [full] decisions=1396 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1
- XAUTUSDT [dev] decisions=1011 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1
- XAUTUSDT [val] decisions=385 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_30_atr2p5 | dev | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |
| ema_adx28_30_atr2p5 | val | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5 | full | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |
| ema_adx28_30_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5 | new | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5 | dev | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5 | val | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5 | full | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5 | new | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5 | XAUTUSDT | ema_trend | 1 | 0 | 0 | 1 | 100.0% | 1 | 0.0% | -1.137 | -1.000 | 0.137 | — | 0.00 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'micro_adx_low': 50, 'trend_ema_filter': 2, 'micro_adx_high': 2}}

## Variant `ema_adx28_31_atr2p5`

H21 — ADX cap 31

- strategy: `ema_trend`; strategy_hash: `09a2df92ca9f`

- XAUTUSDT [full] decisions=1396 enter=2 timeout=0 busy=0 closed=2 win=0.0% netR=-2.401 grossR=-2.000 feeR=0.401 avgR=-1.201 maxDD=-2.40 TP/SL=0/2
- XAUTUSDT [dev] decisions=1011 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1
- XAUTUSDT [val] decisions=385 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.264 grossR=-1.000 feeR=0.264 avgR=-1.264 maxDD=-1.26 TP/SL=0/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=2 timeout=0 busy=0 closed=2 win=0.0% netR=-2.401 grossR=-2.000 feeR=0.401 avgR=-1.201 maxDD=-2.40 TP/SL=0/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_31_atr2p5 | dev | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |
| ema_adx28_31_atr2p5 | val | XAUTUSDT | 1 | 0.0% | -1.264 | -1.264 | -1.000 | 0.264 | 0.26 | — | -1.26 | — | 0.00 | -1.26 | 1 | -1.26 | 0/1 |
| ema_adx28_31_atr2p5 | full | XAUTUSDT | 2 | 0.0% | -2.401 | -1.201 | -2.000 | 0.401 | 0.20 | — | -1.20 | — | 0.00 | -1.26 | 2 | -2.40 | 0/2 |
| ema_adx28_31_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_31_atr2p5 | new | XAUTUSDT | 2 | 0.0% | -2.401 | -1.201 | -2.000 | 0.401 | 0.20 | — | -1.20 | — | 0.00 | -1.26 | 2 | -2.40 | 0/2 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_31_atr2p5 | dev | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_31_atr2p5 | val | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_31_atr2p5 | full | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_31_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_31_atr2p5 | new | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_31_atr2p5 | XAUTUSDT | ema_trend | 2 | 0 | 0 | 2 | 100.0% | 2 | 0.0% | -2.401 | -2.000 | 0.401 | — | 0.00 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'micro_adx_low': 50, 'trend_ema_filter': 2, 'micro_adx_high': 1}}

## Variant `ema_adx28_32_atr2p5`

H22 — ADX cap 32

- strategy: `ema_trend`; strategy_hash: `29340af3348c`

- XAUTUSDT [full] decisions=1396 enter=2 timeout=0 busy=0 closed=2 win=0.0% netR=-2.401 grossR=-2.000 feeR=0.401 avgR=-1.201 maxDD=-2.40 TP/SL=0/2
- XAUTUSDT [dev] decisions=1011 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1
- XAUTUSDT [val] decisions=385 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.264 grossR=-1.000 feeR=0.264 avgR=-1.264 maxDD=-1.26 TP/SL=0/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=2 timeout=0 busy=0 closed=2 win=0.0% netR=-2.401 grossR=-2.000 feeR=0.401 avgR=-1.201 maxDD=-2.40 TP/SL=0/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_32_atr2p5 | dev | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |
| ema_adx28_32_atr2p5 | val | XAUTUSDT | 1 | 0.0% | -1.264 | -1.264 | -1.000 | 0.264 | 0.26 | — | -1.26 | — | 0.00 | -1.26 | 1 | -1.26 | 0/1 |
| ema_adx28_32_atr2p5 | full | XAUTUSDT | 2 | 0.0% | -2.401 | -1.201 | -2.000 | 0.401 | 0.20 | — | -1.20 | — | 0.00 | -1.26 | 2 | -2.40 | 0/2 |
| ema_adx28_32_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_32_atr2p5 | new | XAUTUSDT | 2 | 0.0% | -2.401 | -1.201 | -2.000 | 0.401 | 0.20 | — | -1.20 | — | 0.00 | -1.26 | 2 | -2.40 | 0/2 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_32_atr2p5 | dev | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_32_atr2p5 | val | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_32_atr2p5 | full | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_32_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_32_atr2p5 | new | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_32_atr2p5 | XAUTUSDT | ema_trend | 2 | 0 | 0 | 2 | 100.0% | 2 | 0.0% | -2.401 | -2.000 | 0.401 | — | 0.00 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'micro_adx_low': 50, 'trend_ema_filter': 2, 'micro_adx_high': 1}}

## Variant `ema_adx28_30_atr2p5_age2`

H23 — ADX cap 30 + age2

- strategy: `ema_trend`; strategy_hash: `1ebf842a813c`

- XAUTUSDT [full] decisions=1396 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1
- XAUTUSDT [dev] decisions=1011 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1
- XAUTUSDT [val] decisions=385 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_30_atr2p5_age2 | dev | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |
| ema_adx28_30_atr2p5_age2 | val | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5_age2 | full | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |
| ema_adx28_30_atr2p5_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5_age2 | new | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age2 | dev | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | val | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5_age2 | full | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5_age2 | new | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age2 | XAUTUSDT | ema_trend | 1 | 0 | 0 | 1 | 100.0% | 1 | 0.0% | -1.137 | -1.000 | 0.137 | — | 0.00 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1288, 'macro_filter': 83, 'micro_adx_low': 23, 'trend_ema_filter': 1}}

## Variant `ema_adx28_30_atr2p5_age3`

H24 — ADX cap 30 + age3

- strategy: `ema_trend`; strategy_hash: `439e2739f395`

- XAUTUSDT [full] decisions=1396 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1
- XAUTUSDT [dev] decisions=1011 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1
- XAUTUSDT [val] decisions=385 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_30_atr2p5_age3 | dev | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |
| ema_adx28_30_atr2p5_age3 | val | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5_age3 | full | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |
| ema_adx28_30_atr2p5_age3 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_30_atr2p5_age3 | new | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age3 | dev | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age3 | val | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5_age3 | full | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_30_atr2p5_age3 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_30_atr2p5_age3 | new | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_30_atr2p5_age3 | XAUTUSDT | ema_trend | 1 | 0 | 0 | 1 | 100.0% | 1 | 0.0% | -1.137 | -1.000 | 0.137 | — | 0.00 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1223, 'macro_filter': 130, 'micro_adx_low': 38, 'trend_ema_filter': 2, 'micro_adx_high': 2}}

