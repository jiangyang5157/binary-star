# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round3.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=7.6s.

## Variant `ema_adx22_atr2p5`

H10 — ATR stop 2.5 (fee_R lower)

- strategy: `ema_trend`; strategy_hash: `b10ee334816b`

- XAUTUSDT [full] decisions=12161 enter=73 timeout=0 busy=31 closed=42 win=31.0% netR=-20.896 grossR=-4.058 feeR=16.837 avgR=-0.498 maxDD=-25.84 TP/SL=13/29
- XAUTUSDT [dev] decisions=9092 enter=54 timeout=0 busy=24 closed=30 win=33.3% netR=-12.851 grossR=-0.768 feeR=12.083 avgR=-0.428 maxDD=-16.18 TP/SL=10/20
- XAUTUSDT [val] decisions=3069 enter=19 timeout=0 busy=7 closed=12 win=25.0% netR=-8.045 grossR=-3.290 feeR=4.755 avgR=-0.670 maxDD=-9.66 TP/SL=3/9
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=73 timeout=0 busy=31 closed=42 win=31.0% netR=-20.896 grossR=-4.058 feeR=16.837 avgR=-0.498 maxDD=-25.84 TP/SL=13/29

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p5 | dev | XAUTUSDT | 30 | 33.3% | -12.851 | -0.428 | -0.768 | 12.083 | 0.40 | 1.58 | -1.43 | 1.10 | 0.55 | -1.63 | 6 | -16.18 | 10/20 |
| ema_adx22_atr2p5 | val | XAUTUSDT | 12 | 25.0% | -8.045 | -0.670 | -3.290 | 4.755 | 0.40 | 1.53 | -1.40 | 1.09 | 0.36 | -1.62 | 5 | -9.66 | 3/9 |
| ema_adx22_atr2p5 | full | XAUTUSDT | 42 | 31.0% | -20.896 | -0.498 | -4.058 | 16.837 | 0.40 | 1.57 | -1.42 | 1.10 | 0.49 | -1.63 | 10 | -25.84 | 13/29 |
| ema_adx22_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx22_atr2p5 | new | XAUTUSDT | 42 | 31.0% | -20.896 | -0.498 | -4.058 | 16.837 | 0.40 | 1.57 | -1.42 | 1.10 | 0.49 | -1.63 | 10 | -25.84 | 13/29 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p5 | dev | XAUTUSDT | 54 | 24 | 30 | 30 | 30 | 0 | 0 | **100.0%** | 0.0% | 55.6% | 1.00 |
| ema_adx22_atr2p5 | val | XAUTUSDT | 19 | 7 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 63.2% | 1.00 |
| ema_adx22_atr2p5 | full | XAUTUSDT | 73 | 31 | 42 | 42 | 42 | 0 | 0 | **100.0%** | 0.0% | 57.5% | 1.00 |
| ema_adx22_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx22_atr2p5 | new | XAUTUSDT | 73 | 31 | 42 | 42 | 42 | 0 | 0 | **100.0%** | 0.0% | 57.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p5 | XAUTUSDT | ema_trend | 73 | 31 | 0 | 42 | 100.0% | 42 | 31.0% | -20.896 | -4.058 | 16.837 | 1.10 | 0.49 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 368, 'risk_gate': 60, 'rr_net_failed': 60, 'trend_ema_filter': 17}}

## Variant `ema_adx25_atr2p0`

H11 — ADX >= 25

- strategy: `ema_trend`; strategy_hash: `bca3a6dc1715`

