# 平台冻结记录（2026-12-18；Step1/Step2 最终冻结 2026-12-19）

**状态：FROZEN（Step 1 Data v1 + Step 2 Observation v1 已 FINALIZED/FROZEN；等 Step3 设计）。** 最终 review/冻结证据见 `step1-step2-final-review.md`；未来清理见 `future-cleanup.md`。 无 pending action；单策略架构、A′ 配置/overrides、LLM raw trace、prompt 归属与清理均已落地。生产数据根 `backtest/` 未动；默认 profile 仍 legacy `15m_1h`；v2 profiles 仅研究 shadow；实盘未开启；无自动任务/定时任务在跑。

## 冻结时的架构阶段

- **配置/overrides（A′，P0–P1c）**：`config/instruments.yaml` = symbol 注册表 + 品种/执行/exit 基线；`config/strategies/<name>/overrides/<SYM>.yaml` = 唯一 per-strategy×symbol override（`strategy/execution/exit_policy/read/外部域`；可选 `default.yaml`）；旧 `config/symbols/` 与旧 `strategies/*/symbols/` 已删除（读取 fallback 仅兼容）；`apply/evolution` 只写统一 override 文件；`strategy_hash` 含策略逻辑+策略参数+prompt+profile，不含 exit/execution override（由 audit/exit hash 捕获）。
- **单策略 workflow（P2a–P2e、P3b、P3c）**：活跃入口全部单策略：CLI `--strategy`、`/api/run*`/`/api/backtest/plan` 的 `strategy`、`/api/core` job `single_strategy`、`/api/loop/start` 的 `strategy`、前端 radio 单选、live loop 单策略；多 enabled 未显式指定报错；单策略 decision 直接 action，不走跨策略仲裁；`DECISION_VERSION` **不 bump**（兼容 shape：`strategies` 单 entry + `strategy`/`mode:"single"` + 单 `actions`）。
- **冻结只读的 legacy**：`src/pipeline/arbitrate.py`（旧多策略仲裁）、`scripts/build_mock.py`（旧多策略 mock）、`build_decision/run_one/run_many` 的 list API、旧多策略 artifacts；旧 patcher 模块已删除（`effective_exit_values` 归入 `symbol_config.py`）。
- **LLM 可观测性（raw trace）**：read artifact 增 `llm{raw_text,reasoning_content,usage,finish_reason,attempts,prompt_text,temperature,response_format}` + `read.fallback/fallback_reason`；不改 `read_key/READ_VERSION`；空/解析失败/API 异常重试 1 次；fallback 不缓存；旧 reads 兼容（旧 2834 reads 无 raw，不回填；旧 fallback 访问时重试）。图片仅 `visual_hash`+`prompt_text` 文本，未存 PNG。
- **Prompt 归属**：全局 `config/prompts/` 仅 `market_read.md`（read 合同，冻结不动）、`evolution_advice.md`（进化建议，已优化）；策略 prompt 在 `config/strategies/<name>/prompt.md`（`config.prompt` 可指向策略目录内文件；进 `strategy_hash`；`strategy_kind` rule|classifier|llm 已支持但未接决策流）；实验 prompt 在 `labs/prompts/`；per-symbol 仅预注册 variant，不做 free-text。
- **验证状态**：全量 **377 tests pass**；`scripts/config_validate.py` 0 err/0 warn；`profile validate` 四 profile OK；raw QA `ok=true`（manifest）；1/4 单策略 baseline（0 LLM，329 ts）与 v2 read A/B（20 次调用）已归档。

## 冻结前的证据结论（决定不再投入方向 LLM）

- 方向无稳定 edge：read 审计、LLM-as-strategy/classifier 失败、v2 read A/B（N=20）方向准确率仍远低于 base（macro 22–44% vs base 55–62%；micro 12.5–37.5%）。
- v2 富输入未带来方向提升；prompt 中位 28.8k chars / ~10.7k input tokens，成本高。
- 单策略 baseline：vp_trend 49 单/28 closed，net −3.19R（gross +7.39 / fee +10.58）；vp_range 1 单 −1.26R；单策略本身不产生 edge；费用是最大漏损（fee/closed ≈ 0.38R）。
- 方向 LLM 路线**不扩投入**；若继续，只做新假设的非方向（rv24/LS/OI → 波动/风险/regime）或 prompt 块级 ablation，并控制预算；满 6–8 周无新证据则归档方向 LLM。

