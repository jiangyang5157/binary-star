# Execution actual v1 — paper execution → actual audit → dashboard（2026-12-19）

> **Historical / superseded（2026-12-19 后续注）**：本文是 **Live A 之前**的 Phase 2a 阶段记录（当时 `/live` 还是 paper 页面、`ENABLE_REAL_LIVE` 仍在、legacy 尚未清）；后续已实现 `BinanceMarginBroker`/`LiveLoop`/真实 `/live`、移除 env gate 并清理 legacy。文中测试数、`ENABLE_REAL_LIVE`、`paper_only`、`/api/live` 等描述均已过时。当前行为见 [`README.md`](../../README.md)、[`live-a-design.md`](live-a-design.md)、[`multi-symbol-live.md`](multi-symbol-live.md)、[`performance-metrics.md`](performance-metrics.md)；本文仅作历史记录。

## 当前自评：9/10（scope: paper-first execution core + actual dashboard）

**9/10 已达成**：新 order management core + paper execution + actual execution outcome audit + dashboard Actual 视图 + `/live` paper 页面 + 真实 CLI paper replay + 445 tests。  
**不是 10/10**：Live A P0 已接入 `BinanceMarginBroker`/`LiveLoop`/real `/live`（`ENABLE_REAL_LIVE=1`；默认关闭；真实 canary 未跑）；真实 multi-release priority 未跑；legacy dashboard/runner/exit policy 未退役；forward validation 未做。

## 本轮新增（2026-12-19）

- `src/execution/decision_sources.py`：`latest(symbol, as_of=...)` — replay 按 bar time 取 **as_of 之前最新 decision**，避免 replay 用未来 decision；`items_ttl` 与 view cache 分离。
- `src/execution/paper_replay.py` + `src/stages/paper_replay.py`：paper replay service/CLI；Step4 decisions → `ExecutionRunner` → `PaperBroker` → `ExecutionLedger` → actual audit。
- `src/dashboard/api/dashboard.py`：
  - `/api/audits?basis=all|research|actual`：research (`portfolio_outcome_audit`) 与 actual (`execution_outcome_audit`) 合并/筛选；每行 `actual` / `execution_ref` / `owner` / `mode`。
  - `/api/performance?basis=research|actual|all`：default research（保持兼容）；actual 来自 executed fills；`basis_label`。
  - `/api/live`：paper status（`paper_only=true`, `real_live=false`, per-symbol ledger/actual）；`POST /api/paper/replay?symbol=` → paper replay；`POST /api/audits/run-actual`；`GET /api/executions`。
  - `/api/overview`：per-symbol `actual_count`/`latest_actual`；`/data`：execution_outcome_audit count + ledger counts。
- Dashboard：
  - Audits：Basis 筛选（All / Research / Actual paper）；actual badge `ACTUAL (paper)`；detail actual execution_ref/owner/mode/qty。
  - Performance：Source selector Research / Actual / All；actual KPI/equity/by release/side/trades。
  - Overview：新增 **Actual paper execution** 区（actual closed/netR/PF/worst + latest actual audits）；顶部说明 research + actual，真实 live off。
  - Live：**placeholder 已替换为 paper execution 页面**——per symbol ledger/actual/owner/latest actual + **Run paper replay**；明确 `PAPER EXECUTION · real-money live OFF`；真实 live checklist。
  - Data：新增 actual audits / ledger closed。
- 历史 paper replay（historical replay；**不是真钱**；0 LLM，data/ gitignored；**cap_usdt=100；risk base=cap；intent risk_pct=0.5% → risk $0.50**）：
  - BTC：2299 bars，submitted 0 / closed 0 —— qty 计算 ≈0.0005 < min_order_qty 0.001 → **size_zero，跳过（不向上凑整）**
  - XAUT：2298 bars，submitted 1 / closed 1 → actual audit TP **+1.954**（qty 0.012；execution_ref `ex_138fc1de54580368`）
  - 说明：XAUT 两个 selected 在 12-16 重叠，owner 只执行第一个，busy 期间第二个被 skip（one symbol one order）；paper actual 1 笔 vs research counterfactual 2 笔 —— **这正是 actual 与 counterfactual 的区别**。
  - cap/risk 语义（与旧 live 对齐）：**cap 作为风险基数**（`risk_usdt = cap × risk_pct`）；未给 cap 才用 account equity 作为风险基数/名义上限。**0.1% 风险不是 equity 0.1%（除非 cap 未设）**；cap 100 + risk 0.1% = risk $0.10，低于 BTC/XAUT 最小下单量 → preflight 会 skip；cap 100 + risk 1% = risk $1 / 或 no cap + equity $1,000 + risk 0.1% = $1，才可执行。
