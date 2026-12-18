# Snapshot Generator（按需生成；不持久化图片）

> 2026-12-18。目标：保留/增强 snapshot 能力，但**不保存图片**——Step3 LLM runtime 需要图时现场生成；dashboard 报告需要展示图时现场生成；Step2/Step1 数据都可以作为输入。旧 `config/visual.yaml`、`chart.py`（ChartGenerator/VisualContextSummarizer）与旧 read 渲染流程不变。

## 决策（分析 → 推荐/采用）

1. **图片不落盘，只保留 generator**
   - 分析：旧 `backtest/.../runs/<run_id>/snapshots/` 会积累大量 PNG；这些图可由 raw+配置确定性重建；Step3/报告只在展示时用一次；持久化图会让数据根膨胀、版本难对齐、且与 Step2 观测数据重复。
   - 推荐/采用：**默认 `render_png=False`（纯文本）**；需要图时 runtime 渲染到临时目录（或显式 `out_dir`），用完即弃/由调用方清理；不写数据根。`read` 旧流程仍用临时目录渲染（已如此），不引入新持久化。
2. **两种输入源：Step2 observation 或 Step1 raw**
   - `source="observation"`：读已有 / 内存构建 Step2 Observation → 文本观测摘要（trend/momentum/volatility/volume/VP/levels/fib/round/divergences/positioning/cross/regime/quality）；PNG 可选（用同 ts raw bars）。
   - `source="raw"`：只用 Step1 raw → 现有文本全景（K 线+VP 叙述）；PNG 可选。
   - 分析：Step3/LLM 应优先吃 Step2 观测（结构化、稳定）；raw 全景作为补充；报告/调试需要视觉时用 PNG。
3. **入口：模块 + CLI 脚本**
   - 模块 `src/pipeline/snapshot.py`（`render_snapshot`、`observation_digest`、`build_raw_from_window`）+ CLI `scripts/snapshot.py`。
   - 文本默认输出到 stdout；`--json` 给 Step3 runtime/dashboard 集成；`--png` 才渲染图；`--out-dir` 可指定（不指定 → 临时目录，`ephemeral=true`）。
4. **不改变旧 key/流程**
   - snapshot 文本/PNG 不进入 `read_key`/`observation_key`；不修改 `config/visual.yaml`/`chart.py`；`stages/read.py` 继续按旧逻辑渲染。
   - Step3 接入后可按需把 snapshot 文本/图片加入 prompt；dashboard 在展示时调用 `render_snapshot(..., source="observation", render_png=True)`。

## 用法

```bash
# Step2 observation → 文本摘要（默认；不落盘图片；observation 缺失时内存构建，不写 artifact）
python3 scripts/snapshot.py BTC --ts 2026-11-30T15:30:00Z --source observation

# Step1 raw → 原文本全景（VisualContextSummarizer）
python3 scripts/snapshot.py BTC --ts 2026-11-30T15:30:00Z --source raw

# 需要图时现场渲染（默认临时目录；不写数据根）
python3 scripts/snapshot.py BTC --ts ... --source observation --png
# overlay preset（observation 源）：structure(默认)/volatility/levels/events
python3 scripts/snapshot.py BTC --ts ... --source observation --png --preset volatility
# 指定输出目录（仍由调用方管理/清理）
python3 scripts/snapshot.py BTC --ts ... --png --out-dir /tmp/snap-demo

# JSON（含文本与 PNG 路径；供 runtime/dashboard）
python3 scripts/snapshot.py BTC --ts ... --json
```

- 周期/数据根：`--timeframe`/`--profile` + `--data-root`（新命名，同其它 stage）。
- 返回字段：`available, symbol, ts, source, preset, observation_key, observation_built, macro_text, micro_text, observation_text, global_text, png{macro,micro}, png_dir, ephemeral, notes`；PNG 文件名 `<SYM>_<interval>_<UTC ts>_<preset>.png`。
- 仅当 `--write-observation` 时才落 observation artifact；其余不写数据根。
- 浏览器/dashboard 集成（后续）：API 调用 `render_snapshot(..., render_png=True, out_dir=temp)` → 返回临时文件 URL/流；用完删除。

## Step3 默认 payload（2026-12-19 决策）

