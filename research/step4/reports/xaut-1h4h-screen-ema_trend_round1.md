# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round1.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 1396}; read_mode=none; fixed SL/TP; elapsed=1.1s.

## Variant `ema_atr2p0`

H1 — ATR stop 2.0 (cost geometry; reduce fee_R)

- strategy: `ema_trend`; strategy_hash: `d0f9a014f1b4`

- XAUTUSDT [full] decisions=1396 enter=42 timeout=0 busy=6 closed=35 win=40.0% netR=-4.264 grossR=6.028 feeR=10.292 avgR=-0.122 maxDD=-9.15 TP/SL=14/21
- XAUTUSDT [dev] decisions=1011 enter=31 timeout=0 busy=5 closed=26 win=38.5% netR=-4.173 grossR=3.352 feeR=7.526 avgR=-0.161 maxDD=-5.90 TP/SL=10/16
- XAUTUSDT [val] decisions=385 enter=11 timeout=0 busy=1 closed=9 win=44.4% netR=-0.091 grossR=2.676 feeR=2.767 avgR=-0.010 maxDD=-4.82 TP/SL=4/5
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=42 timeout=0 busy=6 closed=35 win=40.0% netR=-4.264 grossR=6.028 feeR=10.292 avgR=-0.122 maxDD=-9.15 TP/SL=14/21

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_atr2p0 | dev | XAUTUSDT | 26 | 38.5% | -4.173 | -0.161 | 3.352 | 7.526 | 0.29 | 1.65 | -1.29 | 1.28 | 0.80 | -1.44 | 4 | -5.90 | 10/16 |
| ema_atr2p0 | val | XAUTUSDT | 9 | 44.4% | -0.091 | -0.010 | 2.676 | 2.767 | 0.31 | 1.61 | -1.30 | 1.23 | 0.99 | -1.38 | 3 | -4.82 | 4/5 |
| ema_atr2p0 | full | XAUTUSDT | 35 | 40.0% | -4.264 | -0.122 | 6.028 | 10.292 | 0.29 | 1.64 | -1.29 | 1.26 | 0.84 | -1.44 | 4 | -9.15 | 14/21 |
| ema_atr2p0 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_atr2p0 | new | XAUTUSDT | 35 | 40.0% | -4.264 | -0.122 | 6.028 | 10.292 | 0.29 | 1.64 | -1.29 | 1.26 | 0.84 | -1.44 | 4 | -9.15 | 14/21 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_atr2p0 | dev | XAUTUSDT | 31 | 5 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 83.9% | 1.00 |
| ema_atr2p0 | val | XAUTUSDT | 11 | 1 | 10 | 10 | 9 | 1 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |
| ema_atr2p0 | full | XAUTUSDT | 42 | 6 | 36 | 36 | 35 | 1 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |
| ema_atr2p0 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_atr2p0 | new | XAUTUSDT | 42 | 6 | 36 | 36 | 35 | 1 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_atr2p0 | XAUTUSDT | ema_trend | 42 | 6 | 0 | 36 | 100.0% | 35 | 40.0% | -4.264 | 6.028 | 10.292 | 1.26 | 0.84 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'risk_gate': 11, 'rr_net_failed': 11, 'trend_ema_filter': 2}}

## Variant `ema_21x55`

H2 — slower 21x55 cross, trend EMA 200 (20/80 proxy; fewer, bigger trends)

- strategy: `ema_trend`; strategy_hash: `4e5b38948899`

