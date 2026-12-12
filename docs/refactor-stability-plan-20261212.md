# Binary-Star 稳定性重构方案（Stability Refactor Plan）

- **日期**：2026-12-12
- **状态**：方案定稿，待逐 Phase 实施
- **目标**：降低 LLM 幻觉与迷惑、清晰化逻辑、得到一个"结果稳定、合理敏感"的交易流与算法
- **授权边界**（operator 原话）：全权负责；可不考虑 impact / backward compatibility；可改 agent flow / session / critic / audit / prompts / gate / 策略；首要诉求是"稳定、LLM 不偏移"，参数优化留到之后。

## 0. 本轮锁定的决策（2026-12-12 确认）

1. **Evolver 本轮完全不动**（不冻结、也不改）。进化回路的问题已记录（§1.2-6），但不在本轮动刀。
2. **Volume Profile 保留**，不做"20/80"替换。"20/80 简化价值区"作为 Phase 3 的离线 A/B 候选，届时用回放数据对比，不预设结论。
3. **先落盘方案**，逐 Phase 实施前再确认执行边界。

---

## 1. 现状诊断

### 1.1 系统全景（当前真实数据流）

```
sniper daemon (run_sniper.py)
  └─ SniperTrigger.evaluate() ── 9 探测器 → ConfluenceEngine → Pre-AI Gate
       └─ WAKE → run_session.py SessionEngine.execute_cycle()
             └─ MarketObserver.observe()  ← 确定性采集 + 蒸馏
             └─ BinaryStarOrchestrator.execute_flow()
                   ├─ DebateLoop.run() (max_rounds=2)
                   │    每轮: Session LLM(planning) → MathFactChecker.verify → Critic LLM
                   ├─ _finalize_and_sanitize()
                   │    可能再跑一次 Session_Synthesis LLM
                   │    MathFactChecker.verify(final) → 只覆盖 projected_hours / rr_ratio
                   │    compute_confidence() ← 覆盖 LLM 的 confidence_score
                   └─ 归档 session JSON
       └─ run_sniper._attempt_trade_execution()
             Gate1 opinion ∈ {BULLISH,BEARISH}
             Gate2 confidence ≥ 40
             Gate3 entry/tp/sl 非空
             → MarginOrderExecutor.sync_with_opinion()  ← 真实下单
             → guardian_check() 每个 pulse 保护仓位（breakeven / exit ladder / trailing）
```

**已经扎实、本轮保留的部分**：`MarginOrderExecutor`（Guardian / breakeven / exit ladder / OCO 合成）、`MarketObserver` 的数据采集、确定性审计底座（TP/SL 命中、MAE/MFE、滑点）。

**脆弱、本轮要动的部分**：LLM 输出空间、critic/session 的自由文本裁决、confidence 黑盒、状态的多重实现、6 个数据缺失炸弹。

### 1.2 六个根因

#### 根因 1：权威倒置 —— LLM 写价格坐标，Python 只"建议"不"执行"

真正决定下单的 `entry / take_profit / stop_loss` 是 LLM 自由生成的浮点数，且几乎没有硬拦截：

- `src/analyzer/math_fact_checker.py:25-119` 的 `verify()` 只**返回** `compliance_verdict`（`rr_is_valid / sl_is_shielded / atr_volatility_is_logical` 三个布尔），**不拒绝、不重写**坐标。
- 该布尔结果又被交给 **Critic LLM** 自由裁决（`src/agent/debate_loop.py:110`），critic 可按 prompt 的 18 个 code 表把它放过。
- `src/agent/binary_star_orchestrator.py:498-520` 的 `_finalize_and_sanitize` 只覆盖 `projected_holding_hours / projected_waiting_hours / rr_ratio`，**entry/tp/sl 仍是 LLM 原文**。
- `run_sniper.py:563-580` 的三道 Gate 只查 `opinion` + `confidence≥40` + "参数非空"，**不校验几何合法性**。

最极端用例：非有限坐标（NaN/Inf）只得到 `VERIFICATION_FAILURE`，此时 `compliance_verdict` 为空 → `src/analyzer/confidence_calculator.py:116-118` 里 `rr_is_valid is False` 不成立 → 继续打分，而 CPython 的 `min/max` 对 NaN 会返回上界 → **confidence 直接 100 通过门槛**。一个坏坐标反而可能拿满分。

> 原则：**LLM 永远不产出最终交易数字**。数字必须由 Python 从 LLM 选出的"策略模板 + 锚点"确定性地算出。

