# Order management 复用地图（Step4 execution 接入前 review，2026-12-19）

> 结论：**之前 order management 的功夫可以大量复用，不应从零重写**。可复用的是 **order plumbing / 执行原语 / 状态机 / 交易所适配 / 测试 harness**；不能直接复用的是 **旧决策入口、旧默认 exit 语义（trailing/partial/BE）、旧 state/actual audit 语义**。
> 目标：给 Step4 加一层 **适配**，而不是另起一套订单系统。

## 1. 直接复用（保留）

| 资产 | 文件 | 复用点 |
|---|---|---|
| Binance margin client | `src/infrastructure/binance/margin_client.py` | `place_market_order`、`place_otoco_order`、`place_oco_order`、`get_symbol_position`、`cancel_all_symbol_orders`、`execute_market_close`、`get_avg_entry_price`、FIFO trade 计算（真实 fill/avg entry 的基础） |
| Executor / sizing | `src/execution/executor.py` | `ExecutorConfig`、`entry_side`、`buffered_sl`、`target_qty`、`Executor.enter`；市场/限价/OCO 路径；复用数量精度/风控/滑点缓冲 |
| ExecutionLoop 状态机 | `src/execution/loop.py` | `IDLE → PENDING → OPEN`、one symbol one position、pending/open 期间不再决策、pending timeout、`on_trade`、events、`Guardian` 挂保护 |
| Guardian / ExitPolicy | `src/execution/guardian_adapter.py`、`src/execution/exit_policy.py` | OCO protect / cancel→place / partial? / close；**Step4 v1 只用 fixed SL/TP 模式**（见下） |
| ExecutionGate | `src/execution/gate.py` | decision interval gate |
| LiveRunner lifecycle | `src/execution/live_runner.py` | 线程 start/stop、状态/persist、trades 日志、`get_runners` 注册表、dashboard 状态读取；**改 decide 来源与新 state** |
| 纸面回放 harness | `tests/unit/test_live_replay.py::PaperExchange` | 假 exchange 行为（market/limit/OCO/position/close）可作为 paper broker 雏形 |
| 既有执行测试 | `tests/unit/test_execution_loop.py`、`test_guardian_adapter.py`、`test_execution_adapter.py`、`test_live_replay.py`、`test_gate.py` | 回归网络；Step4 新链路继续用同样边界测试 |

## 2. 必须适配（不能原样用）

| 问题 | 现状 | Step4 适配 |
|---|---|---|
| 决策入口 | `LiveRunner._decide` 调 `src.stages.run.decide_action`（旧 feature/read/decision、旧 vp_*） | 新 `Step4LiveRunner`（或注入 `decide_fn`）读 `portfolio_decision.selected`（single 兼容 `strategy_decision.enter`）；HOLD 不 produce order |
| `OrderPlan` vs Step4 `order_intent` | 旧 `OrderPlan(direction, kind, entry, tp, sl)`；Step4 `order_intent({order_type, entry, stop_loss, take_profit, risk_pct})` | 加 `Step4OrderAdapter`：side→LONG/SHORT、order_type→kind、stop_loss/take_profit 映射；只在 adapter 中出现旧类型 |
| 仓位数量 | `Executor` 要 `cap_usdt/risk_usdt`；Step4 给 `risk_pct` | 从账户可用余额 + `risk_pct` 推 `risk_usdt`，cap 用配置风险上限；复用 `target_qty`；明确不超 cap |
| 退出语义 | `config/execution.yaml` 默认 **BE 1R + trailing 1R + partial 0.5@2R** | **Step4 v1 固定 SL/TP**：构造 `ExitPolicyConfig(breakeven_r=0, trail_start_r=0, trail_distance_r=0, partial_tp=[])`（`step` 里 0/空即关闭），**不要直接 `load_exit_policy()` 的默认值**；或加 `fixed_sl_tp()` helper |
| 实际成交价 | `ExecutionLoop._maybe_fill` 只取 `net_qty`，`pos.entry` 用 `order.entry` 参考价；`_trade_record.entry` 不是交易所实际 avg | 成交后读 `get_symbol_position` + `get_avg_entry_price(symbol, net_qty)` / fills；**实际 audit 必须用实际 fill 价与 fee**，不能用 `order.entry` |
| 成交/费用记录 | `live/trades.jsonl` 字段仅决策/参考价/粗略 qty/pnl；无 execution_ref/owner/fees | 新增 execution ledger（order/fill/exit/fee/execution_ref/owner），或扩展 record；actual outcome audit 从实际 fills 生成 |
| 状态恢复 | `LiveRunner` persist 是**只写**给 dashboard 看；`start()` 不 hydrate `loop.position`；重启/新进程有交易所仓位时可能重新决策 | 启动时 reconcile：交易所 net position + active OCO + persisted execution/owner → hydrate `loop.position`；无 owner 的裸仓走保护/告警，不重复开仓 |
| 决策/owner 元数据 | `LoopPosition.meta` 只有 strategy_id/version/decision_key/ts | 加 `execution_ref`、`owner`、`priority`、`source_stage`、`mode`（paper/live） |
| paper 语义 | `dry_run` 是 NullClient 模拟，market qty=1.0、tick 价成交；不是可审计的 paper | **Promote `PaperExchange` → 独立 PaperBroker**：按 micro bar next-open 成交、OHLC/SL-first/gap、fee/slip、OCO；dry_run 仅保留 legacy；paper 用新 broker |
| 时间/超时 | `ExitPolicy` 无持仓 timeout；pending_timeout 只是限价 fill window | evaluation timeout（portfolio_outcome_audit）≠ execution exit。v1 actual 固定 SL/TP；如未来执行层加 hold timeout，作为 execution policy 实现并让 actual audit 记录真实 exit |
| 旧 live API | `/api/loop/start|stop|status` 走旧 `LiveRunner` / 旧策略 | 新 `/live` 用新 runner；旧 loop API 等旧 dashboard 退役时一起下线 |

