# 进化 v2 方案建议（Evolution v2 Proposal）

> 状态：**用户已批准（2026-12-16）**。**P0-4 审计口径 v2** 与 **P0-5 评估层 v2** 均已实施并验证：audit 成本口径（fee 0.001/边 + SL buffer + `audit_params_hash` + `AUDIT_VERSION=2`，旧 audits 保留，BTC −48.94R / XAUT −19.00R）；`eval_v2` 单仓位 accepted + 3 折 + 成本明细 + 门禁 + fragile；patch/query/预览/UI/LLM prompt 接入。**最终门禁比本提案更严**（test>0、≥2/3 折正、accepted 总净>0、train>0）：v2 复核与定向网格（`notes/validation-p0-5-v2-review.md`、`notes/validation-p0-5-grid.md`）**无组合过门禁** → 按 kill gate 暂停参数进化；下一步需用户决定：补 60–90 天数据（LLM 预算）或转策略/特征/周期/数据。未改配置值、未改 read/decision、未花 LLM、未实盘。**追加（稳健性/自检）**：`notes/validation-p0-5-walkforward.md` 显示近门禁候选在 4 周窗/6 折/bootstrap 下不稳健 → kill gate 确认；`notes/healthcheck-20261216.md` + `scripts/system_healthcheck.py` 提供周期自检；默认 `min_fills/min_fills_test` 已对齐 15/5。
> 证据来源：[validation-plan.md](validation-plan.md) 的 P0-1 / P0-2 / P0-3 + 探索性 P1-0a/P1-0b：
> [P0-1 成本口径](notes/validation-p0-1-costs.md) · [P0-2 归因](notes/validation-p0-2-attribution.md) · [P0-3 规则基线](notes/validation-p0-3-rule-baseline.md) · [P1-0a exit 扫描](notes/validation-p1-0a-exit-scan.md) · [P1-0b 风险×exit 扫描](notes/validation-p1-0b-risk-exit-scan.md)

## 0. 一句话

**当前进化 v1 在「错的尺子 + 非可实现的机会集」上优化**：旧审计费率偏低、未计 SL buffer、回测按每 ts 独立订单而 live 是单仓位；同时它把 risk 调得极窄（费用占 0.37–0.77R/笔），真正亏损来自被扫的追踪/保护止损与无方向 edge 的 read（≈50%）。  
**v2 应先换尺子（成本+单仓位+多折+毛 edge 门禁），再把这个尺子下真正有效的方向（exit 放宽、风险宽度、减少换手）纳入搜索；同时设 kill gate：成本后仍无正期望就停止参数进化，转策略/特征/周期/数据。**

## 1. 证据速览（全部只读、0 LLM；主口径 fee 0.001/边 + SL buffer；不做合约无 funding）