- XAUTUSDT [full] decisions=12161 enter=41 timeout=0 busy=13 closed=28 win=35.7% netR=-11.861 grossR=0.920 feeR=12.781 avgR=-0.424 maxDD=-13.56 TP/SL=10/18
- XAUTUSDT [dev] decisions=9092 enter=28 timeout=0 busy=8 closed=20 win=35.0% netR=-8.916 grossR=0.278 feeR=9.195 avgR=-0.446 maxDD=-9.10 TP/SL=7/13
- XAUTUSDT [val] decisions=3069 enter=13 timeout=0 busy=5 closed=8 win=37.5% netR=-2.945 grossR=0.642 feeR=3.587 avgR=-0.368 maxDD=-4.47 TP/SL=3/5
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=41 timeout=0 busy=13 closed=28 win=35.7% netR=-11.861 grossR=0.920 feeR=12.781 avgR=-0.424 maxDD=-13.56 TP/SL=10/18

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx25_atr2p0 | dev | XAUTUSDT | 20 | 35.0% | -8.916 | -0.446 | 0.278 | 9.195 | 0.46 | 1.46 | -1.47 | 0.99 | 0.53 | -1.60 | 4 | -9.10 | 7/13 |
| ema_adx25_atr2p0 | val | XAUTUSDT | 8 | 37.5% | -2.945 | -0.368 | 0.642 | 3.587 | 0.45 | 1.42 | -1.44 | 0.99 | 0.59 | -1.60 | 3 | -4.47 | 3/5 |
| ema_adx25_atr2p0 | full | XAUTUSDT | 28 | 35.7% | -11.861 | -0.424 | 0.920 | 12.781 | 0.46 | 1.45 | -1.47 | 0.99 | 0.55 | -1.60 | 4 | -13.56 | 10/18 |
| ema_adx25_atr2p0 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx25_atr2p0 | new | XAUTUSDT | 28 | 35.7% | -11.861 | -0.424 | 0.920 | 12.781 | 0.46 | 1.45 | -1.47 | 0.99 | 0.55 | -1.60 | 4 | -13.56 | 10/18 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx25_atr2p0 | dev | XAUTUSDT | 28 | 8 | 20 | 20 | 20 | 0 | 0 | **100.0%** | 0.0% | 71.4% | 1.00 |
| ema_adx25_atr2p0 | val | XAUTUSDT | 13 | 5 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 61.5% | 1.00 |
| ema_adx25_atr2p0 | full | XAUTUSDT | 41 | 13 | 28 | 28 | 28 | 0 | 0 | **100.0%** | 0.0% | 68.3% | 1.00 |
| ema_adx25_atr2p0 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx25_atr2p0 | new | XAUTUSDT | 41 | 13 | 28 | 28 | 28 | 0 | 0 | **100.0%** | 0.0% | 68.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx25_atr2p0 | XAUTUSDT | ema_trend | 41 | 13 | 0 | 28 | 100.0% | 28 | 35.7% | -11.861 | 0.920 | 12.781 | 0.99 | 0.55 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 411, 'risk_gate': 49, 'rr_net_failed': 49, 'trend_ema_filter': 17}}

## Variant `ema_adx28_atr2p0`

H12 — ADX >= 28

- strategy: `ema_trend`; strategy_hash: `bfecdf201fba`

