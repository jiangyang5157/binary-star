# Step4 research run（0 LLM）

> variants=`research/step4/configs/xaut_round6_filters2.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=7.8s.

## Variant `xaut_ma1_allfilters`

control: macro age1 short + exclude extreme/squeeze + max_adx30

- strategy: `ema_trend`; strategy_hash: `f06004159e8e`

- XAUTUSDT [full] decisions=12161 enter=141 timeout=0 busy=81 closed=59 win=52.5% netR=11.195 grossR=31.955 feeR=20.759 avgR=0.190 maxDD=-8.15 TP/SL=31/28
- XAUTUSDT [dev] decisions=9092 enter=108 timeout=0 busy=63 closed=45 win=53.3% netR=9.216 grossR=25.987 feeR=16.771 avgR=0.205 maxDD=-8.15 TP/SL=24/21
- XAUTUSDT [val] decisions=3069 enter=33 timeout=0 busy=18 closed=14 win=50.0% netR=1.980 grossR=5.968 feeR=3.988 avgR=0.141 maxDD=-3.63 TP/SL=7/7
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=141 timeout=0 busy=81 closed=59 win=52.5% netR=11.195 grossR=31.955 feeR=20.759 avgR=0.190 maxDD=-8.15 TP/SL=31/28

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_allfilters | dev | XAUTUSDT | 45 | 53.3% | 9.216 | 0.205 | 25.987 | 16.771 | 0.37 | 1.57 | -1.36 | 1.16 | 1.32 | -1.94 | 3 | -8.15 | 24/21 |
| xaut_ma1_allfilters | val | XAUTUSDT | 14 | 50.0% | 1.980 | 0.141 | 5.968 | 3.988 | 0.28 | 1.63 | -1.34 | 1.21 | 1.21 | -1.76 | 3 | -3.63 | 7/7 |
| xaut_ma1_allfilters | full | XAUTUSDT | 59 | 52.5% | 11.195 | 0.190 | 31.955 | 20.759 | 0.35 | 1.58 | -1.35 | 1.17 | 1.30 | -1.94 | 3 | -8.15 | 31/28 |
| xaut_ma1_allfilters | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_allfilters | new | XAUTUSDT | 59 | 52.5% | 11.195 | 0.190 | 31.955 | 20.759 | 0.35 | 1.58 | -1.35 | 1.17 | 1.30 | -1.94 | 3 | -8.15 | 31/28 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_allfilters | dev | XAUTUSDT | 108 | 63 | 45 | 45 | 45 | 0 | 0 | **100.0%** | 0.0% | 41.7% | 1.00 |
| xaut_ma1_allfilters | val | XAUTUSDT | 33 | 18 | 15 | 15 | 14 | 1 | 0 | **100.0%** | 0.0% | 45.5% | 1.00 |
| xaut_ma1_allfilters | full | XAUTUSDT | 141 | 81 | 60 | 60 | 59 | 1 | 0 | **100.0%** | 0.0% | 42.6% | 1.00 |
| xaut_ma1_allfilters | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_allfilters | new | XAUTUSDT | 141 | 81 | 60 | 60 | 59 | 1 | 0 | **100.0%** | 0.0% | 42.6% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_allfilters | XAUTUSDT | ema_trend | 141 | 81 | 0 | 60 | 100.0% | 59 | 52.5% | 11.195 | 31.955 | 20.759 | 1.17 | 1.30 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'vol_filter': 37, 'risk_gate': 27, 'rr_net_failed': 27, 'squeeze_filter': 13, 'micro_adx_high': 6}}

## Variant `xaut_ma1_exvol_exp_squeeze`

macro age1 short + exclude extreme+expanding vol & squeeze + max_adx30

- strategy: `ema_trend`; strategy_hash: `8f935819d330`

- XAUTUSDT [full] decisions=12161 enter=108 timeout=0 busy=57 closed=50 win=54.0% netR=11.483 grossR=27.920 feeR=16.437 avgR=0.230 maxDD=-8.99 TP/SL=27/23
- XAUTUSDT [dev] decisions=9092 enter=83 timeout=0 busy=45 closed=38 win=52.6% netR=7.057 grossR=19.952 feeR=12.895 avgR=0.186 maxDD=-8.99 TP/SL=20/18
- XAUTUSDT [val] decisions=3069 enter=25 timeout=0 busy=12 closed=12 win=58.3% netR=4.425 grossR=7.968 feeR=3.542 avgR=0.369 maxDD=-3.25 TP/SL=7/5
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=108 timeout=0 busy=57 closed=50 win=54.0% netR=11.483 grossR=27.920 feeR=16.437 avgR=0.230 maxDD=-8.99 TP/SL=27/23

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_exvol_exp_squeeze | dev | XAUTUSDT | 38 | 52.6% | 7.057 | 0.186 | 19.952 | 12.895 | 0.34 | 1.54 | -1.32 | 1.17 | 1.30 | -1.56 | 4 | -8.99 | 20/18 |
| xaut_ma1_exvol_exp_squeeze | val | XAUTUSDT | 12 | 58.3% | 4.425 | 0.369 | 7.968 | 3.542 | 0.30 | 1.63 | -1.39 | 1.17 | 1.64 | -1.76 | 2 | -3.25 | 7/5 |
| xaut_ma1_exvol_exp_squeeze | full | XAUTUSDT | 50 | 54.0% | 11.483 | 0.230 | 27.920 | 16.437 | 0.33 | 1.56 | -1.34 | 1.17 | 1.37 | -1.76 | 4 | -8.99 | 27/23 |
| xaut_ma1_exvol_exp_squeeze | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_exvol_exp_squeeze | new | XAUTUSDT | 50 | 54.0% | 11.483 | 0.230 | 27.920 | 16.437 | 0.33 | 1.56 | -1.34 | 1.17 | 1.37 | -1.76 | 4 | -8.99 | 27/23 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_exvol_exp_squeeze | dev | XAUTUSDT | 83 | 45 | 38 | 38 | 38 | 0 | 0 | **100.0%** | 0.0% | 45.8% | 1.00 |
| xaut_ma1_exvol_exp_squeeze | val | XAUTUSDT | 25 | 12 | 13 | 13 | 12 | 1 | 0 | **100.0%** | 0.0% | 52.0% | 1.00 |
| xaut_ma1_exvol_exp_squeeze | full | XAUTUSDT | 108 | 57 | 51 | 51 | 50 | 1 | 0 | **100.0%** | 0.0% | 47.2% | 1.00 |
| xaut_ma1_exvol_exp_squeeze | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_exvol_exp_squeeze | new | XAUTUSDT | 108 | 57 | 51 | 51 | 50 | 1 | 0 | **100.0%** | 0.0% | 47.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_exvol_exp_squeeze | XAUTUSDT | ema_trend | 108 | 57 | 0 | 51 | 100.0% | 50 | 54.0% | 11.483 | 27.920 | 16.437 | 1.17 | 1.37 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'vol_filter': 87, 'trend_ema_filter': 46, 'risk_gate': 14, 'rr_net_failed': 14, 'squeeze_filter': 10, 'micro_adx_high': 5}}

## Variant `xaut_ma1_allfilters_maxadx28`

allfilters but max_adx28

- strategy: `ema_trend`; strategy_hash: `37bf046923ba`

- XAUTUSDT [full] decisions=12161 enter=132 timeout=0 busy=76 closed=55 win=54.5% netR=13.917 grossR=33.438 feeR=19.521 avgR=0.253 maxDD=-6.86 TP/SL=30/25
- XAUTUSDT [dev] decisions=9092 enter=103 timeout=0 busy=61 closed=42 win=54.8% netR=9.801 grossR=25.432 feeR=15.631 avgR=0.233 maxDD=-6.86 TP/SL=23/19
- XAUTUSDT [val] decisions=3069 enter=29 timeout=0 busy=15 closed=13 win=53.8% netR=4.116 grossR=8.006 feeR=3.890 avgR=0.317 maxDD=-3.21 TP/SL=7/6
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=132 timeout=0 busy=76 closed=55 win=54.5% netR=13.917 grossR=33.438 feeR=19.521 avgR=0.253 maxDD=-6.86 TP/SL=30/25

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_allfilters_maxadx28 | dev | XAUTUSDT | 42 | 54.8% | 9.801 | 0.233 | 25.432 | 15.631 | 0.37 | 1.55 | -1.36 | 1.14 | 1.38 | -1.94 | 3 | -6.86 | 23/19 |
| xaut_ma1_allfilters_maxadx28 | val | XAUTUSDT | 13 | 53.8% | 4.116 | 0.317 | 8.006 | 3.890 | 0.30 | 1.76 | -1.37 | 1.29 | 1.50 | -1.76 | 2 | -3.21 | 7/6 |
| xaut_ma1_allfilters_maxadx28 | full | XAUTUSDT | 55 | 54.5% | 13.917 | 0.253 | 33.438 | 19.521 | 0.35 | 1.60 | -1.36 | 1.17 | 1.41 | -1.94 | 3 | -6.86 | 30/25 |
| xaut_ma1_allfilters_maxadx28 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_allfilters_maxadx28 | new | XAUTUSDT | 55 | 54.5% | 13.917 | 0.253 | 33.438 | 19.521 | 0.35 | 1.60 | -1.36 | 1.17 | 1.41 | -1.94 | 3 | -6.86 | 30/25 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_allfilters_maxadx28 | dev | XAUTUSDT | 103 | 61 | 42 | 42 | 42 | 0 | 0 | **100.0%** | 0.0% | 40.8% | 1.00 |
| xaut_ma1_allfilters_maxadx28 | val | XAUTUSDT | 29 | 15 | 14 | 14 | 13 | 1 | 0 | **100.0%** | 0.0% | 48.3% | 1.00 |
| xaut_ma1_allfilters_maxadx28 | full | XAUTUSDT | 132 | 76 | 56 | 56 | 55 | 1 | 0 | **100.0%** | 0.0% | 42.4% | 1.00 |
| xaut_ma1_allfilters_maxadx28 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_allfilters_maxadx28 | new | XAUTUSDT | 132 | 76 | 56 | 56 | 55 | 1 | 0 | **100.0%** | 0.0% | 42.4% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_allfilters_maxadx28 | XAUTUSDT | ema_trend | 132 | 76 | 0 | 56 | 100.0% | 55 | 54.5% | 13.917 | 33.438 | 19.521 | 1.17 | 1.41 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'vol_filter': 37, 'risk_gate': 25, 'rr_net_failed': 25, 'micro_adx_high': 17, 'squeeze_filter': 13}}

## Variant `xaut_ma1_allfilters_maxadx32`

allfilters but max_adx32

- strategy: `ema_trend`; strategy_hash: `7d34efa7d957`

- XAUTUSDT [full] decisions=12161 enter=143 timeout=0 busy=82 closed=60 win=53.3% netR=12.530 grossR=33.564 feeR=21.034 avgR=0.209 maxDD=-6.82 TP/SL=32/28
- XAUTUSDT [dev] decisions=9092 enter=110 timeout=0 busy=64 closed=46 win=54.3% netR=10.550 grossR=27.596 feeR=17.046 avgR=0.229 maxDD=-6.82 TP/SL=25/21
- XAUTUSDT [val] decisions=3069 enter=33 timeout=0 busy=18 closed=14 win=50.0% netR=1.980 grossR=5.968 feeR=3.988 avgR=0.141 maxDD=-3.63 TP/SL=7/7
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=143 timeout=0 busy=82 closed=60 win=53.3% netR=12.530 grossR=33.564 feeR=21.034 avgR=0.209 maxDD=-6.82 TP/SL=32/28

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_allfilters_maxadx32 | dev | XAUTUSDT | 46 | 54.3% | 10.550 | 0.229 | 27.596 | 17.046 | 0.37 | 1.56 | -1.36 | 1.15 | 1.37 | -1.94 | 3 | -6.82 | 25/21 |
| xaut_ma1_allfilters_maxadx32 | val | XAUTUSDT | 14 | 50.0% | 1.980 | 0.141 | 5.968 | 3.988 | 0.28 | 1.63 | -1.34 | 1.21 | 1.21 | -1.76 | 3 | -3.63 | 7/7 |
| xaut_ma1_allfilters_maxadx32 | full | XAUTUSDT | 60 | 53.3% | 12.530 | 0.209 | 33.564 | 21.034 | 0.35 | 1.58 | -1.35 | 1.16 | 1.33 | -1.94 | 3 | -6.82 | 32/28 |
| xaut_ma1_allfilters_maxadx32 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_allfilters_maxadx32 | new | XAUTUSDT | 60 | 53.3% | 12.530 | 0.209 | 33.564 | 21.034 | 0.35 | 1.58 | -1.35 | 1.16 | 1.33 | -1.94 | 3 | -6.82 | 32/28 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_allfilters_maxadx32 | dev | XAUTUSDT | 110 | 64 | 46 | 46 | 46 | 0 | 0 | **100.0%** | 0.0% | 41.8% | 1.00 |
| xaut_ma1_allfilters_maxadx32 | val | XAUTUSDT | 33 | 18 | 15 | 15 | 14 | 1 | 0 | **100.0%** | 0.0% | 45.5% | 1.00 |
| xaut_ma1_allfilters_maxadx32 | full | XAUTUSDT | 143 | 82 | 61 | 61 | 60 | 1 | 0 | **100.0%** | 0.0% | 42.7% | 1.00 |
| xaut_ma1_allfilters_maxadx32 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_allfilters_maxadx32 | new | XAUTUSDT | 143 | 82 | 61 | 61 | 60 | 1 | 0 | **100.0%** | 0.0% | 42.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_allfilters_maxadx32 | XAUTUSDT | ema_trend | 143 | 82 | 0 | 61 | 100.0% | 60 | 53.3% | 12.530 | 33.564 | 21.034 | 1.16 | 1.33 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'vol_filter': 37, 'risk_gate': 27, 'rr_net_failed': 27, 'squeeze_filter': 13, 'micro_adx_high': 4}}

## Variant `xaut_ma1_exvol_squeeze_only`

exclude extreme & squeeze, no ADX cap

- strategy: `ema_trend`; strategy_hash: `82048b724217`

- XAUTUSDT [full] decisions=12161 enter=147 timeout=0 busy=86 closed=60 win=53.3% netR=11.854 grossR=32.876 feeR=21.022 avgR=0.198 maxDD=-6.20 TP/SL=32/28
- XAUTUSDT [dev] decisions=9092 enter=112 timeout=0 busy=67 closed=45 win=55.6% netR=11.168 grossR=27.908 feeR=16.741 avgR=0.248 maxDD=-6.20 TP/SL=25/20
- XAUTUSDT [val] decisions=3069 enter=35 timeout=0 busy=19 closed=15 win=46.7% netR=0.687 grossR=4.968 feeR=4.281 avgR=0.046 maxDD=-3.63 TP/SL=7/8
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=147 timeout=0 busy=86 closed=60 win=53.3% netR=11.854 grossR=32.876 feeR=21.022 avgR=0.198 maxDD=-6.20 TP/SL=32/28

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_exvol_squeeze_only | dev | XAUTUSDT | 45 | 55.6% | 11.168 | 0.248 | 27.908 | 16.741 | 0.37 | 1.53 | -1.36 | 1.13 | 1.41 | -1.94 | 2 | -6.20 | 25/20 |
| xaut_ma1_exvol_squeeze_only | val | XAUTUSDT | 15 | 46.7% | 0.687 | 0.046 | 4.968 | 4.281 | 0.29 | 1.63 | -1.34 | 1.22 | 1.06 | -1.76 | 3 | -3.63 | 7/8 |
| xaut_ma1_exvol_squeeze_only | full | XAUTUSDT | 60 | 53.3% | 11.854 | 0.198 | 32.876 | 21.022 | 0.35 | 1.55 | -1.35 | 1.15 | 1.31 | -1.94 | 3 | -6.20 | 32/28 |
| xaut_ma1_exvol_squeeze_only | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_exvol_squeeze_only | new | XAUTUSDT | 60 | 53.3% | 11.854 | 0.198 | 32.876 | 21.022 | 0.35 | 1.55 | -1.35 | 1.15 | 1.31 | -1.94 | 3 | -6.20 | 32/28 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_exvol_squeeze_only | dev | XAUTUSDT | 112 | 67 | 45 | 45 | 45 | 0 | 0 | **100.0%** | 0.0% | 40.2% | 1.00 |
| xaut_ma1_exvol_squeeze_only | val | XAUTUSDT | 35 | 19 | 16 | 16 | 15 | 1 | 0 | **100.0%** | 0.0% | 45.7% | 1.00 |
| xaut_ma1_exvol_squeeze_only | full | XAUTUSDT | 147 | 86 | 61 | 61 | 60 | 1 | 0 | **100.0%** | 0.0% | 41.5% | 1.00 |
| xaut_ma1_exvol_squeeze_only | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_exvol_squeeze_only | new | XAUTUSDT | 147 | 86 | 61 | 61 | 60 | 1 | 0 | **100.0%** | 0.0% | 41.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_exvol_squeeze_only | XAUTUSDT | ema_trend | 147 | 86 | 0 | 61 | 100.0% | 60 | 53.3% | 11.854 | 32.876 | 21.022 | 1.15 | 1.31 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11623, 'side_filter': 268, 'trend_ema_filter': 46, 'vol_filter': 37, 'risk_gate': 27, 'rr_net_failed': 27, 'squeeze_filter': 13}}

## Variant `xaut_ma1_allfilters_age2`

allfilters but cross_age2

- strategy: `ema_trend`; strategy_hash: `23148bca2a7b`

- XAUTUSDT [full] decisions=12161 enter=275 timeout=0 busy=205 closed=69 win=49.3% netR=9.303 grossR=33.128 feeR=23.825 avgR=0.135 maxDD=-10.57 TP/SL=34/35
- XAUTUSDT [dev] decisions=9092 enter=210 timeout=0 busy=156 closed=54 win=50.0% netR=3.809 grossR=23.146 feeR=19.337 avgR=0.071 maxDD=-10.57 TP/SL=27/27
- XAUTUSDT [val] decisions=3069 enter=65 timeout=0 busy=49 closed=15 win=46.7% netR=5.494 grossR=9.982 feeR=4.488 avgR=0.366 maxDD=-4.73 TP/SL=7/8
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=275 timeout=0 busy=205 closed=69 win=49.3% netR=9.303 grossR=33.128 feeR=23.825 avgR=0.135 maxDD=-10.57 TP/SL=34/35

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ma1_allfilters_age2 | dev | XAUTUSDT | 54 | 50.0% | 3.809 | 0.071 | 23.146 | 19.337 | 0.36 | 1.48 | -1.34 | 1.11 | 1.11 | -1.94 | 4 | -10.57 | 27/27 |
| xaut_ma1_allfilters_age2 | val | XAUTUSDT | 15 | 46.7% | 5.494 | 0.366 | 9.982 | 4.488 | 0.30 | 2.29 | -1.31 | 1.74 | 1.52 | -1.76 | 4 | -4.73 | 7/8 |
| xaut_ma1_allfilters_age2 | full | XAUTUSDT | 69 | 49.3% | 9.303 | 0.135 | 33.128 | 23.825 | 0.35 | 1.65 | -1.33 | 1.23 | 1.20 | -1.94 | 4 | -10.57 | 34/35 |
| xaut_ma1_allfilters_age2 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ma1_allfilters_age2 | new | XAUTUSDT | 69 | 49.3% | 9.303 | 0.135 | 33.128 | 23.825 | 0.35 | 1.65 | -1.33 | 1.23 | 1.20 | -1.94 | 4 | -10.57 | 34/35 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_allfilters_age2 | dev | XAUTUSDT | 210 | 156 | 54 | 54 | 54 | 0 | 0 | **100.0%** | 0.0% | 25.7% | 1.00 |
| xaut_ma1_allfilters_age2 | val | XAUTUSDT | 65 | 49 | 16 | 16 | 15 | 1 | 0 | **100.0%** | 0.0% | 24.6% | 1.00 |
| xaut_ma1_allfilters_age2 | full | XAUTUSDT | 275 | 205 | 70 | 70 | 69 | 1 | 0 | **100.0%** | 0.0% | 25.5% | 1.00 |
| xaut_ma1_allfilters_age2 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ma1_allfilters_age2 | new | XAUTUSDT | 275 | 205 | 70 | 70 | 69 | 1 | 0 | **100.0%** | 0.0% | 25.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ma1_allfilters_age2 | XAUTUSDT | ema_trend | 275 | 205 | 0 | 70 | 100.0% | 69 | 49.3% | 9.303 | 33.128 | 23.825 | 1.23 | 1.20 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11123, 'side_filter': 518, 'trend_ema_filter': 94, 'vol_filter': 64, 'risk_gate': 52, 'rr_net_failed': 52, 'squeeze_filter': 22, 'micro_adx_high': 13}}

