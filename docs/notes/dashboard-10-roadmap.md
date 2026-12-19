# Dashboard 9 → 10/10 roadmap（2026-12-19）

> **Historical / mostly superseded（2026-12-19 后续注）**：本文是清理/实现过程中的 roadmap；其中 "/live 是 placeholder"、旧 dashboard/legacy 仍在、测试数（438）等描述已过时。后续已实现 Live A + multi-symbol live、语义化 API/文件（`/api/{meta,bindings,overview,decisions,audits,performance,data,live,executions,paper/replay}`；`dashboard.py`/`dashboard.js`/`*.html`，无 `*_v2`），并清理旧 dashboard/legacy。当前状态见 [`README.md`](../../README.md)、[`TODO.md`](../../TODO.md)、[`live-a-design.md`](live-a-design.md)；本文仅作历史/设计参考。

> 当前：**9/10**（read-only Step4 research dashboard；438 tests；Playwright 桌面/移动 QA 通过）。
> 10/10 不是“再美化一下”，而是把 **Step4 从 research/decision-data plane 接到真实执行与 actual outcome**，再退役 legacy UI。
> 本文是计划，不是承诺已实现；实施时每个 Phase 一个 commit + 验收 gate。
> **重要修正（2026-12-19）**：order management/执行层**大量复用现有 `src/execution/` + `BinanceMarginClient`**，不是从零重写；详见 [`order-management-reuse-map.md`](../archive/legacy-2026-12/notes/order-management-reuse-map.md)。

## 1. 当前 9/10 的真实缺口

| 缺口 | 影响 | 是否 10/10 阻塞 |
|---|---|---|
| `/live` 是 placeholder；order management/live loop 仍走旧 `stages.run` → `vp_trend/vp_range` + `ExitPolicy` | dashboard 没有真实 live 状态；Step4 selected 未被执行 | **是（最大）** |
| 没有 actual execution outcome audit | 只有 `basis=selected_decision` counterfactual；evolution/actual performance 不能信 | **是** |
| Dashboard 的 Performance/Audits/Overview 没有 actual 维度 | 只能看“selected 如果执行”；不能看真实成交/滑点/费用/owner | **是** |
| 没有真实多 release 的 multi-strategy 运行 | portfolio_decision 只用单 release 的单测数据；priority/suppressed 没真实对照 | 是（可 research release 验证） |
| 旧 dashboard routes/templates/JS/API 还在（`run`、旧 `decisions`、`performance`、`live`、`old logs`、old `/api/sessions|patches|audits`…） | 仓库仍有两套 UI/API；维护歧义 | 是（清理阶段） |
| `/tools` 仍复用旧模板（已改接 Step4 selected）；无浏览器回归自动化 | 局部 UX/回归风险 | 否/小 |
| 旧 `vp_trend/vp_range`、旧 `live_runner`、旧 `stages.audit/simulate/decision` 依赖旧链路 | 不删是为兼容；但与 10/10 的“干净系统”冲突 | 是（替换后退役） |

**不在 10/10 范围内（不要拿来当阻塞）**：LLM evolution / 自动 patch、XAUT long / 新策略研究、Step3 reads 重启、更长历史数据。它们应在执行链稳定后单独做。

## 2. 10/10 的定义（验收口径）

10/10 = **真实、可验证、干净、可操作**：

1. **Truth（真）**：actual execution 与 selected counterfactual 分开；actual KPI 来自真实 fills/fees/exit；页面明确 badge；不混用。
2. **Execution（活）**：Step4 selected → Paper 执行 → actual fill/exit → actual outcome audit 端到端；one symbol one order、owner/busy 在 execution；重启可恢复。
3. **UX（好用）**：`/live` 真页面（owner/position/loop/mode/selected）、Audits/Performance 支持 Actual vs Research、Overview 显示 actual 状态；桌面+移动无 console error/溢出；空/加载/错误/运行状态完整。
4. **Clean（干净）**：旧 dashboard routes/templates/JS/API 退役；旧 vp/live configs 在替换链路验证后退役；单一数据源、单一 nav、文档/TODO 一致。
5. **Reliability（可靠）**：paper/live 不重复下单；SL/TP 与 timeout 语义明确；失败可观测；测试/CI 覆盖契约 + 集成 + 浏览器回归；安全默认（paper / 仅 localhost / 明确确认）。