- XAUTUSDT [full] decisions=1396 enter=24 timeout=0 busy=2 closed=21 win=42.9% netR=-2.896 grossR=5.189 feeR=8.085 avgR=-0.138 maxDD=-9.11 TP/SL=9/12
- XAUTUSDT [dev] decisions=1011 enter=18 timeout=0 busy=2 closed=16 win=31.2% netR=-7.706 grossR=-1.470 feeR=6.236 avgR=-0.482 maxDD=-9.11 TP/SL=5/11
- XAUTUSDT [val] decisions=385 enter=6 timeout=0 busy=0 closed=5 win=80.0% netR=4.810 grossR=6.659 feeR=1.849 avgR=0.962 maxDD=-1.52 TP/SL=4/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=24 timeout=0 busy=2 closed=21 win=42.9% netR=-2.896 grossR=5.189 feeR=8.085 avgR=-0.138 maxDD=-9.11 TP/SL=9/12

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_21x55 | dev | XAUTUSDT | 16 | 31.2% | -7.706 | -0.482 | -1.470 | 6.236 | 0.39 | 1.50 | -1.38 | 1.08 | 0.49 | -1.58 | 5 | -9.11 | 5/11 |
| ema_21x55 | val | XAUTUSDT | 5 | 80.0% | 4.810 | 0.962 | 6.659 | 1.849 | 0.37 | 1.58 | -1.52 | 1.04 | 4.16 | -1.52 | 1 | -1.52 | 4/1 |
| ema_21x55 | full | XAUTUSDT | 21 | 42.9% | -2.896 | -0.138 | 5.189 | 8.085 | 0.38 | 1.54 | -1.39 | 1.10 | 0.83 | -1.58 | 5 | -9.11 | 9/12 |
| ema_21x55 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_21x55 | new | XAUTUSDT | 21 | 42.9% | -2.896 | -0.138 | 5.189 | 8.085 | 0.38 | 1.54 | -1.39 | 1.10 | 0.83 | -1.58 | 5 | -9.11 | 9/12 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_21x55 | dev | XAUTUSDT | 18 | 2 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 88.9% | 1.00 |
| ema_21x55 | val | XAUTUSDT | 6 | 0 | 6 | 6 | 5 | 1 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_21x55 | full | XAUTUSDT | 24 | 2 | 22 | 22 | 21 | 1 | 0 | **100.0%** | 0.0% | 91.7% | 1.00 |
| ema_21x55 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_21x55 | new | XAUTUSDT | 24 | 2 | 22 | 22 | 21 | 1 | 0 | **100.0%** | 0.0% | 91.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_21x55 | XAUTUSDT | ema_trend | 24 | 2 | 0 | 22 | 100.0% | 21 | 42.9% | -2.896 | 5.189 | 8.085 | 1.10 | 0.83 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1287, 'macro_filter': 78, 'risk_gate': 7, 'rr_net_failed': 7}}

## Variant `ema_no_macro`

H3 — drop macro alignment filter (micro cross + EMA55 only; more signals)

- strategy: `ema_trend`; strategy_hash: `6078793d5be6`