#### 根因 2：同一状态 3-4 处重复实现，阈值口径漂移

`IS_TREND_STRONG / IS_EXPANDING / IS_SQUEEZING / HAS_CVD_MOMENTUM` 在四份代码里各算一遍：

- `src/analyzer/regime_states.py:89-101`（shared）
- `src/analyzer/regime_states.py:182-216`（critic 内联重算，docstring 自称"故意 decoupled"）
- `src/analyzer/confidence_calculator.py:149-152`（confidence 内联重算）
- `src/analyzer/math_fact_checker.py:86-97`（`is_trending / is_chaos` 再算一遍）

且比较符不一致（`> trend_intensity_strong` vs `>= trend_intensity_threshold`）。结果：LLM 拿到的 `precomputed_*` 状态，与 Python 内部评分用的判据可能是两套东西——这是"迷惑"的直接来源。

#### 根因 3：Critic LLM 重新裁决 Python 已证明的事实

Critic 的 18 个 `CRITIC_CODES` + Session 的 19 个 repair tag，与 `compute_critic_states` 的 16 个状态大面积重叠（`IS_RR_VALID / IS_SL_SHIELDED / IS_ENTRY_SAFE / HAS_FLOW_OPPOSITION / IS_VOLATILITY_CHOP...` 都是 Python 能确定算出的）。让 LLM 再读一遍这些布尔值去"判定 veto"，等于把确定性结论又交给自由文本二次处理。

#### 根因 4：确定性层 6 个"数据缺失 → 静默错误"的定时炸弹

| 炸弹 | 位置 | 后果 |
|---|---|---|
| LS 数据缺失被当 `0.0` | `src/analyzer/market_observer.py:602-603` | `ls_micro < 0.6` → 假 `HAS_RETAIL_SHORT_IMBALANCE`，误判"散户疯狂做空" |
| `poc is None` → 投降恒"合理" | `src/analyzer/audit_assembler.py:308-309` | 市场跌 5 倍 ATR，NEUTRAL 也算合理，白拿 `smart_surrender_bonus` |
| ATR 缺失 → 双向错误 | `src/analyzer/audit_assembler.py:102,131` | 投降恒合理 + 灾难恒不触发，同一字段两边都错 |
| regime 哨兵 `-1.0` 未识别 | `src/analyzer/market_regime.py:146-148` vs `regime_states.py:89-99` | 数据不足时 `IS_TREND_STRONG=True`，把"传感器故障"放大成"强趋势" |
| `IS_STRUCTURAL_TRAP` 语义倒置 | `src/analyzer/regime_states.py:264-265` | 真空 LVN 分数 <0.3，判 `>0.3` 恒不触发，与注释相反 |
| `FAILURE` vs `LOGIC_FAILURE` 键不匹配 | `src/utils/math_utils.py:423` vs `src/analyzer/regime_states.py:445` | Evolver 永远收到"0 失败样本" |

#### 根因 5：confidence 是 13 维、约 90 个魔法数的黑盒，却把守实盘门槛

`src/analyzer/confidence_calculator.py` 有 13 个子维度、约 90 个硬编码常量，拼成 0-100 分数，在 `run_sniper` 以 `≥40` 决定下单。该分数**从未对历史真实胜率标定**，40 分与 80 分差在哪个风险维度不可解释。

#### 根因 6：进化回路用噪声驱动不可逆变异（本轮不动，仅记录）

- 无最小样本量：`IS_PROFIT_EVAPORATION` 等状态单笔 `any(...)` 即触发（`regime_states.py:409-484`），与 prompt 声称"HAS_SYSTEMIC_PATHOLOGY 才允许"矛盾。
- 原地覆写无回滚：`src/utils/evolution_utils.py` 直接 `open('w')` 覆写 prompt/config，无备份。
- 无 key 白名单：LLM 幻觉的 config key 被"静默新增"写进生产（`evolution_utils.py:57`）。
- 沙盒多数决忽略 unknown（`evolver_sandbox.py:222`），时间 Tie-breaker 用默认 1000h 制造伪改进（`fitness_evaluator.py:254`）。
- 自指阈值：Evolver 可 patch 的审计阈值同时决定它自己下次触发条件。

> 已按 operator 决定**本轮不动**，但 Phase 1 会把它依赖的 prompt 结构重写干净，未来重启进化时必须先加：白名单 + 备份/回滚 + 最小样本硬 gate。

### 1.3 附带发现清单（死代码 / 魔法数 / 口径不一，供逐 Phase 清理）

