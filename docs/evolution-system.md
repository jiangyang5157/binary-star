# 可持续进化与可信度框架（Evolution System v2）

> 2026-12-16 · 目标：让系统**能持续变好、且每一步都知道为什么可信**；各层（数据/蒸馏/read/decision/audit/执行）都有覆盖，不靠"再调参碰运气"。
> 相关：[evolution-v2-proposal.md](evolution-v2-proposal.md)（背景与预研）、[validation-plan.md](validation-plan.md)（验证清单/报告）、[evolution-design.md](evolution-design.md)（v1 机制）、[notes/](notes/)（P0/P1 报告）。

## 0. 核心原则

1. **测量层与动作层分开**：raw/distill/read 是"尺子"；策略参数/exit 是"动作"；audit/execution 是"记分"。一次只动一层，才能归因。
2. **内容寻址 + 版本**：每层产物按输入+版本 hash；改动自动换 key；旧产物保留可复现/可回滚。
3. **先便宜后昂贵**：参数/exit 改动 0 LLM（本地重放）；read/distill 改动要全量重读 LLM（贵、全局）→ 只在有证据、有预算、有 shadow 方案时做。
4. **成本后 + 可实现的尺子**：净 R 必须含 taker 0.001/边 + SL buffer；评估按 live 单仓位 accepted；多折；毛 edge 必须覆盖成本（breakeven fee 门禁）。
5. **验收门禁 + kill gate**：ACCEPTED 必须全部过门禁；若成本后无组合过门禁 → **暂停参数进化**，转策略逻辑/特征/周期/数据（而不是无限调参过拟合）。
6. **报告先行、默认不写回**：进化只出报告；写回需人工确认 + 配置/口径校验；旧口径报告不可 apply。
7. **实验登记**：每个假设/实验有记录（`docs/notes/validation-*.md`、patch 报告、architecture log），阈值/指标先写后看，避免事后改口径。

## 1. 分层覆盖矩阵（不遗漏）

| 层 | 内容 | 版本/key | 改动代价 | 怎么验证 | 频率 | v2 可自动进化？ |
|---|---|---|---|---|---|---|
| 数据/raw | klines + OI/LS/funding/liquidation；窗口/回填 | ts + window hash | 网络/时间；新 ts | 覆盖率/缺口/regime 分布/窗口完整性；OOS 样本量 | 每次刷新 + 周检 | 否（数据工程） |
| 蒸馏/feature | `distill.yaml`（VP/指标/regime 阈值/窗口）+ `distill.py` | `distill_version` | 改配置/代码 → feature_key/read_key 全变 → **全量重读 LLM** | 特征 sanity/无前视；规则基线（P0-3）；子区间 A/B | 季度/有预算时 | 否（手动/上层实验，shadow） |
| read（LLM） | `market_read.md`、`visual.yaml`、`llm.model`；采样=代码常量 | `read_key`（含 feature/model/prompt/visual/READ_VERSION） | 改 prompt/model/visual → **全量重读** | 方向准确率、稳定性/一致性、fallback、与 rule-read 对比（P1-1/P0-3） | 季度/有预算时 | 否（A/B 实验） |
| decision：策略参数 | schema 白名单参数（min_rr/buffer/min_sl/target_source/…），global ⊕ per-symbol | `strategy_hash`（AST+生效配置） | **0 LLM**（read 复用） | v2 评估（单仓位+成本+多折+门禁） | 每次进化 | **是**（v2 核心） |
| decision：策略代码/域门控 | `strategy.py`；`allowed_macro`/`enabled` | AST 自动 hash（改代码）；`enabled` 在生效配置 | 0 LLM（策略 hash 变→新 decision，read 复用） | shadow 根/分支对比；v2 评估 | 策略 R&D 时 | 否（手动；P4-2） |
| decision：仲裁 | `arbitrate.py`（丢 HOLD → RR 降序取一） | 仲裁代码改动需 bump `DECISION_VERSION` | 0 LLM | 只有 ≥2 单/ts 才有影响；离线对比（当前 0 重叠） | 出现重叠时 | 否（P4-4） |
| exit policy 参数 | breakeven/trail start/dist（`partial_tp` 暂固定） | `exit_policy_hash` | **0 LLM**（audit 重算） | v2 评估（含成本/单仓位/门禁） | 每次进化 | **是**（v2 重点） |
| audit/成本模型 | taker 0.001/边 + SL buffer（+未来借币利息/滑点） | `audit_params_hash` + `AUDIT_VERSION` | 0 LLM（audit 重算；旧保留） | P0-1 成本敏感性；重放校验；实盘/dry-run 对账 | 口径变更时 + 月检 | 否（口径工程） |
| evolution 评估/门禁 | 单仓位 accepted、70/30+3 折、成本明细、门禁、fragile | `EVOLVE_VERSION` + report | 0 LLM（重算） | 单测 + 影子重评（不写回） | 每次改动 | 否（元层，需评审） |
| live/执行 | loop 单仓位、OCO、SL buffer、真实费用、借币利息、延迟 | 执行/配置 | 真金 | dry-run → 极小仓 → 对账（PnL/滑点/费用/成交） | 上线前 + 持续 | 否（人工 gate） |

