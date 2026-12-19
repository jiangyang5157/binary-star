# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round4.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 1396}; read_mode=none; fixed SL/TP; elapsed=0.9s.

## Variant `ema_adx28_atr2p5`

H16 — ADX>=28 + ATR stop 2.5

- strategy: `ema_trend`; strategy_hash: `a2ce0b347207`

- XAUTUSDT [full] decisions=1396 enter=3 timeout=0 busy=0 closed=3 win=0.0% netR=-3.587 grossR=-3.000 feeR=0.587 avgR=-1.196 maxDD=-3.59 TP/SL=0/3
- XAUTUSDT [dev] decisions=1011 enter=2 timeout=0 busy=0 closed=2 win=0.0% netR=-2.323 grossR=-2.000 feeR=0.323 avgR=-1.161 maxDD=-2.32 TP/SL=0/2
- XAUTUSDT [val] decisions=385 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.264 grossR=-1.000 feeR=0.264 avgR=-1.264 maxDD=-1.26 TP/SL=0/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=3 timeout=0 busy=0 closed=3 win=0.0% netR=-3.587 grossR=-3.000 feeR=0.587 avgR=-1.196 maxDD=-3.59 TP/SL=0/3

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5 | dev | XAUTUSDT | 2 | 0.0% | -2.323 | -1.161 | -2.000 | 0.323 | 0.16 | — | -1.16 | — | 0.00 | -1.19 | 2 | -2.32 | 0/2 |
| ema_adx28_atr2p5 | val | XAUTUSDT | 1 | 0.0% | -1.264 | -1.264 | -1.000 | 0.264 | 0.26 | — | -1.26 | — | 0.00 | -1.26 | 1 | -1.26 | 0/1 |
| ema_adx28_atr2p5 | full | XAUTUSDT | 3 | 0.0% | -3.587 | -1.196 | -3.000 | 0.587 | 0.20 | — | -1.20 | — | 0.00 | -1.26 | 3 | -3.59 | 0/3 |
| ema_adx28_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_atr2p5 | new | XAUTUSDT | 3 | 0.0% | -3.587 | -1.196 | -3.000 | 0.587 | 0.20 | — | -1.20 | — | 0.00 | -1.26 | 3 | -3.59 | 0/3 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5 | dev | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5 | val | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5 | full | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_atr2p5 | new | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5 | XAUTUSDT | ema_trend | 3 | 0 | 0 | 3 | 100.0% | 3 | 0.0% | -3.587 | -3.000 | 0.587 | — | 0.00 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'micro_adx_low': 50, 'trend_ema_filter': 2}}

## Variant `ema_adx30_atr2p0`

H17 — ADX>=30 + ATR stop 2.0

- strategy: `ema_trend`; strategy_hash: `db9c4fdbdcb6`

- XAUTUSDT [full] decisions=1396 enter=2 timeout=0 busy=0 closed=2 win=0.0% netR=-2.558 grossR=-2.000 feeR=0.558 avgR=-1.279 maxDD=-2.56 TP/SL=0/2
- XAUTUSDT [dev] decisions=1011 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.231 grossR=-1.000 feeR=0.231 avgR=-1.231 maxDD=-1.23 TP/SL=0/1
- XAUTUSDT [val] decisions=385 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.327 grossR=-1.000 feeR=0.327 avgR=-1.327 maxDD=-1.33 TP/SL=0/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=2 timeout=0 busy=0 closed=2 win=0.0% netR=-2.558 grossR=-2.000 feeR=0.558 avgR=-1.279 maxDD=-2.56 TP/SL=0/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx30_atr2p0 | dev | XAUTUSDT | 1 | 0.0% | -1.231 | -1.231 | -1.000 | 0.231 | 0.23 | — | -1.23 | — | 0.00 | -1.23 | 1 | -1.23 | 0/1 |
| ema_adx30_atr2p0 | val | XAUTUSDT | 1 | 0.0% | -1.327 | -1.327 | -1.000 | 0.327 | 0.33 | — | -1.33 | — | 0.00 | -1.33 | 1 | -1.33 | 0/1 |
| ema_adx30_atr2p0 | full | XAUTUSDT | 2 | 0.0% | -2.558 | -1.279 | -2.000 | 0.558 | 0.28 | — | -1.28 | — | 0.00 | -1.33 | 2 | -2.56 | 0/2 |
| ema_adx30_atr2p0 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx30_atr2p0 | new | XAUTUSDT | 2 | 0.0% | -2.558 | -1.279 | -2.000 | 0.558 | 0.28 | — | -1.28 | — | 0.00 | -1.33 | 2 | -2.56 | 0/2 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p0 | dev | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx30_atr2p0 | val | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx30_atr2p0 | full | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx30_atr2p0 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx30_atr2p0 | new | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p0 | XAUTUSDT | ema_trend | 2 | 0 | 0 | 2 | 100.0% | 2 | 0.0% | -2.558 | -2.000 | 0.558 | — | 0.00 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'micro_adx_low': 51, 'trend_ema_filter': 2}}