## Prompt 优化规则（本轮执行标准）

1. 删除不改变行为、边界或输出的措辞；**不牺牲安全约束、异常路径或失败处理**。
2. 祈使句 + 具体名词/动词 + 关键约束前置。
3. 本轮落地：
   - `evolution_advice.md`：重写为硬约束优先、可执行；修正旧“与其它策略按 RR 仲裁”与费用口径（当前 0.001/边）为单策略评估（不参与 read/decision key，安全）。
   - `labs/prompts/*.md`：按同规则收紧；约束/枚举/数值门限全部保留。
   - `market_read.md`：**冻结期不改**——prompt 文本进 `read_key`；任何改动都会使全部旧 reads/decisions 失效，需要 `READ_VERSION` bump + 重读 LLM 预算。优化稿放 `labs/prompts/market_read_v2_proposed.md`（未启用）；解冻后按版本迁移评估。

## 本轮全局 code review 清理

- 过期注释/路径文案修正到 A′ 布局：`symbol_config.py`、`strategies/base.py`、`stages/common.py`、`execution/exit_policy.py`、`execution/executor.py`、`stages/patch.py`、`scripts/validate_costs.py`、`pipeline/__init__.py`、`dashboard/api/pipeline_api.py`（标 LEGACY 默认）。
- 旧多策略残留文案/逻辑：`evolution.py` 的 prompt/协议去掉无条件仲裁源码与“其它策略参与仲裁”表述（仅在 legacy `other_versions` 时附仲裁源码）；`decision.py` 单策略直接 action，不再调用 `arbitrate`；`arbitrate.py`/`build_mock.py` 标 LEGACY 冻结保留。
- 无行为变更项与有行为变更项已区分；未删除旧 artifacts/legacy 读取 fallback（只读兼容）；未动 `config/prompts/market_read.md`。
- override `meta` 清理：删除 `config/strategies/vp_trend/overrides/XAUTUSDT.yaml` 的迁移 note；约定 meta 仅放真实结构化信息（rationale/owner），空 meta 不落盘，迁移/历史写 git；`override_patch` 不再生成空 `meta: {}`。

## Step 1 Data v1 收口（2026-12-18）

- 契约/QA/切换：`docs/notes/data-v1.md`、`docs/notes/data-v1-manifest.json`、`config/timeframes/README.md`；`scripts/freeze_raw_data.py` / `src/pipeline/data_qa.py`（只读 QA + sha256）。
- API 数据与限制：klines/OI/LS/funding 保留并补 taker LS、top LS 账户比（新根）；liquidations 固定 `false`+注释（无公开接口，按缺失）；API 限制写入 `system.yaml`/`history.py`/client。
- 周期切换：`profile status`、`profile use --print-env`、env 覆盖警告、research/shadow 标记、`default_data_root`、`history --profile/--data-root` + 约定根。
- symbol 切换：`history` 多 symbol + `instruments.yaml` 注册校验；短名/全名解析。
- 存储：保持 `<root>/<SYMBOL>/history/<iv>.jsonl` + `derived/<kind>.jsonl`（append-only、first-write-wins、只收已收盘）；新增比例类不进 legacy 窗口/hash（旧 key 不变）。
- 自评 Step 1：**9/10**；10/10 残留：raw 归档包（仓库外持久化）、旧根新增比例类不可回补、所有 stage 的单命令 `--profile/--data-root`、前向采集/长历史自动联动。

## 命名/切换收口（2026-12-18）

- env：`TIMEFRAME_PROFILE` / `DATA_ROOT`（项目无关；旧 `BINARY_STAR_*` 兼容 fallback；新名优先）；CLI：所有 stage/loop/dashboard 支持 `--timeframe`（别名 `--profile`）+ `--data-root`。
- `profile use --print-env` / `status` 使用新名并识别 legacy alias；脚本 `backfill_archive`/`calibrate_profile`/`eval_profile_run`/`llm_strategy_pilot` 支持 `--timeframe` 别名。
- Step 1 自评 **9.5/10**；归档脚本、旧数据删除→重拉→归档、前向采集全部记入 **`docs/notes/post-finalize-todo.md`**（非 pending；全 flow finalize 后执行）。

