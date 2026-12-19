# Dashboard redesign plan + audit t1 / timeout（2026-12-19）

> 目的：保留现有 dashboard 的 **style / UX 语言**（dark sidebar shell、card/table/filter/pager、badges、SVG charts、SSE/log、响应式），把内容层重新对齐到 Step1–4；删除旧 architecture 的 Evolution / 旧 decision/read/audit / hash-heavy 展示。

## 1. Audit 时间逻辑（当前 vs 建议）

### 当前

- Step4 `ts` = 决策 bar 的 `open_time`（Obs 在该 bar 收盘后可用）。
- `15m_1h` profile：micro 15m / macro 1h / decision grid 30m；`pending_timeout_minutes=120`（仅旧 limit 的 fill window；不是本次 audit 的持仓超时）。
- **新 `portfolio_outcome_audit`**（`outcome_audit.py`）：
  - `t1` = 下一根 micro bar open（`ts + micro_ms`）→ 市价成交；`fill_wait_bars=1`；
  - 从 fill bar 起扫未来 micro bars：SL/TP、SL-first、gap-through；到数据末尾仍未触及 → `open`；
  - 没下一根 bar → `pending`；只写 resolved `tp/sl`；
  - **没有 timeout**；`open` 可无限持续（重跑等未来数据）。
- **旧 Stage 6 `src/stages/audit.py`**：
  - forward 从 `ts + micro_ms` 开始；旧 `simulate_order` market 用 `order.entry`（旧口径，不是 next-open）；
  - `RESOLVED=("tp","sl","no_fill")`；`no_fill` 是 limit 的 fill_window；**成交后没有 timeout**；不碰 TP/SL → `open`；`pending` 是 forward 不够；
  - `ensure_history` 拉 `ts+micro` 之后的 raw 直到当前。
- 结论：**当前旧/新 audit 都没有“持仓超时”；“要么 tp/sl 要么超时”目前不成立。** 另外 `t1` 是 micro fill，不是 macro 决策点。

### 建议（灵活、非 fixed）

- **t1（fill）**：仍固定 = **下一根 micro bar open**（`ts + micro_ms`；market 执行语义，不应改成 macro）。`fill_wait_bars=1`；没下一根 → `pending`。
- **timeout/horizon**：用 **macro 相对时间**，不是固定秒/固定 micro bars：
  - profile 或 release 配置 `audit_timeout_macro_bars`（如 `15m_1h`: `N`；`1h_4h`: `N`）→
    `deadline = ts + N × macro_ms`（`macro_ms` 来自 profile：1h 或 4h；不是 hardcode）。
  - 可选 per-release override `audit_timeout_macro_bars`；默认值可 profile-level（示例：`15m_1h` 48 macro bars=48h；`1h_4h` 24 macro bars=96h；实际按策略持有分布/evolve 设定）。
  - 从 fill 起只扫到 deadline；若先碰 SL/TP → `tp/sl`；若到 deadline 仍未碰 → **`timeout`**，按 **deadline 之后第一根 micro bar open** 平仓（避免 lookahead；或无下一根 bar 时 pending）；fee 计；risk_unit / R 与 tp/sl 同口径；`timeout` 算 resolved，供 dashboard/evolution。
  - 若现在还没到 deadline 且没碰 → `open`（未决）；没 next bar → `pending`。
- `resolved` 集合：`tp | sl | timeout`（旧 audit 另有 `no_fill`，仅 legacy limit）；`open/pending` 不写最终 audit。
- **不要**把 `t1` 或 timeout 写死成 30m/1h；`t1` 用 micro（execution），horizon 用 macro（profile）。
- 对旧 `src/stages/audit.py` 如继续维护：同样加 timeout + 记录 `t1`；当前新 Step4 以 `portfolio_outcome_audit` 为准。

> 下一步：在 `portfolio_outcome_audit` 实现 `audit_timeout_macro_bars`（profile/release）+ `timeout` outcome；测试 pending/open/timeout/tp/sl；先不改旧 audit。

## 2. 当前 Dashboard：sections & elements（实现盘点）

**Shell/UX（保留）**：`base.html` sidebar shell；brand/gold；env chips（data/commit/timezone）；nav icons；`main` wrap；skip link；SSE conn banner；responsive burger；`app.css` dark tokens（bg/base/surface/border/text/bull/bear/warn/info/gold）、cards、tables、filters、badges/chips、pager、SVG charts、empty state、fold/details、job bar。这些是**可复用的 style/UX 主体**。