- **默认 = Observation JSON + 两周期 overlay PNG（structure）**；**不再默认放文本 digest**（`snapshot.md` / `observation_digest`）：有了图后它与 JSON/PNG 重复，精确数值以 JSON 为准。
- `observation_digest` 文本仅保留 CLI 调试/人工快速查看（`--source observation` 无 `--png`；`--json` 给 runtime）；samples 里已移除 `.snapshot.md`，只留 JSON + PNG。
- dashboard：数值卡片/表来自 JSON，图来自 `render_snapshot(..., render_png=True)`；文本摘要可选不默认。

## Overlay presets（`source=observation` 的 PNG；Step2 重新设计后的图）

旧 `chart.py`（mplfinance+自算VP+trendline+清算热力）只保留给 `source=raw` / legacy read；**observation PNG 改用 `src/pipeline/obs_chart.py`**：

| preset | 画什么 | 不画/备注 |
|---|---|---|
| **structure（默认）** | K线+量+**VP POC/VAH/VAL/zones**+**nearest S/R 1/边**+**EMA 8/21/55**+最近 **BOS/CHoCH**（≤2）+ 现价 | 不画 BB/Fib/round/prior-day/空清算热力/旧 trendline |
| **volatility** | K线+量+VP+nearest S/R(1/边)+**Bollinger(20,2)**（上下轨/中轨/淡填充）+ ATR/squeeze/BB stats | 不画 EMA/Fib/round/prior-day |
| **levels** | K线+量+VP+**S/R top3/边**+**Fib 回撤/扩展**+**round**+**prior-day H/L/POC/VAH/VAL** | 不画 EMA/BB |
| **events** | K线+量+VP+**BOS/CHoCH/breakout**+**divergence** markers（≤2） | 不画满 levels/EMA/BB |

- **数据来源**：K线/量来自 Step1 raw（Observation 不重复存 bars）；VP、S/R、Fib、round、prior-day、BOS/CHoCH、divergences 全部来自 **Observation**；EMA/BB 曲线用 Observation 的 `params`（含 per-tf 覆盖）从 raw 重算，末端值与 observation 的 EMA/BB 数值一致；**不重算第二套 VP/trendline**。
- **去噪**：右轴标签防重叠外置（逐标签避让）；文字 box 只放该 preset 的关键 stats；bounded labels（bands 每侧≤2 标签、Fib 只标 0.382/0.5/0.618/0.786、round 最近 2、prior-day 只标 H/L/POC、结构事件≤2、divergence≤2）。
- **不再画**：空 `liquidation_heatmap`（旧 chart 永远空，噪音）；旧 `trendline`（peak/window 启发式与 Observation 结构不一致）——用 Observation 的 swing/BOS/CHoCH 取代。
- **输出**：`<out>/<SYM>_<interval>_<UTC ts>_<preset>.png`；macro/micro 各一张；默认临时目录（`ephemeral=true`），不写数据根。
- **raw 源 PNG**：保持旧 chart（对照/legacy），不接受 preset（`preset` 返回 null）。
- **samples**：`samples/step2/BTCUSDT_15m_..._{structure,volatility,levels,events}.png` + `1h_structure` 样例。

## 周期/配置

- snapshot 由 **active profile** 决定（micro/macro interval、窗口、数据根）；不单独维护 second snapshot 配置。
- 文本快照：`observation` 源固定「macro 块 + micro 块 + 全局块（levels/positioning/cross/regime/quality）」；`raw` 源输出两周期全景（VisualContextSummarizer）。PNG 每个 timeframe 一张（同一 `visual.yaml`）。
- 周期参数差异走 `config/observation.yaml` / `config/timeframes/<id>/observation.yaml` / 可选 `micro:`、`macro:` 覆盖块（见 design-step2-observation §3.1）；不同 profile 用独立数据根。

## 测试

- `tests/unit/test_observation.py::test_snapshot_generator_observation_raw_and_png`：observation 文本（内存、不落盘）、raw 文本、PNG 显式 out_dir（不写数据根）、`write_observation=True` 才落 artifact。
- 旧 `test_pipeline_chart.py` 继续覆盖 `render_snapshots`/`render_text_snapshots`。
