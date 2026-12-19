# Cleanup log — phase 1（2026-12-19；owner 批准后执行）

> Owner 决定：不再看旧数据；后续头脑风暴/测试都走新架构（`data/`、`observation`、`observation_read`、`strategy_decision`）。本轮按 `future-cleanup.md` 顺序先做 **数据清理**；legacy 代码清理仍是独立 phase 2。

## 已删除（phase 1）

- **`backtest/`**（旧参考根，58MB；旧 raw + feature/read/decision/audit；含旧 artifacts）。删除前确认：新根 `data/` 已通过 Step1/2 QA（17,434 obs）；新 flow 不读取旧根；416 tests 不依赖旧根。
- **`/tmp` 运行缓存/旧副本**：`/tmp/step3_eval_root`、`/tmp/step4_eval_root`、`/tmp/step3_v11_reads`、`/tmp/bn_archive`、`/tmp/step4_ab_ts.json`、`/tmp/step*` 日志/临时评估文件（运行产物；非仓库内容）。
- 未删除（历史/文档/测试 fixture，非运行数据）：`docs/notes/` 历史报告、`docs/notes/data-v1-manifest.json`、`samples/`（旧根生成的小样例，测试/文档仍在用；如需彻底旧根清零可另行替换成新根样例）、`docs/notes/` 下 v1.1/v1.2 eval/audit 文档。
- **旧代码/legacy flow 尚未删除**（见下）。

## 保留（新架构/anchor；不要删）

- 新根 **`data/`**（1.2GB）：180d raw（15m/1h/OI/LS/funding + 近30d taker/top）、17,434 observations、119 条 v1.2 observation_read；`data-v2-manifest.json`。
- Step1/2：`src/store/history.py`、`src/pipeline/observation/*`、`obs_chart.py`、`snapshot.py`、`src/stages/observation.py`、`config/observation.yaml`、`config/timeframes/`。
- Step3：`observation_read.py`、`src/stages/observation_read.py`、`config/observation_read.yaml`、prompt、eval/audit/selection/run 脚本、samples、docs。
- Step4 v0：`strategy_decision/`、`src/stages/strategy_decision.py`、`config/strategy_decision.yaml`、eval 脚本/report；`scripts/backfill_archive.py`（新根长历史）、`freeze_raw_data.py`、`config_validate.py`、`data_inventory.py`、`snapshot.py`、`calibrate_profile.py`。
- 测试：`pytest tests/` 416 passed。

## Legacy 代码 inventory（phase 2；暂保留）

当前 `src/tests/scripts` 引用计数（grep -rl）：
`src.stages.feature` 25、`src.stages.read` 21、`src.stages.decision` 3、`src.stages.audit` 35、`src.stages.patch` 15、`src.stages.simulate` 25；`src.pipeline.distill` 37、`src.pipeline.read` 35、`src.pipeline.chart` 6；旧 `src.strategies.vp_trend`/`vp_range` 各 4。
旧 flow 仍被旧 tests、旧 scripts、dashboard/CLI（部分）与旧实验引用；**不能一键 rm**。`future-cleanup.md` 的 B/C/E 仍是清理清单。

**Phase 2 建议**（单独 commit；先 inventory→删/归档→更新 tests/docs→全量验证）：
1. 旧 flow stages（`feature/read/decision/patch/run/simulate/audit`）与旧 pipeline（`distill/read/chart`）、旧 analyzer chart、旧 strategies；
2. 对应旧 tests（`test_pipeline_chart.py`、`test_pipeline_distill.py`、`test_pipeline_read.py`、`test_distill_v2.py`、`test_stages_simulate.py` 等）与旧 scripts/labs/config（`distill.yaml`、legacy chart 配置）；
3. 注意：`src/analyzer/volume_profile.py`、`HistoryCache`/`window_hashes`、`config/visual.yaml` 的 chart 颜色段、`config/instruments.yaml` 等新 flow 依赖**不要删**；
4. `src/strategies/vp_*` 旧策略：Step4 v0 新 `vp_regime` 不 import 它们；可在确认旧 baseline 报告不再复跑后删除/归档；
5. 旧 step4 baseline 相关旧 `decision` 代码/scripts 等一并待 phase 2 处置；新 `strategy_decision` 保留。

## 验证（after phase 1）

- `pytest tests/` → **416 passed**（旧根删除后仍全过）；`config_validate` → 0/0；`data/` QA 已过；`backtest/` 已不存在；`data/` 1.2GB；仓库 clean（除本 log 的 commit）。
- 结论：**数据层面已干净（旧根已删，新根唯一）；代码层面仍是新/旧并存，phase 2 才做 legacy 代码清理。**

