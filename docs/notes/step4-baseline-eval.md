# Step4 vp_regime 0-LLM baseline（一次性离线 eval；0 LLM；不接 workflow/CI）

> 数据根：`/private/tmp/step4_eval_root`；symbols=['BTCUSDT']；decisions=1411；read_mode=none（baseline）；micro=15m；fee=0.001/边；sl_slippage_buffer=10.0（symbol-specific）。

## 口径

- 入场：策略 OrderIntent 的 limit entry；从决策 bar 之后起，pending_timeout_min 内触价成交；未成交→timeout。
- 退出：固定 SL/TP（无 trailing/partial）；同 bar 同时触及 SL/TP 按 **SL first（保守）**；SL 成交价加/减 `sl_slippage_buffer`；TP 按 TP 价；fee=2×taker_fee_rate×entry。
- R = (gross - fee) / (|entry-sl| + sl_slippage_buffer)；单 symbol 一次最多 1 个 pending/open；持仓/挂单期间的新 signal 跳过（`skipped_busy`）。
- 期末未平仓/未成交超时单独计数，不进 closed 统计；仅旧根 `15m_1h`；小样本/no edge 结论。

## 1. 汇总

- decisions：1411；enter signals：93；pending timeout：21；期末未平仓：0；busy 跳过：32
- 已平仓 trades：**40**

| n | win rate | avg R | net R | gross R | fee R | avg win R | avg loss R | max DD | TP/SL |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 40 | 20.0% | -0.794 | -31.745 | -17.1 | 14.7 | 1.504 | -1.368 | -32.48 | 8/32 |

## 2. 按 branch

| branch | decisions | enter signals | closed | win rate | net R | avg R | fee |
|---|---:|---:|---:|---:|---:|---:|---:|
| trend | 831 | 90 | 38 | 21.1% | -28.859 | -0.759 | 13.8 |
| range | 204 | 3 | 2 | 0.0% | -2.886 | -1.443 | 0.9 |
| none | 376 | 0 | 0 | — | — | — | — |

## 3. hold / skip 原因（前 20）

- risk_gate: 434
- rr_net_failed: 342
- no_trigger: 283
- regime_ambiguous: 240
- rr_failed: 206
- entry_distance_failed: 154
- not_at_edge: 153
- no_regime: 136
- outside_va: 46
- macro_adx_low: 26

## 4. 限制

- 单向/单一 15m_1h 旧根；无 walk-forward/参数搜索；仅作为 Step4 baseline，不构成 edge 结论；
- 模拟为固定 SL/TP + limit + 保守 SL-first；无 trailing/partial/资金费/执行滑点（除 sl buffer）；
- 尚未做 read_mode=required A/B；Step3 价值需之后同策略 A/B；
- 若某 branch 无 trades，可能是规则太严或旧样本没有相应 regime；下一轮按 hold 原因/信号数调整参数（先验假设，不按结果过拟合）。


## 5. 第一轮 baseline 迭代（2026-12-19，0 LLM）

- 变更（结构性、先验；不按结果挑参数）：
  1. trend branch 加 `min_entry_distance_atr: 0.25`（limit 不能贴市价立即成交；不追单）；
  2. range branch 的拒绝确认不只靠 patterns，也接受 **Observation-only 的最近 micro bar 触边 + 收盘不反向**（旧 vp_range 的 touch-reject 语义；只读 `timeframes.micro.price`，不读 raw）。
- 结果：1411 observations 重跑 1411 decisions；**90 trend enter / 3 range enter / 40 closed 完全不变**（此前被新过滤的候选本来就通不过 RR/cost gate）；`entry_distance_failed` 112→154；其余同上。**net R 仍 −31.745R、win 20.0%**。
- 结论：这不是“调参数能马上修好”的 baseline；**停止在 40 笔样本上继续调阈值**（避免过拟合）。当前 v0 规则假设在旧 15m_1h 样本上没有 edge；flow/key/risk/模拟器可用。下一步二选一（需 owner 定）：
  A) 先用 **read_mode=required 做小样本 A/B**（现有 93 个 enter 候选；每个候选需 Step3 read，约 20k tokens/次；可先取 20–30 个候选，验证 read 是否有过滤价值；注意 baseline 负期望，A/B 只能看相对改善，不能证明盈利）；
  B) 先重做 **Step4 策略假设/结构**（例如 trend 触发/目标/回补逻辑、range 的 regime 定义、是否用 macro structure/EMA 过滤），再谈 read A/B。
- 我的建议：**先 A（小样本 A/B）**，因为本轮 Step4 的主要目的就是测试 Step3/flow；但把结论限定在“read 是否改善信号质量/过滤亏损单”，不宣称盈利；若 A/B 无改善，再回到 B 重设计假设。
