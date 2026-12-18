# 长期记忆 / 决策台账（Long-Term Memory）

> 最后更新：2026-12-17 02:00 NZ（UTC+13）· 最新代码提交见 `git log -1`。
> 用途：新会话/未来研究直接从这一页恢复上下文；**先读本页，再看具体报告**。只在决定变更时更新。

## 1. 当前状态（一句话）

**方向交易暂停；不再投入 LLM/参数/exit/prompt 调优；系统保留为数据 + 特征 + 审计 + 评估 + 研究框架。** 主数据根 `backtest/` 仍为 29.4 天（BTC/XAUT 各 1409 最新 decisions；read 1416/1418；audit v3 222/40；`up_to_date=True`）；无实盘、无运行中的 server/loop、无后台任务；测试 **340 passed**；`/tmp` 下的实验 shadow 可重建（见 §6）。

## 2. 为什么停（证据链，按时间）

| 阶段 | 结论/关键数字 |
|---|---|
| 成本口径 (P0-1) | 审计口径 fee **0.001/边** + SL buffer；BTC audit all −48.94R（accepted −22.19）；XAUT all −19.00R（accepted −11.04）；毛 edge 极薄、fee 占 **0.37–0.77R/笔** |
| 归因 (P0-2) | read.macro 方向 ≈50%；moved SL 多、BE/trail 过早；live 单仓位会跳过约一半订单 |
| 规则基线 (P0-3) | rule-read（EMA9/50 + regime + micro EMA9/21/RSI）不差于/优于 LLM read；LLM read 无稳定方向增量 |
| 28d 近门禁候选 (P0-5) | 周窗/6 折/bootstrap 不稳健；kill gate 确认 |
| 60d shadow (rule-read, BTC) | 无候选过门禁；28d 近门禁是近期 regime 段；E0 **gross +0.053R/笔 vs fee 0.591R/笔**；E1/E2 目标/入场/风险/周期均无改善；E3 OI≈0、LS/funding 弱 |
| `1h_4h` 180d（micro=1h/macro=4h，regime 按 legacy 占比校准，rule-read 0 LLM） | accepted 24 closed、net **−7.10R**、gross +0.110R/笔、fee +0.406R/笔、test −2.31、folds/周窗全负、bootstrap P=0.031、门禁 FAIL；高周期改善成本比例但毛 edge 仍 < fee |
| 策略+蒸馏审计 | `vp_range` **OHLC 确认 bug**（feature last 无 OHLC→恒真）且几乎不交易（BTC 3/222、XAUT 1/40、1h_4h 12/64）；订单 95–99% 来自 vp_trend；read.micro=HOLD 48–75%；no_fill 43–53%；MFE≥1R 仅 ~30%、≥2R≈0；partial 2R/BE 1R 几乎不触发；`target_source=macro` 实取最近 macro 位；KDJ/BB/KC/CVD/vol/OI/LS/funding 未用于策略/rule；CVD 阈值从不触发；edge 依赖少数离群单 |
| Read/方向审计 | BTC 29.4d（−43.6%）LLM macro 方向：1–8h 50.5–51.2%（≈50%）、24/48/72h 47.3/39.4/45.0%（低于 base：24h base 下跌 58.6%）；TREND_UP 24h 仅 **4.8%** 上涨（n=84，均值 −2.97%）；TREND_DOWN 24h 53.2% 不如 always-short 58.6%；rule 同样（48h 36.3%）；XAUT 无优势。归因：LLM 标签=近期动量外推（TREND_UP 前 24h +4.46%）；prompt 无 horizon/概率/失效条件；输入仅 1h/15m+摘要 |
| 方向基线对比 | 跨 29d/60d/180d 比较 always/动量/反转/EMA/VP 状态：**无稳健方向源**；29d/60d 正 signed net 多为偏空 beta；180d 仅 rev 24h 准确率 +2.0~2.5pp 但扣费后仍负；26 周无源同时周均 net>0 且 >50% 周正；XAUT VP breakout 聚合强但集中 1 周 |
| A：VP read（0 LLM） | 4 种 VP read（breakout/strict/poc_trend/poc_strict）在 29d/60d/180d 全部 FAIL、方向 46–53% 无优势；`vp_breakout_strict` 29d −1.77R（9 closed）、60d −16.28R（仍负），180d 全部比 rule 基线 −7.10 更差 |
| C：XAUT 180d VP breakout OOS | 29d 原线索聚合 24h 68.2%/net +0.65% 但周均 −1.22%、仅 50% 周正；**OOS 前段（3744 ts）24h 准确率 43.8–48.3% < base 52.9%**、net −0.19~−0.30%、周均全负；全段/BTC 对照同样失败 → 线索被 OOS 证伪 |
| LLM-as-strategy 薄 pilot | master + strategy brief + 完整文本快照 → action/order → validator → simulate/eval；BTC 180d `1h_4h` every=2（8h 网格 545 ts）；HOLD 仅 17%、validator 0 拒绝、no_fill **70%**；accepted 397 orders/117 closed、**net −24.98R**（gross +1.44 / fee +26.42）、test −9.32、折/周窗全负、bootstrap P=0.006、门禁 FAIL；方向 4h 46.3%/24h 47.9%（低于 base）；比 rule 基线更差。token in 1.947M/out 1.995M；**v1 不成立**，不改架构/不继续调 prompt |

**结论**：在这批数据/当前成本（Spot Margin taker 0.1%/边、小止损）和当前模型/输入下，**方向不可预测**；固定策略、规则/EMA、简单 VP、LLM 直出 action 都没有可覆盖成本的稳健 edge。继续加指标/调参/调 prompt/换简单方向源 = 过拟合噪声。

## 3. 已建资产（保留，不再扩展方向）

