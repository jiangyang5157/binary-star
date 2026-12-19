# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_round1.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=7.1s.

## Variant `ema_atr2p0`

H1 — ATR stop 2.0 (cost geometry; reduce fee_R)

- strategy: `ema_trend`; strategy_hash: `d0f9a014f1b4`

- XAUTUSDT [full] decisions=12161 enter=180 timeout=0 busy=89 closed=91 win=30.8% netR=-53.629 grossR=-9.948 feeR=43.680 avgR=-0.589 maxDD=-55.24 TP/SL=28/63
- XAUTUSDT [dev] decisions=9092 enter=127 timeout=0 busy=61 closed=66 win=30.3% netR=-41.204 grossR=-8.000 feeR=33.205 avgR=-0.624 maxDD=-42.63 TP/SL=20/46
- XAUTUSDT [val] decisions=3069 enter=53 timeout=0 busy=28 closed=25 win=32.0% netR=-12.424 grossR=-1.949 feeR=10.476 avgR=-0.497 maxDD=-12.61 TP/SL=8/17
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=180 timeout=0 busy=89 closed=91 win=30.8% netR=-53.629 grossR=-9.948 feeR=43.680 avgR=-0.589 maxDD=-55.24 TP/SL=28/63

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_atr2p0 | dev | XAUTUSDT | 66 | 30.3% | -41.204 | -0.624 | -8.000 | 33.205 | 0.50 | 1.42 | -1.51 | 0.94 | 0.41 | -1.66 | 8 | -42.63 | 20/46 |
| ema_atr2p0 | val | XAUTUSDT | 25 | 32.0% | -12.424 | -0.497 | -1.949 | 10.476 | 0.42 | 1.44 | -1.41 | 1.02 | 0.48 | -1.63 | 5 | -12.61 | 8/17 |
| ema_atr2p0 | full | XAUTUSDT | 91 | 30.8% | -53.629 | -0.589 | -9.948 | 43.680 | 0.48 | 1.43 | -1.48 | 0.96 | 0.43 | -1.66 | 9 | -55.24 | 28/63 |
| ema_atr2p0 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_atr2p0 | new | XAUTUSDT | 91 | 30.8% | -53.629 | -0.589 | -9.948 | 43.680 | 0.48 | 1.43 | -1.48 | 0.96 | 0.43 | -1.66 | 9 | -55.24 | 28/63 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_atr2p0 | dev | XAUTUSDT | 127 | 61 | 66 | 66 | 66 | 0 | 0 | **100.0%** | 0.0% | 52.0% | 1.00 |
| ema_atr2p0 | val | XAUTUSDT | 53 | 28 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 47.2% | 1.00 |
| ema_atr2p0 | full | XAUTUSDT | 180 | 89 | 91 | 91 | 91 | 0 | 0 | **100.0%** | 0.0% | 50.6% | 1.00 |
| ema_atr2p0 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_atr2p0 | new | XAUTUSDT | 180 | 89 | 91 | 91 | 91 | 0 | 0 | **100.0%** | 0.0% | 50.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_atr2p0 | XAUTUSDT | ema_trend | 180 | 89 | 0 | 91 | 100.0% | 91 | 30.8% | -53.629 | -9.948 | 43.680 | 0.96 | 0.43 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'risk_gate': 321, 'rr_net_failed': 321, 'trend_ema_filter': 17}}

## Variant `ema_21x55`

H2 — slower 21x55 cross, trend EMA 200 (20/80 proxy; fewer, bigger trends)

- strategy: `ema_trend`; strategy_hash: `4e5b38948899`