- XAUTUSDT [full] decisions=1396 enter=139 timeout=0 busy=26 closed=113 win=35.4% netR=-39.029 grossR=3.493 feeR=42.522 avgR=-0.345 maxDD=-39.41 TP/SL=40/73
- XAUTUSDT [dev] decisions=1011 enter=103 timeout=0 busy=16 closed=87 win=35.6% netR=-30.357 grossR=3.222 feeR=33.580 avgR=-0.349 maxDD=-30.36 TP/SL=31/56
- XAUTUSDT [val] decisions=385 enter=36 timeout=0 busy=10 closed=26 win=34.6% netR=-8.671 grossR=0.271 feeR=8.942 avgR=-0.334 maxDD=-10.47 TP/SL=9/17
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=139 timeout=0 busy=26 closed=113 win=35.4% netR=-39.029 grossR=3.493 feeR=42.522 avgR=-0.345 maxDD=-39.41 TP/SL=40/73

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_no_macro | dev | XAUTUSDT | 87 | 35.6% | -30.357 | -0.349 | 3.222 | 33.580 | 0.39 | 1.52 | -1.38 | 1.10 | 0.61 | -1.64 | 6 | -30.36 | 31/56 |
| ema_no_macro | val | XAUTUSDT | 26 | 34.6% | -8.671 | -0.334 | 0.271 | 8.942 | 0.34 | 1.62 | -1.37 | 1.18 | 0.63 | -1.63 | 5 | -10.47 | 9/17 |
| ema_no_macro | full | XAUTUSDT | 113 | 35.4% | -39.029 | -0.345 | 3.493 | 42.522 | 0.38 | 1.54 | -1.38 | 1.12 | 0.61 | -1.64 | 6 | -39.41 | 40/73 |
| ema_no_macro | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_no_macro | new | XAUTUSDT | 113 | 35.4% | -39.029 | -0.345 | 3.493 | 42.522 | 0.38 | 1.54 | -1.38 | 1.12 | 0.61 | -1.64 | 6 | -39.41 | 40/73 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_no_macro | dev | XAUTUSDT | 103 | 16 | 87 | 87 | 87 | 0 | 0 | **100.0%** | 0.0% | 84.5% | 1.00 |
| ema_no_macro | val | XAUTUSDT | 36 | 10 | 26 | 26 | 26 | 0 | 0 | **100.0%** | 0.0% | 72.2% | 1.00 |
| ema_no_macro | full | XAUTUSDT | 139 | 26 | 113 | 113 | 113 | 0 | 0 | **100.0%** | 0.0% | 81.3% | 1.00 |
| ema_no_macro | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_no_macro | new | XAUTUSDT | 139 | 26 | 113 | 113 | 113 | 0 | 0 | **100.0%** | 0.0% | 81.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_no_macro | XAUTUSDT | ema_trend | 139 | 26 | 0 | 113 | 100.0% | 113 | 35.4% | -39.029 | 3.493 | 42.522 | 1.12 | 0.61 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'trend_ema_filter': 46, 'risk_gate': 33, 'rr_net_failed': 33}}

## Variant `ema_adx22`

H4 — micro ADX >= 22 filter (trend strength)

- strategy: `ema_trend`; strategy_hash: `9a3f1bae319f`

- XAUTUSDT [full] decisions=1396 enter=10 timeout=0 busy=0 closed=10 win=30.0% netR=-4.949 grossR=-1.286 feeR=3.664 avgR=-0.495 maxDD=-4.95 TP/SL=3/7
- XAUTUSDT [dev] decisions=1011 enter=7 timeout=0 busy=0 closed=7 win=28.6% netR=-3.701 grossR=-1.173 feeR=2.528 avgR=-0.529 maxDD=-4.06 TP/SL=2/5
- XAUTUSDT [val] decisions=385 enter=3 timeout=0 busy=0 closed=3 win=33.3% netR=-1.249 grossR=-0.113 feeR=1.136 avgR=-0.416 maxDD=-2.67 TP/SL=1/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=10 timeout=0 busy=0 closed=10 win=30.0% netR=-4.949 grossR=-1.286 feeR=3.664 avgR=-0.495 maxDD=-4.95 TP/SL=3/7

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22 | dev | XAUTUSDT | 7 | 28.6% | -3.701 | -0.529 | -1.173 | 2.528 | 0.36 | 1.54 | -1.35 | 1.13 | 0.45 | -1.51 | 2 | -4.06 | 2/5 |
| ema_adx22 | val | XAUTUSDT | 3 | 33.3% | -1.249 | -0.416 | -0.113 | 1.136 | 0.38 | 1.42 | -1.33 | 1.06 | 0.53 | -1.43 | 2 | -2.67 | 1/2 |
| ema_adx22 | full | XAUTUSDT | 10 | 30.0% | -4.949 | -0.495 | -1.286 | 3.664 | 0.37 | 1.50 | -1.35 | 1.11 | 0.48 | -1.51 | 2 | -4.95 | 3/7 |
| ema_adx22 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx22 | new | XAUTUSDT | 10 | 30.0% | -4.949 | -0.495 | -1.286 | 3.664 | 0.37 | 1.50 | -1.35 | 1.11 | 0.48 | -1.51 | 2 | -4.95 | 3/7 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22 | dev | XAUTUSDT | 7 | 0 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22 | val | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22 | full | XAUTUSDT | 10 | 0 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| ema_adx22 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx22 | new | XAUTUSDT | 10 | 0 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22 | XAUTUSDT | ema_trend | 10 | 0 | 0 | 10 | 100.0% | 10 | 30.0% | -4.949 | -1.286 | 3.664 | 1.11 | 0.48 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'micro_adx_low': 42, 'trend_ema_filter': 2, 'risk_gate': 1, 'rr_net_failed': 1}}

