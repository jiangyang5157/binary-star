# Phase 1 设计：权威倒置（LLM = 分类器，Python = 计算器 + 执法者）

- **日期**：2026-12-12
- **状态**：**已实施**（Phase 1 核心流程已上线，591 tests 全绿）。本文保留为设计记录。
- **前置**：[refactor-stability-plan-20261212.md](refactor-stability-plan-20261212.md) · Phase 0 已完成并验证（见 [changelist](refactor-phase0-changelist-20261212.md)）。
- **核心目标**：把 LLM 从"自由生成价格坐标 + 自由裁决 veto"降级为"输出一个离散枚举"，让全部数字与全部否决由 Python 确定性执行。这是"LLM 不偏移、结果稳定"的奇效所在。

## 实施结果（2026-12-12）

- 新增：`src/analyzer/geometry_builder.py`、`src/analyzer/veto_chain.py`、`config/prompts/classifier.md`、`src/agent/critic_config.py`。
- 改造：`SessionAgent` 只保留 `classify()`；`BinaryStarOrchestrator.execute_flow` = classify → geometry → veto → final_decision；`config/prompts/binary_star.md` 重写为分类器契约。
- 删除：`debate_loop.py`、`critic_agent.py`（CriticAgent）、`tests/integration/test_debate_loop.py`；`SessionAgent.execute_session_cycle/_build_prompt`。
- **保留**（operator 要求）：Binance client / margin 订单处理 / guardian executor（作为未来优化参考）；`session.md`、`critic.md`（frozen evolver 仍读取）。
- 验证：单元/系统测试 + 238 份历史观测的几何可行性（91.6% coverage，fallback 42.9%）。
- **未做**：影子模式（旧流程已删除，无法并行对比；改为测试 + 历史可行性验证）。

---

## 0. 新旧流程对比

**旧（现状）**
```
observer → LLM Session(自由 JSON + entry/tp/sl 浮点) → MathChecker(只建议) → LLM Critic(18 code 自由裁决)
        → 若未 PASS，再跑一轮 → Session_Synthesis(第 3~5 次 LLM) → confidence(13维黑盒) → 下单
```
风险：坐标可幻觉（P0-3 只做了兜底）、critic 可反向放过确定性错误、5 次自由文本链互相漂移。

**新（Phase 1）**
```
observer → 单一 state 模块（Phase 0 已建）
   → LLM 分类一次：{direction, template, thesis[<=200字]}
   → Python geometry_builder：确定性地算出 entry / tp / sl / RR
   → Python veto_chain：3 维正交否决 + 硬约束（全确定性，不过 LLM）
   → sniper gate（Phase 2 再动）→ executor（保留）
```
关键：**LLM 的输出不包含任何价格数字**；即使它选错方向/模板，确定性 veto 也能拦截，不会产生"幻觉坐标"。

---

## 1. LLM 输出契约（新 session prompt）

必须为 RAW JSON，无工具调用，JSON mode，temperature ≤ 0.2：

```json
{
  "direction": "BULLISH | BEARISH | NEUTRAL",
  "template": "momentum | pullback | dle_mean_reversion | sweep_and_fade | liquidity_hunt | hit_and_run | none",
  "thesis": "≤200 字符：为什么当前 regime 适用该模板（不得复述遥测、不得给价格）"
}
```

- `template = none` 时 `direction` 必须为 `NEUTRAL`。
- 不再要求 `entry / take_profit / stop_loss / projected_*`（全部由 Python 算）。
- 不再要求 `critic_impact`（critic 取消自由文本职责）。

**为什么这样能降幻觉**：LLM 只需在 7×6 的离散空间里做一次选择；即使选错，也只是"策略选错"，不会产生无法执行的坏坐标。

---

## 2. 确定性 geometry builder（新模块 `src/analyzer/geometry_builder.py`）

输入：`direction, template, observation(metrics)`、`RegimeConfig / RiskConfig`。
输出：`entry, take_profit, stop_loss, rr_ratio, anchor_used, template_applied`，或 `None`（不可构造 → NEUTRAL）。

**通用常量**（沿用现有配置）：
- `atr` = atr_macro；`buf` = structural_buffer_atr(1.0)；`frontrun` = breakout_frontrun_atr(0.2)
- `max_entry_dist` = max_entry_distance_atr(1.2)；`min_rr` = ranging 1.0 / trending 1.2（chaos 时 ×(1−0.35)）
- 结构节点：`poc / vah / val / anchors_above / anchors_below / liquidation_clusters`

**模板公式（risk-first）**：

