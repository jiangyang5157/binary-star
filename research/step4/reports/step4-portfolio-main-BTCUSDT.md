# Step4 portfolio priority arbitration — research（phase 1；0 LLM）

> symbol=BTCUSDT; config=`config/strategy_decision.yaml`; root=`/Users/yangjiang/workspace/binary-star/data`; portfolio={'max_positions': 1, 'selection': 'priority'}; strategies=[('ema_adx_band_btc_v1', 10)]; elapsed=23.6s.

## 规则

- **one symbol one order / one position**；无持仓时按显式 priority（越小越优先）选第一个合法 enter；其余 `suppressed_by_priority`。
- 持仓/挂单期间（含 exit bar 的 ts）所有 enter `suppressed_busy`；只有 owner 管理退出；固定 SL/TP；无 trailing/partial。
- priority 固定写在 symbol 配置；运行中不热改；多个 release 的 decisions 独立生成，再仲裁。

## 1. Portfolio full / dev / val

| split | n | win | net R | gross R | fee R | avg R | avgWin/avgLoss | payoff | PF | worst | maxDD | TP/SL | checks |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|---|
| full | 30 | 63.3% | 19.629 | 26.440 | 6.810 | 0.654 | 1.707 / -1.164 | 1.467 | 2.533 | -1.342 | -2.490 | 19/11 | ✅ |
| dev | 28 | 64.3% | 19.147 | 25.485 | 6.338 | 0.684 | 1.713 / -1.170 | 1.465 | 2.637 | -1.342 | -2.490 | 18/10 | ✅ |
| val | 2 | 50.0% | 0.482 | 0.955 | 0.473 | 0.241 | 1.588 / -1.105 | 1.436 | 1.436 | -1.105 | -1.105 | 1/1 | ✅ |

## 2. 每策略候选/仲裁计数（full）

| release | priority | enter | selected | suppressed_by_priority | suppressed_busy | timeout |
|---|---:|---:|---:|---:|---:|---:|
| ema_adx_band_btc_v1 | 10 | 34 | 30 | 0 | 4 | 0 |

## 3. 单策略对照（full；单独跑）

| release | n | win | net R | PF | worst | maxDD |
|---|---:|---:|---:|---:|---:|---:|
| ema_adx_band_btc_v1 | 30 | 63.3% | 19.629 | 2.533 | -1.342 | -2.490 |

## 4. owner attribution（full）

| release | trades | net R | PF |
|---|---:|---:|---:|
| ema_adx_band_btc_v1 | 30 | 19.629 | 2.533 |

## 5. checks

- full: all pass
- dev: all pass
- val: all pass

## 6. 限制

- Phase 1：research/portfolio simulator；主 strategy_decision stage / live execution / dashboard 尚未接入多策略 stateful 仲裁（stage 对 multi binding 会明确报错，避免只跑 top priority）。
- 单策略对照为独立 `simulate_portfolio` 结果，不等同于组合；组合结果才计入实际 one-position 冲突。
- 当前 main config 每个 symbol 仍只有 1 个 release（BTC 1、XAUT 1）；多策略能力用单元测试合成案例验证；等第二个 release 出现再用 --config 指定多策略 binding。

