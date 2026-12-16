# 验证 / 校准计划（Validation & Calibration Plan）

> 状态：**计划已落盘，全部「待开工」——等用户逐项发号令（如「开工 P0-1」）后再执行**。
> 创建：2026-12-16 12:14 NZ · 适用：当前 backtest 根（BTCUSDT / XAUTUSDT，28 天 1409 ts，30m 网格）。
> 相关：[evolution-design.md](evolution-design.md)「进化边界」、[backtest-sop.md](backtest-sop.md)、[operations.md](operations.md)。

## 0. 为什么先暂停实盘、做这套验证

1. **刷新后两个 symbol 都是负期望**（见 §1 快照）；XAUT 的 ACCEPTED 是「相对旧基线 −25.69R 少亏到 −5.94R」，不是赚钱；test 只有 3 笔 0 胜。
2. **审计口径比执行口径乐观**（P0-1 已初步量化）：审计 `TAKER_FEE=0.0004` 在 `simulate_order` 里按每边 0.04% 扣（往返 0.08%）；执行层 `taker_fee_rate: 0.001` 已确认为**每边 0.1%（往返 0.2%）**；且审计未计 `sl_slippage_buffer`（live executor 对 SL 加 buffer）、部分成交/排队。**本系统不做合约（是 Binance Spot Margin / 现货杠杆），没有永续 funding**；`funding_rate` 只作为特征/情绪输入保留，不计入 PnL（对应的真实成本是 Spot Margin 借币利息，见 §3.1）。
3. 策略平均止损仅 **0.68%（BTC）/ 0.32%（XAUT）** 价格 → 费用/滑点在 R 里占比极大；初步敏感性：按 **0.001/边**（唯一主口径，用户确认）+ SL buffer，BTC −12.88R → **−44.18R**、XAUT −5.94R → **−18.66R**（旧审计 0.0004/边 + SL buffer 为 −16.13R / −8.02R）。
4. 样本/regime 单薄（28 天；BTC test +5.46R 与 train −17.87R 反差大）；仲裁目前 0 竞争（每 ts 最多 1 单，无 ≥2 单的 ts）。
5. 因此：**先校准「尺子」+ 归因亏损来源 + 验证 read/feature 增量，再决定是否/如何进化、是否上 dry-run/小仓**；避免在乐观口径/噪声上继续调参或投入昂贵的上层重读。

## 1. 当前快照（2026-12-16 12:14 NZ，已完成 XAUT 刷新后）

**XAUTUSDT**（已 apply 并刷新）：`up_to_date=True`，`stale={strategy:0, read:0, distill:0}`，decisions 1409，audit 40/40 resolved；hash：`vp_trend=6cdd8b47b746`，`exit=4f4a79398e06`；override：`min_rr 1.3`、`structural_buffer_atr 2.0`、exit `breakeven 1.5 / trail.start 1.0 / trail.distance 1.5`。
- `vp_trend`：39 orders / 22 fills（train 19 fills **−3.70R**；test 3 fills **−3.64R**；合计 **−7.34R**；胜 5/22 ≈ 23%；SL 20、TP 3）。
- `vp_range`：1 fill +1.40R（train；test 0）→ **忽略级**（数据不足/验收退化）。
- 合计：23 fills **−5.94R**（≈ −0.26R/笔；test 3 笔 0 胜）。

**BTCUSDT**（未 apply，保持原样）：`up_to_date=True`，`stale=0`，audit 222/222；hash：`vp_trend=102f9534a178`，`exit=c19b59950c1b`。
- `vp_trend`：219 orders / 123 fills（train 84 fills **−17.87R**；test 39 fills **+5.46R**；合计 −12.40R；胜 39/123 ≈ 32%；SL 102、TP 24）。
- `vp_range`：3 fills −0.48R。
- 合计：126 fills **−12.88R**（≈ −0.10R/笔；SL 102/126 = 81%）。

**其它已确认**：
- `taker_fee_rate: 0.001`（每边 0.1%）**正确且为唯一主口径**（用户确认：不再考虑其他费率档）；审计 `TAKER_FEE=0.0004/边` 与之不一致（待 P0-1 评估、P0-4 定稿）。
- 执行 `sl_slippage_buffer`：BTC 10.0 / XAUT 1.0（价格单位）；audit 未用。
- 全为限价单（market entry = 0）；**不做合约 → 无 funding**；审计未计 `sl_slippage_buffer`/排队/部分成交/Spot Margin 借币利息。
- 仲裁：BTC/XAUT 均 **0 个 ts 有 ≥2 单** → 仲裁规则当前无影响（离线仲裁对比暂不做）。
- 旧数据：read/feature/decision/audit 内容寻址；改上层只会变「旧版本」，不删除；回滚注意见 §5。
- 配置注释清理已完成，数据 key 全部未变（strategy/exit/distill/visual/prompt/system_version 均同）。
- live 路径：`dry_run=True` 为默认（不碰交易所）；ops 明确「live 路径尚未在真实交易所验证过——先 dry-run 跑通，再切 live 并盯首单」。

