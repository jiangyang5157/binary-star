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
- not_at_edge: 153
- no_regime: 136
- entry_distance_failed: 112
- outside_va: 46
- macro_adx_low: 26

## 4. 限制

- 单向/单一 15m_1h 旧根；无 walk-forward/参数搜索；仅作为 Step4 baseline，不构成 edge 结论；
- 模拟为固定 SL/TP + limit + 保守 SL-first；无 trailing/partial/资金费/执行滑点（除 sl buffer）；
- 尚未做 read_mode=required A/B；Step3 价值需之后同策略 A/B；
- 若某 branch 无 trades，可能是规则太严或旧样本没有相应 regime；下一轮按 hold 原因/信号数调整参数（先验假设，不按结果过拟合）。

