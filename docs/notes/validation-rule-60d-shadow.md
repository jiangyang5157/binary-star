# rule-read × 回填数据评估（0 LLM；只读 shadow/数据根）

> 生成：2026-12-16T05:25:13+00:00 · symbol=BTCUSDT · 区间 2026-10-16T08:00:00+00:00 .. 2026-12-15T08:00:00+00:00 · usable ts=2881
> 数据：Binance Vision 归档回填 raw/derived + feature 构建（0 LLM）；read = `rule_momentum`（features 合成，0 LLM）；策略/exit 按候选覆盖；成本口径 fee 0.001/边 + SL buffer；v2 评估（单仓位 accepted + 3/6 折 + 周窗 + bootstrap + 门禁）。
> **探索性**：只回填/评估，未写入主数据根、未写 read/decision/audit、未调用 LLM；任何 PASS 仍需确认/更严格 OOS。

| 候选 | accepted net | test | 3 折 | 4 周窗 | 6 折 | accepted fills 总/test | be fee/边 | 门禁 | bootstrap CI · P(>0) | fragile |
|---|---:|---:|---|---|---|---:|---:|---|---|---|
| rule:base | -29.80 | -10.57 | [-12.2, -5.44, -12.15] | [-8.56, -6.51, -7.29, -7.45] | [-6.58, -5.62, -2.86, -2.58, -6.24, -5.92] | 52/22 | 3.4e-05 | — | [-43.88, -15.47] · 0.0 | 单折亏损集中（最低折 -12.20R） |
| rule:loose2 | -31.16 | -5.29 | [-16.06, -8.23, -6.87] | [-9.63, -10.09, -7.77, -3.67] | [-6.2, -9.85, -3.66, -4.57, -0.43, -6.44] | 47/20 | None | ❌ test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-50.91, -10.35] · 0.002 | 单折亏损集中（最低折 -16.06R） |
| rule:r1.5_loose2 | -16.52 | -2.30 | [-11.53, -1.3, -3.69] | [-6.25, -7.42, -3.83, 0.98] | [-5.33, -6.2, -2.14, 0.84, -0.86, -2.83] | 38/17 | 5e-05 | ❌ test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-33.33, +1.35] · 0.033 | 单折亏损集中（最低折 -11.53R） |
| rule:r1.75_loose2 | -13.51 | +1.35 | [-11.31, -2.22, 0.02] | [-6.35, -7.07, -3.3, 3.22] | [-4.83, -6.48, -2.12, -0.1, 0.9, -0.88] | 34/15 | 4.9e-05 | ❌ folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-28.98, +2.77] · 0.049 | 单折亏损集中（最低折 -11.31R） |
| rule:r1.75_loose2_nopartial | -12.36 | +3.25 | [-12.06, -2.22, 1.91] | [-7.1, -7.07, -3.3, 5.12] | [-5.57, -6.48, -2.12, -0.1, 2.8, -0.88] | 34/15 | 0.00013 | ❌ folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-29.11, +6.78] · 0.088 | 单折亏损集中（最低折 -12.06R） |
| rule:r2.0_loose2 | -9.30 | +3.53 | [-8.77, -2.77, 2.24] | [-5.66, -5.63, -3.43, 5.42] | [-4.2, -4.57, -2.52, -0.25, 1.75, 0.49] | 25/10 | 4.7e-05 | ❌ folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-23.85, +5.85] · 0.108 | 单折亏损集中（最低折 -8.77R） |
| rule:r2.0_loose2.5 | -9.55 | +3.28 | [-8.77, -2.77, 1.99] | [-5.66, -5.63, -3.43, 5.17] | [-4.2, -4.57, -2.52, -0.25, 1.5, 0.49] | 25/10 | 2.1e-05 | ❌ folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-23.90, +5.29] · 0.097 | 单折亏损集中（最低折 -8.77R） |
| rule:r2.0_loose3 | -9.80 | +3.03 | [-8.77, -2.77, 1.74] | [-5.66, -5.63, -3.43, 4.92] | [-4.2, -4.57, -2.52, -0.25, 1.25, 0.49] | 25/10 | None | ❌ folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-23.98, +4.53] · 0.088 | 单折亏损集中（最低折 -8.77R） |

## 结论
- 看 accepted net / test / 4 周窗 / 6 折 / bootstrap：若扩展样本后仍无稳健正期望 → 参数/exit 仍非解，需回到策略逻辑/特征/周期/数据源；
- 若某候选在 60d 上稳健过门禁 → 仍须独立 OOS/更长样本 + dry-run 才谈上线。

