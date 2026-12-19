# P0-5 v2 评估复核：当前配置 & P1-0b 候选（只读、0 LLM）

> 生成：2026-12-16T05:00:32+00:00 · data_root=`backtest` · 脚本：`scripts/validate_v2_review.py`（只读；不写 patch/config/数据）。
> 评估层 v2（与 `src/pipeline/eval_v2.py` / `patch.py` 同口径）：单仓位 accepted（live loop 近似）；audit 成本口径 fee 0.001/边 + SL buffer；净 R 已含成本；gross R = net + fee_r（≈ 未扣 taker fee、仍含 SL buffer；fee 也影响 breakeven，故近似）；breakeven fee/边 = gross/(2Σentry/risk)；70/30 + 3 折；门禁（全部满足）：test net > baseline test + 1R 且 test net > 0；≥2/3 折 net>0；accepted closed 总≥15/test≥5；breakeven fee ≥0.0008/边；accepted 总 net>0 且 train net>0；train/test 不同时反向。
> 注：baseline = 当前生效配置（`base` 重放；与 v2 audit 总 R 对照见下表）。候选 = 与 P1-0b 相同的 presets（固定当前 LLM read，只改 vp_trend buffer/min_sl_atr/min_rr 与 exit）。**仍为 28 天单样本探索；不构成验收/上线**。

## BTCUSDT（usable ts=1409）

**当前配置 baseline（`base` 重放）**：all closed=126 net=-48.94R；**accepted** orders=108 closed=59（skipped overlap 114 单）net **-22.19R**；gross -0.71R / fee 21.4756R / breakeven None；folds=[-11.01, -8.67, -2.51]。

| 候选 | all closed/net | accepted closed/net | test accepted net | folds (accepted) | breakeven fee/边 | accepted fills 总/test | 门禁 | fragile |
|---|---:|---:|---:|---|---:|---|---|---|
| base | 126 / -48.94 | 59 / -22.19 | -2.12 | [-11.01, -8.67, -2.51] | None | 59/20 | ❌ test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 单折亏损集中（最低折 -11.01R） |
| loose_exit_2_2_2 | 126 / -27.10 | 53 / -0.83 | +1.20 | [-4.67, 3.9, -0.06] | 0.000957 | 53/14 | ❌ folds_positive,accepted_total_positive,train_positive | — |
| risk1.5x | 86 / -18.69 | 38 / -7.26 | -1.11 | [-6.37, 0.82, -1.71] | 0.000264 | 38/10 | ❌ test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 单折亏损集中（最低折 -6.37R） |
| risk2.0x | 46 / -7.92 | 19 / -4.53 | -1.85 | [-3.29, 1.74, -2.98] | None | 19/5 | ❌ test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | — |
| risk1.5x_minrr1.5 | 29 / -5.61 | 18 / -6.36 | -1.87 | [-4.3, 0.41, -2.46] | None | 18/4 | ❌ test_beats_baseline,test_positive,folds_positive,fills_test,breakeven_fee,accepted_total_positive,train_positive | test fills 少（4 < 5） |
| risk2.0x_minrr2.0 | 8 / -4.66 | 6 / -1.83 | -0.86 | [0, 0.17, -1.99] | None | 6/2 | ❌ test_positive,folds_positive,fills_total,fills_test,breakeven_fee,accepted_total_positive,train_positive | test fills 少（2 < 5）；train fills 少（4 < 10）；accepted fills 少（6 < 15） |
| risk1.5x_loose_exit | 86 / -2.06 | 38 / -1.34 | +0.68 | [-1.87, 1.03, -0.49] | 0.000866 | 38/9 | ❌ folds_positive,accepted_total_positive,train_positive | — |
| risk2.0x_loose_exit | 46 / +9.45 | 19 / +1.39 | -1.59 | [-1.67, 5.79, -2.72] | 0.001346 | 19/5 | ❌ test_beats_baseline,test_positive,folds_positive,train_test_not_opposite | 收益靠少数大赢（去掉最大 1–2 笔后转负） |
| risk2.0x_minrr2_loose_exit | 8 / -3.32 | 6 / -0.49 | -2.39 | [0, 3.04, -3.52] | 0.000668 | 6/2 | ❌ test_beats_baseline,test_positive,folds_positive,fills_total,fills_test,breakeven_fee,accepted_total_positive,train_test_not_opposite | test fills 少（2 < 5）；train fills 少（4 < 10）；accepted fills 少（6 < 15） |