## 2. 待验证假设（按优先级）

| # | 假设 | 验证项 |
|---|---|---|
| H1 | 审计成本/成交口径乐观，吃掉全部（甚至更多）边缘 | P0-1 |
| H2 | 高 SL 率（81%/87%）+ 极窄止损（0.68%/0.32%）→ 多数亏损是「止损太紧被噪声扫」，不是读错方向 | P0-2 |
| H3 | 28 天单段/regime 偏置；BTC test +5.46R 可能是偶然 | P0-2（多折/regime） |
| H4 | LLM read 可能是噪声/无增量；feature 本身可能无稳定信号 | P0-3、P1-1 |
| H5 | 策略逻辑/入场条件/参数过拟合（train 与 test 反向） | P0-2、更多数据（P4-1） |
| H6 | dry-run/真实执行与回测差异（滑点、延迟、部分成交、funding） | P2-1、P3-1 |

## 3. 分阶段计划（逐项开工；见 §6 工作方式）

### Phase 0 — 只读 / 0 LLM（先做；不改数据、不改配置、不 bump 版本）

**P0 需要改什么（先看这里）**
- **P0-1 / P0-2 / P0-3：不需要修改任何代码/配置/数据**——只写只读分析脚本 + 报告（不改 audit key、不重算、不写数据根）。
- **P0-4 是 P0 里唯一的「修改项」**（条件项，需用户明确确认后才做）：
  1. **审计费率**：`src/stages/audit.py` 的 `TAKER_FEE=0.0004`（在 `simulate_order` 里按**每边** 0.04% 扣）对齐执行层 `execution.yaml → taker_fee_rate: 0.001`（**每边 0.1%，已确认**）；建议 audit 直接读 config（单一来源），并核对 `guardian_adapter.py` 默认 0.0004 是否同步。
  2. **SL 滑点缓冲**：audit 计入 `sl_slippage_buffer`（`config/symbols/<SYM>.yaml`；live `executor.py` 已用，backtest/audit 目前没用）。
  3. **不计 funding**（不做合约）；**Spot Margin 借币利息暂不计**（见 §3.1）：P0-4 只做「fee 0.001/边 + SL buffer」。若以后杠杆/借币成为常态，再在 P4-5 增加「借币利息」模型（需账户实际借币/小时利率）。
  4. **可选**：更保守的 TP/限价成交假设、市价滑点（当前全限价单，影响小）。
  5. **版本/防缓存**：改审计口径必须 **bump `AUDIT_VERSION`**；更稳的做法是把 fee/slippage 等参数 hash 也纳入 `audit_key`（否则以后改这些参数又会静默复用旧 audit）。
  6. **重算 & 下游**：改后重算 audit（0 LLM；reads/decisions 不动；旧 audits 保留成旧版本）；更新测试/文档；Evolution 的 baseline/chosen、报告、`/api/patches` 需按新 audit 重新评估。
  7. **建议顺序**：先 **P0-1（只读，直接按 0.001/边 + SL buffer 算影响）** → 再 P0-2/P0-3 → 口径一次性定稿（P0-4）→ 重算 audit → 用新口径复核 P0-2 结论。**不要先改口径再跑 P0-1**：P0-1 不改任何东西就能给出答案，且口径细节（SL buffer 如何应用、是否计 funding、是否进 audit key）一次想清楚再改，避免反复 bump/重算。

- [x] **P0-1 成本/口径校准与敏感性**（已完成 2026-12-16 · 报告 [notes/validation-p0-1-costs.md](notes/validation-p0-1-costs.md) · 脚本 `scripts/validate_costs.py`，只读）
  - 输入：当前 decisions/audits（BTC/XAUT）、risk/SL buffer、费率口径 = **0.001/边（唯一主口径；不再列其他档位）**，只把旧审计 0.0004/边 作为「改前/改后差」对照。**不估 funding**（不做合约，见 §3.1）。
  - 输出：每 symbol/配置：gross R、审计费用、按 0.001/边费用差、SL buffer 差、成本后 net R、avg/trade、胜率、expectancy、SL/TP 占比；按 fold 拆分；结论：是否存在成本后正期望配置；建议审计口径。
  - 交付：只读脚本（如 `scripts/validate_costs.py`，写盘仅报告 md/控制台）+ 报告；**不改 config/code；若确认要改审计口径 → P0-4**。
  - 通过/否决：无需通过与否；产出「口径定稿建议 + 成本后结论」。
  - **P0-1 结果摘要（2026-12-16）**：重放校验 mismatches=0（旧口径完全复现磁盘 audit）。
    - BTC：audit −12.88R → fee 0.001/边 **−45.63R** → +SL buffer **−48.94R**；零费率+SL buffer 仅 **+2.18R**（毛 +5.28R）；打平每边费率 ≈ **0.005%**（实际 0.1%）；fee 成本 18.70R→46.76R。
    - XAUT：audit −5.94R → **−17.05R** → **−19.00R**；零费率+SL buffer **+0.31R**（毛 +2.07R）；打平每边费率 ≈ **0.002%**；fee 成本 7.09R→17.73R。
    - 成本结构：fee_R=2·fee·entry/risk；avg risk 0.68%/0.32% → taker 0.1%/边 ≈ 0.37R/0.77R 每笔；SL buffer ≈ −0.03/−0.08R 每笔。**毛 edge（~+0.02～+0.09R/笔）远小于成本 → 不是降费/微调能救；必须提高单笔毛 edge、降换手、放宽 risk 或换策略/数据/周期。**
    - 分折：BTC audit F1/F2/F3 = −13.76/−3.27/+4.15R → 主口径 −23.69/−21.67/−3.58R（全负）；XAUT audit +1.26/−2.46/−4.74R → 主口径 −1.91/−5.25/−11.83R。70/30：BTC audit train −17.03/test +4.15 → 主口径 −45.37/−3.58；XAUT audit −1.20/−4.74 → 主口径 −7.17/−11.83。
    - 详见报告；**尚未改审计口径/代码/数据**。下一步：P0-2（读错方向 vs 止损被扫 + 多折/regime）→ P0-3 → 再议 P0-4 与进化目标/方案调整。

