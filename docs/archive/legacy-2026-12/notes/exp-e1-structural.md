# E1 结构维度筛选（BTC 60d shadow，rule-read，0 LLM）

> 生成：2026-12-16T10:17:00+00:00 · ts=2881 · 预注册 10 个结构候选（不是全网格）；成本 fee 0.001/边 + SL buffer；accepted 单仓位；门禁=v2。

| 候选 | 说明 | accepted closed/net | test | 3 折 | 4 周窗 | 6 折 | be fee/边 | gate | bootstrap CI·P(>0) |
|---|---|---:|---:|---|---|---|---:|---|---|
| base | 当前生效配置（BTC） | 52 / -29.80 | -10.57 | [-12.2, -5.44, -12.15] | [-8.56, -6.51, -7.29, -7.45] | [-6.58, -5.62, -2.86, -2.58, -6.24, -5.92] | 3.4e-05 | — | [-44.30,-16.22]·0.0 |
| target_macro | TP 改为 macro 大目标（高 RR/低胜率） | 94 / -55.13 | -19.16 | [-27.45, -3.09, -24.59] | [-18.01, -9.0, -13.45, -14.67] | [-12.28, -15.16, 0.44, -3.53, -12.57, -12.03] | None | ❌ test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-71.49,-37.75]·0.0 |
| max_entry_1.0 | 限价单必须离现价 ≤1 ATR（更严格回踩） | 44 / -19.28 | -6.77 | [-10.85, -1.66, -6.77] | [-6.22, -4.58, -5.04, -3.44] | [-6.22, -4.62, 0.05, -1.71, -3.95, -2.82] | 0.000201 | ❌ test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-31.68,-6.59]·0.0 |
| max_entry_1.5 | ≤1.5 ATR | 47 / -23.18 | -8.63 | [-14.39, -0.16, -8.63] | [-9.77, -4.16, -4.62, -4.64] | [-7.79, -6.6, 0.46, -0.62, -4.61, -4.02] | 0.00011 | ❌ test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-36.73,-9.07]·0.0 |
| min_rr_1.5 | RR 门槛 1.5 | 43 / -26.33 | -10.31 | [-10.94, -3.49, -11.89] | [-7.3, -5.69, -7.38, -5.95] | [-5.32, -5.62, -2.05, -1.44, -6.63, -5.26] | 1.9e-05 | ❌ test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-40.60,-12.50]·0.0 |
| min_rr_2.0 | RR 门槛 2.0 | 27 / -19.00 | -4.70 | [-9.29, -3.42, -6.28] | [-5.65, -6.04, -6.31, -1.0] | [-4.38, -4.92, -2.39, -1.03, -3.29, -2.99] | None | ❌ test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-31.47,-6.42]·0.003 |
| no_market | 禁止市价追单（只挂限价） | 52 / -29.80 | -10.57 | [-12.2, -5.44, -12.15] | [-8.56, -6.51, -7.29, -7.45] | [-6.58, -5.62, -2.86, -2.58, -6.24, -5.92] | 3.4e-05 | ❌ test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-44.30,-16.22]·0.0 |
| risk1.75x | trend buffer×1.75 + min_sl_atr 1.0（降 fee_R） | 34 / -15.92 | -0.85 | [-9.8, -3.93, -2.19] | [-6.27, -6.39, -4.27, 1.02] | [-4.75, -5.05, -2.87, -1.06, -1.13, -1.05] | None | ❌ test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-28.34,-3.88]·0.006 |
| target_macro_risk1.75x | macro 目标 + 风险×1.75 | 64 / -25.29 | -6.61 | [-10.9, -4.12, -10.27] | [-6.29, -5.81, -6.76, -6.43] | [-4.04, -6.86, -1.21, -2.92, -4.27, -5.99] | None | ❌ test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-39.94,-9.75]·0.001 |
| target_macro_loose2 | macro 目标 + 放宽 exit（BE2/trail2/2） | 80 / -44.87 | -16.91 | [-26.62, 1.69, -19.93] | [-15.3, -11.64, 0.13, -18.05] | [-10.88, -15.75, -0.32, 2.01, -1.94, -17.99] | None | ❌ test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | [-69.92,-19.01]·0.001 |

**解读**：看是否有候选在 60d 上 test>0、≥2/3 折/周窗正、accepted 总/train 正、breakeven≥0.0008、bootstrap 下界>0；只有满足才值得进入独立验证（XAUT 90d/新天）；否则结构维度也不解决。

