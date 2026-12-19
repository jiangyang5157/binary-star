# Step4 research run（0 LLM）

> variants=`research/step4/configs/vp_regime_baseline.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=5.2s.

## Variant `vp_regime_base`

New-root baseline, current vp_regime defaults, read_mode=none

- strategy: `vp_regime`; strategy_hash: `4600a8da95b7`

- XAUTUSDT [full] decisions=12161 enter=294 timeout=56 busy=97 closed=141 win=22.0% netR=-140.335 grossR=-6.584 feeR=133.751 avgR=-0.995 maxDD=-143.81 TP/SL=31/110
- XAUTUSDT [dev] decisions=9092 enter=186 timeout=37 busy=59 closed=90 win=25.6% netR=-74.139 grossR=14.225 feeR=88.363 avgR=-0.824 maxDD=-76.28 TP/SL=23/67
- XAUTUSDT [val] decisions=3069 enter=108 timeout=19 busy=38 closed=51 win=15.7% netR=-66.197 grossR=-20.809 feeR=45.388 avgR=-1.298 maxDD=-67.53 TP/SL=8/43
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=294 timeout=56 busy=97 closed=141 win=22.0% netR=-140.335 grossR=-6.584 feeR=133.751 avgR=-0.995 maxDD=-143.81 TP/SL=31/110

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| vp_regime_base | dev | XAUTUSDT | 90 | 25.6% | -74.139 | -0.824 | 14.225 | 88.363 | 0.98 | 2.65 | -2.02 | 1.32 | 0.45 | -4.36 | 9 | -76.28 | 23/67 |
| vp_regime_base | val | XAUTUSDT | 51 | 15.7% | -66.197 | -1.298 | -20.809 | 45.388 | 0.89 | 1.89 | -1.89 | 1.00 | 0.19 | -3.85 | 13 | -67.53 | 8/43 |
| vp_regime_base | full | XAUTUSDT | 141 | 22.0% | -140.335 | -0.995 | -6.584 | 133.751 | 0.95 | 2.46 | -1.97 | 1.25 | 0.35 | -4.36 | 22 | -143.81 | 31/110 |
| vp_regime_base | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| vp_regime_base | new | XAUTUSDT | 141 | 22.0% | -140.335 | -0.995 | -6.584 | 133.751 | 0.95 | 2.46 | -1.97 | 1.25 | 0.35 | -4.36 | 22 | -143.81 | 31/110 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_regime_base | dev | XAUTUSDT | 186 | 59 | 127 | 90 | 90 | 0 | 37 | **70.9%** | 29.1% | 48.4% | 2.41 |
| vp_regime_base | val | XAUTUSDT | 108 | 38 | 70 | 51 | 51 | 0 | 19 | **72.9%** | 27.1% | 47.2% | 2.08 |
| vp_regime_base | full | XAUTUSDT | 294 | 97 | 197 | 141 | 141 | 0 | 56 | **71.6%** | 28.4% | 48.0% | 2.29 |
| vp_regime_base | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| vp_regime_base | new | XAUTUSDT | 294 | 97 | 197 | 141 | 141 | 0 | 56 | **71.6%** | 28.4% | 48.0% | 2.29 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vp_regime_base | XAUTUSDT | range | 14 | 5 | 1 | 8 | 88.9% | 8 | 0.0% | -20.400 | -8.000 | 12.400 | — | 0.00 |
| vp_regime_base | XAUTUSDT | trend | 280 | 92 | 55 | 133 | 70.7% | 133 | 23.3% | -119.935 | 1.416 | 121.351 | 1.28 | 0.39 |

hold reasons（full, top): {'XAUTUSDT': {'risk_gate': 4014, 'rr_net_failed': 3430, 'no_trigger': 2566, 'entry_distance_failed': 1771, 'regime_ambiguous': 1660, 'not_at_edge': 1314, 'no_regime': 1240, 'rr_failed': 1218, 'outside_va': 611, 'macro_adx_low': 454}}

