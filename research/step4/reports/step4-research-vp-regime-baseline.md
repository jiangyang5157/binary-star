# Step4 research run（0 LLM）

> variants=`research/step4/configs/vp_regime_baseline.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=13.4s.

## Variant `vp_regime_base`

New-root baseline, current vp_regime defaults, read_mode=none

- strategy: `vp_regime`; strategy_hash: `4600a8da95b7`

- BTCUSDT [full] decisions=8717 enter=296 timeout=70 busy=85 closed=141 win=28.4% netR=-100.808 grossR=-14.584 feeR=86.224 avgR=-0.715 maxDD=-102.20 TP/SL=40/101
- BTCUSDT [dev] decisions=5664 enter=148 timeout=33 busy=40 closed=75 win=32.0% netR=-52.317 grossR=3.329 feeR=55.646 avgR=-0.698 maxDD=-60.49 TP/SL=24/51
- BTCUSDT [val] decisions=3053 enter=148 timeout=37 busy=45 closed=66 win=24.2% netR=-48.491 grossR=-17.913 feeR=30.578 avgR=-0.735 maxDD=-52.44 TP/SL=16/50
- XAUTUSDT [full] decisions=8717 enter=220 timeout=39 busy=71 closed=109 win=17.4% netR=-131.259 grossR=-28.589 feeR=102.670 avgR=-1.204 maxDD=-131.26 TP/SL=19/90
- XAUTUSDT [dev] decisions=5664 enter=112 timeout=20 busy=33 closed=59 win=20.3% netR=-63.730 grossR=-5.410 feeR=58.319 avgR=-1.080 maxDD=-63.73 TP/SL=12/47
- XAUTUSDT [val] decisions=3053 enter=108 timeout=19 busy=38 closed=50 win=14.0% netR=-67.530 grossR=-23.179 feeR=44.351 avgR=-1.351 maxDD=-67.53 TP/SL=7/43

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_regime_base | dev | BTCUSDT | 75 | 32.0% | -52.317 | -0.698 | 3.329 | 55.646 | 0.74 | 1.66 | -1.81 | 0.92 | 0.43 | -3.22 | 11 | -60.49 | 24/51 |
| vp_regime_base | val | BTCUSDT | 66 | 24.2% | -48.491 | -0.735 | -17.913 | 30.578 | 0.46 | 1.45 | -1.43 | 1.01 | 0.32 | -2.06 | 8 | -52.44 | 16/50 |
| vp_regime_base | full | BTCUSDT | 141 | 28.4% | -100.808 | -0.715 | -14.584 | 86.224 | 0.61 | 1.57 | -1.62 | 0.97 | 0.38 | -3.22 | 11 | -102.20 | 40/101 |
| vp_regime_base | dev | XAUTUSDT | 59 | 20.3% | -63.730 | -1.080 | -5.410 | 58.319 | 0.99 | 2.68 | -2.04 | 1.31 | 0.34 | -4.36 | 9 | -63.73 | 12/47 |
| vp_regime_base | val | XAUTUSDT | 50 | 14.0% | -67.530 | -1.351 | -23.179 | 44.351 | 0.89 | 1.98 | -1.89 | 1.04 | 0.17 | -3.85 | 13 | -67.53 | 7/43 |
| vp_regime_base | full | XAUTUSDT | 109 | 17.4% | -131.259 | -1.204 | -28.589 | 102.670 | 0.94 | 2.42 | -1.97 | 1.23 | 0.26 | -4.36 | 22 | -131.26 | 19/90 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_regime_base | dev | BTCUSDT | 148 | 40 | 108 | 75 | 75 | 0 | 33 | **69.4%** | 30.6% | 50.7% | 2.89 |
| vp_regime_base | val | BTCUSDT | 148 | 45 | 103 | 66 | 66 | 0 | 37 | **64.1%** | 35.9% | 44.6% | 2.55 |
| vp_regime_base | full | BTCUSDT | 296 | 85 | 211 | 141 | 141 | 0 | 70 | **66.8%** | 33.2% | 47.6% | 2.73 |
| vp_regime_base | dev | XAUTUSDT | 112 | 33 | 79 | 59 | 59 | 0 | 20 | **74.7%** | 25.3% | 52.7% | 2.46 |
| vp_regime_base | val | XAUTUSDT | 108 | 38 | 70 | 51 | 50 | 1 | 19 | **72.9%** | 27.1% | 47.2% | 2.10 |
| vp_regime_base | full | XAUTUSDT | 220 | 71 | 149 | 110 | 109 | 1 | 39 | **73.8%** | 26.2% | 50.0% | 2.29 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_regime_base | BTCUSDT | range | 10 | 3 | 1 | 6 | 85.7% | 6 | 0.0% | -11.627 | -6.000 | 5.627 | — | 0.00 |
| vp_regime_base | BTCUSDT | trend | 286 | 82 | 69 | 135 | 66.2% | 135 | 29.6% | -89.182 | -8.584 | 80.598 | 0.98 | 0.41 |
| vp_regime_base | XAUTUSDT | range | 14 | 5 | 1 | 8 | 88.9% | 8 | 0.0% | -20.400 | -8.000 | 12.400 | — | 0.00 |
| vp_regime_base | XAUTUSDT | trend | 206 | 66 | 38 | 102 | 72.9% | 101 | 18.8% | -110.859 | -20.589 | 90.270 | 1.27 | 0.29 |

hold reasons（full, top): {'BTCUSDT': {'risk_gate': 2900, 'rr_net_failed': 2426, 'no_trigger': 1794, 'regime_ambiguous': 1282, 'rr_failed': 1116, 'entry_distance_failed': 1077, 'no_regime': 900, 'not_at_edge': 846, 'outside_va': 429, 'macro_adx_low': 270}, 'XAUTUSDT': {'risk_gate': 2854, 'rr_net_failed': 2457, 'no_trigger': 1861, 'entry_distance_failed': 1265, 'regime_ambiguous': 1186, 'not_at_edge': 1022, 'no_regime': 944, 'rr_failed': 878, 'outside_va': 346, 'macro_adx_low': 276}}