- XAUTUSDT [full] decisions=12161 enter=21 timeout=0 busy=8 closed=13 win=53.8% netR=0.692 grossR=7.040 feeR=6.348 avgR=0.053 maxDD=-6.16 TP/SL=7/6
- XAUTUSDT [dev] decisions=9092 enter=12 timeout=0 busy=5 closed=7 win=71.4% netR=3.725 grossR=7.333 feeR=3.607 avgR=0.532 maxDD=-1.75 TP/SL=5/2
- XAUTUSDT [val] decisions=3069 enter=9 timeout=0 busy=3 closed=6 win=33.3% netR=-3.034 grossR=-0.293 feeR=2.741 avgR=-0.506 maxDD=-4.41 TP/SL=2/4
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=21 timeout=0 busy=8 closed=13 win=53.8% netR=0.692 grossR=7.040 feeR=6.348 avgR=0.053 maxDD=-6.16 TP/SL=7/6

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_21x55 | dev | XAUTUSDT | 7 | 71.4% | 3.725 | 0.532 | 7.333 | 3.607 | 0.52 | 1.37 | -1.55 | 0.88 | 2.20 | -1.63 | 1 | -1.75 | 5/2 |
| ema_21x55 | val | XAUTUSDT | 6 | 33.3% | -3.034 | -0.506 | -0.293 | 2.741 | 0.46 | 1.30 | -1.41 | 0.92 | 0.46 | -1.55 | 2 | -4.41 | 2/4 |
| ema_21x55 | full | XAUTUSDT | 13 | 53.8% | 0.692 | 0.053 | 7.040 | 6.348 | 0.49 | 1.35 | -1.46 | 0.92 | 1.08 | -1.63 | 3 | -6.16 | 7/6 |
| ema_21x55 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_21x55 | new | XAUTUSDT | 13 | 53.8% | 0.692 | 0.053 | 7.040 | 6.348 | 0.49 | 1.35 | -1.46 | 0.92 | 1.08 | -1.63 | 3 | -6.16 | 7/6 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_21x55 | dev | XAUTUSDT | 12 | 5 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 58.3% | 1.00 |
| ema_21x55 | val | XAUTUSDT | 9 | 3 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| ema_21x55 | full | XAUTUSDT | 21 | 8 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 61.9% | 1.00 |
| ema_21x55 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_21x55 | new | XAUTUSDT | 21 | 8 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 61.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_21x55 | XAUTUSDT | ema_trend | 21 | 8 | 0 | 13 | 100.0% | 13 | 53.8% | 0.692 | 7.040 | 6.348 | 0.92 | 1.08 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11295, 'macro_filter': 723, 'risk_gate': 120, 'rr_net_failed': 120, 'trend_ema_filter': 2}}

## Variant `ema_no_macro`

H3 — drop macro alignment filter (micro cross + EMA55 only; more signals)

- strategy: `ema_trend`; strategy_hash: `6078793d5be6`

