# Live A 设计 / 实现（P0）— Binance Spot Margin Cross · user-operated

> **Historical P0 design (written 2026-12-19).** Some details below were
> superseded: canonical timing is now the 15m profile, **Arm/Disarm was removed**
> (no routes/controls; live Start is per-symbol after credential availability
> and confirmation), and Paper Live exists as a separate mode. Current behaviour:
> [current-workflows.md](current-workflows.md),
> [../IMPLEMENTATION_PROGRESS.md](../IMPLEMENTATION_PROGRESS.md),
> [live-operations.md](live-operations.md). This file is kept as the original
> P0 design record.

## 状态（2026-12-19）

- **P0 代码已落盘**：`BinanceMarginBroker` + `LiveLoop` (A) + `/live` real UX + `/api/live/{start,stop}` + live logs + actual audit 触发。
- **真实账户 canary 尚未跑**（本环境未用真实 key 发单；unit/fake 测试通过）。**无 `ENABLE_REAL_LIVE` 环境变量**：server 启动默认 `UNARMED`；必须先在 `/live` 点 **Arm live trading**，再 per-symbol Start。
- **live 默认 30m**（profile `15m_1h`，`decision_micro_bars=2`）；15m grid 仍 disabled（pilot one-position gate 不支持）。
- **Cap optional**：`/live` 有 Cap USDT (optional)：**留空 = no cap / risk base = realtime Binance cross-margin equity；填 100 = risk base 100 + notional cap 100**；`risk_usdt = risk_base × risk_pct`；默认 0.5%，可 override 0.1%，后续可 1%。
- **无 daily-loss halt**。open/pending 旧语义；`Stop` 只停新决策/新单，不自动平仓；已有 SL/TP/OCO 留在交易所。
- **Multi-symbol**：`LiveLoop` per symbol + per-symbol sections（`multi-symbol-live.md`）；status 快照不访问 Binance；`data/live.lock` 单实例；live run_id 传播；account 汇总显示 per-symbol risk 之和；**无全局 total risk budget**。
- **P1**: forward validation 定义见下；legacy retirement（含旧 Sniper/Guardian/LiveRunner/LLM 链/old dashboard）/ 多 release 真实 priority 尚未完成（等 live canary 后再动，避免提前删旧路径）。

## 1. 组件

| 文件 | 作用 |
|---|---|
| `src/execution/binance_broker.py` | `BinanceMarginBroker`：包 `BinanceMarginClient`；place market/limit/OCO/cancel/close/position/avg-entry；poll 真实 fill/exit（limit 部分成交撤剩余）；`account_equity_usdt()` |
| `src/execution/live_loop.py` | `LiveLoop`：Start + 每个 30m decision cycle 刷新 equity；每 tick poll fills/exits；到 decision grid 收盘跑 history→observation→strategy_decision→`ExecutionRunner`；`MinTsDecisionSource` 过滤 start 前旧 artifact；actual audit |
| `src/execution/execution_runner.py` | 原有 open/pending/ledger/risk/sizing 核心（live 复用）；新增 fill order-id mismatch guard + OCO 失败 emergency close |
| `src/dashboard/api/dashboard.py` | `GET /api/live`（available/armed/sessions/account）；`POST /api/live/{arm,disarm,start,stop}`；preflight 只读 sizing（不再读 Binance；UI 传 Start/cycle 的 equity snapshot） |
| `src/dashboard/templates/live.html` + `dashboard.js` | `/live` 只保留 Live 控件；Start/Stop 需确认；preflight 可选；live sessions/owner/position/pending/actual |

## 2. 真实账户下的执行流

```text
server (no env needed; default UNARMED)
  user presses Arm live trading (in-memory; unlocks Start; no loop/order)
  user presses Start Live per symbol (risk override optional; cap optional: blank=equity / 100=cap)
    LiveLoop.start(): min_decision_ts=now
    every tick (default 15s):
      account equity ← Binance cross account (totalNetAssetOfBtc × BTC price; fallback assets)
      runner.on_bar(): poll fills/exits; manage existing owner
      if latest closed decision ts >= min_decision_ts and not yet cycled:
        ensure_history(最近 3d 增量) → observation(ts) → strategy_decision(ts) [Step4 0 LLM]
        runner.on_bar(): selected → ExecutionRunner
      if closed count changed → execution_outcome_audit (actual)
```

