# Logging design — Pipeline → LLM → Execution → Audit → Dashboard（2026-12-26 Synced）

> **Current (2026-12-26)**: Active log file is `<data_root>/logs/app.jsonl` → **`data/live_fut_15m/logs/app.jsonl`** (10 MB × **10 rotating backups**; routine 2xx dashboard polling GETs are silenced).
> Real Live (`BinanceMarginBroker` + `LiveLoop` + `One-Shot ExitPolicy v2`) and Pure-LLM strategy events (`llm_strategy`, `live`, `risk`, `execution`, `execution_outcome_audit`, `llm_outcome_audit`) are all live in production; legacy Step3 `observation_read` / Step4 `strategy_decision` rows below remain for historical context only.
> 日志是诊断数据，不是交易状态源；交易事实仍以 `execution/ledger.jsonl`、`execution_outcome_audit`、broker 为准。日志写入失败绝不阻断交易。

## 1. 位置与基本结构

- 文件：`<data_root>/logs/app.jsonl`（当前默认 `data/live_fut_15m/logs/app.jsonl`；JSONL 追加写；>10 MB 轮转保留 10 份 `app.jsonl.1`..`app.jsonl.10`；gitignored）。
- 每条：`{"ts": ISO(UTC), "level": info|warn|error, "component": "...", "event": "...", ...fields}`。
- `ts` 是**日志写入时间**；决策 bar 时间用 `decision_ts`，成交/退出用 `event_ts`/`exit_ts`；不要用 `ts` 存业务时间（会与保留字段冲突被丢弃）。
- 查询：Dashboard `Logs`（v2）或 `/api/logs?flow_id=... / run_id=... / request_id=... / component=... / event=... / symbol=... / q=...`；CLI：`python3 scripts/log_query.py --flow ... --json`。
- 级别：event 含 `error` / `ok=false` / returncode≠0 → error；`skip/size_zero/broker_rejected/stale/halt/blocked/...` → warn（多数显式传入）。

## 2. 关联 ID（诊断主键）

| id | 由谁产生 | 关联 |
|---|---|---|
| `run_id` | 每个 stage 批/`paper_replay`/live session | 一次批量/一次循环的所有日志 |
| `flow_id` | dashboard 请求 request_id（或由调用方指定） | 一次用户动作 + 它触发的后台日志 |
| `request_id` | dashboard middleware（每个 `/api/*` 请求） | request + action 行；响应头 `X-Request-ID` |
| `execution_ref` | `ExecutionRunner`（`ex_...`，owner） | submitted → filled → closed → actual audit |
| `decision_ref`/`key` | Step4 artifact key | strategy_decision / portfolio_decision / audit / execution |
| `order_id` | broker/paper | 订单提交 ↔ fill |
| `symbol`, `decision_ts`, `event_ts` | 调用方 | 时间/标的关联 |

示例：`/api/paper/replay` 的 request_id = `req_...` → `dashboard/request`、`dashboard/paper_replay` → `paper/start` → `execution/order_submitted` → `execution/fill` → `execution/exit` → `paper/done` → `execution_outcome_audit/start/actual/done`；`execution_ref` 贯穿订单↔audit。

## 3. 组件/事件目录（已实现）

