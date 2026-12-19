# v2 read 小型配对 A/B（legacy 已有 read vs v2 新 read；BTC 29d、v2 digest 摘要化）

> 2026-12-18 · `scripts/v2_read_ab.py` · N=20 配对 ts（均匀取样，需 48h 前向）· v2 profile `15m_1h_v2`（`/tmp/bs_15m_1h_v2`）；legacy 用 `backtest/BTCUSDT/read` 已有 LLM read；同 prompt `config/prompts/market_read.md`（hash 同）、同模型；v2 digest 已摘要化（P0/P1 + nearest S/R + zone 摘要）。**小样本描述性 A/B，不是策略回测、无费用/交易推断**。

- base 多数方向（4h，29d 30m 网格）：**55.3%**
- base 多数方向（24h，29d 30m 网格）：**59.2%**
- base 多数方向（48h，29d 30m 网格）：**62.4%**

## 标签分布 / HOLD 率

| 来源 | macro 分布 | micro 分布 | macro neutral% | micro HOLD% | fallback |
|---|---|---|---:|---:|---:|
| legacy read | {'COILING': 1, 'RANGE': 8, 'TREND_DOWN': 10, 'TREND_UP': 1} | {'HOLD': 12, 'SHORT_LIMIT': 6, 'SHORT_MARKET': 1, 'LONG_LIMIT': 1} | 45% | 60% | 0 |
| v2 read | {'COILING': 3, 'RANGE': 8, 'TREND_DOWN': 8, 'TREND_UP': 1} | {'HOLD': 12, 'SHORT_LIMIT': 7, 'LONG_LIMIT': 1} | 55% | 60% | 0 |

## 方向准确率（仅在非中性标签上；macro: TREND_UP/DOWN；micro: LONG/SHORT）

| 来源 | 指标 | horizon | n | 准确率 | vs base |
|---|---|---:|---:|---:|---:|
| legacy read | macro | 4h | 11 | 27.3% | -28.1pp |
| legacy read | macro | 24h | 11 | 36.4% | -22.8pp |
| legacy read | macro | 48h | 11 | 27.3% | -35.2pp |
| legacy read | micro | 4h | 8 | 25.0% | -30.3pp |
| legacy read | micro | 24h | 8 | 37.5% | -21.7pp |
| legacy read | micro | 48h | 8 | 37.5% | -24.9pp |
| v2 read | macro | 4h | 9 | 22.2% | -33.1pp |
| v2 read | macro | 24h | 9 | 44.4% | -14.7pp |
| v2 read | macro | 48h | 9 | 33.3% | -29.1pp |
| v2 read | micro | 4h | 8 | 12.5% | -42.8pp |
| v2 read | micro | 24h | 8 | 37.5% | -21.7pp |
| v2 read | micro | 48h | 8 | 37.5% | -24.9pp |

## 一致率 / 成本

- macro 一致率 85%；micro 一致率 75%
- v2 tokens in/out = 213792/25853（avg 10689/1292）；p50 prompt_chars=28762；avg elapsed=7.3s；fallback=0
- legacy 旧 reads 无 usage/trace（不可比 tokens）；v2 新 reads 带完整 llm trace。

## 结论（N=20 配对；小样本，描述性）

- **好消息（基础设施）**：v2 read 链路 20/20 成功、**0 fallback**；raw/reasoning/usage/finish_reason/prompt_text trace 全部落盘；v2 摘要 digest 可用（macro 一致 85%、micro 一致 75%）；成本可计量（tokens in 213,792 / out 25,853，约 10.7k/1.3k 每读；20 次总 elapsed ~146s，avg 7.3s）。
- **坏消息（质量）**：方向准确率仍远低于 base：legacy macro 4h/24h/48h = 27.3/36.4/27.3%（n=11，base 55.3/59.2/62.4%）；v2 macro = 22.2/44.4/33.3%（n=9）；micro legacy 25.0/37.5/37.5%（n=8）vs v2 12.5/37.5/37.5%（n=8）。**v2 富输入没有带来方向提升**（甚至略差；N 小、下跌段、macro TREND_DOWN 占多数，注意样本偏差）。micro HOLD 率两版均 60%（legacy 12/20，v2 12/20），略高于之前全量审计的 48–75% 区间。
- **成本**：v2 prompt 中位 28,762 chars / ~10.7k input tokens（v2 digest + 双周期全景 + 图）；虽然实现了摘要化，prompt 仍偏大；**v2 观察没有证明“多给数据”就更好**。
- **架构含义**：
  1. 不能因为 v2 数据更丰富就默认 LLM 会更强；**方向任务仍是瓶颈**（与此前 read 审计、LLM-as-strategy 失败一致）。
  2. 若继续 LLM：先做 **prompt 裁剪/Ablation**（只给 P0 摘要 vs 去全景 vs 去 zones），用配对 A/B 证明每块输入的增量；再考虑 classifier 策略；不要直接扩量/全量 A/B。
  3. v2 的 P0 字段（rv24/LS/OI）更适合**波动/风险/regime** 用途；方向用途需新假设/新数据/新任务，而非继续加 prompt 文本。
  4. 20 个 ts 且为下跌段 → 结论只作“是否继续投入”的 gate：**当前不支持为方向扩大 LLM/read 投入**；若做非方向/波动任务可另行验证。