- `decision_ts` = 决策 bar 的 open_time；`window_at` 用该 bar 收盘（ts+micro）的窗口；live 只在 `ts+micro <= now` 后运行该 ts。
- `MinTsDecisionSource`：session start 之前的旧 decisions（research artifacts）一律不执行。
- 实时 equity 获取失败/0 → 不开新仓（risk base 0 → size_zero 或 risk/equity_error log）；已有仓位继续管理。
- `ExecutionRunner`：open owner → 任何新 ENTER 不新开/不反转；**market pending** → 新 ENTER cancel 旧 pending → 新 execution_ref；**limit pending** → newer ENTER `pending_limit_hold`（不自动替换/取消），HOLD 保留；同一 decision 忽略；cancel 失败保留旧 pending 不重复下单；limit timeout 取消。
- 真实 fill：position 出现 → `get_avg_entry_price` 为 actual entry；`protect` → `place_oco_order`；OCO 失败 → 立即 `execute_market_close` 并 error log（不裸仓）。
- 真实 exit：position 消失 → `get_my_trades` 汇总平仓 trades 的加权价格/手续费；reason 由 exit 价 vs SL/TP 推断（`tp`/`sl`/`manual`）；`bars_held` 按 15m 计算。
- `Stop`：停止 loop（不自动 close）；已有仓位仍由交易所 SL/TP/OCO 保护；要手动平仓/处理。
- Logs：`live/session_start|decision_cycle_done|decision_cycle_error|stop|error`、`risk/account_equity|equity_error`、`execution/*`、`history/*`、`observation/*`、`strategy_decision/*`、`execution_outcome_audit/*`。

## 3. 启动

```bash
# .env: BINANCE_API_KEY / BINANCE_API_SECRET (Spot Margin Cross permissions; not futures)
python3 -m src.dashboard.server --host 127.0.0.1 --port 8123 --no-reload
# open /live → Arm live trading → confirm → per-symbol Start Live → confirm
```

- **不再有 `ENABLE_REAL_LIVE`**。server 启动默认 `UNARMED`；`Arm live trading` 仅在内存（本次 server 进程）生效，重启自动 `UNARMED`；`Disarm` 停所有 loop（不自动平仓）。
- 无 Binance credentials → `available=false` / `LIVE NOT CONFIGURED`；Arm/Start 拒绝。
- `POST /api/live/{arm,disarm}` 需 `confirm=ARM` / `confirm=DISARM`；Start 服务端校验 `armed`。
- `cap_usdt`（可选）：`/api/live/start?symbol=...&cap_usdt=100&risk_pct=0.5`；UI `Cap USDT (optional)`；留空 = no cap / realtime equity。
- fake client 仅单测（`tests/unit/test_live_broker.py`），不是 gate；真实 canary 直接走真实账户小仓。
- **Realtime equity** 字段只读，**无 fetch 图标**；点 **Start Live** 时由 live tick 首次读取 Binance cross equity 并填入（`LiveLoop.start` 同步初始 tick，返回时已有 equity）。cap 设置时仍会读取 equity 仅用于显示，risk base = cap；cap 留空时 risk base = equity。运行中每个 30m cycle 刷新（不再每 15s tick 刷新）。
- **Sizing preview** 现在是自动显示的只读预览（原 Preflight 按钮已移除）；cap 设置时无需 equity 即可显示；cap 留空且尚未 Start/无 equity 时提示 Start 后显示；不发起新的 equity 请求、不改仓、不下单、不是 gate。

## 4. 已知限制 / 尚未验证（必须知道）

- **尚未真实账户测试**：`run_decision_cycle` 的 `ensure_history` 真实网络路径、真实 `margin_my_trades`/OCO 状态、实际 fill 延迟与滑点需 canary 验证；fake tests 只覆盖 adapter/loop 逻辑。
- **fee**：`commission` 假设为 quote 资产（USDT）；若 Binance 以 BNB 抵扣，需要再换算；`get_my_trades` 返回的 commission 最终以实际账户为准。
- **margin borrow interest**：Spot Margin Cross 借币利息未进入 Step4 research/outcome R；live actual audit 也尚未包含 interest（后续 P1 补/监控）。实际 PnL 可能低于 counterfactual。
- **exit reason**：由成交均价 vs SL/TP 推断；OCO stop-limit 滑点/手动平仓可能归为 `manual` 或 `sl`（需用真实 fill 校正）。
- **pending cancel race**：`_cancel_pending` 撤单后若发现 position，按实际 fill 记账并 protect（不写 cancelled）；`fill_order_mismatch` 仍会 error log；启动时 unfilled pending 会 cancel + `restart_pending_cleanup`。真实 limit/Binance 行为仍需 canary 观察。
- **无 daily-loss halt**；无自动平仓；`Stop` 不保护已有仓位的 SL/TP 之外；必须确认 OCO 已挂成功（logs `execution/protect ok=true`）。
- **15m** 仍 disabled；full 15m revalidation 未做。
- **multi-release real priority**：当前 live 走 portfolio/strategy selected；多 release 真实优先级/对照尚待 P1。
- **legacy**：旧 dashboard/routes/JS、旧 runner/exit policy、旧 vp_* 仍在（低优先级保留）；P1 等 canary 后清理。

