## 0. 结论摘要

- **4 种 VP read 全部不过门禁、无稳定 edge**：
  - BTC 29.4d（baseline=LLM）：`vp_breakout` accepted −14.26R（vs baseline −22.19）但 test −5.28、全负折；`vp_breakout_strict` 仅 17 单/9 closed（−1.77R，样本不足）；`vp_poc_trend` −53.58R（交易多+费用）；`vp_poc_strict` −38.95R。
  - BTC 60d shadow（baseline=rule）：`vp_breakout` −65.52R（订单 187 vs 99，费用翻倍）；`vp_breakout_strict` −16.28R（vs −29.80，亏损变小但仍全负、fills 30）；`vp_poc_trend` −139.26R。
  - BTC 180d 1h_4h（baseline=rule）：全部比 baseline（−7.10R）更差：`vp_breakout` −23.05R、`vp_breakout_strict` −10.59R、`vp_poc_trend` −42.98R、`vp_poc_strict` −29.15R；test/折/周窗全负。
- **方向准确率仍无优势**：各 VP read 的 macro 4h/24h 准确率约 46–53%（多数低于 base 51–60%）；micro 类似；并不优于 LLM/rule。
- 说明：`vp_breakout_strict` 在 29d/60d 上「少交易→少亏」但 fills 不足且仍负；180d 反而更差（4h 网格下订单更多、fee 更高）。
- **局限**：`vp_range` 的 OHLC 确认 bug 未修；策略逻辑/参数/exit 未改；但方向准确率本身无提升 → 不是「read 换成 VP 状态」能解决的问题。
- **结论**：简单 VP 状态作为 read 不成立；VP 要发挥作用需要更结构化的假设（接受/回踩确认、VA 斜率/迁移、多周期对齐、量价配合等），且需 OOS 验证；否则回到「方向不可预测」的结论。

---

# A：read 重定义 + VP 结构假设（0 LLM、只读重放）

> 2026-12-17 · `scripts/vp_read_experiment.py`。策略逻辑/参数/成本/exit 不变（vp_trend+vp_range；`vp_range` 的 OHLC 确认 bug 尚未修）；只替换 read。
> VP reads：`vp_breakout`（close>macro VAH→TREND_UP；close<VAL→TREND_DOWN；否则 RANGE；micro 跟 macro 方向）；`vp_breakout_strict`（micro 还需 close 突破 micro VAH/VAL 才给 LONG/SHORT）；`vp_poc_trend`（macro = close vs macro POC，永远趋势；micro 跟 macro）；`vp_poc_strict`（micro 需 close 同侧 micro POC）。基线：29d=LLM read，60d/180d=rule_momentum。

## BTC 29.4d（baseline=LLM；15m/1h；30m 网格）

| read | orders/closed | accepted net | gross | fee | test | folds | 4 周窗 | bootstrap CI·P(>0) | 相对基线 gate | macro acc 4h/24h (base) | micro acc 4h/24h |
|---|---:|---:|---:|---:|---:|---|---|---|---:|---|
| baseline | 108/59 | -22.19 | -0.71 | +21.48 | -2.12 | [-11.01, -8.67, -2.51] | [-9.69, -10.11, -1.59, -0.8] | [-34.33,-8.77]·0.001 | — | 51.2%/47.3% (base 55/59%) | 51.0%/49.7% |
| vp_breakout | 68/37 | -14.26 | -3.40 | +10.85 | -5.28 | [-7.89, -1.09, -5.28] | [-7.89, 0, -2.18, -4.19] | [-24.26,-3.04]·0.007 | FAIL:test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 46.3%/53.7% (base 55/59%) | 46.3%/53.7% |
| vp_breakout_strict | 17/9 | -1.77 | +0.57 | +2.35 | -1.26 | [-0.71, 0.2, -1.26] | [-0.71, 0, 0.2, -1.26] | [-7.17,4.22]·0.259 | FAIL:test_beats_baseline,test_positive,folds_positive,fills_total,fills_test,breakeven_fee,accepted_total_positive,train_positive | 46.3%/53.7% (base 55/59%) | 47.8%/54.5% |
| vp_poc_trend | 225/123 | -53.58 | -3.86 | +49.73 | -14.98 | [-17.54, -21.05, -14.98] | [-14.77, -17.08, -9.61, -12.14] | [-70.72,-36.08]·0.0 | FAIL:test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 51.3%/45.0% (base 55/59%) | 51.3%/45.0% |
| vp_poc_strict | 160/85 | -38.95 | -4.06 | +34.89 | -9.79 | [-14.48, -14.68, -9.79] | [-13.75, -11.21, -4.2, -9.79] | [-53.38,-24.36]·0.0 | FAIL:test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 51.3%/45.0% (base 55/59%) | 52.1%/44.6% |

