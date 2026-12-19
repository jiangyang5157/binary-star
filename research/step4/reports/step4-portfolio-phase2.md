# Step4 multi-strategy portfolio — phase 2：无状态多策略输出（2026-12-19；0 LLM）

> 状态：**Step4 多策略输出已无状态化**；stage 对 `strategies: [...]` 每 ts 评估全部策略 → 按 priority 的 candidates + selected + suppressed_by_priority；**不处理 busy/owner**（归 order management/live loop，未改）。单策略路径/输出保持兼容。

## 职责边界（重要）

- **Step4（本阶段）**：只做无状态决策输出。
  - 每 ts 评估全部绑定 release；
  - candidates 按 priority 升序（越小越优先）；
  - `selected` = 最高优先级合法 `enter`（唯一可执行 OrderIntent 视图）；
  - `suppressed_by_priority` = 其他 enter release（同一 ts 被优先级压掉的）；
  - **不读取、不写入** busy/owner/仓位；不判断是否有持仓。
- **Order management / live loop（下一阶段，未改）**：
  - 消费 `selected`；一 symbol 一订单/仓位；当前 busy/有仓位 → 忽略 selected；
  - 持仓 owner 才可退出；`suppressed_busy` 是执行层状态，不属 Step4 artifact。
- **Portfolio simulator（phase 1）**：保留作回测 one-position 路径；不是 stage 依赖。

## 新 artifact：`portfolio_decision`

- 目录：`<root>/<SYM>/portfolio_decision/<ts>_<key>.json`（新 stage；single 仍写 `strategy_decision/`）。
- schema：`portfolio_decision/v1`；`stateless: true`；**无 busy/owner/positions 字段**。
- key：`keys.portfolio_decision_key(observation_key, binding_hash, observation_read_key)`；
  `binding_hash` 含：release/strategy/priority/read_mode/read_support/exit_overlay/strategy_hash/risk_hash/portfolio/cost/pending。
  改 priority/release/read/risk/cost → 新 key；同输入 → 复用。
- 结构（示意）：

```json
{
  "key": "...", "stage": "portfolio_decision", "schema": "portfolio_decision/v1",
  "symbol": "XAUTUSDT", "ts": 0, "stateless": true,
  "portfolio": {"max_positions": 1, "selection": "priority", "binding_hash": "...",
                "strategies": [{"release": "...", "priority": 10, "strategy_hash": "..."}, ...]},
  "candidates": [
    {"release": "...", "strategy": "ema_trend", "priority": 10, "branch": "...",
     "decision": {"action": "enter", "side": "short", "order_intent": {...}, "reason_codes": []},
     "risk": {...}, "read_mode": "none", "read_used": false,
     "strategy_hash": "...", "risk_hash": "...", "decision_key": "..."},
    {"release": "...", "priority": 20, "decision": {"action": "enter", ...}, ...},
    {"release": "...", "priority": 30, "decision": {"action": "hold", ...}, ...}
  ],
  "selected": {"release": "...", "strategy": "ema_trend", "priority": 10, "branch": "...",
               "side": "short", "order_intent": {...}, "decision_key": "...",
               "read_mode": "none", "read_used": false, "observation_read_key": null},
  "suppressed_by_priority": ["release_at_priority_20"]
}
```

- `selected` 为 `null` 表示全 HOLD；`suppressed_by_priority` 只列其他 enter（HOLD 不算）。
- candidates 保留全部原始 decision（含 HOLD）供审计/研究；order manager 将来只消费 `selected`。
- 不输出多张可执行订单；只有 selected 一个 OrderIntent。

## Stage 行为

- **single binding**（1 个 release）：完全走原 `strategy_decision` 路径/artifact，不变。
- **multi binding**（≥2 release）：
  - `build_decision` → 构造/读写 `portfolio_decision` artifact；返回 portfolio payload；
  - `run` → 逐 ts 写 portfolio_decision；stats `mode=portfolio`, `strategies` 按 priority；
  - `main` 打印 `mode=portfolio`；
  - 不再 raise（phase 1 的临时 guard 已移除）。
- 多策略仍只支持 `exit_overlay: none`（非 none 明确报错）；`read_mode` 按 binding 传递；`portfolio.max_positions=1` / `selection=priority`。
- **live loop / order management / dashboard 未改**；它们后续再消费 `selected`。

## 测试

- `tests/unit/test_portfolio_output.py`（3 tests）：
  - priority 排序/selected/suppressed/HOLD 不 suppressed；
  - artifact 有 candidates/selected/suppressed、无 busy/owner/positions 状态；priority 变化 → new key/new selected；
  - stage multi binding 写 `portfolio_decision`（不写 `strategy_decision`）；`run` stats mode portfolio；同名 symbol 的 single 路径不受影响。
- 沿用 phase 1 的 `tests/unit/test_portfolio_priority.py`（4 tests）与 `test_strategy_decision.py`（9 tests）。
- **全量 429 tests passed；config_validate 0/0**；单策略 smoke：BTC/XAUT 原有结果不变。

## 下一步（phase 3）

- **Order management / live loop** 消费 `portfolio_decision.selected`（one symbol one order；busy/owner 状态在那里）；
- 第二个真实 XAUT release（long-only/both）加入 binding，用 multi binding 真实数据验证 priority；
- dashboard 只读展示 + 选 symbol/start-stop（priority 固定配置；不热改）；
- 需要时再加 portfolio-level backtest（phase1 simulator 已有）。
