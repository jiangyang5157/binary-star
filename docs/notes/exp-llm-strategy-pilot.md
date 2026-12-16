# LLM-as-Strategy 薄 pilot 结果（BTC 180d `1h_4h`，every=2 → 8h 网格）

> 生成：2026-12-16T12:12:34+00:00 · 输入 `docs/notes/evidence/llm-strategy-pilot-results.jsonl.gz`（原始临时文件 `/tmp/llm_strategy_pilot/results.jsonl` 已归档） · prompt `config/prompts/strategy_master.md` + `config/prompts/strategy_vp_structure.md`（hash `238c27c561d0`）· model `deepseek-flash`
> 数据：`/tmp/bs_1h_4h_legacy`（BTC 180d；4h 特征，every=2 → 8h 决策）；文本快照（VP+指标+regime+derived+最近 K 线）；validator 后模拟（fee 0.001/边 + SL buffer 10 + ExitPolicy + single-position）。

## 调用/行为统计

- 记录 ts：545 · 有 decision：541 · 调用/API 错误：0 · 模拟错误：0
- action 分布：{'HOLD': 91, 'SHORT_LIMIT': 249, 'LONG_LIMIT': 200, '?': 4, 'SHORT_MARKET': 1}；validator 拒绝：{}
- token：in=1947251 · out=1994853 · 平均 in/out=3572/3660 · 平均耗时=19.9s；总耗时≈10866s（并发）
- 方向：4h 208/449 = 46.3%（base 多数 50.4%）；24h 214/447 = 47.9%（base 多数 50.2%）

## 核心指标（accepted 单仓位）

| 指标 | 值 |
|---|---:|
| accepted orders/closed | 397/117 |
| accepted net | **-24.98R** |
| gross / fee | +1.44 / +26.42 |
| win% / TP / SL / no_fill / open | 25.6% / 13 / 104 / 279 / 0 |
| avg risk% / breakeven fee | 1.02 / 5.4e-05 |
| train / test | -15.66 / **-9.32**（test closed 41） |
| 3 折 | [-6.4, -7.96, -10.62] |
| 6 折 | [-0.49, -5.91, -4.06, -3.9, -8.54, -2.08] |
| 4 周窗 | [-4.79, -5.68, -8.33, -6.18] |
| bootstrap | [-44.62,-4.85] · P(>0)=0.006 |
| 零基线门禁 | **FAIL**：通过 ['fills_total', 'fills_test', 'train_test_not_opposite']；失败 ['test_beats_baseline', 'test_positive', 'folds_positive', 'breakeven_fee', 'accepted_total_positive', 'train_positive'] |

## 对比

- 同数据 rule 基线：accepted 24 closed −7.10R, test −2.31, 3 折 [−3.49,−1.30,−2.31], 4 周窗 [−2.66,−0.89,−2.33,−1.22], gross +2.65, fee +9.75（rule_momentum 基线）
- LLM-as-strategy 是否更强：看 accepted net/test/folds/周窗/门禁；若仍不过且无 OOS 优势 → 不支持该方向；若明显更强（尤其 test/折/周窗/成本后）→ 再做 29d/60d OOS 与多策略验证。

## 局限

- 单次 prompt 版本、未调 prompt；every=2（8h 网格，545 决策）而非全 4h；文本快照无图；单品种 BTC 180d；temp=0.2 非确定性（raw 已存可 replay）；validator 规则较严；单向验证（OOS 留待后续）。

