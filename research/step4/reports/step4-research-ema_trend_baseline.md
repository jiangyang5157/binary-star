# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_baseline.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['BTCUSDT', 'XAUTUSDT']; observations={'BTCUSDT': 8717, 'XAUTUSDT': 8717}; read_mode=none; fixed SL/TP; elapsed=13.7s.

## Variant `ema_trend_base`

Simple EMA trend — micro 8x21 cross + macro alignment + price vs EMA55; ATR 1.5 stop; 2R target; market next-open

- strategy: `ema_trend`; strategy_hash: `2b6e04176341`

- BTCUSDT [full] decisions=8717 enter=236 timeout=0 busy=113 closed=123 win=35.8% netR=-46.141 grossR=6.284 feeR=52.425 avgR=-0.375 maxDD=-54.11 TP/SL=44/79
- BTCUSDT [dev] decisions=5664 enter=124 timeout=0 busy=54 closed=70 win=35.7% netR=-29.868 grossR=3.299 feeR=33.166 avgR=-0.427 maxDD=-35.39 TP/SL=25/45
- BTCUSDT [val] decisions=3053 enter=112 timeout=0 busy=59 closed=53 win=35.8% netR=-16.273 grossR=2.986 feeR=19.258 avgR=-0.307 maxDD=-26.77 TP/SL=19/34
- XAUTUSDT [full] decisions=8717 enter=70 timeout=0 busy=27 closed=43 win=32.6% netR=-24.986 grossR=-2.501 feeR=22.485 avgR=-0.581 maxDD=-24.99 TP/SL=14/29
- XAUTUSDT [dev] decisions=5664 enter=36 timeout=0 busy=14 closed=22 win=31.8% netR=-14.114 grossR=-1.627 feeR=12.487 avgR=-0.642 maxDD=-14.11 TP/SL=7/15
- XAUTUSDT [val] decisions=3053 enter=34 timeout=0 busy=13 closed=21 win=33.3% netR=-10.871 grossR=-0.873 feeR=9.998 avgR=-0.518 maxDD=-10.87 TP/SL=7/14

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_trend_base | dev | BTCUSDT | 70 | 35.7% | -29.868 | -0.427 | 3.299 | 33.166 | 0.47 | 1.45 | -1.47 | 0.99 | 0.55 | -1.69 | 11 | -35.39 | 25/45 |
| ema_trend_base | val | BTCUSDT | 53 | 35.8% | -16.273 | -0.307 | 2.986 | 19.258 | 0.36 | 1.61 | -1.38 | 1.17 | 0.65 | -1.65 | 6 | -26.77 | 19/34 |
| ema_trend_base | full | BTCUSDT | 123 | 35.8% | -46.141 | -0.375 | 6.284 | 52.425 | 0.43 | 1.52 | -1.43 | 1.06 | 0.59 | -1.69 | 11 | -54.11 | 44/79 |
| ema_trend_base | dev | XAUTUSDT | 22 | 31.8% | -14.114 | -0.642 | -1.627 | 12.487 | 0.57 | 1.35 | -1.57 | 0.86 | 0.40 | -1.65 | 5 | -14.11 | 7/15 |
| ema_trend_base | val | XAUTUSDT | 21 | 33.3% | -10.871 | -0.518 | -0.873 | 9.998 | 0.48 | 1.37 | -1.46 | 0.94 | 0.47 | -1.63 | 5 | -10.87 | 7/14 |
| ema_trend_base | full | XAUTUSDT | 43 | 32.6% | -24.986 | -0.581 | -2.501 | 22.485 | 0.52 | 1.36 | -1.52 | 0.90 | 0.43 | -1.65 | 7 | -24.99 | 14/29 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_trend_base | dev | BTCUSDT | 124 | 54 | 70 | 70 | 70 | 0 | 0 | **100.0%** | 0.0% | 56.5% | 1.00 |
| ema_trend_base | val | BTCUSDT | 112 | 59 | 53 | 53 | 53 | 0 | 0 | **100.0%** | 0.0% | 47.3% | 1.00 |
| ema_trend_base | full | BTCUSDT | 236 | 113 | 123 | 123 | 123 | 0 | 0 | **100.0%** | 0.0% | 52.1% | 1.00 |
| ema_trend_base | dev | XAUTUSDT | 36 | 14 | 22 | 22 | 22 | 0 | 0 | **100.0%** | 0.0% | 61.1% | 1.00 |
| ema_trend_base | val | XAUTUSDT | 34 | 13 | 21 | 21 | 21 | 0 | 0 | **100.0%** | 0.0% | 61.8% | 1.00 |
| ema_trend_base | full | XAUTUSDT | 70 | 27 | 43 | 43 | 43 | 0 | 0 | **100.0%** | 0.0% | 61.4% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_trend_base | BTCUSDT | ema_trend | 236 | 113 | 0 | 123 | 100.0% | 123 | 35.8% | -46.141 | 6.284 | 52.425 | 1.06 | 0.59 |
| ema_trend_base | XAUTUSDT | ema_trend | 70 | 27 | 0 | 43 | 100.0% | 43 | 32.6% | -24.986 | -2.501 | 22.485 | 0.90 | 0.43 |

hold reasons（full, top): {'BTCUSDT': {'no_cross': 7120, 'macro_filter': 1244, 'risk_gate': 105, 'rr_net_failed': 105, 'trend_ema_filter': 12}, 'XAUTUSDT': {'no_cross': 7091, 'macro_filter': 1228, 'risk_gate': 315, 'rr_net_failed': 315, 'trend_ema_filter': 13}}