| 页面 | 当前主要 sections / 元素 | 数据/依赖 | 处理建议 |
|---|---|---|---|
| **Live** | loop control（symbol 多选、trade/dry-run、balance/risk、legacy strategies `vp_trend,vp_range`、start/stop）；session banner；symbol cards；SSE、orders/positions/read/action 等 | 旧 `/api/loop/start`、旧 `LiveRunner`/`decide_action`、旧 decision/read/audit | **重做为 Step4 portfolio monitor**；在 order mgmt 未接前明确 "Step4 live not wired"，不要拿旧 vp_* 当当前策略；只保留 loop control 的 UI 语言/SSE |
| **Run** | Backtest 窗口（symbol/step/days/from/to/全量/strategy/预检/拉 raw/计算 read+decision/审计/运行进化/Stop）；Audit 旧；**Evolution**（网格/LLM 提议、train/test、应用采纳、history）；Run once | 旧 feature/read/decision/audit/evolution/patches；旧策略 | **拆掉旧 Run/Evolution**；新 Run 只保留：Step4 decision（single/multi）、outcome audit、数据/观测刷新（未来）；**Evolution 从 dashboard 移除**（离线研究/后续单独设计），不再有 apply patch UI |
| **Decisions** | 过滤 symbol/result/strategy/direction/search/rows；summary chips；table Time/Symbol/Macro/Micro/Conf/Strategy/Direction/RR/Result；detail = Order / Outcome(old audit) / Actions(old strategies) / Read(LLM) / Live vs audit / Trace(keys/hashes) | 旧 `decision` artifact + `read` + 旧 `audit`；hash/key/共置信度/read 是主表 | **重做为 portfolio decisions**：symbol/time/release/priority/side/action/selected/suppressed；HOLD 只作为候选；detail = selected order + candidates + suppressed + outcome audit + binding/release (debug 折叠)；**hash/read/confidence 不进主表** |
| **Performance** | KPI Net R / Win / MaxDD / Calmar；Equity；Decision quality 散点（confidence，hold toggle）；By strategy；By confidence(read)；Trades | 旧 audit + 旧 decision + read；偏向旧 confidence 分析 | **重做为 outcome-performance**：KPI Net R/PF/Worst/MaxDD/fee drag；Equity；By release/side/regime/vol/ADX；Trades；来源 badge **selected counterfactual vs actual executed**；confidence/read 分析仅当 Step3 启用时才出现 |
| **Tools** | Position size calculator（symbol/precision/direction/entry/sl/tp/risk → qty）；从最新 decision 带入 | `/api/tools/qty`、旧最新 decision | **保留 Position size**（可继续用）；"从最新决策带入" 改接新 `portfolio_decision.selected`；不再放旧 patch/evolution/tools |
| **Logs** | log health；component chips；filters symbol/level/window/search；table；auto-refresh | `/api/logs`、`logs/app.jsonl` | **保留**，是操作/排障基础；加 Step4 stages (`strategy_decision`/`portfolio_decision`/`portfolio_outcome_audit`) 的 component 过滤即可 |
| **API/后端** | core：health/logs/stream/sessions/decisions/gate/audits/jobs；pipeline：overview/dataset/history/audit-history/run plan/patches/apply/run；audits：performance/trades；tools：qty；loop：start/stop/status | 深度绑定旧 `decision`/`read`/`audit`/旧 strategies/旧 loop | **新 dashboard 不复用旧 session/decision API**；新 API 只读 `config/strategy_decision.yaml` + `portfolio_decision` + `strategy_decision` + `portfolio_outcome_audit` + canonical data stats；旧 API 标 legacy |
| **Nav** | Live / Run / Decisions / Performance / Tools / Logs | — | 新 nav 建议：**Overview / Live / Decisions / Audits / Performance / Data / Logs**（Tools 可收进 Data 或保留） |

## 3. 新 Dashboard：建议 IA / 页面

保留 dark sidebar/card/table/filter/badge/SVG chart/SSE/响应式风格；信息层级从 **“hash/read/decision trace”** 改成 **“binding → decision → outcome → performance”**。