| component | 事件 | 关键字段 / 用途 |
|---|---|---|
| `history` | start / done / warn / error | run_id、from_ms/to_ms、fetched/klines/derived；缺数据/derived 错误 |
| `observation` | start / done / item / skipped / error | run_id、count、built/reused/skipped/failed、skipped_ts、errors；≤8 ts 时逐条 `item`（status/key） |
| `observation_read` | start / done / call / fallback / error | run_id、read key、model/usage/elapsed_ms/fallback；Step3 可选 |
| `strategy_decision` | start / done / **decision** / skipped / error | run_id、decision_ts、key、action、release、priority、side、reason_codes、candidates/suppressed、reused、read_mode；skipped reason=no_observation |
| `portfolio_outcome_audit` | start / done / **outcome** / open / pending / bad_order / error | decision_ts、source_key、release/side、exit_reason、pnl_r、key、written |
| `execution_outcome_audit` | start / done / **actual** / error | execution_ref、decision_ref、exit_reason、pnl_r、key、written；只从 ledger fills 生成 |
| `execution` | **reconcile / order_submitted / fill / protect / exit / order_cancelled / pending_replaced / decision_skipped / order_skipped / error** | run_id/flow_id、symbol、execution_ref、decision_ref、decision_ts、release/priority/side、qty、entry/SL/TP、risk_base/source、risk_pct、risk_usdt、notional、order_id、exit_reason/price/fee/bars_held、skip reason；pending 被新 ENTER 替换时 `order_cancelled`/`pending_replaced`（old/new execution_ref） |
| `paper` | start / done | run_id/flow_id、fresh、cap/risk/equity、bars、submitted/closed、blocked、audit counts |
| `dashboard` | request / preflight / paper_replay / audit_run / actual_audit_run / action_error / client_error | request_id/flow_id、method/path/status/elapsed_ms、action params/result、error、page/message/stack |
| `server` | start | version/commit/data_root/port |
| `job` | start / done | 旧后台 job 外壳（legacy 仍保留） |
| `risk` | **implemented** `account_equity` / `equity_error`（realtime Binance cross equity；获取失败不开新仓） | live A P0；无 daily-loss halt |
| `live` | **implemented** session_start/stop、decision_cycle_done/error、error | live loop A；复用 execution 事件 |

> **`order_skipped` reason**：`bad_intent` / `below_min_qty` / `size_zero` / `broker_rejected`。  
> **`decision_skipped` reason**：`busy`（open owner 存在）/ `blocked` / `hold` / `pending_hold`（pending 仍保留）/ `already_handled`。  
> **open vs pending（旧 order management 语义，已对齐）**：`open` 持仓 = owner，任何新 ENTER（含反向）都不开新单、不平旧仓，旧仓只由 SL/TP/OCO 管理；`pending` 未成交 = 新 ENTER 会 cancel 旧 pending → 新 execution_ref 下单；HOLD 不替换 pending；旧 pending 记录 `cancelled` 不进 actual audit。
> `busy`/`blocked`/`stale` 只在 decision ref 变化时记一条，避免每 tick 刷屏；execution 的 `run_id+execution_ref` 足以还原 owner/仓位。

## 4. 现在能诊断什么（对应问题 → 先看哪条）

| 现象 | 查询/期望 |
|---|---|
| 为什么没有新 decision | `strategy_decision` start/done/skipped/decision；`observation` skipped/item/error；`history` error |
| 为什么 decision 是 HOLD | `strategy_decision/decision` 的 `action`、`reason_codes`、`release/priority` |
| 为什么没下单 | `execution/decision_skipped`（busy/blocked/hold/already_handled）或 `order_skipped`（bad_intent/below_min_qty/size_zero/broker_rejected）；看 `risk_base_source/qty/risk_usdt/min_order_qty` |
| 为什么 risk 0.1% 没单 | `order_skipped` reason=`below_min_qty`，qty=0；cap-based risk base cap |
| 为什么没成交 | 有 `order_submitted` 无 `fill`；看 order_id/broker；`reconcile` 显示 pending/missing |
| 为什么没 exit / open | 有 `fill` 无 `exit`；market 未到 SL/TP；reconcile/账号仓位；paper replay 是否 fresh |
| actual 与 research 不同 | `execution` 的 owner/busy skip；`execution_outcome_audit` execution_ref；`portfolio_outcome_audit` counterfactual |
| dashboard 操作没反应 | `dashboard/request`（status/elapsed/error）+ `dashboard/preflight|paper_replay|action_error`；`client_error`（页面 JS error） |
| 某次 paper replay 不一致 | `paper/start` 参数 fresh/cap/risk/equity → `execution` → `paper/done`；看 fresh reset 是否执行（non-paper ledger 会拒绝） |
| 重启后是否重复下单 | `execution/reconcile` status（flat/pending/open/orphan_position/missing_position）+ owner/ledger；`decision_skipped/already_handled` |

## 5. Live & Pure-LLM 实盘日志契约（已全面上线）

Real Live / Paper Live 循环按 `1h` macro-bar 节奏运行 Pure-LLM 决策链（history → observation → Light Gate → TimesFM → LLM → Hard Guard），并由 15 秒心跳驱动 `ExecutionRunner` + `OneShotExitManager` 执行：

