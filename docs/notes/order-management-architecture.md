# Order management architecture & naming（2026-12-19）

> 回答：**不建议把可复用的 order management 文件命名成 `step4_*`**。`Step4` 是 workflow/阶段名，不是执行域概念；order management 要面向未来（paper/live、第二策略、其他决策源、其他 venue、新 exit policy）保持稳定。
> `Step4` 只保留在 **workflow artifacts/stages**（`portfolio_decision`、`strategy_decision`、`portfolio_outcome_audit`）和文档/tag；执行层用**领域职责**命名。

## 1. 命名原则

- **按职责命名，不按阶段编号**：`decision_source`、`order_intent`、`broker`、`execution_runner`、`exit_policy`、`ledger`、`reconciler`。
- **workflow artifact 可保留业务名**：`portfolio_decision` / `portfolio_outcome_audit`（它们本来就是产品语义）；新增 actual 用 `execution_outcome_audit`，不用 `step4_*`。
- **避免新旧两套同名模块**：old `live_runner.py` / `exit_policy.py` 保留 legacy，但新链路用明确新模块；迁移完旧模块退役。
- **README/注释写清 legacy vs current**；import 路径尽量单一。

## 2. 建议文件布局（增量，不一次性重写）

```
src/execution/                      # order management 域
  intents.py                        # OrderIntent / Side / OrderType dataclasses（canonical）
  decision_sources.py               # DecisionSource protocol + PortfolioDecisionSource + StrategyDecisionSource
  brokers.py                        # Broker protocol + PaperBroker? (paper 可单独)
  paper_broker.py                   # PaperBroker（OHLC next-open/SL-first/gap/fee/slip）
  binance_broker.py                 # BinanceMarginBroker（包装现有 BinanceMarginClient）
  exit_policies.py                  # ExitPolicy protocol + FixedSlTpPolicy (+ legacy adapter)
  ledger.py                         # ExecutionLedger（execution_ref/fill/exit/fee/owner）
  reconciler.py                     # startup/periodic reconcile（broker position/OCO + ledger）
  execution_runner.py               # ExecutionRunner（thread/state/loop/ledger；mode=paper|live）
  loop.py                           # 复用/改造现有 ExecutionLoop（generic 状态机）
  executor.py                       # 复用 sizing/入场原语（可保留旧入口兼容）
  gate.py                           # 复用
  live_runner.py / exit_policy.py / guardian_adapter.py / adapter.py  # legacy（迁移后退役）
```

- **不新建 `step4_adapter.py` / `step4_runner.py`**。对应职责：
  - `step4_adapter` → `decision_sources.py`（`PortfolioDecisionSource` / `StrategyDecisionSource`）+ `intents.py`。
  - `step4_runner` → `execution_runner.py`（generic runner；paper/live 通过 `Broker` 注入）。
  - `step4` 只出现在读取 `portfolio_decision` / `strategy_decision` 的 source 实现内部，不污染通用层。
- **`portfolio_outcome_audit` 保持**；actual audit 新增 `src/stages/execution_outcome_audit.py` + `src/pipeline/execution_outcome_audit.py`（或 `src/pipeline/execution/outcome.py`），命名直接表达 domain。
- `PaperBroker` 从 `tests/unit/test_live_replay.py::PaperExchange` 提炼；`PaperExchange` 测试可改为薄 alias/保留 legacy。
- `BinanceMarginBroker` 尽量薄包装 `BinanceMarginClient`（复用 `place_market_order`/`place_oco_order`/`get_symbol_position`/`get_avg_entry_price`/`cancel_all_symbol_orders`/`execute_market_close`）；不在 broker 里做策略/风控。

## 3. 适配架构（ports & adapters）

