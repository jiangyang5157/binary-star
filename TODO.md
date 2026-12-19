# TODO — BinaryStar（2026-12-19）

> 当前阶段：Step1–4 research/decision-data plane 已冻结；**live / order management / dashboard / evolution 尚未接入**。
> 最近 review：[`docs/notes/step1-4-review-2026-12-19.md`](docs/notes/step1-4-review-2026-12-19.md)。
> 日志设计：[`docs/notes/logging-design.md`](docs/notes/logging-design.md)。
> 10/10 roadmap：[`docs/notes/dashboard-10-roadmap.md`](docs/notes/dashboard-10-roadmap.md)。
> **下一步**：Phase 0 execution contract（paper-first）→ Phase 1 paper execution + actual audit；不要先做 evolution。

## P0 — 接执行链（进行中）

- [x] **Logging v1**：`run_log` flow/run/request 过滤 + scope/ids；observation/strategy_decision/outcome audit/execution/paper/actual audit/dashboard 事件 + client error；日志页 Flow 列 + `scripts/log_query.py`；`docs/notes/logging-design.md`；`test_logging_flow.py` 3 tests；**451 tests passed**。
- [x] **Decision grid 隔离 + 15m pilot**：`decision_micro_bars` 配置化；`15m_1h_m15` + 独立 `data_15m/`（raw symlink）；30d 30m vs 15m audit 对比（独立 selected BTC n2→4 / XAUT n13→25；但 one-position/busy accepted：BTC closed 1/1、XAUT closed 6/6，XAUT accepted net +2.176→+1.442；**pilot gate 不支持切 15m**）。**live 默认仍 30m；full 15m revalidation 未做且暂不建议**；见报告/`docs/notes/decision-grid.md`。
- [x] **Live A P0（2026-12-19）**：`BinanceMarginBroker` + `LiveLoop` + `/live` Start/Stop（后来改为 in-memory Arm/Disarm；无 env）；realtime equity（或无 cap 的对照：cap optional 留空=equity / 填 100=cap）/risk 0.5%；open/pending 旧语义；无 daily halt；actual fill/exit/OCO/fee；fake tests 456；**真实 canary 未跑**。
- [x] **Multi-symbol Live / per-symbol sections（2026-12-19）**：每 symbol 独立 LiveLoop/Start/Stop；状态快照 no-network；lifecycle rail；run_id 日志传播；process flock；account 汇总（open risk/notional）；461 tests。真实 multi canary 未跑。
- [ ] **Live P1**：forward validation（启动后累积 ≥30–50 actual closed；不是启动前 gate）；**旧 Sniper/Guardian/LiveRunner/LLM 链/old dashboard 退役**（multi canary 后）；多 release 真实 priority/interest 补全（见 `docs/notes/live-a-design.md` §5–6、`multi-symbol-live.md`）。
- [x] **Open/pending 语义对齐旧 order management**：open = owner 不新开/不反转、只 SL/TP/OCO；pending = 新 ENTER cancel 旧 pending 并新 execution_ref 下单；HOLD 保留 pending；旧 pending `cancelled` 不进 actual audit；9 tests。
- [ ] **Daily-loss halt**：**不是旧 order management 语义；默认撤回/不做**（用户澄清）。只有用户另行要求时作为独立可选 risk guard；旧/当前语义只保留 open/pending 规则。

- [x] **Execution core v1（paper-first）**：canonical `OrderIntent` / `DecisionSource` / `Broker` / `FixedSlTpPolicy` / `PaperBroker` / `ExecutionLedger` / `Reconciler` / `ExecutionRunner`；actual `execution_outcome_audit`（basis=executed_order）；6 tests；**444 tests passed**。
- [x] **Sizing 语义对齐旧 live**：`risk base = cap（若设）else account equity`；风险=risk base × risk_pct；未给 cap 用 equity；min qty 不够则 skip。
- [x] **Phase 2a actual dashboard（paper）**：paper replay service/CLI；`execution_outcome_audit`；Audits basis filter、Performance actual selector、Overview actual、`/live` paper 页面（controls: cap/risk/equity/preflight + Run fresh paper replay）；historical paper replay（非真钱）BTC 0（cap100/risk0.5% size_zero）/ XAUT 1 TP +1.954；**448 tests**；自评 9/10。
- [ ] **Phase 2b real-money live（user-operated）**：由用户 run live / 确认订单；我只准备 dashboard UX、preflight、read-only adapter、Binance broker 代码与本地分析；不自动发真实订单。`real_live` 默认 OFF。

