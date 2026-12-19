# P0-5 定向网格预研（v2 口径：单仓位 accepted + 3 折 + 成本 + 门禁；只读、0 LLM）

> 生成：2026-12-16T05:00:26+00:00 · data_root=`backtest` · 脚本：`scripts/validate_v2_grid.py`（只读；不写 config/数据/patch 报告）。
> 固定策略逻辑与 exit policy（除候选覆盖）；LLM read = 当前已存 read；rule_momentum = P0-3 的 features 简单规则 read（0 LLM，无图表）。
> 门禁见 `src/pipeline/eval_v2.py`（accepted 总 net>0、train net>0、test>baseline+1R 且 test>0、≥2/3 折 net>0、fills、breakeven fee≥0.0008/边）。**探索性、28 天单样本、多个组合被看过 → 任何 PASS 只能作为「需更多数据验证」候选，不是验收/写回依据。**

## BTCUSDT · read=llm（usable ts=1409）

| 组合 | exit | risk | all closed/net | accepted closed/net | test accepted | folds (accepted) | be fee/边 | fills 总/test | 门禁 | fragile |
|---|---|---|---:|---:|---:|---|---:|---|---|---|
| base | base | base | 126 / -48.94 | 59 / -22.19 | -2.12 | [-11.01, -8.67, -2.51] | None | 59/20 | ❌ test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 单折亏损集中（最低折 -11.01R） |
| loose2 | loose2 | base | 126 / -27.10 | 53 / -0.83 | +1.20 | [-4.67, 3.9, -0.06] | 0.000957 | 53/14 | ❌ folds_positive,accepted_total_positive,train_positive | — |
| r1.5_loose2 | loose2 | r1.5 | 86 / -2.06 | 38 / -1.34 | +0.68 | [-1.87, 1.03, -0.49] | 0.000866 | 38/9 | ❌ folds_positive,accepted_total_positive,train_positive | — |
| r1.75_loose2 | loose2 | r1.75 | 66 / +13.79 | 30 / +2.62 | +0.43 | [-1.54, 4.88, -0.72] | 0.001375 | 30/7 | ❌ folds_positive | 收益靠少数大赢（去掉最大 1–2 笔后转负） |
| r2.0_loose2 | loose2 | r2.0 | 46 / +9.45 | 19 / +1.39 | -1.59 | [-1.67, 5.79, -2.72] | 0.001346 | 19/5 | ❌ test_beats_baseline,test_positive,folds_positive,train_test_not_opposite | 收益靠少数大赢（去掉最大 1–2 笔后转负） |
| r2.25_loose2 | loose2 | r2.25 | 29 / +9.93 | 16 / +1.00 | -0.98 | [-1.8, 4.9, -2.1] | 0.001275 | 16/3 | ❌ test_positive,folds_positive,fills_test,train_test_not_opposite | test fills 少（3 < 5）；收益靠少数大赢（去掉最大 1–2 笔后转负） |
| r1.5_loose2.5 | loose2.5 | r1.5 | 86 / -2.31 | 38 / -1.59 | +0.68 | [-1.87, 0.78, -0.49] | 0.000841 | 38/9 | ❌ folds_positive,accepted_total_positive,train_positive | — |
| r1.75_loose2.5 | loose2.5 | r1.75 | 66 / +13.54 | 30 / +2.37 | +0.43 | [-1.54, 4.63, -0.72] | 0.00134 | 30/7 | ❌ folds_positive | 收益靠少数大赢（去掉最大 1–2 笔后转负） |
| r2.0_loose2.5 | loose2.5 | r2.0 | 46 / +9.20 | 19 / +1.14 | -1.59 | [-1.67, 5.54, -2.72] | 0.001283 | 19/5 | ❌ test_beats_baseline,test_positive,folds_positive,train_test_not_opposite | 收益靠少数大赢（去掉最大 1–2 笔后转负） |
| r2.0_loose3 | loose3 | r2.0 | 46 / +10.26 | 19 / +2.20 | -1.59 | [-1.67, 6.6, -2.72] | 0.001547 | 19/5 | ❌ test_beats_baseline,test_positive,folds_positive,train_test_not_opposite | 收益靠少数大赢（去掉最大 1–2 笔后转负） |
| r1.75_loose2_nopartial | loose2_nopartial | r1.75 | 66 / +15.69 | 30 / +4.51 | +0.43 | [-1.54, 6.77, -0.72] | 0.001647 | 30/7 | ❌ folds_positive | 收益靠少数大赢（去掉最大 1–2 笔后转负） |