| 发现 | 数字 | 含义 |
|---|---|---|
| P0-1 成本校准 | BTC audit −12.88R → **−48.94R**；XAUT −5.94R → **−19.00R**；零费率+SL buffer 仅 +2.18/+0.31R；打平费率 ≈ **0.005%/0.002% 每边**（实际 0.1%/边） | 毛 edge 极薄（+0.02～+0.09R/笔），费用 0.37R（BTC）/0.77R（XAUT）每笔；当前配置无正期望证据；靠降费/微调救不了 |
| P0-2 归因（BTC） | SL 102 单 = 初始 27 / **moved 75**；`moved_loss_reduced` 48 单 −20.89R(audit)/−31.12R(live)；SL 后 24h 回 TP **68/102（66.7%；moved 57/75=76%）**；risk/ATR 中位 1.25 | 初始止损并不窄；**BE/trailing 保护性止损过早被扫**是最大已实现亏损来源；初始 SL 中 55.6% MFE<0.25R（方向/入场无 edge） |
| P0-2 归因（XAUT） | SL 20 = 初始 10 / moved 10；SL 后 24h 回 TP 8/20（moved 7/10）；risk/ATR 中位 2.0 | 样本小；moved 常为锁利；test 3 笔 0 胜 |
| P0-2 方向/read | read.macro 方向正确率 ≈ **50%**（BTC 49–53%；XAUT 33–46% orders）；chosen 方向 BTC 48.6–52.7%、XAUT 35–47.5% | 当前 LLM read **无稳定方向 edge**；BTC 206/222 单为 TREND_DOWN（几乎全 SHORT） |
| P0-2 执行真实性 | live loop 单仓位；近似过滤后 BTC accepted **108/222**（跳过 114，跳过单 live −26.76R）→ live −22.18R（全订单 −48.95R）；XAUT 20/40 → −9.36R（全 −19.00R） | 回测/进化**多算约一倍订单与费用**；跳过单净亏 → 单仓位反而少亏，但仍负 |
| P0-2 多折 | BTC audit F1/F2/F3 = −13.76/−3.27/+4.15R → live −23.69/−21.67/−3.58R；XAUT audit +1.26/−3.92/−3.29 → live −1.91/−10.60/−6.49 | 收益只集中在某折（BTC F3/test、XAUT F1）；换口径全负；单段 28 天样本不稳 |
| P0-3 规则基线 | BTC rule_momentum 112/57 → audit −2.13/live **−18.47R** vs LLM 222/126 → −12.88/−48.95；rule_macro_only 方向 60% 但 330 单 → −69.84R live；XAUT rule_mom −63.38R vs LLM −19.00R（小样本） | **LLM read 无稳定增量**（BTC 简单规则更好；XAUT 样本小）；features 有弱信号（BTC macro 60% 2h）但覆盖不了成本；暂不投 read/distill |
| P1-0a exit 扫描（BTC，当前订单只改 exit） | base net −48.95R（acc −22.19）→ `loose_2_2_2`（BE 2.0/trail 2.0/2.0）**−27.11R（acc −0.83）**；`no_be_no_trail` −31.54R（acc −2.82）；gross +5.28→+22.09R | **放宽/关闭 BE/trail 大幅改善**（BTC）；但 test −3.19→−7.48R，仍负；说明 exit 是重要杠杆，且仍需成本/风险宽度/更多数据 |
| P1-0b 风险宽度×exit（BTC） | `risk2.0x_loose_exit`（trend buffer×2=2.5、min_sl_atr 1.0、BE2/trail2/2）：90 orders/46 closed，gross +20.53R，**net +9.45R**（train +7.02 / test +2.42；acc +1.39；avg risk 1.14%；fee_R 0.233；打平费率 0.188%/边） | **方向性候选**：加宽 risk + 放宽 exit 可把 BTC 从 −48.95R 拉到 +9.45R；但 28 天单样本、9 个预研组合、test 仅 +2.42R → **不能当验收**，需多折/更多数据确认 |
| P1-0b（XAUT） | 各风险×exit 组合仅 4–5 closed、test 0 单（如 risk2.0x_loose_exit net +0.99R） | **完全不足以判断**；XAUT 需要更多样本/数据 |

> 预研的局限：28 天单段、BTC 主要为 TREND_DOWN、未做 walk-forward 验收、多个组合被看过（多重检验）、单仓位为近似、XP 之外的执行差异未计。**P1-0a/b 只用于选搜索方向，不作为上线/接受依据。**

## 2. 当前进化 v1 的 6 个结构性问题

1. **目标口径错**：fitness 用旧 audit（fee 0.0004/边、无 SL buffer）；成本后真实结果被高估；XAUT 的「ACCEPTED（−25.69→−5.94R）」只是少亏，换主口径 −19.00R。
2. **机会集不可实现**：每 ts 订单独立审计；live 是单仓位状态机（pending/open 时不再接新决策）→ 回测/进化多算约一倍订单与费用（P0-2 §5）。
3. **验收不稳**：单一 70/30；XAUT test 3 fills 0 胜仍 ACCEPTED；BTC 正收益只在 F3/test；无多折、无「毛 edge > 成本」门禁、倍数检验无防护。
4. **搜索方向错**：v1 的网格/LLM 主调 `min_rr`/`buffer` 等，把 risk 压到 0.32–0.68% 价格 → fee_R 0.37–0.77R/笔；而实证主要亏损来自 **exit 过紧被扫** + **无方向 edge**；read ≈50%；`vp_range` 几乎不出单（1–3 单）。
5. **没有 kill/redesign gate**：成本后没有正期望时仍继续调参 = 在噪声上过拟合；应停止参数进化，转策略/特征/周期/数据或停。
6. **报告/LLM 证据缺关键信息**：未显示 gross/fee_R/盈亏平衡费率、fold 稳定性、单仓位 accepted/skipped、SL 归因（moved vs 初始、SL 后回 TP、MFE）；LLM 提议因此不会考虑成本/exit 过紧。