**当前 v2 自动进化范围**：策略参数 + exit 参数（+ 研究中的风险宽度）。  
**固定/手动层**：数据、蒸馏、read、策略代码/域门控、仲裁、audit 模型、执行。每一层都有验证口径与触发条件（见 §4–§5），不会"被遗忘"。

## 2. v2 评估口径与门禁（已实现：`src/pipeline/eval_v2.py` + `patch.py` + `query.py`）

**口径**
- 成本：`taker_fee_rate` 从 `execution.yaml` 读（**0.001/边**，`2·fee·entry/risk`）；`sl_slippage_buffer` 从 `symbols/<SYM>.yaml` 读（BTC 10/XAUT 1），SL 成交价再差 buffer；**不做合约无 funding**；Spot Margin 借币利息暂不计（若常态借币再加）。
- 单仓位：按 live `loop.py` 状态机（pending/open 期间忽略新决策）过滤重叠订单 → `accepted`；报告并列 all vs accepted；**fitness / 验收用 accepted**。
- 分折：70/30（train 选优 / test 验收）+ 3 连续折（按 decision 时间三等分）。
- 成本明细：`net R`（成本后）/ `gross R`（≈净+ fee）/ `fee R` / `avg risk%` / `breakeven fee/边` / 回撤/连亏。
- 审计 key：`H("audit", decision_key, exit_policy_hash, audit_params_hash(symbol), AUDIT_VERSION)`，旧 `legacy_audit_key` 保留读旧产物。

**ACCEPTED 门禁（全部满足；默认阈值 `GATE_DEFAULTS`，可调但须记录）**
1. `test net R > baseline test net R + margin`（margin 默认 1.0R）**且 test net R > 0**；
2. **≥2/3 折 net R > 0**；
3. `accepted closed ≥ 15` 且 `test accepted closed ≥ 5`（旧 UI 门槛更严时取更严）；
4. `breakeven fee/边 ≥ 0.0008`（实际 0.001/边；防成本吃光）；
5. `accepted 总 net R > 0` 且 `train accepted net R > 0`（绝对成本后正期望，不只是"比差基线少亏"）；
6. train/test 不同时反向。
- **fragile 提示**（不直接否决，但必须显示）：test fills<5 / train fills<10 / 靠少数大赢（去掉最大 1–2 笔后转负）/ 单折 < −5R / 单仓位过滤改变正负号 / accepted fills <15。
- **apply guard**：报告必须 `accepted=True`、未 applied、评估时配置=当前配置、`filter.audit_version == AUDIT_VERSION`（旧口径报告拒绝写回）。
- **kill gate**：新口径 + 定向搜索后，仍无组合过门禁 → 暂停参数进化，转策略/特征/周期/数据（或停）。

## 3. 每轮进化的固定流程

1. **预检**（`/api/patches` 或 `query.selection_health`）：当前版本过滤（stale/window skip）→ usable → 70/30 + 3 折；显示 **accepted baseline**（net/fills/folds/breakeven/跳过重叠）、成本模型、门禁阈值。
2. **baseline**：当前配置按 v2 口径（audit 优先，或同口径重算）→ accepted all/train/test/folds。
3. **候选**（手填网格 / LLM 1 次提议）：train accepted 上排序（fitness = accepted train net R；fills < min_fills 不可选）。
4. **完整评估**：chosen 在全部 usable 上重放 → accepted + 70/30 + 3 折 + 成本明细。
5. **门禁**：全部满足才 `accepted=True`；否则列出失败项；同时给 `fragile` 原因。
6. **报告**（Run 页 / patch JSON / advice JSON）：v2 口径块、KPI、LLM 诊断、候选、归因（moved/初始 SL、SL 后回 TP、MFE 等由 P0-2 工具提供）、门禁/fragile。
7. **写回**（人工确认）：apply guard 校验 → 写 per-symbol 策略/exit 覆盖 → 提示刷新/重算/审计 → 记录。
8. **复盘**：更新 `docs/notes/`、architecture log；若不过门禁 → kill gate 分流。

## 4. 「无遗漏」检查日历（低成本、可执行）

