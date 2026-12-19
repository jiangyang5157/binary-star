# Step4 portfolio priority arbitration — research（phase 1；0 LLM）

> symbol=XAUTUSDT; config=`config/strategy_decision.yaml`; root=`/Users/yangjiang/workspace/binary-star/data`; portfolio={'max_positions': 1, 'selection': 'priority'}; strategies=[('ema_macro_trend_xaut_v1', 10)]; elapsed=5.6s.

## 规则

- **one symbol one order / one position**；无持仓时按显式 priority（越小越优先）选第一个合法 enter；其余 `suppressed_by_priority`。
- 持仓/挂单期间（含 exit bar 的 ts）所有 enter `suppressed_busy`；只有 owner 管理退出；固定 SL/TP；无 trailing/partial。
- priority 固定写在 symbol 配置；运行中不热改；多个 release 的 decisions 独立生成，再仲裁。

## 1. Portfolio full / dev / val

| split | n | win | net R | gross R | fee R | avg R | avgWin/avgLoss | payoff | PF | worst | maxDD | TP/SL | checks |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|---|
| full | 55 | 54.5% | 13.917 | 33.438 | 19.521 | 0.253 | 1.600 / -1.364 | 1.174 | 1.408 | -1.937 | -6.862 | 30/25 | ✅ |
| dev | 42 | 54.8% | 9.801 | 25.432 | 15.631 | 0.233 | 1.551 / -1.362 | 1.139 | 1.379 | -1.937 | -6.862 | 23/19 | ✅ |
| val | 13 | 53.8% | 4.116 | 8.006 | 3.890 | 0.317 | 1.763 / -1.371 | 1.286 | 1.501 | -1.758 | -3.211 | 7/6 | ✅ |

## 2. 每策略候选/仲裁计数（full）

| release | priority | enter | selected | suppressed_by_priority | suppressed_busy | timeout |
|---|---:|---:|---:|---:|---:|---:|
| ema_macro_trend_xaut_v1 | 10 | 132 | 56 | 0 | 76 | 0 |

## 3. 单策略对照（full；单独跑）

| release | n | win | net R | PF | worst | maxDD |
|---|---:|---:|---:|---:|---:|---:|
| ema_macro_trend_xaut_v1 | 55 | 54.5% | 13.917 | 1.408 | -1.937 | -6.862 |

## 4. owner attribution（full）

| release | trades | net R | PF |
|---|---:|---:|---:|
| ema_macro_trend_xaut_v1 | 55 | 13.917 | 1.408 |

## 5. checks

- full: all pass
- dev: all pass
- val: all pass

## 6. 限制

- Phase 1：research/portfolio simulator；主 strategy_decision stage / live execution / dashboard 尚未接入多策略 stateful 仲裁（stage 对 multi binding 会明确报错，避免只跑 top priority）。
- 单策略对照为独立 `simulate_portfolio` 结果，不等同于组合；组合结果才计入实际 one-position 冲突。
- 当前 main config 每个 symbol 仍只有 1 个 release（BTC 1、XAUT 1）；多策略能力用单元测试合成案例验证；等第二个 release 出现再用 --config 指定多策略 binding。

