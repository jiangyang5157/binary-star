# BinaryStar 交易策略与架构说明（重构后）

> 写给关心自己钱的操作者：这份文档解释**策略是什么、每一条流程怎么做、为什么你可以信任它**。
> 当前代码是 refactor（Phase 0/1/2）之后的样子：LLM 只做"分类"，其余全部确定性。

---

## 1. 一句话总结

**一个 LLM 当"大脑"、Python 当"手脚"的确定性交易引擎。** LLM 只负责看盘后选一个方向 + 一个策略剧本；**入场价、止损、止盈、能不能做、质量分，全部由 Python 确定性计算**。因此 LLM 永远不可能"幻觉"出一个价格或一笔不该下的单。

## 2. 为什么可以信任（核心理念）

| 原则 | 含义 |
|---|---|
| **LLM 不产生数字** | 分类器只输出 `{direction, template, thesis}`，不输出价格。价格由 `geometry_builder` 从数据算出来 |
| **否决链是确定性的** | 5 层否决（V1–V5）在 Python 里硬性拦截坏单，不经过 LLM |
| **数学硬执法** | `MathFactChecker` 若发现止损未被结构保护 / RR 非法 / 持有超时，**直接 NEUTRAL**，不进入下单 |
| **Guardian 兜底** | 持仓每一跳都检查 OCO 保护；任何一步失败 → **市价应急平仓**，绝不留裸仓 |
| **全程可审计** | 每一次 session（决策）、每一次 audit（成交后复盘）都落盘成 JSON，可回放、可追溯 |
| **闭环进化** | 成交后的复盘喂给 Evolver，它只改"白名单里的数值阈值"和"提示词锚点"，且**写前备份** |

## 3. 系统总览

```mermaid
flowchart TD
    M["Binance 市场数据"] --> O["MarketObserver<br/>确定性采集（K线/指标/结构）"]
    O --> S["Sniper 探测器<br/>10 个信号 / 7 个来源"]
    S --> G["Gate（pre-AI 闸门）<br/>confluence 阈值 + 方向/来源/冷却"]
    G --"PASS"--> C["Classifier（LLM × 1）<br/>direction + template + thesis"]
    G --"FAIL / BELOW"--> P["跳过，等下一跳"]
    C --> GEO["geometry_builder<br/>entry / TP / SL / RR（确定性）"]
    GEO --> VETO["veto_chain<br/>V1 DATA…V5 ENERGY"]
    VETO --"通过"--> MFC["MathFactChecker<br/>数学/结构/时间校验"]
    VETO --"否决"--> N["NEUTRAL"]
    MFC --"blocking"--> N
    MFC --"通过"--> CONF["compute_confidence<br/>0-100 质量分"]
    CONF --> EXE["OrderExecutor<br/>OTOCO 入场 + Guardian"]
    EXE --> AUD["Audit（成交后复盘）"]
    AUD --> EVO["Evolver（自进化）"]
    EVO --> CFG["config 阈值 / prompt 锚点"]
```

## 4. 完整 workflow：从市场数据到下单

### 4.1 Sniper 哨兵（每 2 分钟一跳）

`sniper daemon` 每 `pulse_interval_minutes`（默认 2 分钟）跑一个 pulse：

1. **采集**：`MarketObserver` 拉宏观 + 微观 K 线，算 POC / VAH / VAL、ATR、趋势强度、CVD、持仓量、清算簇、结构锚点等。
2. **打信号**：10 个探测器各自判断"现在有没有它的信号"，输出方向 + 强度。
3. **算 confluence**：把信号按方向堆叠成一个 0–1 的 confluence 分数。
4. **过 gate**（见 §6）：分数够、方向/来源/冷却都满足 → **WAKE**，才值得花一次 LLM 调用。

> 关键：**gate 只决定"要不要花 LLM 调用的钱"，不决定"要不要下单"。** 下单与否是后面确定性链路的事。

### 4.2 一次 session（被 gate 唤醒后）