- **时间框架架构**：所有 profile 显式（`config/timeframes/15m_1h/` 生产 + `1h_4h/`；`config/distill.yaml` 已删；根配置只剩 system/execution/visual + strategies/symbols/prompts）；`config/system.yaml data.profile`；`python3 -m src.pipeline.profile list|show|validate|use|init`；`15m_1h key_era=legacy` 保持旧键/哈希/audit 完全兼容；新 profile `key_era=profile`（profile_hash/scheme_hash；manifest 绑定 scheme_hash，重校准 distill 不需新根）。
- **数据/归档**：`scripts/backfill_archive.py`（`--profile --fresh --from/--to/--total-days --apply`；monthly klines + daily metrics + monthly funding；warmup 按 profile）；BTC 180d / XAUT 180d 均由归档构建（在 `/tmp`，见 §6）。
- **读数/评估/审计**：audit v3（fee 0.001/边 + SL buffer + fill_window/profile hash；旧 v1/v2 保留）；eval_v2（单仓位 accepted、成本、3/6 折、周窗、bootstrap、门禁、fragile）；`rule_momentum` 0-LLM read；`scripts/eval_profile_run.py`；`scripts/system_healthcheck.py`（已更新暂停结论）；`tests/unit/test_timeframe_profile.py`。
- **研究脚本/报告**：`scripts/direction_baselines.py`、`vp_read_experiment.py`、`xaut_vp_oos.py`、`calibrate_profile.py`、`llm_strategy_pilot.py`、`eval_llm_strategy_pilot.py`；报告见 `docs/notes/`（`direction-baselines`、`read-direction-audit`、`strategy-distill-audit`、`exp-*`、`validation-*`、`design-*`）。
- **LLM-as-strategy 设计/证据（未采用）**：`labs/prompts/strategy_master.md` + `strategy_vp_structure.md`（实验 prompt，hash `238c27c561d0`）；设计见 [design-llm-strategy-and-evolution.md](design-llm-strategy-and-evolution.md)（含进化 patch 重设计：master 冻结、brief 人写短版本、patch 仅结构化旋钮/预注册变体选择，禁止 prompt free-text append）；pilot 原始结果归档 `docs/notes/evidence/llm-strategy-pilot-results.jsonl.gz`（545 条，含 raw/usage/validator/模拟）+ summary。
- **数据/评估报告**：主根旧产物未动；旧 v2 patch 报告 4 条不可 apply；v3 报告 0 条（未再进化）。

## 3b. 主分支（main / 双子星）分析（2026-12-17，只读后回到 develop）

- 报告：[analysis-main-branch-twin-star.md](analysis-main-branch-twin-star.md)（main HEAD `70795801`；分析期间只读 main，未改；已回 `develop`）。
- **记忆纠正**：「LLM 直接给单子」是 main 的**旧版**（Phase-1 重构前：Session Analyst 输出 entry/tp/sl + Critic 18 codes + 最多 2 轮/约 5 次 LLM）；main 已因权威倒置/坐标幻觉/漂移/黑盒 confidence 重构为：**LLM 只输出 `{direction, template, thesis}`（不碰价格）→ Python geometry_builder 确定性算 entry/tp/sl/RR → 5 层 veto → blocking math → 4 因子透明 confidence**；1 次 LLM（gate PASS 才调）。
- 主分支**最有价值可借鉴**：① 因子/信号 **pre-LLM gate**（10 detectors/5 类、confluence、regime 阈值、来源去重、cooldown、结构指纹；event-driven 调 LLM 而非每格调）；② 权威边界（LLM 只选方向/模板）+ **确定性几何**（Shield Law/betweenness、锚点池 POC/VAH/VAL/HVN/LVN/清算簇、front-run、max entry、RR-first、kinetic fallback）；③ V1–V5 veto + blocking math + 透明 confidence；④ 审计 taxonomy（MFE/MAE 压力分级、justified surrender/catastrophic miss、veto suppression/profit evaporation）；⑤ Evolver 白名单数值 + prompt anchor 精确替换 + 备份 + 防过拟合法则（与我们设计稿一致）；⑥ 因子家族：wick skew、OI delta、清算簇、large trade、CVD divergence/absorption、volume/squeeze、boundary/positioning/leader sync（**先 0-LLM 诊断再决定**）。
- **不要搬**：旧版 LLM 直出价格/多轮 debate/18 critic codes/19 repair tags/13 维黑盒 confidence；已证伪模板 momentum（84 样本 ~10% 胜）/sweep_and_fade（0/15 TP）/liquidity_hunt；main 硬编码 1h×336/15m×192；frozen gate 数值；未经验证的「方向不错」。
- **证据诚实**：仓库内**没有** main 的 session/audit 档案（`data/` 仅 manifest/logs；`data/prod/sessions` 不存在）；文档里样本很小且混合（XAUT 8 成交 6 SL 0 TP；BTC 6 次 session 全 NEUTRAL；覆盖率 52%；只有 3/10 detectors 常工作；离线 pullback/momentum/sweep 负期望）。**不能把「双子星方向不错」当已验证 edge**；只能借设计/因子/风控/审计/进化方法。
- **计划**（见报告 §6）：阶段 1（0 LLM）因子映射+单因子/来源/OOS 诊断 + gate 反事实 → 阶段 2（0 LLM）确定性模板/几何/veto/math/confidence 引擎，用现有 read/rule 方向先测 → 阶段 3（小预算，仅当 1–2 有希望）gate WAKE 才调 LLM classifier（direction/template/thesis，不碰价格）→ 阶段 4 通过 OOS 才整合为 profile-aware 新策略族 + 审计/进化旋钮 → 阶段 5 可选 Guardian 执行层。全程保留我们的 profile/多周期、蒸馏唯一特征源、audit v3、eval v2 门禁、LLM 预算治理、旧产物。

## 3c. 阶段 1–3 实验（借鉴 main，2026-12-17；已完成，No-go）