| 频率 | 检查 | 工具/命令 | 通过标准/动作 |
|---|---|---|---|
| 每次进化 | selection 健康（stale/window/单仓位 accepted/folds/cost）；门禁；fragile；apply guard | `patch_selection` / `/api/patches` | 门禁全过；fragile 需人工知情；不过→不写回 |
| 每次刷新/审计 | audit 覆盖（orders=resolved+open）；成本模型一致（fee/buffer）；旧版本跳过 | `dataset_status` / `audit` / `validate_costs.py` | orders 全部 resolved/open；成本一致；否则先补齐 |
| 每周（0 LLM） | 数据覆盖/regime 分布；stale；规则基线（P0-3 漂移）；成本/单仓位/folds 复核；SL 归因（moved/初始、SL 后回 TP） | `validate_attribution.py`、`validate_rule_baseline.py`、`validate_v2_review.py` | 指标/门禁不退化；regime 单一/样本少 → 不加速调参 |
| 每月/口径变更后 | 成本敏感性（fee/SL buffer/funding 假设）；模拟 vs 实际（dry-run/小仓）；参数集中度/回撤；旧报告清理/归档 | `validate_costs.py`、`validate_exit_scan.py`、`validate_risk_scan.py`、dry-run 对账 | 成本模型不低估；偏差可解释 |
| 季度/有预算 | read 稳定性/规则对照（P1-1）；distill 子区间实验；prompt/model A/B；策略代码变体；仲裁（若重叠） | shadow 根 + 预注册指标 + 预算审批 | 只有 shadow 证据 + 门禁通过才采用；否则保留 |
| 任意真金上线前 | 60–90 天多 regime + 多折 + 成本后正 + dry-run + 极小仓首单 → 门禁 | 见 validation-plan §4 | 未过 → 不上 |

**当前工具**：`scripts/validate_costs.py`（P0-1）、`validate_attribution.py`（P0-2）、`validate_rule_baseline.py`（P0-3）、`validate_exit_scan.py`（P1-0a）、`validate_risk_scan.py`（P1-0b）、`validate_v2_review.py`（v2 复核）、`validate_v2_grid.py`（v2 定向网格）、`validate_v2_walkforward.py`（周窗/6 折/bootstrap 稳健性）、`system_healthcheck.py`（系统健康自检，周检/刷新后跑）；全部只读、0 LLM。

> **默认门槛已对齐**：`patch.py` 的 `MIN_FILLS=15` / `MIN_FILLS_TEST=5`（与 v2 门禁一致；旧 5/2 已废弃）；Run 页默认阈值同 15/5（若历史 selection/报告自带 5/2 仍按报告显示）。

## 5. 分层实验协议（上层怎么"进化"而不失控）

对每个上层假设（distill/read/策略代码/仲裁/执行）固定五步：
1. **假设与指标预注册**：只改一层；写明预期改善指标、样本/折、成本口径、成功/失败标准。
2. **Shadow 根/影子评估**：不污染主数据根；若必须重读 LLM → 先小样本/子区间筛选，再全量；预算审批。
3. **统一 v2 门禁 + 归因**：不只看总 R；成本后、多折、单仓位、归因（读错方向 vs 被扫等）。
4. **对照与可复现**：同 selection/同窗口/同成本；记录版本 hash、prompt/advice、旧数据保留。
5. **采纳/回滚**：采纳=配置/代码版本 + 新 key + 文档 + 复盘；回滚=恢复配置/版本；旧产物保留（注意 latest 视图的 created_at 遮盖，必要时清理新版本批）。