| 模板 | entry | stop_loss | take_profit | 适用条件 |
|---|---|---|---|---|
| `momentum` | 市价（BULLISH=current_price） | `entry ∓ k·atr`（k≥1.0，Dynamic Kinetic Shield） | 朝向上方最近结构节点（VAH/远端 HVN）；不足 `min_rr` 则取次一节点 | trend_strong ∧ cvd_momentum ∧ volume_surge |
| `pullback` | 最近同向 HVN/POC，回踩价 | 该锚点外侧 `buf·atr` | 朝向上方最近结构节点 | trend_strong ∧ ¬overextending |
| `dle_mean_reversion` | 最近 HVN/POC（区间内） | 锚点外侧 `buf·atr` | 对侧最近边界（VAH/VAL） | 区间/ranging、无强趋势 |
| `sweep_and_fade` | 被穿刺的 liquidation_cluster ± frontrun | 极值 wick 外侧 `0.3·atr` | 回向最近 VAH/VAL 或 POC | 价格刚穿刺高密度 cluster 且动量衰竭 |
| `liquidity_hunt` | 突破 VA 边界 ± frontrun | 边界内侧 `buf·atr` | 真空侧远端 HVN | squeeze |
| `hit_and_run` | 邻近 liquidation_cluster ± frontrun | cluster 外侧 `0.5·atr` | 第一个结构节点（压缩 TP） | chaos |

**构造后硬校验（全部通过才返回）**：
1. ORDER_PHYSICS：BULLISH ⇒ `entry ≤ current_price ∧ tp > entry ∧ sl < entry`（BEARISH 对称）。
2. `|entry − current_price| / atr ≤ max_entry_dist`（防 phantom order）。
3. `rr = (tp−entry)/(entry−sl) ≥ min_rr`（chaos 用折扣后阈值）。
4. 所有价格为有限正数。
任一项不满足 → 返回 `None` → 上层置 NEUTRAL（不做"勉强成交"）。

---

## 3. 确定性 veto chain（新模块 `src/analyzer/veto_chain.py`）

取代 critic 的 18 code 表。全部确定性，**不调用 LLM**：

| 层级 | 条件 | 结果 |
|---|---|---|
| **V1 DATA** | `atr>0` 且 `poc/vah/val` 齐全且 `cvd` 存在 | 否则 NEUTRAL |
| **V2 GEOMETRY** | builder 返回非 None（物理/RR/距离均满足） | 否则 NEUTRAL |
| **V3 FLOW** | `|cvd| > cvd_intensity_threshold` 时，direction 必须与 `sign(cvd)` 同向；反向仅允许 `sweep_and_fade` 且价格刚穿刺 cluster | 违反 → 否决该模板，回退到反向模板或 NEUTRAL |
| **V4 STRUCTURE** | entry 距最近有效锚点 ≤ `max_entry_dist`；SL 必须位于锚点外侧（`momentum` 允许 Kinetic Shield 豁免） | 违反 → NEUTRAL |
| **V5 ENERGY** | `IS_CHAOS` 时只允许 `hit_and_run`/`sweep_and_fade`；`IS_SQUEEZING` 只允许 `liquidity_hunt`/`dle` | 违反 → NEUTRAL |

> 这 5 层就是"3 个正交维度（FLOW / STRUCTURE / ENERGY）+ 数据完整性 + 几何硬约束"。它们与 Phase 0 的单一 state 模块共享同一套 `IS_*`，不会出现两套判据。

---

## 4. LLM 调用次数削减

- 旧：最多 `2 round × (Session + Critic) + Session_Synthesis` ≈ 5 次自由文本。
- 新：**1 次分类**（可选：并行第 2 次分类，取一致者；不一致则 NEUTRAL）。
- `DebateLoop` 的"多轮对话"降级为"单次分类 + 确定性校验"；`debate_history` 只保留 `{classify, geometry, veto}` 供审计，不再喂回 LLM。

---

## 5. 删除 / 改造清单

**删除**：
- `config/prompts/critic.md` 的 18 个 `CRITIC_CODES`（职责移交 Python veto_chain）。
- `config/prompts/session.md` 的 19 个 repair tag、所有自由坐标指令、`calculate_trade_geometry` 工具调用。
- 多轮 `DebateLoop` 的自由文本往返。

**新增**：
- `src/analyzer/geometry_builder.py`
- `src/analyzer/veto_chain.py`

**改造**：
- `config/prompts/session.md` → 精简分类器 prompt（约 30 行）。
- `src/agent/binary_star_orchestrator.py` → 接线新流程（分类 → builder → veto → gate）。
- `src/analyzer/math_fact_checker.py` → 从"建议"变为 builder 的校验器（逻辑复用）。
- `src/analyzer/confidence_calculator.py` → 与 Phase 2 合并：13 维黑盒 → 3-5 因子。