## Step 2 Observation v1（2026-12-18，新增，未接 Step3）

- 新独立 Step2：`src/stages/observation.py` + `src/pipeline/observation/` + `config/observation.yaml`；分组 JSON（timeframes.micro/macro + levels/positioning/regime/quality）；独立 `observation` artifact，不改旧 `feature`/`read`/`decision` key；旧根只读 smoke 验证（27.4KB/obs、0.13s）。详见 `design-step2-observation.md`。
- 旧 flow 仍走 legacy `feature`；Step3 接入后再切新 observation；旧数据/重拉/归档仍在 post-finalize TODO。
- 新 snapshot 无文本 digest（2026-12-19）：`observation_digest`/`snapshot.md`/`source=raw` 文本全景已删；`render_snapshot` 仅 Observation JSON metadata + overlay PNG；CLI 输出 metadata JSON、`--png` 才渲染；旧 chart/read 仅 legacy。
- Step2 增强（同日）：Stoch RSI、session/day VWAP、Fib/整数关口、BOS/CHoCH、更多 K 线形态、跨品种 BTC↔XAUT（Step1 `data.cross_assets`）；Snapshot generator（`scripts/snapshot.py`，默认不保存图）；数据清单 `data-inventory.md`。
- Step2 选择性启发式配置化 + Observation overlay charts（2026-12-19）：`levels.weights`/`volume_profile.touch_bars`/`fibonacci.basis`/`round_numbers.tiers`/`patterns.thresholds`/`cross.state_corr_*` 进 config（默认=旧行为；obs key 随之变化）；`src/pipeline/obs_chart.py` + `--preset structure|volatility|levels|events`；observation PNG 改用 Observation overlays（VP/S/R/Fib/round/prior-day/BOS/divergence；K线/量仍 raw；无视空 liquidation/旧 trendline；`source=raw` 快照入口已随后删除，旧 chart 仅 legacy read 使用）；samples 重生成（ts=2026-11-30 15:30 UTC）并加图；samples README/snapshot/design 更新。
- 批次缓存/并行（2026-12-19）：`HistoryCache` + `run(workers=N)`（fork 进程池；小批量自动单进程）；CLI `--workers`；24 ts 实测 0.72s@4 vs 旧 4.5s；输出与单 ts 一致（测试）。配置支持 `micro:`/`macro:` 覆盖块；默认两周期共用参数集（快照同 schema、PNG 各一张；文本 digest 已删除）。

## 未决 / 可选（非 pending）

- 全量单策略 baseline：`python3 scripts/single_strategy_baseline.py --every 1`（0 LLM，约 6 分钟；可选归档）。
- 若解冻：先写新假设 + 预算；非方向（波动/风险/regime）或 prompt 块级 ablation；LLM/classifier 策略接入按测试/策略；`DECISION_VERSION`/旧多策略字段清理仅在旧 artifacts 退场时做。

## 解冻清单

1. 写明新假设、评估指标与 LLM 预算；确认不重复已否证方向路线。
2. 变更 prompt/参数/版本时同步 bump 对应版本（`READ_VERSION` 等）；验证旧 artifacts 兼容或明确迁移。
3. 跑全量 tests + `config_validate.py` + 相关 shadow；更新 `long-term-memory.md` 与架构记录；保持 `backtest/` 主根可回滚。

## Step 1 + Step 2 最终冻结（2026-12-19）