## 3. v2 建议设计

### A. 评估口径（先换尺子；需要你批准）
1. **成本**：`taker_fee_rate=0.001`/边（唯一口径，已确认）+ `sl_slippage_buffer`（live executor 语义）；**不做合约 → 无 funding**；Spot Margin 借币利息暂不计（若常态借币再加）。
2. **单仓位**：评估/selection 层按 live 状态机过滤重叠订单（decision ts 落在上一笔 pending/open 内则忽略；用 audit outcome 的 `bars_to_fill/bars_held` 或新增 fill/exit 时间戳算 busy）；报告同时显示 `all orders（研究口径）` 与 `accepted/skipped（live 近似）`，**fitness 用 accepted**。
   - 备选：改 audit 本身按 live 序列状态机重算（更贴真但改动更大、audit 不再「每单独立」）；**推荐 selection/evaluation 层过滤**，保留 per-order audit 原子性。
3. **版本/防缓存**：改审计成本/口径必须 **bump `AUDIT_VERSION`**；并把 fee/slippage（/借币利息若启用）参数 hash 纳入 `audit_key`（或至少纳入 `exit_policy_hash` 之外的独立 compact hash），否则以后改这些参数会静默复用旧 audit。旧 audits 保留为旧版本；重算 0 LLM。
4. **多折**：报告 70/30 + 3 个连续折（或 walk-forward）；验收要求见 B。

### B. 目标函数与门禁（建议草案，阈值可调）
- **fitness = accepted（单仓位）成本后 net R**；报告同时列 gross R、fee_R、SL buffer、breakeven fee/边、avg risk%、fills、exposure、fold 分布。
- **ACCEPTED 条件（建议全部满足）**：
  1. `test net R > baseline test net R + margin`（margin 建议 ≥ **1.0R**；且需 `test net R > 0` 或至少 `≥2/3 folds net R > 0`）；
  2. **fills**：accepted closed 总数 ≥ **15–30**，test closed ≥ **5–10**（按 symbol 样本定；XAUT 当前 23/3 不够 → 应拒绝/标 fragile）；
  3. **毛 edge 门禁**：`breakeven fee/side ≥ 0.0008–0.001`（至少接近或高于真实 0.001/边；或 `gross R / closed ≥ 0.25–0.3R`），否则即使相对改善也拒绝（成本敏感）；
  4. **稳定性**：至少 2/3 折 net R > 0，且无单折 < −5R；train/test 不同时反向；
  5. **单仓位 accepted 与 all-orders 结论一致**（避免靠重叠单/不可实现单）；重叠差距过大时明确标注。
- **reject/fragile**：test fills < 5、检查到只靠 1–2 笔大赢（去掉最大 1–2 笔后转负）、单折主导 → 报告 `fragile`，不写回。
- **kill gate**：若在新口径 + 定向 exit/风险搜索后，仍无任何组合 `test net R > 0` 且 `breakeven fee ≥ 0.0008/边` → **暂停参数进化**，转策略逻辑/特征/周期/数据（或暂停实盘计划）。
- **LLM 提议**：evidence 必含成本/fee_R/breakeven、fold、单仓位 accepted、exit 归因（moved/初始、SL 后回 TP、MFE）；prompt 要求优先提出 exit/risk/换手假设，并说明为什么成本后仍为正；仍只出假设，回测当裁判。
- **holdout 纪律**：test 只用于验收；不要反复在 test 上调门禁；优先用多折/更多数据。