**路线图（按证据/成本）**
- **现在（v2）**：成本+单仓位+多折+门禁；定向 exit/风险宽度；kill gate；⚠️ 新口径下当前配置与 28 天候选均未过门禁（见 §6）。
- **近下一步（需你批 LLM 预算 + 数据操作）**：补 60–90 天多 regime 数据。**原阻塞（OI/LS 只 30 天）已解锁**：Binance Vision 归档 OI/LS/funding/klines 可回填 60–90d（`scripts/backfill_archive.py`；shadow 验证旧窗口指纹不变；见 [notes/plan-data-archive-feasibility.md](notes/plan-data-archive-feasibility.md)）。现在最快干净路径 = **归档回填（0 LLM）→ 只读新增旧 ts（LLM 或 rule-read）**：旧 29.4d read 全复用；60d 新读 ~$5.6/6.5h、90d ~$11.1/12.9h；XAUT 若要 test fills≥5 建议 90d。可选：先 0-LLM rule-read 评估 60/90d（`scripts/eval_rule_backfill.py`），再决定是否批 LLM。原方案 A（前向累积）作为并行/后续新天采集；B（回填+放宽派生+全读）不再需要。
- **之后（0 LLM 可先做）**：rule-read 设计/试算（read 层合成 + 新版本 key + 旧数据兼容；P0-3/P0-5 最接近门禁）；策略代码/域门控变体（shadow）；`partial_tp` 纳入 exit schema/网格；`vp_range` 单独评估或暂禁；`system_healthcheck` 周检；数据每日/周前向采集（OI/LS 完整）。
- **周期架构（2026-12-16 调查/设计 + P1–P2 已实施；P5 优雅度收口完成）**：见 [notes/design-timeframe-profiles.md](notes/design-timeframe-profiles.md)：Timeframe Profile（micro/macro/决策间隔/窗口时长/指标/regime/策略/执行超时/派生 lookback）；**legacy 15m/1h 键/hash 完全不变**；新 profile `1h_4h`（micro=1h/macro=4h/决策 4h）骨架 + manifest 隔离 + audit v3（含 fill_window/profile）+ read/strategy profile hash + live 决策间隔对齐；测试 `tests/unit/test_timeframe_profile.py`。**下一步 P3 归档扩展 → P4 `1h_4h` 重校准 + rule-read（0 LLM）180–360d BTC**；1d/4h 只在 4h 有信号后做；XAUT 仅 ~8.5 个月归档。
  - **P3–P4（2026-12-16 晚，0 LLM）**：归档扩展（`backfill_archive.py --profile --fresh`；BTC 180d→`/tmp/bs_1h_4h_legacy`）；rule_momentum read 生产化；`1h_4h` regime 校准（[exp-1h_4h-calibration.md](notes/exp-1h_4h-calibration.md)）；全链路 1089 decisions / 63 audits；**accepted 24 closed：net −7.10R，gross +2.65（+0.110/笔），fee +9.75（+0.406/笔），test −2.31，折/周窗全负，bootstrap P=0.031，零基线门禁 FAIL**（[exp-1h_4h-baseline.md](notes/exp-1h_4h-baseline.md)）。→ 1h/4h 改善成本比例但毛 edge 仍 < fee；不迁移生产/不花 LLM/不实盘；下一步换策略逻辑/数据源（或先有毛 edge 假设再测宽风险/4h-1d）。
- **需要预算/更后**：distill 参数（shadow/子区间；`distill_version` 变→全量重读）；read prompt/model/visual A/B；仲裁（仅当 ≥2 单/ts）；借币利息/滑点执行模型；dry-run → 极小仓真实。

## 6. 当前状态（2026-12-16）