## BTC 60d shadow（baseline=rule；15m/1h；30m 网格）

| read | orders/closed | accepted net | gross | fee | test | folds | 4 周窗 | bootstrap CI·P(>0) | 相对基线 gate | macro acc 4h/24h (base) | micro acc 4h/24h |
|---|---:|---:|---:|---:|---:|---|---|---|---:|---|
| baseline | 99/52 | -29.80 | +1.04 | +30.84 | -10.57 | [-12.2, -5.44, -12.15] | [-7.28, -7.78, -7.29, -7.45] | [-44.42,-16.5]·0.0 | — | 51.3%/49.0% (base 55/60%) | 47.4%/48.2% |
| vp_breakout | 187/105 | -65.52 | -3.19 | +62.33 | -6.37 | [-45.99, -13.16, -6.37] | [-26.3, -24.19, -8.67, -6.37] | [-86.31,-44.86]·0.0 | FAIL:test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 49.9%/54.2% (base 55/60%) | 49.9%/54.2% |
| vp_breakout_strict | 52/30 | -16.28 | -2.07 | +14.21 | -1.06 | [-9.4, -5.82, -1.06] | [-8.89, -3.08, -3.25, -1.06] | [-28.16,-5.05]·0.001 | FAIL:test_positive,folds_positive,fills_test,breakeven_fee,accepted_total_positive,train_positive | 49.9%/54.2% (base 55/60%) | 46.2%/49.3% |
| vp_poc_trend | 425/238 | -139.26 | +2.21 | +141.46 | -29.71 | [-80.91, -22.3, -36.04] | [-55.61, -30.06, -29.8, -23.78] | [-167.13,-111.47]·0.0 | FAIL:test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 52.7%/50.6% (base 55/60%) | 52.7%/50.6% |
| vp_poc_strict | 316/177 | -104.62 | +1.35 | +105.97 | -21.96 | [-61.69, -18.45, -24.47] | [-49.79, -15.88, -22.91, -16.03] | [-128.71,-80.77]·0.0 | FAIL:test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 52.7%/50.6% (base 55/60%) | 52.7%/50.0% |

## BTC 180d 1h_4h（baseline=rule；1h/4h；4h 网格）

| read | orders/closed | accepted net | gross | fee | test | folds | 4 周窗 | bootstrap CI·P(>0) | 相对基线 gate | macro acc 4h/24h (base) | micro acc 4h/24h |
|---|---:|---:|---:|---:|---:|---|---|---|---:|---|
| baseline | 57/24 | -7.10 | +2.65 | +9.75 | -2.31 | [-3.49, -1.3, -2.31] | [-2.66, -0.89, -2.33, -1.22] | [-14.78,0.26]·0.033 | — | 47.8%/48.3% (base 51/50%) | 43.7%/44.0% |
| vp_breakout | 196/74 | -23.05 | -1.00 | +22.05 | -5.17 | [-3.85, -12.81, -6.39] | [-3.14, -3.63, -12.24, -4.04] | [-35.37,-9.58]·0.001 | FAIL:test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 50.7%/51.5% (base 51/50%) | 50.7%/51.5% |
| vp_breakout_strict | 69/30 | -10.59 | -1.86 | +8.73 | -2.10 | [-4.35, -2.91, -3.32] | [-3.63, -2.41, -3.53, -1.01] | [-18.19,-2.65]·0.004 | FAIL:test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 50.7%/51.5% (base 51/50%) | 48.6%/43.6% |
| vp_poc_trend | 382/151 | -42.98 | +8.46 | +51.44 | -5.96 | [-22.64, -14.28, -6.07] | [-19.26, -8.69, -9.14, -5.9] | [-62.81,-21.69]·0.0 | FAIL:test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 49.6%/48.8% (base 51/50%) | 49.6%/48.8% |
| vp_poc_strict | 292/122 | -29.15 | +13.49 | +42.64 | -5.67 | [-17.48, -5.89, -5.78] | [-14.95, -2.11, -5.98, -6.11] | [-48.7,-10.48]·0.001 | FAIL:test_beats_baseline,test_positive,folds_positive,breakeven_fee,accepted_total_positive,train_positive | 49.6%/48.8% (base 51/50%) | 48.2%/46.7% |