### C. 搜索空间与方向（按证据排序）
1. **ExitPolicy（最高优先）**：`breakeven_r`、`trail.start_r`、`trail.distance_r`、`partial_tp`（当前固定 [[2.0,0.5]]，建议纳入 exit schema/网格：如 none / 1.5,0.5 / 2,0.5 / 2.5,0.5）。P1-0a：BTC 放宽 BE/trail 直接从 −48.95→−27.11R（acc −0.83）。
2. **风险宽度 / 换手**：`structural_buffer_atr`（1.25/2.0 → ×1.5/×2）、`min_sl_atr`（0.5→1.0）、`min_rr`、`max_entry_distance_atr`、`target_source`、`allow_market`。P1-0b：BTC risk2x + loose exit → +9.45R（候选，需确认）；注意 `min_rr≥2` 让单量过少（12 单/8 closed）不稳。
3. **策略/read 取舍**：`vp_ranges` 当前 1–3 单 → 要么给它 RANGE 样本/单独演化，要么暂时禁用（减少噪声）；read 暂不投：
   - BTC：rule_momentum 比 LLM read 少亏/更优 → 可考虑 **rule read 0-LLM 作为候选/兜底**（或只对 XAUT 保留 LLM read）；待更多数据 A/B。
   - XAUT：LLM 少亏（小样本），保留 LLM read 但先解决样本/成本。
   - **不做**：distill/feature 重读、prompt/model A/B（无证据且贵）；仲裁（0 重叠）；策略代码自动改写。
4. **数据/周期**：28 天 + BTC 单边 TREND_DOWN 是最大限制；要验证 risk2x/loose exit 是否真，需要 **60–90 天多 regime**（全量重读 ~$5–10、数小时–1 天）或至少先做更细多折/rolling；也可探索更低频/更长周期（需新 ts，若 1h ts 在现有 30m ts 子集内则 read 可复用 0 LLM——需单独评估）。
5. **执行**：dry-run 前先把单仓位/成本口径对齐；dry-run 看实时链路；真实滑点/margin 利息在小仓 live 观察。

### D. 报告 / UI / LLM 证据（配合 A/B）
- Evolution 报告 & `/api/patches` 预览：主显示 **net R（成本后、单仓位）**；并列 gross R / fee_R / breakeven fee / avg risk% / accepted vs all / 3 折 / test；SL 归因摘要（moved vs 初始、SL 后回 TP）；`fragile` 原因明确。
- Selection preview：增加 `accepted_orders / skipped_overlap`、`breakeven_fee`、`avg_risk_pct`；预检时若 `test fills` 不足/成本后毛 edge 不足直接提示。
- LLM 证据/报告：`params`/口径版本/成本模型；advice prompt 加约束（成本、单仓位、exit 假设）；保留旧报告与旧 audit（旧版本）。

## 4. 预研结果（P1-0a / P1-0b；只读、探索性）

### 4.1 Exit 扫描（固定当前订单；只改 exit；net = fee 0.001/边 + SL buffer；acc=单仓位近似）
- **BTC**（base BE1.0/trail0.5/1.0）：base net −48.95（gross +5.28，acc −22.19）→ `loose_2_2_2` net **−27.11**（gross +22.09，acc **−0.83**）→ `no_be_no_trail` −31.54（acc −2.82）；`loose_1.5_1.5_1.5` −29.66（acc −3.53）。train 改善大、test 略变差（−3.19→−7.48），警惕。
- **XAUT**（base BE1.5/trail1.0/1.5）：base −19.00（acc −11.04）→ `no_be` −17.42（acc −7.76）→ `loose_2_2_2_no_partial` −17.06（acc −3.28）；改善有限，test 始终 −4.81。
- 结论：**exit 过紧（尤其 BTC trail 从 0.5R 启动）是主要已实现亏损来源**；放宽能显著改善但仍未转正 → 需配合风险宽度/成本/入场。

### 4.2 风险宽度 × exit 扫描（固定当前 LLM read；改 vp_trend buffer/min_sl_atr/min_rr + exit）
- **BTC**：base net −48.95（46 closed? 见报告）→ `risk1.5x` −18.69（86 closed，risk 1.00%，fee_R 0.259）→ `risk2.0x` −7.92（46 closed，risk 1.14%，fee_R 0.233）→ `risk2.0x_loose_exit` **+9.45**（46 closed；train +7.02 / test +2.42；acc +1.39；breakeven fee 0.188%/边；vp_trend 43 单 +8.47R、vp_range 3 单 +0.97R）。`min_rr≥2` 组合只 8–12 单，不稳/负。
- **XAUT**：`risk2.0x_loose_exit` +0.99（仅 5 closed、test 0），`risk1.5x_minrr1.5` +0.40（5 closed）；**样本太小，不能判断**。
- 结论：**BTC 上「加宽风险（降 fee_R）+ 放宽 exit」把净 R 从 −48.95 拉到 +9.45R，是值得在 v2 正式验证的方向**；但 28 天单样本、9 组合探索、test 仅 +2.42R → 必须多折/更多数据复核后才有意义；XAUT 需更多数据。