- 综合报告：[exp-sniper-borrow-stages1-3.md](exp-sniper-borrow-stages1-3.md)；阶段报告 `exp-stage1-factor-gate.md`、`exp-stage2-geometry-engine.md`、`exp-stage3-llm-classifier.md`；脚本 `stage1_factor_gate.py`、`stage2_geometry_engine.py`、`stage3_llm_classifier.py`；LLM 原始结果 `evidence/llm-classifier-wake-results.jsonl.gz`；prompt `labs/prompts/classifier_master.md` + `classifier_brief_sniper.md`（实验，未采用）。
- **阶段 1（0 LLM）**：映射 14 因子（flow/structure/trend/positioning/meanrev）；绝大多数无稳健 edge；XAUT 29d 线索在 XAUT 180d OOS 衰减（cvd_momentum 55.3% 但 net −0.02%；boundary_fade 小样本不稳；positioning 55.5% net −0.08）；BTC 29d/60d positioning 在 BTC 180d 不成立；分位 gate 可把 wake 压到 10–20% 但子集无稳健 edge（BTC 180d 24h 略正、4h/周均负；XAUT 180d 全负）。
- **阶段 2（0 LLM）**：main Phase-1 式模板 pullback/dle/hit_and_run + 确定性几何（macro ATR、buffer 0.75、max_entry 1.2、min_rr 1.0/1.2、chaos×0.65、POC/HVN/LVN 锚点、VAH/VAL 目标、kinetic fallback）+ 确定性方向；5 数据集全部深负：BTC 29d −21.97R、XAUT 29d −55.58R、BTC 60d −66.44R、BTC 180d −34.77R、XAUT 180d −60.70R（纯 SL/TP 也全负）；**gross≈0/负，fee 压穿；方向≈base；模板均负**；大量 `too_far`/`no_target`/`no_anchor`/`rr_low`。
- **阶段 3（小预算 LLM classifier，209 次）**：G9 gate WAKE（BTC 180d 98 + XAUT 180d 111）→ LLM 只出 `{direction,template,thesis}`（temp 0，JSON；0 失败；tokens in 343.6k/out 170.3k；111s）→ 阶段 2 几何/veto。LLM 偏 pullback（BTC 69、XAUT 84）；BTC 98 事件仅 5 单/3 closed、net −2.61R；XAUT 111 事件 9 单/4 closed、net −4.19R；同事件确定性方向基线 −3.98/−2.35R；方向准确率 BTC 33.3%/50.0%（n=6）、XAUT 55.6%/44.4%（n=9）；门禁全 FAIL；`no_target` 64/72 使多数事件无法成单。**无 edge；样本小但加上阶段 1–2 与旧 LLM/read 证据，不支持 LLM classifier**。
- **决定**：不整合阶段 1–3 组件；不再追加 LLM/参数/prompt 预算；维持暂停；脚本/报告/prompt 保留为研究基线。重启需换问题/换数据（非方向性波动/风险、相对价值、订单簿/清算流/leader 等）并先证明毛 edge；或者补全 main 式观察面（清算簇/更多节点/micro anchors）后重新 0-LLM 诊断。
- 备注：`/tmp/bs_xaut_1h_4h` 已补建 1089 个 1h_4h feature（用于 XAUT 180d OOS）；`/tmp/bs_shadow`、`/tmp/bs_1h_4h_legacy` 仍用于复现。

## 3d. 蒸馏 v2 侧车数据（2026-12-17，已收集 + 0-LLM 初诊）

- 设计：[design-distill-v2.md](design-distill-v2.md)；报告：[exp-distill-v2.md](exp-distill-v2.md)；脚本 `scripts/distill_v2_probe.py`；样本 `evidence/distill-v2-sample-*.json`；数据 `/tmp/distill_v2/*.jsonl.gz`（5 数据集，~7.9k ts，~5.6MB gz；可重跑）。
- **不改 legacy**：侧车 `distill_v2`；legacy feature/read/strategy/键全部保持；`window_at` 目前只把 derived 截到 4/1/1 行 → v2 直接读 raw 历史（OI/LS 5193 行小时、funding 621 行）。
- **内容**：VP 支撑/阻力区（macro 当前 + 前一滚动窗口 + micro 节点；zone 宽度/强度/触碰/守住-突破/角色；nearest S/R；VP 演化 POC/VA 迁移）、derived 序列（OI 1/4/24h delta/z/分位、LS 变化/分位/z、funding 24h 均值/累计/分位；liquidations 仍缺失 available=false）、flow/micro（taker/CVD 4/8/24、CVD 背离、大单 z、量能、影线/CLV、realized vol、range 位置、RSI/趋势）。
- **初诊**：VP zone 180d 有触碰/守住/突破结构但**无方向 edge**（resistance 守 61.8%@4h、support 51.5%@4h，24h 27%/22%，方向收益≈0）；29d/60d support 做多亏/resistance 做空赚=下跌市偏空 beta；prior-window zone 样本小、180d 不成立 → 只宜作 LLM 语境/候选锚点/目标池，不作独立信号。LS 与未来收益负相关/|收益|正相关（BTC 29d −0.30/+0.42；180d −0.22/+0.28）；OI delta24 与未来收益负相关（regime 依赖）、与 |收益| 正相关；rv24 与 |收益| 强正相关（+0.23~0.41）；cvd8 弱正；large_trade/funding/wick 不稳 → 对波动/风险/regime 有价值，方向弱。
- **LLM/order 门槛（用户原则）**：LLM 进不进看测试/策略；下一步深化 0-LLM 诊断（分组/对照/OOS）→ 决定哪些字段进 feature/distill v2（新 scheme）或 LLM observation；order 候选几何（zone 锚点/止损/目标）先 0-LLM 回测；重新启用 LLM 前先修 raw 可观测性（raw/usage/reasoning/finish_reason/observation 落盘、失败重试不缓存、参数进 key）。
- **深化诊断（`scripts/distill_v2_deep.py`；[exp-distill-v2-deep.md](exp-distill-v2-deep.md)）**：
  - VP zone vs 置换安慰剂：整体 held_w 与同分布置换接近（BTC29d support 15.3% vs 15.7%；BTC60d resistance 32.0% vs 35.8%）→ 当前窗 zone 位置无稳定 S/R 优势；`macro_prior` support 在 XAUT29d（60.4% vs 28.1%，n=96）/BTC180d（68.5% vs 44.6%，n=92）略好，但 BTC60d prior resistance 反向（62.1% vs 83.2%）→ 线索不一致、小样本；`strength_hi` 略优但不一致；方向仍随 regime（29d/60d 下跌：resistance 做空 60%+ 正、support 做多 35%）。
  - derived/flow 条件：`rv24` 高 25% → 未来 24h |收益| 在 5/5 数据集更高（+0.44~+2.52pp），OOS 5/5 同号；`ls_last` 高 → |收益| 5/5 更高、收益 5/5 更低；`oi_delta24` 高 → |收益| 4/5 更高、regime 依赖；`cvd8` 弱；`funding_last`/`large_trade_z` 跨数据集不一致。
  - 字段取舍：P0（风险/波动语境）rv24/LS/OI delta24；P1（LLM 语境+候选锚点）nearest S/R + zone 强度/触碰/角色/prior zones/VP evolution（少量摘要）；P2 仅数据/暂缓：完整 zones、funding、large_trade、wick、cvd8；liquidations 仍缺。**不作方向信号**；下一步 zone 锚点候选几何 0-LLM 回测 + P0/P1 落 feature v2/observation + LLM raw 可观测性修复。
