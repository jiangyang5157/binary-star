# Step4 research run（0 LLM）

> variants=`research/step4/configs/squeeze_round2.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=16.3s.

## Variant `sq_bp10_macro`

H6 — bp<=10 + macro alignment filter

- strategy: `squeeze_breakout`; strategy_hash: `375bb10aed45`

- BTCUSDT [full] decisions=8717 enter=26 timeout=0 busy=1 closed=25 win=28.0% netR=-16.710 grossR=-4.442 feeR=12.268 avgR=-0.668 maxDD=-19.69 TP/SL=7/18
- BTCUSDT [dev] decisions=5664 enter=14 timeout=0 busy=0 closed=14 win=28.6% netR=-9.758 grossR=-2.263 feeR=7.496 avgR=-0.697 maxDD=-11.14 TP/SL=4/10
- BTCUSDT [val] decisions=3053 enter=12 timeout=0 busy=1 closed=11 win=27.3% netR=-6.952 grossR=-2.179 feeR=4.772 avgR=-0.632 maxDD=-8.55 TP/SL=3/8
- XAUTUSDT [full] decisions=8717 enter=5 timeout=0 busy=0 closed=5 win=20.0% netR=-5.060 grossR=-2.161 feeR=2.899 avgR=-1.012 maxDD=-6.39 TP/SL=1/4
- XAUTUSDT [dev] decisions=5664 enter=3 timeout=0 busy=0 closed=3 win=0.0% netR=-4.793 grossR=-3.000 feeR=1.793 avgR=-1.598 maxDD=-4.79 TP/SL=0/3
- XAUTUSDT [val] decisions=3053 enter=2 timeout=0 busy=0 closed=2 win=50.0% netR=-0.267 grossR=0.839 feeR=1.106 avgR=-0.133 maxDD=-1.59 TP/SL=1/1

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_bp10_macro | dev | BTCUSDT | 14 | 28.6% | -9.758 | -0.697 | -2.263 | 7.496 | 0.54 | 1.46 | -1.56 | 0.93 | 0.37 | -1.71 | 6 | -11.14 | 4/10 |
| sq_bp10_macro | val | BTCUSDT | 11 | 27.3% | -6.952 | -0.632 | -2.179 | 4.772 | 0.43 | 1.59 | -1.46 | 1.08 | 0.41 | -1.70 | 5 | -8.55 | 3/8 |
| sq_bp10_macro | full | BTCUSDT | 25 | 28.0% | -16.710 | -0.668 | -4.442 | 12.268 | 0.49 | 1.51 | -1.52 | 1.00 | 0.39 | -1.71 | 7 | -19.69 | 7/18 |
| sq_bp10_macro | dev | XAUTUSDT | 3 | 0.0% | -4.793 | -1.598 | -3.000 | 1.793 | 0.60 | — | -1.60 | — | 0.00 | -1.65 | 3 | -4.79 | 0/3 |
| sq_bp10_macro | val | XAUTUSDT | 2 | 50.0% | -0.267 | -0.133 | 0.839 | 1.106 | 0.55 | 1.33 | -1.59 | 0.83 | 0.83 | -1.59 | 1 | -1.59 | 1/1 |
| sq_bp10_macro | full | XAUTUSDT | 5 | 20.0% | -5.060 | -1.012 | -2.161 | 2.899 | 0.58 | 1.33 | -1.60 | 0.83 | 0.21 | -1.65 | 4 | -6.39 | 1/4 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp10_macro | dev | BTCUSDT | 14 | 0 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_bp10_macro | val | BTCUSDT | 12 | 1 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 91.7% | 1.00 |
| sq_bp10_macro | full | BTCUSDT | 26 | 1 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 96.2% | 1.00 |
| sq_bp10_macro | dev | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_bp10_macro | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_bp10_macro | full | XAUTUSDT | 5 | 0 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp10_macro | BTCUSDT | squeeze_breakout | 26 | 1 | 0 | 25 | 100.0% | 25 | 28.0% | -16.710 | -4.442 | 12.268 | 1.00 | 0.39 |
| sq_bp10_macro | XAUTUSDT | squeeze_breakout | 5 | 0 | 0 | 5 | 100.0% | 5 | 20.0% | -5.060 | -2.161 | 2.899 | 0.83 | 0.21 |

hold reasons（full, top): {'BTCUSDT': {'no_breakout': 7886, 'not_squeeze': 706, 'macro_filter': 87, 'risk_gate': 12, 'rr_net_failed': 12}, 'XAUTUSDT': {'no_breakout': 7689, 'not_squeeze': 871, 'macro_filter': 109, 'risk_gate': 43, 'rr_net_failed': 43}}

## Variant `sq_bp10_atr2p0`

H7 — bp<=10 + ATR stop 2.0

- strategy: `squeeze_breakout`; strategy_hash: `9116a3ee7d12`

- BTCUSDT [full] decisions=8717 enter=93 timeout=0 busy=12 closed=81 win=34.6% netR=-30.844 grossR=1.350 feeR=32.194 avgR=-0.381 maxDD=-42.16 TP/SL=28/53
- BTCUSDT [dev] decisions=5664 enter=55 timeout=0 busy=5 closed=50 win=32.0% netR=-24.327 grossR=-3.082 feeR=21.245 avgR=-0.487 maxDD=-29.18 TP/SL=16/34
- BTCUSDT [val] decisions=3053 enter=38 timeout=0 busy=7 closed=31 win=38.7% netR=-6.517 grossR=4.432 feeR=10.949 avgR=-0.210 maxDD=-13.43 TP/SL=12/19
- XAUTUSDT [full] decisions=8717 enter=41 timeout=0 busy=2 closed=39 win=28.2% netR=-26.708 grossR=-7.244 feeR=19.464 avgR=-0.685 maxDD=-28.15 TP/SL=11/28
- XAUTUSDT [dev] decisions=5664 enter=19 timeout=0 busy=1 closed=18 win=11.1% netR=-21.776 grossR=-12.195 feeR=9.581 avgR=-1.210 maxDD=-23.18 TP/SL=2/16
- XAUTUSDT [val] decisions=3053 enter=22 timeout=0 busy=1 closed=21 win=42.9% netR=-4.933 grossR=4.950 feeR=9.883 avgR=-0.235 maxDD=-4.96 TP/SL=9/12

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_bp10_atr2p0 | dev | BTCUSDT | 50 | 32.0% | -24.327 | -0.487 | -3.082 | 21.245 | 0.42 | 1.48 | -1.41 | 1.05 | 0.49 | -1.59 | 8 | -29.18 | 16/34 |
| sq_bp10_atr2p0 | val | BTCUSDT | 31 | 38.7% | -6.517 | -0.210 | 4.432 | 10.949 | 0.35 | 1.64 | -1.38 | 1.19 | 0.75 | -1.66 | 6 | -13.43 | 12/19 |
| sq_bp10_atr2p0 | full | BTCUSDT | 81 | 34.6% | -30.844 | -0.381 | 1.350 | 32.194 | 0.40 | 1.55 | -1.40 | 1.11 | 0.58 | -1.66 | 8 | -42.16 | 28/53 |
| sq_bp10_atr2p0 | dev | XAUTUSDT | 18 | 11.1% | -21.776 | -1.210 | -12.195 | 9.581 | 0.53 | 1.33 | -1.53 | 0.87 | 0.11 | -1.64 | 15 | -23.18 | 2/16 |
| sq_bp10_atr2p0 | val | XAUTUSDT | 21 | 42.9% | -4.933 | -0.235 | 4.950 | 9.883 | 0.47 | 1.46 | -1.51 | 0.97 | 0.73 | -1.58 | 2 | -4.96 | 9/12 |
| sq_bp10_atr2p0 | full | XAUTUSDT | 39 | 28.2% | -26.708 | -0.685 | -7.244 | 19.464 | 0.50 | 1.44 | -1.52 | 0.95 | 0.37 | -1.64 | 15 | -28.15 | 11/28 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp10_atr2p0 | dev | BTCUSDT | 55 | 5 | 50 | 50 | 50 | 0 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |
| sq_bp10_atr2p0 | val | BTCUSDT | 38 | 7 | 31 | 31 | 31 | 0 | 0 | **100.0%** | 0.0% | 81.6% | 1.00 |
| sq_bp10_atr2p0 | full | BTCUSDT | 93 | 12 | 81 | 81 | 81 | 0 | 0 | **100.0%** | 0.0% | 87.1% | 1.00 |
| sq_bp10_atr2p0 | dev | XAUTUSDT | 19 | 1 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 94.7% | 1.00 |
| sq_bp10_atr2p0 | val | XAUTUSDT | 22 | 1 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 95.5% | 1.00 |
| sq_bp10_atr2p0 | full | XAUTUSDT | 41 | 2 | 39 | 39 | 39 | 0 | 0 | **100.0%** | 0.0% | 95.1% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp10_atr2p0 | BTCUSDT | squeeze_breakout | 93 | 12 | 0 | 81 | 100.0% | 81 | 34.6% | -30.844 | 1.350 | 32.194 | 1.11 | 0.58 |
| sq_bp10_atr2p0 | XAUTUSDT | squeeze_breakout | 41 | 2 | 0 | 39 | 100.0% | 39 | 28.2% | -26.708 | -7.244 | 19.464 | 0.95 | 0.37 |

hold reasons（full, top): {'BTCUSDT': {'no_breakout': 7886, 'not_squeeze': 706, 'risk_gate': 32, 'rr_net_failed': 32}, 'XAUTUSDT': {'no_breakout': 7689, 'not_squeeze': 871, 'risk_gate': 116, 'rr_net_failed': 116}}

## Variant `sq_bp30_macro`

H8 — bp<=30 + macro alignment filter

- strategy: `squeeze_breakout`; strategy_hash: `fd9728add4bd`

- BTCUSDT [full] decisions=8717 enter=39 timeout=0 busy=2 closed=36 win=33.3% netR=-18.705 grossR=-0.886 feeR=17.819 avgR=-0.520 maxDD=-19.75 TP/SL=12/24
- BTCUSDT [dev] decisions=5664 enter=19 timeout=0 busy=1 closed=18 win=27.8% netR=-13.172 grossR=-3.371 feeR=9.800 avgR=-0.732 maxDD=-13.17 TP/SL=5/13
- BTCUSDT [val] decisions=3053 enter=20 timeout=0 busy=1 closed=18 win=38.9% netR=-5.533 grossR=2.485 feeR=8.019 avgR=-0.307 maxDD=-7.79 TP/SL=7/11
- XAUTUSDT [full] decisions=8717 enter=6 timeout=0 busy=1 closed=5 win=20.0% netR=-5.060 grossR=-2.161 feeR=2.899 avgR=-1.012 maxDD=-6.39 TP/SL=1/4
- XAUTUSDT [dev] decisions=5664 enter=3 timeout=0 busy=0 closed=3 win=0.0% netR=-4.793 grossR=-3.000 feeR=1.793 avgR=-1.598 maxDD=-4.79 TP/SL=0/3
- XAUTUSDT [val] decisions=3053 enter=3 timeout=0 busy=1 closed=2 win=50.0% netR=-0.267 grossR=0.839 feeR=1.106 avgR=-0.133 maxDD=-1.59 TP/SL=1/1

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_bp30_macro | dev | BTCUSDT | 18 | 27.8% | -13.172 | -0.732 | -3.371 | 9.800 | 0.54 | 1.41 | -1.55 | 0.90 | 0.35 | -1.71 | 6 | -13.17 | 5/13 |
| sq_bp30_macro | val | BTCUSDT | 18 | 38.9% | -5.533 | -0.307 | 2.485 | 8.019 | 0.45 | 1.46 | -1.43 | 1.02 | 0.65 | -1.70 | 5 | -7.79 | 7/11 |
| sq_bp30_macro | full | BTCUSDT | 36 | 33.3% | -18.705 | -0.520 | -0.886 | 17.819 | 0.49 | 1.44 | -1.50 | 0.96 | 0.48 | -1.71 | 6 | -19.75 | 12/24 |
| sq_bp30_macro | dev | XAUTUSDT | 3 | 0.0% | -4.793 | -1.598 | -3.000 | 1.793 | 0.60 | — | -1.60 | — | 0.00 | -1.65 | 3 | -4.79 | 0/3 |
| sq_bp30_macro | val | XAUTUSDT | 2 | 50.0% | -0.267 | -0.133 | 0.839 | 1.106 | 0.55 | 1.33 | -1.59 | 0.83 | 0.83 | -1.59 | 1 | -1.59 | 1/1 |
| sq_bp30_macro | full | XAUTUSDT | 5 | 20.0% | -5.060 | -1.012 | -2.161 | 2.899 | 0.58 | 1.33 | -1.60 | 0.83 | 0.21 | -1.65 | 4 | -6.39 | 1/4 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp30_macro | dev | BTCUSDT | 19 | 1 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 94.7% | 1.00 |
| sq_bp30_macro | val | BTCUSDT | 20 | 1 | 19 | 19 | 18 | 1 | 0 | **100.0%** | 0.0% | 95.0% | 1.00 |
| sq_bp30_macro | full | BTCUSDT | 39 | 2 | 37 | 37 | 36 | 1 | 0 | **100.0%** | 0.0% | 94.9% | 1.00 |
| sq_bp30_macro | dev | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_bp30_macro | val | XAUTUSDT | 3 | 1 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 66.7% | 1.00 |
| sq_bp30_macro | full | XAUTUSDT | 6 | 1 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 83.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp30_macro | BTCUSDT | squeeze_breakout | 39 | 2 | 0 | 37 | 100.0% | 36 | 33.3% | -18.705 | -0.886 | 17.819 | 0.96 | 0.48 |
| sq_bp30_macro | XAUTUSDT | squeeze_breakout | 6 | 1 | 0 | 5 | 100.0% | 5 | 20.0% | -5.060 | -2.161 | 2.899 | 0.83 | 0.21 |

hold reasons（full, top): {'BTCUSDT': {'no_breakout': 7886, 'not_squeeze': 612, 'macro_filter': 157, 'risk_gate': 23, 'rr_net_failed': 23}, 'XAUTUSDT': {'no_breakout': 7689, 'not_squeeze': 739, 'macro_filter': 201, 'risk_gate': 82, 'rr_net_failed': 82}}

## Variant `sq_bp10_target3r`

H9 — bp<=10 + target 3R (low win / high payoff)

- strategy: `squeeze_breakout`; strategy_hash: `e575396c6500`

- BTCUSDT [full] decisions=8717 enter=114 timeout=0 busy=14 closed=100 win=27.0% netR=-60.107 grossR=4.446 feeR=64.553 avgR=-0.601 maxDD=-74.70 TP/SL=27/73
- BTCUSDT [dev] decisions=5664 enter=71 timeout=0 busy=7 closed=64 win=26.6% netR=-42.362 grossR=1.405 feeR=43.767 avgR=-0.662 maxDD=-52.46 TP/SL=17/47
- BTCUSDT [val] decisions=3053 enter=43 timeout=0 busy=7 closed=36 win=27.8% netR=-17.745 grossR=3.041 feeR=20.786 avgR=-0.493 maxDD=-25.59 TP/SL=10/26
- XAUTUSDT [full] decisions=8717 enter=69 timeout=0 busy=5 closed=64 win=25.0% netR=-57.378 grossR=-5.329 feeR=52.049 avgR=-0.897 maxDD=-61.64 TP/SL=16/48
- XAUTUSDT [dev] decisions=5664 enter=38 timeout=0 busy=4 closed=34 win=14.7% netR=-45.402 grossR=-15.769 feeR=29.634 avgR=-1.335 maxDD=-47.57 TP/SL=5/29
- XAUTUSDT [val] decisions=3053 enter=31 timeout=0 busy=1 closed=30 win=36.7% netR=-11.976 grossR=10.440 feeR=22.416 avgR=-0.399 maxDD=-14.07 TP/SL=11/19

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_bp10_target3r | dev | BTCUSDT | 64 | 26.6% | -42.362 | -0.662 | 1.405 | 43.767 | 0.68 | 2.15 | -1.68 | 1.28 | 0.46 | -2.50 | 19 | -52.46 | 17/47 |
| sq_bp10_target3r | val | BTCUSDT | 36 | 27.8% | -17.745 | -0.493 | 3.041 | 20.786 | 0.58 | 2.47 | -1.63 | 1.51 | 0.58 | -2.46 | 8 | -25.59 | 10/26 |
| sq_bp10_target3r | full | BTCUSDT | 100 | 27.0% | -60.107 | -0.601 | 4.446 | 64.553 | 0.65 | 2.27 | -1.66 | 1.37 | 0.50 | -2.50 | 19 | -74.70 | 27/73 |
| sq_bp10_target3r | dev | XAUTUSDT | 34 | 14.7% | -45.402 | -1.335 | -15.769 | 29.634 | 0.87 | 1.75 | -1.87 | 0.94 | 0.16 | -2.30 | 11 | -47.57 | 5/29 |
| sq_bp10_target3r | val | XAUTUSDT | 30 | 36.7% | -11.976 | -0.399 | 10.440 | 22.416 | 0.75 | 1.98 | -1.77 | 1.11 | 0.64 | -2.16 | 4 | -14.07 | 11/19 |
| sq_bp10_target3r | full | XAUTUSDT | 64 | 25.0% | -57.378 | -0.897 | -5.329 | 52.049 | 0.81 | 1.90 | -1.83 | 1.04 | 0.35 | -2.30 | 11 | -61.64 | 16/48 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp10_target3r | dev | BTCUSDT | 71 | 7 | 64 | 64 | 64 | 0 | 0 | **100.0%** | 0.0% | 90.1% | 1.00 |
| sq_bp10_target3r | val | BTCUSDT | 43 | 7 | 36 | 36 | 36 | 0 | 0 | **100.0%** | 0.0% | 83.7% | 1.00 |
| sq_bp10_target3r | full | BTCUSDT | 114 | 14 | 100 | 100 | 100 | 0 | 0 | **100.0%** | 0.0% | 87.7% | 1.00 |
| sq_bp10_target3r | dev | XAUTUSDT | 38 | 4 | 34 | 34 | 34 | 0 | 0 | **100.0%** | 0.0% | 89.5% | 1.00 |
| sq_bp10_target3r | val | XAUTUSDT | 31 | 1 | 30 | 30 | 30 | 0 | 0 | **100.0%** | 0.0% | 96.8% | 1.00 |
| sq_bp10_target3r | full | XAUTUSDT | 69 | 5 | 64 | 64 | 64 | 0 | 0 | **100.0%** | 0.0% | 92.8% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp10_target3r | BTCUSDT | squeeze_breakout | 114 | 14 | 0 | 100 | 100.0% | 100 | 27.0% | -60.107 | 4.446 | 64.553 | 1.37 | 0.50 |
| sq_bp10_target3r | XAUTUSDT | squeeze_breakout | 69 | 5 | 0 | 64 | 100.0% | 64 | 25.0% | -57.378 | -5.329 | 52.049 | 1.04 | 0.35 |

hold reasons（full, top): {'BTCUSDT': {'no_breakout': 7886, 'not_squeeze': 706, 'risk_gate': 11, 'rr_net_failed': 11}, 'XAUTUSDT': {'no_breakout': 7689, 'not_squeeze': 871, 'risk_gate': 88, 'rr_net_failed': 88}}