## 5. P1 — forward validation 是什么

**不是启动前必须完成的任务；是启动之后、用真实成交累积的样本验证。**

- 含义：live 运行后，每笔真实 fill → exit 形成 `execution_outcome_audit`（basis=executed_order, actual）；累积 **≥30–50 笔 actual closed** 后，比较：
  - actual vs research/counterfactual：fill 延迟/滑点、fee、interest、TP/SL/OCO 实际触发、exit 原因分布；
  - actual n / netR / PF / worst / maxDD / 胜率 vs 预期；
  - busy 跳过/owner 冲突、pending 替换、OCO 失败、reconcile 异常；
  - 数据/日志是否可逐笔 `run_id/execution_ref/flow_id` 追溯。
- 为什么 30–50：统计上小样本（<~20）波动大；30–50 才能初步判断执行偏差/策略衰减；不是“必须 50 才允许 live”——**开始 live 用小风险（0.5%）即可，forward validation 是逐步累积，之后才考虑风险加到 1% / 其他 release**。
- 怎么算：`/api/performance?basis=actual` / `/audits?basis=actual`；日志按 actual ref 查；达标后再评估。
- 当前：0 笔 real actual closed；尚未开始 forward validation。

## 6. P1 剩余（待 live canary 后）

- [ ] legacy dashboard/routes/JS、旧 `live_runner/exit_policy/guardian_adapter/adapter`、旧 `vp_*` 退役（先确认新 live 稳定，避免破坏回滚）。
- [ ] multi-release 真实 priority / suppressed 的 live 观测/对照（当前 portfolio selected）。
- [ ] actual audit 计入 margin interest / BNB fee 换算（如可得）；真实 fill/exit 原因精确化。
- [ ] forward validation ≥30–50 actual closed 的对比报告；之后评估 risk 0.5%→1%。
- [ ] pending cancel race/orphan fill 的 reconcile 增强；可用真实 canary 日志驱动。


### 2026-12-19 追加（equity fetch / cap validation）

- 移除 Realtime equity 的 `↻` fetch 图标与页面自动 fetch；**Start 时首次 fetch 填入**；cap 设置仍 fetch 仅显示，risk/qty 用 cap。
- **Start 时**：no cap 且 equity 无效/0 → **拒绝 Start**（fail fast；避免以 risk base 0 启动）；cap 已设 → 允许 Start（risk base=cap），equity 仅显示，可能为 `—`。
- **Start 后**：equity 暂时失败**不自动 Stop**；cap 空 → 新开仓被 block（risk/equity_error + size_zero），已有 OCO/仓不变；cap 设 → 不依赖 equity，继续；在下一个 cycle 重试。`last_equity` 失败会归 0（显示 `—`），不沿用旧值；snapshot 增加 `equity_ts` / `equity_error`。
- **2026-12-20 刷新节流**：equity 仅在 **Start（无论 cap）** 和 **每个 30m cycle** 获取；普通 15s tick 不再取 equity（position poll 仍按 tick）。cycle 的 equity 在 `runner.on_bar` 之前取，因此 cap 空时 ENTER sizing 前是新鲜的；preflight/UI preview 不再自行向 Binance 取 equity，使用 snapshot 的 `balance_usdt`。`risk/account_equity` 日志带 `refresh=start|cycle`；UI equity 字段显示 `as of HH:MM:SS · Start / each cycle`。
- **Cap validation**：optional；blank = no cap；有值必须 finite 且 >0（0/负数/NaN 拒绝；`min=0.01 step=0.01` UI；server `validate_cap_usdt` 在 start/preflight 校验；Start 按钮随 cap/risk 校验禁用）。
- **Live fields**：risk/cap/equity 三列等宽（`repeat(3,minmax(0,1fr))`），不再让 equity 独占剩余宽；响应式 2/1 列。


### 2026-12-20 追加（position price lane）