候选说明：
- `base`：当前生效配置（应复现 P0-1 live R）
- `loose_exit_2_2_2`：只放宽 exit：BE 2.0 / trail.start 2.0 / trail.dist 2.0
- `risk1.5x`：trend 止损缓冲×1.5、min_sl_atr 1.0（overrides={'structural_buffer_atr': 1.875, 'min_sl_atr': 1.0}）
- `risk2.0x`：trend 止损缓冲×2.0、min_sl_atr 1.0（overrides={'structural_buffer_atr': 2.5, 'min_sl_atr': 1.0}）
- `risk1.5x_minrr1.5`：×1.5 + min_rr≥1.5（overrides={'structural_buffer_atr': 1.875, 'min_sl_atr': 1.0, 'min_rr': 1.5}）
- `risk2.0x_minrr2.0`：×2.0 + min_rr≥2.0（overrides={'structural_buffer_atr': 2.5, 'min_sl_atr': 1.0, 'min_rr': 2.0}）
- `risk1.5x_loose_exit`：×1.5 + 放宽 exit（overrides={'structural_buffer_atr': 1.875, 'min_sl_atr': 1.0}）
- `risk2.0x_loose_exit`：×2.0 + 放宽 exit（overrides={'structural_buffer_atr': 2.5, 'min_sl_atr': 1.0}）
- `risk2.0x_minrr2_loose_exit`：×2.0 + min_rr≥2 + 放宽 exit（overrides={'structural_buffer_atr': 2.5, 'min_sl_atr': 1.0, 'min_rr': 2.0}）

## XAUTUSDT（usable ts=1409）

**当前配置 baseline（`base` 重放）**：all closed=23 net=-19.00R；**accepted** orders=21 closed=13（skipped overlap 19 单）net **-11.04R**；gross +0.71R / fee 11.7537R / breakeven 6.1e-05；folds=[-0.5, -5.6, -4.94]。

| 候选 | all closed/net | accepted closed/net | test accepted net | folds (accepted) | breakeven fee/边 | accepted fills 总/test | 门禁 | fragile |
|---|---:|---:|---:|---|---:|---|---|---|
| base | 23 / -19.00 | 13 / -11.04 | -3.26 | [-0.5, -5.6, -4.94] | 6.1e-05 | 13/2 | ❌ test_beats_baseline,test_positive,folds_positive,fills_total,fills_test,breakeven_fee,accepted_total_positive,train_positive | test fills 少（2 < 5）；单折亏损集中（最低折 -5.60R）；accepted fills 少（13 < 15） |
| loose_exit_2_2_2 | 23 / -18.30 | 12 / -4.96 | -3.26 | [1.22, -2.92, -3.26] | 0.000418 | 12/2 | ❌ test_beats_baseline,test_positive,folds_positive,fills_total,fills_test,breakeven_fee,accepted_total_positive,train_positive | test fills 少（2 < 5）；accepted fills 少（12 < 15） |
| risk1.5x | 9 / -2.36 | 6 / +1.13 | 0 | [1.58, -0.45, 0] | 0.001349 | 6/0 | ❌ test_positive,folds_positive,fills_total,fills_test | test fills 少（0 < 5）；train fills 少（6 < 10）；收益靠少数大赢（去掉最大 1–2 笔后转负）；单仓位过滤改变正负号（all vs accepted）；accepted fills 少（6 < 15） |
| risk2.0x | 5 / +0.33 | 3 / +2.07 | 0 | [-0.06, 2.14, 0] | 0.002219 | 3/0 | ❌ test_positive,folds_positive,fills_total,fills_test | test fills 少（0 < 5）；train fills 少（3 < 10）；收益靠少数大赢（去掉最大 1–2 笔后转负）；accepted fills 少（3 < 15） |
| risk1.5x_minrr1.5 | 5 / +0.40 | 3 / +2.97 | 0 | [0.65, 2.31, 0] | 0.002427 | 3/0 | ❌ test_positive,fills_total,fills_test | test fills 少（0 < 5）；train fills 少（3 < 10）；accepted fills 少（3 < 15） |
| risk2.0x_minrr2.0 | 3 / -0.73 | 3 / -0.73 | 0 | [-1.53, 1.02, -0.22] | 0.000725 | 3/0 | ❌ test_positive,folds_positive,fills_total,fills_test,breakeven_fee,accepted_total_positive,train_positive | test fills 少（0 < 5）；train fills 少（3 < 10）；accepted fills 少（3 < 15） |
| risk1.5x_loose_exit | 9 / -0.41 | 6 / +2.95 | 0 | [1.58, 1.37, 0] | 0.001911 | 6/0 | ❌ test_positive,fills_total,fills_test | test fills 少（0 < 5）；train fills 少（6 < 10）；收益靠少数大赢（去掉最大 1–2 笔后转负）；单仓位过滤改变正负号（all vs accepted）；accepted fills 少（6 < 15） |
| risk2.0x_loose_exit | 5 / +0.99 | 3 / +2.44 | 0 | [-1.52, 3.96, 0] | 0.002433 | 3/0 | ❌ test_positive,folds_positive,fills_total,fills_test | test fills 少（0 < 5）；train fills 少（3 < 10）；收益靠少数大赢（去掉最大 1–2 笔后转负）；accepted fills 少（3 < 15） |
| risk2.0x_minrr2_loose_exit | 3 / +1.39 | 3 / +1.39 | 0 | [-1.53, 2.83, 0.08] | 0.001524 | 3/0 | ❌ test_positive,fills_total,fills_test | test fills 少（0 < 5）；train fills 少（3 < 10）；收益靠少数大赢（去掉最大 1–2 笔后转负）；accepted fills 少（3 < 15） |