- [x] **Order management core 消费 Step4 selected（paper）**（`ExecutionRunner`；real live adapter 仍待 Phase 2）
  - one symbol one order / one position；busy/owner 状态在 execution 层，不在 Step4。
  - 持仓期间忽略新的 selected（Step4 不产 busy 状态）；只有 owner 退出。
  - 多策略真实数据：等第二个 XAUT release（或用研究 release）后用 `portfolio_decision`/`portfolio_outcome_audit` 跑一遍。
- [x] **Actual execution outcome audit**（paper fills → `execution_outcome_audit`；real live 待 2b）
  - `portfolio_outcome_audit` 当前是 `basis=selected_decision` / `counterfactual=true`；不要直接给 evolution 当实际成交。
  - 接 order management 后加 `basis=executed_order` + `execution_ref/order_id/owner/fill`；或新 `execution_outcome_audit`。
- [ ] **Forward/paper validation**
  - BTC / XAUT v1 都只是 research candidate；n 小、XAUT short-only 且只有 9 个月下行样本；先 paper/forward，不直接实盘。

## P1 — 产品化 / audit timeout

- [x] **audit timeout 改为 macro 相对**：`audit.timeout_macro_bars`（15m_1h=48 / 1h_4h=24 macro bars；支持 release binding override）；`t1` 仍 next micro open；`tp/sl/timeout` resolved；`open/pending` 未决；tests 覆盖。
- [x] **Dashboard v2（只读）**：`/overview` `/live`(placeholder) `/decisions` `/audits` `/performance` `/data` `/logs`(新 v2) `/tools`；`/api/step4/*`；旧 nav 中 Run/Evolution 等已移除；旧 templates/JS/API 保留 legacy。**桌面/移动端 Playwright QA 完成（self-score 9/10）**；见 `docs/notes/dashboard-v2-qa-2026-12-19.md`。


- [ ] **Dashboard Live / start-stop**：当前 `/live` placeholder；等 order management 接入后显示 owner/positions/selected，再实现选 symbol/start-stop；**不做 live 拖拽 priority**。
- [ ] **Dashboard 后续**：旧 `/tools` 页面仍复用旧模板（已改接 Step4 selected，可用）；旧 legacy routes/templates/JS 等 Live 接完后清理；可选浏览器自动化 regression。
- [ ] **Evolution**：用 resolved **actual** outcome audit 训练/评估；selected counterfactual 只能作对照；不要混。
- [ ] **Step4 single-stage / multi-stage 统一 orchestrator**：目前 Step1–4 是独立 stage/CLI；旧 `stages/run.py` 仍旧 flow；需要明确新 Step1→4 orchestration（history→observation→optional read→decision→outcome audit）。
- [ ] **Step3 决策**：当前 `read_mode:none`、canonical 无 reads、read 归档在 180d；若要用 Step3，需新 reads（预算/授权）+ `read_mode:required` 的 release + A/B；旧 180d reads 不能配 360/720d 数据。

## P2 — 策略/研究

- [ ] **XAUT long / both 策略**：等更多上涨样本或 forward 数据；不要在同一 9 个月下行样本里过拟合；找到后作为独立 release/优先级，用 multi-strategy 研究。
- [ ] **BTC / XAUT 第二 release 与 priority 组合回测**：有第二 release 后用 `step4_portfolio_research.py` 排 priority（dev 选、val 验）。
- [ ] **Trailing overlay**：已研究、不采用；partial TP + trail remaining 是未来可选方向（partial 之前 defer）。
- [ ] **Forward data / longer XAUT history**：XAUT 2026-03-26 才上市；更长 OI/LS 只能 archive；taker/top LS 仅近 30d。