- **状态：Step 1 Data v1 与 Step 2 Observation v1 FINALIZED / FROZEN，等 Step3 设计。** 冻结基线 = 本次 final review 提交（`git log -1`）；上一功能基线 `497e20e9`。
- 最终 review 重点：symbol 短名/全名/注册/跨品种；大/小周期（profile、micro/macro、窗口边界、per-tf 覆盖、1h_4h 合成根 e2e）；snapshot/obs_chart 周期无关；契约/key/version；批量缓存并行；no-lookahead。
- 本轮 review 修复/清理：`profile.validate_timeframe_pair` 拒绝 `macro<micro`（防未来 bar）；cross 配置一致性校验（obs assets ⊆ 注册 ∪ system.cross_assets）；关闭 cross 不读 peer/不纳入 key；obs_chart 脱离 legacy chart；unused imports/locals、`_apply_cli_env` 等死代码清理；`DERIVED_KINDS` 单一来源；`ensure_history` macro fallback 修正；新增 1h_4h e2e + 非法周期测试。详见 **`step1-step2-final-review.md`**。
- 验证：全量 tests（见 review 记录/提交）、`config_validate.py` 0 err/0 warn、`profile validate` 四 profile OK、observation/snapshot smoke、data_inventory、1h_4h e2e。
- 未来清理：**`future-cleanup.md`**（旧 flow/chart/distill/read、旧根/artifacts/shadows、env/CLI 兼容 shim、旧脚本/labs、samples 等；含触发条件与不要删清单）。
- 冻结规则：不改 Step1 raw 契约 / Step2 Observation v1 schema·key·config 默认值·snapshot/presets；需要改 → 显式解冻 + bump 版本；重拉新 raw/Step3 只读消费/legacy 清理不视为解冻 Step1/2（清理按 future-cleanup 单独评审）。

## Step 3 observation_read FINALIZED（2026-12-19）

- **状态：Step3 `observation_read`（LLM，strategy-agnostic 非权威方向/情景/风险 Read）FINALIZED / FROZEN；Step4 仅接口契约（未实现）；Step1/Step2 冻结不变。** 详见 `design-step3-observation-read.md`、`design-step4-interface-contract.md`。
- 新名字/新 key/新 prompt/新 artifact：`observation_read`（不复用旧 `read`/`READ_VERSION`/`read_key`/`market_read.md`）；新增 `config/observation_read.yaml`、`config/prompts/observation_read.md`、`src/pipeline/observation_read.py`、`src/stages/observation_read.py`、`observation_read_dir`/artifact stage、`keys.OBSERVATION_READ_VERSION`/`observation_read_key`（additive；旧 key 未动）。
- 输入 = Step2 Observation JSON（source of truth；prompt 去掉 `created_at` 等易变元数据）+ 两周期 `structure` overlay PNG（runtime 临时；不落盘）+ symbol/ts/profile；**不读策略/仓位**。输出严格 schema：bias/horizon/confidence 0–1 (1.0 拒绝)/scenario/summary/timeframe_alignment/key_levels(≤10)/risks/evidence(1..12)/caveats；**无 action/order/qty/SL/TP/pending**；额外字段拒绝；失败重试后 `ObservationReadError` 不缓存/不落 artifact；`--dry-run/--no-write/--force`。
- config：temperature 0.2、max_output_tokens 8192（2048/4096 实测 finish=length 截断）、retries 1、image_preset structure、images true；key 含 observation_key/model/prompt/config/image preset/visual/version。
- Prompt 优化：`config/prompts/observation_read.md` 按 platform-freeze「Prompt 优化规则」收紧（关键约束前置/祈使句/具体字段；初版 5520→4949 bytes/749→628 words）；随后按反馈放宽上限并补 `timeframe_alignment` 五值定义+horizon 一致性规则（6138 bytes/782 words）；**v1.1 补 grounding 路径规范（含 trend/positioning.long_short_ratio）、`bars_ago=null` 规则、summary 数字须有 evidence（6980 bytes/871 words）**。
- **Step3 v1.1（2026-12-19，grounding/retry）**：`OBSERVATION_READ_VERSION` 1→2；新增 `validate_read_grounding`（evidence 路径解析 + key_levels source 解析 + price 匹配，支持 key 含点如 Fibonacci `0.618`；容差 max(1e-6,|v|*1e-5)）；失败→`# RETRY CORRECTION` 反馈重试（retries=1，≤2 attempts）；失败不落 artifact；`--force` 失败保留旧 valid artifact；`llm` 增 `usage_attempts`/`usage_total`/`attempt_errors`/`retry_prompt_text`。旧 sample `f761a4dd6e58` 移至 `samples/step3/audit/...invalid_grounding.json` 作反例。
- 验证：**409 tests**；config_validate 0/0；live 试读 v1.1（旧参考根 --no-write）：deepseek-flash, attempts 1, stop, in 17468/out 2944/total 20412 tokens (~12.9s), read_key `6ffd315421f1`, bias bearish / horizon both / confidence .62 / bearish_aligned, 12 key_levels / 5 risks / 16 evidence / 4 caveats；grounding 16/16 evidence + 12/12 key_levels 通过；sample `samples/step3/`；旧根未写。修复过程中 resolver 曾误拒 Fibonacci dotted key（attempts=2, 46,576 tokens），已修复并测试。
- Step4 接口契约：`strategy_decision`（未实现）：主输入 Step2 Observation + 按策略 `read_mode`（required/none/optional）的 Step3 Read；required 缺失→fail-closed 不出新单；none=0-LLM baseline/debug lane；optional 显式；OrderIntent/仓位/价格/SL/TP/pending 全由本地策略+确定性风控/执行 gate；新 key/artifact 不复用旧 decision。
- 离线 eval 小样本（`scripts/eval_observation_read.py`，0 LLM；`docs/notes/step3-read-offline-eval.md`）：旧参考根副本 12 ts → 11 成功落盘/1 失败（2 attempts 不落）；artifacts 17 attempts（6 条重试），usage_total≈397k tokens（失败 attempts 未计，实际≈19 attempts）；成功读中 6 neutral、5 directional；primary both 4×macro bars 3/4（n=4）、micro 1/1（n=1）；n 太小，无 edge/准确率结论。
- 已知/残留：单次 live read ~17.5k input + ~3k output、~13s；重试率偏高（6/11）；Step3 不必每 ts 跑；未来 compact projection 可选；grounding 只校验路径/价格，不能保证 summary 语义/事实正确（旧 sample 的 55x200 cross 仍作反例）；旧 read/decision/feature 仍 legacy reference，未来清理见 future-cleanup。