- **zone 候选几何 0-LLM 回测（`scripts/zone_order_probe.py`；[exp-zone-order-probe.md](exp-zone-order-probe.md)）**：zone 锚点（限价入场=区边界、止损=区外沿+0.25ATR、目标=对侧 zone/measured 1.5R）提高可执行候选与结构 RR（fade 成交 65–85%、avgRR 1.7–5.7），但默认窄止损使 fee_R 失控（BTC29d zone_fade net −78.90R/fee +93.61R；BTC60d −241.17/+261.48）；加 `min_risk_atr=1.5` 后收敛但仍全负且不优于 ATR 基线（BTC180d −8.77 vs −8.75；BTC60d −35.87 vs −36.63；XAUT29d −97.74 vs −30.23）。XAUT 因 ATR 小+taker 0.1%/边，单笔 fee_R≈/超过 1R，1h/4h 结构上几乎不可行（需加宽止损/加长持有/maker/放弃）。**order 层必须带成本感知约束**：最小风险距离/risk%、fee_R 上限、成本后 RR、目标覆盖费用；高名义 RR 不等于好单。zone 只解决“怎么挂”，不解决“该不该做/做哪边”；方向/选择 edge 仍无。下一步：fee_R 约束下候选几何+过滤 → P0/P1 进 feature v2/observation → LLM raw 可观测性修复 → LLM 小规模选择实验。
- **成本感知候选几何 0-LLM 探针（`scripts/cost_aware_order_probe.py`；[exp-cost-aware-order-probe.md](exp-cost-aware-order-probe.md)）**：原始 zone 候选 risk% 仅 0.19–0.48%、fee_R 0.41–1.03R（XAUT29d 0.19%/1.03）。加成本 floor（min_risk_atr=1.5 + min_risk_pct 0.8/1.2/2.0% + fee_R≤0.25/0.17/0.10 + net_rr≥0.8/1.0；C1–C4）后净亏从 −79~−241R 收敛到 −2~−20R，但仍无稳健 edge：60 行仅 5 行 net 正（BTC29d C3 zone_trend +1.29R/test −0.79；C3 atr_trend +1.04R；C4 atr_trend +1.47R/test −2.48；BTC60d C3 atr_trend +3.85R/folds[−3.49,8.31,−0.97]；C3 zone_trend +0.27R），全部 gate FAIL、折/周窗不稳；ATR 基线多数持平或优于 zone（zone 无稳定增量）。XAUT 修正：1.5 ATR 下 fee_R≈1R 不可行；需 risk 1.2–2.0% 价格（宽止损 ~5–10×ATR）才降到 fee_R≤0.17，且仍全负；非绝对不可做但当前不优先（需更长持有/maker/单独假设）。**order 层定稿**：成本感知硬门槛（min risk%/fee_R/成本后 RR）内置；名义 RR 不作标准；无选择 edge 前不再扩几何参数；下一步：P0/P1 蒸馏落 feature v2/observation → 修 LLM raw 可观测性 → 小规模 LLM 选择实验（进不进按测试/策略）。
- **Feature v2 落地（2026-12-18；[exp-feature-v2.md](exp-feature-v2.md)；设计 §9）**：新 profile `15m_1h_v2` / `1h_4h_v2`（key_era profile、schema_version 2、derived lookbacks OI/LS 30h、funding 168h）；`distill.py` 仅在 schema_version>=2 追加 `features.v2 = {flow, derived_series, vp}`；legacy 15m_1h/1h_4h 输出/键不变（单测 test_distill_v2；342 tests）。v2 字段：flow（ret/CVD 4/8/24+divergence/large_trade/volume/wick/rv24/range/rsi）、derived_series（OI 1/4/24 delta+pct、LS delta/pct/z、funding last/mean24/sum24/pct、liquidations available/count）、vp（macro/micro poc/vah/val/va_width_atr、zones 含边界/宽度/强度/触碰/守住-突破/角色、nearest S/R）；prior-window zones 与完整 zones 仍在侧车 `/tmp/distill_v2`。构建：`/tmp/bs_15m_1h_v2`（BTC 1411 / XAUT 1410）、`/tmp/bs_1h_4h_v2`（各 1089）；v2 覆盖 100%，zones 平均 6.3–7.4，nearest S/R 52–74%/76–100%，liquidations 仍缺。**read/LLM/策略尚未切 v2**；下一步 raw 可观测性修复 → observation/read A/B → LLM 选择实验（进不进按测试/策略）。
- **Config/Prompt/架构评审（2026-12-18；[config-architecture-review.md](config-architecture-review.md)；仅评审未改配置）**：结论：不平铺 prompts、不全局重命名；prompt 按归属（全局 `config/prompts/`；策略 `config/strategies/<name>/prompt.md`；profile 可选 `timeframes/<id>/prompt.md`；实验 `labs/prompts/`）；路径小修：`strategies/<name>/symbols/`→`overrides/`（当前无实际文件，成本最低）、`profile.strategy_overrides`→`strategy_defaults` 并把优先级改为 **global < profile defaults < symbol overrides**（现 profile 压过 symbol，会静默盖掉进化 symbol override）；修 `system.yaml` 注释/`liquidations: true`（实际没数据）/`target_source` 默认/`default_strategies` 硬编码 fallback；vp_range `require_rejection` 因 feature.last 无 OHLC 行为上无效；实验 prompts 在 src 0 引用（仅 lab scripts）。四大 topic：TF profile 8/10（修优先级/v2 clone 生命周期/v2 manifest/strategy-level read mode）；策略插件 7/10（缺 bundle prompt/kind、registry/fallback、仲裁 priority）；symbol customize 7/10（配置/exit/strategy 清晰，prompt 保持仅预注册变体、不做 per-symbol free-text）；进化 symbol overrides 8/10（好：白名单/行级 patch/双向校验/hash/测试；坑：profile 优先级、prompt 只做预注册变体/冻结、schema/paths 统一、备份原子写）。实施：P0（prompt 归位/overrides 改名/注释/fallback/config-map）→ P1（优先级/bundle prompt/hash/tests）→ P2（LLM raw/order/结构化旋钮）→ P3（v2 清理/manifest/退役旧策略）。**未改 config/代码**，等确认后开工。
- **单策略 Run + Strategy Overrides 全局影响分析（2026-12-18；[design-single-strategy-overrides.md](design-single-strategy-overrides.md)；仅设计未改；复审：用户指出 per-symbol instruments 加/删 symbol 要多个 YAML → 改推荐 A′ 单一 `config/instruments.yaml` 注册表（symbol 列表+品种基线）+ strategies/<name>/overrides/<SYM>.yaml 仅差异存在；A 原形不推荐；B 完全自包含 N 文件/lint 可选；C symbol 单文件含 strategies 映射备选）**：用户提议 run 只能选一个策略、把根 `config/symbols` 合并进 `strategies/<name>/overrides/<SYM>.yaml`、override 含全局+策略专属并可支持外部任意 overrides。结论：单策略 run 对；**不建议删品种基线**（precision/min_qty/slippage 是品种事实，复制到每策略会漂移、非策略命令无入口）→ 推荐 `config/symbols`→`config/instruments/<SYM>.yaml` 品种基线 + strategy override 覆盖任意 domain；layout：`{schema, symbol, meta, overrides:{strategy, execution, exit_policy, read, <任意外部domain>}}`，deep merge、null 清 override、未知 domain 透传、整文件 hash；合并顺序 builtin < execution < instruments < profile defaults < strategy config < override default < override symbol；**exit/execution 变 strategy-aware**（exit_policy_hash/audit_params_hash/audit key/decision key 全变）；单策略 decision schema v2（strategy name/version，去 actions/arbitrate/others）；impact 覆盖 keys/workflow/execution/dashboard/evolution/tests/scripts/docs；P0 兼容 resolver→P1 优先级/统一 patcher/进化→P2 单策略 workflow+key 版本→P3 清理；需拍板：instruments 基线 vs 每策略复制；overrides 嵌套域 vs 顶层平铺。
- **A′ overrides P0 已落地（2026-12-18；`config/instruments.yaml` + `src/pipeline/overrides.py` + strategy-aware exit/execution/keys；352 tests）**：instruments 注册表（BTC/XAUT）；`load_symbol_config(symbol, strategy=None)` = instruments ⊕ legacy symbols ⊕ override.execution；`load_exit_policy/audit_cost_params/audit_params/exit_policy_hash/audit_params_hash/audit_key` 加可选 strategy（无 strategy=旧行为/旧 hash 不变：vp_trend `102f9534a178`、vp_range `89191ec3b014`）；`strategies/base.py` 优先级改为 global < profile defaults < legacy symbols < 新 override.strategy；`strategy_hash` 含生效 config + 可选 prompt.md + override hash（无则旧 hash）；`overrides` layout `{schema,symbol,meta,overrides:{strategy,execution,exit_policy,read,<外部domain>}}` + 可选 default.yaml；`scripts/config_validate.py`（0 err/0 warn）；`tests/unit/test_overrides.py`；全量 352 passed。**P0 仅兼容层**：config/symbols 仍保留；旧 patcher 仍写旧路径；decision 仍多策略；dashboard/run/live 未切单策略；P1/P2 待做（迁移旧 symbols→新 layout/统一 patcher/单策略 workflow/key 版本）。
- **A′ overrides P1a（2026-12-18；360 tests）**：exit 基线入 `config/instruments.yaml`（BTC trail.start 0.5；XAUT be 1.5/trail.distance 1.5），`load_exit_policy` 顺序 execution<instruments.exit<legacy symbols<strategy override.exit；旧 exit/audit hash 不变（BTC c19b59950c1b/0c7a778b689f；XAUT 4f4a79398e06/319e7e165eef）。新增 `src/pipeline/override_patch.py::patch_override`（单文件写 overrides/<SYM>.yaml；strategy 按 schema 校验、execution/exit 白名单、深合并、skipped/无变化 ValueError、原子写+可选 .bak；支持 read/未知外部域）+ `tests/unit/test_override_patch.py`。**P1b 待做**：`stages/patch.apply_overrides`/`evolution.py` 切新 patcher 并更新报告/展示；dashboard `run.js`/API 路径文案切新 layout；删除/迁移旧 `config/symbols` 与 `strategies/*/symbols` 并全量回归；之后 P2 单策略 workflow（decision/audit/run/CLI/dashboard/live、新 key/schema、旧 artifacts 只读）。
- **A′ overrides P1b（2026-12-18；360 tests）**：删除 legacy `config/symbols/*.yaml`（基线已在 instruments）；tracked legacy `strategies/vp_trend/symbols/XAUTUSDT.yaml`（0.75→? 实际 structural_buffer_atr=2.0,min_rr=1.3）迁到 `overrides/XAUTUSDT.yaml`，strategy_hash 保持 `6cdd8b47b746`；`apply_overrides` 切 `override_patch`（单文件 overrides/<SYM>.yaml；先剔除与当前生效相同的键；old=生效旧值；exit-only 不改 strategy_hash）；`patch_selection`/`exit_policy_info`/`apply_patch_report`/patches endpoint 的 exit hash strategy-aware；`effective_exit_values(...,strategy)`；exit domain 支持 flat trail_start_r/trail_distance_r；`strategy_hash` 排除 exit/execution override（仅策略+prompt）；`tools.symbol_configured` 识别 instruments；测试更新；全量 360。**仍待**：dashboard 前端 run.js 路径文案（P1c）；旧 patcher 工具保留但 apply 不再用；P2 单策略 workflow/key 版本；v2 profiles 仅研究用，生产默认仍 `15m_1h` legacy root（v2 未启用、未跑 read/LLM/策略；`/tmp/bs_15m_1h_v2`、`/tmp/bs_1h_4h_v2` shadow）。
- **A′ overrides P1c（2026-12-18；360 tests）**：dashboard `run.js` 路径/确认/来源 tooltip 全部切 `strategies/<name>/overrides/<SYM>.yaml`；`stages/patch.py` 移除 legacy patcher import；`symbol_exit_patch`/`symbol_strategy_patch` 标记 DEPRECATED（仅兼容/旧测试工具）；JS harness 更新；全量 360。**P2 待做**：单策略 workflow（decision/audit/run/CLI/dashboard/live、新 decision schema/key 版本、旧多策略 artifacts 只读、移除 `--strategies`/arbitrate/others）；v2 profiles 仍 research shadows，生产默认 legacy 15m_1h。
- **A′ P2a 单策略入口（2026-12-18；362 tests）**：`common.resolve_strategy`（显式优先；恰好 1 个 enabled 自动；多个 enabled 报错要求 `--strategy`）；`decision.build_decision(..., single=True)` 要求恰好 1 策略、payload 加 `strategy`/`mode:"single"`、保留 `strategies` 单 entry/actions/chosen 兼容 shape、key 用 `decision_key(read[{name:ver}])`（单策略 key 与旧多策略不同）；`run.run_one/run_many(single=True)`；`run.py` CLI `--strategy` 单策略默认，`--strategies` 仅 legacy 兼容；`tests/unit/test_single_strategy.py`；362 tests。**决策记录**：多 enabled 不静默不仲裁、报错；artifact 暂兼容 shape（不 bump key 版本）；CLI 渐进单策略；API 旧多策略路径暂留。**P2b 待做**：dashboard Run/Live/Decisions/Performance/Patches 单选策略（不再 `--strategies`）、清理 others/arbitrate/多策略字段、是否 bump schema/key、旧 artifacts 只读、scripts、新 shadow baseline。
- **A′ P2b 单策略端到端（2026-12-18；363 tests）**：验证 single decision→audit 链；单策略 actions 单元素使 patch_selection 的 others 自动为空（无跨策略仲裁）；旧多策略 decision 仍可读（legacy build_decision）；不 bump DECISION_VERSION；**dashboard/UI/loop 单选推迟 P2c**（run.js 多选、core/loop_control/pipeline_api strategies=、JS harness 面大）；`--strategies` 暂仅兼容。**决策**：兼容 shape 先保留、新 run 全部单策略、旧多策略只读；P2c 做 API/JS/loop 单选 + 移除 `--strategies`/arbitrate/others + mock/JS 更新 + 新 shadow baseline。
- **A′ P2c（2026-12-18；367 tests）**：dashboard 后端单策略 API 支持：`/api/run/plan`、`/api/run`、`/api/backtest/plan` 新增 `strategy`；`/api/loop/start` 新增 `strategy`（校验各 symbol 启用/同一策略）；`/api/core` run job `single_strategy`→`--strategy`；旧 `strategies` 保留兼容；前端 run.js 多选/`--strategies`/arbitrate/others 移除拆 P2d；不 bump DECISION_VERSION；测试 dashboard plan 单策略/非法/多值 400；全量 367。**P2d 待做**：前端单选 + 移除 legacy/多策略活跃路径 + JS harness/mock/scripts 更新 + 新 shadow baseline + 版本决策。
- **Prompt 归位（2026-12-18）**：实验 prompts（classifier_master/classifier_brief_sniper/strategy_master/strategy_vp_structure）已从 `config/prompts/` 移到 `labs/prompts/`；层级归属：`strategy_master.md`/`classifier_master.md` 是**共享 master 合同**（若采纳→系统级 `config/prompts/`），`strategy_vp_structure.md`/`classifier_brief_sniper.md` 是**策略 brief**（若采纳→`config/strategies/<name>/prompt.md`）；当前未采纳故都在 labs，`strategy_vp_structure` 不是系统 prompt；`config/prompts/` 只留生产全局 `market_read.md`、`evolution_advice.md`；策略相关 prompt 的最终归属=`config/strategies/<name>/prompt.md`（strategy_hash 已含存在的 prompt.md）；profile read 可放 `timeframes/<id>/prompt.md`；per-symbol 只预注册 prompt_variant；脚本/报告路径已同步，`labs/prompts/README.md` 说明。
- **A′ P2d（2026-12-18；364 tests）**：前端单选落地：`run.js`/`run.html`/`live.js` 策略多选 checkbox→radio（保留 DOM 容器/选择器）；run plan/run 传 `strategy=`；backtest job 传 `single_strategy=`→`--strategy`；live loop POST 传 `strategy=`；`_job_cmd` 新增 single_strategy 用法测试；JS harness job URL 断言更新；legacy `--strategies`/API `strategies`/`arbitrate`/`others` 保留一周期（UI 不再发多策略）；不 bump DECISION_VERSION。**P2e/P3 待做**：移除 legacy 参数/核心分支/arbitrate/others/旧 patchers/脚本 mocks 多策略；新单策略 shadow baseline；版本/字段清理决定；之后 LLM raw 可观测性 + strategy prompt/kind + v2 observation/read A/B。
- **A′ P2e（2026-12-18；364 tests）**：活跃多策略入口移除：`run.py`/`decision.py` CLI 去 `--strategies` 统一 `--strategy`；`core._job_cmd` 只产出 `--strategy`（legacy strategies 单值转换、多值 400）；`execution/loop.py` CLI 单策略；`decision.run(strategy=)`；`test_dashboard_flow` 更新。**仍保留（legacy 只读/测试）**：`build_decision/run_one/run_many` list API、`arbitrate.py`/`others`、旧 patcher 模块、旧多策略 mock artifacts；不 bump DECISION_VERSION。**P3 待做**：清旧 mock/scripts、arbitrate/others/旧 patcher/list 路径退场、单策略 shadow baseline（strategy×symbol×profile）、DECISION_VERSION 决策；之后 LLM raw 可观测性 + strategy prompt/kind + v2 observation/read A/B。
- **LLM raw 可观测性修复（2026-12-18；367 tests；[design-llm-raw-observability.md](design-llm-raw-observability.md)）**：read artifact 增 `llm{raw_text,reasoning_content,usage,finish_reason,attempts,prompt_text,temperature,response_format}` + `read.fallback/fallback_reason`；不改 read_key/READ_VERSION；空/解析失败/API 异常重试 1 次；fallback 仍落盘但 `existing_read` 不缓存（下次重试）；`AIResponse` 加 finish_reason；旧 reads 兼容；图片仍只 visual_hash+prompt_text；旧 3 fallback reads 访问时重试；参数仍不进 key。**决策**：先做 raw 可观测性（LLM 主线前提），P3 旧 mock/arbitrate 清理与单策略 shadow baseline 顺延/顺带。下一步：② strategy prompt/kind + v2 observation/read A/B 优先；P3 清理触碰 mock/脚本时做。
- **策略 prompt/kind + v2 observation 接 read（2026-12-18；371 tests；[design-strategy-prompt-v2-read.md](design-strategy-prompt-v2-read.md)）**：`strategy_kind`（rule|classifier|llm，默认 rule）、`load_strategy_prompt`（config.prompt 或 prompt.md；仅策略目录内相对路径；无 prompt→旧 hash 不变；prompt 进 strategy_hash）；`_feature_context` 仅在 `pack.v2` 存在（v2 profile）时追加 `v2` 块，legacy 输入不变；真实 smoke 1 次 v2 read（`/tmp/bs_15m_1h_v2`，ts=1796052600000）成功：raw 669 chars、reasoning 2105、usage in 9585/out 725、finish=stop、prompt 25,499 chars；产物仅 shadow。**观察**：v2 prompt input tokens 明显大于 legacy（v2 digest+全景+图）→ 建议先精简 v2 prompt（nearest S/R/zone 摘要/VP evolution/rv24/LS/OI）再跑 20–40 ts 配对 A/B；LLM/classifier 策略接入仍按测试/策略。P3 清理与单策略 shadow baseline 顺带。
- **v2 read 配对 A/B（2026-12-18；20 ts；[exp-v2-read-ab.md](exp-v2-read-ab.md)；20 次 LLM 调用）**：v2 digest 摘要化后跑：20/20 成功、0 fallback、trace 完整；macro/micro 与 legacy 一致率 85%/75%；但方向准确率仍远低于 base（legacy macro 4/24/48h 27.3/36.4/27.3%，v2 22.2/44.4/33.3%；legacy micro 25.0/37.5/37.5%，v2 12.5/37.5/37.5%；base 55.3/59.2/62.4%；N 小、下跌段）；v2 tokens avg 10,689 in/1,292 out（总 213,792/25,853），prompt 中位 28.8k chars；20 调用 ~146s。**结论：v2 富输入未带来方向提升 → 不支持为方向扩大 LLM/read 投入**；若继续 LLM：先做 prompt 块级 ablation（P0 摘要/去全景/去 zones），优先非方向（波动/风险/regime）任务；P3 清理与单策略 shadow baseline 仍待做。
- **单策略 shadow baseline 重放（2026-12-18；0 LLM；[exp-single-strategy-baseline.md](exp-single-strategy-baseline.md)）**：`scripts/single_strategy_baseline.py` 复制 backtest→`/tmp/bs_single_baseline`（主根不动），复用 legacy read，按策略 `build_decision(single=True)`+`simulate_order`，1/16 抽样 83 ts：vp_trend chosen 9/closed 5、net −1.30R（gross +0.26/fee +1.56）、TP/SL/no_fill 0/5/4、门禁 FAIL；vp_range 0 单（全 HOLD）。**结论**：单策略链路正常，切成单策略本身不产生 edge；vp_range 确认无产出；正式 baseline 需全量/1/4 重跑。P3 旧 mock/arbitrate/legacy patcher 清理暂缓（旧 artifacts/测试仍依赖，单策略路径不依赖；P3b 统一清）；prompt/v2 A/B 已显示方向仍低于 base；不建议为方向扩大 LLM。
- 待补：liquidations（estimator/前向采集）、prior-day/session VP、zone age/acceptance、orderbook/flow probe、1d 上下文。

