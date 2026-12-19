# Step4 research run（0 LLM）

> variants=`research/step4/configs/xaut_round2_macro_signal.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=10.8s.

## Variant `xaut_macro_short_base`

XAUT: macro 1h EMA 8/21/55 cross, short-only, no macro alignment req, ADX0, ATR2.0

- strategy: `ema_trend`; strategy_hash: `27302d037c9b`

- XAUTUSDT [full] decisions=12161 enter=670 timeout=0 busy=581 closed=88 win=50.0% netR=-2.813 grossR=33.160 feeR=35.973 avgR=-0.032 maxDD=-15.37 TP/SL=44/44
- XAUTUSDT [dev] decisions=9092 enter=508 timeout=0 busy=442 closed=66 win=53.0% netR=1.046 grossR=29.952 feeR=28.906 avgR=0.016 maxDD=-15.37 TP/SL=35/31
- XAUTUSDT [val] decisions=3069 enter=162 timeout=0 busy=139 closed=22 win=40.9% netR=-3.859 grossR=3.207 feeR=7.066 avgR=-0.175 maxDD=-9.08 TP/SL=9/13
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=670 timeout=0 busy=581 closed=88 win=50.0% netR=-2.813 grossR=33.160 feeR=35.973 avgR=-0.032 maxDD=-15.37 TP/SL=44/44

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_short_base | dev | XAUTUSDT | 66 | 53.0% | 1.046 | 0.016 | 29.952 | 28.906 | 0.44 | 1.36 | -1.50 | 0.91 | 1.02 | -4.48 | 3 | -15.37 | 35/31 |
| xaut_macro_short_base | val | XAUTUSDT | 22 | 40.9% | -3.859 | -0.175 | 3.207 | 7.066 | 0.32 | 1.53 | -1.36 | 1.13 | 0.78 | -2.08 | 5 | -9.08 | 9/13 |
| xaut_macro_short_base | full | XAUTUSDT | 88 | 50.0% | -2.813 | -0.032 | 33.160 | 35.973 | 0.41 | 1.39 | -1.46 | 0.96 | 0.96 | -4.48 | 5 | -15.37 | 44/44 |
| xaut_macro_short_base | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_short_base | new | XAUTUSDT | 88 | 50.0% | -2.813 | -0.032 | 33.160 | 35.973 | 0.41 | 1.39 | -1.46 | 0.96 | 0.96 | -4.48 | 5 | -15.37 | 44/44 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_base | dev | XAUTUSDT | 508 | 442 | 66 | 66 | 66 | 0 | 0 | **100.0%** | 0.0% | 13.0% | 1.00 |
| xaut_macro_short_base | val | XAUTUSDT | 162 | 139 | 23 | 23 | 22 | 1 | 0 | **100.0%** | 0.0% | 14.2% | 1.00 |
| xaut_macro_short_base | full | XAUTUSDT | 670 | 581 | 89 | 89 | 88 | 1 | 0 | **100.0%** | 0.0% | 13.3% | 1.00 |
| xaut_macro_short_base | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_short_base | new | XAUTUSDT | 670 | 581 | 89 | 89 | 88 | 1 | 0 | **100.0%** | 0.0% | 13.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_base | XAUTUSDT | ema_trend | 670 | 581 | 0 | 89 | 100.0% | 88 | 50.0% | -2.813 | 33.160 | 35.973 | 0.96 | 0.96 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10195, 'side_filter': 984, 'trend_ema_filter': 182, 'risk_gate': 130, 'rr_net_failed': 130}}

## Variant `xaut_macro_short_both`

XAUT: macro 1h cross, both sides, ADX0, ATR2.0

- strategy: `ema_trend`; strategy_hash: `bc1ea14c4774`

- XAUTUSDT [full] decisions=12161 enter=1238 timeout=0 busy=1103 closed=135 win=34.1% netR=-55.155 grossR=-6.303 feeR=48.851 avgR=-0.409 maxDD=-56.55 TP/SL=46/89
- XAUTUSDT [dev] decisions=9092 enter=948 timeout=0 busy=843 closed=105 win=33.3% netR=-47.603 grossR=-7.004 feeR=40.598 avgR=-0.453 maxDD=-47.60 TP/SL=35/70
- XAUTUSDT [val] decisions=3069 enter=290 timeout=0 busy=260 closed=30 win=36.7% netR=-7.552 grossR=0.701 feeR=8.253 avgR=-0.252 maxDD=-9.16 TP/SL=11/19
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=1238 timeout=0 busy=1103 closed=135 win=34.1% netR=-55.155 grossR=-6.303 feeR=48.851 avgR=-0.409 maxDD=-56.55 TP/SL=46/89

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_short_both | dev | XAUTUSDT | 105 | 33.3% | -47.603 | -0.453 | -7.004 | 40.598 | 0.39 | 1.41 | -1.38 | 1.02 | 0.51 | -4.48 | 13 | -47.60 | 35/70 |
| xaut_macro_short_both | val | XAUTUSDT | 30 | 36.7% | -7.552 | -0.252 | 0.701 | 8.253 | 0.28 | 1.54 | -1.29 | 1.19 | 0.69 | -1.69 | 6 | -9.16 | 11/19 |
| xaut_macro_short_both | full | XAUTUSDT | 135 | 34.1% | -55.155 | -0.409 | -6.303 | 48.851 | 0.36 | 1.44 | -1.36 | 1.06 | 0.55 | -4.48 | 13 | -56.55 | 46/89 |
| xaut_macro_short_both | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_short_both | new | XAUTUSDT | 135 | 34.1% | -55.155 | -0.409 | -6.303 | 48.851 | 0.36 | 1.44 | -1.36 | 1.06 | 0.55 | -4.48 | 13 | -56.55 | 46/89 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_both | dev | XAUTUSDT | 948 | 843 | 105 | 105 | 105 | 0 | 0 | **100.0%** | 0.0% | 11.1% | 1.00 |
| xaut_macro_short_both | val | XAUTUSDT | 290 | 260 | 30 | 30 | 30 | 0 | 0 | **100.0%** | 0.0% | 10.3% | 1.00 |
| xaut_macro_short_both | full | XAUTUSDT | 1238 | 1103 | 135 | 135 | 135 | 0 | 0 | **100.0%** | 0.0% | 10.9% | 1.00 |
| xaut_macro_short_both | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_short_both | new | XAUTUSDT | 1238 | 1103 | 135 | 135 | 135 | 0 | 0 | **100.0%** | 0.0% | 10.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_both | XAUTUSDT | ema_trend | 1238 | 1103 | 0 | 135 | 100.0% | 135 | 34.1% | -55.155 | -6.303 | 48.851 | 1.06 | 0.55 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10195, 'trend_ema_filter': 468, 'risk_gate': 260, 'rr_net_failed': 260}}

## Variant `xaut_macro_short_adx20`

XAUT: macro 1h cross short-only ADX>=20 ATR2.0

- strategy: `ema_trend`; strategy_hash: `e2bb0c926b1f`

- XAUTUSDT [full] decisions=12161 enter=318 timeout=0 busy=265 closed=52 win=46.2% netR=-14.168 grossR=16.140 feeR=30.308 avgR=-0.272 maxDD=-22.55 TP/SL=24/28
- XAUTUSDT [dev] decisions=9092 enter=234 timeout=0 busy=194 closed=40 win=47.5% netR=-11.462 grossR=15.586 feeR=27.048 avgR=-0.287 maxDD=-20.61 TP/SL=19/21
- XAUTUSDT [val] decisions=3069 enter=84 timeout=0 busy=71 closed=12 win=41.7% netR=-2.706 grossR=0.554 feeR=3.260 avgR=-0.225 maxDD=-4.37 TP/SL=5/7
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=318 timeout=0 busy=265 closed=52 win=46.2% netR=-14.168 grossR=16.140 feeR=30.308 avgR=-0.272 maxDD=-22.55 TP/SL=24/28

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_short_adx20 | dev | XAUTUSDT | 40 | 47.5% | -11.462 | -0.287 | 15.586 | 27.048 | 0.68 | 1.56 | -1.96 | 0.80 | 0.72 | -6.46 | 5 | -20.61 | 19/21 |
| xaut_macro_short_adx20 | val | XAUTUSDT | 12 | 41.7% | -2.706 | -0.225 | 0.554 | 3.260 | 0.27 | 1.30 | -1.31 | 0.99 | 0.71 | -1.76 | 3 | -4.37 | 5/7 |
| xaut_macro_short_adx20 | full | XAUTUSDT | 52 | 46.2% | -14.168 | -0.272 | 16.140 | 30.308 | 0.58 | 1.51 | -1.80 | 0.84 | 0.72 | -6.46 | 5 | -22.55 | 24/28 |
| xaut_macro_short_adx20 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_short_adx20 | new | XAUTUSDT | 52 | 46.2% | -14.168 | -0.272 | 16.140 | 30.308 | 0.58 | 1.51 | -1.80 | 0.84 | 0.72 | -6.46 | 5 | -22.55 | 24/28 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_adx20 | dev | XAUTUSDT | 234 | 194 | 40 | 40 | 40 | 0 | 0 | **100.0%** | 0.0% | 17.1% | 1.00 |
| xaut_macro_short_adx20 | val | XAUTUSDT | 84 | 71 | 13 | 13 | 12 | 1 | 0 | **100.0%** | 0.0% | 15.5% | 1.00 |
| xaut_macro_short_adx20 | full | XAUTUSDT | 318 | 265 | 53 | 53 | 52 | 1 | 0 | **100.0%** | 0.0% | 16.7% | 1.00 |
| xaut_macro_short_adx20 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_short_adx20 | new | XAUTUSDT | 318 | 265 | 53 | 53 | 52 | 1 | 0 | **100.0%** | 0.0% | 16.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_adx20 | XAUTUSDT | ema_trend | 318 | 265 | 0 | 53 | 100.0% | 52 | 46.2% | -14.168 | 16.140 | 30.308 | 0.84 | 0.72 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10195, 'side_filter': 984, 'micro_adx_low': 460, 'trend_ema_filter': 182, 'risk_gate': 22, 'rr_net_failed': 22}}

## Variant `xaut_macro_short_adx25`

XAUT: macro 1h cross short-only ADX>=25 ATR2.0

- strategy: `ema_trend`; strategy_hash: `736ce4a758f7`

- XAUTUSDT [full] decisions=12161 enter=136 timeout=0 busy=110 closed=26 win=38.5% netR=-7.675 grossR=4.792 feeR=12.467 avgR=-0.295 maxDD=-12.02 TP/SL=10/16
- XAUTUSDT [dev] decisions=9092 enter=98 timeout=0 busy=78 closed=20 win=40.0% netR=-5.728 grossR=5.414 feeR=11.141 avgR=-0.286 maxDD=-12.02 TP/SL=8/12
- XAUTUSDT [val] decisions=3069 enter=38 timeout=0 busy=32 closed=6 win=33.3% netR=-1.948 grossR=-0.622 feeR=1.325 avgR=-0.325 maxDD=-2.83 TP/SL=2/4
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=136 timeout=0 busy=110 closed=26 win=38.5% netR=-7.675 grossR=4.792 feeR=12.467 avgR=-0.295 maxDD=-12.02 TP/SL=10/16

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_short_adx25 | dev | XAUTUSDT | 20 | 40.0% | -5.728 | -0.286 | 5.414 | 11.141 | 0.56 | 1.79 | -1.67 | 1.07 | 0.71 | -4.48 | 5 | -12.02 | 8/12 |
| xaut_macro_short_adx25 | val | XAUTUSDT | 6 | 33.3% | -1.948 | -0.325 | -0.622 | 1.325 | 0.22 | 1.46 | -1.22 | 1.20 | 0.60 | -1.29 | 2 | -2.83 | 2/4 |
| xaut_macro_short_adx25 | full | XAUTUSDT | 26 | 38.5% | -7.675 | -0.295 | 4.792 | 12.467 | 0.48 | 1.72 | -1.56 | 1.11 | 0.69 | -4.48 | 5 | -12.02 | 10/16 |
| xaut_macro_short_adx25 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_short_adx25 | new | XAUTUSDT | 26 | 38.5% | -7.675 | -0.295 | 4.792 | 12.467 | 0.48 | 1.72 | -1.56 | 1.11 | 0.69 | -4.48 | 5 | -12.02 | 10/16 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_adx25 | dev | XAUTUSDT | 98 | 78 | 20 | 20 | 20 | 0 | 0 | **100.0%** | 0.0% | 20.4% | 1.00 |
| xaut_macro_short_adx25 | val | XAUTUSDT | 38 | 32 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 15.8% | 1.00 |
| xaut_macro_short_adx25 | full | XAUTUSDT | 136 | 110 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 19.1% | 1.00 |
| xaut_macro_short_adx25 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_short_adx25 | new | XAUTUSDT | 136 | 110 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 19.1% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_adx25 | XAUTUSDT | ema_trend | 136 | 110 | 0 | 26 | 100.0% | 26 | 38.5% | -7.675 | 4.792 | 12.467 | 1.11 | 0.69 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10195, 'side_filter': 984, 'micro_adx_low': 656, 'trend_ema_filter': 182, 'risk_gate': 8, 'rr_net_failed': 8}}

## Variant `xaut_macro_short_atr2p5`

XAUT: macro 1h cross short-only ADX0 ATR2.5

- strategy: `ema_trend`; strategy_hash: `4195606f4d58`

- XAUTUSDT [full] decisions=12161 enter=698 timeout=0 busy=625 closed=72 win=48.6% netR=-3.315 grossR=28.547 feeR=31.862 avgR=-0.046 maxDD=-20.83 TP/SL=35/37
- XAUTUSDT [dev] decisions=9092 enter=536 timeout=0 busy=480 closed=56 win=53.6% netR=2.413 grossR=30.178 feeR=27.765 avgR=0.043 maxDD=-18.02 TP/SL=30/26
- XAUTUSDT [val] decisions=3069 enter=162 timeout=0 busy=145 closed=16 win=31.2% netR=-5.728 grossR=-1.630 feeR=4.098 avgR=-0.358 maxDD=-6.77 TP/SL=5/11
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=698 timeout=0 busy=625 closed=72 win=48.6% netR=-3.315 grossR=28.547 feeR=31.862 avgR=-0.046 maxDD=-20.83 TP/SL=35/37

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_short_atr2p5 | dev | XAUTUSDT | 56 | 53.6% | 2.413 | 0.043 | 30.178 | 27.765 | 0.50 | 1.54 | -1.69 | 0.91 | 1.06 | -6.83 | 6 | -18.02 | 30/26 |
| xaut_macro_short_atr2p5 | val | XAUTUSDT | 16 | 31.2% | -5.728 | -0.358 | -1.630 | 4.098 | 0.26 | 1.68 | -1.28 | 1.31 | 0.59 | -1.61 | 4 | -6.77 | 5/11 |
| xaut_macro_short_atr2p5 | full | XAUTUSDT | 72 | 48.6% | -3.315 | -0.046 | 28.547 | 31.862 | 0.44 | 1.56 | -1.57 | 1.00 | 0.94 | -6.83 | 6 | -20.83 | 35/37 |
| xaut_macro_short_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_short_atr2p5 | new | XAUTUSDT | 72 | 48.6% | -3.315 | -0.046 | 28.547 | 31.862 | 0.44 | 1.56 | -1.57 | 1.00 | 0.94 | -6.83 | 6 | -20.83 | 35/37 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_atr2p5 | dev | XAUTUSDT | 536 | 480 | 56 | 56 | 56 | 0 | 0 | **100.0%** | 0.0% | 10.4% | 1.00 |
| xaut_macro_short_atr2p5 | val | XAUTUSDT | 162 | 145 | 17 | 17 | 16 | 1 | 0 | **100.0%** | 0.0% | 10.5% | 1.00 |
| xaut_macro_short_atr2p5 | full | XAUTUSDT | 698 | 625 | 73 | 73 | 72 | 1 | 0 | **100.0%** | 0.0% | 10.5% | 1.00 |
| xaut_macro_short_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_short_atr2p5 | new | XAUTUSDT | 698 | 625 | 73 | 73 | 72 | 1 | 0 | **100.0%** | 0.0% | 10.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_atr2p5 | XAUTUSDT | ema_trend | 698 | 625 | 0 | 73 | 100.0% | 72 | 48.6% | -3.315 | 28.547 | 31.862 | 1.00 | 0.94 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10195, 'side_filter': 984, 'trend_ema_filter': 182, 'risk_gate': 102, 'rr_net_failed': 102}}

## Variant `xaut_macro_short_target1p5`

XAUT: macro 1h cross short-only ADX0 ATR2.0 target1.5R

- strategy: `ema_trend`; strategy_hash: `238fe6e474a4`

- XAUTUSDT [full] decisions=12161 enter=172 timeout=0 busy=139 closed=33 win=48.5% netR=0.650 grossR=8.236 feeR=7.587 avgR=0.020 maxDD=-5.55 TP/SL=16/17
- XAUTUSDT [dev] decisions=9092 enter=104 timeout=0 busy=83 closed=21 win=47.6% netR=-0.833 grossR=4.304 feeR=5.137 avgR=-0.040 maxDD=-4.22 TP/SL=10/11
- XAUTUSDT [val] decisions=3069 enter=68 timeout=0 busy=56 closed=12 win=50.0% netR=1.483 grossR=3.933 feeR=2.450 avgR=0.124 maxDD=-4.62 TP/SL=6/6
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=172 timeout=0 busy=139 closed=33 win=48.5% netR=0.650 grossR=8.236 feeR=7.587 avgR=0.020 maxDD=-5.55 TP/SL=16/17

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_short_target1p5 | dev | XAUTUSDT | 21 | 47.6% | -0.833 | -0.040 | 4.304 | 5.137 | 0.24 | 1.30 | -1.26 | 1.03 | 0.94 | -1.37 | 3 | -4.22 | 10/11 |
| xaut_macro_short_target1p5 | val | XAUTUSDT | 12 | 50.0% | 1.483 | 0.124 | 3.933 | 2.450 | 0.20 | 1.44 | -1.19 | 1.21 | 1.21 | -1.31 | 4 | -4.62 | 6/6 |
| xaut_macro_short_target1p5 | full | XAUTUSDT | 33 | 48.5% | 0.650 | 0.020 | 8.236 | 7.587 | 0.23 | 1.35 | -1.24 | 1.10 | 1.03 | -1.37 | 4 | -5.55 | 16/17 |
| xaut_macro_short_target1p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_short_target1p5 | new | XAUTUSDT | 33 | 48.5% | 0.650 | 0.020 | 8.236 | 7.587 | 0.23 | 1.35 | -1.24 | 1.10 | 1.03 | -1.37 | 4 | -5.55 | 16/17 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_target1p5 | dev | XAUTUSDT | 104 | 83 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 20.2% | 1.00 |
| xaut_macro_short_target1p5 | val | XAUTUSDT | 68 | 56 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 17.6% | 1.00 |
| xaut_macro_short_target1p5 | full | XAUTUSDT | 172 | 139 | 33 | 33 | 33 | 0 | 0 | **100.0%** | 0.0% | 19.2% | 1.00 |
| xaut_macro_short_target1p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_short_target1p5 | new | XAUTUSDT | 172 | 139 | 33 | 33 | 33 | 0 | 0 | **100.0%** | 0.0% | 19.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_target1p5 | XAUTUSDT | ema_trend | 172 | 139 | 0 | 33 | 100.0% | 33 | 48.5% | 0.650 | 8.236 | 7.587 | 1.10 | 1.03 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 10195, 'side_filter': 984, 'risk_gate': 628, 'rr_net_failed': 628, 'trend_ema_filter': 182}}

## Variant `xaut_macro_short_age2`

XAUT: macro 1h cross short-only ADX0 ATR2.0 cross_age<=2

- strategy: `ema_trend`; strategy_hash: `8bed3faab7a0`

- XAUTUSDT [full] decisions=12161 enter=348 timeout=0 busy=267 closed=80 win=48.8% netR=-1.139 grossR=31.093 feeR=32.232 avgR=-0.014 maxDD=-15.82 TP/SL=39/41
- XAUTUSDT [dev] decisions=9092 enter=264 timeout=0 busy=204 closed=60 win=51.7% netR=1.964 grossR=27.501 feeR=25.537 avgR=0.033 maxDD=-15.82 TP/SL=31/29
- XAUTUSDT [val] decisions=3069 enter=84 timeout=0 busy=63 closed=20 win=40.0% netR=-3.103 grossR=3.592 feeR=6.695 avgR=-0.155 maxDD=-7.88 TP/SL=8/12
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=348 timeout=0 busy=267 closed=80 win=48.8% netR=-1.139 grossR=31.093 feeR=32.232 avgR=-0.014 maxDD=-15.82 TP/SL=39/41

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_short_age2 | dev | XAUTUSDT | 60 | 51.7% | 1.964 | 0.033 | 27.501 | 25.537 | 0.43 | 1.43 | -1.46 | 0.98 | 1.05 | -4.48 | 4 | -15.82 | 31/29 |
| xaut_macro_short_age2 | val | XAUTUSDT | 20 | 40.0% | -3.103 | -0.155 | 3.592 | 6.695 | 0.33 | 1.67 | -1.37 | 1.22 | 0.81 | -2.08 | 5 | -7.88 | 8/12 |
| xaut_macro_short_age2 | full | XAUTUSDT | 80 | 48.8% | -1.139 | -0.014 | 31.093 | 32.232 | 0.40 | 1.48 | -1.43 | 1.03 | 0.98 | -4.48 | 5 | -15.82 | 39/41 |
| xaut_macro_short_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_short_age2 | new | XAUTUSDT | 80 | 48.8% | -1.139 | -0.014 | 31.093 | 32.232 | 0.40 | 1.48 | -1.43 | 1.03 | 0.98 | -4.48 | 5 | -15.82 | 39/41 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_age2 | dev | XAUTUSDT | 264 | 204 | 60 | 60 | 60 | 0 | 0 | **100.0%** | 0.0% | 22.7% | 1.00 |
| xaut_macro_short_age2 | val | XAUTUSDT | 84 | 63 | 21 | 21 | 20 | 1 | 0 | **100.0%** | 0.0% | 25.0% | 1.00 |
| xaut_macro_short_age2 | full | XAUTUSDT | 348 | 267 | 81 | 81 | 80 | 1 | 0 | **100.0%** | 0.0% | 23.3% | 1.00 |
| xaut_macro_short_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_short_age2 | new | XAUTUSDT | 348 | 267 | 81 | 81 | 80 | 1 | 0 | **100.0%** | 0.0% | 23.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_short_age2 | XAUTUSDT | ema_trend | 348 | 267 | 0 | 81 | 100.0% | 80 | 48.8% | -1.139 | 31.093 | 32.232 | 1.03 | 0.98 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11123, 'side_filter': 518, 'trend_ema_filter': 94, 'risk_gate': 78, 'rr_net_failed': 78}}

## Variant `xaut_macro_21x55_short`

XAUT: macro 1h EMA 21/55/200 cross short-only ADX0 ATR2.0

- strategy: `ema_trend`; strategy_hash: `f016e7e7d95b`

- XAUTUSDT [full] decisions=12161 enter=336 timeout=0 busy=292 closed=43 win=46.5% netR=5.888 grossR=20.748 feeR=14.861 avgR=0.137 maxDD=-10.24 TP/SL=20/23
- XAUTUSDT [dev] decisions=9092 enter=256 timeout=0 busy=221 closed=35 win=40.0% netR=-4.544 grossR=8.292 feeR=12.836 avgR=-0.130 maxDD=-10.24 TP/SL=14/21
- XAUTUSDT [val] decisions=3069 enter=80 timeout=0 busy=71 closed=8 win=75.0% netR=10.432 grossR=12.457 feeR=2.025 avgR=1.304 maxDD=-2.37 TP/SL=6/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=336 timeout=0 busy=292 closed=43 win=46.5% netR=5.888 grossR=20.748 feeR=14.861 avgR=0.137 maxDD=-10.24 TP/SL=20/23

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_21x55_short | dev | XAUTUSDT | 35 | 40.0% | -4.544 | -0.130 | 8.292 | 12.836 | 0.37 | 1.72 | -1.36 | 1.26 | 0.84 | -1.90 | 6 | -10.24 | 14/21 |
| xaut_macro_21x55_short | val | XAUTUSDT | 8 | 75.0% | 10.432 | 1.304 | 12.457 | 2.025 | 0.25 | 2.13 | -1.18 | 1.80 | 5.41 | -1.23 | 2 | -2.37 | 6/2 |
| xaut_macro_21x55_short | full | XAUTUSDT | 43 | 46.5% | 5.888 | 0.137 | 20.748 | 14.861 | 0.35 | 1.84 | -1.35 | 1.37 | 1.19 | -1.90 | 6 | -10.24 | 20/23 |
| xaut_macro_21x55_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_21x55_short | new | XAUTUSDT | 43 | 46.5% | 5.888 | 0.137 | 20.748 | 14.861 | 0.35 | 1.84 | -1.35 | 1.37 | 1.19 | -1.90 | 6 | -10.24 | 20/23 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_21x55_short | dev | XAUTUSDT | 256 | 221 | 35 | 35 | 35 | 0 | 0 | **100.0%** | 0.0% | 13.7% | 1.00 |
| xaut_macro_21x55_short | val | XAUTUSDT | 80 | 71 | 9 | 9 | 8 | 1 | 0 | **100.0%** | 0.0% | 11.2% | 1.00 |
| xaut_macro_21x55_short | full | XAUTUSDT | 336 | 292 | 44 | 44 | 43 | 1 | 0 | **100.0%** | 0.0% | 13.1% | 1.00 |
| xaut_macro_21x55_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_21x55_short | new | XAUTUSDT | 336 | 292 | 44 | 44 | 43 | 1 | 0 | **100.0%** | 0.0% | 13.1% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_21x55_short | XAUTUSDT | ema_trend | 336 | 292 | 0 | 44 | 100.0% | 43 | 46.5% | 5.888 | 20.748 | 14.861 | 1.37 | 1.19 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11201, 'side_filter': 468, 'trend_ema_filter': 94, 'risk_gate': 62, 'rr_net_failed': 62}}