- **v2 已落地**：audit 成本口径（fee 0.001/边 + SL buffer + `audit_params_hash` + `AUDIT_VERSION=2`；旧 audits 保留）；`eval_v2`（单仓位 accepted/成本明细/70-30+3 折/门禁/fragile）；`patch.py` 评估接入 v2 + apply guard；`query.selection_health`/`/api/patches` 预览带 v2 字段；Run 页显示 v2 口径块；LLM prompt 加成本/门禁/exit-风险方向约束。
- **v2 复核结果**（[notes/validation-p0-5-v2-review.md](notes/validation-p0-5-v2-review.md)、[notes/validation-p0-5-grid.md](notes/validation-p0-5-grid.md)）：
  - 当前配置：BTC accepted net −22.19R（all −48.94R），test accepted −2.12R，folds [−11.01,−8.67,−2.51]；XAUT accepted −11.04R（all −19.00R），test −3.26R，folds [−0.50,−5.60,−4.94] → **均不过门禁**。
  - 门禁最终版（比提案更严，防"单折/单段幸运"）：test net > baseline+1R **且 test>0**；**≥2/3 折 net>0**；accepted 总 net>0 且 train net>0；accepted closed 总≥15/test≥5；breakeven fee≥0.0008/边；train/test 不同时反向。
  - BTC 候选：`loose_exit_2_2_2` accepted −0.83R/test +1.20/folds [−4.67,+3.90,−0.06]（旧门禁可过；新门禁因 accepted 总/train 负、仅 1/3 折正而不过）；`r1.75_loose2`（buffer×1.75 + BE2/trail2/2）accepted +2.62/test +0.43/folds [−1.54,+4.88,−0.72] → 仅 folds 1/3 不过；`r1.75_loose2_nopartial` accepted **+4.51**/test +0.43/folds [−1.54,+6.77,−0.72] → 仅 folds 1/3 不过；`r2.0_loose_exit` accepted +1.39/test −1.59/folds [−1.67,+5.79,−2.72] → 不过；`rule_momentum` 下 `r2.0_loose2` accepted +1.99/test +0.49/folds [−0.25,+1.75,+0.49] → 仅因 fills 13<15 不过（最接近；值得更多数据验证）；`r2.0_loose2.5`/`r2.0_loose3` 同样仅 fills 13<15。
  - **稳健性复核**（[notes/validation-p0-5-walkforward.md](notes/validation-p0-5-walkforward.md)）：把接近门禁的 BTC 候选切 4 个周窗（≈7 天/窗）/6 折 + bootstrap（5000 次，accepted 已结算 PnL）：`r1.75_loose2_nopartial` 4 周窗 [−2.53, 0.08, 5.19, 1.77]、6 折 [1.12, −2.65, −0.91, 7.68, −3.75, 3.03]、95% CI [−10.11, +21.04]、P(net>0)=0.708；rule `r2.0_loose2` 4 周窗 [−1.33, −2.10, 4.77, 0.65]、6 折 [−1.33, 1.08, −3.18, 4.92, −1.42, 1.91]、CI [−7.81, +13.12]、P=0.611；base P≈0.001。→ 近门禁候选**收益集中在 1–2 个窗口/折、CI 宽跨 0；不稳健**，不足以成为「补数据/上线」依据；仅 `r1.75_loose2_nopartial` 有 3/4 周窗为正的弱信号，需 60–90 天新数据才能判断。
  - **结论**：28 天单样本下**没有组合过 v2 门禁**，且近门禁者在周窗/6 折/bootstrap 下不稳健 → **kill gate 确认：暂停参数进化**；下一步要么补 60–90 天多 regime 数据（**需 LLM 预算批准**），要么转策略逻辑/特征/周期/数据（或先做 0-LLM 的 rule-read/策略变体）。当前已 apply 的 XAUT 配置在新口径为 −19.00R，旧 ACCEPTED 不成立（配置未自动改，是否回滚由用户定）。
  - **系统健康自检**（[notes/healthcheck-20261216.md](notes/healthcheck-20261216.md)）：数据 up_to_date/stale=0；audit v2 覆盖 BTC 222/222、XAUT 40/40；cost_model 一致（fee 0.001/边 + SL buffer 10/1）；旧 v1 audit 全部保留（222/40 命中）；当前配置 v2 不达标（见上）；patch 报告旧口径 4 条、v2 口径 0 条（旧报告不可 apply，已由 guard 拦截）。
  - **归档回填可行性 + 60d rule-read（0 LLM；shadow）**（[notes/plan-data-archive-feasibility.md](notes/plan-data-archive-feasibility.md)、[notes/validation-rule-60d-shadow.md](notes/validation-rule-60d-shadow.md)）：**方案 C 可行**——Binance Vision 归档（metrics 5m / funding monthly / klines daily）可回填 BTC/XAUT 60–90d；OI 与现有 API 完全一致、LS 差 <0.03%、funding 一致；`scripts/backfill_archive.py` 只追加更早行、shadow 实测现有 window 指纹不变、旧 ts 10-16 起窗口完整。**BTC 60d shadow（2881 ts）rule-read 评估：无候选过门禁**；base accepted −29.80R（4 周窗全负）；最接近 `rule:r2.0_loose2` accepted −9.30R/test +3.53/4w [−5.66,−5.63,−3.43,+5.42]/6f 前 4 折负、bootstrap CI [−23.85,+5.85]、P=0.108 → **28d 近门禁是近期 regime 段；60d 下不成立**。→ 参数/exit 微调仍不是解；应转策略逻辑/特征/周期/数据源或停；暂不建议花 $5.6 读 60d LLM（P0-3 已示 LLM read 对 BTC 无稳定增量）。**未 apply 主数据根、未写 read/decision/audit、未调用 LLM**；shadow 可继续 0-LLM 结构实验。
  - **E0–E2 结构实验（BTC 60d shadow，rule-read，0 LLM；`scripts/shadow_experiments.py`）**（[exp-e0-baseline.md](notes/exp-e0-baseline.md) · [exp-e3-derived-signal.md](notes/exp-e3-derived-signal.md) · [exp-e1-structural.md](notes/exp-e1-structural.md) · [exp-e2-cycle.md](notes/exp-e2-cycle.md)）：
    - **E0 基线拆解**：accepted 52 单；net **−29.80R**；zero-fee+SL buffer 仅 **+0.91R**；gross（零费率零 buffer）**+2.77R**（**+0.053R/笔**）；fee 成本 −30.71R（**−0.591R/笔**）；buffer −1.86R；avg risk 0.52%；**breakeven fee 0.003%/边** → **几乎没有毛 edge，费用是压倒性的**；调参/结构小改无解。
    - **E3 派生数据**：OI 变化与 4h/8h/24h 收益相关≈0（Pearson −0.017~+0.002；分组无单调）；LS 弱负相关（24h Pearson −0.22，Spearman −0.07；高 LS 组 24h 均值 −2.27%）；funding<0 组 24h +0.25%/正 51.9%（n=337）vs funding≥0 −1.06%/38.8%，但 base 在 funding<0 只有 5 单；作为简单过滤器均不过门禁（OI/LS 过滤后仍 −11.6~−19.0R；funding<0 仅 5 单）。→ 无简单可用信号；仅 funding/LS 值得作为 E4 假设（需新策略逻辑/更多数据）。
    - **E1 结构筛选**（10 个预注册）：全部负、全部不过门禁；`risk1.75x` 最好 accepted −15.92（test −0.85；bootstrap P=0.006）；`max_entry_1.0` −19.28；`min_rr_2.0` −19.00；`target_macro` 最差 −55.13；`no_market` 与 base 相同（规则场景下无市价单）。→ target_source/入场距离/设门槛/风险宽度/只挂限价都不产生 edge。
    - **E2 周期**：1h base −26.48 / risk1.75x −14.31（相对 30m 只是交易变少，仍负）；4h 仅 12 单（−2.38，P=0.153）/risk1.75x 4 单（−0.02）→ 4h 样本不足、无结论；周期不解决。
    - **结论**：当前「30m 趋势/震荡 + rule-read」策略族在 60d 上无成本后正期望，且毛 edge≈0；E1/E2 参数/结构/周期都未改善；**按 kill gate 停止参数/exit/结构微调**；下一步应做 **E4 新策略逻辑/新周期（如 4h/日线，需 120–180d 归档数据、0 LLM 可测）或新数据源/特征**，或暂停实盘/重新设计策略；不建议花 LLM 读 60d。
  - **推荐下一步**：① 归档回填更长历史（120–180d，0 LLM）→ 测 4h/日线等低频策略（当前 4h 样本仅 12 单；更长历史才可判断）；② 或先设计 E4 新策略假设（例如 funding/LS 条件、突破/回撤、OI 结构）再在 shadow 上测；③ 暂不 apply 主根、不花 LLM、不实盘；④ XAUT 90d shadow 同理（XAUT 更高频/不同 regime；需单独验证）。
