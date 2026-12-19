# Step4 research run（0 LLM）

> variants=`research/step4/configs/ema_trend_baseline.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 1396}; read_mode=none; fixed SL/TP; elapsed=0.6s.

## Variant `ema_trend_base`

Simple EMA trend — micro 8x21 cross + macro alignment + price vs EMA55; ATR 1.5 stop; 2R target; market next-open

- strategy: `ema_trend`; strategy_hash: `2b6e04176341`

- XAUTUSDT [full] decisions=1396 enter=42 timeout=0 busy=3 closed=39 win=38.5% netR=-10.517 grossR=4.617 feeR=15.134 avgR=-0.270 maxDD=-15.54 TP/SL=15/24
- XAUTUSDT [dev] decisions=1011 enter=31 timeout=0 busy=2 closed=29 win=37.9% netR=-8.077 grossR=3.016 feeR=11.092 avgR=-0.279 maxDD=-10.05 TP/SL=11/18
- XAUTUSDT [val] decisions=385 enter=11 timeout=0 busy=1 closed=10 win=40.0% netR=-2.440 grossR=1.601 feeR=4.042 avgR=-0.244 maxDD=-6.91 TP/SL=4/6
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=1396 enter=42 timeout=0 busy=3 closed=39 win=38.5% netR=-10.517 grossR=4.617 feeR=15.134 avgR=-0.270 maxDD=-15.54 TP/SL=15/24

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| ema_trend_base | dev | XAUTUSDT | 29 | 37.9% | -8.077 | -0.279 | 3.016 | 11.092 | 0.38 | 1.53 | -1.38 | 1.10 | 0.68 | -1.58 | 5 | -10.05 | 11/18 |
| ema_trend_base | val | XAUTUSDT | 10 | 40.0% | -2.440 | -0.244 | 1.601 | 4.042 | 0.40 | 1.52 | -1.42 | 1.07 | 0.71 | -1.52 | 3 | -6.91 | 4/6 |
| ema_trend_base | full | XAUTUSDT | 39 | 38.5% | -10.517 | -0.270 | 4.617 | 15.134 | 0.39 | 1.52 | -1.39 | 1.10 | 0.68 | -1.58 | 5 | -15.54 | 15/24 |
| ema_trend_base | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| ema_trend_base | new | XAUTUSDT | 39 | 38.5% | -10.517 | -0.270 | 4.617 | 15.134 | 0.39 | 1.52 | -1.39 | 1.10 | 0.68 | -1.58 | 5 | -15.54 | 15/24 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_trend_base | dev | XAUTUSDT | 31 | 2 | 29 | 29 | 29 | 0 | 0 | **100.0%** | 0.0% | 93.5% | 1.00 |
| ema_trend_base | val | XAUTUSDT | 11 | 1 | 10 | 10 | 10 | 0 | 0 | **100.0%** | 0.0% | 90.9% | 1.00 |
| ema_trend_base | full | XAUTUSDT | 42 | 3 | 39 | 39 | 39 | 0 | 0 | **100.0%** | 0.0% | 92.9% | 1.00 |
| ema_trend_base | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| ema_trend_base | new | XAUTUSDT | 42 | 3 | 39 | 39 | 39 | 0 | 0 | **100.0%** | 0.0% | 92.9% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ema_trend_base | XAUTUSDT | ema_trend | 42 | 3 | 0 | 39 | 100.0% | 39 | 38.5% | -10.517 | 4.617 | 15.134 | 1.10 | 0.68 |

hold reasons（full, top): {'XAUTUSDT': {'no_cross': 1178, 'macro_filter': 163, 'risk_gate': 11, 'rr_net_failed': 11, 'trend_ema_filter': 2}}