1. **观察**：observer 对目标时刻做一次完整快照，并生成图表（图片模式或文本摘要）。
2. **分类**（唯一一次 LLM）：`SessionAgent.classify` 用 JSON 模式，输出：
   ```json
   { "direction": "BULLISH|BEARISH|NEUTRAL", "template": "pullback|dle_mean_reversion|hit_and_run|none", "thesis": "一句话理由" }
   ```
3. **几何**：`geometry_builder.build_geometry` 根据方向 + 剧本 + 观察数据，确定性算出 `entry / take_profit / stop_loss / rr_ratio`。
4. **否决链**：`apply_vetoes` 跑 5 层否决（§5）。任何一层不过 → 最终 `NEUTRAL`。
5. **数学检查**：`MathFactChecker.verify` 校验止损是否被结构保护、RR 是否合法、持有时间是否超上限。`blocking=True` → 直接 `NEUTRAL`。
6. **置信度**：`compute_confidence` 给 0–100 质量分（§7）。
7. **落盘**：session 写成 JSON（§8 的 schema）。
8. **下单**（只有 TRADE 模式且置信度 ≥ 阈值）：走 `OrderExecutor` + Guardian（§9）。

## 5. 策略模板（剧本）

| template | 适用场景 | 做什么 |
|---|---|---|
| `pullback` | 强趋势 | 顺势，在结构节点限价回调入场 |
| `dle_mean_reversion` | 震荡 / 无强趋势 | 从价值区一极回归 POC 方向 |
| `hit_and_run` | chaos（极端波动） | 从清算簇出发的短命反抽，快进快出 |

`momentum`、`sweep_and_fade`、`liquidity_hunt` 等旧模板已在重构中删除（回测为负期望或不可实现）。

## 6. Gate 的角色与逻辑

Gate 是"哨兵"，回答三个问题：

1. **够不够格叫醒 LLM**（confluence 阈值，regime 自适应）：`effective_threshold = base_threshold × regime_modifier`。
2. **有没有明显的方向矛盾 / 危险**（`DIRECTIONAL_SANITY`、`CHAOS_SURVIVAL`）：
   - 逆势且无 CVD 确认 → 否决；
   - chaos 里禁止普通方向性动量（只有 `hit_and_run` 例外）。
3. **信号够不够多、够不够独立**：
   - `min_active_non_trend` / `min_active_trend`：同方向活跃信号数下限；
   - `min_sources`：独立信息源数量下限（防止 5 个探测器读同一份数据重复计票）。

还有两个旁路：**emergency override**（单个全新信号强度 ≥ 0.85 直接触发）和 **cooldown**（触发后冷却，冷却期间只在"信号显著变化"时允许重试）。

gate 的判定结果（PASS/FAIL/原因）会写进 `.sniper_pulse.json`，在 dashboard 的 Live 页每符号卡片上可见。

## 7. 确定性链路：geometry → veto → math → confidence

### 7.1 Veto 链（5 层，全 Python）

| 层 | 拦什么 |
|---|---|
| **V1 DATA** | 缺 current_price / atr / 结构锚点（数据不完整） |
| **V2 GEOMETRY** | 无法构造合法几何 |
| **V3 FLOW** | 方向与强 CVD 流相悖 |
| **V4 STRUCTURE** | entry 超出 `max_entry_distance_atr`（入场离现价太远） |
| **V5 ENERGY** | 剧本与 regime 不匹配（趋势/挤压/chaos 约束） |

### 7.2 数学检查（blocking 就 NEUTRAL）

- `compliance_verdict`：`sl_is_shielded`（止损被结构保护）、`rr_is_valid`；
- `holding_time_verification`：预计持有时间 vs 上限、temporal 权重；
- `structural_armor_verification`：锚点与止损的位置关系；
- 任何 `blocking=True` 的失败**永不进入下单**。

### 7.3 置信度（0–100，4 因子）