```
Step4 workflow artifacts                legacy old decision (可选、仅迁移期)
  portfolio_decision /                    stages.run / old vp_*
  strategy_decision                             │
          │ DecisionSource (protocol)          │ LegacyDecisionSource
          └──────────────┬─────────────────────┘
                         ▼
               OrderIntent (canonical)      # side / order_type / entry_ref / SL / TP / risk_pct
                         │                  # decision_ref / release / priority / source
                         ▼
   ExecutionRunner / ExecutionLoop          # one symbol one order; owner; pending/open; no redecide; restart reconcile
        ├── Broker (protocol)               # PaperBroker | BinanceMarginBroker
        ├── ExitPolicy (protocol)           # FixedSlTpPolicy (v1) | LegacyExitPolicyAdapter (optional)
        ├── ExecutionLedger                 # append-only; execution_ref; fills/exit/fees/owner
        └── Reconciler                       # broker ↔ ledger ↔ state on start/periodic
                         │
                         ▼
            execution_outcome_audit (actual)
                         │
                 Dashboard actual views
```

### 关键接口（概念；实现时落 dataclass/Protocol）

```python
# intents.py
@dataclass(frozen=True)
class OrderIntent:
    symbol: str
    side: str                 # LONG | SHORT (canonical; adapter maps Step4 long/short)
    order_type: str           # market (v1)
    entry_ref: float
    stop_loss: float
    take_profit: float
    risk_pct: float
    decision_ref: str         # source artifact key
    release: str
    priority: int | None
    strategy: str
    source_stage: str         # portfolio_decision | strategy_decision

# decision_sources.py
class DecisionSource(Protocol):
    def next_order(self, symbol: str, *, now_ms: int) -> OrderIntent | None: ...
    def latest_ref(self, symbol: str) -> str | None: ...

class PortfolioDecisionSource: ...      # 读 portfolio_decision.selected，HOLD → None
class StrategyDecisionSource: ...       # 读 strategy_decision.enter，HOLD → None

# brokers.py / broker protocol
class Broker(Protocol):
    def get_position(self, symbol: str) -> Position | None: ...
    def get_avg_entry_price(self, symbol: str, qty: float) -> float: ...
    def place_market_order(self, symbol: str, side: str, qty: float) -> str | None: ...
    def place_oco_order(...) -> bool: ...
    def cancel_all_symbol_orders(self, symbol: str) -> bool: ...
    def execute_market_close(self, symbol: str) -> bool: ...

# exit_policies.py
class ExitPolicy(Protocol):
    def on_bar(self, state: ExitState, bar: Bar) -> ExitDecision: ...
    def protect(self, state: ExitState) -> bool: ...

# execution_runner.py
class ExecutionRunner:
    # symbol, decision_source, broker, exit_policy, ledger, mode=paper|live
    # thread lifecycle; one position; pending timeout; reconcile; events/logs
```

- `ExecutionLoop` 保留其状态机价值；改造为依赖 **OrderIntent / Broker / ExitPolicy**，不再依赖旧 `Action`/`OrderPlan`/`ExitPolicy` 默认配置。旧 `Executor.enter(action)` / `GuardianExitAdapter` 通过 adapter 保留一段时间。
- **一个 symbol 一个 runner/position**；owner = `execution_ref`；Step4 `selected` 只有被 runner 接单后才有 `execution_ref`；HOLD 不产 order。
- **exit policy 可插拔**：v1 默认 `FixedSlTpPolicy`（fixed SL/TP, SL-first, gap-through, OCO protect）；旧 `ExitPolicy` 的 BE/trail/partial 做成 legacy adapter，默认不启用；未来 timeout/partial/trailing 作为新 policy 实现，不影响 broker/runner。
- **broker 可插拔**：paper/live 同一 runner；future venue 新增 `Broker` 实现；旧 `BinanceMarginClient` 是 adapter 内部实现，不向上暴露。
- **Live A（用户已确认方向，待实现）**：live loop 每 decision interval 跑 Step4 决策链（history→observation→strategy_decision/portfolio_decision→selected）；新 Binance broker/adapter 负责真实 fills/exit/OCO/fee/reconcile；无 cap → realtime account equity risk base；user-run start/stop；旧 LiveRunner 仍 legacy。
- **decision source 可插拔**：未来新的决策 artifact/策略源只实现 `DecisionSource`，不动 runner/order management。
- **ledger/reconcile 独立**：actual audit 只读 ledger + broker fills；不靠重建/猜测；restart 不重复下单。

