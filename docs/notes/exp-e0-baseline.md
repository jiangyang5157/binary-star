# E0 基线拆解（BTC 60d shadow，rule-read，0 LLM）

> 生成：2026-12-16T10:17:00+00:00 · data_root=`/tmp/bs_shadow` · 区间 2026-10-16T08:00:00+00:00..2026-12-15T08:00:00+00:00 · ts=2881
> accepted = live 单仓位过滤后的已结算单；live = fee 0.001/边 + SL buffer；zero_fee_buf = 0 费率但保留 SL buffer；gross_zero = 零费率零 buffer；fee_cost=live−zfb（近似，fee 也影响 breakeven）；buffer_cost=zfb−zfn。

| 指标 | 值 |
|---|---:|
| accepted closed | 52 |
| accepted net（live）| **-29.80R** |
| zero-fee + SL buffer | +0.91R |
| gross（零费率零 buffer）| +2.77R |
| fee 成本 | -30.71R（-0.591R/笔）|
| SL buffer 成本 | -1.86R |
| 每笔 gross edge | +0.053R/笔 |
| avg risk% | 0.52% |
| Σ(entry/risk) | 15419.6 |
| 盈亏平衡 fee/边 | 3e-05 |

**解读**：若每笔 gross edge 远小于 fee/笔（≈0.4–0.6R），且 zero-fee+SL buffer 仍为负 → 结构/入场没有毛 edge，微调参数无解；必须提高毛 edge 或降低单笔成本（风险宽度/换手/周期/入场质量）。

