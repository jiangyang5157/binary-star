# Step4 research run（0 LLM）

> variants=`research/step4/configs/squeeze_baseline.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=13.2s.

## Variant `sq_base`

Squeeze/Donchian breakout — bw_pct<=20 or squeeze state; no macro filter; ATR 1.5 stop; 2R target; market next-open

- strategy: `squeeze_breakout`; strategy_hash: `58b0c6d46059`

- BTCUSDT [full] decisions=8717 enter=91 timeout=0 busy=8 closed=82 win=29.3% netR=-49.681 grossR=-11.521 feeR=38.160 avgR=-0.606 maxDD=-56.18 TP/SL=24/58
- BTCUSDT [dev] decisions=5664 enter=50 timeout=0 busy=5 closed=45 win=28.9% netR=-30.247 grossR=-6.926 feeR=23.322 avgR=-0.672 maxDD=-34.32 TP/SL=13/32
- BTCUSDT [val] decisions=3053 enter=41 timeout=0 busy=3 closed=37 win=29.7% netR=-19.433 grossR=-4.595 feeR=14.838 avgR=-0.525 maxDD=-23.09 TP/SL=11/26
- XAUTUSDT [full] decisions=8717 enter=19 timeout=0 busy=1 closed=18 win=38.9% netR=-7.638 grossR=2.231 feeR=9.870 avgR=-0.424 maxDD=-11.69 TP/SL=7/11
- XAUTUSDT [dev] decisions=5664 enter=7 timeout=0 busy=1 closed=6 win=16.7% netR=-6.633 grossR=-3.152 feeR=3.481 avgR=-1.105 maxDD=-6.63 TP/SL=1/5
- XAUTUSDT [val] decisions=3053 enter=12 timeout=0 busy=0 closed=12 win=50.0% netR=-1.006 grossR=5.384 feeR=6.389 avgR=-0.084 maxDD=-5.06 TP/SL=6/6

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_base | dev | BTCUSDT | 45 | 28.9% | -30.247 | -0.672 | -6.926 | 23.322 | 0.52 | 1.42 | -1.52 | 0.93 | 0.38 | -1.71 | 8 | -34.32 | 13/32 |
| sq_base | val | BTCUSDT | 37 | 29.7% | -19.433 | -0.525 | -4.595 | 14.838 | 0.40 | 1.62 | -1.43 | 1.13 | 0.48 | -1.71 | 7 | -23.09 | 11/26 |
| sq_base | full | BTCUSDT | 82 | 29.3% | -49.681 | -0.606 | -11.521 | 38.160 | 0.47 | 1.52 | -1.48 | 1.02 | 0.42 | -1.71 | 8 | -56.18 | 24/58 |
| sq_base | dev | XAUTUSDT | 6 | 16.7% | -6.633 | -1.105 | -3.152 | 3.481 | 0.58 | 1.24 | -1.57 | 0.79 | 0.16 | -1.65 | 3 | -6.63 | 1/5 |
| sq_base | val | XAUTUSDT | 12 | 50.0% | -1.006 | -0.084 | 5.384 | 6.389 | 0.53 | 1.43 | -1.60 | 0.90 | 0.90 | -1.64 | 2 | -5.06 | 6/6 |
| sq_base | full | XAUTUSDT | 18 | 38.9% | -7.638 | -0.424 | 2.231 | 9.870 | 0.55 | 1.41 | -1.59 | 0.88 | 0.56 | -1.65 | 5 | -11.69 | 7/11 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_base | dev | BTCUSDT | 50 | 5 | 45 | 45 | 45 | 0 | 0 | **100.0%** | 0.0% | 90.0% | 1.00 |
| sq_base | val | BTCUSDT | 41 | 3 | 38 | 38 | 37 | 1 | 0 | **100.0%** | 0.0% | 92.7% | 1.00 |
| sq_base | full | BTCUSDT | 91 | 8 | 83 | 83 | 82 | 1 | 0 | **100.0%** | 0.0% | 91.2% | 1.00 |
| sq_base | dev | XAUTUSDT | 7 | 1 | 6 | 6 | 6 | 0 | 0 | **100.0%** | 0.0% | 85.7% | 1.00 |
| sq_base | val | XAUTUSDT | 12 | 0 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_base | full | XAUTUSDT | 19 | 1 | 18 | 18 | 18 | 0 | 0 | **100.0%** | 0.0% | 94.7% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_base | BTCUSDT | squeeze_breakout | 91 | 8 | 0 | 83 | 100.0% | 82 | 29.3% | -49.681 | -11.521 | 38.160 | 1.02 | 0.42 |
| sq_base | XAUTUSDT | squeeze_breakout | 19 | 1 | 0 | 18 | 100.0% | 18 | 38.9% | -7.638 | 2.231 | 9.870 | 0.88 | 0.56 |

hold reasons（full, top): {'BTCUSDT': {'no_breakout': 7886, 'not_squeeze': 666, 'risk_gate': 74, 'rr_net_failed': 74}, 'XAUTUSDT': {'no_breakout': 7689, 'not_squeeze': 805, 'risk_gate': 204, 'rr_net_failed': 204}}