## 追加（同轮 Q/A；safe cleanup）

- 已删本地 `mock/`（592KB，旧 flow mock 数据根；`.gitignore` 忽略；`scripts/build_mock.py` 可重建；tests 不依赖本地 mock）与 `data/logs/app.jsonl`（17 行运行日志：2 条 Dec15 server start + Dec18 Step2；纯日志，可再生成）、根/docs `.DS_Store`。
- `labs/`（6 个旧实验 prompt，24KB；`src/` 无引用，仅 lab scripts/docs 引用）、`backtest_1h_4h/`（20KB，旧 1h_4h profile shadow/test fixture；`test_timeframe_profile`/`test_env_switch` 仍断言默认路径）**保留**，属 phase2 决策。
- `samples/` 6 张 PNG 保留作历史样例；Step3 每次只送 2 张（macro 1h + micro 15m，structure，runtime 临时）；`samples/README.md` 已加说明。

## 追加（samples 清理，2026-12-19）

- 旧根生成的历史 samples 已清理：删除 6 张旧 PNG、旧 `samples/step2/XAUT...observation.json`、旧 `samples/step3/...observation_read.json` 与旧 invalid audit 样例；`samples/step3/` 已移除。
- `samples/step2/BTCUSDT_20261130T153000Z.observation.json` **从新根 `data/` 重新生成**（key `4a6b3077d237`；taker/top 可用；quality 仅 liquidations unavailable），继续作为 `tests/unit/test_strategy_decision.py` fixture；`samples/README.md` 重写为当前状态。
- 验证：`pytest tests/` 416 passed；旧文档中对旧 samples 的引用作为历史记录保留（`cleanup-log` 记录）；当前 flow/tests 不依赖旧样例。
- docs/ 未删：它们是设计历史/决策证据，不是旧根数据；旧实验 docs 建议后续统一归档，不在本轮按“旧根样例”删除。

## 追加（structure 样式样例，owner 反馈后）

- 删除旧图片后 owner 提醒保留“最新 structure 样式”；已用**新根 `data/`** 重新生成 2 张当前 structure 样例并保留：`samples/step2/BTCUSDT_1h_20261130T153000Z_structure.png`（160KB）+ `samples/step2/BTCUSDT_15m_20261130T153000Z_structure.png`（162KB）；ts=1796052600000；由 `scripts/snapshot.py --png --preset structure` 只读生成（不是旧样例；tests 不依赖）。
- 它们就是 Step3 runtime 会送给 LLM 的 macro 1h + micro 15m 两张图样式参考；runtime 仍临时生成、不落盘。
- `samples/README.md` 更新；旧 4 个 preset/旧 XAUT/旧 read 仍不恢复。

## Cleanup 2.0 — Step4 review & tidy（2026-12-19）

- 数据：删除 tracked `data_360/`、`data_720/`、`data_xaut_1h4h/`、`backtest_1h_4h/` 与旧 `research/step4/data_180/`；canonical `data/` 保留（3.0G，gitignored）；Step3 119 reads 归档 `research/step4/archive/step3_reads_180d/`（10M）；tracked files 66,203→699；`.git` 历史仍含旧大文件（可选 filter-repo）。
- 文档：旧 README / 旧顶层 docs / 旧 docs/notes 52 项 / labs → `docs/archive/legacy-2026-12/`；当前入口重写 `README.md`；新增 `docs/notes/step1-4-review-2026-12-19.md`、`TODO.md`；research 归档保留。
- 代码：本轮不删 legacy（旧 dashboard/live 仍依赖）；见 TODO。
- 验证：435 tests passed；config 0/0；0 LLM。


## Tidy 3 — samples / research / legacy configs / timeframes README（2026-12-19）

- `samples/` 拆掉：Observation fixture → `tests/fixtures/step2/`；2 张 structure 图 → `docs/notes/evidence/step2-structure/`；旧 README → `docs/archive/legacy-2026-12/samples-README.md`；旧 `samples/` 删除。
- `research/` 保持顶层独立（不搬 docs）；`research/step4/README.md` 索引。
- `config/strategies/vp_trend|vp_range` 暂留（legacy dashboard/live）；`config/timeframes/*_v2` 暂留（legacy feature/distill + tests）；新增 `config/strategies/README.md`、重写 `config/timeframes/README.md`，明确当前/legacy 边界。
- 435 tests passed；config 0/0；0 LLM。