**sniper gate（`src/sniper/trigger.py`）**：
- `squeeze` 权重全表最高 0.75 但方向恒 NEUTRAL，对 confluence/闸门贡献恒 0。
- `leader_sync`：`CROSS_CORRELATIONS = {}` 空映射，永不触发。
- 方向塌缩：`cvd_momentum / large_trade / volatility_surge / cvd_absorption` 方向最终都来自 `sign(cvd)`，`min_active_non_trend=3` 可由"3 信号 = 1 份信息"满足。
- `|cvd|` 三阈值三套值：`cvd_intensity_threshold`(0.25) / `cvd_extreme_threshold`(0.36) / `cvd_intensity_extreme`(0.5)，且 XAUT/BTC 又各自 override，极易错配。
- 两套 squeeze 口径：探测器用 `squeeze_threshold × 0.75`，regime 分类用 `squeeze_threshold=1.0`。
- emergency 用原始强度 + 衰减记忆，绕过冷却与全部闸门阈值。
- `cooldown_active` 只写不读（死状态）。

**analyzer**：
- `IS_SQUEEZING` 可能恒假：`squeeze_factor = 4σ / 3ATR ≈ 1.1-1.3`，阈值 `< 1.0` 几乎从不成立。
- `POC 取 bin 下边缘` vs `VAH 取上边缘`（`volume_profile.py:98,133`）→ `poc_dist_atr` 系统性半 bin 偏移。
- 死代码：`VolumeNode` dataclass、`VolumeProfileAnalyzer.analyze()`、`typical_price` 列、`ranging_width_atr` 字段、`wick_skew_regime` 输出、`funding_rate_delta` 等疑似死输出、chart_generator 的 `liq_legacy_*` 三值。
- `visual_context_summarizer.py` 的定性宏（MARUBOZU/DOJI/surge 阈值）与 regime_states 的布尔宏**量纲不一致**，两套并存喂给 LLM。

**audit/evolution**：
- Fitness 分数三重口径过期（dataclass 默认 `neutral=70/sl_hit=5` vs YAML 实际 `50/30` vs docstring 阶梯）。
- `is_catastrophic_miss` 字符串/布尔混用（`audit_assembler.py:317,324`）。
- `math_utils.calculate_opportunity_cost` 全项目无调用（死代码）。

### 1.4 实证基线（238 份历史 audit，2026-12-12 实测）

> 用于重构前后对比的"before"指标；也为 P0-3 的硬拦截范围提供数据裁决。

| 指标 | 值 |
|---|---|
| 方向性决策总数 | 238（NEUTRAL 未进 audit） |
| 成交结果分布 | TP_HIT **50（21%）** / SL_HIT **106（45%）** / NEITHER 82（34%） |
| 通过门槛（conf≥40） | 223 / 238 |
| `conf≥40 且 rr_valid=False` | **0**（`compute_confidence` 已在 rr 无效时归零，链路已生效） |
| `conf≥40 且 sl_is_shielded=False` | 60 例 → **TP 19 / SL 11**（TP:SL≈1.7） |
| `conf≥40 且 sl_is_shielded=True` | 149 例 → **TP 25 / SL 79**（TP:SL≈0.32） |
| 非有限 entry/tp/sl | 0 次（NaN 洞为潜在风险，非已发生） |

**关键结论**：
1. 当前系统成交口径**净亏损**（TP 21% vs SL 45%），支持整体重构必要性。
2. **"SL 锚定于结构后方"（shield）启发式在当前数据上与盈利负相关**——未屏蔽组 TP:SL≈1.7，屏蔽组 ≈0.32。→ Phase 0 **不硬拦屏蔽**；此发现归档为 Phase 1 重点：要么 shield 规则过度拉宽止损，要么 `structural_armor_verification` 符号约定有 bug（待 P0-2 单一真相源收敛后复核）。

---

## 2. 目标架构（North Star）

```
metrics → observer(确定性) → 单一 regime/state 模块（唯一真相源）
   │
   ├─→ LLM 一次分类（JSON mode，无工具，无自由文本坐标）
   │      direction ∈ {BULLISH, BEARISH, NEUTRAL}
   │      template ∈ {momentum, pullback, dle_mean_reversion, sweep_and_fade,
   │                  liquidity_hunt, hit_and_run}
   │      (可选) anchor 偏好 ∈ {poc, vah, val, nearest_hvn, liquidation_cluster}
   │
   ├─→ Python 确定性几何计算：entry / tp / sl / RR ← 模板 + 锚点 + ATR + 硬约束
   │
   ├─→ Python 打分（3-5 个正交可解释因子）+ 确定性否决链（硬拦截，不交 LLM）
   │
   └─→ sniper gate（保留骨架，修正正交性）→ executor/guardian（保留）
```