## 4. 迁移/兼容策略

1. 先加新接口 + `FixedSlTpPolicy` + `PaperBroker` + `PortfolioDecisionSource`；用现有 `Executor`/`Guardian`/`ExecutionLoop` 做底层实现（包装，不复制）。
2. 新 `ExecutionRunner` 接管 `/live`（先 paper）；旧 `LiveRunner`/旧 `ExitPolicy`/旧 `/api/loop` 继续 legacy，仅旧页/旧 tests 用。
3. 新 runner + actual audit + dashboard actual 通过后，删除旧 runner/旧 exit policy/旧 dashboard APIs/templates；`src/execution/loop.py` 成为唯一状态机。
4. 任何旧模块删除前，用旧执行测试确保复用没破坏；新增 contract/integration/restart/reconcile 测试。
5. `step4_*` 文件名不新增；现有 `step4_*` 文档/scripts 可保留研究脚本命名；执行域用 domain name。

## 5. 一句话

**`Step4` 是 workflow 名，不用于 order management 文件名。执行层做成 `DecisionSource → OrderIntent → ExecutionRunner + Broker/ExitPolicy/Ledger/Reconciler → execution_outcome_audit` 的 ports & adapters；现有 BinanceMarginClient/Executor/ExecutionLoop/Guardian/LiveRunner 作为实现复用，不重写、不把旧默认 exit 语义带进来。**

## 6. 实现进度（v1 core，2026-12-19）

已落盘（新核心，paper-first；**未新增 `step4_*` 执行文件**）：

| 文件 | 作用 |
|---|---|
| `src/execution/intents.py` | canonical `OrderIntent` + validation（LONG/SHORT、SL/TP 方向、market、risk_pct） |
| `src/execution/decision_sources.py` | `DecisionSource` protocol、`PortfolioDecisionSource`、`StrategyDecisionSource`、`decision_source_for()`（auto） |
| `src/execution/brokers.py` | `Position` / `BrokerEvent` / `Broker` protocol |
| `src/execution/exit_policies.py` | `ExitDecision` / `ExitPolicy` protocol / `FixedSlTpPolicy`（fixed SL/TP、SL-first、gap、slip buffer；无 BE/trail/partial） |
| `src/execution/paper_broker.py` | 确定性 paper broker：next micro open market fill、same-bar SL/TP、gap、fee、events |
| `src/execution/ledger.py` | `ExecutionLedger`（submitted/filled/closed，`execution_ref` = owner；JSONL） |
| `src/execution/reconciler.py` | `reconcile()`：flat / pending / open / orphan_position / missing_position |
| `src/execution/execution_runner.py` | generic one-symbol runner：one position/one order、busy 期间忽略新 decision 且不追旧单、sizing（复用 `target_qty`/`ExecutorConfig`）、submit→fill→protect→exit→ledger、startup reconcile |
| `src/pipeline/execution_outcome_audit.py` + `src/stages/execution_outcome_audit.py` | actual outcome audit：`basis=executed_order`、`counterfactual=false`、`execution_ref`、actual entry/exit/fee/R；artifact `execution_outcome_audit/v1` |
| `tests/unit/test_execution_core.py` | 6 tests：source mapping（single/portfolio）、paper next-open/TP/SL/gap、runner one-order/TP/actual audit、busy/不追旧单、reconcile 4 状态 |
| `src/store/{paths,artifacts,keys}.py` | `execution_outcome_audit` 新 artifact 目录/key；不碰 `portfolio_outcome_audit` |

