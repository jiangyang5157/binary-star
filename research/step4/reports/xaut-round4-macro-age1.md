# Step4 research run（0 LLM）

> variants=`research/step4/configs/xaut_round4_macro_age1.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=8.7s.

## Variant `xaut_macro_age1_short_atr2p0`

control: macro 1h age1 short, ADX0, ATR2.0, TP2R

- strategy: `ema_trend`; strategy_hash: `488d0fc4ae43`

- XAUTUSDT [full] decisions=12161 enter=176 timeout=0 busy=105 closed=70 win=50.0% netR=2.968 grossR=30.522 feeR=27.554 avgR=0.042 maxDD=-14.10 TP/SL=35/35
- XAUTUSDT [dev] decisions=9092 enter=134 timeout=0 busy=82 closed=52 win=51.9% netR=2.889 grossR=24.930 feeR=22.041 avgR=0.056 maxDD=-14.10 TP/SL=27/25
- XAUTUSDT [val] decisions=3069 enter=42 timeout=0 busy=23 closed=18 win=44.4% netR=0.079 grossR=5.592 feeR=5.513 avgR=0.004 maxDD=-4.87 TP/SL=8/10
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=176 timeout=0 busy=105 closed=70 win=50.0% netR=2.968 grossR=30.522 feeR=27.554 avgR=0.042 maxDD=-14.10 TP/SL=35/35

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_age1_short_atr2p0 | dev | XAUTUSDT | 52 | 51.9% | 2.889 | 0.056 | 24.930 | 22.041 | 0.42 | 1.50 | -1.50 | 1.00 | 1.08 | -4.48 | 4 | -14.10 | 27/25 |
| xaut_macro_age1_short_atr2p0 | val | XAUTUSDT | 18 | 44.4% | 0.079 | 0.004 | 5.592 | 5.513 | 0.31 | 1.67 | -1.33 | 1.26 | 1.01 | -1.76 | 4 | -4.87 | 8/10 |
| xaut_macro_age1_short_atr2p0 | full | XAUTUSDT | 70 | 50.0% | 2.968 | 0.042 | 30.522 | 27.554 | 0.39 | 1.54 | -1.45 | 1.06 | 1.06 | -4.48 | 4 | -14.10 | 35/35 |
| xaut_macro_age1_short_atr2p0 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_age1_short_atr2p0 | new | XAUTUSDT | 70 | 50.0% | 2.968 | 0.042 | 30.522 | 27.554 | 0.39 | 1.54 | -1.45 | 1.06 | 1.06 | -4.48 | 4 | -14.10 | 35/35 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_atr2p0 | dev | XAUTUSDT | 134 | 82 | 52 | 52 | 52 | 0 | 0 | **100.0%** | 0.0% | 38.8% | 1.00 |
| xaut_macro_age1_short_atr2p0 | val | XAUTUSDT | 42 | 23 | 19 | 19 | 18 | 1 | 0 | **100.0%** | 0.0% | 45.2% | 1.00 |
| xaut_macro_age1_short_atr2p0 | full | XAUTUSDT | 176 | 105 | 71 | 71 | 70 | 1 | 0 | **100.0%** | 0.0% | 40.3% | 1.00 |
| xaut_macro_age1_short_atr2p0 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_age1_short_atr2p0 | new | XAUTUSDT | 176 | 105 | 71 | 71 | 70 | 1 | 0 | **100.0%** | 0.0% | 40.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_atr2p0 | XAUTUSDT | ema_trend | 176 | 105 | 0 | 71 | 100.0% | 70 | 50.0% | 2.968 | 30.522 | 27.554 | 1.06 | 1.06 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'risk_gate': 48, 'rr_net_failed': 48, 'trend_ema_filter': 46}}

## Variant `xaut_macro_age1_short_atr2p5`

macro age1 short ADX0 ATR2.5 TP2R

- strategy: `ema_trend`; strategy_hash: `f3394fad625a`

- XAUTUSDT [full] decisions=12161 enter=184 timeout=0 busy=118 closed=65 win=46.2% netR=-3.663 grossR=26.209 feeR=29.872 avgR=-0.056 maxDD=-22.20 TP/SL=30/35
- XAUTUSDT [dev] decisions=9092 enter=142 timeout=0 busy=93 closed=49 win=49.0% netR=-1.509 grossR=24.357 feeR=25.866 avgR=-0.031 maxDD=-21.01 TP/SL=24/25
- XAUTUSDT [val] decisions=3069 enter=42 timeout=0 busy=25 closed=16 win=37.5% netR=-2.154 grossR=1.852 feeR=4.006 avgR=-0.135 maxDD=-5.87 TP/SL=6/10
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=184 timeout=0 busy=118 closed=65 win=46.2% netR=-3.663 grossR=26.209 feeR=29.872 avgR=-0.056 maxDD=-22.20 TP/SL=30/35

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_age1_short_atr2p5 | dev | XAUTUSDT | 49 | 49.0% | -1.509 | -0.031 | 24.357 | 25.866 | 0.53 | 1.71 | -1.71 | 1.00 | 0.96 | -6.83 | 5 | -21.01 | 24/25 |
| xaut_macro_age1_short_atr2p5 | val | XAUTUSDT | 16 | 37.5% | -2.154 | -0.135 | 1.852 | 4.006 | 0.25 | 1.72 | -1.25 | 1.38 | 0.83 | -1.57 | 5 | -5.87 | 6/10 |
| xaut_macro_age1_short_atr2p5 | full | XAUTUSDT | 65 | 46.2% | -3.663 | -0.056 | 26.209 | 29.872 | 0.46 | 1.72 | -1.58 | 1.09 | 0.93 | -6.83 | 5 | -22.20 | 30/35 |
| xaut_macro_age1_short_atr2p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_age1_short_atr2p5 | new | XAUTUSDT | 65 | 46.2% | -3.663 | -0.056 | 26.209 | 29.872 | 0.46 | 1.72 | -1.58 | 1.09 | 0.93 | -6.83 | 5 | -22.20 | 30/35 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_atr2p5 | dev | XAUTUSDT | 142 | 93 | 49 | 49 | 49 | 0 | 0 | **100.0%** | 0.0% | 34.5% | 1.00 |
| xaut_macro_age1_short_atr2p5 | val | XAUTUSDT | 42 | 25 | 17 | 17 | 16 | 1 | 0 | **100.0%** | 0.0% | 40.5% | 1.00 |
| xaut_macro_age1_short_atr2p5 | full | XAUTUSDT | 184 | 118 | 66 | 66 | 65 | 1 | 0 | **100.0%** | 0.0% | 35.9% | 1.00 |
| xaut_macro_age1_short_atr2p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_age1_short_atr2p5 | new | XAUTUSDT | 184 | 118 | 66 | 66 | 65 | 1 | 0 | **100.0%** | 0.0% | 35.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_atr2p5 | XAUTUSDT | ema_trend | 184 | 118 | 0 | 66 | 100.0% | 65 | 46.2% | -3.663 | 26.209 | 29.872 | 1.09 | 0.93 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'risk_gate': 40, 'rr_net_failed': 40}}

## Variant `xaut_macro_age1_short_atr1p5`

macro age1 short ADX0 ATR1.5 TP2R

- strategy: `ema_trend`; strategy_hash: `e9e045f79594`

- XAUTUSDT [full] decisions=12161 enter=162 timeout=0 busy=87 closed=75 win=52.0% netR=-2.942 grossR=35.439 feeR=38.381 avgR=-0.039 maxDD=-17.06 TP/SL=39/36
- XAUTUSDT [dev] decisions=9092 enter=124 timeout=0 busy=68 closed=56 win=53.6% netR=-3.850 grossR=28.114 feeR=31.964 avgR=-0.069 maxDD=-15.31 TP/SL=30/26
- XAUTUSDT [val] decisions=3069 enter=38 timeout=0 busy=19 closed=19 win=47.4% netR=0.908 grossR=7.325 feeR=6.417 avgR=0.048 maxDD=-6.33 TP/SL=9/10
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=162 timeout=0 busy=87 closed=75 win=52.0% netR=-2.942 grossR=35.439 feeR=38.381 avgR=-0.039 maxDD=-17.06 TP/SL=39/36

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_age1_short_atr1p5 | dev | XAUTUSDT | 56 | 53.6% | -3.850 | -0.069 | 28.114 | 31.964 | 0.57 | 1.37 | -1.73 | 0.79 | 0.91 | -8.54 | 5 | -15.31 | 30/26 |
| xaut_macro_age1_short_atr1p5 | val | XAUTUSDT | 19 | 47.4% | 0.908 | 0.048 | 7.325 | 6.417 | 0.34 | 1.60 | -1.35 | 1.19 | 1.07 | -1.64 | 5 | -6.33 | 9/10 |
| xaut_macro_age1_short_atr1p5 | full | XAUTUSDT | 75 | 52.0% | -2.942 | -0.039 | 35.439 | 38.381 | 0.51 | 1.42 | -1.62 | 0.88 | 0.95 | -8.54 | 5 | -17.06 | 39/36 |
| xaut_macro_age1_short_atr1p5 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_age1_short_atr1p5 | new | XAUTUSDT | 75 | 52.0% | -2.942 | -0.039 | 35.439 | 38.381 | 0.51 | 1.42 | -1.62 | 0.88 | 0.95 | -8.54 | 5 | -17.06 | 39/36 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_atr1p5 | dev | XAUTUSDT | 124 | 68 | 56 | 56 | 56 | 0 | 0 | **100.0%** | 0.0% | 45.2% | 1.00 |
| xaut_macro_age1_short_atr1p5 | val | XAUTUSDT | 38 | 19 | 19 | 19 | 19 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| xaut_macro_age1_short_atr1p5 | full | XAUTUSDT | 162 | 87 | 75 | 75 | 75 | 0 | 0 | **100.0%** | 0.0% | 46.3% | 1.00 |
| xaut_macro_age1_short_atr1p5 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_age1_short_atr1p5 | new | XAUTUSDT | 162 | 87 | 75 | 75 | 75 | 0 | 0 | **100.0%** | 0.0% | 46.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_atr1p5 | XAUTUSDT | ema_trend | 162 | 87 | 0 | 75 | 100.0% | 75 | 52.0% | -2.942 | 35.439 | 38.381 | 0.88 | 0.95 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'risk_gate': 62, 'rr_net_failed': 62, 'trend_ema_filter': 46}}

## Variant `xaut_macro_age1_short_adx20`

macro age1 short ADX20 ATR2.0 TP2R

- strategy: `ema_trend`; strategy_hash: `fbd1bbc35e6f`

- XAUTUSDT [full] decisions=12161 enter=86 timeout=0 busy=43 closed=42 win=40.5% netR=-19.135 grossR=7.132 feeR=26.267 avgR=-0.456 maxDD=-26.63 TP/SL=17/25
- XAUTUSDT [dev] decisions=9092 enter=62 timeout=0 busy=30 closed=32 win=40.6% netR=-17.186 grossR=6.193 feeR=23.379 avgR=-0.537 maxDD=-25.44 TP/SL=13/19
- XAUTUSDT [val] decisions=3069 enter=24 timeout=0 busy=13 closed=10 win=40.0% netR=-1.949 grossR=0.939 feeR=2.888 avgR=-0.195 maxDD=-3.63 TP/SL=4/6
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=86 timeout=0 busy=43 closed=42 win=40.5% netR=-19.135 grossR=7.132 feeR=26.267 avgR=-0.456 maxDD=-26.63 TP/SL=17/25

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_age1_short_adx20 | dev | XAUTUSDT | 32 | 40.6% | -17.186 | -0.537 | 6.193 | 23.379 | 0.73 | 1.55 | -1.97 | 0.79 | 0.54 | -6.46 | 4 | -25.44 | 13/19 |
| xaut_macro_age1_short_adx20 | val | XAUTUSDT | 10 | 40.0% | -1.949 | -0.195 | 0.939 | 2.888 | 0.29 | 1.51 | -1.33 | 1.13 | 0.76 | -1.76 | 3 | -3.63 | 4/6 |
| xaut_macro_age1_short_adx20 | full | XAUTUSDT | 42 | 40.5% | -19.135 | -0.456 | 7.132 | 26.267 | 0.63 | 1.54 | -1.81 | 0.85 | 0.58 | -6.46 | 4 | -26.63 | 17/25 |
| xaut_macro_age1_short_adx20 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_age1_short_adx20 | new | XAUTUSDT | 42 | 40.5% | -19.135 | -0.456 | 7.132 | 26.267 | 0.63 | 1.54 | -1.81 | 0.85 | 0.58 | -6.46 | 4 | -26.63 | 17/25 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_adx20 | dev | XAUTUSDT | 62 | 30 | 32 | 32 | 32 | 0 | 0 | **100.0%** | 0.0% | 51.6% | 1.00 |
| xaut_macro_age1_short_adx20 | val | XAUTUSDT | 24 | 13 | 11 | 11 | 10 | 1 | 0 | **100.0%** | 0.0% | 45.8% | 1.00 |
| xaut_macro_age1_short_adx20 | full | XAUTUSDT | 86 | 43 | 43 | 43 | 42 | 1 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| xaut_macro_age1_short_adx20 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_age1_short_adx20 | new | XAUTUSDT | 86 | 43 | 43 | 43 | 42 | 1 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_adx20 | XAUTUSDT | ema_trend | 86 | 43 | 0 | 43 | 100.0% | 42 | 40.5% | -19.135 | 7.132 | 26.267 | 0.85 | 0.58 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'micro_adx_low': 130, 'trend_ema_filter': 46, 'risk_gate': 8, 'rr_net_failed': 8}}

## Variant `xaut_macro_age1_short_adx25`

macro age1 short ADX25 ATR2.0 TP2R

- strategy: `ema_trend`; strategy_hash: `f3c35d236509`

- XAUTUSDT [full] decisions=12161 enter=32 timeout=0 busy=16 closed=16 win=31.2% netR=-10.380 grossR=-2.362 feeR=8.018 avgR=-0.649 maxDD=-12.41 TP/SL=5/11
- XAUTUSDT [dev] decisions=9092 enter=22 timeout=0 busy=11 closed=11 win=27.3% netR=-9.569 grossR=-2.740 feeR=6.829 avgR=-0.870 maxDD=-11.59 TP/SL=3/8
- XAUTUSDT [val] decisions=3069 enter=10 timeout=0 busy=5 closed=5 win=40.0% netR=-0.812 grossR=0.378 feeR=1.189 avgR=-0.162 maxDD=-2.45 TP/SL=2/3
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=32 timeout=0 busy=16 closed=16 win=31.2% netR=-10.380 grossR=-2.362 feeR=8.018 avgR=-0.649 maxDD=-12.41 TP/SL=5/11

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_age1_short_adx25 | dev | XAUTUSDT | 11 | 27.3% | -9.569 | -0.870 | -2.740 | 6.829 | 0.62 | 1.39 | -1.72 | 0.81 | 0.30 | -4.48 | 6 | -11.59 | 3/8 |
| xaut_macro_age1_short_adx25 | val | XAUTUSDT | 5 | 40.0% | -0.812 | -0.162 | 0.378 | 1.189 | 0.24 | 1.46 | -1.25 | 1.17 | 0.78 | -1.29 | 2 | -2.45 | 2/3 |
| xaut_macro_age1_short_adx25 | full | XAUTUSDT | 16 | 31.2% | -10.380 | -0.649 | -2.362 | 8.018 | 0.50 | 1.42 | -1.59 | 0.89 | 0.41 | -4.48 | 6 | -12.41 | 5/11 |
| xaut_macro_age1_short_adx25 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_age1_short_adx25 | new | XAUTUSDT | 16 | 31.2% | -10.380 | -0.649 | -2.362 | 8.018 | 0.50 | 1.42 | -1.59 | 0.89 | 0.41 | -4.48 | 6 | -12.41 | 5/11 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_adx25 | dev | XAUTUSDT | 22 | 11 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| xaut_macro_age1_short_adx25 | val | XAUTUSDT | 10 | 5 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| xaut_macro_age1_short_adx25 | full | XAUTUSDT | 32 | 16 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| xaut_macro_age1_short_adx25 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_age1_short_adx25 | new | XAUTUSDT | 32 | 16 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_adx25 | XAUTUSDT | ema_trend | 32 | 16 | 0 | 16 | 100.0% | 16 | 31.2% | -10.380 | -2.362 | 8.018 | 0.89 | 0.41 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'micro_adx_low': 188, 'trend_ema_filter': 46, 'risk_gate': 4, 'rr_net_failed': 4}}

## Variant `xaut_macro_age1_short_target3r`

macro age1 short ADX0 ATR2.0 TP3R

- strategy: `ema_trend`; strategy_hash: `848c2082e601`

- XAUTUSDT [full] decisions=12161 enter=200 timeout=0 busy=128 closed=71 win=39.4% netR=-0.159 grossR=43.876 feeR=44.035 avgR=-0.002 maxDD=-28.85 TP/SL=29/42
- XAUTUSDT [dev] decisions=9092 enter=158 timeout=0 busy=104 closed=54 win=40.7% netR=-0.667 grossR=38.083 feeR=38.750 avgR=-0.012 maxDD=-28.85 TP/SL=23/31
- XAUTUSDT [val] decisions=3069 enter=42 timeout=0 busy=24 closed=17 win=35.3% netR=0.508 grossR=5.793 feeR=5.285 avgR=0.030 maxDD=-6.08 TP/SL=6/11
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=200 timeout=0 busy=128 closed=71 win=39.4% netR=-0.159 grossR=43.876 feeR=44.035 avgR=-0.002 maxDD=-28.85 TP/SL=29/42

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_age1_short_target3r | dev | XAUTUSDT | 54 | 40.7% | -0.667 | -0.012 | 38.083 | 38.750 | 0.72 | 2.59 | -1.80 | 1.44 | 0.99 | -9.57 | 7 | -28.85 | 23/31 |
| xaut_macro_age1_short_target3r | val | XAUTUSDT | 17 | 35.3% | 0.508 | 0.030 | 5.793 | 5.285 | 0.31 | 2.50 | -1.32 | 1.90 | 1.04 | -1.76 | 5 | -6.08 | 6/11 |
| xaut_macro_age1_short_target3r | full | XAUTUSDT | 71 | 39.4% | -0.159 | -0.002 | 43.876 | 44.035 | 0.62 | 2.57 | -1.68 | 1.53 | 1.00 | -9.57 | 7 | -28.85 | 29/42 |
| xaut_macro_age1_short_target3r | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_age1_short_target3r | new | XAUTUSDT | 71 | 39.4% | -0.159 | -0.002 | 43.876 | 44.035 | 0.62 | 2.57 | -1.68 | 1.53 | 1.00 | -9.57 | 7 | -28.85 | 29/42 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_target3r | dev | XAUTUSDT | 158 | 104 | 54 | 54 | 54 | 0 | 0 | **100.0%** | 0.0% | 34.2% | 1.00 |
| xaut_macro_age1_short_target3r | val | XAUTUSDT | 42 | 24 | 18 | 18 | 17 | 1 | 0 | **100.0%** | 0.0% | 42.9% | 1.00 |
| xaut_macro_age1_short_target3r | full | XAUTUSDT | 200 | 128 | 72 | 72 | 71 | 1 | 0 | **100.0%** | 0.0% | 36.0% | 1.00 |
| xaut_macro_age1_short_target3r | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_age1_short_target3r | new | XAUTUSDT | 200 | 128 | 72 | 72 | 71 | 1 | 0 | **100.0%** | 0.0% | 36.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_target3r | XAUTUSDT | ema_trend | 200 | 128 | 0 | 72 | 100.0% | 71 | 39.4% | -0.159 | 43.876 | 44.035 | 1.53 | 1.00 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'risk_gate': 24, 'rr_net_failed': 24}}

## Variant `xaut_macro_age1_short_align`

macro age1 short require_macro_alignment true ADX0 ATR2.0 TP2R

- strategy: `ema_trend`; strategy_hash: `9a9f8606de5a`

- XAUTUSDT [full] decisions=12161 enter=62 timeout=0 busy=35 closed=27 win=48.1% netR=-8.022 grossR=11.097 feeR=19.118 avgR=-0.297 maxDD=-17.88 TP/SL=13/14
- XAUTUSDT [dev] decisions=9092 enter=50 timeout=0 busy=29 closed=21 win=47.6% netR=-9.999 grossR=7.135 feeR=17.134 avgR=-0.476 maxDD=-15.96 TP/SL=10/11
- XAUTUSDT [val] decisions=3069 enter=12 timeout=0 busy=6 closed=6 win=50.0% netR=1.977 grossR=3.962 feeR=1.984 avgR=0.330 maxDD=-3.75 TP/SL=3/3
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=62 timeout=0 busy=35 closed=27 win=48.1% netR=-8.022 grossR=11.097 feeR=19.118 avgR=-0.297 maxDD=-17.88 TP/SL=13/14

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_age1_short_align | dev | XAUTUSDT | 21 | 47.6% | -9.999 | -0.476 | 7.135 | 17.134 | 0.82 | 1.49 | -2.27 | 0.66 | 0.60 | -6.46 | 4 | -15.96 | 10/11 |
| xaut_macro_age1_short_align | val | XAUTUSDT | 6 | 50.0% | 1.977 | 0.330 | 3.962 | 1.984 | 0.33 | 1.91 | -1.25 | 1.53 | 1.53 | -1.31 | 3 | -3.75 | 3/3 |
| xaut_macro_age1_short_align | full | XAUTUSDT | 27 | 48.1% | -8.022 | -0.297 | 11.097 | 19.118 | 0.71 | 1.59 | -2.05 | 0.78 | 0.72 | -6.46 | 4 | -17.88 | 13/14 |
| xaut_macro_age1_short_align | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_age1_short_align | new | XAUTUSDT | 27 | 48.1% | -8.022 | -0.297 | 11.097 | 19.118 | 0.71 | 1.59 | -2.05 | 0.78 | 0.72 | -6.46 | 4 | -17.88 | 13/14 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_align | dev | XAUTUSDT | 50 | 29 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 42.0% | 1.00 |
| xaut_macro_age1_short_align | val | XAUTUSDT | 12 | 6 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| xaut_macro_age1_short_align | full | XAUTUSDT | 62 | 35 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 43.5% | 1.00 |
| xaut_macro_age1_short_align | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_age1_short_align | new | XAUTUSDT | 62 | 35 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 43.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_short_align | XAUTUSDT | ema_trend | 62 | 35 | 0 | 27 | 100.0% | 27 | 48.1% | -8.022 | 11.097 | 19.118 | 0.78 | 0.72 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'macro_filter': 192, 'risk_gate': 16, 'rr_net_failed': 16}}

## Variant `xaut_macro_age1_both`

macro age1 both sides ADX0 ATR2.0 TP2R (control)

- strategy: `ema_trend`; strategy_hash: `1874ba7d39f9`

- XAUTUSDT [full] decisions=12161 enter=332 timeout=0 busy=226 closed=106 win=33.0% netR=-43.036 grossR=-7.097 feeR=35.939 avgR=-0.406 maxDD=-45.74 TP/SL=36/70
- XAUTUSDT [dev] decisions=9092 enter=254 timeout=0 busy=171 closed=83 win=32.5% netR=-35.883 grossR=-6.463 feeR=29.421 avgR=-0.432 maxDD=-35.88 TP/SL=28/55
- XAUTUSDT [val] decisions=3069 enter=78 timeout=0 busy=55 closed=23 win=34.8% netR=-7.152 grossR=-0.635 feeR=6.518 avgR=-0.311 maxDD=-11.31 TP/SL=8/15
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=332 timeout=0 busy=226 closed=106 win=33.0% netR=-43.036 grossR=-7.097 feeR=35.939 avgR=-0.406 maxDD=-45.74 TP/SL=36/70

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_macro_age1_both | dev | XAUTUSDT | 83 | 32.5% | -35.883 | -0.432 | -6.463 | 29.421 | 0.35 | 1.49 | -1.36 | 1.10 | 0.53 | -4.48 | 6 | -35.88 | 28/55 |
| xaut_macro_age1_both | val | XAUTUSDT | 23 | 34.8% | -7.152 | -0.311 | -0.635 | 6.518 | 0.28 | 1.53 | -1.29 | 1.18 | 0.63 | -1.45 | 5 | -11.31 | 8/15 |
| xaut_macro_age1_both | full | XAUTUSDT | 106 | 33.0% | -43.036 | -0.406 | -7.097 | 35.939 | 0.34 | 1.50 | -1.35 | 1.12 | 0.55 | -4.48 | 6 | -45.74 | 36/70 |
| xaut_macro_age1_both | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_macro_age1_both | new | XAUTUSDT | 106 | 33.0% | -43.036 | -0.406 | -7.097 | 35.939 | 0.34 | 1.50 | -1.35 | 1.12 | 0.55 | -4.48 | 6 | -45.74 | 36/70 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_both | dev | XAUTUSDT | 254 | 171 | 83 | 83 | 83 | 0 | 0 | **100.0%** | 0.0% | 32.7% | 1.00 |
| xaut_macro_age1_both | val | XAUTUSDT | 78 | 55 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 29.5% | 1.00 |
| xaut_macro_age1_both | full | XAUTUSDT | 332 | 226 | 106 | 106 | 106 | 0 | 0 | **100.0%** | 0.0% | 31.9% | 1.00 |
| xaut_macro_age1_both | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_macro_age1_both | new | XAUTUSDT | 332 | 226 | 106 | 106 | 106 | 0 | 0 | **100.0%** | 0.0% | 31.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_macro_age1_both | XAUTUSDT | ema_trend | 332 | 226 | 0 | 106 | 100.0% | 106 | 33.0% | -43.036 | -7.097 | 35.939 | 1.12 | 0.55 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'trend_ema_filter': 118, 'risk_gate': 88, 'rr_net_failed': 88}}