## 4. 不要再做（已证伪/已决定暂停）

- 不再在 30m/15m/1h 上做参数/exit/风险/入场网格或进化；不再调 `vp_trend`/`vp_range` 参数（`vp_range` OHLC bug 若要修，是未来策略重构的一部分，不是当前方向）。
- 不再做 read 的 LLM/rule/EMA/动量/反转/简单 VP 状态方向搜索；不再花 LLM 预算读盘或做 LLM-as-strategy prompt 迭代（v1 失败 + prompt 过拟合风险）。
- 不按 XAUT 29d VP breakout 线索做策略（OOS 已证伪）。
- 不实盘；不 apply 旧报告；不改主根数据/旧产物；不引入新指标堆叠（CVD/KDJ/BB/KC/OI/LS/funding 目前未证明增量；CVD 阈值从未触发）。
- 若重启 LLM-strategy：必须新假设（如强制 HOLD 纪律/action-only/更强 validator/不同任务）、预注册 prompt、预算上限、OOS；沿用设计稿的 patch 治理，不得自由追加 prompt 规则。

## 5. 还能怎么做（如果未来想重启研究）

**0-LLM、先立假设**：
1. **非方向性目标**：不再预测涨跌，改预测/利用 **波动/区间/风险状态**（OI/LS/funding/CVD/VP 状态 → 未来 realized range/vol），用于风险/仓位/exit 或波动策略；先做 0-LLM 相关/条件收益检验，严格 OOS。
2. **相对价值/配对**：BTC vs XAUT 价差/比值（同属 Spot Margin，可多空；成本 4×0.1% 往返，需大波动）；先 0-LLM 检验协整/均值回归，再考虑成本。
3. **新数据源**：订单簿/大额成交/清算流/资金费率基差/链上/ETF/新闻等（当前系统没有）；先验证数据可得性与增量，再谈策略。
4. **更长周期/更宽风险（4h/1d）**：只有在新信号假设下才做；需 BTC 700–1000d 归档（1d warmup 大）；XAUT 仅 ~8.5 个月历史，1d 不现实。
4b. **主分支路线（阶段 1–3 已做完，No-go）**：见 §3c；不整合、不再投 LLM。
5. **成本结构**：maker/limit-only 费率、更大风险（fee_R↓）、更少换手；需先有毛 edge；不要用 exit/风险调参去掩盖无 edge。
6. **离线 LLM**：仅用于复盘/解释/假设生成/研究，不做逐 bar 交易决策；成本可控、不参与 key/decision。
**框架层面**：继续保留数据前向采集（history 采集器，0 LLM）可选；保留 profile/eval/audit/healthcheck 作为研究底座；把本页作为入口。