1. **Overview**（新）
   - 当前 bindings：BTC `ema_adx_band_btc_v1` (both, priority 10) / XAUT `ema_macro_trend_xaut_v1` (short-only, priority 10)；
   - 今日/最近：selected、suppressed、pending/open audit、最近 resolved outcomes；
   - 风险 banner：`RESEARCH / COUNTERFACTUAL`、XAUT short-only、data age、config validate。
2. **Live**（order mgmt 接上后主用）
   - Loop control（symbol / start-stop / dry-run/trade / cap/risk）、owner/position/current selected；
   - 现在未接：显示 **"Step4 live not wired"** 空状态 + 当前 binding 只读；不显示旧 vp_trend/vp_range 作为活跃策略。
3. **Decisions**
   - 主表：Time | Symbol | Release | Priority | Side | Action | Selected? | Suppressed | Outcome (audit badge)；
   - filters：symbol/release/priority/action/selected/date；
   - detail：selected order（entry/SL/TP/risk/fee/net RR）、candidates（priority 排序、HOLD/enter）、suppressed_by_priority、binding hash/decision key 折叠在 Debug；
   - **不显示 read conf/score**（Step3 未启用时不显示；启用后才加）。
4. **Audits**
   - 主表：Time | Symbol | Release | Priority | Side | Entry/Exit | Outcome (`tp/sl/timeout/open/pending`) | R | basis；
   - header 明确 **selected counterfactual**（当前）vs **executed actual**（未来）；
   - 过滤：symbol/release/outcome/basis/date；
   - detail：outcome 字段、forward window、cost、selected view、source key 折叠；
   - actions：Run audit（触发 `portfolio_outcome_audit`）；不显示旧 audit/no_fill 的旧语义。
5. **Performance**
   - 来源 selector：**Research (selected counterfactual)** / **Actual (future)**；默认 research 时明显 badge；不能混；
   - KPI：Net R、PF、Avg R、Worst、MaxDD、fee drag、n；
   - Equity + drawdown；By release / side / regime / vol_state / ADX；Trades。
   - 去掉旧 read confidence scatter / By confidence（除非 Step3 启用）。
6. **Data**
   - canonical data：BTC/XAUT obs counts、时间范围、profile、manifest/QA；Step2/3 状态（Step3 reads=0/disabled）；config validation；releases/bindings；
   - 可选：audit history summary；不显示巨大 hash table。
7. **Logs** — 原样保留，加新 components。
8. **Tools** — Position size 保留；可从 selected 带入。旧 patch/evolution/backtest window 不在新 nav。
9. **Research**（可以是轻量链接页）— 链接到 `research/step4/reports` 与 review/TODO；**不**把 LLM 进化/apply 放 dashboard。

## 4. 要清理/降级的内容（建议）

**建议从新 dashboard 删除/隐藏：**

- **Evolution**（网格搜索、LLM 提议、train/test、apply patch/history）——先完全从 UI 去掉；进化应是独立 offline research loop（evidence → local/optional LLM → validator → ledger → new release），不在 dashboard 直接改 live；
- **旧 Backtest 窗口 / Run once**（feature/read/decision/旧 audit）——旧 architecture；保留 legacy 入口或隐藏；
- **旧 decision 表/详情里的 Read、Confidence、Macro/Micro、Actions（旧策略）、Live vs audit、Trace key 列表**——换成 release/priority/selected/suppressed/outcome；
- **旧 audit/no_fill 作为主 audit**——新 audit 是 `portfolio_outcome_audit`（tp/sl/timeout；pending/open；counterfactual）；
- **hash/key 主展示**——hash 对 cache/audit 仍重要，但降级到 detail 的 Debug/折叠；主 UI 显示 release、priority、basis、short key（如 8 位）就够；
- **旧 vp_trend/vp_range / 旧 live loop** 作为 current 状态——新 Live 不显示为当前策略；
- **旧 evolution/patches 页面/按钮**——删除；等新的 evolution 设计单独实现；
- **旧 `/api/sessions` 等依赖旧 decision/read 的 API**——新 dashboard 用新 API；旧 API 保留 legacy fallback 直到旧页面删除。

**保留/重用：**

