# Dashboard v2 — QA & review（2026-12-19）

**Self-score: 9/10**（scope: Step4 read-only research dashboard；不包含 live/actual execution，因为尚未接 order management）。
10/10 缺的两点：① `/live` 仍是 placeholder（真实 owner/positions/loop 未接）；② 旧 legacy APIs/templates/JS 还在（仅兼容旧 tests/legacy，新 nav 不指向）；`/tools` 仍复用旧页面（功能/样式可用，但非 v2 模板）。

## 已做的 QA（Playwright headless Chromium + TestClient）

- 1440×1000 桌面截图：Overview / Decisions / Decision detail / Audits / Audit detail / Performance / Data / Live / Logs / Tools；**无 console error / pageerror**。
- 交互：
  - Decisions 默认 `ENTER (selected)` 4 条；切 action=all 772 条 + 分页 25/页；next 26–50；detail 打开 selected order/candidates/outcome；
  - Audits 点行显示结构化 outcome；Run audit 点击 → `resolved=2 written=0 open=0 pending=0`（真实 canonical audit）；
  - Performance symbol filter（BTC → n=2）；equity 从 0 起；
  - Tools 从最新 Step4 selected 带入 entry/sl/tp/direction → Calculate 成功；
  - Logs 搜索 `portfolio_outcome_audit` → 14 events；component chips/level/window 过滤；新 Logs 不再显示旧 LLM 读盘卡；
  - 空数据根（临时 root）：Overview/Decisions/Audits/Performance/Data 无 error、空状态可读。
- Mobile 390×844：Overview / Decisions / Audits / Performance / Data / Live / Logs / Tools **无横向页面溢出**；表格 <640px 变成带 data-label 的 stacked cards；641–900px card 内横向滚动。
- 性能：Step4 decisions API 首次 100ms 内（binding cache TTL 5s；之前 4.2s，因逐条重载 config）。
- `438 tests passed`；`config_validate` 0/0；旧 dashboard flow/JS runtime tests 仍过。

## 关键修复记录

1. `v2.js` banner(el) 支持 id；修复 overview 首次渲染 `innerHTML on string`。
2. Decisions/Audits tbody 嵌套 table 修复（拆 `decisionRows` / `auditRows`）。
3. Overview double-grid 修复（bindings 全宽）；详情/overview 表格不裁切（card overflow）。
4. single `strategy_decision` 显示 binding priority=10（不再 `—`）；audit 也补 priority。
5. bindings 显示有效 timeout = 48 bars（profile），不再 "profile default"。
6. 新增 v2 Logs（原 old Logs 依赖旧 LLM 读盘/旧组件）；event message 从 JSON 改为 k=v 摘要。
7. 移动端 table data-label、min-width 修复（原 <640px 值在屏幕外）。
8. API binding cache；API 只读 canonical/Step4 artifact；无旧 decision/read/loop。
9. Tools `从最新决策带入` 改接 `/api/step4/decisions?action=enter&limit=1` selected。
10. 真实 canonical QA artifacts：BTC/XAUT 各 386 条 `strategy_decision` + 2 条 resolved `portfolio_outcome_audit`（`data/` gitignored；本轮 QA 生成，0 LLM）。

## 仍留在 TODO

- live 接 order management / owner / positions → `/live` 真页面；
- actual execution outcome audit（executed basis + execution_ref）；
- old legacy routes/templates/JS/API 的最终退役（tests 旧 JS runtime 仍用）；
- 可选：新 Tools 页面、浏览器自动化 regression、更多真实 audits 后的 performance 复验。


## Actual paper update（2026-12-19，之后）— 自评仍 9/10（scope 扩大）

- 新增 actual paper execution：`paper_replay` CLI/服务、`execution_outcome_audit`；historical paper replay（非真钱；cap100/risk0.5% cap-based）：BTC size_zero（min qty）跳过 / XAUT 1 closed TP +1.954。
- Dashboard：Audits basis (All/Research/Actual paper)、Performance source (Research/Actual/All)、Overview Actual paper 区、Live paper 页面（Run paper replay）；真实 live off。
- 验证：448 tests；actual filters/overview/live controls/preflight/run Playwright 无 console error；证据 `evidence/dashboard-v2/actual-audits.png`、`actual-performance.png`、`live-paper.png`、`overview-actual.png`。
- 9/10 = paper-first execution core + actual dashboard；10/10 仍差：real Binance live broker/threaded loop、真实 multi-release、legacy 退役、forward。