## 6. 资产位置 / 重建（`/tmp` 是临时的，可能被清）

| 资产 | 位置 | 重建/说明 |
|---|---|---|
| 主数据根（29.4d 生产/旧产物） | `backtest/` | 不动；BTC/XAUT；audit v3 |
| 60d BTC shadow（rule-read） | `/tmp/bs_shadow`（~31MB） | 从主根复制 BTCUSDT + `backfill_archive --symbols BTCUSDT --total-days 60 --apply` + feature；旧流程 |
| 180d BTC `1h_4h` shadow | `/tmp/bs_1h_4h_legacy`（~28MB） | `BINARY_STAR_DATA_ROOT=/tmp/bs_1h_4h` + `backfill_archive.py --profile 1h_4h --fresh --symbols BTCUSDT --total-days 180 --to 2026-12-10T08:00:00+00:00 --apply` + `feature --all` + 校准（`calibrate_profile.py`）；报告 `exp-1h_4h-*` |
| XAUT 180d 1h/4h raw | `/tmp/bs_xaut_1h_4h`（~2MB） | 同上 `--symbols XAUTUSDT`；`scripts/xaut_vp_oos.py` 用其 1h |
| Pilot 结果 | `docs/notes/evidence/llm-strategy-pilot-results.jsonl.gz` | 归档；原 `/tmp/llm_strategy_pilot/` 可删 |
| 归档缓存 | `/tmp/bn_archive` | 可删；重跑自动下载 |