- [x] **P0-2 Walk-forward / 多折 + 亏损归因：「读错方向 vs 止损太紧被扫」**（已完成 2026-12-16 · 报告 [notes/validation-p0-2-attribution.md](notes/validation-p0-2-attribution.md) · 脚本 `scripts/validate_attribution.py`，只读）
  - 多折：28 天切 3 个连续折（+ 可选 rolling/4 折）；逐折：fills、胜率、total R、avg R、成本后 R；重点看 BTC test +5.46R 是否只在某一折、XAUT −5.94R 是否各折一致。
  - Regime 拆分：用 features/regime 标志或 read.macro（趋势/震荡/波动高低）分组；按方向（LONG/SHORT）、按策略拆分。
  - **读错方向 vs 止损太紧**（核心）：
    - 方向正确率：chosen 方向 vs 入场后 future return（如 next 4/8/16 根 macro/micro bar 的 MFE/MAE）；`read.macro` vs 实际 regime/走势；HOLD/无单是否错过行情。
    - **止损太紧被扫**：SL 交易的 MFE 分布（SL 前最大有利偏移 ≥0.5R/≥1R 占比）；SL 后价格是否在剩余 forward 窗口内回到原 TP（「扫损后反弹」占比）；SL 距离/价格 vs ATR 与 MFE；breakeven/trailing 是否导致提前 SL；对比不同 risk 宽度（如把 SL 放宽到 1.5×/2× 的近似反事实，只读估算）。
    - 输出：亏损来源占比与结论（哪一类主导）；候选改进方向（更宽 SL/更低频/更高 min_rr/exit 调整/换周期），**只给建议，不改配置**。
  - 交付：只读脚本 + 报告（含分折/分 regime/方向/策略表 + 图形可选）。
  - **P0-2 结果摘要（2026-12-16，audit→live 主口径）**：
    - **BTC**：closed 126（TP 24/SL 102，no_fill 96）；SL = 初始 27 / moved 75 / gap 0。初始 SL 中 **MFE<0.25R 15/27（55.6%）**、≥0.5R **0/27**（None≥0.75R）；`initial_dir_wrong` −17.18R(15 单)、`initial_small_profit` −13.80R(12 单)、**`moved_loss_reduced` −20.89R(48 单)**、`moved_profit_locked` +8.95R(27 单)。**SL 后 24h 内触及原 TP 68/102（66.7%）**（moved 57/75=76%、初始 11/27=40.7%）；SL 后 24h MFE≥1R 82.4%。risk/ATR 中位 1.25（<1 ATR 仅 3/126）。→ **保护性/追踪止损（breakeven/trailing）被扫是最大已实现亏损来源；初始止损并不窄，但 55.6% 初始 SL 几乎没给有利机会（方向/入场/时机无 edge）**。
    - **XAUT**：closed 23（TP 3/SL 20）；SL = 初始 10 / moved 10。初始 MFE<0.25R 4/10、≥0.5R 2/10、≥0.75R 1/10；`initial_dir_wrong` −4.91R、`initial_small_profit` −6.35R、`initial_gave_back` −1.20R、`moved_loss_reduced` −1.16R(3)、`moved_profit_locked` +3.10R(7)；SL 后 24h 回 TP 8/20（40%；moved 7/10）；risk/ATR 中位 2.0。→ 样本小，初始 SL 以方向/小幅浮盈回落为主，moved 一半（多为锁利）。
    - **方向/read**：chosen 方向正确率 BTC 48.6–52.7%、XAUT 35–47.5%；**read.macro 方向正确率 ≈50%**（BTC 49.3–52.5% orders / 50.5–51.2% all；XAUT 33–46% orders / 48.6–51.2% all）→ **当前 read 无方向性 edge（≈抛硬币）**；BTC 订单 206/222 是 TREND_DOWN（几乎全 SHORT），regime 高度集中。
    - **多折**：BTC audit F1/F2/F3 = −13.76/−3.27/+4.15R → live −23.69/−21.67/−3.58R（全负）；70/30 audit train −17.25/test +4.37 → live −45.76/−3.19。XAUT audit F1/F2/F3 = +1.26/−3.92/−3.29 → live −1.91/−10.60/−6.49；test 3 笔 0 胜。
    - **执行真实性（重要）**：live `loop.py` 单仓位状态机（pending/open 时不再接新决策），而回测/audit 对每 ts 订单独立审计。近似单仓位过滤后：BTC accepted **108/222**（跳过 114，跳过单 live R −26.76R）→ live R **−22.18R**（全订单 −48.95R）；XAUT accepted **20/40**（跳过 20，跳过单 live R −9.63R）→ live R **−9.36R**（全订单 −19.00R）。→ 仍负，但**回测/进化当前多算约一倍订单与费用**；应在评估口径里模拟单仓位或过滤重叠订单。
    - 结论：**不是「读错方向」单一问题，也不是「初始止损太窄」**；主要是 (a) read/方向 ≈50% 无 edge；(b) breakeven/trailing 保护性止损过早（BTC moved 占 SL 73.5%、76% 之后 24h 内回 TP）；(c) 费用结构（P0-1）；(d) 回测未模拟单仓位（多算机会/费用）。→ 进化方案应先改**评估口径/目标/门禁**（cost-aware + 单仓位 + 多折），再调 exit/策略参数；read/distill 暂不值得投入。