- Sidebar shell、brand、env chips、dark tokens、cards、stat、table、filters、badges/chips、pager、SVG chart、SSE、job bar、empty/loading/error、responsive burger、skip link、timezone NZ note；
- Logs、Position size、health/overview 的基本交互；
- 顶部 badges 的语言；可保留 `RESEARCH` / `COUNTERFACTUAL` 等语义 badge；
- 旧 backend API 可暂留（legacy），但新页面不要调用。

## 5. 实现顺序（建议）

1. **先做 audit timeout（后端）**：`audit_timeout_macro_bars`（profile/release）+ `timeout` outcome；补 tests；更新 outcome audit 报告。
2. **新 API 只读层**：`/api/step4/overview`、`/api/step4/bindings`、`/api/step4/decisions`、`/api/step4/decision/{key}`、`/api/step4/audits`、`/api/step4/audit/{key}`、`/api/step4/performance`、`/api/step4/data`；不碰旧 `sessions`/`decision`。
3. **新页面**：复用 `base.html`/`app.css`；先 Overview → Decisions → Audits → Performance；Live 仅 placeholder；Data 简单；Tools/Logs 保留。
4. **旧页面/导航**：从 nav 移除 Run/Evolution；旧 routes 可以保留 `/legacy/*` 或隐藏；旧 API/legacy 代码最后再删。
5. **不要**现在做 evolution；等 actual execution audit + 数据累积后，再按 evidence/local/optional-LLM 的离线设计接（见上一轮讨论）。

## 6. 当前建议

- **先改 audit 的 timeout/t1 逻辑 + tests**（后端）；**再上 dashboard 新只读 API/页面**。
- **Evolution 从 dashboard 先拿掉**；旧 dashboard 的 Run/Evolution/旧 decision/read 数据不要搬进新首页。
- **保留 style/UX**，重写信息架构；hash/key 降级为 Debug，release/priority/basis/audit outcome 为主。


## 7. 实施状态（2026-12-19 追加）

- **已实现**：profile `audit.timeout_macro_bars`（15m_1h=48 / 1h_4h=24）+ outcome audit `timeout`（`deadline = ts + N*macro`；next micro open exit）；tests。
- **已实现 dashboard v2（只读）**：`/overview`（bindings/latest/KPI）、`/live`（placeholder，明确 Step4 live not wired）、`/decisions`（candidates/selected/suppressed + detail）、`/audits`（outcome/basis、Run audit）、`/performance`（KPIs/equity/by release/side）、`/data`（canonical/Step3/bindings）、`/logs`、`/tools`。
- 新 API：`/api/step4/{bindings,overview,decisions,decision/{symbol}/{key},audits,audits/run,performance,data,live}`。
- 新 nav 已移除 `/run`、Evolution、旧 decision/read/hash 主展示；`/` → `/overview`；`/run` → `/overview`；旧 `/api/sessions|performance|patches|audits` 与旧 JS/templates 保留 legacy（tests 仍用）。
- 验证：**438 tests passed**；`config_validate` 0/0；旧 dashboard flow/JS runtime tests 仍 pass；新 dashboard API/page test 通过。
- **尚未做**：Live 真正接 order management/owner/positions；actual execution outcome audit；dashboard 的旧 API/旧 templates 最终退役；browser 视觉逐页验收（当前只有 TestClient 200 + JS syntax check）。


## 8. Iteration 2 — browser QA & polish（2026-12-19）

- 用 Playwright headless Chromium 逐页验收 1440×1000 与 390×844；截图/proof 见 `docs/notes/evidence/dashboard-v2/`、QA 记录 `docs/notes/dashboard-v2-qa-2026-12-19.md`。
- 修复：overview banner bug、嵌套 table、double grid、裁切、single priority、bindings timeout、mobile 表格 data-label、logs message、API binding cache（4.2s → <0.1s）、Tools prefill 改接 Step4 selected。
- 新 v2 Logs 页（`/logs`）；旧 Logs/LLM 读盘卡退役（旧模板保留 legacy）；base nav 换成 SVG 图标；8 个 nav 页。
- Playwright 交互验证：Decisions 默认 ENTER/切 all+分页、detail、Audits detail + Run audit、Performance symbol filter、Tools prefill/calculate、Logs 搜索/过滤、空 root 空状态。
- 最终：438 tests passed；config 0/0；桌面/移动无 console error/page overflow；**self-score 9/10**（剩余：Live 未接真实执行；legacy routes/templates 未最终删除；Tools 复用旧模板）。
