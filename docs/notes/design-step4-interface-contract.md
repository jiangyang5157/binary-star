# Step 4 — strategy_decision 接口契约（仅接口约定；**未实现**，等 Step3 稳定后设计）

> **Historical / superseded（2026-12-19 后续注）**：这是 Step4 最早期的接口约定（当时标 "未实现"、假定 Step3 `read_mode=required` 可选/必需）。后续 Step3/observation_read 已退役，`read_mode=required` 被 `builder` 拒绝（当前只支持 `none`）；artifact/schema 已实现，实际字段与行为以当前代码/README 为准。当前见 [`README.md`](../../README.md)；本文仅作设计历史。

> 2026-12-19 与 Step3 冻结一起约定。Step4 = **strategy-specific 的本地策略 + 确定性风控/执行 gate → OrderIntent**；LLM 不拥有 order 权。
> 新名字/新 key/新 artifact：**`strategy_decision`**；不复用旧 `decision`/`DECISION_VERSION`/旧 decision key。本文件只定边界与消费契约；详细设计草案见 **`design-step4-strategy-decision.md`**（v0.1，未实现）。

## 1. 输入

| 输入 | 必需性 | 说明 |
|---|---|---|
| **Step2 Observation JSON** | **必须（主输入）** | 精确数值/source of truth；Step4 本地规则与风控直接读它，不能只吃 LLM read |
| **Step3 observation_read** | 按策略 `read_mode` | `required`：硬依赖（缺失/失败→不出新单）；`none`：不需要（0-LLM baseline/debug）；`optional`：显式声明、缺失可继续但记录 `read_used=false` |
| 策略配置/overrides | 必须 | 策略参数、`read_mode`、成本/风险/退出约束（新 Step4 策略字段；先设计） |
| 当前仓位/执行状态、风险预算 | 必须（live/回放） | 来自现有 live/execution 状态；Step4 不直接信任 LLM |
| 成本/滑点/费用参数 | 必须 | 本地确定性 gate 用；沿用现有成本口径 |

**不是**：只给 Step3（会变成 LLM 关键路径/丢失确定性）；旧 `feature`/`distill`/legacy read；LLM 不读取策略/仓位（Step3 strategy-agnostic）。

## 2. `read_mode`（策略级硬契约）

| mode | Step3 缺失/无效时 | 用途 |
|---|---|---|
| `required` | **fail-closed**：跳过/HOLD 新 order，`degraded_reason="observation_read_unavailable"`；记录 attempt；不静默回退到“无读” | read-aware 策略（Step3 价值所在） |
| `none` | 运行（不需要 Step3） | 0-LLM baseline / 调试 / 回放 / 成本对照 |
| `optional` | 可继续，但显式记录 `read_used=false`；只有策略明确声明时可用 | 受控实验；默认不鼓励 |

- **正常 full flow（read-aware）= Step2 → Step3 → Step4，Step3 必跑**；
- **0-LLM lane 显式**（`read_mode=none` 策略，或 run 参数 `--read-mode none` / 等价）：用于 baseline/debug/回放/LLM 故障 fallback，不与 required 策略混；
- A/B：同策略 `none`（baseline）vs `required`（with read），同数据/参数/成本；Step3 价值单独归因；
- `strategy_decision` 记录 `read_mode`, `read_used`, `observation_read_key`, `observation_read_version/prompt_hash/config_hash`（若使用）；不使用则不写 read key。

## 3. 输出（OrderIntent / 决策；建议 schema，待 Step4 设计细化）

```json
{
  "schema": "strategy_decision/v1",
  "strategy_id": "vp_trend", "strategy_hash": "...",
  "symbol": "BTCUSDT", "ts": 1796052600000,
  "observation_key": "...", "read_mode": "required|none|optional",
  "read_used": true, "observation_read_key": "... or null",
  "action": "enter|exit|hold|pending_cancel|...",  // exact enum 待设
  "side": "long|short|none",
  "order": {"type": "limit|market", "price": 0.0, "qty": 0.0, "risk_pct": 0.0, "sl": 0.0, "tp": 0.0, "pending_timeout_min": 0},
  "reason": "...", "evidence": [{"observation_path": "...", "note": "..."}],
  "degraded": false, "degraded_reason": null
}
```

- 具体 action enum、OrderIntent 字段、qty/risk 计算、SL/TP/pending、退出/反手规则由 Step4 设计确定；本契约只要求：**所有数值/仓位/风控由本地确定性策略产生**；每个 order 可追溯到 `observation_key`（+ `read_key` 若用）、策略 hash、配置/参数、成本假设。
- 风控/执行 gate：本地确定性（仓位/敞口/成本/滑点/最小量/重复单/挂单超时/退出）；最终 `OrderIntent` 交现有 execution/loop/adapter 执行；LLM/Step3 不能绕过 gate；gate 可 veto/缩减/取消。
- Key 建议（待定）：`strategy_decision_key = H("strategy_decision", observation_key, strategy_hash, read_mode, read_key_if_used, decision_version, ...)`；不复用旧 `decision_key`/`DECISION_VERSION`。

## 4. 与现有 legacy 的关系

- 旧 `decision`/`read` 仍是 legacy reference；新 `strategy_decision` 独立 artifact `<root>/<SYM>/strategy_decision/`、新 version/key；旧 `decision` 的 `DECISION_VERSION` 不动。
- 策略概念/配置（如 vp_trend/vp_range、overrides）可参考/复用**思路**，但新 Step4 策略必须直接消费 Observation（+可选 observation_read），不能走旧 feature/distill/read；是否重写/迁移策略代码在 Step4 设计时定。
- 执行/退出/审计沿用现有系统；Step4 设计时决定复用范围；不修改 Step1/2 冻结契约。

## 5. Step4 策略方向（假设，未定稿/未验证）

先 0-LLM baseline，避免指标堆叠；旧证据：old vp_trend 49 单/28 closed net −3.19R（fee +10.58R），vp_range 1 单 −1.26R；方向 LLM 无稳定 edge；费用/退出是主要漏损。候选（仅假设）：
- `vp_trend` v2：macro 趋势/EMA stack 过滤 + ADX/ER + 回撤到 VP/nearest S/R/Fib 区 + 结构确认（BOS/CHoCH/rejection）；ATR/结构止损、对侧 band/POC 目标、cost gate。
- `vp_range` v2：macro RANGE + VAL/VAH/nearest S/R 边缘 + rejection/divergence；目标 POC/中轴、边界外止损、cost gate。
- EMA 只作趋势过滤；v0 不加一堆 RSI/MACD/Stoch/CCI/cross 条件；每加一项做 ablation；先修成本/退出/频率，再谈 read 增益。
- Step4 设计/实现等 Step3 稳定后再做；本契约冻结到接口层面。

## 6. 与 Step3 的接口冻结

- Step3 `observation_read` v1：输入 Observation JSON + 2 PNG；输出 `bias/horizon/confidence(0–1)/scenario/summary/timeframe_alignment/key_levels/risks/evidence/caveats`；无 order/action；`observation_read_key`、`OBSERVATION_READ_VERSION`、artifact 见 `design-step3-observation-read.md`。
- Step4 不修改 Step3 artifact/schema/key；只消费。Step3 不读策略/仓位/账户。