---

## 6. 迁移与影子验证（关键安全步骤）

1. **影子模式**：新流程并行运行，只记录 `{direction, template, geometry, veto}`，**不下单**；旧流程照常。
2. **影子期**：建议 1–2 天 / ≥20 次 wake（与 Phase 0 观察期合并）。
3. **对比指标**：方向一致率、模板分布、几何 RR 分布、veto 率、以及"若成交"的前瞻 MFE/MAE（用 replay 估算）。
4. 达标后才切换为唯一流程。

---

## 7. 可行性验证（238 份历史数据实测，2026-12-12）

用 `scripts/phase1_geometry_feasibility.py` 对 238 份生产 audit 的 observation 做了确定性几何构造（两个方向 × 3 个核心模板），按设计中的硬约束（物理/RR/距离）校验：

| 指标 | 结果 |
|---|---|
| 至少一种 (direction, template) 可造出合规几何 | **218 / 238（91.6%）** |
| `momentum` 有效率（方向槽） | 48.5%，RR 中位 **2.31**，P90 5.99 |
| `pullback` / `dle` 有效率 | 27.3%，RR 中位 2.20，P90 4.38 |
| 主要拦截原因 | `too_far`（锚点超出 `max_entry_distance_atr`=1.2）**130**、`no_anchor` 112、`no_target` 92、`rr_low`（momentum）153 |

**结论**：确定性模板路线**可行**（九成观测能造出合规计划），但暴露两个必须在实施前补的设计缺口：

### 7.1 fallback 链验证（2026-12-12 追加）

把设计缺口 1 的 fallback 落成规则并重跑：锚点池加入 liquidation cluster；若最近锚点仍超 `max_entry_dist` 且 `IS_TREND_STRONG`，回退到 `entry = current_price` + Kinetic Shield；否则 NEUTRAL。

| 模式 | `momentum` | `pullback` / `dle` | 至少一种有效 |
|---|---|---|---|
| strict（仅 HVN/POC） | 48.5% | 27.3% | **91.6%** |
| **fallback（+cluster + kinetic）** | 48.5% | **42.9%** | 91.6% |

- `pullback/dle` 有效率 **27.3% → 42.9%**（130 → 204 个方向槽），RR 中位 2.45。
- `any-valid` 仍是 91.6%，因为 momentum 已覆盖了那些观测；fallback 的价值在于**提高模板选择的丰富度与 RR 质量**，而非覆盖率。
- 残余拦截：`too_far:117`（趋势不够强、无法触发 kinetic fallback）、`no_target:92`、`rr_low:53`。

**结论**：fallback 链是必要且有效的；剩余 `too_far` 属"趋势不够强时不应追价"的合理拒绝，`no_target` 属"方向侧无结构目标"的合理拒绝。

1. **`too_far` 是 pullback/DLE 的头号杀手**：最近 HVN/POC 常超出 1.2 ATR。→ 需补 fallback：(a) 锚点池扩到 LVN/爆仓集群；(b) 若仍过远，允许 `entry = current_price` + Kinetic Shield（现只给 momentum 豁免）；(c) 才回退 NEUTRAL。
2. **`no_target:92` 说明部分观测方向侧没有可用结构目标**：→ TP 选择需增加 fallback（如 `entry ± 2·atr` 的动态目标，但必须仍满足 `min_rr`），否则这些观测本就该 NEUTRAL（合理）。
3. **`rr_low:153`（momentum）**：结构目标太近导致 RR 不足 → 取次一节点或把 TP 下限设为 `min_rr × R`。

> 这意味着 geometry_builder 不是"6 条公式各写一遍"就够，还必须有一个**锚点/目标 fallback 链**。这是实施 Phase 1 前需要补充的设计细节。

---

## 8. 待 operator 确认的开放项

1. **anchor 选择**：完全由 Python 确定性选（推荐），还是允许 LLM 给一个 `anchor_hint` 枚举？（推荐前者，更稳。）
2. **模板枚举集合**：上表 6 个是否够用？是否保留 `momentum` 的 Kinetic Shield 豁免？
3. **影子期时长与切换阈值**（建议 ≥20 wake 且方向一致率 ≥70%）。
4. **Phase 2 是否与 Phase 1 合并**（confidence 改造与 gate 正交化）。

---

*本设计稿不触碰源码；operator 确认后，按"影子模式 → 达标切换"实施。*