## P2 — 技术债 / 清理

- [ ] **Legacy configs/profiles**：`config/strategies/vp_trend|vp_range` 与 `config/timeframes/*_v2` 目前保留（旧 dashboard/live / 旧 feature/distill 测试依赖）；等 Step4 接 live 后一起归档/删除；见 `config/strategies/README.md`、`config/timeframes/README.md`。
- [ ] **Legacy code**：旧 `stages/decision.py`、`simulate.py`、`audit.py`、`src/strategies`、`src/execution`、旧 `run.py` 仍被旧 dashboard/live 使用；等 Step4 接 order management/live 后再退役；不要现在删。
- [ ] **Legacy scripts**：`scripts/` 中大量旧实验脚本；按 tests/新 flow 引用情况保留或归档；不要批量删。
- [ ] **`.git` 历史压缩（可选）**：已 untrack 64k 数据文件（tracked 66,203→699），但历史 commit 仍含大文件；如需干净 clone，用 `git filter-repo` 清除历史大文件并更新 tags。
- [ ] `scripts/archive_raw.py` / 前向采集计划（如果恢复 forward）。
- [ ] 旧文档（`docs/archive/legacy-2026-12/`）只读；不要恢复旧架构到主线。

## 已完成（本轮 snapshot）

- [x] Step1/2 freeze；canonical `data/` = BTC 720d + XAUT all；research roots 删除；Step3 reads 归档。
- [x] BTC v1 `ema_adx_band_btc_v1`（tag `step4-btc-v1`）；XAUT v1 `ema_macro_trend_xaut_v1`（tag `step4-xaut-v1`）。
- [x] multi-strategy binding + explicit priority + one-symbol-one-order research simulator（phase1）。
- [x] Step4 无状态多策略输出：`portfolio_decision` candidates/selected/suppressed（phase2）。
- [x] Step4 outcome audit：`portfolio_outcome_audit`（selected basis / counterfactual；独立 stage）。
- [x] trailing 研究（不采用）；audit tooling；data cleanup；docs archive；435 tests。

- [x] **Logs 页 UI**：filter grid 对齐（Window/Level/Symbol/Search 统一 32px）；客户端分页 50/100/250 + First/Prev/Next/Last；`showing a–b / total · page`；当前 API 仍 tail 5000（server-side pagination 待做）。

- [x] **Decisions 页 pager**：和 Logs 一致（First/Prev/range/Next/Last、Per page 50/100/250、latest first）；Debug/keys 默认折叠并说明用途。

- [x] **Live page ↻ equity**：新增只读 `GET /api/step4/live/equity` + 小 ↻ icon（fetch equity）；Preflight 独立按钮移除，sizing preview 自动显示；旧模板兼容。

- [x] **Legacy cleanup phase A+B（2026-12-19）**：旧 Sniper/Guardian/LiveRunner/LLM/Step3/旧 dashboard/旧 profiles/旧 scripts/tests 已清；`app.js`→`shell.js`，`/api/logs` 独立；旧 `/api/health|gate|sessions|stream|...` 已移除；**203 tests**；详见 `docs/notes/legacy-cleanup-audit-2026-12-19.md`。
- [ ] 可选数据清理：`data_15m/`（416M，15m pilot；未定）、`research/step4/archive/step3_reads_180d/`（10M，待清）；canonical `data/` 不删。

- [x] **Live arm/disarm（2026-12-19）**：移除 `ENABLE_REAL_LIVE`；server 默认 UNARMED；`Arm live trading` (in-memory, resets on restart) 解锁 per-symbol Start；`Disarm` 停所有 loop（不自动平仓）；Start 校验 armed + credentials；`/live` banner/arm row；206 tests。