- XAUTUSDT [full] decisions=12161 enter=21 timeout=0 busy=5 closed=16 win=37.5% netR=-6.361 grossR=1.362 feeR=7.723 avgR=-0.398 maxDD=-7.84 TP/SL=6/10
- XAUTUSDT [dev] decisions=9092 enter=13 timeout=0 busy=3 closed=10 win=40.0% netR=-3.215 grossR=1.619 feeR=4.834 avgR=-0.322 maxDD=-6.01 TP/SL=4/6
- XAUTUSDT [val] decisions=3069 enter=8 timeout=0 busy=2 closed=6 win=33.3% netR=-3.146 grossR=-0.257 feeR=2.889 avgR=-0.524 maxDD=-3.15 TP/SL=2/4
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=21 timeout=0 busy=5 closed=16 win=37.5% netR=-6.361 grossR=1.362 feeR=7.723 avgR=-0.398 maxDD=-7.84 TP/SL=6/10

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx28_atr2p0 | dev | XAUTUSDT | 10 | 40.0% | -3.215 | -0.322 | 1.619 | 4.834 | 0.48 | 1.45 | -1.50 | 0.97 | 0.64 | -1.60 | 4 | -6.01 | 4/6 |
| ema_adx28_atr2p0 | val | XAUTUSDT | 6 | 33.3% | -3.146 | -0.524 | -0.257 | 2.889 | 0.48 | 1.37 | -1.47 | 0.93 | 0.47 | -1.60 | 2 | -3.15 | 2/4 |
| ema_adx28_atr2p0 | full | XAUTUSDT | 16 | 37.5% | -6.361 | -0.398 | 1.362 | 7.723 | 0.48 | 1.42 | -1.49 | 0.96 | 0.57 | -1.60 | 4 | -7.84 | 6/10 |
| ema_adx28_atr2p0 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx28_atr2p0 | new | XAUTUSDT | 16 | 37.5% | -6.361 | -0.398 | 1.362 | 7.723 | 0.48 | 1.42 | -1.49 | 0.96 | 0.57 | -1.60 | 4 | -7.84 | 6/10 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p0 | dev | XAUTUSDT | 13 | 3 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 76.9% | 1.00 |
| ema_adx28_atr2p0 | val | XAUTUSDT | 8 | 2 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 75.0% | 1.00 |
| ema_adx28_atr2p0 | full | XAUTUSDT | 21 | 5 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 76.2% | 1.00 |
| ema_adx28_atr2p0 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx28_atr2p0 | new | XAUTUSDT | 21 | 5 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 76.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx28_atr2p0 | XAUTUSDT | ema_trend | 21 | 5 | 0 | 16 | 100.0% | 16 | 37.5% | -6.361 | 1.362 | 7.723 | 0.96 | 0.57 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 455, 'risk_gate': 25, 'rr_net_failed': 25, 'trend_ema_filter': 17}}

## Variant `ema_adx22_atr2p0_age2`

H13 — cross_max_age 2 (fresher cross only)

- strategy: `ema_trend`; strategy_hash: `faca6e147dd4`

- XAUTUSDT [full] decisions=12161 enter=28 timeout=0 busy=0 closed=28 win=35.7% netR=-11.827 grossR=1.098 feeR=12.925 avgR=-0.422 maxDD=-13.16 TP/SL=10/18
- XAUTUSDT [dev] decisions=9092 enter=20 timeout=0 busy=0 closed=20 win=40.0% netR=-5.952 grossR=3.355 feeR=9.306 avgR=-0.298 maxDD=-7.29 TP/SL=8/12
- XAUTUSDT [val] decisions=3069 enter=8 timeout=0 busy=0 closed=8 win=25.0% netR=-5.875 grossR=-2.257 feeR=3.618 avgR=-0.734 maxDD=-5.88 TP/SL=2/6
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=28 timeout=0 busy=0 closed=28 win=35.7% netR=-11.827 grossR=1.098 feeR=12.925 avgR=-0.422 maxDD=-13.16 TP/SL=10/18

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0_age2 | dev | XAUTUSDT | 20 | 40.0% | -5.952 | -0.298 | 3.355 | 9.306 | 0.47 | 1.47 | -1.47 | 1.00 | 0.66 | -1.58 | 3 | -7.29 | 8/12 |
| ema_adx22_atr2p0_age2 | val | XAUTUSDT | 8 | 25.0% | -5.875 | -0.734 | -2.257 | 3.618 | 0.45 | 1.37 | -1.44 | 0.95 | 0.32 | -1.60 | 4 | -5.88 | 2/6 |
| ema_adx22_atr2p0_age2 | full | XAUTUSDT | 28 | 35.7% | -11.827 | -0.422 | 1.098 | 12.925 | 0.46 | 1.45 | -1.46 | 0.99 | 0.55 | -1.60 | 5 | -13.16 | 10/18 |
| ema_adx22_atr2p0_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx22_atr2p0_age2 | new | XAUTUSDT | 28 | 35.7% | -11.827 | -0.422 | 1.098 | 12.925 | 0.46 | 1.45 | -1.46 | 0.99 | 0.55 | -1.60 | 5 | -13.16 | 10/18 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_age2 | dev | XAUTUSDT | 20 | 0 | 20 | 20 | 20 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0_age2 | val | XAUTUSDT | 8 | 0 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0_age2 | full | XAUTUSDT | 28 | 0 | 28 | 28 | 28 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22_atr2p0_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx22_atr2p0_age2 | new | XAUTUSDT | 28 | 0 | 28 | 28 | 28 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_age2 | XAUTUSDT | ema_trend | 28 | 0 | 0 | 28 | 100.0% | 28 | 35.7% | -11.827 | 1.098 | 12.925 | 0.99 | 0.55 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10972, 'macro_filter': 918, 'micro_adx_low': 203, 'risk_gate': 34, 'rr_net_failed': 34, 'trend_ema_filter': 6}}