**核心一句话**：LLM 的输出空间从"自由 JSON + 浮点坐标 + 自由文本"坍缩成一个枚举；一切数字由 Python 算，一切否决由 Python 执行。

---

## 3. 关键设计决策

### 3.1 LLM 输出空间收缩（最核心）

| 项 | 现状 | 目标 |
|---|---|---|
| direction | 自由文本 + enum 校验 | 严格 enum |
| entry/tp/sl | LLM 自由浮点 | **Python 计算，LLM 不产出** |
| 策略选择 | 自由文本描述 | 6 选 1 模板 enum |
| reasoning_chain | 自由长文 | 短结构化字段（可选） |
| 工具调用 | calculate_trade_geometry（易被模拟） | **删除**，改 Python 直接算 |

### 3.2 单一真相源

新建一个 `state.py`（或并入现有 `regime_states.py`），所有 `IS_* / HAS_*` 只在这里算一次；`math_fact_checker`、`confidence`、prompt 注入全部引用它。删除 critic 内联重算与 confidence 内联重算。

### 3.3 "3 个正交维度"映射（回应 operator 的直觉）

不是"减到 2-3 条规则"，而是 **3 个正交维度各留 1 个判据 + 1 个硬约束**：

| 维度 | 唯一判据 | 取代现在的一堆 |
|---|---|---|
| FLOW | `cvd_intensity_ratio` 符号 + 强度 | momentum / large_trade / absorption / divergence 四选一 |
| STRUCTURE | 距最近有效锚点的 ATR | entry-distance / trap / void / anchor 一堆 |
| ENERGY | 波动 + 趋势合成的单一 regime | expanding / chaos / squeeze / trend_strong 交叉组合 |

硬约束（非投票，直接硬拦截）：RR 下限 + ORDER_PHYSICS + 有限性检查。

> gate 数据已证明：方向塌缩到 `sign(cvd)`，所以**正交性才是奇效来源，不是条件数量**。

### 3.4 VP 保留，20/80 留到 Phase 3

VP 是确定性数学、可用；问题在 LLM 解释 VP。本轮保留 VP 作数据、让 Python 决定结构。"20/80 简化价值区"作为 Phase 3 离线 A/B 候选，用回放对比 fill_rate / MAE / win rate。

### 3.5 Evolver 本轮不动

见 §0。Phase 1 重写 prompt 结构后，未来重启进化前必须补：key 白名单、备份/回滚、最小样本硬 gate、unknown 计入拒绝。

---

## 4. 分阶段计划

### Phase 0 —— 止血（零交易行为变化）

目标：消灭确定性层的错误，收敛状态计算，把 math check 变成硬执法。**不改变任何交易行为**。

**P0-1 修 6 个数据缺失炸弹**
- LS 缺失 → 明确 `None`（状态判 False），不再写 `0.0`。
- `poc is None` → `is_justified_surrender` 置 `None`（不可判定），不白拿 bonus。
- ATR 缺失 → 两条判定都置 `None`，不静默给结论。
- regime 哨兵 `-1.0` → 状态层显式识别并全置 False。
- `IS_STRUCTURAL_TRAP` → 修正 `vacuum_score` 比较方向。
- `FAILURE` ↔ `LOGIC_FAILURE` 键名统一。

**P0-2 单一真相源**
- 新建统一 state 计算，删除 `regime_states` critic 内联重算 + `confidence_calculator` 内联重算 + `math_fact_checker` 内联重算。

**P0-3 math check 从"建议"变"执行"**
- `rr_invalid` / `non-finite` / `unshielded` → 在 `_finalize_and_sanitize` 硬拦截（直接 NEUTRAL 或拒绝），不交 Critic LLM。
- 非有限坐标在进入 confidence 之前就返回 0（堵住 NaN→100 的洞）。

**P0-4 清理死代码与口径不一（可选，低风险）**
- `squeeze` 恒 NEUTRAL 权重、`CROSS_CORRELATIONS` 空映射、`cooldown_active`、`calculate_opportunity_cost`、`liq_legacy_*` 等，逐条确认后删。

**验证**：现有测试 `tests/` 全绿 + 手工跑一次 `python run_session.py --symbol BTC` 确认输出 schema 不变。