- [x] **P0-3 特征/规则基线（可选，0 LLM）**（已完成 2026-12-16 · 报告 [notes/validation-p0-3-rule-baseline.md](notes/validation-p0-3-rule-baseline.md) · 脚本 `scripts/validate_rule_baseline.py`，只读）
  - 用现有 features 的简单规则（如 EMA 排列/趋势强度、TREND/RANGE 标志、ATR）构造无 LLM-read 的基线策略（或直接规则），在相同 ts、相同成本口径下评估。
  - 对比当前 LLM-read 决策：fills、胜率、gross/net R、成本后 R、方向正确率。
  - 结论：① LLM read 相对规则基线是否有增量；② features 本身是否含可交易信号；③ 若规则≈或>LLM read，先修成本/策略，不急着优化 read。
  - **P0-3 结果摘要（2026-12-16；同 ts/策略/exit/成本；audit → live 主口径）**：
    - **BTC**：规则 `rule_momentum` 112 orders/57 closed → audit **−2.13R**、live **−18.47R**；`rule_macro_only` 330/155 → −22.51/−69.84；LLM 现状 222/126 → −12.88/−48.95。方向正确率（2h/8h）：rule_momentum 50.0%/65.2%、rule_macro_only 60.0%/60.3%、**LLM 48.6%/52.7%**；规则 macro 与 LLM macro 完全一致 71.8%、趋势方向一致 92.3%、micro 方向一致 63.4%。→ **BTC 上简单规则（macro 方向 + micro 动量过滤）比 LLM read 少亏/更优；LLM read 无方向增量；纯 macro 规则方向 60% 但换手太大被成本吃死**。
    - **XAUT**：rule_momentum 26/17 → audit −18.64/live −63.38；rule_macro_only 92/59 → −49.02/−153.20；LLM 现状 40/23 → −5.94/−19.00。方向正确率（2h/8h）：rule_momentum 38.5%/53.8%、rule_macro_only 40.2%/33.7%、LLM 37.5%/35.0%。→ XAUT 样本小（23 filled），LLM 选单更少、净亏更小，但方向准确率与规则接近；不能证明 read 有显著增量。
    - **结论**：① LLM read 相对 features 简单规则**没有稳定方向性增量**（BTC 规则更优；XAUT 小样本 LLM 少亏但方向≈随机）；② features 本身存在弱方向信号（BTC macro 60% 2h），但**不足以覆盖成本**；③ 先改评估口径/成本/exit/策略结构，**暂不投入 read/prompt/model 或 distill 重读**；rule-read 可作为 0-LLM 对照/候选（需更多数据再定）。

