# Snapshot Generator（Observation → runtime overlay PNG；不持久化；**无文本 digest**）

> 2026-12-19 最终版。新 snapshot generator 只消费 **Step 2 Observation**，输出 **JSON metadata + 可选 overlay PNG**。
> **文本 digest（`observation_digest` / `snapshot.md`）已完全删除**：新版本不生成、不使用，相关代码（`_tf_digest`、`observation_digest`、`build_raw_from_window`、`source=raw`/文本全景入口）已移除。旧 `chart.py` / `render_snapshots` / `render_text_snapshots` 仍留给 legacy `stages/read.py`，不属于新 snapshot。

## 决策

1. **默认不落盘图片**：旧 `runs/<run_id>/snapshots/` 会积累 PNG；图可由 Step1 raw + Observation 确定性重建；Step3/报告只在展示时用一次。`render_png=False` 默认；`render_png=True` 时渲染到临时目录（或显式 `out_dir`），用完由调用方清理；不写数据根。旧 `read` 流程不变（临时目录渲染）。
2. **单一输入源：Observation**：不再提供 `source="raw"` / 文本全景；Step3 默认 payload = **Observation JSON（精确数值/source of truth）+ 两周期 overlay PNG（默认 structure）**。文本 digest 与 JSON/PNG 重复、精度不如 JSON，已删除。
3. **入口**：`src/pipeline/snapshot.py::render_snapshot` + CLI `scripts/snapshot.py`；CLI 输出 JSON metadata；`--png` 才渲染；`--out-dir` 指定输出（默认临时目录，`ephemeral=true`）。
4. **不改变旧 key/流程**：PNG/metadata 不进 `read_key`/`observation_key`；不改 `config/visual.yaml`/`chart.py`；`stages/read.py` 继续用旧逻辑；`tests/unit/test_pipeline_chart.py` 仍覆盖旧 chart。

## 用法

```bash
# metadata JSON（不落盘；observation 缺失时内存构建，不写 artifact）
python3 scripts/snapshot.py BTC --ts 1796052600000

# runtime 渲染两周期 overlay PNG（默认临时目录；不写数据根）
python3 scripts/snapshot.py BTC --ts 1796052600000 --png --preset structure
python3 scripts/snapshot.py BTC --ts 1796052600000 --png --preset volatility --out-dir /tmp/snap-demo
```

- 周期/数据根：`--timeframe`/`--profile` + `--data-root`（同其它 stage）。
- **返回字段**（JSON）：`available, symbol, ts, preset, observation_key, observation_built, png{macro,micro}, png_dir, ephemeral, notes`；**无 text 字段**。
- 仅 `--write-observation` 时才落 observation artifact；其余不写数据根。
- PNG 文件名：`<out>/<SYM>_<interval>_<UTC ts>_<preset>.png`。
- 浏览器/dashboard 集成（后续）：`render_snapshot(..., render_png=True, out_dir=temp)` → 返回临时文件 URL/流；用完删除；数值卡片读 Observation JSON。
- 模块 API：`render_snapshot(symbol, ts, cfg=None, render_png=False, out_dir=None, write_observation=False, obs_cfg=None, preset="structure")`。

## Overlay presets（`src/pipeline/obs_chart.py`）

| preset | 画什么 | 不画/备注 |
|---|---|---|
| **structure（默认）** | K线+量+**VP POC/VAH/VAL/zones**+**nearest S/R 1/边**+**EMA 8/21/55**+最近 **BOS/CHoCH**（≤2）+ 现价 | 不画 BB/Fib/round/prior-day/空清算热力/旧 trendline |
| **volatility** | K线+量+VP+nearest S/R(1/边)+**Bollinger(20,2)**（上下轨/中轨/淡填充）+ ATR/squeeze/BB stats | 不画 EMA/Fib/round/prior-day |
| **levels** | K线+量+VP+**S/R top3/边**+**Fib 回撤/扩展**+**round**+**prior-day H/L/POC/VAH/VAL** | 不画 EMA/BB |
| **events** | K线+量+VP+**BOS/CHoCH/breakout**+**divergence** markers（≤2） | 不画满 levels/EMA/BB |

- **数据来源**：K线/量来自 Step1 raw（Observation 不重复存 bars）；VP、S/R、Fib、round、prior-day、BOS/CHoCH、divergences 全部来自 **Observation**；EMA/BB 曲线用 Observation 的 `params`（含 per-tf 覆盖）从 raw 重算，末端值与 Observation 的 EMA/BB 数值一致；**不重算第二套 VP/trendline**。
- **去噪**：右侧标签外置 + 自动防重叠；stats box 只放该 preset 的关键 stats；bounded labels（bands 每侧≤2 标签、Fib 只标 0.382/0.5/0.618/0.786、round 最近 2、prior-day 只标 H/L/POC、结构事件≤2、divergence≤2）。
- **不再画**：空 `liquidation_heatmap`（旧 chart 永远空，噪音）；旧 `trendline`（peak/window 启发式与 Observation 结构不一致）——用 Observation 的 swing/BOS/CHoCH 取代。
- **samples**：`samples/step2/BTCUSDT_15m_..._{structure,volatility,levels,events}.png` + `BTCUSDT/XAUTUSDT 1h_structure`。

## 周期/配置

- snapshot 由 **active profile** 决定（micro/macro interval、窗口、数据根）；每个 timeframe 一张 PNG，同一 visual 配置。
- 周期参数差异走 `config/observation.yaml` / `config/timeframes/<id>/observation.yaml` / 可选 `micro:`、`macro:` 覆盖块（见 design-step2-observation §3.1）；不同 profile 用独立数据根。

## 测试

- `tests/unit/test_observation.py::test_snapshot_generator_observation_json_and_png`：metadata（无 text 字段、内存构建不落盘）、PNG 显式 out_dir（不写数据根）、非法 preset、`write_observation=True` 才落 artifact；并断言 `observation_digest`/`build_raw_from_window` 已不存在。
- `tests/unit/test_observation.py::test_overlay_presets_and_charts`：4 presets 选择、PNG 生成、结构≠波动图、不写数据根。
- 旧 `tests/unit/test_pipeline_chart.py` 继续覆盖 legacy `render_snapshots`/`render_text_snapshots`。