- **下一步决策（需用户）**：① 是否把归档回填（`scripts/backfill_archive.py --apply`，append-only 可回滚）应用到主数据根，补 60/90d；② 新增旧 ts 用 LLM read（60d ~$5.6 / 90d ~$11.1）还是先 0-LLM rule-read 评估；③ XAUT 已 apply 配置是否回滚；④ `partial_tp`/`vp_range` 处理。

## 7. 数据 / 版本 / 回滚纪律

- 旧产物不删；实验用 shadow 根/临时副本；报告写 `docs/notes/`；不改主数据根结构。
- 键/版本：`strategy_hash`（AST+配置）、`exit_policy_hash`、`audit_params_hash`、`distill_version`、`prompt_hash`/`visual_hash`/`model`/`READ_VERSION`、`DECISION_VERSION`、`AUDIT_VERSION`；改代码行为必须 bump 对应版本（或进 key）。
- 改配置值自动换 key；改注释不影响值（`distill.yaml` 原始字节进 `system_version` 是特例：只改展示 hash，不进数据 key；`prompts` 是内容）。
- 回滚：按 key 可复用旧产物；`latest decision` 按 created_at，回滚配置后需清理/恢复新版本批，否则"最新"仍指向新版本；旧文件不自动删。
- 数据根结构不变；若未来需要 shadow 根/新目录，先说明再动；补更多天数=追加数据+新 ts（需重读 LLM，先批预算）。

## 8. 实验登记与纪律