**行为已保证**：
- `portfolio_outcome_audit`（selected counterfactual）不变；actual audit 独立 `execution_outcome_audit`；basis/key 分离。
- Paper fill = next micro open；actual audit 用 paper/broker 记录的 **actual fill/exit/fee**，不用 `entry_ref` 当实际成交；`risk_unit` = |actual entry − stop_loss| + sl_slip。
- runner 初始化自动 `reconcile()`；ledger open + broker flat → blocked（不重复进）；orphan position → blocked；open 正常管理；closed 后恢复。
- `FixedSlTpPolicy` 不启用旧默认 BE/trail/partial；旧 `exit_policy.py` 保持 legacy 不动。

**尚未做（Phase 2+）**：
- `BinanceMarginBroker`（thin wrapper 现有 `BinanceMarginClient`）+ live fill/exit events + `ExecutionRunner` 线程/轮询 live wrapper；
- actual audit 接入 dashboard（Actual vs Research selector、`/live` 真页面）；
- legacy dashboard/JS/API 退役；
- 真实多 release priority；forward validation。

**验证**：`444 tests passed`；`config_validate` 0/0；`python3 -m src.stages.execution_outcome_audit XAUTUSDT` smoke（当前无 ledger → closed=0）；旧 dashboard/JS tests 仍 pass。


## 6.1 Sizing 语义（2026-12-19 对齐旧 live）

- **risk base**：`cap_usdt` 设置时用 cap；未给 cap 用 `account equity`（paper 的 `balance_usdt` 是 equity 模拟）。
- `risk_usdt = risk_base × risk_pct`（run 可用 `risk_pct_override`，不改 Step4 artifact）。
- `cap` 同时是 **notional cap**；`target_qty` 复用旧 Executor 公式；`qty < min_order_qty` → **size 0 / skip**，不向上凑整。
- 旧 `loop_control.py` 实际是 `cap*risk_per_trade`，cap 缺省 100；旧 UI 文案写“未设置使用交易所权益”但后端没有 fetch equity → 旧实现与文案不一致。新 runner 按“cap 若设则 cap base，否则 equity base”实现。
- 例：cap 100 + risk 0.1% = $0.10 → BTC/XAUT 最小数量都不够 → 0；cap 100 + risk 1% = $1，或 no cap + equity $1,000 × 0.1% = $1 → 可执行。


## 6.2 Open vs Pending 语义（对齐旧 MarginOrderExecutor，2026-12-19）

旧 `src/agent/order_executor.py::sync_with_opinion`（已退役，git history `95cb92f56^`）实际行为：

- **FLAT**：若 active orders 存在 → `cancel_all_symbol_orders` → 用最新 opinion 下新 OTOCO entry；**pending entry 被最新 ENTER 替换**。
- **position exists**：direction 相反 → `pivot blocked`（不平旧仓）；same direction → optimize protection（不新开仓）；旧仓由 Guardian/OCO/SL/TP 管理。
- 旧 `ExecutionLoop`（`src/execution/loop.py`，后一代）反而在 pending/open 时**不调用 decide**（pending 只 timeout），没有 pending 替换；旧 MarginOrderExecutor 的 pending 替换行为在 loop 中缺失。

新 `ExecutionRunner` 已按旧语义修正：
- **open position**：owner 独占；任何新 ENTER（含反向）不新开、不平旧仓；旧仓只由 SL/TP/OCO/exit 管理。
- **pending entry（未成交）**：新 ENTER（ts 更新）→ 先 `broker.cancel_all_symbol_orders`（失败则保持旧 pending，不重复下单）→ ledger `cancelled` → 新 `execution_ref`/新订单；`order_cancelled`/`pending_replaced` 日志；HOLD 不替换 pending（保留）；同一 decision 忽略。
- 被替换的旧 pending 记 `cancelled`，不进 actual audit/closed trades；open_state 忽略 cancelled。
- **无 daily-loss halt**：旧 order management 没有此概念；我此前提出的 daily halt 默认撤回，未来仅可作为独立可选 risk guard。