**建议 rubric（100 分）**：Truth 25 · Execution 25 · UX 20 · Clean 15 · Reliability 15。当前约 90/100（9/10）；要 10/10 需 ≥95 且无 P0 缺口。

## 3. 关键设计决定（先定，避免返工）

1. **先 Paper，后 Live**：新执行层先 `mode=paper`，用真实 micro bar next-open 模拟 fill；同一接口换 live adapter。**不直接拿真钱试新链路**。
2. **Step4 无状态不变**：`portfolio_decision.selected` 只给 proposal；busy/owner/position 只在新 execution/order management。one symbol one order，持仓期间忽略新 selected，只有 owner 退出后才可再进。
3. **复用 order management 资产，只做 Step4 适配（2026-12-19 修正）**：复用 `BinanceMarginClient` 下单原语、`Executor` sizing/入场、`ExecutionLoop` 状态机（one symbol one position/no redecide/pending timeout）、`GuardianExitAdapter` OCO 管理、`LiveRunner` 生命周期/持久化、`PaperExchange` 回放 harness；**Step4 v1 用 fixed SL/TP**（`ExitPolicyConfig(breakeven_r=0, trail_start_r=0, trail_distance_r=0, partial_tp=[])`），不启用旧默认 trailing/partial/BE；新 `Step4LiveRunner`（或注入 decision source）替换旧 `_decide`；旧 runner 保留 legacy 直到新链路通过。完整复用/缺口表见 [`order-management-reuse-map.md`](../archive/legacy-2026-12/notes/order-management-reuse-map.md)。
4. **Actual audit 独立**：新增 `execution_outcome_audit`（`basis=executed_order`, `execution_ref`）或等价明确结构；`portfolio_outcome_audit` 保留 selected counterfactual。两者可共用 outcome 计算，但 **key/schema/来源不同**，不互相覆盖。
5. **Timeout 语义分开**：
   - `portfolio_outcome_audit.timeout` = **research evaluation horizon**（macro-relative，15m_1h 48 bars）；
   - 实际执行的 exit 由 execution policy 决定（固定 SL/TP；是否加 hold-timeout 需另行决定并配置）。**actual audit 只记录真实 exit，不凭 audit timeout 合成 actual**。若未来 live 加 timeout，先作为 execution policy 实现，actual audit 再识别 `exit_reason=timeout`。
6. **priority 固定配置**，不 live 拖拽；multi-strategy 的 suppressed 只是同一次 decision 内 priority；busy 抑制是新 execution 状态（可在 dashboard 显示 `blocked_by_owner`，不进 Step4 artifact）。
7. **不把 evolution 放进 dashboard**；actual data/ledger 稳定后再离线设计。
8. **安全默认**：server 只 bind `127.0.0.1`；start/stop 需明确确认 + mode badge；paper 默认，live 需要显式开关 + 风险确认；所有执行动作写 log + audit。

## 3.1 Live 测试分工（2026-12-19 用户确认方向）

- **A 已确认**：live loop 自己按 decision interval 跑 Step4 决策链（history→observation→strategy_decision/portfolio_decision→selected），由 `ExecutionRunner` 执行；旧 vp/decide_action 不再用；0 LLM。
- **不设 cap**：risk base = **realtime Binance account equity**（按周期刷新；获取失败 → 不开新仓 + error）；`risk_usdt = equity × risk_pct`；risk_pct 取 decision 或 execution override。
- **daily-loss halt 已撤回默认（2026-12-19 用户澄清）**：旧 order management 没有 daily halt；用户记得的是 **open/pending 状态机**：open 持仓不新开/不反转，旧仓 SL/TP 管；pending 未成交会被最新 ENTER 替换。新 `ExecutionRunner` 已对齐；daily halt 不再默认/当前计划；只有用户另行要求时才作为独立可选项。
- **log**：先完成 logging v1（已落盘），live A 按 logging-design §5 事件契约补 live/risk 日志；用户确认 log system ready 后再启动 live。

