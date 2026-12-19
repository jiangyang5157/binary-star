# Multi-symbol Live / per-symbol sections（2026-12-19）

## 现状

- Live page 改成 **per-symbol section**：每个 symbol 一个独立 `LiveLoop`（独立 thread / broker / runner / ledger / owner / position / pending），各自 **Start Live / Stop Live**；不再有全局 symbol selector + 单一 Start/Stop。
- 一个 dashboard/server 进程；**不要开 2 个 server 进程**（`start_live` 用 `data/live.lock` 的 `flock` 拒绝第二进程）。多个浏览器 tab 可以。
- 旧页面/旧 Stop 的 bug：Stop 按钮原来只作用于当前 selector 的 symbol；用户选 XAUT 点 Stop 时 BTC loop 仍在跑。现在每个 section 的 Stop 只停自己，UI 不会出现“点了 Stop 但另一个 loop 还在跑”的误解。

## 后端 hardening（本轮）

- `LiveLoop` 仍是 **1 loop = 1 thread**：
  - `status()` 只读 `_snapshot`（不访问 Binance）；loop thread 每次 tick 末尾 `_capture_snapshot()`；
  - HTTP status 不再调用 `broker.get_position()` → 不会和 loop thread 并发用 client；
  - thread 内写 ledger/runner；HTTP 的 start/stop/status 不触碰 runner/ledger 可变状态；
  - `stop()` 设置 `stop_event` 并 join；线程未退出时保留 `stopping` 状态（不会假装停了）；`start_live` 拒绝 running/stopping 的同 symbol；
  - `_capture_snapshot` 维护 position/pending/owner/risk/lifecycle；`status` 返回 `running/stopping`。
- **Process lock**：`start_live` 首次 acquire `data/live.lock`（fcntl flock）；第二个进程 Start 报错。单 worker、`--no-reload` 仍必须。
- **run_id 传播**：live `run_id` 通过 `log_scope` 进入 history/observation/strategy_decision 的日志；`history.ensure_history` 支持 run_id；stage logs 不再只是各自的 stage run_id。
- **Lifecycle rail 数据**：`ExecutionLedger` 新增 `protected` 事件（OCO ok/fail）；`LiveLoop` 快照输出 `lifecycle`（selected → pending → entered → protected → closed），节点 state = done/active/pending/fail/hold。
- **Account aggregate**：`GET /api/live` 新增 `account`：equity_usdt / open_risk_usdt / pending_risk_usdt / notional_usdt / open_positions / running / running_symbols / stopping_symbols；per-symbol risk 求和，**不是**全局 cap。
- **Risk**：每个 section 独立 Risk % / Cap；Risk `>0, <=100, 一位小数`；Cap 留空=no cap (risk base=realtime equity)，cap 100=risk base/notional cap 100；没有全局 daily halt/全局 cap。

## UI

- 每 section：symbol/状态 badge、run_id、cycles/last cycle、owner/pending/position、latest decision（ENTER/HOLD + reason codes）、**lifecycle rail**（线段 + 点）、**position price lane**（pending limit 显示 PENDING LIMIT/limit/expires；open 时 SL/entry/TP/current + unrealized R）、Risk/Cap/Equity、Start/Stop、auto Size preview。
- lifecycle rail 节点：`Selected → Pending → Entered → Protected → Closed`；实心/空心/active/红/黄表示状态；HOLD 不启动 rail；失败节点写原因；`ref` 对应 execution_ref。
- Realtime equity 只读；**无 fetch 图标**；**Start + 每个 30m cycle** 才 fetch（普通 15s tick 不取；cap 有值仍 fetch 仅显示；risk base=cap）。UI 标 `as of HH:MM:SS · Start / each cycle`；Cap 下有可见 helper。
- **旧 Sniper/LLM/旧 dashboard 已清理**（2026-12-19 cleanup B/C）；新 live 路径不依赖。

## 验证 / 限制

- 206 tests passed；config 0/0；页面/API smoke 通过。
- 真实 multi-symbol canary 尚未跑；**无 env**：重启 server → `/live` → **Arm live trading** → 每 symbol 独立 Start；先小仓；没有全局 total risk budget。
- 线程/文件边界：同一 symbol 只允许一个 loop；不同 symbol 的 ledger/artifacts 目录独立；共享 `data/logs/app.jsonl`（run_log 进程内锁）+ `data/live.lock`；单进程限制仍需遵守。
- status 快照在 loop tick 后更新；`/live` 页面不自动轮询（刷新/操作后 load）；若要自动刷新可后续加。
