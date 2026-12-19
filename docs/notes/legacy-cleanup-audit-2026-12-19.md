# Legacy cleanup audit — 2026-12-19（只审计，未删除）

> **Historical（已执行；2026-12-19 后续注）**：本文上半部分是**清理前**的 inventory（"本轮没有删任何文件"、可清理/保留清单当时状态）；Phase A+B+C 已执行，见文末「执行结果」。文中仍出现的 `live_runner`/`guardian_adapter`/`v2.js`/`*_v2.html`/`api/step4.py`、`research/step4/archive/step3_reads_180d` 等均已不存在；当前状态见 [`README.md`](../../README.md)、[`TODO.md`](../../TODO.md)。保留本文作清理记录，勿据此再删当前模块。

> 目标：清掉旧 Sniper/LLM/旧 dashboard/旧数据/旧文档，只保留 **0-LLM 新架构**：
> `history → observation → strategy_decision/portfolio_decision → ExecutionRunner → BinanceMarginBroker/LiveLoop → actual audit`。
> 本文件是 inventory；**本轮没有删任何文件**；等 owner 确认后按阶段执行。

## 0. 规模快照

- repo tracked files 763；tests 461；`data/` 3.0G；`data_15m/` 416M；`research/` 15M；`docs/` 3.5M；`venv/` 421M（本地，不 tracked）；`.git` 515M。
- `data/`：canonical 30m root；`data_15m/`：15m pilot（30d）research root，gitignored。
- 旧根 `backtest/`、`data_360/`、`data_720/`、`data_xaut_1h4h/` 已在此前清理；当前没有旧数据根。

## 1. 可以清理（legacy，新 live 路径不依赖）

### A. 旧执行 / Sniper（代码）
- `src/execution/live_runner.py`、`loop.py`、`gate.py`、`guardian_adapter.py`、`exit_policy.py`、`adapter.py`
  - 旧 Loop/Guardian/LiveRunner/退出阶梯/`MarginOrderExecutor` 适配；
  - 新路径用：`live_loop.py`、`execution_runner.py`、`exit_policies.py`、`binance_broker.py`、`ledger.py`、`reconciler.py`、`paper_broker.py`、`paper_replay.py`。
- 旧 `src/execution/executor.py` **不要删**（新 `ExecutionRunner` 用 `ExecutorConfig`）；`exit_policies.py` 同理不是旧 `exit_policy.py`。

### B. 旧 dashboard（路由 / 页面 / JS）
- 旧 API 模块：`src/dashboard/api/audits.py` (`/api/performance`, `/api/trades`)、`loop_control.py` (`/api/loop/*`)、`pipeline_api.py`；`core.py` 中的 `/health`、`/gate`、`/sessions`、`/pulse-history`、`/stream`、`/decisions/{filename}`、`/audits/*`、`/jobs/*`；`/api/audits/status|run|stop` 等旧任务接口。
- 旧模板（未 routed）：`live.html`、`run.html`、`logs.html`、`decisions.html`、`decision.html`、`performance.html`。
- 旧 JS：`run.js`（118K）、`live.js`、`logs.js`、`decisions.js`、`decision.js`、`performance.js`（合计约 236K）。
- **保留**：`base.html`、`*_v2.html`、`tools.html`；`v2.js`、`v2.css`、`tools.js`、`app.css`、`favicon.svg`；`dashboard/api/step4.py`、`tools.py`、`core.py` 的 `/api/logs`（需拆出）。