| 因子 | 分值 | 含义 |
|---|---|---|
| RR 质量 | 0–45 | 相对该 regime 最低 RR 的溢价 |
| 锚点/止损屏蔽 | 0–30 | 结构保护 vs 动能兜底 |
| 数据完整 | 0–15 | ATR/POC-VAH-VAL/CVD 是否齐全 |
| 时间合理 | 0–10 | 预计持有是否在上限内 |

`NEUTRAL` 恒为 0。它不是"胜率"，是"这份计划质量多高"。

## 8. session 记录（schema）

```python
session = {
    "final_decision": {              # 最终决策
        "opinion", "confidence_score",
        "tactical_parameters",       # entry / tp / sl / rr / holding
        "reasoning_chain", "template", "geometry_reference",
    },
    "pipeline": {                    # 这条决策是怎么推出来的
        "classifier": {"direction", "template", "thesis"},   # LLM 唯一输出
        "veto":       {"level", "layer", "invalidations", "evidence", "summary"},
        "math_check": mfc,           # 数学检查原始结果
    },
    "observation": { ... },          # 完整市场快照
    "metadata": { ... },             # 版本/配置 hash
}
```

> 重构已删除旧的 `debate_history / round / plan / critic / critic_impact / max_rounds` 等"多轮辩论"时代字段。

## 9. Risk management 与订单执行

### 9.1 仓位计算

```
qty = risk_usdt / effective_delta
effective_delta = |entry − sl| + 2 × taker_fee_rate × entry
```

即：**按"止损距离 + 往返手续费"来倒推数量**，保证止损被打时总亏损 ≈ 你设定的风险预算（`risk_per_trade`，默认 0.5%）。

### 9.2 下单（OTOCO + Guardian）

1. **入场**：OTOCO —— 一个限价单，嵌套 TP/SL（或由 Guardian 在下一跳补挂）。
2. **Guardian 每个 pulse 检查持仓**：
   - 未保护 → 挂 OCO（TP + SL）；
   - 已保护 → **exit ladder**（TP 附近分批止盈）+ **breakeven**（把止损挪到成本，但 SL 永不向亏损方向放松）+ **trailing**（随 ladder 逐级推进，永不放松）；
   - 任何"应该保护却裸仓 / 重新挂单失败"的情况 → **市价应急平仓**（`EMERGENCY_CLOSED`）。

核心安全承诺：**止损只会向有利方向移动，绝不放松；保护失败就立刻离场，绝不留裸仓。**

## 10. Audit（成交后复盘）

`audit` 是**纯确定性**的取证（不调用 LLM）：等持仓到期后，用历史 K 线重放，算出：

- `is_filled`（有没有成交）、`tp_sl_result`（TP_HIT / SL_HIT / NEITHER / 未成交）；
- `max_favorable_runup` / `max_adverse_drawdown`（MFE/MAE，最好的浮盈/最坏的回撤）；
- `mae_stress_tier`（PINPOINT / STANDARD / LUCK / LOGIC_FAILURE —— 回撤压力分级）；
- `is_justified_surrender`、`is_catastrophic_miss`（决策是否正确/是否错过灾难性行情）。

这些结果：
1. 汇总成 dashboard 的 **Performance**（权益曲线、决策质量散点、交易表）；
2. 喂给 **Evolver** 做进化。

## 11. 自进化（Evolver）

Evolver 读一批 audit，先算**确定性状态**（`compute_evolver_states`），再让 LLM 提议改动：

- 状态：`VETO_SUPPRESSION`（分类器给了方向但被否决）、`HAS_STRUCTURAL_AMNESTY`（止损被保护却仍回撤超标）、`IS_PROFIT_EVAPORATION`（MFE 够但没止盈）、`IS_CATASTROPHIC_MISS` 等 + 统计（fill_rate、near_miss、MAE 分布、veto 原因分布、时间校准）。

LLM 只输出两类改动，且**写前 `.bak` 备份 + 白名单校验**：

- **配置补丁**（`ConfigPatcher`）：只能改 `MUTABLE_CONFIG_KEYS` 白名单里的数值阈值；
- **提示词蒸馏**（`PromptDistiller`）：只改 `classifier.md` / `binary_star.md` 里预设的锚点段落。

