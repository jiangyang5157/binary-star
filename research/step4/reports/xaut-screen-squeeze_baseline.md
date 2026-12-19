# Step4 research run（0 LLM）

> variants=`research/step4/configs/squeeze_baseline.yaml`; split dev ts<1792108800000 / val ts≥1792108800000; symbols=['XAUTUSDT']; observations={'XAUTUSDT': 12161}; read_mode=none; fixed SL/TP; elapsed=5.1s.

## Variant `sq_base`

Squeeze/Donchian breakout — bw_pct<=20 or squeeze state; no macro filter; ATR 1.5 stop; 2R target; market next-open

- strategy: `squeeze_breakout`; strategy_hash: `58b0c6d46059`

- XAUTUSDT [full] decisions=12161 enter=26 timeout=0 busy=1 closed=25 win=48.0% netR=-4.154 grossR=9.513 feeR=13.667 avgR=-0.166 maxDD=-11.69 TP/SL=12/13
- XAUTUSDT [dev] decisions=9092 enter=14 timeout=0 busy=1 closed=13 win=46.2% netR=-3.149 grossR=4.129 feeR=7.278 avgR=-0.242 maxDD=-6.63 TP/SL=6/7
- XAUTUSDT [val] decisions=3069 enter=12 timeout=0 busy=0 closed=12 win=50.0% netR=-1.006 grossR=5.384 feeR=6.389 avgR=-0.084 maxDD=-5.06 TP/SL=6/6
- XAUTUSDT [old] decisions=0 enter=0 timeout=0 busy=0 closed=0 win=— netR=0.000 grossR=0.000 feeR=0.000 avgR=0.000 maxDD=0.00 TP/SL=0/0
- XAUTUSDT [new] decisions=12161 enter=26 timeout=0 busy=1 closed=25 win=48.0% netR=-4.154 grossR=9.513 feeR=13.667 avgR=-0.166 maxDD=-11.69 TP/SL=12/13

> 主指标：**net R / avg R（expectancy）/ payoff / profit factor / maxDD / 尾部**；win rate 只是诊断（低胜率 + 高 payoff 可以更好）。

| variant | split | symbol | n | win(诊断) | **net R** | avg R | gross R | fee R | feeR/trade | avgWinR | avgLossR | **payoff** | **PF(net)** | worst R | maxConsecLoss | maxDD | TP/SL |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| sq_base | dev | XAUTUSDT | 13 | 46.2% | -3.149 | -0.242 | 4.129 | 7.278 | 0.56 | 1.28 | -1.55 | 0.83 | 0.71 | -1.65 | 3 | -6.63 | 6/7 |
| sq_base | val | XAUTUSDT | 12 | 50.0% | -1.006 | -0.084 | 5.384 | 6.389 | 0.53 | 1.43 | -1.60 | 0.90 | 0.90 | -1.64 | 2 | -5.06 | 6/6 |
| sq_base | full | XAUTUSDT | 25 | 48.0% | -4.154 | -0.166 | 9.513 | 13.667 | 0.55 | 1.36 | -1.57 | 0.86 | 0.80 | -1.65 | 5 | -11.69 | 12/13 |
| sq_base | old | XAUTUSDT | 0 | — | 0.000 | 0.000 | 0.000 | 0.000 | — | — | — | — | — | — | 0 | 0.00 | 0/0 |
| sq_base | new | XAUTUSDT | 25 | 48.0% | -4.154 | -0.166 | 9.513 | 13.667 | 0.55 | 1.36 | -1.57 | 0.86 | 0.80 | -1.65 | 5 | -11.69 | 12/13 |

### 订单/入场质量（fillability；**与 P&L 独立评价**）

> 订单能入场也是质量：`enter` 信号 → `busy`（仓位已占用跳过）→ `active=enter-busy`（真正参与入场判定）→ `filled`（成交=closed+open_end）→ `fill_rate=filled/active`；`timeout` 未成交；`signal_fill_rate=filled/enter`（含 busy 稀释）。**未成交不是亏损，但没有验证机会**；limit 低 fill 的策略/分支不能因少数成交就下结论。

| variant | split | symbol | enter | busy | active | filled | closed | open_end | timeout | **fill rate** | timeout rate | signal fill rate | avg fill wait bars |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_base | dev | XAUTUSDT | 14 | 1 | 13 | 13 | 13 | 0 | 0 | **100.0%** | 0.0% | 92.9% | 1.00 |
| sq_base | val | XAUTUSDT | 12 | 0 | 12 | 12 | 12 | 0 | 0 | **100.0%** | 0.0% | 100.0% | 1.00 |
| sq_base | full | XAUTUSDT | 26 | 1 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 96.2% | 1.00 |
| sq_base | old | XAUTUSDT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **—** | — | — | — |
| sq_base | new | XAUTUSDT | 26 | 1 | 25 | 25 | 25 | 0 | 0 | **100.0%** | 0.0% | 96.2% | 1.00 |

### Branch（full；含订单/入场）

| variant | symbol | branch | enter | busy | timeout | filled | fill rate | closed | win | net R | gross R | fee R | payoff | PF |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sq_base | XAUTUSDT | squeeze_breakout | 26 | 1 | 0 | 25 | 100.0% | 25 | 48.0% | -4.154 | 9.513 | 13.667 | 0.86 | 0.80 |

hold reasons（full, top): {'XAUTUSDT': {'no_breakout': 10686, 'not_squeeze': 1161, 'risk_gate': 288, 'rr_net_failed': 288}}