- tests：`tests/unit/test_execution_core.py` 8（含 sizing/reset）+ actual/preflight dashboard tests；**448 tests passed**；config 0/0。
- Playwright：Audits actual filter（1 row）、Performance actual（n=1 net +1.954）、Overview actual KPI、Live Execution controls/Preflight（cap 100/risk 0.5 OK；cap 100/risk 0.1 SKIP；Risk1.0 OK）/Run fresh paper replay 无 console error。
- **Fresh replay**：`Run paper replay` 默认 `fresh=True`，先重置该 symbol 的 paper ledger + execution_outcome_audit（若存在 non-paper/live 数据则拒绝）；避免重复 replay 时把历史上 busy 被 skip 的 selected 补执行（之前重复点击曾造成 BTC actual 2 笔不一致）。
- **Live UX controls（2026-12-19 更新）**：`/live` 只保留 Live；symbol、Risk % override、realtime equity、Start/Stop、Preflight；无 cap/equity；`ENABLE_REAL_LIVE=1` 才 enable。Paper replay 从 /live 主流程移除（研究 API 仍保留）。

## 关键决定（已执行）

- **Real-money live 不启用**：paper 是默认；`/api/live` 明确 `paper_only=true, real_live=false`；无真实下单。
- Actual audited R 来自 **paper fills/exit/fees**（不是 selected counterfactual）；`basis=executed_order`。
- `ExecutionRunner` busy 期间跳过的新 selected **不追单**；paper actual 与 research counterfactual 数量可以不同。
- 旧 `src/execution/live_runner.py`/`exit_policy.py`/旧 dashboard 保持 legacy；新核心没新增 `step4_*` 文件。

## 仍待 10/10

1. `BinanceMarginBroker`（包装 `BinanceMarginClient`）+ live actual fill/exit events + `ExecutionRunner` threaded live loop + real reconciliation；real-money 需明确批准。
2. dashboard 真 live 状态（owner/position/loop start-stop）；当前 `/live` 是 **paper replay**，不是真钱 live。
3. 真实 multi-release priority（research release 也可）+ suppressed/busy 对照。
4. legacy 退役：old dashboard routes/templates/JS/API、old `live_runner`/`exit_policy`/`guardian_adapter`/`adapter`、old `vp_*` configs、old JS runtime tests。
5. forward validation（≥30–50 actual closed）& rubric 复核。

## Live UX controls（ready for user play，2026-12-19）

- `/live`：`Execution controls`：
  - Mode: **Live**（`ENABLE_REAL_LIVE=1` 才可 Start；默认 disabled；paper 不在 /live 主流程）
  - Symbol、Cap USDT、Risk % (override)、Paper equity USDT
  - **Preflight**：只读 sizing；使用 latest ENTER（如 latest 是 HOLD 会标明 “current latest = HOLD; preview uses latest ENTER”）；显示 risk base/source、risk USDT、qty、notional、min qty、entry/SL/TP、decision ref；min qty 不足显示 SKIP。
  - **Run fresh paper replay**：默认重置该 symbol 的 paper ledger/actual audits 后重放；`/live` per-symbol 显示 submitted/closed/actual audits/ledger events/latest actual。
- `risk 0.1%` 的说明：risk base = cap（设置时）→ `cap100*0.1%=$0.10` → BTC/XAUT 都低于 min qty → SKIP；`cap100*1%=$1` 或 no cap/equity1000*0.1%=$1 → 可执行。
- 真实 live 仍 OFF；目前 UI 是给用户 play 的 **paper controls**。真实 live start/stop + Binance adapter 会按用户-run 方式再加。