- 每个实验：ID（如 P0-1/P1-0b/P0-5-grid）、假设、口径、脚本、报告、结果、是否采纳/下一步；写入 `docs/notes/` + `docs/architecture.md`。
- 一次只改一层；先只读/0 LLM；LLM 预算先批；阈值先写后看；不因 test 反复调门禁；不删旧产物；旧报告不得 apply（apply guard 已挡 audit_version 不符）。
- 本轮（2026-12-16）完成：P0-4 审计 v2、P0-5 评估层 v2、v2 复核/定向网格、框架文档、UI/LLM 证据 v2 字段；未改 config 值/read/decision；未跑 LLM；未 dry-run/live。
- **P5 优雅度收口（2026-12-17 凌晨）**：所有 profile 显式（`config/timeframes/15m_1h/` 当前生产 + `1h_4h/`；根目录不再保留 distill/timeframes/grid_step/pending；`data.profile: "15m_1h"`）；`key_era: legacy` 保证 15m_1h 旧键/哈希/audit 完全不变；`key_profile` 隔离读写 profile 身份；`python -m src.pipeline.profile list|show|validate|use|init`；`run.html` 步长标签通用化；profile YAML 去注释/去 description/去空 overrides 的统一最小格式；测试 340。**下一阶段（用户决定）：暂停周期探索，做策略+蒸馏审计**（用途矩阵/逻辑审计/证据切分/蒸馏空间，0 LLM；见 design 文档 §5.4）；4h/1d 暂缓（数据少+1h/4h 无成本后正期望），LLM 预算/生产迁移暂缓。
- **策略+蒸馏审计（2026-12-17，0 LLM、只读）**：[strategy-distill-audit.md](notes/strategy-distill-audit.md)。关键发现：① `vp_range` 拒绝确认失效（feature `last` 无 OHLC）且几乎不交易（BTC 3/222、XAUT 1/40、1h_4h 12/64）→ 当前系统≈`vp_trend`+read；② 方向/regime 来自 LLM/rule read（rule 不用 VP），VP 只做价位；③ no_fill 43–53%，MFE≥1R 仅 ~30%、≥2R≈0，partial 2R/BE 1R 覆盖很小；④ 策略真正用的只有 VP+ATR+read，KDJ/BB/KC/CVD/vol/OI/LS/funding 未用于决策（CVD 阈值从不触发）；⑤ `target_source=macro` 实为最近 macro 位非「大目标」；⑥ edge 靠少数离群单、60d/180d 不稳健。**下一步（待确认）**：H1 用 VP 定义 read/regime（0 LLM 对比 EMA/LLM）、H2 修 `vp_range` OHLC 确认并单独评估、H3 入场机制（≤1ATR/突破 vs 远限价）、H4 exit/target 后置、H5 特征少而精（不盲加 CVD/量能/RSI）；策略内 bar 数参数已移 profile（quality_lookback 480min）；非 legacy profile 上 evolve/apply 已 guard。
- **Read/方向可信度审计（2026-12-17，0 LLM、只读）**：[read-direction-audit.md](notes/read-direction-audit.md)。澄清：生产方向由 **LLM read** 决定（rule=EMA/regime 仅 P0-3 基线与 `1h_4h` shadow）。扩展 P0-2（1–8h≈50%）到 1–72h 并对比 base rate：BTC 29.4d（−43.6%）LLM macro 正确率 1–8h 50.5–51.2%，24h 47.3%、48h 39.4%、72h 45.0%；TREND_UP 24h 仅 4.8% 上涨（n=84，均值 −2.97%），TREND_DOWN 24h 53.2% < base 58.6%（无脑做空）；rule macro 48h 36.3%（同样差）；XAUT 无优势。原因：LLM 标签=追近期动量（TREND_UP 前 24h +4.46%，TREND_DOWN 前 24h −3.25%），prompt 无 horizon/概率/失效条件，输入仅 1h/15m+摘要（无 4h/1d、OI/LS/funding 序列、CVD/VP 演化）。→ **方向/read 是第一瓶颈，暂停策略参数/exit 调优**；下一步：① 0-LLM 方向基线对比（always/momentum/mean-reversion/EMA/VP-read vs LLM；29d+60d+180d）；② LLM 输入审计+最小 prompt 改造假设；③ 有候选再批小预算 LLM A/B；`vp_range` OHLC 修复、入场机制等诊断性修复保留。
- **方向基线对比（2026-12-17，0 LLM）**：[direction-baselines.md](notes/direction-baselines.md)（脚本 `scripts/direction_baselines.py`）。对比 LLM/rule/动量/反转/EMA/VP 状态/always：**无稳健方向源**。BTC 29.4d（−43.6%）所有源 24h 准确率低于 base（58.6%），正 signed net 主要是偏空 beta；60d 全负 excess；180d `1h_4h` 仅 mean-reversion 准确率 +2~2.5pp 但扣费后仍负，26 周无源同时周均 net>0 且 >50% 周正；XAUT VP breakout 聚合强（24h 65.8%/net +0.56%）但集中在 1 周（周均 −1.02%、40% 周正）→ 不稳健；LLM/rule ≈50%。→ 方向不可靠；策略/exit 继续搁置；下一步：重定义 read（风险/regime/关键位/波动，而非硬方向）或寻找更好的 VP/上下文假设 + 跨 regime 验证（LLM 需预算），否则转非方向性/停。
- **A/C 实验（2026-12-17，0 LLM）**：① [exp-vp-read-29d-60d-180d.md](notes/exp-vp-read-29d-60d-180d.md)：4 种 VP read（breakout/strict/poc_trend/poc_strict）在 29d/60d/180d 上全部不过门禁；macro/micro 方向准确率 46–53% 无优势；`vp_breakout_strict` 在 29d/60d 少交易少亏（−1.77/−16.28R）但 fills 不足仍负，180d 更差（−10.59 vs −7.10）；简单 VP 状态作 read 不成立。② [exp-xaut-vp-breakout-oos.md](notes/exp-xaut-vp-breakout-oos.md)：XAUT 29d VP breakout 聚合 24h 68.2%/net +0.65% 但周不稳；**OOS 前段（180d 中 06-13..11-15，3744 ts）完全不复制：24h 准确率 43.8–48.3%（base 52.9%）**；180d 全段/BTC 对照同样失败 → XAUT 线索被 OOS 证伪。**结论：方向仍不可靠；简单 VP 状态/read 不解决**。下一步选择：(a) LLM 输入/任务重定义 + 小预算预注册 A/B（需预算）；(b) 更结构化 VP 假设（接受/回踩、VA 迁移、多周期、量价）0-LLM 但需严格 OOS；(c) 非方向性/其他市场/暂停。不再做简单方向猜测。
- **LLM-as-strategy 设计 + 薄 pilot（2026-12-17）**：[design-llm-strategy-and-evolution.md](notes/design-llm-strategy-and-evolution.md)（含进化 patch 重设计：master 冻结 + 人写短 brief + 结构化旋钮/变体选择、禁止 prompt 自由追加；prompt_hash/model/validator 进 key；确定性 validator/风险/exit/审计保留）。Pilot（[exp-llm-strategy-pilot.md](notes/exp-llm-strategy-pilot.md)；BTC 180d 1h_4h，8h 网格 545 ts，单 prompt 版本，token in 1.95M/out 1.99M）：HOLD 仅 17%、validator 0 拒绝、no_fill 70%；accepted 397 orders/117 closed、net **−24.98R**（gross +1.44 / fee +26.42）、test −9.32、3/6 折与 4 周窗全负、bootstrap P=0.006、门禁 FAIL；方向 4h 46.3%/24h 47.9%（均低于 base）；**比 rule 基线更差**。→ **LLM-as-strategy v1 不成立**：不据此改架构、不继续调 prompt/多策略预算、不实盘；结合 read/rule/VP 失败 → **回到「接受方向不可预测、暂停方向交易」**。若重启需新假设（强制 HOLD/action-only/结构化 VP）+ 预注册/OOS/预算上限。