## Step3 v1.2 repair & standalone gate（2026-12-19；after new-root standalone 120 reads）

- v1.1 frozen（read_version=2）在 new-root `data/`（15m_1h, BTC+XAUT, ~180d; Step2 17,434 obs）的 120 预注册 reads 上：116/120 最终成功（first pass 101/120, retry 43.1%）；grounding 116/116；semantic audit 好；方向 primary 42/101=41.6% vs always-long 51.5%/majority 53.5%，XAUT 31.2% → **gate FAIL**。
- 一次性修复 **v1.2**（`OBSERVATION_READ_VERSION` 2→3；prompt forward-looking bias / range-neutral / confidence cap / path safety / brevity；schema 不变；config retries=1；commit `c14f1711`），同一 120 ts 重读：first pass 115/120（95.8%），retry 后 119/120（99.2%），retry 25.2%，recorded usage 3,486,457；grounding 119/119；semantic audit 24 条无高严重度问题。
- 方向 primary n=54：42.6% vs always-long 44.4%/majority 57.4%；XAUT 27.6%；confidence 仅 0.5–0.6（43.4%）；neutral 54.6% → **方向/校准不通过/未证实**。
- **结论：v1.2 不是已证实的方向 read；只能作为事实型 scenario/risk 上下文（owner 决定是否接受）；不可作为 Step4 `required` 方向过滤器；Step4 继续暂停；LLM 已用完唯一修复轮，停止。**
- 旧数据：`backtest/` 保留未删；新根 `data/`（Step1/2 QA 通过）；旧根在 owner 审阅后删除/归档。报告：`step1-3-final-report.md`；`step3-standalone-eval-v12.md`；`step3-standalone-semantic-audit-v12.md`。

## Cleanup phase 1（2026-12-19；owner 批准）

- 旧 `backtest/` 已删除（不再看旧数据）；`/tmp` 旧副本/caches 已清；新根 `data/` 保留（1.2GB）；旧 docs/manifests/samples 保留作历史/测试 fixture。
- 旧 legacy code 仍保留；phase 2 清理另做（inventory 见 `cleanup-log-2026-12-19.md`）。删除旧根后 `pytest tests/` 仍 416 passed、`config_validate` 0/0。
- 本轮 Q/A 设计说明：Step3 v1.2 方向/校准未证实（primary 42.6% vs always-long 44.4%/majority 57.4%；XAUT 27.6%；confidence 几乎全 0.5–0.6）；只能作为非方向 scenario/risk 上下文候选；Step4 继续暂停；不再烧 LLM。
