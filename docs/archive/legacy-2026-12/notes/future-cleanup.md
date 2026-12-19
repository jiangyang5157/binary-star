# 未来清理清单（Step1/Step2 冻结后；非 pending，按触发条件执行）

> 2026-12-19 与 Step1/Step2 冻结一起记录。目的：现在保留 reference/测试/legacy 依赖；等 **Step3/full flow finalized + 新根重拉验证通过 + 旧 artifacts 退役** 后，按本表清理。
> 清理原则：**先确认无调用方/无历史依赖、再删**；不改变 Step1/Step2 冻结契约；清理是单独 commit，跑全量 tests/config_validate。

## A. 现在已清（已完成，无需未来动作）

- Step2 文本 digest：`observation_digest`/`_tf_digest`/`build_raw_from_window`、`snapshot.md`、`--source`/`--json` CLI、`source=raw` 文本全景入口（2026-12-19 删除）。
- 本 review 清理：未用 imports/locals、`_apply_cli_env`、`_walk`、`allv`、`_derive` 等死代码；`DERIVED_KINDS` 统一来源；obs_chart 脱离 legacy chart；`samples/*.snapshot.md` 已删除。
- 旧 `feature`/`read`/`decision`/`distill`/legacy chart：**现在不删**（legacy reference/测试）。
- Step3 已新增 `observation_read`（独立于旧 `read`）；旧 `read`/`READ_VERSION`/`read_key`/`market_read.md` 为 legacy，Step4 新 `strategy_decision` 只消费 Observation+`observation_read`；旧 read/decision 的清理随 legacy flow 退役（见 B），不影响 Step3/Step4 冻结契约。

## B. Legacy 旧 flow（触发：Step3 上线并替代旧 `feature/read/decision`，旧 artifacts 确认退役）

| 项 | 说明/前置检查 |
|---|---|
| `src/stages/feature.py`、`read.py`、`decision.py`、`patch.py`、`run.py`、`audit.py`、`simulate.py` | 旧 flow stage；先确认新 Step3→decision/audit/evolution/UI/CLI 全替换、无脚本引用；旧 `read_key`/`decision_key` 可弃 |
| `src/pipeline/distill.py`、`src/pipeline/read.py`、`src/pipeline/chart.py` | 旧特征/读盘/旧图；`obs_chart.py` 已不依赖 chart；旧 `read` 退役后删；`docs/notes/design-distill*.md` 留历史 |
| `src/analyzer/chart_generator.py`、`visual_context_summarizer.py` | 旧 chart 依赖；随 `chart.py` 一起退；`volume_profile.py` **不要删**（Step2 vp.py 复用） |
| 旧图配置：`config/visual.yaml` 的 `volume_profile`/`chart_trendline`/`liquidation_heatmap` 等 | Step2 obs_chart 只用 `chart` 颜色 + dpi；旧 read 退役后精简 |
| legacy 测试：`test_pipeline_chart.py`、`test_pipeline_distill.py`、`test_pipeline_read.py`、`test_distill_v2.py`、`test_stages_simulate.py` 等 | 随旧 flow 删除；确认新 flow 覆盖 |
| 旧 `config/timeframes/*/distill.yaml`、`timeframes/15m_1h/distill.yaml` 软链 | Step2/Step1 不读 distill；Step3 新 read 不依赖后删 |
| `src/pipeline/arbitrate.py`、`scripts/build_mock.py` 等旧多策略 legacy | 旧 artifacts 退场后按需删（已在 platform-freeze 标只读 legacy） |

## C. Legacy 兼容 shim（触发：旧 env/CLI/旧 config 无调用方）

- `BINARY_STAR_PROFILE` / `BINARY_STAR_DATA_ROOT` env 别名（`src/utils/env_switch.py`）；`--profile` CLI 别名；`config/symbols/` legacy fallback 读取（`symbol_config.py` 中）；`strategies/*/symbols/` fallback。
- `key_era: legacy`（`15m_1h`）与旧 hash/版本兼容：旧 artifacts 退役后统一 `key_era: profile`；`READ_VERSION`/`DECISION_VERSION` 旧路径。
- `src/pipeline/data.py`/`history.py` 中仅为 legacy `feature` 保留的 lookback/hash 辅助（`window_hashes` 的 derived 摘要等）——**Step2 observation key 仍用 window_hashes**，不能随 legacy 删；需先迁移 Step2 key 再谈。
- `config/visual.yaml` 中旧 chart 配置（见 B）。

## D. 旧数据/root/样本（触发：全 flow finalize + 新根 `data/` 验证通过）

