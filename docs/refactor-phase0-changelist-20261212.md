# Phase 0 精确改动清单（止血 · 零交易行为变化）

- **日期**：2026-12-12
- **状态**：**已实施完成**（operator 于 2026-12-12 确认「开工 Phase 0」）。
- **目标**：消灭确定性层错误、收敛状态计算、把 math check 变成硬执法。**不改变任何交易行为**。
- **前置文档**：[refactor-stability-plan-20261212.md](refactor-stability-plan-20261212.md)

> 说明：以下 file:line 均按当前工作区核实。每条含「现状 → 目标 → 验证」。

## 执行结果（2026-12-12）

- 基线（改前）：`569 passed`；改后：`577 passed`（净增 9 条 P0 回归测试、净删 1 条随死代码移除的旧测试）。
- 回滚锚点：git tag `p0-pre`（改前状态）。
- 提交（按实施顺序）：
  1. `509f66d9` P0-2 单一真相源
  2. `6dd4977b` P0-1 六个炸弹
  3. `bd965dea` P0-3 math 硬执法 + 9 条回归测试
  4. `19071080` P0-4 死代码清理（部分）
- **P0-4 有意保留**（非零引用，不强删）：`VolumeProfileAnalyzer.analyze()`（被集成测试引用）、`wick_skew_regime`（被测试断言）、`liq_legacy_*`（构造面大，留待后续清理）。
- 行为验证（超越单测）：缺 LS → 两 imbalance 均 False；真实 0.0 → Short 仍 True；regime 哨兵 → 三状态均 False；深真空 LVN → trap True；`LOGIC_FAILURE` 正确计数；缺 POC/ATR → verdict None；NaN/Inf → confidence 0 且 math `blocking=True`。
- **历史回放验证（2026-12-12）**：把 238 份生产 audit 的 observation/outcome 重新喂给新代码——
  - **0 崩溃**（238/238）。
  - 新旧 `forensic_verdict` 差异 **0 条**：证明在正常（有 LS、非哨兵、POC/ATR 齐全）数据上，P0-1 不改变任何语义，修复只落在缺失/异常边界。
  - 历史状态触发计数：`IS_SQUEEZING` 23、`IS_TREND_STRONG` 117、`HAS_RETAIL_SHORT_IMBALANCE` 27（均为旧数据里真实存在的数值，未因 None 语义而误伤）。

---

## P0-1 修六个数据缺失炸弹

### P0-1a　LS 数据缺失被当 `0.0` → 假"散户做空"

- **位置**：`src/analyzer/market_observer.py:602-603`
- **现状**：`"ls_ratio_micro": raw.micro_ls[0].long_short_ratio if raw.micro_ls else 0.0`
- **下游误判**：`src/analyzer/regime_states.py:104-105`（`ls_micro < 0.6 → HAS_RETAIL_SHORT_IMBALANCE=True`）、`:211`（`HAS_BULL_SENTIMENT`）。
- **目标**：缺失时写 `None`（语义 = unknown，不是 0）。引入统一约定：缺失 → `None` → 所有读取点用 `math.isnan` 或 `is None` 判"未知"，相关状态一律置 `False`。
- **需同步清扫的读取点**：`regime_states.py:86`、`:176`、`confidence_calculator.py:508`，以及 sniper 侧对 `ls_ratio_micro` 的读取（`trigger.py` positioning_extreme 路径）。
- **验证**：`tests/` 全绿 + 构造缺失 LS 的 observation 单测，断言不产生 `HAS_RETAIL_SHORT_IMBALANCE`。

### P0-1b　`poc is None` → 投降恒"合理"

- **位置**：`src/analyzer/audit_assembler.py:288-313`
- **现状**：`has_structural_data = topography.get("poc") is not None`；缺 POC 时 `is_justified = True` 短路，**不检查任何价格移动**。
- **目标**：缺 POC → `is_justified_surrender = None`（不可判定），不白拿 `smart_surrender_bonus`。
- **兼容性**：`fitness_evaluator.py:167` 用 `is True` 判断，`None` 天然不触发 bonus，安全。
- **验证**：缺 POC 的 session 单测，断言 verdict 为 None 且 fitness 不加成。