### C. 旧 LLM / Step3 / evolution / 旧 feature-read-decision（0 LLM 不需要）
- stages：`feature.py`、`read.py`、`decision.py`、`patch.py`、`run.py`、`simulate.py`、`audit.py`、`observation_read.py`、`paper_replay.py`（旧 stage，新 `execution/paper_replay.py` 不是它）。
- pipeline：`distill.py`、`read.py`、`chart.py`、`arbitrate.py`、`evolution.py`、`observation_read.py`、`obs_chart.py`、`config_patch.py`、`override_patch.py`、`eval_v2.py`、`data_qa.py`、`snapshot.py`。
- `src/infrastructure/ai/*`、`ai_client.py`、`ai_factory.py`（仅旧 LLM 链使用）。
- `src/analyzer/chart_generator.py`、`visual_context_summarizer.py`；**保留** `src/analyzer/volume_profile.py`（新 `pipeline/observation/vp.py` 依赖）。
- `src/strategies/vp_trend`、`vp_range` 旧策略；`config/strategies/vp_*`；`config/prompts/*`、`observation_read.yaml`、`visual.yaml`、`exit_policy_schema.yaml`。
- `config/timeframes/15m_1h_v2`、`1h_4h_v2`（旧 feature/LLM）；`1h_4h` 仅研究 profile（无 root，保留/归档由 owner 定）。
- 旧 tests（随旧模块删）：`test_dashboard_flow.py`、`test_dashboard_js_runtime.py`、`test_execution_adapter.py`、`test_execution_loop.py`、`test_gate.py`、`test_guardian_adapter.py`、`test_live_replay.py`、`test_pipeline_*`、`test_stages_simulate.py`、`test_trailing_overlay.py`、`test_visual_context_summarizer.py`、`test_distill_v2.py`、`test_eval_v2.py`、`test_ai_factory.py`、`test_deepseek_adapter.py`、`test_patch_evolution.py`、`test_override_patch.py`、`test_read_trace.py`、`test_strategy_bundle.py` 等；`test_dashboard_api.py` 需拆分（旧 health/gate/sessions 部分删除，`/live` 页面断言留）。
- 旧 scripts：`llm_strategy_pilot`、`eval_llm_strategy_pilot`、`run_step3_standalone_reads`、`select_step3_standalone`、`eval_observation_read`、`step3_llm_classifier`、`stage1/2/3_*`、`v2_read_ab`、`vp_read_experiment`、`xaut_vp_oos`、`shadow_experiments`、`validate_*` 旧、`build_mock`、`calibrate_profile` 等；**保留** `step4_*` research、`backfill_archive`、`config_validate`、`data_inventory`、`log_query`、`freeze_raw_data`、`eval_strategy_decision`、`snapshot`（若仍用）等新链路脚本。

### D. 可选数据清理（研究/旧 LLM；不是 live 必需）
- `data_15m/`（416M）：15m pilot root（30d；pilot report 已在 `research/step4/reports/step4-grid15m-v1-pilot.md`）。**不参与 30m live**；若短期不做 full 15m，可删；raw history 可重建。
- `research/step4/archive/step3_reads_180d/`（10M）：旧 Step3 read 实验归档；0 LLM 后可删/归档；旧 `docs/notes/step3-*` 同。
- `/tmp/bs_*` QA 截图/日志/旧 pid：本地临时，可清。
- `venv/`（421M，本地不 tracked）：环境，不删也行；不属于清理范围。
- `.git` 515M 历史大文件：可选 `git filter-repo`；不是功能清理，先不动。

## 2. 不能删 / 先要解耦（blockers）