常用命令：
```
python3 -m src.pipeline.profile list|show|validate|use|init
BINARY_STAR_DATA_ROOT=backtest python3 scripts/system_healthcheck.py
python3 -m pytest tests/ -q
# 重新生成 1h_4h 180d shadow（示例）：
export BINARY_STAR_PROFILE=1h_4h BINARY_STAR_DATA_ROOT=/tmp/bs_1h_4h
python3 scripts/backfill_archive.py --profile 1h_4h --fresh --symbols BTCUSDT --total-days 180 --to 2026-12-10T08:00:00+00:00 --apply
python3 -m src.stages.feature BTC --all
```
（注意：校准后的 `config/timeframes/1h_4h/distill.yaml` 已含阈值；build 前若用旧阈值需重校准；`eval_profile_run.py` 默认 `--profile 1h_4h --data-root /tmp/bs_1h_4h`。）

## 7. 关键限制/注意事项

- 样本：主根 LLM read 仅 29.4d（单崩盘 regime，BTC −43.6%）；60d shadow 也深度下跌（base 24h 下跌 59.6%）；180d `1h_4h` 为 rule-read（无 LLM）；XAUT 期货自 2026-04-01 才有数据（~8.5 个月）。
- 方向基线里 signed net 在下跌市会被空头 beta 夸大；必须看 accuracy vs base、扣费后 net、按周稳定性。
- LLM pilot：单 prompt 版本、单品种/时段、文本快照（无图）、every=2（8h 网格 545 ts）非全 4h、temp 0.2 非确定性（raw 已存可 replay）；validator 0 拒绝说明约束宽松/模型遵守，不代表信号好；no_fill 70% 说明限价选择差。
- 历史报告/旧 audit：v1/v2 与旧口径报告保留但不用于当前评估；v2 报告不可 apply；`15m_1h` 键/哈希兼容，`1h_4h` 及未来 profile 用新 key 体系。
- 本次 tidy 后 `scripts/system_healthcheck.py` 已把“暂停方向交易/LLM”写入结论；README/本页为当前入口。

## 8. 给未来自己的最短提示

> 先读本页 + `docs/evolution-system.md`。除非有**新假设 + 新数据/新市场**，否则不要把“方向/LLM 策略”重新打开；不要再调 30m/4h 参数、不要花 LLM 猜方向、不要实盘。若重启：先写假设与 OOS 方案，再做 0-LLM 基线，最后才批预算；进化 patch 只用有界结构化旋钮/预注册变体，禁止 prompt 自由膨胀。