### P0-1c　ATR 缺失 → 双向错误（投降恒合理 + 灾难恒不触发）

- **位置**：`src/analyzer/audit_assembler.py:102`（`window_volatility_intensity_atr=0`）、`:131`（`max_favorable_runup_atr=0`）、`:310`、`:323`
- **现状**：`max_atr <= 0` 时，一条判定恒豁免、另一条恒不触发。
- **目标**：`max_atr <= 0` → 两条 verdict 均置 `None`（不可判定）。
- **验证**：ATR 缺失单测，断言两条 verdict 均为 None。

### P0-1d　regime 哨兵 `-1.0` 未被识别 → 假"强趋势"

- **位置**：`src/analyzer/market_regime.py:144-148`（返回 `-1.0` 哨兵）vs `src/analyzer/regime_states.py:89-99`（直接比较）
- **现状**：`-1.0 < 1.0 → IS_SQUEEZING=True`、`abs(-1.0) >= 0.2 → IS_TREND=True`、`> 0.4 → IS_TREND_STRONG=True`。
- **目标**：状态层显式识别哨兵（如 `trend_intensity <= -0.5` 判"无数据"），所有 regime 状态置 `False`，并输出一个 `HAS_REGIME_DATA=False` 标志供上层感知。
- **验证**：构造 `-1.0` regime 单测，断言不产生假趋势。

### P0-1e　`IS_STRUCTURAL_TRAP` 语义倒置

- **位置**：`src/analyzer/regime_states.py:264-265` vs `src/analyzer/volume_profile.py:204`
- **现状**：LVN `vacuum_score = vols[i]/max_v`（越低越空），但判定用 `vacuum > vacuum_risk_score(0.3)`，与注释（`strategy_config.yaml:113-114`"liquidity non-existent"）相反。
- **目标**：二选一并全局对齐——(a) 判定改 `< vacuum_risk_score`；或 (b) `vacuum_score` 重定义为 `1 - vols[i]/max_v`（越高越空）。推荐 (a)，改动最小。
- **验证**：构造深真空 LVN 单测，断言 `IS_STRUCTURAL_TRAP` 正确触发。

### P0-1f　`FAILURE` vs `LOGIC_FAILURE` 键名不一致

- **位置**：`src/utils/math_utils.py:423`（返回 `"LOGIC_FAILURE"`）vs `src/analyzer/regime_states.py:445`（字典键 `"FAILURE"`）
- **现状**：`if tier in distribution` 永远匹配不上 → Evolver 收到"0 失败样本"。
- **目标**：统一为单一 token（建议 `"FAILURE"`），并同步 `fitness_evaluator.py:142`（`mae_tier == "LOGIC_FAILURE"`）与 `evolver.md:46` 的 `TIER_FAILURE` 语义。
- **验证**：MAE 超阈值单测，断言 distribution 正确计数。

---

## P0-2　单一真相源（收敛状态计算）

- **目标**：所有 `IS_* / HAS_*` 状态只在一处计算，其余全部引用。
- **改动**：
  1. 以 `src/analyzer/regime_states.py` 的 `compute_shared_regime_states` 为唯一入口（或抽到新 `state.py`）。
  2. 删除三处内联重算：
     - `src/analyzer/regime_states.py:182-216`（critic 内联重算 shared 状态）
     - `src/analyzer/confidence_calculator.py:149-152`（confidence 内联重算）
     - `src/analyzer/math_fact_checker.py:86-97`（`is_trending / is_chaos` 内联）
  3. 统一比较符（`> strong` vs `>= threshold` 二选一，建议全用与 config 语义一致的 `>`）。
- **验证**：全量单测 + 同一 observation 下 `precomputed_*` 与内部评分用同一状态。

---

## P0-3　math check 从"建议"变"执行"

