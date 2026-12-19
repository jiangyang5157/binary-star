# Step4 research run（0 LLM）

> variants=`research/step4/configs/xaut_round5_macro_filters.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=8.2s.

## Variant `xaut_ma1_short_base`

control: macro age1 short ATR2.0 TP2R

- strategy: `ema_trend`; strategy_hash: `488d0fc4ae43`

- XAUTUSDT [full] decisions=12161 enter=176 timeout=0 busy=105 closed=70 win=50.0% netR=2.968 grossR=30.522 feeR=27.554 avgR=0.042 maxDD=-14.10 TP/SL=35/35
- XAUTUSDT [dev] decisions=9092 enter=134 timeout=0 busy=82 closed=52 win=51.9% netR=2.889 grossR=24.930 feeR=22.041 avgR=0.056 maxDD=-14.10 TP/SL=27/25
- XAUTUSDT [val] decisions=3069 enter=42 timeout=0 busy=23 closed=18 win=44.4% netR=0.079 grossR=5.592 feeR=5.513 avgR=0.004 maxDD=-4.87 TP/SL=8/10
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=176 timeout=0 busy=105 closed=70 win=50.0% netR=2.968 grossR=30.522 feeR=27.554 avgR=0.042 maxDD=-14.10 TP/SL=35/35

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_short_base | dev | XAUTUSDT | 52 | 51.9% | 2.889 | 0.056 | 24.930 | 22.041 | 0.42 | 1.50 | -1.50 | 1.00 | 1.08 | -4.48 | 4 | -14.10 | 27/25 |
| xaut_ma1_short_base | val | XAUTUSDT | 18 | 44.4% | 0.079 | 0.004 | 5.592 | 5.513 | 0.31 | 1.67 | -1.33 | 1.26 | 1.01 | -1.76 | 4 | -4.87 | 8/10 |
| xaut_ma1_short_base | full | XAUTUSDT | 70 | 50.0% | 2.968 | 0.042 | 30.522 | 27.554 | 0.39 | 1.54 | -1.45 | 1.06 | 1.06 | -4.48 | 4 | -14.10 | 35/35 |
| xaut_ma1_short_base | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_short_base | new | XAUTUSDT | 70 | 50.0% | 2.968 | 0.042 | 30.522 | 27.554 | 0.39 | 1.54 | -1.45 | 1.06 | 1.06 | -4.48 | 4 | -14.10 | 35/35 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_base | dev | XAUTUSDT | 134 | 82 | 52 | 52 | 52 | 0 | 0 | **100.0%** | 0.0% | 38.8% | 1.00 |
| xaut_ma1_short_base | val | XAUTUSDT | 42 | 23 | 19 | 19 | 18 | 1 | 0 | **100.0%** | 0.0% | 45.2% | 1.00 |
| xaut_ma1_short_base | full | XAUTUSDT | 176 | 105 | 71 | 71 | 70 | 1 | 0 | **100.0%** | 0.0% | 40.3% | 1.00 |
| xaut_ma1_short_base | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_short_base | new | XAUTUSDT | 176 | 105 | 71 | 71 | 70 | 1 | 0 | **100.0%** | 0.0% | 40.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_base | XAUTUSDT | ema_trend | 176 | 105 | 0 | 71 | 100.0% | 70 | 50.0% | 2.968 | 30.522 | 27.554 | 1.06 | 1.06 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'risk_gate': 48, 'rr_net_failed': 48, 'trend_ema_filter': 46}}

## Variant `xaut_ma1_short_maxadx30`

macro age1 short + max_adx 30

- strategy: `ema_trend`; strategy_hash: `1e1579677e94`

- XAUTUSDT [full] decisions=12161 enter=164 timeout=0 busy=97 closed=66 win=51.5% netR=9.287 grossR=32.601 feeR=23.313 avgR=0.141 maxDD=-11.56 TP/SL=34/32
- XAUTUSDT [dev] decisions=9092 enter=126 timeout=0 busy=76 closed=50 win=52.0% netR=6.654 grossR=25.008 feeR=18.354 avgR=0.133 maxDD=-11.56 TP/SL=26/24
- XAUTUSDT [val] decisions=3069 enter=38 timeout=0 busy=21 closed=16 win=50.0% netR=2.633 grossR=7.592 feeR=4.959 avgR=0.165 maxDD=-3.61 TP/SL=8/8
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=164 timeout=0 busy=97 closed=66 win=51.5% netR=9.287 grossR=32.601 feeR=23.313 avgR=0.141 maxDD=-11.56 TP/SL=34/32

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_short_maxadx30 | dev | XAUTUSDT | 50 | 52.0% | 6.654 | 0.133 | 25.008 | 18.354 | 0.37 | 1.53 | -1.38 | 1.11 | 1.20 | -2.71 | 4 | -11.56 | 26/24 |
| xaut_ma1_short_maxadx30 | val | XAUTUSDT | 16 | 50.0% | 2.633 | 0.165 | 7.592 | 4.959 | 0.31 | 1.67 | -1.34 | 1.25 | 1.25 | -1.76 | 3 | -3.61 | 8/8 |
| xaut_ma1_short_maxadx30 | full | XAUTUSDT | 66 | 51.5% | 9.287 | 0.141 | 32.601 | 23.313 | 0.35 | 1.56 | -1.37 | 1.14 | 1.21 | -2.71 | 4 | -11.56 | 34/32 |
| xaut_ma1_short_maxadx30 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_short_maxadx30 | new | XAUTUSDT | 66 | 51.5% | 9.287 | 0.141 | 32.601 | 23.313 | 0.35 | 1.56 | -1.37 | 1.14 | 1.21 | -2.71 | 4 | -11.56 | 34/32 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_maxadx30 | dev | XAUTUSDT | 126 | 76 | 50 | 50 | 50 | 0 | 0 | **100.0%** | 0.0% | 39.7% | 1.00 |
| xaut_ma1_short_maxadx30 | val | XAUTUSDT | 38 | 21 | 17 | 17 | 16 | 1 | 0 | **100.0%** | 0.0% | 44.7% | 1.00 |
| xaut_ma1_short_maxadx30 | full | XAUTUSDT | 164 | 97 | 67 | 67 | 66 | 1 | 0 | **100.0%** | 0.0% | 40.9% | 1.00 |
| xaut_ma1_short_maxadx30 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_short_maxadx30 | new | XAUTUSDT | 164 | 97 | 67 | 67 | 66 | 1 | 0 | **100.0%** | 0.0% | 40.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_maxadx30 | XAUTUSDT | ema_trend | 164 | 97 | 0 | 67 | 100.0% | 66 | 51.5% | 9.287 | 32.601 | 23.313 | 1.14 | 1.21 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'risk_gate': 48, 'rr_net_failed': 48, 'trend_ema_filter': 46, 'micro_adx_high': 12}}

## Variant `xaut_ma1_short_exvol`

macro age1 short + exclude extreme vol

- strategy: `ema_trend`; strategy_hash: `f7aab659d0d4`

- XAUTUSDT [full] decisions=12161 enter=158 timeout=0 busy=95 closed=62 win=51.6% netR=9.070 grossR=30.876 feeR=21.805 avgR=0.146 maxDD=-7.57 TP/SL=32/30
- XAUTUSDT [dev] decisions=9092 enter=120 timeout=0 busy=74 closed=46 win=54.3% netR=9.679 grossR=26.908 feeR=17.230 avgR=0.210 maxDD=-7.57 TP/SL=25/21
- XAUTUSDT [val] decisions=3069 enter=38 timeout=0 busy=21 closed=16 win=43.8% netR=-0.608 grossR=3.968 feeR=4.576 avgR=-0.038 maxDD=-4.25 TP/SL=7/9
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=158 timeout=0 busy=95 closed=62 win=51.6% netR=9.070 grossR=30.876 feeR=21.805 avgR=0.146 maxDD=-7.57 TP/SL=32/30

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_short_exvol | dev | XAUTUSDT | 46 | 54.3% | 9.679 | 0.210 | 26.908 | 17.230 | 0.37 | 1.53 | -1.36 | 1.12 | 1.34 | -1.94 | 3 | -7.57 | 25/21 |
| xaut_ma1_short_exvol | val | XAUTUSDT | 16 | 43.8% | -0.608 | -0.038 | 3.968 | 4.576 | 0.29 | 1.63 | -1.33 | 1.22 | 0.95 | -1.76 | 3 | -4.25 | 7/9 |
| xaut_ma1_short_exvol | full | XAUTUSDT | 62 | 51.6% | 9.070 | 0.146 | 30.876 | 21.805 | 0.35 | 1.55 | -1.35 | 1.15 | 1.22 | -1.94 | 3 | -7.57 | 32/30 |
| xaut_ma1_short_exvol | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_short_exvol | new | XAUTUSDT | 62 | 51.6% | 9.070 | 0.146 | 30.876 | 21.805 | 0.35 | 1.55 | -1.35 | 1.15 | 1.22 | -1.94 | 3 | -7.57 | 32/30 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_exvol | dev | XAUTUSDT | 120 | 74 | 46 | 46 | 46 | 0 | 0 | **100.0%** | 0.0% | 38.3% | 1.00 |
| xaut_ma1_short_exvol | val | XAUTUSDT | 38 | 21 | 17 | 17 | 16 | 1 | 0 | **100.0%** | 0.0% | 44.7% | 1.00 |
| xaut_ma1_short_exvol | full | XAUTUSDT | 158 | 95 | 63 | 63 | 62 | 1 | 0 | **100.0%** | 0.0% | 39.9% | 1.00 |
| xaut_ma1_short_exvol | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_short_exvol | new | XAUTUSDT | 158 | 95 | 63 | 63 | 62 | 1 | 0 | **100.0%** | 0.0% | 39.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_exvol | XAUTUSDT | ema_trend | 158 | 95 | 0 | 63 | 100.0% | 62 | 51.6% | 9.070 | 30.876 | 21.805 | 1.15 | 1.22 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'vol_filter': 37, 'risk_gate': 29, 'rr_net_failed': 29}}

## Variant `xaut_ma1_short_exsqueeze`

macro age1 short + exclude squeeze state

- strategy: `ema_trend`; strategy_hash: `c73ab9220cca`

- XAUTUSDT [full] decisions=12161 enter=163 timeout=0 busy=94 closed=68 win=51.5% netR=6.999 grossR=33.909 feeR=26.910 avgR=0.103 maxDD=-11.95 TP/SL=35/33
- XAUTUSDT [dev] decisions=9092 enter=124 timeout=0 busy=73 closed=51 win=52.9% netR=5.625 grossR=27.317 feeR=21.692 avgR=0.110 maxDD=-11.95 TP/SL=27/24
- XAUTUSDT [val] decisions=3069 enter=39 timeout=0 busy=21 closed=17 win=47.1% netR=1.374 grossR=6.592 feeR=5.218 avgR=0.081 maxDD=-4.89 TP/SL=8/9
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=163 timeout=0 busy=94 closed=68 win=51.5% netR=6.999 grossR=33.909 feeR=26.910 avgR=0.103 maxDD=-11.95 TP/SL=35/33

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_short_exsqueeze | dev | XAUTUSDT | 51 | 52.9% | 5.625 | 0.110 | 27.317 | 21.692 | 0.43 | 1.52 | -1.47 | 1.03 | 1.16 | -4.48 | 3 | -11.95 | 27/24 |
| xaut_ma1_short_exsqueeze | val | XAUTUSDT | 17 | 47.1% | 1.374 | 0.081 | 6.592 | 5.218 | 0.31 | 1.67 | -1.33 | 1.25 | 1.11 | -1.76 | 4 | -4.89 | 8/9 |
| xaut_ma1_short_exsqueeze | full | XAUTUSDT | 68 | 51.5% | 6.999 | 0.103 | 33.909 | 26.910 | 0.40 | 1.55 | -1.43 | 1.08 | 1.15 | -4.48 | 4 | -11.95 | 35/33 |
| xaut_ma1_short_exsqueeze | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_short_exsqueeze | new | XAUTUSDT | 68 | 51.5% | 6.999 | 0.103 | 33.909 | 26.910 | 0.40 | 1.55 | -1.43 | 1.08 | 1.15 | -4.48 | 4 | -11.95 | 35/33 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_exsqueeze | dev | XAUTUSDT | 124 | 73 | 51 | 51 | 51 | 0 | 0 | **100.0%** | 0.0% | 41.1% | 1.00 |
| xaut_ma1_short_exsqueeze | val | XAUTUSDT | 39 | 21 | 18 | 18 | 17 | 1 | 0 | **100.0%** | 0.0% | 46.2% | 1.00 |
| xaut_ma1_short_exsqueeze | full | XAUTUSDT | 163 | 94 | 69 | 69 | 68 | 1 | 0 | **100.0%** | 0.0% | 42.3% | 1.00 |
| xaut_ma1_short_exsqueeze | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_short_exsqueeze | new | XAUTUSDT | 163 | 94 | 69 | 69 | 68 | 1 | 0 | **100.0%** | 0.0% | 42.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_exsqueeze | XAUTUSDT | ema_trend | 163 | 94 | 0 | 69 | 100.0% | 68 | 51.5% | 6.999 | 33.909 | 26.910 | 1.08 | 1.15 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'risk_gate': 42, 'rr_net_failed': 42, 'squeeze_filter': 19}}

## Variant `xaut_ma1_short_exvol_squeeze`

macro age1 short + exclude extreme vol & squeeze

- strategy: `ema_trend`; strategy_hash: `82048b724217`

- XAUTUSDT [full] decisions=12161 enter=147 timeout=0 busy=86 closed=60 win=53.3% netR=11.854 grossR=32.876 feeR=21.022 avgR=0.198 maxDD=-6.20 TP/SL=32/28
- XAUTUSDT [dev] decisions=9092 enter=112 timeout=0 busy=67 closed=45 win=55.6% netR=11.168 grossR=27.908 feeR=16.741 avgR=0.248 maxDD=-6.20 TP/SL=25/20
- XAUTUSDT [val] decisions=3069 enter=35 timeout=0 busy=19 closed=15 win=46.7% netR=0.687 grossR=4.968 feeR=4.281 avgR=0.046 maxDD=-3.63 TP/SL=7/8
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=147 timeout=0 busy=86 closed=60 win=53.3% netR=11.854 grossR=32.876 feeR=21.022 avgR=0.198 maxDD=-6.20 TP/SL=32/28

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_short_exvol_squeeze | dev | XAUTUSDT | 45 | 55.6% | 11.168 | 0.248 | 27.908 | 16.741 | 0.37 | 1.53 | -1.36 | 1.13 | 1.41 | -1.94 | 2 | -6.20 | 25/20 |
| xaut_ma1_short_exvol_squeeze | val | XAUTUSDT | 15 | 46.7% | 0.687 | 0.046 | 4.968 | 4.281 | 0.29 | 1.63 | -1.34 | 1.22 | 1.06 | -1.76 | 3 | -3.63 | 7/8 |
| xaut_ma1_short_exvol_squeeze | full | XAUTUSDT | 60 | 53.3% | 11.854 | 0.198 | 32.876 | 21.022 | 0.35 | 1.55 | -1.35 | 1.15 | 1.31 | -1.94 | 3 | -6.20 | 32/28 |
| xaut_ma1_short_exvol_squeeze | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_short_exvol_squeeze | new | XAUTUSDT | 60 | 53.3% | 11.854 | 0.198 | 32.876 | 21.022 | 0.35 | 1.55 | -1.35 | 1.15 | 1.31 | -1.94 | 3 | -6.20 | 32/28 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_exvol_squeeze | dev | XAUTUSDT | 112 | 67 | 45 | 45 | 45 | 0 | 0 | **100.0%** | 0.0% | 40.2% | 1.00 |
| xaut_ma1_short_exvol_squeeze | val | XAUTUSDT | 35 | 19 | 16 | 16 | 15 | 1 | 0 | **100.0%** | 0.0% | 45.7% | 1.00 |
| xaut_ma1_short_exvol_squeeze | full | XAUTUSDT | 147 | 86 | 61 | 61 | 60 | 1 | 0 | **100.0%** | 0.0% | 41.5% | 1.00 |
| xaut_ma1_short_exvol_squeeze | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_short_exvol_squeeze | new | XAUTUSDT | 147 | 86 | 61 | 61 | 60 | 1 | 0 | **100.0%** | 0.0% | 41.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_exvol_squeeze | XAUTUSDT | ema_trend | 147 | 86 | 0 | 61 | 100.0% | 60 | 53.3% | 11.854 | 32.876 | 21.022 | 1.15 | 1.31 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'vol_filter': 37, 'risk_gate': 27, 'rr_net_failed': 27, 'squeeze_filter': 13}}

## Variant `xaut_ma1_short_allfilters`

macro age1 short + exclude extreme vol & squeeze + max_adx30

- strategy: `ema_trend`; strategy_hash: `f06004159e8e`

- XAUTUSDT [full] decisions=12161 enter=141 timeout=0 busy=81 closed=59 win=52.5% netR=11.195 grossR=31.955 feeR=20.759 avgR=0.190 maxDD=-8.15 TP/SL=31/28
- XAUTUSDT [dev] decisions=9092 enter=108 timeout=0 busy=63 closed=45 win=53.3% netR=9.216 grossR=25.987 feeR=16.771 avgR=0.205 maxDD=-8.15 TP/SL=24/21
- XAUTUSDT [val] decisions=3069 enter=33 timeout=0 busy=18 closed=14 win=50.0% netR=1.980 grossR=5.968 feeR=3.988 avgR=0.141 maxDD=-3.63 TP/SL=7/7
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=141 timeout=0 busy=81 closed=59 win=52.5% netR=11.195 grossR=31.955 feeR=20.759 avgR=0.190 maxDD=-8.15 TP/SL=31/28

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_short_allfilters | dev | XAUTUSDT | 45 | 53.3% | 9.216 | 0.205 | 25.987 | 16.771 | 0.37 | 1.57 | -1.36 | 1.16 | 1.32 | -1.94 | 3 | -8.15 | 24/21 |
| xaut_ma1_short_allfilters | val | XAUTUSDT | 14 | 50.0% | 1.980 | 0.141 | 5.968 | 3.988 | 0.28 | 1.63 | -1.34 | 1.21 | 1.21 | -1.76 | 3 | -3.63 | 7/7 |
| xaut_ma1_short_allfilters | full | XAUTUSDT | 59 | 52.5% | 11.195 | 0.190 | 31.955 | 20.759 | 0.35 | 1.58 | -1.35 | 1.17 | 1.30 | -1.94 | 3 | -8.15 | 31/28 |
| xaut_ma1_short_allfilters | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_short_allfilters | new | XAUTUSDT | 59 | 52.5% | 11.195 | 0.190 | 31.955 | 20.759 | 0.35 | 1.58 | -1.35 | 1.17 | 1.30 | -1.94 | 3 | -8.15 | 31/28 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_allfilters | dev | XAUTUSDT | 108 | 63 | 45 | 45 | 45 | 0 | 0 | **100.0%** | 0.0% | 41.7% | 1.00 |
| xaut_ma1_short_allfilters | val | XAUTUSDT | 33 | 18 | 15 | 15 | 14 | 1 | 0 | **100.0%** | 0.0% | 45.5% | 1.00 |
| xaut_ma1_short_allfilters | full | XAUTUSDT | 141 | 81 | 60 | 60 | 59 | 1 | 0 | **100.0%** | 0.0% | 42.6% | 1.00 |
| xaut_ma1_short_allfilters | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_short_allfilters | new | XAUTUSDT | 141 | 81 | 60 | 60 | 59 | 1 | 0 | **100.0%** | 0.0% | 42.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_allfilters | XAUTUSDT | ema_trend | 141 | 81 | 0 | 60 | 100.0% | 59 | 52.5% | 11.195 | 31.955 | 20.759 | 1.17 | 1.30 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'vol_filter': 37, 'risk_gate': 27, 'rr_net_failed': 27, 'squeeze_filter': 13, 'micro_adx_high': 6}}

## Variant `xaut_ma1_short_exvol_adx`

macro age1 short + exclude extreme vol + max_adx30

- strategy: `ema_trend`; strategy_hash: `9245328509e5`

- XAUTUSDT [full] decisions=12161 enter=152 timeout=0 busy=90 closed=61 win=50.8% netR=8.412 grossR=29.955 feeR=21.543 avgR=0.138 maxDD=-9.52 TP/SL=31/30
- XAUTUSDT [dev] decisions=9092 enter=116 timeout=0 busy=70 closed=46 win=52.2% netR=7.727 grossR=24.987 feeR=17.260 avgR=0.168 maxDD=-9.52 TP/SL=24/22
- XAUTUSDT [val] decisions=3069 enter=36 timeout=0 busy=20 closed=15 win=46.7% netR=0.685 grossR=4.968 feeR=4.283 avgR=0.046 maxDD=-3.61 TP/SL=7/8
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=152 timeout=0 busy=90 closed=61 win=50.8% netR=8.412 grossR=29.955 feeR=21.543 avgR=0.138 maxDD=-9.52 TP/SL=31/30

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_short_exvol_adx | dev | XAUTUSDT | 46 | 52.2% | 7.727 | 0.168 | 24.987 | 17.260 | 0.38 | 1.57 | -1.36 | 1.15 | 1.26 | -1.94 | 4 | -9.52 | 24/22 |
| xaut_ma1_short_exvol_adx | val | XAUTUSDT | 15 | 46.7% | 0.685 | 0.046 | 4.968 | 4.283 | 0.29 | 1.63 | -1.34 | 1.22 | 1.06 | -1.76 | 3 | -3.61 | 7/8 |
| xaut_ma1_short_exvol_adx | full | XAUTUSDT | 61 | 50.8% | 8.412 | 0.138 | 29.955 | 21.543 | 0.35 | 1.58 | -1.36 | 1.17 | 1.21 | -1.94 | 4 | -9.52 | 31/30 |
| xaut_ma1_short_exvol_adx | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_short_exvol_adx | new | XAUTUSDT | 61 | 50.8% | 8.412 | 0.138 | 29.955 | 21.543 | 0.35 | 1.58 | -1.36 | 1.17 | 1.21 | -1.94 | 4 | -9.52 | 31/30 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_exvol_adx | dev | XAUTUSDT | 116 | 70 | 46 | 46 | 46 | 0 | 0 | **100.0%** | 0.0% | 39.7% | 1.00 |
| xaut_ma1_short_exvol_adx | val | XAUTUSDT | 36 | 20 | 16 | 16 | 15 | 1 | 0 | **100.0%** | 0.0% | 44.4% | 1.00 |
| xaut_ma1_short_exvol_adx | full | XAUTUSDT | 152 | 90 | 62 | 62 | 61 | 1 | 0 | **100.0%** | 0.0% | 40.8% | 1.00 |
| xaut_ma1_short_exvol_adx | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_short_exvol_adx | new | XAUTUSDT | 152 | 90 | 62 | 62 | 61 | 1 | 0 | **100.0%** | 0.0% | 40.8% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_short_exvol_adx | XAUTUSDT | ema_trend | 152 | 90 | 0 | 62 | 100.0% | 61 | 50.8% | 8.412 | 29.955 | 21.543 | 1.17 | 1.21 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'vol_filter': 37, 'risk_gate': 29, 'rr_net_failed': 29, 'micro_adx_high': 6}}