候选说明：
- `base`：当前生效配置（应复现 P0-1 live R）
- `loose_exit_2_2_2`：只放宽 exit：BE 2.0 / trail.start 2.0 / trail.dist 2.0
- `risk1.5x`：trend 止损缓冲×1.5、min_sl_atr 1.0（overrides={'structural_buffer_atr': 3.0, 'min_sl_atr': 1.0}）
- `risk2.0x`：trend 止损缓冲×2.0、min_sl_atr 1.0（overrides={'structural_buffer_atr': 4.0, 'min_sl_atr': 1.0}）
- `risk1.5x_minrr1.5`：×1.5 + min_rr≥1.5（overrides={'structural_buffer_atr': 3.0, 'min_sl_atr': 1.0, 'min_rr': 1.5}）
- `risk2.0x_minrr2.0`：×2.0 + min_rr≥2.0（overrides={'structural_buffer_atr': 4.0, 'min_sl_atr': 1.0, 'min_rr': 2.0}）
- `risk1.5x_loose_exit`：×1.5 + 放宽 exit（overrides={'structural_buffer_atr': 3.0, 'min_sl_atr': 1.0}）
- `risk2.0x_loose_exit`：×2.0 + 放宽 exit（overrides={'structural_buffer_atr': 4.0, 'min_sl_atr': 1.0}）
- `risk2.0x_minrr2_loose_exit`：×2.0 + min_rr≥2 + 放宽 exit（overrides={'structural_buffer_atr': 4.0, 'min_sl_atr': 1.0, 'min_rr': 2.0}）

## 结论（人工解读）
- 先看 `base`：accepted（单仓位）比 all 少约一半订单/费用，但仍为负 → 当前配置在 v2 口径下不过门禁（test net、breakeven fee、folds 等不达标）。
- 看 `risk2.0x_loose_exit` 等候选：若 `门禁=✅ PASS`，也只是**28 天单样本通过**；按 kill/验证流程下一步应补 60–90 天多 regime 数据（需 LLM 预算，先问）或至少更细 walk-forward 后再谈 dry-run；**不能直接写回/上线**。
- 若所有候选都失败：按 kill gate 暂停参数进化，转策略逻辑/特征/周期/数据（或停）。
- 本脚本只读，未改 config/数据/patch 报告；0 LLM。