1. `backtest/`（旧参考根；含旧 feature/read/decision/audit；当前 **保留** 供 review/对照）；`/tmp/bs_*` shadow roots（含 `bs_15m_1h_v2`、`bs_1h_4h_v2`、`bs_single_baseline` 等）。
2. 旧 `docs/notes/data-v1-manifest.json`（标 superseded 保留历史；不算删除对象）；新 manifest `data-vN-manifest.json` 另存。
3. `samples/`：当前 samples 是从旧根只读生成（2026-11-30 15:30 UTC）；新根重拉后用新根重新生成/替换，或保留作历史样例（标注旧根）。
4. 旧根 artifacts：`<old>/<SYM>/{feature,read,decision,audit,patch,advice}`；`backtest/.../runs/`；旧 `observation/`（若旧根写过）；旧 `logs/app.jsonl`。
5. `backtest_*`/旧约定根（`backtest_1h_4h` 等，如存在）、旧 `/tmp/snapshot-*`（runtime 临时目录应自动清理；检查残留）。
6. 旧 `docs/notes/` 历史报告：**保留**（历史依据，不随数据删）；在 README/索引标注 superseded。

## E. 旧脚本/labs/实验（触发：full flow finalize 后评估）

- `scripts/` 中大量旧实验/验证脚本（`distill_v2*`、`validate_v2*`、`vp_read_experiment`、`xaut_vp_oos`、`zone_order_probe`、`cost_aware_order_probe`、`direction_baselines`、`single_strategy_baseline`、`llm_strategy_pilot`、`eval_*` 等）：多数是旧 feature/read 的 reference；**不要现在批量删**。按：仍被 tests/新 flow 引用 → 保留；仅历史实验 → 移 `archive/`/删除并记 git。
- `labs/`（旧实验 prompts/产物）：保留历史或归档。
- 旧 `scripts/build_mock.py`/旧多策略脚本（见 B）。
- **不要删**：`scripts/backfill_archive.py`（新根长历史归档用）、`scripts/freeze_raw_data.py`、`scripts/config_validate.py`、`scripts/data_inventory.py`、`scripts/snapshot.py`、`scripts/calibrate_profile.py` 等新 flow/数据工具。

## F. 功能残留（不是清理，属 deferred feature）

- raw 归档脚本 `scripts/archive_raw.py`（post-finalize 写）；前向采集定时；liquidations 数据源（无公开 API）；长历史 OI/LS/funding 归档回补；`cross_assets` 若未来多品种扩展；Step2 若 Step3 证明需 series（当前不做）。
- 旧 `data/` 新根首次重拉、QA、observation 全量批处理、archive 归档：按 `post-finalize-todo.md`。

## G. 清理前“不要删”核对清单

- Step2 冻结依赖：`src/pipeline/observation/*`、`src/stages/observation.py`、`src/pipeline/obs_chart.py`、`src/pipeline/snapshot.py`、`scripts/snapshot.py`、`config/observation.yaml`、`config/timeframes/*/profile.yaml`（Step1/2 profile）、`src/pipeline/profile.py`、`src/store/history.py`（HistoryCache/window_*）、`src/pipeline/indicators.py`、`src/pipeline/data.py`、`src/stages/common.py`、`config/visual.yaml` 的 `chart` 颜色段、`config/instruments.yaml`。
- Step1 数据/QA：`scripts/freeze_raw_data.py`、`scripts/config_validate.py`、`src/pipeline/data_qa.py`、`src/pipeline/symbol_config.py`、`docs/notes/data-v1.md`、`data-v1-manifest.json`（历史）。
- `src/analyzer/volume_profile.py`（vp.py 使用）；`HistoryCache`/`window_hashes`（observation key 使用）；`config/system.yaml data.cross_assets`。
- 旧 `backtest/` 与旧 artifacts：**等新根验证通过前不要删**；旧 `docs/notes/` 报告保留。

## H. 建议清理顺序（待最终 finalize 后）

1. 新根 `data/` 重拉 → QA/manifest → 全量 observation → 与旧根关键样本对照 → 验证 Step3。
2. 标 `backtest/` 为 superseded；删除旧根 artifacts/shadows/tmp；保留旧报告 + manifest 历史。
3. 删旧 flow + legacy chart/distill/read + 旧测试/旧 config（按 B/C 逐项 grep 确认无引用）。
4. 清理旧脚本/labs（按 E 归档/删除）；简化 env/CLI 兼容层。
5. 更新 README/platform-freeze/long-term-memory/architecture/data-v1 标注退役；跑全量 tests + config_validate + 新根 smoke。

## I. 已执行（2026-12-19；owner 批准，phase 1）

- 已删 `backtest/`（旧参考根 58MB）+ `/tmp` 运行缓存/旧副本；旧 docs/manifests/samples 保留（非运行数据）。
- 未删旧代码（legacy flow/old strategies/old tests 仍被引用）；phase 2 另做。记录见 `cleanup-log-2026-12-19.md`。
- 新根 `data/`（1.2GB）为新 flow 唯一数据根；416 tests 在旧根删除后全过。