## 5. 实施路线（建议；标注是否需你批准）

| 步骤 | 内容 | 成本 | 是否需批准 |
|---|---|---|---|
| 0 | 本提案审阅 & 拍板（§6 问题） | — | **是** |
| 1 | **P0-4 评估口径 v2**：audit fee 0.001/边 + SL buffer（读取 config 单一来源）、`AUDIT_VERSION` bump（+ 参数 hash 入 audit_key）；重算 audit（0 LLM，旧 audit 保留）；tests/docs | 0.5–1 天 | ✅ **已完成 2026-12-16** |
| 2 | **单仓位过滤 + 多折 + 门禁/报告 v2**：selection/evaluation accepted 口径；报告/预览字段；LLM evidence/prompt；tests | 1–1.5 天 | ✅ **已完成 2026-12-16**（eval_v2 + patch/query/UI/prompt；334 tests） |
| 3 | **定向网格（0 LLM）**：在新口径下跑 exit/risk 小网格（BTC 优先；XAUT 等数据），看是否达门禁；不盲扫全空间 | 数小时 | 是（运行/预算） |
| 4 | 分支：<br>• 若过门禁 → **更多数据（60–90d，全量重读 ~$5–10）** + 多折复核 → dry-run → 小仓<br>• 若不过 → **kill 参数进化**，转策略逻辑/特征/周期/数据（或暂停实盘） | LLM 预算；数小时–1 天 | 是（预算/方向） |
| 5 | 后续：read 规则化/LLM A/B（更多数据后）；distill 实验（有预算）；执行/借币利息模型（P4-5） | — | 是 |

## 6. 需要你拍板的问题（大问题，我先不动）

1. **是否批准 P0-4 评估口径 v2**：fee **0.001/边** + **SL buffer**；无 funding；Spot Margin 借币利息暂不计；bump `AUDIT_VERSION`（+ 参数 hash 进 audit_key）；重算 audit 0 LLM；旧 audits 保留为旧版本？
2. **单仓位放哪层**：推荐 **selection/evolution 评估层过滤**（保留 per-order audit 原子性；报告同时给 all vs accepted）；还是要求 audit 本身按 live 单仓位状态机重算（更大改动）？
3. **门禁阈值**：采用 §3B 草案（test net > baseline+1R 且 test net >0 或 ≥2/3 folds 正；fills 总≥15–30/test≥5–10；breakeven fee ≥0.0008/边；fragile 条款）？还是你来定阈值？
4. **是否接受 kill gate**：新口径+定向网格后仍无 cost-positive 组合 → 暂停参数进化，转策略/特征/周期/数据？以及愿意投入多少时间/LLM 预算？
5. **路线优先**：先做步骤 1+2（口径+评估），再做步骤 3（0-LLM 小网格）？还是先补 60–90 天数据再改口径？——我的建议：**先口径+小网格（便宜，0 LLM），再决定是否花 LLM 预算补数据**。
6. **read 策略**：是否考虑 BTC 用 rule-read（0 LLM，P0-3 更优）/XAUT 保留 LLM read 或先保留现状等更多数据？是否同意暂时不投入 read/prompt/model A/B？
7. **`partial_tp`**：是否纳入 exit schema/进化网格（当前固定 [[2.0,0.5]]；P1-0a 显示影响存在但小）？`vp_range` 是否暂时禁用或单独演化？
8. **P1-0b 的 `risk2.0x_loose_exit`**：是否同意把它作为 v2 正式验证的首批候选（而不是直接写回/上线）？——**绝不直接写回**，必须经新口径多折/更多数据。

## 7. 本轮边界

- 已完成并提交：P0-1/P0-2/P0-3 只读脚本+报告；P1-0a/P1-0b 探索性扫描脚本+报告；本提案。
- **未做/未改**：config、src 代码行为、audit/read/decision 产物、`AUDIT_VERSION`、进化目标/门禁、LLM 调用、dry-run/live。
- 旧 3K+ reads 与所有旧产物均未动；若批准 P0-4，只增新版本 audit（旧保留），reads 复用。
