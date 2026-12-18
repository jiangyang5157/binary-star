# LLM raw 可观测性修复（2026-12-18）

> 起因：read 审计发现生产 2834 个 read artifacts **0 个存 raw/usage/reasoning/prompt**；只有解析后的 `{macro,micro,reasoning}`+hash+elapsed；解析失败会被缓存成合法 read；`AIResponse` 已带 usage/reasoning 但被丢弃。LLM/order 重构前必须先修。

## 决策（分析 → 推荐/采用）

1. **为什么先做这个、而不是继续 P3 旧 mock/arbitrate 清理？**
   - 分析：旧多策略 mock/arbitrate 清理主要影响测试夹具与旧 artifacts，不改变新单策略运行；而 raw 可观测性是后续 LLM observation/read A/B、prompt/策略归因、成本核算、审计回放的**前提**；不做它，任何新 LLM 实验仍然“只存解析结果”。
   - 推荐/采用：先修 raw 可观测性；P3 旧 mock/legacy 清理与单策略 shadow baseline 随后做（旧代码隔离保留，不阻塞新路径）。

2. **trace 放哪 / 是否改 key？**
   - 分析：read_key 已包含 feature/model/prompt/visual/read_version；trace 是**派生元数据**；改 key 会让旧 reads 全部失效、需要重调 LLM（成本+时间）。旧 reads 无 raw 不影响新 reads。
   - 推荐/采用：在现有 `read` artifact 里加 `llm` 块 + `read.fallback/fallback_reason`；**不改 read_key/READ_VERSION**；旧 artifacts 兼容（缺字段=旧 read）；仅新 reads 带 trace。若未来要全量 raw 归档，再 bump READ_VERSION 重读（明确成本）。

3. **失败/空响应怎么处理？**
   - 分析：旧逻辑空/解析失败→`RANGE/HOLD` 保守回退并缓存，后续永远复用；API 异常直接抛。这会让坏 read 永久污染。
   - 推荐/采用：`read_market` 对空响应/解析失败/API 异常**重试 1 次**；仍失败则返回 `fallback=True` + `fallback_reason`；`stages/read.build_read` 仍落盘（可观测），但 `existing_read` 忽略 fallback → 下次调用会重试重调，不把 fallback 当有效缓存。推荐。

4. **prompt/图片/参数存什么？**
   - 推荐/采用：存 `prompt_text`（文本全景+特征+prompt；可复现 LLM 文本输入）、`raw_text`、`reasoning_content`、`usage{in,out,total}`、`finish_reason`、`attempts`；`temperature=0.3`、`response_format=json_object` 记录在 trace，但**暂不进 read_key**（代码常量；改需 bump READ_VERSION）；图片仍只存 `visual_hash`（PNG 临时渲染不落盘；文本 panorama 已在 prompt_text；若要像素级回放需另存图，后续）。
   - `AIResponse` 增加 `finish_reason`；`_openai_utils.parse_openai_response` 从 `choices[0].finish_reason` 取；未提供时默认 `None`（当前仅 DeepSeek adapter）。

## 实现

- `src/infrastructure/ai_client.py`：`AIResponse.finish_reason`。
- `src/infrastructure/ai/_openai_utils.py`：解析 `finish_reason`。
- `src/pipeline/read.py`：`MarketRead` 增加 trace 字段；`parse_read` 标记 fallback；`read_market` 2 次尝试、空/解析/API 异常重试、捕获 raw_text/reasoning/usage/finish_reason/prompt_text/attempts、log 带 fallback/attempts/tokens。
- `src/stages/read.py`：`existing_read` 跳过 fallback 缓存；LLM payload 加 `read.fallback/fallback_reason` + `llm{...}`（rule read 仅加 `fallback: False`）；旧字段不变。
- 测试：`tests/unit/test_read_trace.py`（trace 捕获；空→重试成功 attempts=2；两次空→fallback=True）；全量 **367 passed**。

## 未做 / 下一步

- 旧 3 个 fallback reads（`backtest/` 历史）会在下次被访问时重试（需 LLM）；旧 2834 reads 无 raw（不回填）。
- 图片 PNG 未持久化（仅 visual_hash + prompt_text 的 panorama）；如需像素回放另存。
- 参数（temperature/response_format/thinking）仍不进 read_key；改它们须 bump READ_VERSION（设计与文档已写明）。
- 下一步推荐：① P3 旧 mock/scripts/arbitrate 清理 + 单策略 shadow baseline；或 ② 直接接 **strategy prompt/kind + v2 observation/read A/B**（raw trace 已就绪，可归因 prompt/输入差异）。建议 ② 优先（主线价值高），① 在触碰 mock/脚本时顺带清；LLM 进不进仍按测试/策略。