- **位置**：`src/analyzer/math_fact_checker.py` + `src/agent/binary_star_orchestrator.py:498-520`（`_finalize_and_sanitize`）
- **现状**：`verify()` 只返回布尔；非有限坐标得 `VERIFICATION_FAILURE` 后仍可流入 confidence 并可能算出 100 分。
- **目标**（已用 238 份历史 audit 实测校准，见下）：
  1. `verify()` 返回一个明确的 `blocking: bool`，**仅** `non-finite` / 关键字段缺失 → blocking。
  2. `_finalize_and_sanitize` 在调用 `compute_confidence` 之前，若 `blocking` → 强制 `NEUTRAL`（或直接丢弃方向）。
  3. 防御纵深：`confidence_calculator.compute_confidence` 对非有限 entry/sl/tp 提前返回 `0.0`（堵住 NaN→100 的洞）。
  4. **`rr_is_valid == False` 不需要额外硬拦截**——历史 238 份 audit 里 `conf≥40 且 rr_valid=False` 的实例为 **0**（`compute_confidence` 已在 `rr_is_valid is False` 时返回 0，现有链路已生效）。
  5. **`sl_is_shielded == False` 绝不硬拦截**（撤销原草案第 4 条）：历史数据显示"未屏蔽"组反而更优（见下），硬拦截会砍掉表现更好的一半。
- **历史实证（238 份 audit，全为方向性决策）**：
  - 整体：TP 50（21%）/ SL 106（45%）/ NEITHER 82（34%）→ 成交口径净亏损。
  - `conf≥40 且 sl_is_shielded=False`（60 例）：**TP 19 / SL 11**（TP:SL ≈ 1.7）。
  - `conf≥40 且 sl_is_shielded=True`（149 例）：**TP 25 / SL 79**（TP:SL ≈ 0.32）。
  - 即"SL 锚定于结构后方"这一 shield 启发式，在当前数据上**与盈利负相关**。→ P0-3 不硬拦屏蔽；此发现另归档为 Phase 1 重点（shield 规则可能过度拉宽止损，或 `structural_armor_verification` 符号约定有 bug，待 P0-2 单一真相源收敛后复核）。
  - 非有限坐标历史出现 **0 次**（NaN 洞是潜在风险，非已发生事故）。
- **验证**：非有限坐标 / 关键字段缺失两种单测，断言最终 decision 为 NEUTRAL 或 confidence=0。

---

## P0-4　死代码清理（低风险，逐条确认后删）

仅删**非 gate、非交易路径**的死代码；gate 相关（squeeze 权重、`CROSS_CORRELATIONS`、`cooldown_active`）**留到 Phase 2**（动 gate 属行为变化）。

- `src/utils/math_utils.py:388-406` `calculate_opportunity_cost`（全项目无调用）。
- `src/analyzer/volume_profile.py:25-31` `VolumeNode` dataclass（从未实例化）。
- `src/analyzer/volume_profile.py:59` `typical_price` 列（计算后未用）。
- `src/analyzer/volume_profile.py:22` `ranging_width_atr` 字段（无人读）。
- `src/analyzer/volume_profile.py:243-264` `VolumeProfileAnalyzer.analyze()`（无调用方）。
- `src/analyzer/chart_generator.py:42-44` `liq_legacy_*` 三值（渲染逻辑不读）。
- `src/analyzer/market_regime.py:91-96` `wick_skew_regime` 输出（无 Python 消费方，确认后删或保留为文档）。

> 每删一项前 grep 确认零引用；删后跑全量测试。

---

## 验证与回滚

- **基线（2026-12-12 已实测）**：`python3 -m pytest tests/ -q` → **569 passed, 1 warning（29.4s）**（miniforge3 环境）。Phase 0 实施后必须仍保持 569 全绿（另有新增回归测试）。
- **验证**：`pytest tests/ -q` 全绿；新增针对 P0-1 六个炸弹的回归单测。
- **行为不变确认**：对同一历史 session JSON 重放 `audit_session_data` 与 `execute_flow` 的确定性部分，断言输出 schema 不变（除 P0-1 明确修掉的字段语义）。
- **回滚**：实施前 `git tag p0-pre`；每项独立 commit，可逐条 revert。

---

## 实施顺序建议

P0-2（单一真相源）先做——它把状态收敛到一处，P0-1d/e 的哨兵识别和语义修正可以直接落在这一处，避免多点重复修。然后是 P0-1a/b/c/f（数据缺失语义），最后 P0-3（硬执法）与 P0-4（死代码）。

---

*本清单不触碰源码；operator 逐条确认后，按"实施顺序建议"逐项落地。*
