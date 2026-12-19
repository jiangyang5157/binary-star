# Step4 research run（0 LLM）

> variants=`research/step4/configs/xaut_round1_side.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=8.3s.

## Variant `xaut_ema_adx22_atr2p0_short`

XAUT: EMA 8/21/55, macro+EMA55, ADX>=22, ATR2.0, short-only

- strategy: `ema_trend`; strategy_hash: `92ad9ad570b1`

- XAUTUSDT [full] decisions=12161 enter=42 timeout=0 busy=17 closed=25 win=48.0% netR=-1.055 grossR=9.866 feeR=10.921 avgR=-0.042 maxDD=-7.29 TP/SL=12/13
- XAUTUSDT [dev] decisions=9092 enter=32 timeout=0 busy=13 closed=19 win=47.4% netR=-1.328 grossR=7.225 feeR=8.552 avgR=-0.070 maxDD=-7.29 TP/SL=9/10
- XAUTUSDT [val] decisions=3069 enter=10 timeout=0 busy=4 closed=6 win=50.0% netR=0.273 grossR=2.642 feeR=2.369 avgR=0.045 maxDD=-2.61 TP/SL=3/3
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=42 timeout=0 busy=17 closed=25 win=48.0% netR=-1.055 grossR=9.866 feeR=10.921 avgR=-0.042 maxDD=-7.29 TP/SL=12/13

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ema_adx22_atr2p0_short | dev | XAUTUSDT | 19 | 47.4% | -1.328 | -0.070 | 7.225 | 8.552 | 0.45 | 1.49 | -1.47 | 1.01 | 0.91 | -1.56 | 4 | -7.29 | 9/10 |
| xaut_ema_adx22_atr2p0_short | val | XAUTUSDT | 6 | 50.0% | 0.273 | 0.045 | 2.642 | 2.369 | 0.39 | 1.42 | -1.33 | 1.07 | 1.07 | -1.38 | 2 | -2.61 | 3/3 |
| xaut_ema_adx22_atr2p0_short | full | XAUTUSDT | 25 | 48.0% | -1.055 | -0.042 | 9.866 | 10.921 | 0.44 | 1.47 | -1.44 | 1.02 | 0.94 | -1.56 | 4 | -7.29 | 12/13 |
| xaut_ema_adx22_atr2p0_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ema_adx22_atr2p0_short | new | XAUTUSDT | 25 | 48.0% | -1.055 | -0.042 | 9.866 | 10.921 | 0.44 | 1.47 | -1.44 | 1.02 | 0.94 | -1.56 | 4 | -7.29 | 12/13 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_adx22_atr2p0_short | dev | XAUTUSDT | 32 | 13 | 19 | 19 | 19 | 0 | 0 | **100.0%** | 0.0% | 59.4% | 1.00 |
| xaut_ema_adx22_atr2p0_short | val | XAUTUSDT | 10 | 4 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 60.0% | 1.00 |
| xaut_ema_adx22_atr2p0_short | full | XAUTUSDT | 42 | 17 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 59.5% | 1.00 |
| xaut_ema_adx22_atr2p0_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ema_adx22_atr2p0_short | new | XAUTUSDT | 42 | 17 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 59.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_adx22_atr2p0_short | XAUTUSDT | ema_trend | 42 | 17 | 0 | 25 | 100.0% | 25 | 48.0% | -1.055 | 9.866 | 10.921 | 1.02 | 0.94 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'side_filter': 1100, 'macro_filter': 804, 'micro_adx_low': 223, 'risk_gate': 46, 'rr_net_failed': 46, 'trend_ema_filter': 10}}

## Variant `xaut_ema_adx22_atr2p5_short`

XAUT: ADX22, ATR2.5, short-only

- strategy: `ema_trend`; strategy_hash: `7db43bb77e7a`

- XAUTUSDT [full] decisions=12161 enter=48 timeout=0 busy=21 closed=27 win=44.4% netR=-1.968 grossR=8.001 feeR=9.969 avgR=-0.073 maxDD=-9.25 TP/SL=12/15
- XAUTUSDT [dev] decisions=9092 enter=37 timeout=0 busy=17 closed=20 win=45.0% netR=-1.163 grossR=6.292 feeR=7.454 avgR=-0.058 maxDD=-6.35 TP/SL=9/11
- XAUTUSDT [val] decisions=3069 enter=11 timeout=0 busy=4 closed=7 win=42.9% netR=-0.805 grossR=1.710 feeR=2.515 avgR=-0.115 maxDD=-2.91 TP/SL=3/4
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=48 timeout=0 busy=21 closed=27 win=44.4% netR=-1.968 grossR=8.001 feeR=9.969 avgR=-0.073 maxDD=-9.25 TP/SL=12/15

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ema_adx22_atr2p5_short | dev | XAUTUSDT | 20 | 45.0% | -1.163 | -0.058 | 6.292 | 7.454 | 0.37 | 1.57 | -1.39 | 1.13 | 0.92 | -1.54 | 3 | -6.35 | 9/11 |
| xaut_ema_adx22_atr2p5_short | val | XAUTUSDT | 7 | 42.9% | -0.805 | -0.115 | 1.710 | 2.515 | 0.36 | 1.53 | -1.35 | 1.13 | 0.85 | -1.60 | 2 | -2.91 | 3/4 |
| xaut_ema_adx22_atr2p5_short | full | XAUTUSDT | 27 | 44.4% | -1.968 | -0.073 | 8.001 | 9.969 | 0.37 | 1.56 | -1.38 | 1.13 | 0.90 | -1.60 | 5 | -9.25 | 12/15 |
| xaut_ema_adx22_atr2p5_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ema_adx22_atr2p5_short | new | XAUTUSDT | 27 | 44.4% | -1.968 | -0.073 | 8.001 | 9.969 | 0.37 | 1.56 | -1.38 | 1.13 | 0.90 | -1.60 | 5 | -9.25 | 12/15 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_adx22_atr2p5_short | dev | XAUTUSDT | 37 | 17 | 20 | 20 | 20 | 0 | 0 | **100.0%** | 0.0% | 54.1% | 1.00 |
| xaut_ema_adx22_atr2p5_short | val | XAUTUSDT | 11 | 4 | 7 | 7 | 7 | 0 | 0 | **100.0%** | 0.0% | 63.6% | 1.00 |
| xaut_ema_adx22_atr2p5_short | full | XAUTUSDT | 48 | 21 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 56.2% | 1.00 |
| xaut_ema_adx22_atr2p5_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ema_adx22_atr2p5_short | new | XAUTUSDT | 48 | 21 | 27 | 27 | 27 | 0 | 0 | **100.0%** | 0.0% | 56.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_adx22_atr2p5_short | XAUTUSDT | ema_trend | 48 | 21 | 0 | 27 | 100.0% | 27 | 44.4% | -1.968 | 8.001 | 9.969 | 1.13 | 0.90 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'side_filter': 1100, 'macro_filter': 804, 'micro_adx_low': 223, 'risk_gate': 40, 'rr_net_failed': 40, 'trend_ema_filter': 10}}

## Variant `xaut_ema_adx25_atr2p0_short`

XAUT: ADX25, ATR2.0, short-only

- strategy: `ema_trend`; strategy_hash: `b4055598fd40`

- XAUTUSDT [full] decisions=12161 enter=28 timeout=0 busy=10 closed=18 win=44.4% netR=-2.395 grossR=5.130 feeR=7.525 avgR=-0.133 maxDD=-5.72 TP/SL=8/10
- XAUTUSDT [dev] decisions=9092 enter=19 timeout=0 busy=6 closed=13 win=38.5% netR=-4.048 grossR=1.489 feeR=5.536 avgR=-0.311 maxDD=-5.72 TP/SL=5/8
- XAUTUSDT [val] decisions=3069 enter=9 timeout=0 busy=4 closed=5 win=60.0% netR=1.653 grossR=3.642 feeR=1.989 avgR=0.331 maxDD=-2.61 TP/SL=3/2
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=28 timeout=0 busy=10 closed=18 win=44.4% netR=-2.395 grossR=5.130 feeR=7.525 avgR=-0.133 maxDD=-5.72 TP/SL=8/10

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ema_adx25_atr2p0_short | dev | XAUTUSDT | 13 | 38.5% | -4.048 | -0.311 | 1.489 | 5.536 | 0.43 | 1.48 | -1.43 | 1.04 | 0.65 | -1.55 | 3 | -5.72 | 5/8 |
| xaut_ema_adx25_atr2p0_short | val | XAUTUSDT | 5 | 60.0% | 1.653 | 0.331 | 3.642 | 1.989 | 0.40 | 1.42 | -1.31 | 1.09 | 1.63 | -1.31 | 2 | -2.61 | 3/2 |
| xaut_ema_adx25_atr2p0_short | full | XAUTUSDT | 18 | 44.4% | -2.395 | -0.133 | 5.130 | 7.525 | 0.42 | 1.46 | -1.41 | 1.04 | 0.83 | -1.55 | 3 | -5.72 | 8/10 |
| xaut_ema_adx25_atr2p0_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ema_adx25_atr2p0_short | new | XAUTUSDT | 18 | 44.4% | -2.395 | -0.133 | 5.130 | 7.525 | 0.42 | 1.46 | -1.41 | 1.04 | 0.83 | -1.55 | 3 | -5.72 | 8/10 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_adx25_atr2p0_short | dev | XAUTUSDT | 19 | 6 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 68.4% | 1.00 |
| xaut_ema_adx25_atr2p0_short | val | XAUTUSDT | 9 | 4 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 55.6% | 1.00 |
| xaut_ema_adx25_atr2p0_short | full | XAUTUSDT | 28 | 10 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 64.3% | 1.00 |
| xaut_ema_adx25_atr2p0_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ema_adx25_atr2p0_short | new | XAUTUSDT | 28 | 10 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 64.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_adx25_atr2p0_short | XAUTUSDT | ema_trend | 28 | 10 | 0 | 18 | 100.0% | 18 | 44.4% | -2.395 | 5.130 | 7.525 | 1.04 | 0.83 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'side_filter': 1100, 'macro_filter': 804, 'micro_adx_low': 255, 'risk_gate': 28, 'rr_net_failed': 28, 'trend_ema_filter': 10}}

## Variant `xaut_ema_adx28_atr2p5_short`

XAUT: ADX28, ATR2.5, short-only

- strategy: `ema_trend`; strategy_hash: `8e75b2679e23`

- XAUTUSDT [full] decisions=12161 enter=12 timeout=0 busy=4 closed=8 win=50.0% netR=0.830 grossR=3.653 feeR=2.824 avgR=0.104 maxDD=-4.09 TP/SL=4/4
- XAUTUSDT [dev] decisions=9092 enter=8 timeout=0 busy=3 closed=5 win=40.0% netR=-0.917 grossR=0.862 feeR=1.779 avgR=-0.183 maxDD=-4.09 TP/SL=2/3
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=1 closed=3 win=66.7% netR=1.747 grossR=2.792 feeR=1.045 avgR=0.582 maxDD=-1.23 TP/SL=2/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=12 timeout=0 busy=4 closed=8 win=50.0% netR=0.830 grossR=3.653 feeR=2.824 avgR=0.104 maxDD=-4.09 TP/SL=4/4

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ema_adx28_atr2p5_short | dev | XAUTUSDT | 5 | 40.0% | -0.917 | -0.183 | 0.862 | 1.779 | 0.36 | 1.59 | -1.36 | 1.16 | 0.78 | -1.41 | 3 | -4.09 | 2/3 |
| xaut_ema_adx28_atr2p5_short | val | XAUTUSDT | 3 | 66.7% | 1.747 | 0.582 | 2.792 | 1.045 | 0.35 | 1.49 | -1.23 | 1.21 | 2.42 | -1.23 | 1 | -1.23 | 2/1 |
| xaut_ema_adx28_atr2p5_short | full | XAUTUSDT | 8 | 50.0% | 0.830 | 0.104 | 3.653 | 2.824 | 0.35 | 1.54 | -1.33 | 1.16 | 1.16 | -1.41 | 3 | -4.09 | 4/4 |
| xaut_ema_adx28_atr2p5_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ema_adx28_atr2p5_short | new | XAUTUSDT | 8 | 50.0% | 0.830 | 0.104 | 3.653 | 2.824 | 0.35 | 1.54 | -1.33 | 1.16 | 1.16 | -1.41 | 3 | -4.09 | 4/4 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_adx28_atr2p5_short | dev | XAUTUSDT | 8 | 3 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 62.5% | 1.00 |
| xaut_ema_adx28_atr2p5_short | val | XAUTUSDT | 4 | 1 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 75.0% | 1.00 |
| xaut_ema_adx28_atr2p5_short | full | XAUTUSDT | 12 | 4 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| xaut_ema_adx28_atr2p5_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ema_adx28_atr2p5_short | new | XAUTUSDT | 12 | 4 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_adx28_atr2p5_short | XAUTUSDT | ema_trend | 12 | 4 | 0 | 8 | 100.0% | 8 | 50.0% | 0.830 | 3.653 | 2.824 | 1.16 | 1.16 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'side_filter': 1100, 'macro_filter': 804, 'micro_adx_low': 287, 'risk_gate': 12, 'rr_net_failed': 12, 'trend_ema_filter': 10}}

## Variant `xaut_ema_adx22_atr2p0_long`

XAUT: ADX22, ATR2.0, long-only (control)

- strategy: `ema_trend`; strategy_hash: `61425cb67f5d`

- XAUTUSDT [full] decisions=12161 enter=18 timeout=0 busy=6 closed=12 win=16.7% netR=-12.374 grossR=-6.210 feeR=6.164 avgR=-1.031 maxDD=-12.37 TP/SL=2/10
- XAUTUSDT [dev] decisions=9092 enter=11 timeout=0 busy=3 closed=8 win=25.0% netR=-6.369 grossR=-2.210 feeR=4.159 avgR=-0.796 maxDD=-7.75 TP/SL=2/6
- XAUTUSDT [val] decisions=3069 enter=7 timeout=0 busy=3 closed=4 win=0.0% netR=-6.005 grossR=-4.000 feeR=2.005 avgR=-1.501 maxDD=-6.00 TP/SL=0/4
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=18 timeout=0 busy=6 closed=12 win=16.7% netR=-12.374 grossR=-6.210 feeR=6.164 avgR=-1.031 maxDD=-12.37 TP/SL=2/10

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ema_adx22_atr2p0_long | dev | XAUTUSDT | 8 | 25.0% | -6.369 | -0.796 | -2.210 | 4.159 | 0.52 | 1.41 | -1.53 | 0.92 | 0.31 | -1.60 | 5 | -7.75 | 2/6 |
| xaut_ema_adx22_atr2p0_long | val | XAUTUSDT | 4 | 0.0% | -6.005 | -1.501 | -4.000 | 2.005 | 0.50 | — | -1.50 | — | 0.00 | -1.60 | 4 | -6.00 | 0/4 |
| xaut_ema_adx22_atr2p0_long | full | XAUTUSDT | 12 | 16.7% | -12.374 | -1.031 | -6.210 | 6.164 | 0.51 | 1.41 | -1.52 | 0.93 | 0.19 | -1.60 | 5 | -12.37 | 2/10 |
| xaut_ema_adx22_atr2p0_long | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ema_adx22_atr2p0_long | new | XAUTUSDT | 12 | 16.7% | -12.374 | -1.031 | -6.210 | 6.164 | 0.51 | 1.41 | -1.52 | 0.93 | 0.19 | -1.60 | 5 | -12.37 | 2/10 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_adx22_atr2p0_long | dev | XAUTUSDT | 11 | 3 | 8 | 8 | 8 | 0 | 0 | **100.0%** | 0.0% | 72.7% | 1.00 |
| xaut_ema_adx22_atr2p0_long | val | XAUTUSDT | 7 | 3 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 57.1% | 1.00 |
| xaut_ema_adx22_atr2p0_long | full | XAUTUSDT | 18 | 6 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| xaut_ema_adx22_atr2p0_long | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ema_adx22_atr2p0_long | new | XAUTUSDT | 18 | 6 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_adx22_atr2p0_long | XAUTUSDT | ema_trend | 18 | 6 | 0 | 12 | 100.0% | 12 | 16.7% | -12.374 | -6.210 | 6.164 | 0.93 | 0.19 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'side_filter': 1125, 'macro_filter': 903, 'micro_adx_low': 145, 'risk_gate': 27, 'rr_net_failed': 27, 'trend_ema_filter': 7}}

## Variant `xaut_ema_no_macro_short`

XAUT: no macro filter, ADX0, ATR2.0, short-only

- strategy: `ema_trend`; strategy_hash: `d86b8f0f1bd8`

- XAUTUSDT [full] decisions=12161 enter=344 timeout=0 busy=169 closed=175 win=37.1% netR=-70.214 grossR=12.839 feeR=83.053 avgR=-0.401 maxDD=-73.26 TP/SL=65/110
- XAUTUSDT [dev] decisions=9092 enter=247 timeout=0 busy=119 closed=128 win=35.9% netR=-57.892 grossR=4.873 feeR=62.765 avgR=-0.452 maxDD=-59.48 TP/SL=46/82
- XAUTUSDT [val] decisions=3069 enter=97 timeout=0 busy=50 closed=47 win=40.4% netR=-12.321 grossR=7.966 feeR=20.288 avgR=-0.262 maxDD=-14.97 TP/SL=19/28
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=344 timeout=0 busy=169 closed=175 win=37.1% netR=-70.214 grossR=12.839 feeR=83.053 avgR=-0.401 maxDD=-73.26 TP/SL=65/110

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ema_no_macro_short | dev | XAUTUSDT | 128 | 35.9% | -57.892 | -0.452 | 4.873 | 62.765 | 0.49 | 1.41 | -1.50 | 0.94 | 0.53 | -1.64 | 7 | -59.48 | 46/82 |
| xaut_ema_no_macro_short | val | XAUTUSDT | 47 | 40.4% | -12.321 | -0.262 | 7.966 | 20.288 | 0.43 | 1.48 | -1.44 | 1.02 | 0.70 | -1.64 | 9 | -14.97 | 19/28 |
| xaut_ema_no_macro_short | full | XAUTUSDT | 175 | 37.1% | -70.214 | -0.401 | 12.839 | 83.053 | 0.47 | 1.43 | -1.48 | 0.96 | 0.57 | -1.64 | 9 | -73.26 | 65/110 |
| xaut_ema_no_macro_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ema_no_macro_short | new | XAUTUSDT | 175 | 37.1% | -70.214 | -0.401 | 12.839 | 83.053 | 0.47 | 1.43 | -1.48 | 0.96 | 0.57 | -1.64 | 9 | -73.26 | 65/110 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_no_macro_short | dev | XAUTUSDT | 247 | 119 | 128 | 128 | 128 | 0 | 0 | **100.0%** | 0.0% | 51.8% | 1.00 |
| xaut_ema_no_macro_short | val | XAUTUSDT | 97 | 50 | 47 | 47 | 47 | 0 | 0 | **100.0%** | 0.0% | 48.5% | 1.00 |
| xaut_ema_no_macro_short | full | XAUTUSDT | 344 | 169 | 175 | 175 | 175 | 0 | 0 | **100.0%** | 0.0% | 50.9% | 1.00 |
| xaut_ema_no_macro_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ema_no_macro_short | new | XAUTUSDT | 344 | 169 | 175 | 175 | 175 | 0 | 0 | **100.0%** | 0.0% | 50.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_no_macro_short | XAUTUSDT | ema_trend | 344 | 169 | 0 | 175 | 100.0% | 175 | 37.1% | -70.214 | 12.839 | 83.053 | 0.96 | 0.57 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'side_filter': 1100, 'risk_gate': 513, 'rr_net_failed': 513, 'trend_ema_filter': 268}}

## Variant `xaut_ema_21x55_short`

XAUT: EMA 21/55/200, macro+EMA200, ADX0, ATR2.0, short-only

- strategy: `ema_trend`; strategy_hash: `cf8bb841662e`

- XAUTUSDT [full] decisions=12161 enter=26 timeout=0 busy=10 closed=16 win=37.5% netR=-6.529 grossR=1.352 feeR=7.881 avgR=-0.408 maxDD=-13.75 TP/SL=6/10
- XAUTUSDT [dev] decisions=9092 enter=22 timeout=0 busy=8 closed=14 win=35.7% netR=-6.556 grossR=0.454 feeR=7.010 avgR=-0.468 maxDD=-12.25 TP/SL=5/9
- XAUTUSDT [val] decisions=3069 enter=4 timeout=0 busy=2 closed=2 win=50.0% netR=0.027 grossR=0.898 feeR=0.871 avgR=0.014 maxDD=-1.50 TP/SL=1/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=26 timeout=0 busy=10 closed=16 win=37.5% netR=-6.529 grossR=1.352 feeR=7.881 avgR=-0.408 maxDD=-13.75 TP/SL=6/10

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| xaut_ema_21x55_short | dev | XAUTUSDT | 14 | 35.7% | -6.556 | -0.468 | 0.454 | 7.010 | 0.50 | 1.47 | -1.54 | 0.95 | 0.53 | -1.65 | 8 | -12.25 | 5/9 |
| xaut_ema_21x55_short | val | XAUTUSDT | 2 | 50.0% | 0.027 | 0.014 | 0.898 | 0.871 | 0.44 | 1.52 | -1.50 | 1.02 | 1.02 | -1.50 | 1 | -1.50 | 1/1 |
| xaut_ema_21x55_short | full | XAUTUSDT | 16 | 37.5% | -6.529 | -0.408 | 1.352 | 7.881 | 0.49 | 1.48 | -1.54 | 0.96 | 0.58 | -1.65 | 9 | -13.75 | 6/10 |
| xaut_ema_21x55_short | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| xaut_ema_21x55_short | new | XAUTUSDT | 16 | 37.5% | -6.529 | -0.408 | 1.352 | 7.881 | 0.49 | 1.48 | -1.54 | 0.96 | 0.58 | -1.65 | 9 | -13.75 | 6/10 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_21x55_short | dev | XAUTUSDT | 22 | 8 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 63.6% | 1.00 |
| xaut_ema_21x55_short | val | XAUTUSDT | 4 | 2 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 50.0% | 1.00 |
| xaut_ema_21x55_short | full | XAUTUSDT | 26 | 10 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 61.5% | 1.00 |
| xaut_ema_21x55_short | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| xaut_ema_21x55_short | new | XAUTUSDT | 26 | 10 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 61.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xaut_ema_21x55_short | XAUTUSDT | ema_trend | 26 | 10 | 0 | 16 | 100.0% | 16 | 37.5% | -6.529 | 1.352 | 7.881 | 0.96 | 0.58 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 11295, 'side_filter': 437, 'macro_filter': 351, 'risk_gate': 50, 'rr_net_failed': 50, 'trend_ema_filter': 2}}

