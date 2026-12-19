# samples/ — 当前样例（2026-12-19 cleanup 后）

> 旧 `backtest/` 根已删除；旧根生成的样例图片/旧 read 样例已清理。当前 `samples/` 保留**新根生成**的 Step4 测试 Observation fixture + **2 张当前 structure 样式参考图**（新根 `data/` 于 2026-11-30 15:30 UTC 重新生成，不是旧样例）。
> **Step3 的输入就是这 2 张结构图**：每次调用 runtime 临时生成 **macro 1h structure + micro 15m structure**，用完即删、不落盘；`samples/` 里的这两张只是样式参考（新根生成），不参与 runtime、不参与 tests。`snapshot` 工具仍可按需生成 `structure|volatility|levels|events` 给人工看，但不进入 LLM / workflow。

## 保留的文件

- `samples/step2/BTCUSDT_20261130T153000Z.observation.json` — 新根 `data/` 的 Step2 Observation v1（ts=1796052600000 = 2026-11-30 15:30 UTC；key `4a6b3077d237`；quality warnings：liquidations unavailable；近段 taker/top LS 可用）。`tests/unit/test_strategy_decision.py` 读取此 fixture；**不是**旧根数据。
- `samples/step2/BTCUSDT_1h_20261130T153000Z_structure.png`、`samples/step2/BTCUSDT_15m_20261130T153000Z_structure.png` — **当前 structure 样式参考**（新根生成；就是 Step3 会送给 LLM 的 macro 1h + micro 15m 两张图的样式；tests 不依赖）。
- `samples/README.md` — 本说明。

## 已删除（旧根历史样例）

- 旧 `samples/step2/*.png`（旧根 BTC 15m 4 个 preset、BTC/XAUT 1h structure 等 6 张旧图）；**已由新根 2 张 structure 图替代**（见上）；
- `samples/step2/XAUTUSDT_20261130T153000Z.observation.json`（旧根）；
- `samples/step3/BTCUSDT_20261130T153000Z.observation_read.json`（v1.1 旧 live read）与 `samples/step3/audit/...invalid_grounding.json`（旧反例）。
- 这些旧样例的引用仅存在于旧文档/旧记忆（`design-step3-observation-read.md`、`long-term-memory.md`、`platform-freeze.md`、`snapshot-generator.md` 等历史记录）；当前 flow/tests 不依赖。旧 eval/audit 证据保留在 `docs/notes/step3-standalone-*`。

## 如何重建 Step3 输入（样例图由 `scripts/snapshot.py` 只读生成）

```bash
DATA_ROOT=data python3 scripts/snapshot.py BTC --ts 1796052600000 --png --preset structure --out-dir samples/step2 --data-root data
```

> 该命令只读新根，生成 2 张 structure 图（macro 1h + micro 15m）；不写数据根。旧根命令/旧 4 个 preset 样例不再保留。

## 运行输入说明

```python
# runtime: observation_read 自动做以下事（临时目录，不写数据根、不写 samples）
render_observation_chart(symbol, ts, window, observation, preset="structure", out_dir=tmp)
# 然后只把 macro 1h + micro 15m 两张 PNG 传给 LLM
```

- `config/observation_read.yaml`: `image_preset: structure`、`images: true`；`src/stages/observation_read.py` 固定 `("macro","micro")` 两张。
- 旧 `samples/step2` 的 4 个 preset 只是当时 snapshot 示例，**从来不会全部给 LLM**（每步只 2 张 structure）。