- XAUTUSDT [full] decisions=12161 enter=389 timeout=0 busy=169 closed=219 win=37.9% netR=-96.437 grossR=19.128 feeR=115.565 avgR=-0.440 maxDD=-103.00 TP/SL=83/136
- XAUTUSDT [dev] decisions=9092 enter=254 timeout=0 busy=108 closed=146 win=39.7% netR=-58.958 grossR=20.383 feeR=79.341 avgR=-0.404 maxDD=-64.26 TP/SL=58/88
- XAUTUSDT [val] decisions=3069 enter=135 timeout=0 busy=61 closed=73 win=34.2% netR=-37.479 grossR=-1.256 feeR=36.223 avgR=-0.513 maxDD=-38.74 TP/SL=25/48
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=389 timeout=0 busy=169 closed=219 win=37.9% netR=-96.437 grossR=19.128 feeR=115.565 avgR=-0.440 maxDD=-103.00 TP/SL=83/136

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_no_macro | dev | XAUTUSDT | 146 | 39.7% | -58.958 | -0.404 | 20.383 | 79.341 | 0.54 | 1.32 | -1.54 | 0.86 | 0.56 | -1.66 | 6 | -64.26 | 58/88 |
| ema_no_macro | val | XAUTUSDT | 73 | 34.2% | -37.479 | -0.513 | -1.256 | 36.223 | 0.50 | 1.40 | -1.51 | 0.93 | 0.48 | -1.64 | 10 | -38.74 | 25/48 |
| ema_no_macro | full | XAUTUSDT | 219 | 37.9% | -96.437 | -0.440 | 19.128 | 115.565 | 0.53 | 1.34 | -1.53 | 0.88 | 0.54 | -1.66 | 10 | -103.00 | 83/136 |
| ema_no_macro | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_no_macro | new | XAUTUSDT | 219 | 37.9% | -96.437 | -0.440 | 19.128 | 115.565 | 0.53 | 1.34 | -1.53 | 0.88 | 0.54 | -1.66 | 10 | -103.00 | 83/136 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_no_macro | dev | XAUTUSDT | 254 | 108 | 146 | 146 | 146 | 0 | 0 | **100.0%** | 0.0% | 57.5% | 1.00 |
| ema_no_macro | val | XAUTUSDT | 135 | 61 | 74 | 74 | 73 | 1 | 0 | **100.0%** | 0.0% | 54.8% | 1.00 |
| ema_no_macro | full | XAUTUSDT | 389 | 169 | 220 | 220 | 219 | 1 | 0 | **100.0%** | 0.0% | 56.6% | 1.00 |
| ema_no_macro | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_no_macro | new | XAUTUSDT | 389 | 169 | 220 | 220 | 219 | 1 | 0 | **100.0%** | 0.0% | 56.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_no_macro | XAUTUSDT | ema_trend | 389 | 169 | 0 | 220 | 100.0% | 219 | 37.9% | -96.437 | 19.128 | 115.565 | 0.88 | 0.54 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'risk_gate': 1287, 'rr_net_failed': 1287, 'trend_ema_filter': 549}}

## Variant `ema_adx22`

H4 — micro ADX >= 22 filter (trend strength)

- strategy: `ema_trend`; strategy_hash: `9a3f1bae319f`

- XAUTUSDT [full] decisions=12161 enter=39 timeout=0 busy=12 closed=27 win=44.4% netR=-6.975 grossR=7.595 feeR=14.570 avgR=-0.258 maxDD=-11.34 TP/SL=12/15
- XAUTUSDT [dev] decisions=9092 enter=28 timeout=0 busy=8 closed=20 win=50.0% netR=-2.128 grossR=8.885 feeR=11.013 avgR=-0.106 maxDD=-5.12 TP/SL=10/10
- XAUTUSDT [val] decisions=3069 enter=11 timeout=0 busy=4 closed=7 win=28.6% netR=-4.848 grossR=-1.290 feeR=3.558 avgR=-0.693 maxDD=-6.22 TP/SL=2/5
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=39 timeout=0 busy=12 closed=27 win=44.4% netR=-6.975 grossR=7.595 feeR=14.570 avgR=-0.258 maxDD=-11.34 TP/SL=12/15

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_adx22 | dev | XAUTUSDT | 20 | 50.0% | -2.128 | -0.106 | 8.885 | 11.013 | 0.55 | 1.34 | -1.55 | 0.86 | 0.86 | -1.65 | 3 | -5.12 | 10/10 |
| ema_adx22 | val | XAUTUSDT | 7 | 28.6% | -4.848 | -0.693 | -1.290 | 3.558 | 0.51 | 1.30 | -1.49 | 0.87 | 0.35 | -1.62 | 4 | -6.22 | 2/5 |
| ema_adx22 | full | XAUTUSDT | 27 | 44.4% | -6.975 | -0.258 | 7.595 | 14.570 | 0.54 | 1.33 | -1.53 | 0.87 | 0.70 | -1.65 | 4 | -11.34 | 12/15 |
| ema_adx22 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_adx22 | new | XAUTUSDT | 27 | 44.4% | -6.975 | -0.258 | 7.595 | 14.570 | 0.54 | 1.33 | -1.53 | 0.87 | 0.70 | -1.65 | 4 | -11.34 | 12/15 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22 | dev | XAUTUSDT | 28 | 8 | 20 | 20 | 20 | 0 | 0 | **100.0%** | 0.0% | 71.4% | 1.00 |
| ema_adx22 | val | XAUTUSDT | 11 | 4 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 63.6% | 1.00 |
| ema_adx22 | full | XAUTUSDT | 39 | 12 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 69.2% | 1.00 |
| ema_adx22 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_adx22 | new | XAUTUSDT | 39 | 12 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 69.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_adx22 | XAUTUSDT | ema_trend | 39 | 12 | 0 | 27 | 100.0% | 27 | 44.4% | -6.975 | 7.595 | 14.570 | 0.87 | 0.70 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'micro_adx_low': 368, 'risk_gate': 94, 'rr_net_failed': 94, 'trend_ema_filter': 17}}

