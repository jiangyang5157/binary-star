# Step4 research run（0 LLM）

> variants=`research/step4/configs/squeeze_round1.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=7.2s.

## Variant `sq_macro`

H1 — require macro trend alignment same direction

- strategy: `squeeze_breakout`; strategy_hash: `073045101c0b`

- XAUTUSDT [full] decisions=12161 enter=6 timeout=0 busy=0 closed=6 win=33.3% netR=-3.729 grossR=-0.277 feeR=3.452 avgR=-0.621 maxDD=-6.39 TP/SL=2/4
- XAUTUSDT [dev] decisions=9092 enter=4 timeout=0 busy=0 closed=4 win=25.0% netR=-3.462 grossR=-1.116 feeR=2.346 avgR=-0.866 maxDD=-4.79 TP/SL=1/3
- XAUTUSDT [val] decisions=3069 enter=2 timeout=0 busy=0 closed=2 win=50.0% netR=-0.267 grossR=0.839 feeR=1.106 avgR=-0.133 maxDD=-1.59 TP/SL=1/1
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=6 timeout=0 busy=0 closed=6 win=33.3% netR=-3.729 grossR=-0.277 feeR=3.452 avgR=-0.621 maxDD=-6.39 TP/SL=2/4

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_macro | dev | XAUTUSDT | 4 | 25.0% | -3.462 | -0.866 | -1.116 | 2.346 | 0.59 | 1.33 | -1.60 | 0.83 | 0.28 | -1.65 | 3 | -4.79 | 1/3 |
| sq_macro | val | XAUTUSDT | 2 | 50.0% | -0.267 | -0.133 | 0.839 | 1.106 | 0.55 | 1.33 | -1.59 | 0.83 | 0.83 | -1.59 | 1 | -1.59 | 1/1 |
| sq_macro | full | XAUTUSDT | 6 | 33.3% | -3.729 | -0.621 | -0.277 | 3.452 | 0.58 | 1.33 | -1.60 | 0.83 | 0.42 | -1.65 | 4 | -6.39 | 2/4 |
| sq_macro | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| sq_macro | new | XAUTUSDT | 6 | 33.3% | -3.729 | -0.621 | -0.277 | 3.452 | 0.58 | 1.33 | -1.60 | 0.83 | 0.42 | -1.65 | 4 | -6.39 | 2/4 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_macro | dev | XAUTUSDT | 4 | 0 | 4 | 4 | 4 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_macro | val | XAUTUSDT | 2 | 0 | 2 | 2 | 2 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_macro | full | XAUTUSDT | 6 | 0 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_macro | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| sq_macro | new | XAUTUSDT | 6 | 0 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_macro | XAUTUSDT | squeeze_breakout | 6 | 0 | 0 | 6 | 100.0% | 6 | 33.3% | -3.729 | -0.277 | 3.452 | 0.83 | 0.42 |

hold reasons（full, top): {'XAUTUSDT': {'no_breakout': 10686, 'not_squeeze': 1161, 'macro_filter': 229, 'risk_gate': 79, 'rr_net_failed': 79}}

## Variant `sq_bp10`

H2 — stricter squeeze: bandwidth percentile <= 10

- strategy: `squeeze_breakout`; strategy_hash: `5d548180821b`

- XAUTUSDT [full] decisions=12161 enter=25 timeout=0 busy=1 closed=24 win=45.8% netR=-5.398 grossR=7.675 feeR=13.073 avgR=-0.225 maxDD=-11.69 TP/SL=11/13
- XAUTUSDT [dev] decisions=9092 enter=14 timeout=0 busy=1 closed=13 win=46.2% netR=-3.149 grossR=4.129 feeR=7.278 avgR=-0.242 maxDD=-6.63 TP/SL=6/7
- XAUTUSDT [val] decisions=3069 enter=11 timeout=0 busy=0 closed=11 win=45.5% netR=-2.249 grossR=3.546 feeR=5.795 avgR=-0.204 maxDD=-5.06 TP/SL=5/6
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=25 timeout=0 busy=1 closed=24 win=45.8% netR=-5.398 grossR=7.675 feeR=13.073 avgR=-0.225 maxDD=-11.69 TP/SL=11/13

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_bp10 | dev | XAUTUSDT | 13 | 46.2% | -3.149 | -0.242 | 4.129 | 7.278 | 0.56 | 1.28 | -1.55 | 0.83 | 0.71 | -1.65 | 3 | -6.63 | 6/7 |
| sq_bp10 | val | XAUTUSDT | 11 | 45.5% | -2.249 | -0.204 | 3.546 | 5.795 | 0.53 | 1.47 | -1.60 | 0.92 | 0.77 | -1.64 | 2 | -5.06 | 5/6 |
| sq_bp10 | full | XAUTUSDT | 24 | 45.8% | -5.398 | -0.225 | 7.675 | 13.073 | 0.54 | 1.37 | -1.57 | 0.87 | 0.74 | -1.65 | 5 | -11.69 | 11/13 |
| sq_bp10 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| sq_bp10 | new | XAUTUSDT | 24 | 45.8% | -5.398 | -0.225 | 7.675 | 13.073 | 0.54 | 1.37 | -1.57 | 0.87 | 0.74 | -1.65 | 5 | -11.69 | 11/13 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp10 | dev | XAUTUSDT | 14 | 1 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 92.9% | 1.00 |
| sq_bp10 | val | XAUTUSDT | 11 | 0 | 11 | 11 | 11 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_bp10 | full | XAUTUSDT | 25 | 1 | 24 | 24 | 24 | 0 | 0 | **100.0%** | 0.0% | 96.0% | 1.00 |
| sq_bp10 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| sq_bp10 | new | XAUTUSDT | 25 | 1 | 24 | 24 | 24 | 0 | 0 | **100.0%** | 0.0% | 96.0% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp10 | XAUTUSDT | squeeze_breakout | 25 | 1 | 0 | 24 | 100.0% | 24 | 45.8% | -5.398 | 7.675 | 13.073 | 0.87 | 0.74 |

hold reasons（full, top): {'XAUTUSDT': {'no_breakout': 10686, 'not_squeeze': 1266, 'risk_gate': 184, 'rr_net_failed': 184}}

## Variant `sq_bp30`

H3 — looser squeeze: bandwidth percentile <= 30

- strategy: `squeeze_breakout`; strategy_hash: `a8f34aa3e230`

- XAUTUSDT [full] decisions=12161 enter=30 timeout=0 busy=2 closed=28 win=42.9% netR=-8.815 grossR=6.513 feeR=15.328 avgR=-0.315 maxDD=-15.44 TP/SL=12/16
- XAUTUSDT [dev] decisions=9092 enter=17 timeout=0 busy=1 closed=16 win=37.5% netR=-7.810 grossR=1.129 feeR=8.939 avgR=-0.488 maxDD=-10.39 TP/SL=6/10
- XAUTUSDT [val] decisions=3069 enter=13 timeout=0 busy=1 closed=12 win=50.0% netR=-1.006 grossR=5.384 feeR=6.389 avgR=-0.084 maxDD=-5.06 TP/SL=6/6
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=30 timeout=0 busy=2 closed=28 win=42.9% netR=-8.815 grossR=6.513 feeR=15.328 avgR=-0.315 maxDD=-15.44 TP/SL=12/16

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_bp30 | dev | XAUTUSDT | 16 | 37.5% | -7.810 | -0.488 | 1.129 | 8.939 | 0.56 | 1.28 | -1.55 | 0.83 | 0.50 | -1.66 | 3 | -10.39 | 6/10 |
| sq_bp30 | val | XAUTUSDT | 12 | 50.0% | -1.006 | -0.084 | 5.384 | 6.389 | 0.53 | 1.43 | -1.60 | 0.90 | 0.90 | -1.64 | 2 | -5.06 | 6/6 |
| sq_bp30 | full | XAUTUSDT | 28 | 42.9% | -8.815 | -0.315 | 6.513 | 15.328 | 0.55 | 1.36 | -1.57 | 0.87 | 0.65 | -1.66 | 5 | -15.44 | 12/16 |
| sq_bp30 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| sq_bp30 | new | XAUTUSDT | 28 | 42.9% | -8.815 | -0.315 | 6.513 | 15.328 | 0.55 | 1.36 | -1.57 | 0.87 | 0.65 | -1.66 | 5 | -15.44 | 12/16 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp30 | dev | XAUTUSDT | 17 | 1 | 16 | 16 | 16 | 0 | 0 | **100.0%** | 0.0% | 94.1% | 1.00 |
| sq_bp30 | val | XAUTUSDT | 13 | 1 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 92.3% | 1.00 |
| sq_bp30 | full | XAUTUSDT | 30 | 2 | 28 | 28 | 28 | 0 | 0 | **100.0%** | 0.0% | 93.3% | 1.00 |
| sq_bp30 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| sq_bp30 | new | XAUTUSDT | 30 | 2 | 28 | 28 | 28 | 0 | 0 | **100.0%** | 0.0% | 93.3% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_bp30 | XAUTUSDT | squeeze_breakout | 30 | 2 | 0 | 28 | 100.0% | 28 | 42.9% | -8.815 | 6.513 | 15.328 | 0.87 | 0.65 |

hold reasons（full, top): {'XAUTUSDT': {'no_breakout': 10686, 'not_squeeze': 1065, 'risk_gate': 380, 'rr_net_failed': 380}}

## Variant `sq_atr2p0`

H4 — ATR stop 2.0 (cost geometry)

- strategy: `squeeze_breakout`; strategy_hash: `4dbe12bfd40e`

- XAUTUSDT [full] decisions=12161 enter=61 timeout=0 busy=3 closed=58 win=32.8% netR=-32.262 grossR=-3.184 feeR=29.078 avgR=-0.556 maxDD=-35.01 TP/SL=19/39
- XAUTUSDT [dev] decisions=9092 enter=37 timeout=0 busy=2 closed=35 win=25.7% netR=-27.232 grossR=-9.011 feeR=18.221 avgR=-0.778 maxDD=-28.53 TP/SL=9/26
- XAUTUSDT [val] decisions=3069 enter=24 timeout=0 busy=1 closed=23 win=43.5% netR=-5.030 grossR=5.826 feeR=10.857 avgR=-0.219 maxDD=-6.48 TP/SL=10/13
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=61 timeout=0 busy=3 closed=58 win=32.8% netR=-32.262 grossR=-3.184 feeR=29.078 avgR=-0.556 maxDD=-35.01 TP/SL=19/39

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_atr2p0 | dev | XAUTUSDT | 35 | 25.7% | -27.232 | -0.778 | -9.011 | 18.221 | 0.52 | 1.39 | -1.53 | 0.91 | 0.31 | -1.64 | 10 | -28.53 | 9/26 |
| sq_atr2p0 | val | XAUTUSDT | 23 | 43.5% | -5.030 | -0.219 | 5.826 | 10.857 | 0.47 | 1.46 | -1.51 | 0.97 | 0.74 | -1.58 | 2 | -6.48 | 10/13 |
| sq_atr2p0 | full | XAUTUSDT | 58 | 32.8% | -32.262 | -0.556 | -3.184 | 29.078 | 0.50 | 1.43 | -1.52 | 0.94 | 0.46 | -1.64 | 10 | -35.01 | 19/39 |
| sq_atr2p0 | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| sq_atr2p0 | new | XAUTUSDT | 58 | 32.8% | -32.262 | -0.556 | -3.184 | 29.078 | 0.50 | 1.43 | -1.52 | 0.94 | 0.46 | -1.64 | 10 | -35.01 | 19/39 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_atr2p0 | dev | XAUTUSDT | 37 | 2 | 35 | 35 | 35 | 0 | 0 | **100.0%** | 0.0% | 94.6% | 1.00 |
| sq_atr2p0 | val | XAUTUSDT | 24 | 1 | 23 | 23 | 23 | 0 | 0 | **100.0%** | 0.0% | 95.8% | 1.00 |
| sq_atr2p0 | full | XAUTUSDT | 61 | 3 | 58 | 58 | 58 | 0 | 0 | **100.0%** | 0.0% | 95.1% | 1.00 |
| sq_atr2p0 | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| sq_atr2p0 | new | XAUTUSDT | 61 | 3 | 58 | 58 | 58 | 0 | 0 | **100.0%** | 0.0% | 95.1% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_atr2p0 | XAUTUSDT | squeeze_breakout | 61 | 3 | 0 | 58 | 100.0% | 58 | 32.8% | -32.262 | -3.184 | 29.078 | 0.94 | 0.46 |

hold reasons（full, top): {'XAUTUSDT': {'no_breakout': 10686, 'not_squeeze': 1161, 'risk_gate': 253, 'rr_net_failed': 253}}

## Variant `sq_target3r`

H5 — target 3R (low win / high payoff test)

- strategy: `squeeze_breakout`; strategy_hash: `24b1ec4ea543`

- XAUTUSDT [full] decisions=12161 enter=127 timeout=0 busy=15 closed=112 win=25.9% netR=-100.965 grossR=-4.891 feeR=96.073 avgR=-0.901 maxDD=-106.65 TP/SL=29/83
- XAUTUSDT [dev] decisions=9092 enter=91 timeout=0 busy=14 closed=77 win=19.5% netR=-90.371 grossR=-21.321 feeR=69.051 avgR=-1.174 maxDD=-90.37 TP/SL=15/62
- XAUTUSDT [val] decisions=3069 enter=36 timeout=0 busy=1 closed=35 win=40.0% netR=-10.593 grossR=16.429 feeR=27.023 avgR=-0.303 maxDD=-16.28 TP/SL=14/21
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=127 timeout=0 busy=15 closed=112 win=25.9% netR=-100.965 grossR=-4.891 feeR=96.073 avgR=-0.901 maxDD=-106.65 TP/SL=29/83

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_target3r | dev | XAUTUSDT | 77 | 19.5% | -90.371 | -1.174 | -21.321 | 69.051 | 0.90 | 1.86 | -1.91 | 0.98 | 0.24 | -2.35 | 14 | -90.37 | 15/62 |
| sq_target3r | val | XAUTUSDT | 35 | 40.0% | -10.593 | -0.303 | 16.429 | 27.023 | 0.77 | 1.93 | -1.79 | 1.08 | 0.72 | -2.21 | 5 | -16.28 | 14/21 |
| sq_target3r | full | XAUTUSDT | 112 | 25.9% | -100.965 | -0.901 | -4.891 | 96.073 | 0.86 | 1.90 | -1.88 | 1.01 | 0.35 | -2.35 | 14 | -106.65 | 29/83 |
| sq_target3r | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| sq_target3r | new | XAUTUSDT | 112 | 25.9% | -100.965 | -0.901 | -4.891 | 96.073 | 0.86 | 1.90 | -1.88 | 1.01 | 0.35 | -2.35 | 14 | -106.65 | 29/83 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_target3r | dev | XAUTUSDT | 91 | 14 | 77 | 77 | 77 | 0 | 0 | **100.0%** | 0.0% | 84.6% | 1.00 |
| sq_target3r | val | XAUTUSDT | 36 | 1 | 35 | 35 | 35 | 0 | 0 | **100.0%** | 0.0% | 97.2% | 1.00 |
| sq_target3r | full | XAUTUSDT | 127 | 15 | 112 | 112 | 112 | 0 | 0 | **100.0%** | 0.0% | 88.2% | 1.00 |
| sq_target3r | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| sq_target3r | new | XAUTUSDT | 127 | 15 | 112 | 112 | 112 | 0 | 0 | **100.0%** | 0.0% | 88.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_target3r | XAUTUSDT | squeeze_breakout | 127 | 15 | 0 | 112 | 100.0% | 112 | 25.9% | -100.965 | -4.891 | 96.073 | 1.01 | 0.35 |

hold reasons（full, top): {'XAUTUSDT': {'no_breakout': 10686, 'not_squeeze': 1161, 'risk_gate': 187, 'rr_net_failed': 187}}