### 新 live 必须保留（核心）
- 新 execution：`binance_broker.py`、`brokers.py`、`decision_sources.py`、`execution_runner.py`、`executor.py`、`exit_policies.py`、`intents.py`、`ledger.py`、`live_loop.py`、`paper_broker.py`、`paper_replay.py`、`reconciler.py`、`sizing.py`。
- 新 stages：`history.py`、`observation.py`、`strategy_decision.py`、`portfolio_outcome_audit.py`、`execution_outcome_audit.py`、`common.py`。
- 新 pipeline：`pipeline/observation/*`、`pipeline/strategy_decision/*`（含 `portfolio.py`/`portfolio_output.py`，动态加载，**不要漏**）、`pipeline/{data,profile,symbol_config,indicators,models,overrides,execution_outcome_audit}.py`、`src/analyzer/volume_profile.py`（observation.vp 依赖）。
- `src/store/*`、`src/utils/*`、`src/infrastructure/binance/{margin_client,net_config}.py`、`src/infrastructure/exchange/*`、`src/infrastructure/binance/client.py`（history 抓取依赖）。
- config：`system.yaml`、`observation.yaml`、`strategy_decision.yaml`、`execution.yaml`、`instruments.yaml`、`strategies/ema_adx_band_btc_v1.yaml`、`strategies/ema_macro_trend_xaut_v1.yaml`、`timeframes/15m_1h/**`、`timeframes/15m_1h_m15/**`。
- dashboard：`server.py`、`api/step4.py`、`api/tools.py`、`base.html` + `*_v2.html` + `tools.html`、`v2.js`、`v2.css`、`tools.js`、`app.css`、`favicon.svg`。
- tests：new live/step4/dashboard/logging/observation/strategy/portfolio/execution core 等；`test_live_broker.py`、`test_execution_core.py`、`test_logging_flow.py`、`test_step4_dashboard.py`、`test_dashboard_tools.py` 等。
- `data/`：3.0G raw + observations（34,655 BTC / 12,161 XAUT）+ 新 decisions/audits/ledger 必须保留；不要清。
- `research/step4/reports` 与 `research/step4/grid15m` 是研究证据/复现；建议保留（可归档，不要无脑删）。
- `docs/notes/` 当前设计（live-a、multi-symbol-live、logging-design、decision-grid、order-management-architecture等）保留；旧 docs 可归档。

### 需要先解耦（现在删会坏新页面）
1. **`base.html` 仍加载 `app.js`**；`app.js` 不只 helpers，还会启动旧 `/api/health` + `/api/gate` poll 和 `/api/stream` SSE；`tools.js` 还依赖 `BSv2.getJSON`/`util` 并请求 `/api/health` 取 symbols。  
   → 不能直接删 `app.js` / `/api/health` / `/api/gate` / `/api/stream`；先抽出 `shell.js`（helpers/nav/mobile），`tools.js` 改读 `/api/bindings`/`/api/data` 的 symbols，去掉旧 SSE/poll，再删旧 core routes。
2. **`core.py` 混合新 `/api/logs` 与旧 routes** → 先把 logs 拆到独立 router，再删旧 `/health|gate|sessions|pulse-history|stream|audits|jobs`；`server.py` 同时 include 旧 `audits.py`/`loop_control.py`/`pipeline_api.py`。
3. **`pipeline/strategy_decision/builder.py` 仍 `from src.pipeline.observation_read import validate_read_*`**（即使 read_mode none）→ 要先去掉 Step3 read 依赖/把 validator 移走，才能删 `observation_read.py` / `stages/observation_read.py` / `config/observation_read.yaml` / prompts。
4. **`pipeline/symbol_config.py::executor_cfg()` 仍 import `execution/guardian_adapter.ExecutorCfg`**（旧）→ 新 `execution/executor.py` 不依赖它；去掉/替换这个函数后才能删 `guardian_adapter.py`；`load_symbol_config` 仍被新路径用。
5. **`src/store/keys.py::strategy_hash()` 仍 import `strategies.base`** → 删旧 `strategies` 前先处理这个旧 hash helper（或保留 `strategies/base.py`）。
6. **`tests/unit/test_timeframe_profile.py`、`test_env_switch.py`、`test_dashboard_api.py` 等仍断言旧 profile / 旧 API / 旧页面** → 清理时同步改测试；`15m_1h_v2`、`1h_4h_v2`、`1h_4h` 不能先删。
7. **`config/strategies/ema_*` / `config/timeframes/15m_1h*` / `strategy_decision` package** 是新路径；不要把整个 `pipeline/strategy_decision/` 或 `config/strategies/` 当旧代码删。
8. `src/dashboard/api/tools.py` 是新 Tools 页面依赖；不要和旧 `api/pipeline_api.py` 一起删。

## 3. 建议执行顺序（每步一个 commit + tests/config_validate）

