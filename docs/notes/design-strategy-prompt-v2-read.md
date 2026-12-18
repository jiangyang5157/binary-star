# 策略 bundle prompt/kind + v2 observation 接入 read（2026-12-18）

> 目标：为 LLM-as-strategy/classifier 与 v2 蒸馏做接口准备；raw trace 已就绪；LLM 是否采用仍按测试/策略结果。

## 决策（分析 → 推荐/采用）

1. **策略 prompt 归属与解析**
   - 分析：策略相关 prompt 应在策略 bundle（`config/strategies/<name>/prompt.md`），不能散在全局 `config/prompts/`；需要可选的 `prompt:` 指向策略目录内自定义文件，且必须防路径逃逸。
   - 推荐/采用：`load_strategy_prompt(name, symbol)`：`config.prompt`（相对策略目录，缺省 `prompt.md`）→ 文本；仅允许策略目录内相对路径（`..`/绝对路径拒绝）；无 prompt → `""`。**已实现**。
   - `strategy_kind(name, symbol)`：`rule`（默认）| `classifier` | `llm`；非法值报错；未来 LLM/classifier 策略声明 `kind`，`read` 模式/是否调 LLM 由后续策略接入决定。**已实现**（仅校验/读取，暂不改变决策流）。
   - `strategy_hash` 已包含解析出的 prompt 文本（custom prompt/prompt.md 都计入；无 prompt 时旧 hash 不变）。**已验证**。

2. **v2 observation 如何进 LLM**
   - 分析：v2 feature 已在 `/tmp/bs_15m_1h_v2`、`/tmp/bs_1h_4h_v2` 构建（flow/derived_series/VP zones/nearest S/R）；read 的 `_feature_context` 原先只吃 legacy feature 的 structure/indicators/regime/derived；若把 v2 块塞进 legacy，会改旧 prompt 输入/行为。
   - 推荐/采用：**仅当 `FeaturePack.v2` 存在（v2 profile）时**在 `_feature_context` 附加 `v2` 块；legacy profile 输出与旧完全一致（无 `v2` key，prompt/read 输入不变）。v2 profile 的 `read.mode=llm` 即可用富 observation 调 read；不改 prompt 文件/模板；raw trace 记录完整 prompt。**已实现**。

3. **是否立刻做全量 v2 vs legacy read A/B？**
   - 分析：真实 smoke（v2、1 次 read）显示：prompt 25.5k chars / input 9,585 tokens、output 725 tokens（含 reasoning 2,105 chars）、finish=stop、trace 全量落盘；比 legacy read 的输入明显更大（v2 digest + 双周期全景 + 图），需要先确认 token/成本可控、且 A/B 要有配对设计（同 ts/事件、同模型、同 prompt 模板，只差 feature 输入）。
   - 推荐/采用：**先做一次小型配对 A/B 再扩量**：同一组 ts（建议先 20–40 个、按 v2/legacy 配对；legacy 用已有 read 或同 prompt 重读）→ 比较 direction/regime 准确率 vs base、HOLD 纪律、解析/fallback 率、tokens/成本；如果 v2 输入只增 token 不增质量，考虑裁剪 v2 digest（只留 P0/P1 摘要：rv24/LS/OI、nearest S/R、zone 摘要、VP evolution）再跑。**尚未跑 A/B（只跑了 1 次 trace smoke）**。
   - 图片仍走 vision + 文本 panorama；PNG 不落盘（visual_hash + prompt_text 可复现文本；像素回放后续）。

## 本轮实现与验证

- `src/strategies/base.py`：`strategy_kind`、`load_strategy_prompt`（安全路径）；`strategy_hash` 使用解析后的 prompt。
- `src/pipeline/read.py`：`_feature_context` 在 `pack.v2` 存在时加 `"v2"`（legacy 不变）。
- 测试：`tests/unit/test_strategy_bundle.py`（kind 默认/校验、prompt.md/custom path/hash 变化/路径逃逸、v2 context 仅 v2 present）；全量 **371 passed**。
- **真实 smoke（1 次 LLM 调用，v2 shadow `/tmp/bs_15m_1h_v2`, ts=1796052600000）**：read 成功（5.8s）；trace 完整：raw_text 669 chars、reasoning 2105 chars、usage in 9,585/out 725、finish_reason=stop、attempts=1、prompt 25,499 chars；macro=TREND_DOWN, micro=SHORT_LIMIT。产物仅写 `/tmp/bs_15m_1h_v2/BTCUSDT/read/`（shadow），生产/旧根未动。
- 开销观察：v2 读的 input tokens 约 legacy read 的数倍（v2 digest + 更大 prompt）；正式 A/B 前应先做 prompt 裁剪/token 预算评估（推荐摘要化 v2 块或只对 P0/P1 字段展开）。
- **小型配对 A/B 结果（N=20，见 exp-v2-read-ab.md）**：v2 digest 摘要化后执行：20/20 成功、0 fallback、trace 完整；macro/micro 一致率 85%/75%；但方向准确率两版均远低于 base（legacy macro 4/24/48h 27/36/27%，v2 22/44/33%；micro 25/37.5/37.5% vs 12.5/37.5/37.5%）；v2 tokens avg 10,689 in / 1,292 out，prompt 中位 28.8k chars。**结论：v2 富输入未带来方向提升；不支持为方向扩大 LLM 投入**；下一步若继续 LLM，先做 prompt 块级 ablation（P0 摘要/去全景/去 zones）并优先考虑非方向（波动/风险/regime）任务；P3 清理与单策略 shadow baseline 仍待做。

## 下一步推荐

1. **v2 prompt 精简（推荐先于 A/B）**：把 `_feature_context` 的 v2 块改为摘要（nearest S/R + zone 摘要 + VP evolution + rv24/LS/OI delta；完整 zones 列表不进 prompt），预计 input tokens 明显下降；保留完整 v2 数据在 feature artifact 供策略/审计。
2. **小型配对 A/B**（20–40 ts）：legacy vs v2 同 prompt 模板/模型/事件；评估方向/regime 准确率 vs base、HOLD、fallback、tokens；按结果决定 LLM/策略；预算小。
3. `kind=classifier/llm` 接入策略/决策流：LLM 只出 direction/template/thesis（不碰价格），确定性 geometry/veto；按测试结果决定是否启用。
4. P3 旧 mock/arbitrate 清理、单策略 shadow baseline 顺带。
