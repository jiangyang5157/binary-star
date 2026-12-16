# P0-3 特征/规则基线：LLM read 是否有增量？（只读报告）

> 生成：2026-12-16T04:10:42+00:00 · data_root=`backtest` · 脚本：`scripts/validate_rule_baseline.py`（只读、0 LLM；未写数据/config/audit）。
> 同一 ts 集（全部最新 decisions）/ 同一策略代码与当前参数 / 同一 exit policy / 同一成本口径（audit=0.0004/边；live=0.001/边+SL buffer）；规则 read 由 features 合成（macro：`regime` 趋势/震荡/挤压 + 宏观 EMA9 vs EMA50；micro：`rule_momentum`=micro EMA9/21+RIS 动量对齐，`rule_macro_only`=只跟 macro 方向）。
> 规则是**未调参的简单启发式**（只用 features，不用图表/LLM）；若 LLM read ≈/不如规则，则 LLM read 在该策略上无增量；若 LLM 明显更好，则 read 有独立价值。

## BTCUSDT（ts=1409）

| 读盘来源 | orders | no_fill | closed | TP/SL | 胜率 audit/live | audit R | live R | avg audit/live |
|---|---:|---:|---:|---:|---|---:|---:|---|
| rule_momentum | 112 | 55 | 57 | 9/48 | 33.3% / 22.8% | -2.13 | -18.47 | -0.037 / -0.324 |
| rule_macro_only | 330 | 175 | 155 | 28/127 | 31.0% / 21.9% | -22.51 | -69.84 | -0.145 / -0.451 |
| LLM read（现状） | 222 | 96 | 126 | 24/102 | 31.7% / 23.0% | -12.88 | -48.95 | -0.102 / -0.388 |

**方向/read 准确率（2h / 8h）**

| 来源 | chosen 方向正确率 2h/8h | read.macro 方向正确率 2h/8h |
|---|---|---|
| rule_momentum | 56/112（50.0%）/ 73/112（65.2%） | 56/109（51.4%）/ 71/109（65.1%） |
| rule_macro_only | 198/330（60.0%）/ 199/330（60.3%） | 198/327（60.6%）/ 197/327（60.2%） |
| LLM read（现状） | 108/222（48.6%）/ 117/222（52.7%） | 108/219（49.3%）/ 115/219（52.5%） |

**按方向（audit / live R）**

| 来源 | LONG orders/closed · audit/live | SHORT orders/closed · audit/live |
|---|---|---|
| rule_momentum | 35/17 · -5.00 / -8.88 | 77/40 · +2.88 / -9.59 |
| rule_macro_only | 117/49 · -19.46 / -32.08 | 213/106 · -3.05 / -37.76 |
| LLM read（现状） | 16/10 · -2.02 / -4.26 | 206/116 · -10.86 / -44.68 |

**规则 read vs LLM read 一致率（全部 ts；rule_momentum）**

- macro 完全一致：**1011/1409（71.8%）**；趋势方向一致（两者都 TREND_UP/DOWN）：553/599（92.3%）
- micro 完全一致：892/1409（63.3%）；micro 方向一致（LONG/SHORT/HOLD 三分类）：894/1409（63.4%）

**live 单仓位近似（上一笔 pending/open 时忽略新决策）**

| 来源 | 全订单 live R | accepted / 总 | 跳过 live R | accepted live R |
|---|---:|---:|---:|---:|
| rule_momentum | -18.47 | 58/112 | -3.74（54 单） | -14.73 |
| rule_macro_only | -69.84 | 125/330 | -48.06（205 单） | -21.77 |
| LLM read（现状） | -48.95 | 108/222 | -26.76（114 单） | -22.18 |

## XAUTUSDT（ts=1409）

| 读盘来源 | orders | no_fill | closed | TP/SL | 胜率 audit/live | audit R | live R | avg audit/live |
|---|---:|---:|---:|---:|---|---:|---:|---|
| rule_momentum | 26 | 9 | 17 | 4/13 | 47.1% / 35.3% | -18.64 | -63.38 | -1.097 / -3.728 |
| rule_macro_only | 92 | 33 | 59 | 12/47 | 32.2% / 22.0% | -49.02 | -153.20 | -0.831 / -2.597 |
| LLM read（现状） | 40 | 17 | 23 | 3/20 | 26.1% / 17.4% | -5.94 | -19.00 | -0.258 / -0.826 |

**方向/read 准确率（2h / 8h）**

| 来源 | chosen 方向正确率 2h/8h | read.macro 方向正确率 2h/8h |
|---|---|---|
| rule_momentum | 10/26（38.5%）/ 14/26（53.8%） | 10/24（41.7%）/ 12/24（50.0%） |
| rule_macro_only | 37/92（40.2%）/ 31/92（33.7%） | 37/90（41.1%）/ 29/90（32.2%） |
| LLM read（现状） | 15/40（37.5%）/ 14/40（35.0%） | 15/39（38.5%）/ 13/39（33.3%） |

**按方向（audit / live R）**

| 来源 | LONG orders/closed · audit/live | SHORT orders/closed · audit/live |
|---|---|---|
| rule_momentum | 21/12 · -16.62 / -51.41 | 5/5 · -2.02 / -11.97 |
| rule_macro_only | 58/34 · -33.42 / -114.98 | 34/25 · -15.59 / -38.22 |
| LLM read（现状） | 12/7 · -0.05 / -6.70 | 28/16 · -5.89 / -12.30 |

**规则 read vs LLM read 一致率（全部 ts；rule_momentum）**

- macro 完全一致：**1063/1409（75.4%）**；趋势方向一致（两者都 TREND_UP/DOWN）：511/545（93.8%）
- micro 完全一致：1024/1409（72.7%）；micro 方向一致（LONG/SHORT/HOLD 三分类）：1032/1409（73.2%）

**live 单仓位近似（上一笔 pending/open 时忽略新决策）**

| 来源 | 全订单 live R | accepted / 总 | 跳过 live R | accepted live R |
|---|---:|---:|---:|---:|
| rule_momentum | -63.38 | 14/26 | -37.25（12 单） | -26.13 |
| rule_macro_only | -153.20 | 32/92 | -99.74（60 单） | -53.46 |
| LLM read（现状） | -19.00 | 20/40 | -9.63（20 单） | -9.36 |

## 结论（自动数字 + 解读要点）
- 对比 `rule_momentum`/`rule_macro_only` 与 `LLM read（现状）`：若规则基线在成本后/毛 R/方向准确率上与 LLM 差距不大或更好 → LLM read 在该策略上无显著增量，不值得投入 read/prompt/model 优化；若 LLM 明显更好 → read 有独立信息，可考虑后续 read A/B。
- 若两个规则基线成本后都为负/毛 edge 很薄 → features 本身在当前策略结构下也没有足够信号；先改策略/成本/周期/数据，而不是在 read 或参数上打转。
- 注意规则只用 features（不含图表/叙事），是**下界基线**而非「最优规则」；LLM 读图/多模态若有价值应体现在对比里。
- 本报告只读；未改数据/config/audit；无 LLM 调用。

