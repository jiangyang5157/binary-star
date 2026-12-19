# Step4 research run（0 LLM）

> variants=`research/step4/configs/vp_regime_round1.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=17.8s.

## Variant `vp_range_off`

H1 — disable range branch (baseline range 0% win, 14 closed)

- strategy: `vp_regime`; strategy_hash: `fed2b221959e`

- BTCUSDT [full] decisions=8717 enter=286 timeout=69 busy=82 closed=135 win=29.6% netR=-89.182 grossR=-8.584 feeR=80.598 avgR=-0.661 maxDD=-90.58 TP/SL=40/95
- BTCUSDT [dev] decisions=5664 enter=141 timeout=32 busy=38 closed=71 win=33.8% netR=-43.577 grossR=7.329 feeR=50.906 avgR=-0.614 maxDD=-51.75 TP/SL=24/47
- BTCUSDT [val] decisions=3053 enter=145 timeout=37 busy=44 closed=64 win=25.0% netR=-45.605 grossR=-15.913 feeR=29.692 avgR=-0.713 maxDD=-49.56 TP/SL=16/48
- XAUTUSDT [full] decisions=8717 enter=206 timeout=38 busy=66 closed=101 win=18.8% netR=-110.859 grossR=-20.589 feeR=90.270 avgR=-1.098 maxDD=-111.97 TP/SL=19/82
- XAUTUSDT [dev] decisions=5664 enter=104 timeout=20 busy=30 closed=54 win=22.2% netR=-50.380 grossR=-0.410 feeR=49.969 avgR=-0.933 maxDD=-51.49 TP/SL=12/42
- XAUTUSDT [val] decisions=3053 enter=102 timeout=18 busy=36 closed=47 win=14.9% netR=-60.480 grossR=-20.179 feeR=40.301 avgR=-1.287 maxDD=-60.48 TP/SL=7/40

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_range_off | dev | BTCUSDT | 71 | 33.8% | -43.577 | -0.614 | 7.329 | 50.906 | 0.72 | 1.66 | -1.77 | 0.93 | 0.48 | -3.21 | 11 | -51.75 | 24/47 |
| vp_range_off | val | BTCUSDT | 64 | 25.0% | -45.605 | -0.713 | -15.913 | 29.692 | 0.46 | 1.45 | -1.43 | 1.01 | 0.34 | -2.06 | 8 | -49.56 | 16/48 |
| vp_range_off | full | BTCUSDT | 135 | 29.6% | -89.182 | -0.661 | -8.584 | 80.598 | 0.60 | 1.57 | -1.60 | 0.98 | 0.41 | -3.21 | 11 | -90.58 | 40/95 |
| vp_range_off | dev | XAUTUSDT | 54 | 22.2% | -50.380 | -0.933 | -0.410 | 49.969 | 0.93 | 2.68 | -1.97 | 1.36 | 0.39 | -2.66 | 8 | -51.49 | 12/42 |
| vp_range_off | val | XAUTUSDT | 47 | 14.9% | -60.480 | -1.287 | -20.179 | 40.301 | 0.86 | 1.98 | -1.86 | 1.06 | 0.19 | -3.85 | 10 | -60.48 | 7/40 |
| vp_range_off | full | XAUTUSDT | 101 | 18.8% | -110.859 | -1.098 | -20.589 | 90.270 | 0.89 | 2.42 | -1.91 | 1.27 | 0.29 | -3.85 | 17 | -111.97 | 19/82 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_range_off | dev | BTCUSDT | 141 | 38 | 103 | 71 | 71 | 0 | 32 | **68.9%** | 31.1% | 50.4% | 2.96 |
| vp_range_off | val | BTCUSDT | 145 | 44 | 101 | 64 | 64 | 0 | 37 | **63.4%** | 36.6% | 44.1% | 2.48 |
| vp_range_off | full | BTCUSDT | 286 | 82 | 204 | 135 | 135 | 0 | 69 | **66.2%** | 33.8% | 47.2% | 2.73 |
| vp_range_off | dev | XAUTUSDT | 104 | 30 | 74 | 54 | 54 | 0 | 20 | **73.0%** | 27.0% | 51.9% | 2.41 |
| vp_range_off | val | XAUTUSDT | 102 | 36 | 66 | 48 | 47 | 1 | 18 | **72.7%** | 27.3% | 47.1% | 2.15 |
| vp_range_off | full | XAUTUSDT | 206 | 66 | 140 | 102 | 101 | 1 | 38 | **72.9%** | 27.1% | 49.5% | 2.29 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_range_off | BTCUSDT | trend | 286 | 82 | 69 | 135 | 66.2% | 135 | 29.6% | -89.182 | -8.584 | 80.598 | 0.98 | 0.41 |
| vp_range_off | XAUTUSDT | trend | 206 | 66 | 38 | 102 | 72.9% | 101 | 18.8% | -110.859 | -20.589 | 90.270 | 1.27 | 0.29 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2899, 'rr_net_failed': 2425, 'no_trigger': 1782, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'rr_failed': 1116, 'entry_distance_failed': 1077, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2854, 'rr_net_failed': 2457, 'no_trigger': 1853, 'branch_disabled': 1390, 'entry_distance_failed': 1265, 'regime_ambiguous': 1186, 'no_regime': 944, 'rr_failed': 878, 'macro_adx_low': 276, 'no_target': 8}}

## Variant `vp_trend_wide_stop`

H2 — range off; trend stop 1.5 ATR (reduce fee_R / cost geometry)

- strategy: `vp_regime`; strategy_hash: `bf1cc2b83cfa`

- BTCUSDT [full] decisions=8717 enter=76 timeout=20 busy=17 closed=39 win=35.9% netR=-19.100 grossR=1.105 feeR=20.205 avgR=-0.490 maxDD=-21.82 TP/SL=14/25
- BTCUSDT [dev] decisions=5664 enter=50 timeout=14 busy=10 closed=26 win=34.6% netR=-15.370 grossR=0.656 feeR=16.026 avgR=-0.591 maxDD=-18.46 TP/SL=9/17
- BTCUSDT [val] decisions=3053 enter=26 timeout=6 busy=7 closed=13 win=38.5% netR=-3.730 grossR=0.449 feeR=4.179 avgR=-0.287 maxDD=-9.08 TP/SL=5/8
- XAUTUSDT [full] decisions=8717 enter=142 timeout=27 busy=47 closed=68 win=22.1% netR=-56.683 grossR=-12.199 feeR=44.483 avgR=-0.834 maxDD=-59.43 TP/SL=15/53
- XAUTUSDT [dev] decisions=5664 enter=73 timeout=11 busy=23 closed=39 win=25.6% netR=-28.594 grossR=-2.525 feeR=26.069 avgR=-0.733 maxDD=-31.34 TP/SL=10/29
- XAUTUSDT [val] decisions=3053 enter=69 timeout=16 busy=24 closed=29 win=17.2% netR=-28.088 grossR=-9.674 feeR=18.414 avgR=-0.969 maxDD=-28.09 TP/SL=5/24

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_wide_stop | dev | BTCUSDT | 26 | 34.6% | -15.370 | -0.591 | 0.656 | 16.026 | 0.62 | 1.47 | -1.68 | 0.87 | 0.46 | -2.57 | 6 | -18.46 | 9/17 |
| vp_trend_wide_stop | val | BTCUSDT | 13 | 38.5% | -3.730 | -0.287 | 0.449 | 4.179 | 0.32 | 1.31 | -1.29 | 1.02 | 0.64 | -1.40 | 7 | -9.08 | 5/8 |
| vp_trend_wide_stop | full | BTCUSDT | 39 | 35.9% | -19.100 | -0.490 | 1.105 | 20.205 | 0.52 | 1.41 | -1.56 | 0.91 | 0.51 | -2.57 | 7 | -21.82 | 14/25 |
| vp_trend_wide_stop | dev | XAUTUSDT | 39 | 25.6% | -28.594 | -0.733 | -2.525 | 26.069 | 0.67 | 2.08 | -1.70 | 1.22 | 0.42 | -2.12 | 5 | -31.34 | 10/29 |
| vp_trend_wide_stop | val | XAUTUSDT | 29 | 17.2% | -28.088 | -0.969 | -9.674 | 18.414 | 0.63 | 2.21 | -1.63 | 1.36 | 0.28 | -3.15 | 8 | -28.09 | 5/24 |
| vp_trend_wide_stop | full | XAUTUSDT | 68 | 22.1% | -56.683 | -0.834 | -12.199 | 44.483 | 0.65 | 2.12 | -1.67 | 1.27 | 0.36 | -3.15 | 8 | -59.43 | 15/53 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide_stop | dev | BTCUSDT | 50 | 10 | 40 | 26 | 26 | 0 | 14 | **65.0%** | 35.0% | 52.0% | 3.00 |
| vp_trend_wide_stop | val | BTCUSDT | 26 | 7 | 19 | 13 | 13 | 0 | 6 | **68.4%** | 31.6% | 50.0% | 2.38 |
| vp_trend_wide_stop | full | BTCUSDT | 76 | 17 | 59 | 39 | 39 | 0 | 20 | **66.1%** | 33.9% | 51.3% | 2.79 |
| vp_trend_wide_stop | dev | XAUTUSDT | 73 | 23 | 50 | 39 | 39 | 0 | 11 | **78.0%** | 22.0% | 53.4% | 2.36 |
| vp_trend_wide_stop | val | XAUTUSDT | 69 | 24 | 45 | 29 | 29 | 0 | 16 | **64.4%** | 35.6% | 42.0% | 2.34 |
| vp_trend_wide_stop | full | XAUTUSDT | 142 | 47 | 95 | 68 | 68 | 0 | 27 | **71.6%** | 28.4% | 47.9% | 2.35 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_wide_stop | BTCUSDT | trend | 76 | 17 | 20 | 39 | 66.1% | 39 | 35.9% | -19.100 | 1.105 | 20.205 | 0.91 | 0.51 |
| vp_trend_wide_stop | XAUTUSDT | trend | 142 | 47 | 27 | 68 | 71.6% | 68 | 22.1% | -56.683 | -12.199 | 44.483 | 1.27 | 0.36 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 3109, 'rr_net_failed': 2843, 'rr_failed': 2196, 'no_trigger': 1782, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'entry_distance_failed': 1077, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2918, 'rr_net_failed': 2648, 'no_trigger': 1853, 'rr_failed': 1726, 'branch_disabled': 1390, 'entry_distance_failed': 1265, 'regime_ambiguous': 1186, 'no_regime': 944, 'macro_adx_low': 276, 'no_target': 8}}

## Variant `vp_trend_adx22`

H3 — range off; macro ADX >= 22 (stronger trend filter; baseline min 15)

- strategy: `vp_regime`; strategy_hash: `68c7641a340c`

- BTCUSDT [full] decisions=8717 enter=240 timeout=57 busy=70 closed=113 win=31.9% netR=-64.038 grossR=-0.688 feeR=63.350 avgR=-0.567 maxDD=-65.43 TP/SL=36/77
- BTCUSDT [dev] decisions=5664 enter=108 timeout=23 busy=29 closed=56 win=37.5% netR=-25.532 grossR=11.759 feeR=37.291 avgR=-0.456 maxDD=-33.71 TP/SL=21/35
- BTCUSDT [val] decisions=3053 enter=132 timeout=34 busy=41 closed=57 win=26.3% netR=-38.506 grossR=-12.446 feeR=26.060 avgR=-0.676 maxDD=-42.46 TP/SL=15/42
- XAUTUSDT [full] decisions=8717 enter=165 timeout=32 busy=53 closed=80 win=20.0% netR=-77.621 grossR=-9.599 feeR=68.022 avgR=-0.970 maxDD=-80.41 TP/SL=16/64
- XAUTUSDT [dev] decisions=5664 enter=83 timeout=16 busy=27 closed=40 win=25.0% netR=-29.565 grossR=6.560 feeR=36.125 avgR=-0.739 maxDD=-32.36 TP/SL=10/30
- XAUTUSDT [val] decisions=3053 enter=82 timeout=16 busy=26 closed=40 win=15.0% netR=-48.057 grossR=-16.159 feeR=31.898 avgR=-1.201 maxDD=-48.06 TP/SL=6/34

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_adx22 | dev | BTCUSDT | 56 | 37.5% | -25.532 | -0.456 | 11.759 | 37.291 | 0.67 | 1.61 | -1.70 | 0.95 | 0.57 | -2.84 | 6 | -33.71 | 21/35 |
| vp_trend_adx22 | val | BTCUSDT | 57 | 26.3% | -38.506 | -0.676 | -12.446 | 26.060 | 0.46 | 1.41 | -1.42 | 0.99 | 0.35 | -2.06 | 9 | -42.46 | 15/42 |
| vp_trend_adx22 | full | BTCUSDT | 113 | 31.9% | -64.038 | -0.567 | -0.688 | 63.350 | 0.56 | 1.53 | -1.55 | 0.99 | 0.46 | -2.84 | 9 | -65.43 | 36/77 |
| vp_trend_adx22 | dev | XAUTUSDT | 40 | 25.0% | -29.565 | -0.739 | 6.560 | 36.125 | 0.90 | 2.86 | -1.94 | 1.47 | 0.49 | -2.58 | 7 | -32.36 | 10/30 |
| vp_trend_adx22 | val | XAUTUSDT | 40 | 15.0% | -48.057 | -1.201 | -16.159 | 31.898 | 0.80 | 2.10 | -1.78 | 1.18 | 0.21 | -2.36 | 8 | -48.06 | 6/34 |
| vp_trend_adx22 | full | XAUTUSDT | 80 | 20.0% | -77.621 | -0.970 | -9.599 | 68.022 | 0.85 | 2.57 | -1.86 | 1.39 | 0.35 | -2.58 | 12 | -80.41 | 16/64 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_adx22 | dev | BTCUSDT | 108 | 29 | 79 | 56 | 56 | 0 | 23 | **70.9%** | 29.1% | 51.9% | 3.09 |
| vp_trend_adx22 | val | BTCUSDT | 132 | 41 | 91 | 57 | 57 | 0 | 34 | **62.6%** | 37.4% | 43.2% | 2.49 |
| vp_trend_adx22 | full | BTCUSDT | 240 | 70 | 170 | 113 | 113 | 0 | 57 | **66.5%** | 33.5% | 47.1% | 2.79 |
| vp_trend_adx22 | dev | XAUTUSDT | 83 | 27 | 56 | 40 | 40 | 0 | 16 | **71.4%** | 28.6% | 48.2% | 2.52 |
| vp_trend_adx22 | val | XAUTUSDT | 82 | 26 | 56 | 40 | 40 | 0 | 16 | **71.4%** | 28.6% | 48.8% | 2.27 |
| vp_trend_adx22 | full | XAUTUSDT | 165 | 53 | 112 | 80 | 80 | 0 | 32 | **71.4%** | 28.6% | 48.5% | 2.40 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_adx22 | BTCUSDT | trend | 240 | 70 | 57 | 113 | 66.5% | 113 | 31.9% | -64.038 | -0.688 | 63.350 | 0.99 | 0.46 |
| vp_trend_adx22 | XAUTUSDT | trend | 165 | 53 | 32 | 80 | 71.4% | 80 | 20.0% | -77.621 | -9.599 | 68.022 | 1.39 | 0.35 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2459, 'rr_net_failed': 2051, 'no_trigger': 1536, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'macro_adx_low': 1002, 'rr_failed': 958, 'entry_distance_failed': 908, 'no_regime': 900}, 'XAUTUSDT': {'risk_gate': 2472, 'rr_net_failed': 2125, 'no_trigger': 1618, 'branch_disabled': 1390, 'regime_ambiguous': 1186, 'entry_distance_failed': 1095, 'no_regime': 944, 'macro_adx_low': 935, 'rr_failed': 759, 'no_target': 7}}

## Variant `vp_trend_no_bos`

H4 — range off; no BOS trigger (CHoCH or reversal pattern only; BOS may be late/chasing)

- strategy: `vp_regime`; strategy_hash: `1c320895ca53`

- BTCUSDT [full] decisions=8717 enter=230 timeout=57 busy=57 closed=116 win=32.8% netR=-65.264 grossR=2.910 feeR=68.173 avgR=-0.563 maxDD=-66.66 TP/SL=38/78
- BTCUSDT [dev] decisions=5664 enter=116 timeout=27 busy=26 closed=63 win=36.5% netR=-31.740 grossR=11.831 feeR=43.571 avgR=-0.504 maxDD=-38.41 TP/SL=23/40
- BTCUSDT [val] decisions=3053 enter=114 timeout=30 busy=31 closed=53 win=28.3% netR=-33.524 grossR=-8.921 feeR=24.603 avgR=-0.633 maxDD=-39.24 TP/SL=15/38
- XAUTUSDT [full] decisions=8717 enter=166 timeout=37 busy=42 closed=86 win=19.8% netR=-97.361 grossR=-18.159 feeR=79.202 avgR=-1.132 maxDD=-97.36 TP/SL=17/69
- XAUTUSDT [dev] decisions=5664 enter=88 timeout=19 busy=22 closed=47 win=21.3% netR=-51.450 grossR=-5.905 feeR=45.545 avgR=-1.095 maxDD=-51.45 TP/SL=10/37
- XAUTUSDT [val] decisions=3053 enter=78 timeout=18 busy=20 closed=39 win=17.9% netR=-45.910 grossR=-12.254 feeR=33.657 avgR=-1.177 maxDD=-45.91 TP/SL=7/32

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_no_bos | dev | BTCUSDT | 63 | 36.5% | -31.740 | -0.504 | 11.831 | 43.571 | 0.69 | 1.65 | -1.74 | 0.95 | 0.55 | -3.21 | 8 | -38.41 | 23/40 |
| vp_trend_no_bos | val | BTCUSDT | 53 | 28.3% | -33.524 | -0.633 | -8.921 | 24.603 | 0.46 | 1.40 | -1.43 | 0.97 | 0.38 | -2.06 | 9 | -39.24 | 15/38 |
| vp_trend_no_bos | full | BTCUSDT | 116 | 32.8% | -65.264 | -0.563 | 2.910 | 68.173 | 0.59 | 1.55 | -1.59 | 0.97 | 0.47 | -3.21 | 9 | -66.66 | 38/78 |
| vp_trend_no_bos | dev | XAUTUSDT | 47 | 21.3% | -51.450 | -1.095 | -5.905 | 45.545 | 0.97 | 2.32 | -2.02 | 1.15 | 0.31 | -2.66 | 8 | -51.45 | 10/37 |
| vp_trend_no_bos | val | XAUTUSDT | 39 | 17.9% | -45.910 | -1.177 | -12.254 | 33.657 | 0.86 | 1.89 | -1.85 | 1.02 | 0.22 | -3.85 | 8 | -45.91 | 7/32 |
| vp_trend_no_bos | full | XAUTUSDT | 86 | 19.8% | -97.361 | -1.132 | -18.159 | 79.202 | 0.92 | 2.14 | -1.94 | 1.11 | 0.27 | -3.85 | 15 | -97.36 | 17/69 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_no_bos | dev | BTCUSDT | 116 | 26 | 90 | 63 | 63 | 0 | 27 | **70.0%** | 30.0% | 54.3% | 3.11 |
| vp_trend_no_bos | val | BTCUSDT | 114 | 31 | 83 | 53 | 53 | 0 | 30 | **63.9%** | 36.1% | 46.5% | 2.55 |
| vp_trend_no_bos | full | BTCUSDT | 230 | 57 | 173 | 116 | 116 | 0 | 57 | **67.1%** | 32.9% | 50.4% | 2.85 |
| vp_trend_no_bos | dev | XAUTUSDT | 88 | 22 | 66 | 47 | 47 | 0 | 19 | **71.2%** | 28.8% | 53.4% | 2.38 |
| vp_trend_no_bos | val | XAUTUSDT | 78 | 20 | 58 | 40 | 39 | 1 | 18 | **69.0%** | 31.0% | 51.3% | 2.23 |
| vp_trend_no_bos | full | XAUTUSDT | 166 | 42 | 124 | 87 | 86 | 1 | 37 | **70.2%** | 29.8% | 52.4% | 2.31 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_no_bos | BTCUSDT | trend | 230 | 57 | 57 | 116 | 67.1% | 116 | 32.8% | -65.264 | 2.910 | 68.173 | 0.97 | 0.47 |
| vp_trend_no_bos | XAUTUSDT | trend | 166 | 42 | 37 | 87 | 70.2% | 86 | 19.8% | -97.361 | -18.159 | 79.202 | 1.11 | 0.27 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2668, 'rr_net_failed': 2245, 'no_trigger': 2069, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'rr_failed': 1025, 'entry_distance_failed': 979, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2603, 'rr_net_failed': 2268, 'no_trigger': 2144, 'branch_disabled': 1390, 'regime_ambiguous': 1186, 'entry_distance_failed': 1146, 'no_regime': 944, 'rr_failed': 804, 'macro_adx_low': 276, 'no_target': 8}}

## Variant `vp_trend_patterns_only`

H5 — range off; reversal patterns only (no BOS/CHoCH; pure reaction trigger)

- strategy: `vp_regime`; strategy_hash: `e317f6c1a2f8`

- BTCUSDT [full] decisions=8717 enter=221 timeout=55 busy=54 closed=112 win=32.1% netR=-66.840 grossR=-0.148 feeR=66.692 avgR=-0.597 maxDD=-68.24 TP/SL=36/76
- BTCUSDT [dev] decisions=5664 enter=113 timeout=26 busy=25 closed=62 win=35.5% netR=-34.598 grossR=8.368 feeR=42.966 avgR=-0.558 maxDD=-41.27 TP/SL=22/40
- BTCUSDT [val] decisions=3053 enter=108 timeout=29 busy=29 closed=50 win=28.0% netR=-32.242 grossR=-8.516 feeR=23.725 avgR=-0.645 maxDD=-37.96 TP/SL=14/36
- XAUTUSDT [full] decisions=8717 enter=154 timeout=35 busy=38 closed=80 win=20.0% netR=-88.402 grossR=-14.505 feeR=73.897 avgR=-1.105 maxDD=-88.40 TP/SL=16/64
- XAUTUSDT [dev] decisions=5664 enter=80 timeout=18 busy=20 closed=42 win=23.8% netR=-41.435 grossR=-0.271 feeR=41.164 avgR=-0.987 maxDD=-41.44 TP/SL=10/32
- XAUTUSDT [val] decisions=3053 enter=74 timeout=17 busy=18 closed=38 win=15.8% netR=-46.967 grossR=-14.234 feeR=32.733 avgR=-1.236 maxDD=-46.97 TP/SL=6/32

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_trend_patterns_only | dev | BTCUSDT | 62 | 35.5% | -34.598 | -0.558 | 8.368 | 42.966 | 0.69 | 1.60 | -1.74 | 0.92 | 0.50 | -3.21 | 8 | -41.27 | 22/40 |
| vp_trend_patterns_only | val | BTCUSDT | 50 | 28.0% | -32.242 | -0.645 | -8.516 | 23.725 | 0.47 | 1.41 | -1.44 | 0.98 | 0.38 | -2.06 | 9 | -37.96 | 14/36 |
| vp_trend_patterns_only | full | BTCUSDT | 112 | 32.1% | -66.840 | -0.597 | -0.148 | 66.692 | 0.60 | 1.52 | -1.60 | 0.95 | 0.45 | -3.21 | 9 | -68.24 | 36/76 |
| vp_trend_patterns_only | dev | XAUTUSDT | 42 | 23.8% | -41.435 | -0.987 | -0.271 | 41.164 | 0.98 | 2.37 | -2.04 | 1.16 | 0.36 | -2.66 | 7 | -41.44 | 10/32 |
| vp_trend_patterns_only | val | XAUTUSDT | 38 | 15.8% | -46.967 | -1.236 | -14.234 | 32.733 | 0.86 | 2.00 | -1.84 | 1.09 | 0.20 | -3.85 | 8 | -46.97 | 6/32 |
| vp_trend_patterns_only | full | XAUTUSDT | 80 | 20.0% | -88.402 | -1.105 | -14.505 | 73.897 | 0.92 | 2.23 | -1.94 | 1.15 | 0.29 | -3.85 | 14 | -88.40 | 16/64 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_patterns_only | dev | BTCUSDT | 113 | 25 | 88 | 62 | 62 | 0 | 26 | **70.5%** | 29.5% | 54.9% | 3.11 |
| vp_trend_patterns_only | val | BTCUSDT | 108 | 29 | 79 | 50 | 50 | 0 | 29 | **63.3%** | 36.7% | 46.3% | 2.46 |
| vp_trend_patterns_only | full | BTCUSDT | 221 | 54 | 167 | 112 | 112 | 0 | 55 | **67.1%** | 32.9% | 50.7% | 2.82 |
| vp_trend_patterns_only | dev | XAUTUSDT | 80 | 20 | 60 | 42 | 42 | 0 | 18 | **70.0%** | 30.0% | 52.5% | 2.48 |
| vp_trend_patterns_only | val | XAUTUSDT | 74 | 18 | 56 | 39 | 38 | 1 | 17 | **69.6%** | 30.4% | 52.7% | 2.18 |
| vp_trend_patterns_only | full | XAUTUSDT | 154 | 38 | 116 | 81 | 80 | 1 | 35 | **69.8%** | 30.2% | 52.6% | 2.34 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_trend_patterns_only | BTCUSDT | trend | 221 | 54 | 55 | 112 | 67.1% | 112 | 32.1% | -66.840 | -0.148 | 66.692 | 0.95 | 0.45 |
| vp_trend_patterns_only | XAUTUSDT | trend | 154 | 38 | 35 | 81 | 69.8% | 80 | 20.0% | -88.402 | -14.505 | 73.897 | 1.15 | 0.29 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2521, 'no_trigger': 2225, 'rr_net_failed': 2128, 'branch_disabled': 1298, 'regime_ambiguous': 1282, 'rr_failed': 969, 'entry_distance_failed': 917, 'no_regime': 900, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2483, 'no_trigger': 2276, 'rr_net_failed': 2164, 'branch_disabled': 1390, 'regime_ambiguous': 1186, 'entry_distance_failed': 1091, 'no_regime': 944, 'rr_failed': 763, 'macro_adx_low': 276, 'no_target': 8}}