## Variant `ema_adx30_atr2p5`

H18 — ADX>=30 + ATR stop 2.5

- strategy: `ema_trend`; strategy_hash: `bc6f16a93214`

- XAUTUSDT [full] decisions=1396 enter=2 timeout=0 busy=0 closed=2 win=0.0% netR=-2.450 grossR=-2.000 feeR=0.450 avgR=-1.225 maxDD=-2.45 TP/SL=0/2
- XAUTUSDT [dev] decisions=1011 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.186 grossR=-1.000 feeR=0.186 avgR=-1.186 maxDD=-1.19 TP/SL=0/1
- XAUTUSDT [val] decisions=385 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.264 grossR=-1.000 feeR=0.264 avgR=-1.264 maxDD=-1.26 TP/SL=0/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=2 timeout=0 busy=0 closed=2 win=0.0% netR=-2.450 grossR=-2.000 feeR=0.450 avgR=-1.225 maxDD=-2.45 TP/SL=0/2

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx30_atr2p5 | dev | XAUTUSDT | 1 | 0.0% | -1.186 | -1.186 | -1.000 | 0.186 | 0.19 | — | -1.19 | — | 0.00 | -1.19 | 1 | -1.19 | 0/1 |
| ema_adx30_atr2p5 | val | XAUTUSDT | 1 | 0.0% | -1.264 | -1.264 | -1.000 | 0.264 | 0.26 | — | -1.26 | — | 0.00 | -1.26 | 1 | -1.26 | 0/1 |
| ema_adx30_atr2p5 | full | XAUTUSDT | 2 | 0.0% | -2.450 | -1.225 | -2.000 | 0.450 | 0.22 | — | -1.22 | — | 0.00 | -1.26 | 2 | -2.45 | 0/2 |
| ema_adx30_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx30_atr2p5 | new | XAUTUSDT | 2 | 0.0% | -2.450 | -1.225 | -2.000 | 0.450 | 0.22 | — | -1.22 | — | 0.00 | -1.26 | 2 | -2.45 | 0/2 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p5 | dev | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx30_atr2p5 | val | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx30_atr2p5 | full | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx30_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx30_atr2p5 | new | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx30_atr2p5 | XAUTUSDT | ema_trend | 2 | 0 | 0 | 2 | 100.0% | 2 | 0.0% | -2.450 | -2.000 | 0.450 | — | 0.00 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'micro_adx_low': 51, 'trend_ema_filter': 2}}

## Variant `ema_adx28_atr2p5_age2`

H19 — ADX>=28 + ATR 2.5 + fresher cross (age<=2)

- strategy: `ema_trend`; strategy_hash: `83b0190b583e`

- XAUTUSDT [full] decisions=1396 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1
- XAUTUSDT [dev] decisions=1011 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1
- XAUTUSDT [val] decisions=385 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=1 timeout=0 busy=0 closed=1 win=0.0% netR=-1.137 grossR=-1.000 feeR=0.137 avgR=-1.137 maxDD=-1.14 TP/SL=0/1

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p5_age2 | dev | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |
| ema_adx28_atr2p5_age2 | val | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_atr2p5_age2 | full | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |
| ema_adx28_atr2p5_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_atr2p5_age2 | new | XAUTUSDT | 1 | 0.0% | -1.137 | -1.137 | -1.000 | 0.137 | 0.14 | — | -1.14 | — | 0.00 | -1.14 | 1 | -1.14 | 0/1 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age2 | dev | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | val | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_atr2p5_age2 | full | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx28_atr2p5_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_atr2p5_age2 | new | XAUTUSDT | 1 | 0 | 1 | 1 | 1 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p5_age2 | XAUTUSDT | ema_trend | 1 | 0 | 0 | 1 | 100.0% | 1 | 0.0% | -1.137 | -1.000 | 0.137 | — | 0.00 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1288, 'macro_filter': 83, 'micro_adx_low': 23, 'trend_ema_filter': 1}}