> 当前状态与完整证据/重启条件以 [长期记忆/决策台账](notes/long-term-memory.md) 为准；本题框架保留为研究底座。
- **主分支（main/双子星）分析 + 借鉴计划（2026-12-17）**：[analysis-main-branch-twin-star.md](notes/analysis-main-branch-twin-star.md)。只读分析 main `70795801` 后回 develop：旧版 Session LLM 直出 entry/tp/sl + Critic 18 codes（已因权威倒置/幻觉/漂移被 main 重构）；现版 = **LLM 分类器只出 direction/template/thesis + Python 确定性 geometry/veto/math/透明 confidence**；Sniper 因子 gate（10 detectors/5 类、confluence、regime、来源去重、cooldown/结构指纹、2min pulse，gate 通过才调 LLM）；Evolver 白名单数值+prompt anchor+防过拟合。无 session/audit 档案可核实「方向不错」；文档样本小且混合（XAUT 8 成交 6 SL 0 TP、BTC 6 次 session 全 NEUTRAL、3/10 detectors 常工作、pullback/momentum/sweep 离线负期望）。**计划**：阶段1 因子/gate 诊断（0 LLM）→ 阶段2 确定性几何/veto/confidence 引擎（0 LLM）→ 阶段3 仅 WAKE 时小预算 classifier → 阶段4 OOS 通过才整合 profile-aware 新策略族/进化旋钮 → 阶段5 可选 Guardian；保住我们的多周期 profile/蒸馏/audit v3/eval v2/预算治理。
- **阶段 1–3（借鉴 main）实验（2026-12-17，No-go）**：[exp-sniper-borrow-stages1-3.md](notes/exp-sniper-borrow-stages1-3.md)。阶段1 因子/gate（0 LLM）：14 因子无稳健 edge；XAUT 29d 线索 XAUT 180d OOS 消失；分位 gate 可压 wake 至 10–20% 但子集无稳健 edge。阶段2 确定性模板/几何/veto（0 LLM）：5 数据集全深负（−22/−56/−66/−35/−61R，gross≈0，fee 压穿，方向≈base，模板均负；纯 SL/TP 也负）。阶段3 gate WAKE LLM classifier（209 次、0 失败、tokens 343.6k/170.3k、111s；只出 direction/template/thesis）：LLM 偏 pullback，BTC 5 单/3 closed −2.61R、XAUT 9 单/4 closed −4.19R；同事件确定性方向基线 −3.98/−2.35R；门禁全 FAIL；`no_target` 64/72 使多数无法成单。**结论：No-go；不整合；不再追加 LLM/参数/prompt 预算**；保留脚本/prompt/报告/归档为研究基线；重启需换问题/数据或补全观察面后先 0-LLM 证明毛 edge。