### Phase 1 —— 权威倒置（核心重构，奇效所在）

**P1-1 新 Session prompt = 迷你分类器**
- 重写 `config/prompts/session.md`：输出严格 enum（direction + template + 可选 anchor），JSON mode，删工具、自由坐标、19 repair tag。
- 删 `MathTools` 工具调用链（`calculate_trade_geometry` 等），不再需要"模拟工具调用"的 hack（`base_agent._extract_simulated_tool_calls`）。

**P1-2 新建确定性 geometry builder**
- 新增模块（如 `src/analyzer/geometry_builder.py`）：6 个模板各一段确定性公式，输入 template + 锚点 + ATR + 当前价 + 约束，输出 entry/tp/sl/RR。
- ORDER_PHYSICS、RR 下限、`max_entry_distance_atr`、`structural_buffer_atr` 在这里硬编码执行。

**P1-3 Critic 确定性化**
- 删 `config/prompts/critic.md` 的 18 code 表，替换为 Python 的 3-5 个正交否决（FLOW / STRUCTURE / ENERGY + 硬约束），全部确定性。
- Critic 不再作为自由文本 veto，改为（可选）一次极小枚举复核。

**P1-4 砍 LLM 调用次数**
- 从"2 round × (planning + critic) + synthesis"（最多 5 次自由文本）降到 **1 次分类 + 可选 1 次复核**。
- `DebateLoop` 相应简化或移除。

**验证**：用历史 session JSON 回放，对比新老 flow 在相同 observation 下的方向/模板/几何是否一致、且新几何满足全部硬约束。

### Phase 2 —— 打分与闸门

- 13 维 confidence → 3-5 因子可解释分数，用审计历史回放标定门槛（而非拍脑袋 40）。
- gate 正交化：用 `independent_sources` 替代计数闸门；修 `squeeze` 权重、`|cvd|` 三阈值口径、emergency 越级。
- 补 gate FAIL 日志（当前 gate 被拦时不落日志，无法离线测量）。

### Phase 3 —— 策略 A/B（含 VP vs 20/80）

- 建/复用离线回放 harness，对 VP 现状 vs 20/80 简化价值区做 A/B，看 fill_rate / MAE / win rate。
- 参数优化（用户未来"慢慢优化参数"的入口）。

---

## 5. 删除 vs 保留清单

**会删（Phase 0/1）**
- Critic 18 code 表 + Session 19 repair tag。
- 多轮自由文本 debate 与 synthesis 的 5 次自由文本链。
- 13 维 confidence 黑盒（Phase 2 换成 3-5 因子）。
- 3 处内联重复的状态计算。
- 上述死代码清单。

**会保留**
- `MarginOrderExecutor` / Guardian / breakeven / exit ladder（系统最稳的部分）。
- `MarketObserver` 数据采集。
- sniper gate 骨架（修正正交性后保留）。
- 确定性审计底座（TP/SL 命中、MAE/MFE、滑点）。
- Evolver（本轮不动，未来加护栏后重启）。

---

## 6. 验证与回滚策略

- **每个 Phase 独立验证**：跑 `tests/` 全绿；用历史 session JSON 做离线回放对比（关键：回放不依赖 LLM 网络，只验证确定性层 + schema）。
- **gate 改动**：用 `scripts/sniper_gate_replay.py` 做反事实对比（wake 数 / MFE / MAE / 期望）。
- **回滚**：每个 Phase 前打 git tag；改动集中在独立文件/独立 commit，可逐条 revert。
- **策略 A/B**：Phase 3 引入对比 harness，数据说话，不预设结论。

---

## 7. 风险与待决问题

1. **Phase 1 会改变最终交易坐标的生成方式**，需要一次"影子期"（旧 flow 与新 flow 并行、只记录不下单）对比，确认几何合理再切换真仓。——待定 shadow 时长与对比指标。
2. **anchor 偏好枚举**是否真要开放给 LLM，还是干脆全由 Python 选（更稳但灵活性低）。——倾向 Python 全选，LLM 只定方向 + 模板。
3. **`reasoning_chain` / `critic_impact` 等文本字段**是否保留（用于审计可读性），还是彻底砍掉换结构化字段。——倾向保留极短结构化 summary。
4. **Phase 3 的 20/80 具体定义**（percentile 价值区 vs 其他）需在进入 Phase 3 前再对齐。

---

*本方案为执行蓝本；逐 Phase 实施前，operator 确认该 Phase 的精确改动边界（file:line 清单）后再动手。*