- **真实 live 测试由用户 run/确认**：不发真实订单给 agent 自动执行；用户看 dashboard、下单、等待订单。
- Agent 负责：本地 architecture / dashboard UX、read-only/preflight、Binance broker 代码、paper replay、actual ledger/audit 分析、问题定位。
- 重要 sizing 语义：**risk base = cap（设置时）否则 account equity**；`risk_usdt = risk_base × risk_pct`；`cap` 同时是 notional cap；min qty/notional 不足直接 skip；`risk_pct_override` 可在 execution 层设（如 canary 0.1%），不改 Step4 artifact。
- canary 示例：cap 100 + risk 0.1% = risk $0.10 → BTC/XAUT 都低于最小下单量，会 skip；cap 100 + risk 1% = $1 或 no cap + equity $1,000 × 0.1% = $1 才可执行。

## 3.2 Live-first 修正（2026-12-19 用户确认）

- **真实 live 直接走 Binance Spot Margin（Cross）**：fake client 只是 adapter/loop 的单元测试，不是上线 gate；不要求先 fake-only 阶段。
- **preflight = 可选只读健康检查**（account equity / position / OCO / exchange filters / freshness），不是必须停留的阶段，不是“不产生 order 的模式”；可在 Start 前一键检查，也可直接 Start Live（失败/告警自动 log）。
- **Paper 不是生产必需**：只是本地确定性验证/回放；**`/live` 已改为 Live-only（2026-12-19）**；不再要求用户用 paper 当 live。
- **不设 cap**：risk base = realtime Binance account equity；`risk_usdt = equity × risk_pct`；默认 risk_pct **0.5%**，可 override **0.1%**，稳定后用户可改 **1%**。
- **decision interval**：不 hardcode 30m；从 profile `decision_interval_minutes` / `micro × N` 推导。当前 `15m_1h` = micro 15m × **2 = 30m**（v1 研究/回测的 grid）；live 默认沿用 30m。1×micro=15m 可行（bar 收盘后可决策），但属于改变 grid，需重新验证 v1；不静默切换。
- **无 daily-loss halt**（旧 order management 无此概念；用户确认撤回默认）。open/pending 规则按旧语义。
- **fake client test 目的**：仅验证 adapter/loop/reconcile/日志的确定性；真实 prod 验证 = real account + 极小仓 canary + actual audit/log。


### Phase 0 — 冻结契约（0.5–1 天）

**产出**：`docs/notes/execution-contract-v1.md`（或 design note）+ schema/test skeleton。

- `execution_order/v1`：`execution_ref`、`decision_key/source_key`、symbol、release、priority、side、qty、entry/sl/tp、`mode=paper|live`、`status`（proposed/filled/closed/rejected/cancelled）、owner、timestamps、fees/slippage。
- `execution_outcome_audit/v1`：`basis=executed_order`、`execution_ref`、`order_id/owner`、actual entry/exit/fees、`exit_reason=tp|sl|timeout|manual`、`pnl_r`、`bars_held`；不能用 selected counterfactual 代替。
- 状态机：`selected → proposed → filled → closed`；busy/owner；restart reconciliation；rejection 原因枚举。
- **验收**：contract reviewed；无旧 `ExitPolicy` 字段混入；schema tests；决定 paper 数据目录/文件命名。

### Phase 1 — Paper execution + actual outcome audit（核心）— **v1 core 已落盘（2026-12-19）**