## Variant `ema_adx22_atr2p0_trend200`

H14 — trend EMA 200 instead of 55

- strategy: `ema_trend`; strategy_hash: `d22273c4db36`

- XAUTUSDT [full] decisions=12161 enter=60 timeout=0 busy=23 closed=37 win=37.8% netR=-13.429 grossR=3.656 feeR=17.085 avgR=-0.363 maxDD=-17.88 TP/SL=14/23
- XAUTUSDT [dev] decisions=9092 enter=43 timeout=0 busy=16 closed=27 win=40.7% netR=-7.697 grossR=5.014 feeR=12.712 avgR=-0.285 maxDD=-10.63 TP/SL=11/16
- XAUTUSDT [val] decisions=3069 enter=17 timeout=0 busy=7 closed=10 win=30.0% netR=-5.732 grossR=-1.358 feeR=4.374 avgR=-0.573 maxDD=-7.26 TP/SL=3/7
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=60 timeout=0 busy=23 closed=37 win=37.8% netR=-13.429 grossR=3.656 feeR=17.085 avgR=-0.363 maxDD=-17.88 TP/SL=14/23

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0_trend200 | dev | XAUTUSDT | 27 | 40.7% | -7.697 | -0.285 | 5.014 | 12.712 | 0.47 | 1.47 | -1.49 | 0.99 | 0.68 | -1.60 | 4 | -10.63 | 11/16 |
| ema_adx22_atr2p0_trend200 | val | XAUTUSDT | 10 | 30.0% | -5.732 | -0.573 | -1.358 | 4.374 | 0.44 | 1.42 | -1.43 | 1.00 | 0.43 | -1.60 | 4 | -7.26 | 3/7 |
| ema_adx22_atr2p0_trend200 | full | XAUTUSDT | 37 | 37.8% | -13.429 | -0.363 | 3.656 | 17.085 | 0.46 | 1.46 | -1.47 | 0.99 | 0.60 | -1.60 | 6 | -17.88 | 14/23 |
| ema_adx22_atr2p0_trend200 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx22_atr2p0_trend200 | new | XAUTUSDT | 37 | 37.8% | -13.429 | -0.363 | 3.656 | 17.085 | 0.46 | 1.46 | -1.47 | 0.99 | 0.60 | -1.60 | 6 | -17.88 | 14/23 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_trend200 | dev | XAUTUSDT | 43 | 16 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 62.8% | 1.00 |
| ema_adx22_atr2p0_trend200 | val | XAUTUSDT | 17 | 7 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 58.8% | 1.00 |
| ema_adx22_atr2p0_trend200 | full | XAUTUSDT | 60 | 23 | 37 | 37 | 37 | 0 | 0 | **100.0%** | 0.0% | 61.7% | 1.00 |
| ema_adx22_atr2p0_trend200 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx22_atr2p0_trend200 | new | XAUTUSDT | 60 | 23 | 37 | 37 | 37 | 0 | 0 | **100.0%** | 0.0% | 61.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_trend200 | XAUTUSDT | ema_trend | 60 | 23 | 0 | 37 | 100.0% | 37 | 37.8% | -13.429 | 3.656 | 17.085 | 0.99 | 0.60 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 378, 'risk_gate': 76, 'rr_net_failed': 76, 'trend_ema_filter': 4}}