- `/live` 的 **position price lane**（只读）覆盖状态：**PENDING**（本地 pending，planned entry/SL/TP；dashed amber track，无 PnL 段）、**OPEN**（实际 entry/SL/TP + mark；entry 空心环、mark 实心点、盈利/亏损色段、unrealized R gross）、**CLOSED**（`last_closed` 紧凑 summary：side/qty/exit reason/entry→exit/realized R；不再画 live lane）。
- **Contract additive only**（无新 artifact/ledger/audit/API 路径）：`/api/live` session 增加 `pending_order`, `last_closed`, `mark_price`, `mark_ts`；`position` 增加 `stop_loss`, `take_profit`, `mark_price`, `mark_ts`。
- `BinanceMarginBroker.mark_price()` 只在 **position open 或 pending** 时每 tick 取一次 ticker；flat tick 不增加 ticker 调用。`stop_loss/take_profit` 来自 `Position`（broker `_tracked` / OCO / restart track_existing）；pending 来自 ledger `submitted`。
- 若 mark 不可用：lane 仍显示 SL/entry/TP levels，标 `mark unavailable — levels only`，不显示 unrealized R。
- **Visual semantics**: 价格轴 low→high；LONG: SL 在左、TP 在右；SHORT: TP 在左、SL 在右；SL label 红 / TP label 绿；entry 空心环（参考/挂单价），mark 实心点（当前价）；pending 用虚线 track + AWAITING FILL; open 显示 SL/TP ARMED / OCO PENDING / OCO FAILED；segment 从 entry→mark 表示浮盈浮亏；`unrl R` 是 gross（不含 fee/interest），actual R 仍来自 closed audit。
- **Interaction**: read-only；无 click action；lane 整体和 dots 带 `title`/`aria-label`，关键值 always-visible（SL/TP/entry/mark/R/status）；不靠颜色单独传意（有文字 label）。closed 用 summary，不用 live lane 画已平仓。


## Limit entry support（2026-12-20）

- **策略决定每次 type**：`OrderIntent.order_type ∈ {market, limit}`；release 的顶层 `order_types` + `default_order_type` 只声明能力/默认。当前 `ema_adx_band` / `ema_trend` / `macro_pullback` release 均 `[market]`、default market；B0 行为不变。`vp_regime` 仅历史参考，不绑定。
- **market**：`entry_ref` 是 signal reference/sizing/SL/TP 参考；`place_market_order` 实际按市场成交，实际 fill 可不同于 `entry_ref`；actual R 用 actual fill。不会用 ticker 覆盖 `entry_ref`。
- **limit**：`limit_price`（缺省 fallback `entry_ref`）+ `pending_timeout_min`；GTC；在 timeout 内触价才 fill（long low<=limit / short high>=limit；成交价=limit，保守）；未触价 timeout 取消；**不自动 fallback market**。
- **pending 状态机**：
  - market pending：保持旧的 newer ENTER 替换逻辑；
  - limit pending：**不自动替换**（newer ENTER → `pending_limit_hold`），HOLD 保留；到 `pending_timeout_min` → 撤单 + `ledger.record_cancelled(reason=pending_timeout)`；`cancel_all_symbol_orders` 失败保留 pending 重试。
  - 部分成交：Binance adapter 接受实际成交 qty，立即撤剩余未成交 qty（防止继续加仓）；OCO 用实际 qty；actual audit 以 actual fill 为准。
  - 启动：`ExecutionRunner.reconcile` 遇到 ledger submitted-unfilled + broker flat，会 cancel open orders + stop `restart_pending_cleanup`，不自动恢复旧 entry；若发现 position 则由 reconcile 标 orphan/open，需人工处理。
  - cancel/fill race：`_cancel_pending` 撤单后如发现 position，不写 cancelled；按实际 position 记录 fill 并 protect。
- **research/audit parity**：`simulate_selected` 支持 limit：pending_timeout 内触价成交、成交价=limit、未触价返回 pending/pending_timeout；market 口径不变；`eval_strategy_decision` 的 limit 口径保持一致。
- **snapshot/dashboard**：`pending_order` 增加 `order_type`, `limit_price`, `pending_timeout_min`, `expires_ts`；`/live` pending lane 显示 `PENDING LIMIT` / `LIMIT` / expires；market pending 仍显示 PENDING。
- **测试**：`tests/unit/test_limit_orders.py` 覆盖 contract/config、PaperBroker touch/expiry、runner fill/timeout/no-replace/restart、Binance partial fill cancel、outcome audit limit parity；`test_live_broker` 覆盖 pending limit snapshot/timeout。**真实 Binance margin limit + cancel + OCO 行为仍需 small canary**（未启动 live）。
