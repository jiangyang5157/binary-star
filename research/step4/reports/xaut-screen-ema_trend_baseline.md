# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_baseline.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=4.9s.

## Variant `ema_trend_base`

Simple EMA trend — micro 8x21 cross + macro alignment + price vs EMA55; ATR 1.5 stop; 2R target; market next-open

- strategy: `ema_trend`; strategy_hash: `2b6e04176341`

- XAUTUSDT [full] decisions=12161 enter=95 timeout=0 busy=35 closed=60 win=38.3% netR=-25.348 grossR=6.330 feeR=31.678 avgR=-0.422 maxDD=-29.54 TP/SL=23/37
- XAUTUSDT [dev] decisions=9092 enter=61 timeout=0 busy=22 closed=39 win=41.0% netR=-14.477 grossR=7.203 feeR=21.680 avgR=-0.371 maxDD=-18.67 TP/SL=16/23
- XAUTUSDT [val] decisions=3069 enter=34 timeout=0 busy=13 closed=21 win=33.3% netR=-10.871 grossR=-0.873 feeR=9.998 avgR=-0.518 maxDD=-10.87 TP/SL=7/14
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=95 timeout=0 busy=35 closed=60 win=38.3% netR=-25.348 grossR=6.330 feeR=31.678 avgR=-0.422 maxDD=-29.54 TP/SL=23/37

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_trend_base | dev | XAUTUSDT | 39 | 41.0% | -14.477 | -0.371 | 7.203 | 21.680 | 0.56 | 1.33 | -1.55 | 0.86 | 0.59 | -1.66 | 5 | -18.67 | 16/23 |
| ema_trend_base | val | XAUTUSDT | 21 | 33.3% | -10.871 | -0.518 | -0.873 | 9.998 | 0.48 | 1.37 | -1.46 | 0.94 | 0.47 | -1.63 | 5 | -10.87 | 7/14 |
| ema_trend_base | full | XAUTUSDT | 60 | 38.3% | -25.348 | -0.422 | 6.330 | 31.678 | 0.53 | 1.34 | -1.52 | 0.88 | 0.55 | -1.66 | 7 | -29.54 | 23/37 |
| ema_trend_base | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_trend_base | new | XAUTUSDT | 60 | 38.3% | -25.348 | -0.422 | 6.330 | 31.678 | 0.53 | 1.34 | -1.52 | 0.88 | 0.55 | -1.66 | 7 | -29.54 | 23/37 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_trend_base | dev | XAUTUSDT | 61 | 22 | 39 | 39 | 39 | 0 | 0 | **100.0%** | 0.0% | 63.9% | 1.00 |
| ema_trend_base | val | XAUTUSDT | 34 | 13 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 61.8% | 1.00 |
| ema_trend_base | full | XAUTUSDT | 95 | 35 | 60 | 60 | 60 | 0 | 0 | **100.0%** | 0.0% | 63.2% | 1.00 |
| ema_trend_base | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_trend_base | new | XAUTUSDT | 95 | 35 | 60 | 60 | 60 | 0 | 0 | **100.0%** | 0.0% | 63.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_trend_base | XAUTUSDT | ema_trend | 95 | 35 | 0 | 60 | 100.0% | 60 | 38.3% | -25.348 | 6.330 | 31.678 | 0.88 | 0.55 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 9936, 'macro_filter': 1707, 'risk_gate': 406, 'rr_net_failed': 406, 'trend_ema_filter': 17}}