## Variant `ema_target3r`

H5 — target 3R (let winners run; fewer TP, higher avg win)

- strategy: `ema_trend`; strategy_hash: `7228e4c3344d`

- XAUTUSDT [full] decisions=12161 enter=284 timeout=0 busy=143 closed=141 win=23.4% netR=-127.332 grossR=-17.623 feeR=109.709 avgR=-0.903 maxDD=-130.16 TP/SL=33/108
- XAUTUSDT [dev] decisions=9092 enter=218 timeout=0 busy=108 closed=110 win=20.9% netR=-113.901 grossR=-24.134 feeR=89.767 avgR=-1.035 maxDD=-114.42 TP/SL=23/87
- XAUTUSDT [val] decisions=3069 enter=66 timeout=0 busy=35 closed=31 win=32.3% netR=-13.431 grossR=6.510 feeR=19.942 avgR=-0.433 maxDD=-16.18 TP/SL=10/21
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=284 timeout=0 busy=143 closed=141 win=23.4% netR=-127.332 grossR=-17.623 feeR=109.709 avgR=-0.903 maxDD=-130.16 TP/SL=33/108

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_target3r | dev | XAUTUSDT | 110 | 20.9% | -113.901 | -1.035 | -24.134 | 89.767 | 0.82 | 1.93 | -1.82 | 1.06 | 0.28 | -2.33 | 11 | -114.42 | 23/87 |
| ema_target3r | val | XAUTUSDT | 31 | 32.3% | -13.431 | -0.433 | 6.510 | 19.942 | 0.64 | 2.14 | -1.66 | 1.29 | 0.61 | -2.18 | 5 | -16.18 | 10/21 |
| ema_target3r | full | XAUTUSDT | 141 | 23.4% | -127.332 | -0.903 | -17.623 | 109.709 | 0.78 | 2.00 | -1.79 | 1.12 | 0.34 | -2.33 | 11 | -130.16 | 33/108 |
| ema_target3r | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_target3r | new | XAUTUSDT | 141 | 23.4% | -127.332 | -0.903 | -17.623 | 109.709 | 0.78 | 2.00 | -1.79 | 1.12 | 0.34 | -2.33 | 11 | -130.16 | 33/108 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_target3r | dev | XAUTUSDT | 218 | 108 | 110 | 110 | 110 | 0 | 0 | **100.0%** | 0.0% | 50.5% | 1.00 |
| ema_target3r | val | XAUTUSDT | 66 | 35 | 31 | 31 | 31 | 0 | 0 | **100.0%** | 0.0% | 47.0% | 1.00 |
| ema_target3r | full | XAUTUSDT | 284 | 143 | 141 | 141 | 141 | 0 | 0 | **100.0%** | 0.0% | 49.6% | 1.00 |
| ema_target3r | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_target3r | new | XAUTUSDT | 284 | 143 | 141 | 141 | 141 | 0 | 0 | **100.0%** | 0.0% | 49.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_target3r | XAUTUSDT | ema_trend | 284 | 143 | 0 | 141 | 100.0% | 141 | 23.4% | -127.332 | -17.623 | 109.709 | 1.12 | 0.34 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'risk_gate': 217, 'rr_net_failed': 217, 'trend_ema_filter': 17}}