- [x] **P0-4（用户已批准）审计口径定稿 & 重算**（已完成 2026-12-16；0 LLM；旧 audits 保留）
  - 定稿 TAKER_FEE（0.001/边）、SL slippage buffer、是否计 funding/TP/成交假设；改代码/常量 → **bump `AUDIT_VERSION`** → 重算 audit（0 LLM）；旧 audits 保留为旧版本；read/decision 不动。需用户明确确认后执行。
  - **P0-4 完成（2026-12-16，用户批准）**：
    - 成本口径：`taker_fee_rate` 从 `execution.yaml` 单一来源读取（0.001/边，`2*fee*entry/risk`）；`sl_slippage_buffer` 从 `config/symbols/<SYM>.yaml` 读（BTC 10.0 / XAUT 1.0），`simulate_order` 对 SL 成交价再差 buffer（含 gap、partial 剩余 qty；不改变触发时点）；无 funding；借币利息暂不计。
    - key/版本：**`AUDIT_VERSION` 1→2**；`audit_key = H("audit", decision_key, exit_policy_hash, audit_params_hash(symbol), AUDIT_VERSION)`（fee/SL buffer 进 key，改参数自动换 key）；保留 `keys.legacy_audit_key()` 读 v1 旧 audit；`audit` payload 增加 `cost_model`。`patch.py` 评估（baseline 现算 + candidate 重放）同步用 v2 fee/buffer，并修复 baseline/audit_keys 未按 symbol 取 exit hash/params 的旧 bug；`query.py` 审计读取按 symbol。
    - **重算结果**：BTC 222 orders（126 closed：TP21/SL105/no_fill96）**v2 total R = −48.94R**；XAUT 40 orders（23 closed：TP2/SL21/no_fill17）**−19.00R**；与 P0-1 `fee_live_plus_slbuf` 场景完全一致（−48.94 / −19.00）。旧 audits 保留（P0-1/0-2/0-3 脚本用 legacy key 仍可复现旧报告：mismatches=0）。read/decision/feature 完全未动（0 LLM）。
    - tests：更新 mock 期望值/audit key 断言；**329 passed**。`build_mock` 与 live mock 同步 v2（live 在 audit 基础上再加额外不利滑点）。
    - 注意：当前已 apply 的 XAUT 配置**未改**；在新口径下它是 −19.00R（旧口径 −5.94R）→ 旧「ACCEPTED」不再成立；旧 patch 报告保留为旧口径历史，不应据旧报告继续 apply/上线。
    - 下一项（已批准，待实施）：**P0-5 评估层 v2**（单仓位 accepted 过滤 + 3 折/70-30 + net R fitness + fills/fold/breakeven 门禁 + 报告/LLM 证据/UI 字段）。

#### 3.1 不做合约 → 没有 funding；对应成本是 Spot Margin 借币利息

- 已核对：live 执行是 **Binance Spot Margin（Cross）**（`BinanceMarginClient` + `MarginOrderExecutor`；`new_margin_order(..., sideEffectType="MARGIN_BUY")` 自动借币逻辑），**不是永续/期货** → **不存在 funding 费**；`funding_rate` 派生物保留，仅作为特征/情绪输入（不参与 PnL）。
- **对应的真实成本是借币利息**：Spot Margin 做空/超出余额会自动借币（如 SHORT 卖 base、或 LONG 时 USDT 不足），按小时计息；若账户资金充足、不借币，则利息为 0。历史回测无法知道当时是否借币/借多少，所以 **audit 暂不计**；以后若杠杆/借币常态化，可在 P4-5 用「借币金额 × 小时利率 × 时长」建模（需 live 账户实际数据）。
- 费用口径因此简化为：**taker 0.001/边（唯一主口径）+ SL slippage buffer**；其余（借币利息、部分成交/排队、funding 特征）先不计。
- 参考量级（仅说明为什么先不计）：近 28 天 `funding_rate` 平均 BTC 0.0043%/8h、XAUT 0.0023%/8h，折算约 0.006–0.007R/8h；而 taker 费按 0.001/边 约 0.2–0.46R/笔——现货 margin 借币利息通常也是日级别小量（视借币额/利率），远小于费用本身；若 live 后观察到利息显著，再加。

> 2026-12-16 追加：**数据扩展估算**见 [notes/plan-data-extension.md](notes/plan-data-extension.md)（`scripts/data_extension_plan.py`，只读 0 LLM）：当前 29.4 天；**OI/LS 仅 30 天历史是补 60–90 天的关键阻塞**；前向累积 60d 新 read ~$5.6/6.5h，但 XAUT 60d 预计 test fills ~4 仍不足（90d 更稳）；回填+放宽旧 ts 派生需 bump distill_version → 60d 全读 ~$10.9/12.8h 且旧半段缺 OI/LS；历史 OI/LS 源待查；rule-read 0 LLM 为替代路径（需架构设计）。**未执行任何数据/LLM 操作。**

