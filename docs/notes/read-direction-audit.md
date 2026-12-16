# Read / 方向可信度审计（LLM read；0 LLM、只读）

> 2026-12-17 · 数据：主根 `backtest` BTC/XAUT 最新 decisions+reads（LLM read，29.4d：BTC −43.6%、XAUT −5.2%）；rule read 由 features 现算同口径对比；0 LLM。
> 回答：①「方向/regime 是 LLM 还是 EMA 决定？」②「之前的测试方向上可信任吗？」③「方向不对 → 是否先放下策略、研究 LLM 输入/逻辑？」

## 0. 先澄清：生产是谁在定方向？
- **15m_1h（当前生产/主根）= LLM read** 决定 `macro`（TREND_UP/DOWN/RANGE/COILING/CHAOS）与 `micro`（HOLD/LONG/SHORT_LIMIT/MARKET）。策略不直接用 EMA/RSI；`vp_trend` 用 read + VP 价位 + ATR。
- **rule read（EMA/regime 规则合成）只用于 P0-3 基线 和 `1h_4h` 180d shadow 的 0-LLM 实验**，不是生产。之前说「LLM 或 EMA/regime」是把两者混在一句里；生产是 LLM。
- LLM 定方向本身没问题；问题在**实测它有没有方向能力**。

## 1. 之前的测试 vs 现在（方向可信吗）
- P0-2/P0-3 只测了 **1h–8h**：LLM macro 方向正确率 ~50–51%（全部 decisions）、chosen 方向 ~52%（BTC）/35–47%（XAUT 40 单）；rule macro 52–53%。结论「≈50% 无优势」是对的，但**没测更长 horizon、没对比 base rate**。
- 现在扩展到 1h–72h 并对比「无条件方向 base rate」（BTC 期间 −43.6%，所以做空更容易对）：

| BTC 29.4d | 1h | 2h | 4h | 8h | 24h | 48h | 72h |
|---|---:|---:|---:|---:|---:|---:|---:|
| 无条件下跌占比（base rate） | 52.7% | 52.6% | 54.9% | 58.1% | 58.6% | 59.5% | 68.1% |
| LLM macro 方向正确率（TREND_UP/DOWN） | 50.5% | 51.2% | 51.2% | 50.8% | **47.3%** | **39.4%** | **45.0%** |
| LLM macro TREND_DOWN「看对（跌）」 | 51.2% | 52.0% | 53.7% | 55.3% | 53.2% | 43.8% | 49.3% |
| LLM macro TREND_UP「看对（涨）」 | 45.2% | 45.2% | 32.1% | 16.7% | **4.8%** | 7.2% | 10.5% |
| LLM micro 方向正确率 | 50.8% | 49.5% | 51.0% | 51.4% | 49.7% | 42.5% | 47.2% |
| rule macro 方向正确率 | 51.9% | 53.0% | 52.5% | 53.3% | 50.3% | 36.3% | 38.1% |
| rule micro 方向正确率 | 50.4% | 48.2% | 49.0% | 51.9% | 49.9% | 35.7% | 37.2% |

| XAUT 29.4d（−5.2%） | 1h | 2h | 4h | 8h | 24h | 48h | 72h |
|---|---:|---:|---:|---:|---:|---:|---:|
| 无条件下跌占比 | 51.4% | 51.4% | 51.0% | 54.0% | 50.6% | 51.8% | 54.1% |
| LLM macro 方向正确率 | 51.4% | 49.3% | 51.0% | 48.8% | 45.0% | 43.8% | 45.0% |
| LLM macro TREND_UP「看对」 | 45.1% | 41.8% | 43.2% | 37.1% | 39.4% | 43.2% | 49.8% |
| LLM macro TREND_DOWN「看对」 | 54.4% | 52.9% | 55.1% | 54.7% | 48.0% | 44.2% | 42.3% |

**结论**：
1. **1–8h：方向≈抛硬币**（50–51%，z 0.3–0.75，不显著）；「大多错」不成立，但「可信」也不成立。
2. **24–72h：方向比随机还差**（BTC macro 47.3% / 39.4% / 45.0%）；**TREND_UP 几乎全错**（24h 只有 4.8% 上涨，n=84）；**TREND_DOWN 也不如无脑做空**（24h 53.2% vs base 58.6%）。XAUT 同样无优势（TREND_UP 37–45%，TREND_DOWN 48–55%）。
3. **rule（EMA/regime）与 LLM 半斤八两**：≤8h 略高 1–3pp（不稳健），24–72h 同样差（48h 36–38%）；所以不是「换 EMA rule 就好了」。
4. 之前的测试可信（测量本身没问题），但**只覆盖 1–8h、单一 29d 崩盘 regime**；扩展后结论更严厉：**方向不可信任**。

## 2. 为什么方向错？——LLM 在「追近期动量」，且任务/输入没有纠正