## BTCUSDT · read=rule_momentum（usable ts=1409）

| 组合 | exit | risk | all closed/net | accepted closed/net | test accepted | folds (accepted) | be fee/边 | fills 总/test | 门禁 | fragile |
|---|---|---|---:|---:|---:|---|---:|---|---|---|
| base | base | base | 57 / -18.47 | 29 / -14.73 | -5.92 | [-2.58, -6.24, -5.92] | None | 29/12 | ❌ test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 单折亏损集中（最低折 -6.24R） |
| loose2 | loose2 | base | 57 / -1.45 | 26 / -11.44 | -6.44 | [-4.57, -0.43, -6.44] | None | 26/10 | ❌ test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 单折亏损集中（最低折 -6.44R） |
| r1.5_loose2 | loose2 | r1.5 | 41 / +8.02 | 21 / -2.85 | -2.83 | [0.84, -0.86, -2.83] | 0.000524 | 21/8 | ❌ test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 单仓位过滤改变正负号（all vs accepted） |
| r1.75_loose2 | loose2 | r1.75 | 35 / +13.65 | 18 / -0.08 | -0.88 | [-0.1, 0.9, -0.88] | 0.000983 | 18/8 | ❌ test_positive,folds_positive,accepted_total_positive,train_test_not_opposite | 单仓位过滤改变正负号（all vs accepted） |
| r2.0_loose2 | loose2 | r2.0 | 28 / +9.61 | 13 / +1.99 | +0.49 | [-0.25, 1.75, 0.49] | 0.001666 | 13/5 | ❌ fills_total | train fills 少（8 < 10）；收益靠少数大赢（去掉最大 1–2 笔后转负）；accepted fills 少（13 < 15） |
| r2.25_loose2 | loose2 | r2.25 | 21 / +4.24 | 12 / -0.85 | -2.10 | [-0.37, 1.62, -2.1] | 0.000683 | 12/4 | ❌ test_positive,folds_positive,fills_total,fills_test,breakeven_fee,accepted_total_positive,train_test_not_opposite | test fills 少（4 < 5）；train fills 少（8 < 10）；单仓位过滤改变正负号（all vs accepted）；accepted fills 少（12 < 15） |
| r1.5_loose2.5 | loose2.5 | r1.5 | 41 / +7.77 | 21 / -3.10 | -2.83 | [0.84, -1.11, -2.83] | 0.000483 | 21/8 | ❌ test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 单仓位过滤改变正负号（all vs accepted） |
| r1.75_loose2.5 | loose2.5 | r1.75 | 35 / +13.40 | 18 / -0.33 | -0.88 | [-0.1, 0.65, -0.88] | 0.000928 | 18/8 | ❌ test_positive,folds_positive,accepted_total_positive,train_test_not_opposite | 单仓位过滤改变正负号（all vs accepted） |
| r2.0_loose2.5 | loose2.5 | r2.0 | 28 / +9.36 | 13 / +1.74 | +0.49 | [-0.25, 1.5, 0.49] | 0.001582 | 13/5 | ❌ fills_total | train fills 少（8 < 10）；收益靠少数大赢（去掉最大 1–2 笔后转负）；accepted fills 少（13 < 15） |
| r2.0_loose3 | loose3 | r2.0 | 28 / +9.11 | 13 / +1.49 | +0.49 | [-0.25, 1.25, 0.49] | 0.001499 | 13/5 | ❌ fills_total | train fills 少（8 < 10）；收益靠少数大赢（去掉最大 1–2 笔后转负）；accepted fills 少（13 < 15） |
| r1.75_loose2_nopartial | loose2_nopartial | r1.75 | 35 / +15.55 | 18 / +1.82 | -0.88 | [-0.1, 2.8, -0.88] | 0.0014 | 18/8 | ❌ test_positive,folds_positive,train_test_not_opposite | 收益靠少数大赢（去掉最大 1–2 笔后转负） |

## 结论（人工解读）
- 若没有任何组合 PASS：按 kill gate，当前 28 天样本下暂停参数进化；下一步应补 60–90 天多 regime 数据（需 LLM 预算，先问）或改策略逻辑/特征/周期/数据。
- 若有组合 PASS：只能说明「在这 28 天 + 单仓位近似下过门禁」；仍需更多数据/多折 OOS 复核，不可直接写回/上线。
- 本脚本只读；0 LLM；未改任何配置/数据/patch 报告。