- [x] **P0-7 归档回填可行性 + 60d shadow rule-read（0 LLM）**（2026-12-16）：`scripts/backfill_archive.py`（Binance Vision 归档：metrics OI/LS、funding monthly、klines daily；只追加更早行；shadow 现有 window 指纹不变；不改主数据根/未花 LLM）；`scripts/eval_rule_backfill.py` + `notes/validation-rule-60d-shadow.md`：BTC 60d（2881 ts）rule-read **无候选过门禁**；base accepted −29.80R；最好 `rule:r2.0_loose2` accepted −9.30R/test +3.53/4 周窗 [−5.66,−5.63,−3.43,+5.42]/6 折前 4 折负/bootstrap P=0.108 → 28d 近门禁是近期 regime 段，60d 不成立；**kill gate 在 60d rule-read 上确认**。详见 [notes/plan-data-archive-feasibility.md](notes/plan-data-archive-feasibility.md)。下一步建议：shadow 上做 0-LLM 策略逻辑/结构实验，或按需申请一次 LLM 对照；主数据根回填待定。

- [x] **E0–E2 结构实验（BTC 60d shadow，rule-read，0 LLM）**（2026-12-16）：`scripts/shadow_experiments.py` → [exp-e0-baseline.md](notes/exp-e0-baseline.md)、[exp-e3-derived-signal.md](notes/exp-e3-derived-signal.md)、[exp-e1-structural.md](notes/exp-e1-structural.md)、[exp-e2-cycle.md](notes/exp-e2-cycle.md)：
  - E0：accepted 52 / net −29.80R；zero-fee+buffer +0.91R；gross +2.77R（+0.053R/笔）；fee −0.591R/笔；breakeven 0.003%/边 → 毛 edge≈0，费用压倒。
  - E3：OI 无信号；LS 弱负（24h Pearson −0.22 / Spearman −0.07）；funding<0 组 24h +0.25%/正 51.9%（n=337）但仅 5 单；简单过滤均不过门禁。
  - E1：10 个结构候选全负/不过门禁；最好 risk1.75x −15.92（test −0.85）；target_macro −55.13；no_market=base。
  - E2：1h −26.48（risk1.75x −14.31）；4h 仅 12/4 单（−2.38/−0.02）样本不足；周期不解决。
  - 结论：当前策略族在 60d 无成本后正期望；kill gate 停止参数/结构微调；下一步 E4 新策略逻辑/更长历史测低频（120–180d 归档，0 LLM）或暂停/重设计；不花 LLM。

### Phase 1 — 少量 LLM（预算先批；只读/shadow，不污染主产物）

> 2026-12-16 追加：在等用户拍板期间做了两项 **0-LLM 只读探索性预研**（P1-0a/b；仅用于选 v2 搜索方向，不作验收）：
- [x] **P1-0a exit 扫描**（`scripts/validate_exit_scan.py` → [notes/validation-p1-0a-exit-scan.md](notes/validation-p1-0a-exit-scan.md)）：固定当前订单只改 exit；BTC base net −48.95R → `loose_2_2_2` −27.11R（单仓位近似 −22.19→−0.83R）；`no_be_no_trail` −31.54R（−2.82）；XAUT 改善有限。
- [x] **P1-0b 风险宽度×exit 扫描**（`scripts/validate_risk_scan.py` → [notes/validation-p1-0b-risk-exit-scan.md](notes/validation-p1-0b-risk-exit-scan.md)）：固定当前 LLM read，改 vp_trend buffer/min_sl_atr/min_rr + exit；BTC `risk2.0x_loose_exit`（buffer×2=2.5、min_sl_atr 1.0、BE2/trail2/2）→ net **+9.45R**（46 closed；train +7.02/test +2.42；acc +1.39；risk 1.14%；fee_R 0.233；breakeven 0.188%/边）；XBTC `risk2.0x` −7.92R；XAUT 各组合仅 3–5 closed（test 0）→ **不足判断**。
- 结论/建议见 [evolution-v2-proposal.md](evolution-v2-proposal.md)（**待拍板**）：先改评估口径（fee 0.001/边 + SL buffer + 单仓位 + 多折 + 毛 edge 门禁）→ 再做新口径定向 exit/risk 网格 → 不过门禁则 kill 参数进化、转策略/特征/周期/数据；read/distill 暂不投。
- **未执行**：P0-4 口径改动/重算、评估/进化代码改动、LLM 调用、dry-run/实盘——均待用户确认。

- [ ] **P1-1 read 稳定性 / 一致性与规则基线对照**（预计 ~$1–3，1–2h + 跑批）
  - 抽 50–100 个 ts（覆盖 BTC/XAUT、趋势/震荡）；用相同 feature/prompt 重读（如 temp 0 或多次采样；**结果只存临时/shadow，不写主 read**）。
  - 指标：macro/micro 一致率、fallback 率、与已存 read 的一致率、与 P0-3 规则基线方向一致率、耗时/成本。
  - 通过/否决：若 read 不稳定或与规则基线无差异 → 不建议投入 read 优化；若稳定且有增量 → 可考虑 read/prompt A/B（P4-3）。

### Phase 2 — 零真金实盘验证（dry-run，1–2 周）

