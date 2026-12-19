# Step4 research run（0 LLM）

> variants=`research/step4/configs/squeeze_round1.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=17.1s.

## Variant `sq_macro`

H1 — require macro trend alignment same direction

- strategy: `squeeze_breakout`; strategy_hash: `073045101c0b`

- BTCUSDT [full] decisions=8717 enter=30 timeout=0 busy=1 closed=28 win=28.6% netR=-18.272 grossR=-4.555 feeR=13.717 avgR=-0.653 maxDD=-19.93 TP/SL=8/20
- BTCUSDT [dev] decisions=5664 enter=14 timeout=0 busy=0 closed=14 win=28.6% netR=-9.758 grossR=-2.263 feeR=7.496 avgR=-0.697 maxDD=-11.14 TP/SL=4/10
- BTCUSDT [val] decisions=3053 enter=16 timeout=0 busy=1 closed=14 win=28.6% netR=-8.514 grossR=-2.293 feeR=6.221 avgR=-0.608 maxDD=-8.79 TP/SL=4/10
- XAUTUSDT [full] decisions=8717 enter=5 timeout=0 busy=0 closed=5 win=20.0% netR=-5.060 grossR=-2.161 feeR=2.899 avgR=-1.012 maxDD=-6.39 TP/SL=1/4
- XAUTUSDT [dev] decisions=5664 enter=3 timeout=0 busy=0 closed=3 win=0.0% netR=-4.793 grossR=-3.000 feeR=1.793 avgR=-1.598 maxDD=-4.79 TP/SL=0/3
- XAUTUSDT [val] decisions=3053 enter=2 timeout=0 busy=0 closed=2 win=50.0% netR=-0.267 grossR=0.839 feeR=1.106 avgR=-0.133 maxDD=-1.59 TP/SL=1/1

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_macro | dev | BTCUSDT | 14 | 28.6% | -9.758 | -0.697 | -2.263 | 7.496 | 0.54 | 1.46 | -1.56 | 0.93 | 0.37 | -1.71 | 6 | -11.14 | 4/10 |
| sq_macro | val | BTCUSDT | 14 | 28.6% | -8.514 | -0.608 | -2.293 | 6.221 | 0.44 | 1.49 | -1.45 | 1.03 | 0.41 | -1.70 | 5 | -8.79 | 4/10 |
| sq_macro | full | BTCUSDT | 28 | 28.6% | -18.272 | -0.653 | -4.555 | 13.717 | 0.49 | 1.47 | -1.50 | 0.98 | 0.39 | -1.71 | 7 | -19.93 | 8/20 |
| sq_macro | dev | XAUTUSDT | 3 | 0.0% | -4.793 | -1.598 | -3.000 | 1.793 | 0.60 | — | -1.60 | — | 0.00 | -1.65 | 3 | -4.79 | 0/3 |
| sq_macro | val | XAUTUSDT | 2 | 50.0% | -0.267 | -0.133 | 0.839 | 1.106 | 0.55 | 1.33 | -1.59 | 0.83 | 0.83 | -1.59 | 1 | -1.59 | 1/1 |
| sq_macro | full | XAUTUSDT | 5 | 20.0% | -5.060 | -1.012 | -2.161 | 2.899 | 0.58 | 1.33 | -1.60 | 0.83 | 0.21 | -1.65 | 4 | -6.39 | 1/4 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_macro | dev | BTCUSDT | 14 | 0 | 14 | 14 | 14 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_macro | val | BTCUSDT | 16 | 1 | 15 | 15 | 14 | 1 | 0 | **100.0%** | 0.0% | 93.8% | 1.00 |
| sq_macro | full | BTCUSDT | 30 | 1 | 29 | 29 | 28 | 1 | 0 | **100.0%** | 0.0% | 96.7% | 1.00 |
| sq_macro | dev | XAUTUSDT | 3 | 0 | 3 | 3 | 3 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_macro | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_macro | full | XAUTUSDT | 5 | 0 | 5 | 5 | 5 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_macro | BTCUSDT | squeeze_breakout | 30 | 1 | 0 | 29 | 100.0% | 28 | 28.6% | -18.272 | -4.555 | 13.717 | 0.98 | 0.39 |
| sq_macro | XAUTUSDT | squeeze_breakout | 5 | 0 | 0 | 5 | 100.0% | 5 | 20.0% | -5.060 | -2.161 | 2.899 | 0.83 | 0.21 |

hold reasons（full, top): {'BTCUSDT': {'no_breakout': 7886, 'not_squeeze': 666, 'macro_filter': 117, 'risk_gate': 18, 'rr_net_failed': 18}, 'XAUTUSDT': {'no_breakout': 7689, 'not_squeeze': 805, 'macro_filter': 155, 'risk_gate': 63, 'rr_net_failed': 63}}

## Variant `sq_bp10`

H2 — stricter squeeze: bandwidth percentile <= 10

- strategy: `squeeze_breakout`; strategy_hash: `5d548180821b`

- BTCUSDT [full] decisions=8717 enter=76 timeout=0 busy=6 closed=70 win=32.9% netR=-35.200 grossR=-2.441 feeR=32.759 avgR=-0.503 maxDD=-45.31 TP/SL=23/47
- BTCUSDT [dev] decisions=5664 enter=45 timeout=0 busy=4 closed=41 win=29.3% netR=-26.609 grossR=-5.846 feeR=20.763 avgR=-0.649 maxDD=-29.45 TP/SL=12/29
- BTCUSDT [val] decisions=3053 enter=31 timeout=0 busy=2 closed=29 win=37.9% netR=-8.591 grossR=3.405 feeR=11.996 avgR=-0.296 maxDD=-15.87 TP/SL=11/18
- XAUTUSDT [full] decisions=8717 enter=18 timeout=0 busy=1 closed=17 win=35.3% netR=-8.882 grossR=0.394 feeR=9.276 avgR=-0.522 maxDD=-11.69 TP/SL=6/11
- XAUTUSDT [dev] decisions=5664 enter=7 timeout=0 busy=1 closed=6 win=16.7% netR=-6.633 grossR=-3.152 feeR=3.481 avgR=-1.105 maxDD=-6.63 TP/SL=1/5
- XAUTUSDT [val] decisions=3053 enter=11 timeout=0 busy=0 closed=11 win=45.5% netR=-2.249 grossR=3.546 feeR=5.795 avgR=-0.204 maxDD=-5.06 TP/SL=5/6

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_bp10 | dev | BTCUSDT | 41 | 29.3% | -26.609 | -0.649 | -5.846 | 20.763 | 0.51 | 1.44 | -1.51 | 0.95 | 0.39 | -1.71 | 8 | -29.45 | 12/29 |
| sq_bp10 | val | BTCUSDT | 29 | 37.9% | -8.591 | -0.296 | 3.405 | 11.996 | 0.41 | 1.62 | -1.47 | 1.11 | 0.68 | -1.71 | 7 | -15.87 | 11/18 |
| sq_bp10 | full | BTCUSDT | 70 | 32.9% | -35.200 | -0.503 | -2.441 | 32.759 | 0.47 | 1.53 | -1.50 | 1.02 | 0.50 | -1.71 | 8 | -45.31 | 23/47 |
| sq_bp10 | dev | XAUTUSDT | 6 | 16.7% | -6.633 | -1.105 | -3.152 | 3.481 | 0.58 | 1.24 | -1.57 | 0.79 | 0.16 | -1.65 | 3 | -6.63 | 1/5 |
| sq_bp10 | val | XAUTUSDT | 11 | 45.5% | -2.249 | -0.204 | 3.546 | 5.795 | 0.53 | 1.47 | -1.60 | 0.92 | 0.77 | -1.64 | 2 | -5.06 | 5/6 |
| sq_bp10 | full | XAUTUSDT | 17 | 35.3% | -8.882 | -0.522 | 0.394 | 9.276 | 0.55 | 1.43 | -1.59 | 0.90 | 0.49 | -1.65 | 5 | -11.69 | 6/11 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp10 | dev | BTCUSDT | 45 | 4 | 41 | 41 | 41 | 0 | 0 | **100.0%** | 0.0% | 91.1% | 1.00 |
| sq_bp10 | val | BTCUSDT | 31 | 2 | 29 | 29 | 29 | 0 | 0 | **100.0%** | 0.0% | 93.5% | 1.00 |
| sq_bp10 | full | BTCUSDT | 76 | 6 | 70 | 70 | 70 | 0 | 0 | **100.0%** | 0.0% | 92.1% | 1.00 |
| sq_bp10 | dev | XAUTUSDT | 7 | 1 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |
| sq_bp10 | val | XAUTUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_bp10 | full | XAUTUSDT | 18 | 1 | 17 | 17 | 17 | 0 | 0 | **100.0%** | 0.0% | 94.4% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp10 | BTCUSDT | squeeze_breakout | 76 | 6 | 0 | 70 | 100.0% | 70 | 32.9% | -35.200 | -2.441 | 32.759 | 1.02 | 0.50 |
| sq_bp10 | XAUTUSDT | squeeze_breakout | 18 | 1 | 0 | 17 | 100.0% | 17 | 35.3% | -8.882 | 0.394 | 9.276 | 0.90 | 0.49 |

hold reasons（full, top): {'BTCUSDT': {'no_breakout': 7886, 'not_squeeze': 706, 'risk_gate': 49, 'rr_net_failed': 49}, 'XAUTUSDT': {'no_breakout': 7689, 'not_squeeze': 871, 'risk_gate': 139, 'rr_net_failed': 139}}

## Variant `sq_bp30`

H3 — looser squeeze: bandwidth percentile <= 30

- strategy: `squeeze_breakout`; strategy_hash: `a8f34aa3e230`

- BTCUSDT [full] decisions=8717 enter=123 timeout=0 busy=12 closed=110 win=34.5% netR=-50.317 grossR=1.442 feeR=51.759 avgR=-0.457 maxDD=-60.06 TP/SL=38/72
- BTCUSDT [dev] decisions=5664 enter=65 timeout=0 busy=8 closed=57 win=31.6% netR=-34.533 grossR=-4.345 feeR=30.188 avgR=-0.606 maxDD=-39.81 TP/SL=18/39
- BTCUSDT [val] decisions=3053 enter=58 timeout=0 busy=4 closed=53 win=37.7% netR=-15.784 grossR=5.787 feeR=21.571 avgR=-0.298 maxDD=-22.69 TP/SL=20/33
- XAUTUSDT [full] decisions=8717 enter=20 timeout=0 busy=2 closed=18 win=38.9% netR=-7.638 grossR=2.231 feeR=9.870 avgR=-0.424 maxDD=-11.69 TP/SL=7/11
- XAUTUSDT [dev] decisions=5664 enter=7 timeout=0 busy=1 closed=6 win=16.7% netR=-6.633 grossR=-3.152 feeR=3.481 avgR=-1.105 maxDD=-6.63 TP/SL=1/5
- XAUTUSDT [val] decisions=3053 enter=13 timeout=0 busy=1 closed=12 win=50.0% netR=-1.006 grossR=5.384 feeR=6.389 avgR=-0.084 maxDD=-5.06 TP/SL=6/6

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_bp30 | dev | BTCUSDT | 57 | 31.6% | -34.533 | -0.606 | -4.345 | 30.188 | 0.53 | 1.39 | -1.53 | 0.91 | 0.42 | -1.71 | 6 | -39.81 | 18/39 |
| sq_bp30 | val | BTCUSDT | 53 | 37.7% | -15.784 | -0.298 | 5.787 | 21.571 | 0.41 | 1.57 | -1.43 | 1.10 | 0.67 | -1.71 | 6 | -22.69 | 20/33 |
| sq_bp30 | full | BTCUSDT | 110 | 34.5% | -50.317 | -0.457 | 1.442 | 51.759 | 0.47 | 1.49 | -1.48 | 1.00 | 0.53 | -1.71 | 6 | -60.06 | 38/72 |
| sq_bp30 | dev | XAUTUSDT | 6 | 16.7% | -6.633 | -1.105 | -3.152 | 3.481 | 0.58 | 1.24 | -1.57 | 0.79 | 0.16 | -1.65 | 3 | -6.63 | 1/5 |
| sq_bp30 | val | XAUTUSDT | 12 | 50.0% | -1.006 | -0.084 | 5.384 | 6.389 | 0.53 | 1.43 | -1.60 | 0.90 | 0.90 | -1.64 | 2 | -5.06 | 6/6 |
| sq_bp30 | full | XAUTUSDT | 18 | 38.9% | -7.638 | -0.424 | 2.231 | 9.870 | 0.55 | 1.41 | -1.59 | 0.88 | 0.56 | -1.65 | 5 | -11.69 | 7/11 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp30 | dev | BTCUSDT | 65 | 8 | 57 | 57 | 57 | 0 | 0 | **100.0%** | 0.0% | 87.7% | 1.00 |
| sq_bp30 | val | BTCUSDT | 58 | 4 | 54 | 54 | 53 | 1 | 0 | **100.0%** | 0.0% | 93.1% | 1.00 |
| sq_bp30 | full | BTCUSDT | 123 | 12 | 111 | 111 | 110 | 1 | 0 | **100.0%** | 0.0% | 90.2% | 1.00 |
| sq_bp30 | dev | XAUTUSDT | 7 | 1 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |
| sq_bp30 | val | XAUTUSDT | 13 | 1 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 92.3% | 1.00 |
| sq_bp30 | full | XAUTUSDT | 20 | 2 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 90.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp30 | BTCUSDT | squeeze_breakout | 123 | 12 | 0 | 111 | 100.0% | 110 | 34.5% | -50.317 | 1.442 | 51.759 | 1.00 | 0.53 |
| sq_bp30 | XAUTUSDT | squeeze_breakout | 20 | 2 | 0 | 18 | 100.0% | 18 | 38.9% | -7.638 | 2.231 | 9.870 | 0.88 | 0.56 |

hold reasons（full, top): {'BTCUSDT': {'no_breakout': 7886, 'not_squeeze': 612, 'risk_gate': 96, 'rr_net_failed': 96}, 'XAUTUSDT': {'no_breakout': 7689, 'not_squeeze': 739, 'risk_gate': 269, 'rr_net_failed': 269}}

## Variant `sq_atr2p0`

H4 — ATR stop 2.0 (cost geometry)

- strategy: `squeeze_breakout`; strategy_hash: `4dbe12bfd40e`

- BTCUSDT [full] decisions=8717 enter=118 timeout=0 busy=17 closed=100 win=31.0% netR=-49.553 grossR=-8.838 feeR=40.715 avgR=-0.496 maxDD=-53.26 TP/SL=31/69
- BTCUSDT [dev] decisions=5664 enter=68 timeout=0 busy=7 closed=61 win=29.5% netR=-35.563 grossR=-8.242 feeR=27.321 avgR=-0.583 maxDD=-36.85 TP/SL=18/43
- BTCUSDT [val] decisions=3053 enter=50 timeout=0 busy=10 closed=39 win=33.3% netR=-13.991 grossR=-0.596 feeR=13.394 avgR=-0.359 maxDD=-16.41 TP/SL=13/26
- XAUTUSDT [full] decisions=8717 enter=46 timeout=0 busy=3 closed=43 win=30.2% netR=-27.130 grossR=-5.500 feeR=21.630 avgR=-0.631 maxDD=-29.99 TP/SL=13/30
- XAUTUSDT [dev] decisions=5664 enter=22 timeout=0 busy=2 closed=20 win=15.0% netR=-22.100 grossR=-11.326 feeR=10.773 avgR=-1.105 maxDD=-23.51 TP/SL=3/17
- XAUTUSDT [val] decisions=3053 enter=24 timeout=0 busy=1 closed=23 win=43.5% netR=-5.030 grossR=5.826 feeR=10.857 avgR=-0.219 maxDD=-6.48 TP/SL=10/13

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_atr2p0 | dev | BTCUSDT | 61 | 29.5% | -35.563 | -0.583 | -8.242 | 27.321 | 0.45 | 1.46 | -1.44 | 1.02 | 0.43 | -1.66 | 9 | -36.85 | 18/43 |
| sq_atr2p0 | val | BTCUSDT | 39 | 33.3% | -13.991 | -0.359 | -0.596 | 13.394 | 0.34 | 1.65 | -1.37 | 1.21 | 0.61 | -1.66 | 6 | -16.41 | 13/26 |
| sq_atr2p0 | full | BTCUSDT | 100 | 31.0% | -49.553 | -0.496 | -8.838 | 40.715 | 0.41 | 1.54 | -1.41 | 1.09 | 0.49 | -1.66 | 9 | -53.26 | 31/69 |
| sq_atr2p0 | dev | XAUTUSDT | 20 | 15.0% | -22.100 | -1.105 | -11.326 | 10.773 | 0.54 | 1.32 | -1.53 | 0.86 | 0.15 | -1.64 | 10 | -23.51 | 3/17 |
| sq_atr2p0 | val | XAUTUSDT | 23 | 43.5% | -5.030 | -0.219 | 5.826 | 10.857 | 0.47 | 1.46 | -1.51 | 0.97 | 0.74 | -1.58 | 2 | -6.48 | 10/13 |
| sq_atr2p0 | full | XAUTUSDT | 43 | 30.2% | -27.130 | -0.631 | -5.500 | 21.630 | 0.50 | 1.43 | -1.52 | 0.94 | 0.41 | -1.64 | 10 | -29.99 | 13/30 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_atr2p0 | dev | BTCUSDT | 68 | 7 | 61 | 61 | 61 | 0 | 0 | **100.0%** | 0.0% | 89.7% | 1.00 |
| sq_atr2p0 | val | BTCUSDT | 50 | 10 | 40 | 40 | 39 | 1 | 0 | **100.0%** | 0.0% | 80.0% | 1.00 |
| sq_atr2p0 | full | BTCUSDT | 118 | 17 | 101 | 101 | 100 | 1 | 0 | **100.0%** | 0.0% | 85.6% | 1.00 |
| sq_atr2p0 | dev | XAUTUSDT | 22 | 2 | 20 | 20 | 20 | 0 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |
| sq_atr2p0 | val | XAUTUSDT | 24 | 1 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 95.8% | 1.00 |
| sq_atr2p0 | full | XAUTUSDT | 46 | 3 | 43 | 43 | 43 | 0 | 0 | **100.0%** | 0.0% | 93.5% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_atr2p0 | BTCUSDT | squeeze_breakout | 118 | 17 | 0 | 101 | 100.0% | 100 | 31.0% | -49.553 | -8.838 | 40.715 | 1.09 | 0.49 |
| sq_atr2p0 | XAUTUSDT | squeeze_breakout | 46 | 3 | 0 | 43 | 100.0% | 43 | 30.2% | -27.130 | -5.500 | 21.630 | 0.94 | 0.41 |

hold reasons（full, top): {'BTCUSDT': {'no_breakout': 7886, 'not_squeeze': 666, 'risk_gate': 47, 'rr_net_failed': 47}, 'XAUTUSDT': {'no_breakout': 7689, 'not_squeeze': 805, 'risk_gate': 177, 'rr_net_failed': 177}}

## Variant `sq_target3r`

H5 — target 3R (low win / high payoff test)

- strategy: `squeeze_breakout`; strategy_hash: `24b1ec4ea543`

- BTCUSDT [full] decisions=8717 enter=147 timeout=0 busy=20 closed=126 win=23.8% netR=-95.413 grossR=-10.146 feeR=85.267 avgR=-0.757 maxDD=-102.62 TP/SL=30/96
- BTCUSDT [dev] decisions=5664 enter=89 timeout=0 busy=10 closed=79 win=24.1% netR=-63.263 grossR=-5.926 feeR=57.337 avgR=-0.801 maxDD=-66.56 TP/SL=19/60
- BTCUSDT [val] decisions=3053 enter=58 timeout=0 busy=10 closed=47 win=23.4% netR=-32.150 grossR=-4.220 feeR=27.930 avgR=-0.684 maxDD=-36.06 TP/SL=11/36
- XAUTUSDT [full] decisions=8717 enter=89 timeout=0 busy=10 closed=78 win=26.9% netR=-67.056 grossR=-0.913 feeR=66.142 avgR=-0.860 maxDD=-73.01 TP/SL=21/57
- XAUTUSDT [dev] decisions=5664 enter=53 timeout=0 busy=9 closed=44 win=18.2% netR=-54.561 grossR=-14.576 feeR=39.985 avgR=-1.240 maxDD=-56.73 TP/SL=8/36
- XAUTUSDT [val] decisions=3053 enter=36 timeout=0 busy=1 closed=34 win=38.2% netR=-12.495 grossR=13.662 feeR=26.157 avgR=-0.367 maxDD=-16.28 TP/SL=13/21

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_target3r | dev | BTCUSDT | 79 | 24.1% | -63.263 | -0.801 | -5.926 | 57.337 | 0.73 | 2.14 | -1.73 | 1.24 | 0.39 | -2.50 | 23 | -66.56 | 19/60 |
| sq_target3r | val | BTCUSDT | 47 | 23.4% | -32.150 | -0.684 | -4.220 | 27.930 | 0.59 | 2.37 | -1.62 | 1.46 | 0.45 | -2.46 | 10 | -36.06 | 11/36 |
| sq_target3r | full | BTCUSDT | 126 | 23.8% | -95.413 | -0.757 | -10.146 | 85.267 | 0.68 | 2.23 | -1.69 | 1.32 | 0.41 | -2.50 | 23 | -102.62 | 30/96 |
| sq_target3r | dev | XAUTUSDT | 44 | 18.2% | -54.561 | -1.240 | -14.576 | 39.985 | 0.91 | 1.73 | -1.90 | 0.91 | 0.20 | -2.33 | 12 | -56.73 | 8/36 |
| sq_target3r | val | XAUTUSDT | 34 | 38.2% | -12.495 | -0.367 | 13.662 | 26.157 | 0.77 | 1.93 | -1.79 | 1.08 | 0.67 | -2.21 | 5 | -16.28 | 13/21 |
| sq_target3r | full | XAUTUSDT | 78 | 26.9% | -67.056 | -0.860 | -0.913 | 66.142 | 0.85 | 1.86 | -1.86 | 1.00 | 0.37 | -2.33 | 12 | -73.01 | 21/57 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_target3r | dev | BTCUSDT | 89 | 10 | 79 | 79 | 79 | 0 | 0 | **100.0%** | 0.0% | 88.8% | 1.00 |
| sq_target3r | val | BTCUSDT | 58 | 10 | 48 | 48 | 47 | 1 | 0 | **100.0%** | 0.0% | 82.8% | 1.00 |
| sq_target3r | full | BTCUSDT | 147 | 20 | 127 | 127 | 126 | 1 | 0 | **100.0%** | 0.0% | 86.4% | 1.00 |
| sq_target3r | dev | XAUTUSDT | 53 | 9 | 44 | 44 | 44 | 0 | 0 | **100.0%** | 0.0% | 83.0% | 1.00 |
| sq_target3r | val | XAUTUSDT | 36 | 1 | 35 | 35 | 34 | 1 | 0 | **100.0%** | 0.0% | 97.2% | 1.00 |
| sq_target3r | full | XAUTUSDT | 89 | 10 | 79 | 79 | 78 | 1 | 0 | **100.0%** | 0.0% | 88.8% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_target3r | BTCUSDT | squeeze_breakout | 147 | 20 | 0 | 127 | 100.0% | 126 | 23.8% | -95.413 | -10.146 | 85.267 | 1.32 | 0.41 |
| sq_target3r | XAUTUSDT | squeeze_breakout | 89 | 10 | 0 | 79 | 100.0% | 78 | 26.9% | -67.056 | -0.913 | 66.142 | 1.00 | 0.37 |

hold reasons（full, top): {'BTCUSDT': {'no_breakout': 7886, 'not_squeeze': 666, 'risk_gate': 18, 'rr_net_failed': 18}, 'XAUTUSDT': {'no_breakout': 7689, 'not_squeeze': 805, 'risk_gate': 134, 'rr_net_failed': 134}}