- **LLM 标签 = 近期动量的外推**（BTC）：TREND_UP 前 1h/4h/24h 平均收益 **+0.23% / +1.00% / +4.46%**；TREND_DOWN 前 24h **−3.25%**；RANGE 前 24h +0.55%。即「最近涨→TREND_UP；最近跌→TREND_DOWN」。
- 崩盘期这种外推被反复打脸：TREND_UP 常出现在**反弹/收复 EMA** 之后（样例 reasoning：`1h bull marubozu +4.1%、volume 3.4x、收复 EMA200 → macro 翻多`），随后 24h 平均 **−2.97%**、仅 4.8% 上涨；TREND_DOWN 追在下跌后，48h 反弹时又错。
- Prompt（`config/prompts/market_read.md`）问题：
  * 只要求分类当前状态（macro regime + micro stance），**没有明确预测 horizon / 概率 / 失效条件**；
  * 定义 "TREND = clear trend" 但没有「趋势成熟/衰竭/反弹 vs 反转」区分，容易把短期反弹标 TREND_UP；
  * 「Be conservative, unclear → HOLD/RANGE」只让 LLM 更依赖显眼的近期结构；
  * 输入只有 **1h + 15m** 两张图/panorama + 特征 JSON；没有更高周期（4h/1d）趋势/regime 背景；**没有明确给出「base rate / 近期波动/回撤/超买超卖/趋势年龄」**；
  * 派生数据（OI/LS/funding）只是摘要（last/delta），没有时间序列/图；CVD/量能/VP 演化也不在图上；这些「我们有的市场现象」其实没充分给到 LLM。
- 因此「把市场现象给 LLM 就行」在**当前输入+任务定义下不成立**：给了不少指标，但缺 horizon/上下文/反转动量线索，LLM 退化成追涨杀跌的分类器。

## 3. 策略先放吗？LLM 输入/逻辑要研究吗？

**方向/read 是当前第一瓶颈，优先于策略调参**：
- 方向 50% 时，exit/风险/入场最多减少亏损，不能创造 edge；E0 毛 edge≈0、fee 0.59R/笔；策略参数/exit 已多次证伪。
- 但「策略先放」不等于全停：`vp_range` OHLC 确认 bug、入场机制（no_fill 43–53%）这两项诊断性修复仍值得做，等 read/方向有信号后再定策略形态。
- **LLM 输入与逻辑必须研究**；顺序建议（先便宜、后花预算）：
  1. **0-LLM 方向基线**（立即可做）：always-long / always-short / 近期动量（LLM 式外推）/ 反转（fade 动量）/ EMA-rule / **VP-based read**；在 29d + 60d/180d shadow 上按 horizon/regime 看「方向正确率 vs base rate、扣费后收益、跨周窗稳定性」。先回答：**这个数据里方向到底有没有可预测性？**（LLM 追动量失败，不代表反转/VP/其他 horizon 也失败。）
  2. **LLM 输入审计**（0 LLM）：抽样读 reasoning vs 当时市场（已见：追反弹）；盘点 charts/panorama/feature JSON 实际呈现了什么、缺什么（4h/1d、OI/LS/funding 序列、CVD/量能、VP 接受/拒绝、趋势年龄、回撤/波动、horizon）；给出输入/任务改造清单。
  3. **任务重定义**（小预算 A/B，先立假设再批）：把「硬方向标签」改为可验证输出：指定 horizon 的概率/预期区间、regime + 失效条件、trend maturity/反转风险；对比「只描述现象/不给方向」vs 方向；测 calibration/accuracy vs base rate；**只有明确假设+A/B 才花 LLM 预算**。
  4. **策略**：H2 修 `vp_range` 确认（OHLC）；H3 入场机制（近限价/突破）；H4 exit/target 后置；H1 VP 定义 read/regime 放进第 1 步一起测。
- 数据限制：主根 LLM read 只有 **29.4d（单一崩盘 regime）**；要判断 LLM 跨 regime 表现，需要 60–90d 的 LLM read（预算）或先用 0-LLM 规则/VP 在 60/180d 上验证方向可预测性，再决定是否投入。

## 4. 具体下一步（建议）
1. 写一个 0-LLM **方向基线对比**（always / momentum / mean-reversion / EMA / VP-read / LLM）脚本：29d + 60d shadow + 180d `1h_4h`；输出方向正确率 vs base rate、per-horizon、per-week、扣费后；先确认有没有任何方向源能稳定 > base rate。 → 无则不要投 LLM/prompt；有则作为 read 新方案候选。
2. 盘点 LLM read 输入（charts/panorama/feature JSON 实际内容）；补「我们有的」关键现象（4h/1d、OI/LS/funding 序列、CVD/量能、VP 接受/拒绝、回撤/趋势年龄）做成最小 prompt/输入改动假设。
3. 若 1/2 有明确候选 → 小预算 LLM A/B（先报预算）；否则不做 LLM 投入，继续 0-LLM VP/规则方向研究或暂停方向交易。