- [ ] **P2-1 live dry-run**（前置：P0-1/0-2/0-3 完成 + 口径定稿（P0-4 若需）+ 用户号令）
  - 用当前配置/当前数据根或独立 dry-run 根，`dry_run=True` 跑 live loop（不碰交易所；每轮实时 read/decision/模拟成交）。
  - 对照：实时 dry-run vs 回测同口径的 decisions/fills/no_fill/R、read 延迟与成本、loop 稳定性/重启恢复/日志健康、时间对齐（tz/ts）。
  - 注意：dry-run 成交仍为模拟 → 不能证明真实滑点/费率/部分成交；只验证「实时链路/延迟/read 实时质量/模拟 vs 回测一致性」。
  - 通过：链路稳定、无异常、与回测偏差在可解释范围。

### Phase 3 — 极小仓真实（0 真金→真金；仅当门禁通过 + 用户明确同意）

- [ ] **P3-1 tiny live**（最小 notional / 最小风险；关注首单与真实成交）
  - 核对：真实 fee（0.001/边是否与实际账单一致）、SL 实际滑点 vs `sl_slippage_buffer`、限价成交/未成交、拒单/断线恢复、funding、延迟。
  - 对照回测/dry-run，形成「真实执行 vs 回测」差异报告；不达标立即停。

### Phase 4 — 上层实验 / 更多数据（有预算再做）

- [ ] **P4-1 更多数据**（60–90 天、多 regime）→ 全量重读（~$5–10/次、数小时–1 天）→ 重新 walk-forward/多折 → 再进化；优先于调参。
- [ ] **P4-2 策略代码 / `allowed_macro` / `enabled` 变体**（0 LLM，shadow 根；`strategy_hash` 自动变）。
- [ ] **P4-3 distill / read 上层实验**（贵；shadow 根 + 子区间筛候选；`distill_version`/`read_key` 变；旧数据保留；需预算与方案确认）。
- [ ] **P4-4 仲裁规则**（当前 0 重叠 → 暂不做；出现 ≥2 单/ts 后再离线对比）。
- [ ] **P4-5 审计口径增强**（funding、真实成交/滑点模型、部分成交/排队；改代码需 bump `AUDIT_VERSION`）。

- [x] **P0-5 评估层 v2**（已完成 2026-12-16；0 LLM）：
  - `src/pipeline/eval_v2.py`：单仓位 accepted 过滤（live 状态机近似）；成本明细（net/gross/fee_R/avg risk%/breakeven fee/回撤/连亏）；70/30 + 3 折；门禁 + fragile；**最终门禁**：test net > baseline+1R **且 test>0**、**≥2/3 折 net>0**、accepted 总 net>0 且 train net>0、accepted closed 总≥15/test≥5、breakeven fee≥0.0008/边、train/test 不同时反向。
  - `patch.py`：baseline/candidate 接入 v2（train accepted fitness；完整 range accepted/folds/test）；报告新增 `baseline.accepted/folds`、`chosen_eval`、`folds`、`gates`、`gate_thresholds`、`fragile_reasons`、`test_result_accepted`、`selection.accepted_*`；apply guard 拒绝旧口径报告（`filter.audit_version != AUDIT_VERSION`）。
  - `query.selection_health` + `/api/patches` 预览：新增 accepted/skipped overlap/folds/cost_model/gate_thresholds；Run 页显示 v2 口径块（accepted net/test/folds/fragile/gates）与 selection 的 v2 行；LLM prompt 加成本/门禁/exit-风险方向约束。
  - 新增 `tests/unit/test_eval_v2.py`（5 条）+ 更新测试；**334 tests passed**。
  - **v2 复核**（[notes/validation-p0-5-v2-review.md](notes/validation-p0-5-v2-review.md)）：当前配置 BTC accepted −22.19R（all −48.94），test −2.12，folds [−11.01,−8.67,−2.51]；XAUT accepted −11.04R（all −19.00），test −3.26，folds [−0.50,−5.60,−4.94] → 均不过门禁。BTC 候选 `loose_exit` accepted −0.83/test +1.20/folds [−4.67,+3.90,−0.06]（旧门禁可过，新门禁不过）；`r2.0x_loose_exit` accepted +1.39/test −1.59 → 不过；XAUT 候选 fills 3–13/test 0–2 → 全部不过。
  - **定向网格**（[notes/validation-p0-5-grid.md](notes/validation-p0-5-grid.md)，BTC 11 组合 × LLM/rule read，探索性）：**无组合过最终门禁**；最接近：LLM `r1.75_loose2_nopartial` accepted +4.51/test +0.43/folds [−1.54,+6.77,−0.72]（仅 folds 1/3 不过）；rule `r2.0_loose2` accepted +1.99/test +0.49/folds [−0.25,+1.75,+0.49]（仅 fills 13<15 不过）。→ **kill gate：28 天样本下暂停参数进化；下一步需用户决定：补 60–90 天数据（LLM 预算）或转策略/特征/周期/数据**（详见 `docs/evolution-system.md`）。
  - **稳健性复核**（[notes/validation-p0-5-walkforward.md](notes/validation-p0-5-walkforward.md)，只读 0 LLM）：近门禁候选 4 周窗/6 折/bootstrap 不稳健：LLM `r1.75_loose2_nopartial` 4 周窗 [−2.53,0.08,5.19,1.77]、6 折 [1.12,−2.65,−0.91,7.68,−3.75,3.03]、CI [−10.11,+21.04]、P(net>0)=0.708；rule `r2.0_loose2` 4 周窗 [−1.33,−2.10,4.77,0.65]、6 折 [−1.33,1.08,−3.18,4.92,−1.42,1.91]、CI [−7.81,+13.12]、P=0.611；base P≈0.001 → 近门禁者收益集中在 1–2 窗/折，不稳健；**kill gate 确认**。
  - **默认门槛对齐**：`patch.py` `MIN_FILLS=15`、`MIN_FILLS_TEST=5`（与 v2 门禁一致；旧 5/2 废弃）；Run 页默认阈值 15/5；相关测试/文案更新。
  - **系统健康自检**（[notes/healthcheck-20261216.md](notes/healthcheck-20261216.md)）：`scripts/system_healthcheck.py`（只读 0 LLM）→ 数据/审计覆盖/cost_model/当前配置 v2 就绪度/新旧报告统计；当前 WARN（配置不达标、旧口径报告 4 条）；可作为周检/刷新后固定命令。