## Variant `ema_target3r`

H5 — target 3R (let winners run; fewer TP, higher avg win)

- strategy: `ema_trend`; strategy_hash: `7228e4c3344d`

- XAUTUSDT [full] decisions=1396 enter=47 timeout=0 busy=5 closed=41 win=29.3% netR=-12.430 grossR=5.372 feeR=17.802 avgR=-0.303 maxDD=-15.58 TP/SL=12/29
- XAUTUSDT [dev] decisions=1011 enter=36 timeout=0 busy=4 closed=32 win=28.1% netR=-11.362 grossR=2.802 feeR=14.164 avgR=-0.355 maxDD=-12.00 TP/SL=9/23
- XAUTUSDT [val] decisions=385 enter=11 timeout=0 busy=1 closed=9 win=33.3% netR=-1.068 grossR=2.570 feeR=3.638 avgR=-0.119 maxDD=-5.95 TP/SL=3/6
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=47 timeout=0 busy=5 closed=41 win=29.3% netR=-12.430 grossR=5.372 feeR=17.802 avgR=-0.303 maxDD=-15.58 TP/SL=12/29

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_target3r | dev | XAUTUSDT | 32 | 28.1% | -11.362 | -0.355 | 2.802 | 14.164 | 0.44 | 2.48 | -1.47 | 1.69 | 0.66 | -2.26 | 5 | -12.00 | 9/23 |
| ema_target3r | val | XAUTUSDT | 9 | 33.3% | -1.068 | -0.119 | 2.570 | 3.638 | 0.40 | 2.48 | -1.42 | 1.75 | 0.87 | -1.52 | 3 | -5.95 | 3/6 |
| ema_target3r | full | XAUTUSDT | 41 | 29.3% | -12.430 | -0.303 | 5.372 | 17.802 | 0.43 | 2.48 | -1.46 | 1.71 | 0.71 | -2.26 | 5 | -15.58 | 12/29 |
| ema_target3r | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_target3r | new | XAUTUSDT | 41 | 29.3% | -12.430 | -0.303 | 5.372 | 17.802 | 0.43 | 2.48 | -1.46 | 1.71 | 0.71 | -2.26 | 5 | -15.58 | 12/29 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_target3r | dev | XAUTUSDT | 36 | 4 | 32 | 32 | 32 | 0 | 0 | **100.0%** | 0.0% | 88.9% | 1.00 |
| ema_target3r | val | XAUTUSDT | 11 | 1 | 10 | 10 | 9 | 1 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |
| ema_target3r | full | XAUTUSDT | 47 | 5 | 42 | 42 | 41 | 1 | 0 | **100.0%** | 0.0% | 89.4% | 1.00 |
| ema_target3r | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_target3r | new | XAUTUSDT | 47 | 5 | 42 | 42 | 41 | 1 | 0 | **100.0%** | 0.0% | 89.4% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_target3r | XAUTUSDT | ema_trend | 47 | 5 | 0 | 42 | 100.0% | 41 | 29.3% | -12.430 | 5.372 | 17.802 | 1.71 | 0.71 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'risk_gate': 6, 'rr_net_failed': 6, 'trend_ema_filter': 2}}