> 已实现：`intents/decision_sources/brokers/exit_policies/paper_broker/ledger/reconciler/execution_runner` + `execution_outcome_audit`；6 tests；444 passed。尚未：live BinanceBroker/threaded runner；dashboard actual（Phase 2）。


- **复用 `src/execution/` 资产，不重写 order management**：
  - `Step4OrderAdapter`：`selected.order_intent` → 旧 `OrderPlan`/`Action`（或直接构造 `Executor` 入参）；`risk_pct` + balance → `risk_usdt`；`execution_ref`/owner/meta。
  - `ExecutionLoop`/`Executor`/`GuardianExitAdapter` 复用；`ExitPolicyConfig` **fixed SL/TP**（BE/trail/partial 全关）；`BinanceMarginClient` 原语复用。
  - `PaperExchange` → `PaperBroker`：micro bar next-open fill、OHLC/SL-first/gap、fee/slip、OCO；`mode=paper` 默认。
  - 新 `Step4LiveRunner`：复用 `LiveRunner` 线程/状态/日志模式，替换 `_decide` 为 Step4 selected；加 `execution_ref/owner`、actual fill（`get_avg_entry_price`/fills）、execution ledger、**restart reconcile**（现有 LiveRunner 不 hydrate，是 gap）。
  - 与 Step4 决策循环解耦（可手动/按时序跑 paper loop）。
- 新增 `execution_outcome_audit`：从 paper execution 的实际 fills 生成 actual outcome；`basis=executed_order`、`execution_ref`；tp/sl/timeout/manual；open 未决；idempotent。
- 保留 `portfolio_outcome_audit`（selected counterfactual）不变/兼容；新增对比视图数据。
- Tests（必须）：
  - selected → paper fill → tp/sl/timeout exit → actual audit；
  - one symbol one order：busy 期间新 selected 不重复进；
  - owner 退出后可再进；HOLD 不开仓；bad/rejected 不产生 fill；
  - restart 恢复未平仓/已完成，不重复执行；
  - actual audit `execution_ref`/`basis=executed_order`，与 selected counterfactual key 隔离。
- **验收 gate**：一条 historical paper replay（2–3 天数据/或回放）端到端产出 actual audit；测试全绿；无 LLM。

### Phase 2 — Dashboard actual：`/live` 真页面 + Actual 视图 — **Phase 2a（paper）已落盘；2b 真 live 待定**

> 2026-12-19：paper actual 已接：Audits basis filter、Performance actual selector、Overview actual、Live paper replay；真实 Binance live/threaded loop 未启用（real_live off）。自评 9/10；详见 `execution-actual-v1.md`。


- **/live**：mode badge（PAPER/LIVE）、loop start/stop（明确确认）、per symbol `owner/position/selected/last fill/next action`、busy 状态、last actual audit；未接 live 时只能是 paper。
- **Overview**：actual KPI 与 research KPI 分开；当前 binding + engine mode + running + owner/position；告警（stale data、disconnected、owner stuck、unexpected open）。
- **Audits**：basis filter（Research selected / Actual executed）；actual detail 显示 execution_ref/order/fill/fee/slippage；无 actual 时明确空状态。
- **Performance**：source selector Research vs Actual；actual 来自 `execution_outcome_audit`；不能混算；可显示 selected vs actual 差异（slippage/fee/exit）。
- **Data/Logs**：execution artifacts/orphan/last loop logs；operational events；Run paper step（可选）。
- API：`/api/live`（真状态）、`/api/executions`、`/api/audits`、actual performance；新增 contracts tests。
- **验收 gate**：Playwright 桌面/移动：paper loop → actual audit → Performance Actual；无 console error/溢出；start/stop/确认/错误状态；actual/research 不混。

### Phase 3 — 真实 multi-strategy（0.5–1 天）