## 4. 上线门禁（Pre-registered；建议草案，P2 后可按结果收紧）

同时满足才可考虑小仓实盘（P3）：
1. 数据：≥60–90 天、多 regime；walk-forward 至少 **2/3 折**成本后正期望（不是总 R 正、而是每折/多数折）。
2. 成本口径：**fee 0.001/边 + SL buffer** 后仍正期望；avg R/trade > 0 且覆盖回撤（不做合约不计 funding；若 live 后 Spot Margin 借币利息显著，再纳入评估）。
3. 样本：总 fills ≥30–50，test fills ≥10（不是 3 笔 0 胜）。
4. 稳健性：结果对费用/滑点/单笔大亏不敏感；最大回撤/连续亏损在可承受范围；无「靠 1–2 笔大赢」。
5. 实时：dry-run 稳定 + 与回测偏差可解释；P3 首单真实成交/费用/滑点在预期内。
6. 流程：用户明确同意；有硬性风控（单笔风险/日亏/周亏上限、急停）；先最小仓位。

未达门禁的默认动作：**不上实盘**；优先回到成本/交易结构/数据/策略逻辑，而不是继续调参或硬上。

## 5. 数据 / 版本 / 回滚纪律

- 旧产物不删：read/feature/decision/audit 内容寻址；实验用 shadow 根/临时副本；报告写 `docs/notes/` 或 `/tmp`，不写数据根。
- 改配置值（策略/exit/distill/prompt/visual/model）→ key 自动变；改**代码行为**要手动 bump：`DISTILL_VERSION` / `READ_VERSION` / `DECISION_VERSION` / `AUDIT_VERSION`（`strategy.py` AST 自动 hash；`system_version` 仅展示，且 distill 原始字节特例）。
- 改审计口径 → bump `AUDIT_VERSION` → 重算 audit（0 LLM）；reads/decisions 不动；旧 audits 保留。
- 回滚注意：`latest decision` 按 `created_at` 取最新；升级后回滚配置时较新「旧版本」文件可能仍被当最新 → 需清理/恢复升级后的那批 decision/audit；旧文件不自动删。
- 工作纪律：先只读/0 LLM；任何写盘/改版本/LLM 花费/实盘动作先经用户确认。

## 6. 工作方式（怎么「一点一点来」）

- 本文件为唯一清单；每项状态 `待开工 → 进行中 → 完成（附结论/报告）`，完成后更新本文件与 `docs/architecture.md`。
- **一次只做一项**：你说「开工 P0-1」（或其它编号）→ 我只做该项 → 交付「脚本/命令 + 报告 + 结论 + 下一步建议」→ 停下来等你下一个号令。
- **全部 ready 后等你号令**：当前全部 `待开工`、未执行任何验证脚本/未改口径/未动数据/未实盘。
- 建议默认顺序：**P0-1 → P0-2 → P0-3 →（P0-4 若定稿口径）→ P1-1 → 视结果 P2-1 → P3-1**；P4 有预算再谈。
- 待你确认的小问题（不阻塞 P0-1/0-2/0-3）：
  1. 真实 Binance 费率是否就是 0.001/边（含/不含 BNB 折扣）？——你已确认 0.001 正确；P0-1 以它为**主口径**，并附 0.0005 参考列。
  2. 不做合约 → 不计 funding；Spot Margin 借币利息默认也不计（若你计划常态借币/加杠杆，请告知，可在 P4-5 加估算）。
  3. P0-2 的「读错方向 vs 止损太紧」判定阈值（如 MFE≥0.5R/1R、SL 后回 TP 的窗口）按本文件默认，如有偏好可调。