## Variant `ema_adx22_atr2p0_no_trend`

H15 — drop price-vs-EMA-trend filter

- strategy: `ema_trend`; strategy_hash: `de25faaaf05b`

- XAUTUSDT [full] decisions=12161 enter=60 timeout=0 busy=23 closed=37 win=37.8% netR=-13.429 grossR=3.656 feeR=17.085 avgR=-0.363 maxDD=-17.88 TP/SL=14/23
- XAUTUSDT [dev] decisions=9092 enter=43 timeout=0 busy=16 closed=27 win=40.7% netR=-7.697 grossR=5.014 feeR=12.712 avgR=-0.285 maxDD=-10.63 TP/SL=11/16
- XAUTUSDT [val] decisions=3069 enter=17 timeout=0 busy=7 closed=10 win=30.0% netR=-5.732 grossR=-1.358 feeR=4.374 avgR=-0.573 maxDD=-7.26 TP/SL=3/7
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=60 timeout=0 busy=23 closed=37 win=37.8% netR=-13.429 grossR=3.656 feeR=17.085 avgR=-0.363 maxDD=-17.88 TP/SL=14/23

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22_atr2p0_no_trend | dev | XAUTUSDT | 27 | 40.7% | -7.697 | -0.285 | 5.014 | 12.712 | 0.47 | 1.47 | -1.49 | 0.99 | 0.68 | -1.60 | 4 | -10.63 | 11/16 |
| ema_adx22_atr2p0_no_trend | val | XAUTUSDT | 10 | 30.0% | -5.732 | -0.573 | -1.358 | 4.374 | 0.44 | 1.42 | -1.43 | 1.00 | 0.43 | -1.60 | 4 | -7.26 | 3/7 |
| ema_adx22_atr2p0_no_trend | full | XAUTUSDT | 37 | 37.8% | -13.429 | -0.363 | 3.656 | 17.085 | 0.46 | 1.46 | -1.47 | 0.99 | 0.60 | -1.60 | 6 | -17.88 | 14/23 |
| ema_adx22_atr2p0_no_trend | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx22_atr2p0_no_trend | new | XAUTUSDT | 37 | 37.8% | -13.429 | -0.363 | 3.656 | 17.085 | 0.46 | 1.46 | -1.47 | 0.99 | 0.60 | -1.60 | 6 | -17.88 | 14/23 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_no_trend | dev | XAUTUSDT | 43 | 16 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 62.8% | 1.00 |
| ema_adx22_atr2p0_no_trend | val | XAUTUSDT | 17 | 7 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 58.8% | 1.00 |
| ema_adx22_atr2p0_no_trend | full | XAUTUSDT | 60 | 23 | 37 | 37 | 37 | 0 | 0 | **100.0%** | 0.0% | 61.7% | 1.00 |
| ema_adx22_atr2p0_no_trend | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx22_atr2p0_no_trend | new | XAUTUSDT | 60 | 23 | 37 | 37 | 37 | 0 | 0 | **100.0%** | 0.0% | 61.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22_atr2p0_no_trend | XAUTUSDT | ema_trend | 60 | 23 | 0 | 37 | 100.0% | 37 | 37.8% | -13.429 | 3.656 | 17.085 | 0.99 | 0.60 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 382, 'risk_gate': 76, 'rr_net_failed': 76}}