- `live/session_start`：run_id、mode=live、symbol、cap(=null)、equity_start、risk_pct(decision/override)、account source、enabled_by(user)、server commit。
- 每个 cycle：
  - `live/decision_cycle_start`（cycle_id、bar_ts、run_id）
  - 复用 `history`/`observation`/`strategy_decision`/`portfolio_decision` 日志（带 run_id/cycle_id）
  - `live/decision_cycle_done`（selected/action、decision_ref、reason_codes、elapsed_ms、error）
  - `execution` 的 reconcile/order_submitted/fill/protect/exit（带 execution_ref）
  - `live/cycle_done`（账号 equity、position、owner、next action）
- 账号/风控：
  - `risk/account_equity`（equity、available、source=binance、at；用于 risk base 计算；若 equity 获取失败 → error + 不开新仓）
  - **没有 daily_loss_halt**（已撤回默认；旧 order management 无此概念）。若未来用户要求，再单独设计 risk guard + 日志。
- 任何 broker/API 异常：`live/error`、`execution/error`、`dashboard/action_error`，带 request_id/run_id/execution_ref；**不记录 API key/secret**。

**Daily loss halt（已撤回默认；不是旧 order management 语义）**：
- 旧 `MarginOrderExecutor` 没有“每日亏损 halt”；它有的是 **open/pending 状态机**（open 不新开/不反转；pending 被最新 ENTER 替换；旧仓只由 SL/TP/OCO 管）。
- 我此前把 “daily loss halt” 作为额外 risk guard 提出，与旧语义无关；**不再作为默认/当前 live 计划**。若未来需要，只能作为可选开关单独设计，不能替代 open/pending 规则。
- 日志契约暂不启用 `risk/daily_loss_halt`；若未来加入再补。

## 6. 当前 review 结论（日志缺口与已补）

- 旧日志覆盖：history、observation 基础、observation_read、old feature/read/decision/audit、old live runner、server/job；**缺少**：Step4 `strategy_decision` 逐 decision 结果、portfolio decision 细节、outcome audit 逐 result、新的 execution/paper/actual audit、dashboard 请求/动作、client errors、flow 关联。
- 本轮新增：`run_log` flow/run/request 过滤 + `log_scope`/`new_id`；`COMPONENTS` 扩展；`ExecutionRunner` 全生命周期事件（reconcile/submitted/fill/protect/exit/skip/error）；`paper` start/done；actual audit per actual；strategy/portfolio decision per decision & skip；outcome audit per outcome/open/pending/bad；observation item/skip；dashboard request middleware + preflight/paper/audit actions + client error beacon；logs v2 Flow 列；`scripts/log_query.py`。
- 仍未实现：live A adapter/loop + risk 事件（真实 live 未接）；`history --no-fetch` 无 fetch 日志（仅本地统计）；下一步 live 接入时按 §5 补。
- 测试：`tests/unit/test_logging_flow.py`（3）：context/query、execution logs、dashboard request/action/client_error；全量 tests 见 README。


## Logs 页 UI（2026-12-19）

- Filters 改为 4 列 grid（Window / Level / Symbol / Search 等高 32px）对齐；search 不再因 flex 宽度/高度与其他控件错位。
- **翻页**：客户端分页，每页 50/100/250（默认 100）；First/Prev/Next/Last；显示 `showing a–b / total · page x / y`；筛选变化自动回第 1 页；自动刷新保持当前页。
- 当前 `/api/logs?limit=5000` 仍是最近 5000 条（24h 筛选在客户端）；若日志量 >5000/窗口，后续需 server-side pagination（待做）。
- 旧缓存模板兼容：新 JS 会补 `lg-filters` class 和 `lg-pager`（刷新页面即可；不需要为 UI 重启 server）。


## Decisions 页 UI（2026-12-19）

- Pager 与 Logs 一致：First/Prev/Next/Last、range/page、Per page 50/100/250、latest first；默认 100/page（之前 25、仅 Prev/Next）。
- `Debug / keys` 保持 `<details>` **默认折叠**；仅用于排障/日志关联（symbol/key/ts/source_stage/action/release/selected intent/audit 摘要/source_payload）；不含 API secret。Logs 搜索其 key/decision_ref 或 `scripts/log_query.py` 可对应；日常 review 不需要展开。