## 3. 需要补齐（不是已有）

1. **Step4 → order adapter + fixed-exit policy**（小，复用现有 Executor/Guardian）。
2. **Actual fill/exit/fee ledger + execution_ref/owner**（Gap；现有 trades.jsonl 不够）。
3. **Restart/reconciliation**（Gap；现有 `LiveRunner` 不 hydrate，危险）。
4. **PaperBroker OHLC replay**（Gap；旧 `PaperExchange` 是价格路径测试，不是 bar replay）。
5. **Actual outcome audit**（新，`basis=executed_order`；复用 `portfolio_outcome_audit` 的 R/fee 计算思路，但 source 是 execution fills）。
6. **Dashboard actual views**（新 `/live`、basis selector、actual KPI）。
7. **Step4 multi-strategy selected**（不属 order management；execution 只消费 selected；busy/owner 在 execution）。

## 4. 建议的实现方式（最小改动）

- **不要另起 `src/order_management/` 重写**；在 `src/execution/` 内按 domain name 加（命名详见 [`order-management-architecture.md`](order-management-architecture.md)，**不用 `step4_*` 文件**）：
  - `intents.py`（canonical `OrderIntent`） + `decision_sources.py`（`PortfolioDecisionSource` / `StrategyDecisionSource`）——取代 `step4_adapter.py`
  - `execution_runner.py`（generic runner；复用现有 LiveRunner 线程/持久化/状态模式，注入 decision source + broker + exit policy）
  - `paper_broker.py`（从 `test_live_replay.PaperExchange` 提炼，OHLC/gap/fee）
  - `brokers.py` / `binance_broker.py`（包装 `BinanceMarginClient`；paper/live 同一接口）
  - `exit_policies.py`（`FixedSlTpPolicy` v1 + optional legacy adapter；不启用旧默认 trailing/partial）
  - `ledger.py`（append-only execution/fill/exit records；`execution_ref` 主键）
  - `reconciler.py`（restart/periodic reconcile）
- 旧 `LiveRunner` / `live.js` / `/api/loop` 先不删；新 `Step4LiveRunner` 通过新 API 驱动新 `/live`；等新链路通过 paper/actual audit 后再切换/退役旧 runner。
- 回归：先跑旧执行测试（确保复用不破坏），再加 Step4 adapter/paper/step4 runner/actual audit 测试；`ExecutionLoop` 的 no-redecide、pending timeout、OCO 测试继续复用。

## 4.1 命名更新（2026-12-19）

- 不用 `step4_adapter.py` / `step4_runner.py`；改为 domain name：`intents.py`、`decision_sources.py`、`execution_runner.py`、`paper_broker.py`、`binance_broker.py`、`exit_policies.py`、`ledger.py`、`reconciler.py`。
- `Step4` 只留在 workflow artifacts/stages（`portfolio_decision` / `strategy_decision` / `portfolio_outcome_audit`）；actual audit 叫 `execution_outcome_audit`，不是 `step4_*`。
- 完整 ports & adapters 设计见 [`order-management-architecture.md`](order-management-architecture.md)。

## 5. 一句话

**复用 `BinanceMarginClient` + `Executor` + `ExecutionLoop` + `GuardianExitAdapter` + `LiveRunner` 生命周期 + `PaperExchange`；只替换“Step4 决策入口 + fixed SL/TP 配置 + execution_ref/owner + actual fill/ledger + restart reconcile”。**