> 所以 Evolver 无法偷偷改策略逻辑或写坏文件——要么在白名单内改数值，要么改受控的提示词锚点，且都有备份可回滚。

## 12. Prompts（3 个文件）

| 文件 | 角色 |
|---|---|
| `config/prompts/classifier.md` | 分类器：读观测 → 输出 `{direction, template, thesis}`。**禁止输出价格** |
| `config/prompts/binary_star.md` | 共享系统指令：描述"确定性层会接管几何与否决"，让 LLM 只专注分类 |
| `config/prompts/evolver.md` | 进化器：读 audit + 状态 → 提议 config 补丁 / prompt 锚点改动 |

## 13. Config（4 个 YAML）

| 文件 | 管什么 |
|---|---|
| `config/global_config.yaml` | LLM/提供商、`trade_management`（taker 费率、risk_per_trade）、`sniper`（pulse 间隔、gate 阈值）、regime/risk 阈值、`audit_review`、`binary_star` |
| `config/strategy_config.yaml` | 策略意图、模板、信号栈/探测器参数 |
| `config/symbol_config.yaml` | 每个 symbol 的覆盖（杠杆、精度、最小下单量等） |
| `config/visual_config.yaml` | 图表渲染参数（颜色、DP、VP 平滑等） |

已删除：`max_rounds`（多轮辩论）等旧配置项。

## 14. 一张"信任清单"

在真正跑钱之前，你可以逐条确认：

- [ ] LLM 分类器 prompt 里**没有**让它输出价格；
- [ ] 否决链 5 层全在 Python，无 LLM 参与；
- [ ] 数学检查 blocking 会直接 NEUTRAL，不会漏到下单；
- [ ] Guardian 每个 pulse 检查 OCO，失败即应急平仓；
- [ ] 止损只向有利方向移动，绝不放松；
- [ ] 每次决策/复盘都落盘 JSON，可回放；
- [ ] Evolver 改动受白名单 + 备份约束；
- [ ] dashboard 单操作员（共享口令），无权限矩阵。

---

*相关代码：`src/sniper/daemon.py`（哨兵）、`src/sniper/trigger.py`（gate）、`src/agent/binary_star_orchestrator.py`（编排）、`src/analyzer/{geometry_builder,veto_chain,math_fact_checker,confidence_calculator,audit_controller,audit_assembler}.py`、`src/agent/{order_executor,evolver_agent}.py`、`src/utils/evolution_utils.py`。*

## 15. 操作注意与遗留项

### 15.1 sniper gate 数值是 FROZEN 的

现有 gate 阈值来自 2026-09-18 的 A/B 验证，`global_config.yaml` 里标注 FROZEN——**不要凭感觉改**。若真要动，必须先用 `scripts/sniper_gate_replay.py` 做反事实对比，并配新的实盘日志佐证。

### 15.2 待定的策略参数方向（暂不动）

- `pullback` 在离线回测中所有组合都是负期望，**暂保留**，等影子验证再决定去留；
- `structural_buffer_atr` 是否从 0.75 继续压到 0.5，待影子验证；
- 候选：用 20/80 价值区替代 Volume Profile 作为结构锚点（Phase 3）。

### 15.3 明确保留的高价值逻辑

- `src/infrastructure/binance/`（client / margin / net）：买卖、订单、超时处理；
- `src/agent/order_executor.py`：Guardian、breakeven、exit ladder、合成 OCO、应急平仓。

这两个是长期打磨的成果，除非验证出更好方案，否则不动。

---

*相关代码：`src/sniper/daemon.py`（哨兵）、`src/sniper/trigger.py`（gate）、`src/agent/binary_star_orchestrator.py`（编排）、`src/analyzer/{geometry_builder,veto_chain,math_fact_checker,confidence_calculator,audit_controller,audit_assembler}.py`、`src/agent/{order_executor,evolver_agent}.py`、`src/utils/evolution_utils.py`。*