- 需要一个第二 release（或 research-only release）作为第二 binding：`portfolio_decision` 真实多候选、priority、selected、`suppressed_by_priority`；不一定是实盘 release。
- 用真实数据跑一段：候选/选中/压制/actual 执行（paper）对照；验证 priority 顺序、busy/owner 不交给 Step4。
- Dashboard Decisions 显示 candidates/selected/suppressed；Live 显示 blocked_by_owner 原因。
- **验收 gate**：真实 `portfolio_decision` artifacts（非单测合成）；多候选 priority/suppressed；selected 才进入 paper execution。

### Phase 4 — Cleanup & hardening（1–2 天）

- 新执行链稳定后：
  - 退役旧 dashboard pages/templates/JS/API：`run`、旧 `decisions`、旧 `performance`、旧 `live`、旧 `logs`、`decision.html`、`/api/sessions|patches|audits|loop` 等（先保留 `/api` 只读直到确认无调用，再删）。
  - 把旧 JS runtime tests 迁移/删除（不要为旧 UI 保留维护负担）。
  - 退役旧 `vp_trend/vp_range`、旧 `live_runner` / `stages.run` / 旧 `audit/simulate/decision`——前提：新 live 完全替代且测试更新。
  - `/tools` 做 v2 页面（或保留旧页并明确 legacy；10/10 建议统一）。
  - 文档/README/TODO/架构图一处入口；旧 docs 已在 archive。
- 安全/可靠性：127.0.0.1、start/stop confirmation、mode badge、live 默关闭；执行日志/错误可查；config validate；drift 检查。
- 浏览器回归：Playwright smoke 脚本（pages + start/stop + actual audit + mobile no overflow）；测试里可选 skip 如果没 browser。
- **验收 gate**：`git ls-files` 不再有旧 dashboard 主档；旧 tests 已迁；`438+` tests 全绿；无旧 nav/旧 component；docs 无过期入口。

### Phase 5 — Forward validation & 10/10 验收（持续）

- Paper/forward 运行足够交易（建议 ≥30–50 actual closed，或按 release 定），积累 actual outcomes；
- 对比 selected counterfactual vs actual（fill/slippage/fee/exit）；无系统 error/unexpected open；
- 用 rubric 打分；≥95/100 且 P0 清零 → 10/10；
- 之后才讨论 actual-driven evolution（offline；LLM 可选）；不是 dashboard 10/10 的前置。

## 5. 实施顺序（一句话）

**Phase 0 contract → Phase 1 paper execution + actual audit → Phase 2 /live + Actual dashboard → Phase 3 real multi-strategy → Phase 4 legacy cleanup/hardening → Phase 5 forward & score。**

第一个具体动作（下一步）：写 `execution-contract-v1`，先从 **paper-only** 实现，不要碰旧 LiveRunner；等 paper 端到端通过，再让 `/live` 变真页面。

## 6. 风险 & 过度设计防护

- **不要重写 order management**：复用 `BinanceMarginClient` + `Executor` + `ExecutionLoop` + `GuardianExitAdapter` + `LiveRunner` 生命周期；只做 Step4 adapter。**不要启用旧默认 trailing/partial/BE**（fixed SL/TP 配置）；详见 `order-management-reuse-map.md`。
- **必须补齐旧 execution 的 4 个 gap**：actual fill 价（不是参考价）、actual fee/ledger、execution_ref/owner、restart reconcile；旧 `PaperExchange` 只是价格路径测试，需升级为 OHLC paper broker。
- **不要为了让 live 看起来完成而自动开真钱**：paper 默认；live 显式确认/风险 gate。
- **不要用 actual audit 混 selected counterfactual**：任何 KPI/进化都分 basis；否则 10/10 是假的。
- **不要先做 evolution**：无 actual execution 的进化=过拟合 counterfactual。
- **不要保留双 UI**：Phase 4 必须退役旧 dashboard；否则“干净系统”不达标。
- **不要为 multi-strategy 硬造弱策略**：可以用 research release 验证架构；没有 edge 就如实说明。
- **不要让 timeout 偷换 actual exit**：evaluation horizon vs execution exit 分开；actual 只记录真实 exit。