- **Phase A（低风险）**：清旧 JS/旧模板/旧 `api/audits.py|loop_control.py|pipeline_api.py`（若已无 routed page）+ 旧 tests；**先做 `app.js` shell 拆分**，否则新页面会继续后台打旧 `/api/health|gate|stream`。
- **Phase B**：拆 `core.py`（保留 `/api/logs`）；删旧 `live_runner/loop/gate/guardian_adapter/exit_policy/adapter` 与 `/api/health|gate|sessions|stream|audits|jobs`；把 `tools.js` 改到新 symbols 来源；改 `test_dashboard_api`。
- **Phase C（LLM/Step3）**：去 `builder` read 依赖、`symbol_config.executor_cfg` 旧 import、`keys.strategy_hash` 旧 strategies；删旧 stages/pipeline/AI/analyzer chart/strategies/vp_* + 旧 config/prompts/observation_read/visual/exit_policy_schema + 旧 scripts/tests；保留 `analyzer/volume_profile.py`。
- **Phase D（数据/文档）**：决定 `data_15m`（416M）和 `research/step4/archive/step3_reads_180d`（10M）去留；清 `/tmp/bs_*`；旧 docs 移 `docs/archive/`；**canonical `data/` 不删**；`research/step4/reports`/当前 docs 保留。
- **Phase E（可选）**：`git filter-repo` 清 git 历史大文件（谨慎；不改写历史除非明确要求）。

## 4. 我建议的“先删/后删”

- **立即可以（确认后）**：旧 JS/旧模板/旧 API 模块/旧 tests（先做 app.js 拆分）；旧 scripts/labs/prompts；旧 LLM stages/pipeline/AI/analyzer chart/vp 策略（按 Phase C 依赖顺序）。
- **先别删**：`app.js`/`app.css`/`tools.js`/`base.html`/`core.py`（混合）、`observation_read` validator/`guardian_adapter` import/`strategies.base`/旧 profiles 的测试、`data/`、当前 `docs/notes` 设计、`research` 报告。
- **可选删除以省空间**：`data_15m`（416M）、`research/step4/archive/step3_reads_180d`（10M）、`venv`（421M，本地）；**不建议**为省空间删 canonical `data`（3.0G；重拉+重建 observation 很贵）。


## 执行结果（2026-12-19 第二轮；owner 同意后）

- **Phase A done**：`app.js` → `shell.js`；新 base 不再打旧 `/api/health|gate|stream`；`tools.js` 用 `/api/bindings`；新增 `/api/meta`；`/api/logs` 独立 `api/logs.py`；删旧 `core.py/audits.py/loop_control.py/pipeline_api.py`、旧 templates（live/run/logs/decisions/decision/performance）、旧 JS（run/live/logs/decisions/decision/performance/app）、旧 dashboard tests。旧 `/api/health|gate|sessions|stream|pulse-history|performance/trades/loop` 不再注册。
- **Phase B done**：删旧 execution（live_runner/loop/gate/guardian_adapter/exit_policy/adapter）、旧 stages（feature/read/decision/patch/run/simulate/audit/observation_read/paper_replay）、旧 pipeline（distill/read/chart/arbitrate/evolution/observation_read/obs_chart/config_patch/override_patch/snapshot/eval_v2/data_qa）、旧 analyzer chart/visual、`src/infrastructure/ai*`、旧 strategies vp_*；删旧 configs（prompts/observation_read/visual/exit_policy_schema/vp_* profile v2）、旧 scripts/旧 tests；`builder.py` 去 Step3 read，`strategy_decision` 去 read stage；`symbol_config` 去 guardian import；`keys` 精简为当前 key 公式 + `audit_params.py` 保留 audit hash 兼容；`cost_model` 不再依赖旧 exit_policy。
- **Docs**：旧 Step3/旧数据/reuse/QA/cleanup docs 移入 `docs/archive/legacy-2026-12/notes/`；`docs/order-management/` 移入 archive。
- **Data**：canonical `data/` 未删；`data_15m/` 保留（416M，15m pilot；owner 决定是否删）；旧 `research/step4/archive/step3_reads_180d` 待/已清理；`venv` 本地保留。
- **验证**：`pytest tests/` → 203 passed；config_validate 0/0；新 dashboard/API smoke。test 数减少 = 旧 legacy tests 移除（非丢新能力）。
