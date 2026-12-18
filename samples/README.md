# samples/ — 当前样例（2026-12-19 cleanup 后）

> 旧 `backtest/` 根已删除；旧根生成的样例图片/旧 read 样例已清理。当前 `samples/` 只保留 **Step4 测试用 Observation fixture**，由新根 `data/` 在 2026-11-30 15:30 UTC 重新生成。
> **Step3 的输入不是这里的图片**：每次调用 runtime 临时生成 **2 张 PNG（macro 1h structure + micro 15m structure）**，用完即删、不落盘；仓库不再保存这些 PNG。`snapshot` 工具仍可按需生成 `structure|volatility|levels|events` 给人工看，但不进入 LLM / workflow。

## 保留的文件

- `samples/step2/BTCUSDT_20261130T153000Z.observation.json` — 新根 `data/` 的 Step2 Observation v1（ts=1796052600000 = 2026-11-30 15:30 UTC；key `4a6b3077d237`；quality warnings：liquidations unavailable；近段 taker/top LS 可用）。`tests/unit/test_strategy_decision.py` 读取此 fixture；**不是**旧根数据。
- `samples/README.md` — 本说明。

## 已删除（旧根历史样例）

- `samples/step2/*.png`（BTC 15m 4 个 preset、BTC/XAUT 1h structure 等 6 张旧图）；
- `samples/step2/XAUTUSDT_20261130T153000Z.observation.json`（旧根）；
- `samples/step3/BTCUSDT_20261130T153000Z.observation_read.json`（v1.1 旧 live read）与 `samples/step3/audit/...invalid_grounding.json`（旧反例）。
- 这些旧样例的引用仅存在于旧文档/旧记忆（`design-step3-observation-read.md`、`long-term-memory.md`、`platform-freeze.md`、`snapshot-generator.md` 等历史记录）；当前 flow/tests 不依赖。旧 eval/audit 证据保留在 `docs/notes/step3-standalone-*`。

## 如何重建 Step3 输入

```python
# runtime: observation_read 自动做以下事（临时目录，不写数据根、不写 samples）
render_observation_chart(symbol, ts, window, observation, preset="structure", out_dir=tmp)
# 然后只把 macro 1h + micro 15m 两张 PNG 传给 LLM
```

- `config/observation_read.yaml`: `image_preset: structure`、`images: true`；`src/stages/observation_read.py` 固定 `("macro","micro")` 两张。
- 旧 `samples/step2` 的 4 个 preset 只是当时 snapshot 示例，**从来不会全部给 LLM**（每步只 2 张 structure）。
