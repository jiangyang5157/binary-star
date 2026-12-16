# 阶段 1–3 综合报告：借鉴主分支（Sniper gate + LLM classifier + 确定性几何/veto/审计）在本分支的实验

> 2026-12-17 · 授权：用户指示直接做阶段 1、2、3（0-LLM 先行；LLM 预算自行判断）。只读 shadow，未改生产数据/旧策略/配置；无实盘。
> 代码：`scripts/stage1_factor_gate.py`、`scripts/stage2_geometry_engine.py`、`scripts/stage3_llm_classifier.py`；prompt：`config/prompts/classifier_master.md` + `classifier_brief_sniper.md`；报告：`exp-stage1-factor-gate.md`、`exp-stage2-geometry-engine.md`、`exp-stage3-llm-classifier.md`；原始 LLM 结果归档 `docs/notes/evidence/llm-classifier-wake-results.jsonl.gz`。

## 结论（先看）

**No-go：三阶段均未发现可覆盖成本/稳健的 edge；不整合进生产；不再追加 LLM/参数/prompt 预算；维持暂停方向交易、保留研究平台。** 这轮验证了「主分支的方法论（gate 控成本 + LLM 只选方向/模板 + 确定性几何/veto/审计）」是可工程落地的；但**在 BTC/XAUT 的现有数据、成本（0.1%/边、小止损）与这些因子/模板下，毛 edge ≈ 0，费用占主导**，与之前所有审计及主分支自身小样本/离线负期望一致。问题不是架构，而是**没有可预测的方向/入场信号**。

## 阶段 1：因子映射 + Gate 反事实（0 LLM）

- 数据：BTC 29.4d（15m/1h，1409 ts）、XAUT 29.4d（1409）、BTC 60d shadow（2881）、BTC 180d 1h_4h（1089）、XAUT 180d 1h_4h（1089；本轮补建 feature）。
- 映射主分支 14 个因子家族：flow（cvd_momentum、cvd_divergence、large_trade、volatility_surge）、structure（boundary_fade、vp_breakout、vp_poc_side、range_fade、wick_momentum）、trend（trend_regime、ema_macro_9_50）、positioning（LS/funding 极值反向）、meanrev（rev_4h/24h）；阈值用数据集内分位（不照搬 main 硬编码）。清算簇/leader_sync 暂缺（我们 liquidations 为空；跨品种未接）。
- **单因子**：绝大多数无稳定 edge；个别表面好看但 OOS/周窗不稳：
  - XAUT 29d 的 cvd_momentum（24h 65.5%）、boundary_fade、positioning_extreme 在 **XAUT 180d OOS 衰减/消失**：cvd_momentum 24h 55.3% 但 net −0.02%；boundary_fade 64.8%（n=54）net +0.14% 但 h1 +0.45/h2 −0.17、周正 69%（小样本）；positioning 55.5% net −0.08。
  - BTC 29d/60d 的 positioning_extreme（24h 63.4%/+1.90%、53.2%/+0.74%）在 **BTC 180d 不成立**（49.4%/+0.17%、周均 −0.17%）；是下跌市偏空 beta/regime 效应。
  - BTC 180d：cvd_momentum 24h net +0.45% 但周正 40%、h1 +0.01/h2 +0.90；rev_24h 准确率 56.2% 但 net −0.41%；vp_breakout 51.5% net +0.11 周均 −0.32%。
- **Gate 反事实**：我们的因子较密，照搬 main 的 confluence/act 阈值 wake 率 90–100%（无过滤意义）；用**分位阈值**可把 wake 压到 10–20%（如 top10%：BTC 29d 142、XAUT 29d 148、BTC 60d 289、BTC 180d 110、XAUT 180d 110）但**被选中子集无稳健 edge**：BTC 180d 24h 略正（G6 +0.60%/51.1%、G7 +0.79%/48.2%、G9 +1.13%/49.0%）但 4h 多数负、周均负（−0.29~−0.32%、正周 19–35%）；XAUT 180d 全部负；BTC 29d/60d 偏差。
- 结论：**因子/gate 只能作为降 LLM 成本的过滤器（可把调用降到 ~10–20%），不能提供选股式 alpha**；无稳健 gate 可用。

## 阶段 2：确定性模板/几何/否决引擎（0 LLM）

- 按主分支 Phase-1 实现（不改生产）：模板 `pullback` / `dle_mean_reversion` / `hit_and_run`（不复活 momentum/sweep/liquidity_hunt）；atr=macro ATR；buffer 0.75 ATR；max entry 1.2 ATR；min RR 1.0/1.2（chaos×0.65）；锚点=POC/HVN/LVN；目标=VAH+上方节点 / VAL+下方节点；无锚点/太远且强趋势→market+kinetic（1.0 ATR）；ORDER_PHYSICS/距离/RR 硬校验；方向/模板由**确定性规则**选（非 LLM）。
- 结果（默认 ExitPolicy；括号为纯 SL/TP 静态止盈止损）：
  | 数据集 | orders/closed | net | gross / fee | win% | 方向 4h/24h |
  |---|---|---:|---|---:|---|
  | BTC 29.4d | 162/92（107/62） | **−21.97R**（−14.05） | +4.54/+26.51（+3.85/+17.90） | 32.6（32.3） | 48.6/55.4 |
  | XAUT 29.4d | 107/69（87/53） | **−55.58R**（−32.32） | −5.03/+50.55（+1.72/+34.04） | 29.0（28.3） | 51.9/50.1 |
  | BTC 60d | 286/162（172/97） | **−66.44R**（−22.58） | +3.92/+70.36（+13.53/+36.11） | 25.3（36.1） | 49.2/51.1 |
  | BTC 180d | 307/108（216/78） | **−34.77R**（−41.19） | −5.07/+29.70（−19.31/+21.88） | 25.0（24.4） | 48.8/50.0 |
  | XAUT 180d | 296/89（259/78） | **−60.70R**（−61.10） | −6.96/+53.74（−13.81/+47.30） | 27.0（26.9） | 49.8/48.5 |
- 所有数据集、两套 exit 口径均 FAIL 门禁；**毛 edge≈0 或负**（best BTC 29d gross 约 +0.05R/笔），费用（0.2–0.7R/笔）直接压穿；TP/SL 分布差（如 BTC 180d TP 10 / SL 98）；模板中 pullback/dle 均负；未平仓/未成交高（no_fill 40–70%）；拒绝原因主要是 `too_far`/`no_target`/`no_anchor`/`rr_low`（大量事件造不出合规计划）。
- 与之前 vp_trend/vp_range 及 rule 基线一致：**换几何/换模板/换 exit 规则无法创造不存在的毛 edge**。主分支自己的离线/小样本也显示模板弱（momentum 10% 胜、sweep 0/15、pullback 负期望）。

## 阶段 3：小预算 LLM Classifier（gate WAKE 才调）+ 确定性几何（209 次调用）

- 事件：阶段 1 G9（sparse 因子、top10% confluence、act>=2）在 BTC 180d（98 个 wake）+ XAUT 180d（111 个 wake）= **209**；只在这些事件调 LLM（`deepseek-flash`，temp 0，JSON；prompt = `classifier_master.md` + `brief_sniper.md` + snapshot；prompt_hash `c985f242dda9`；不调 prompt）。**209/209 成功，0 API/解析失败**；tokens in **343,600** / out **170,304**（约 514k tokens，成本很低，个位数美元以下；111 秒，8 并发）。
- 行为：LLM 明显偏 `pullback`（BTC：BULLISH pullback 25 / BEARISH pullback 44 / NEUTRAL 17 / hit_and_run 10 / dle 2；XAUT：BULLISH pullback 9 / BEARISH pullback 75 / NEUTRAL 20 / dle 5 / hit 2）；对趋势/结构规则的遵守经由 V3/V5 拒绝，但大量事件被几何拒绝 `no_target`（BTC 64、XAUT 72）——我们的目标锚点（VAH+节点）在价格处于 VA 外/极值时经常为空；最终有效订单极少。
- 结果：
  | 数据集 | LLM orders/closed | LLM net | 同事件确定性方向+同几何 net | 方向准确率 | 门禁 |
  |---|---|---:|---:|---|---|
  | BTC 180d | 5/3 | **−2.61R**（gross −1.82/fee +0.79） | **−3.98R** | 4h 33.3%（2/6）· 24h 50.0%（3/6） | FAIL |
  | XAUT 180d | 9/4 | **−4.19R**（gross −1.52/fee +2.67） | **−2.35R** | 4h 55.6%（5/9）· 24h 44.4%（4/9） | FAIL |
- 样本极小（有效订单 5–9、closed 3–4），**不能证明 LLM 有方向/模板选择 edge**；也没有优于同事件确定性规则方向（BTC LLM 略好但 n=3；XAUT 更差）；大量 `no_target` 使 gate+geometry 组合过不了执行门槛。结合旧 LLM-as-strategy（自由订单）与 read 审计：**当前模型/输入下，LLM 方向≈随机**，classification 形式不改变这一点。
- 成本判断：本轮 209 次仅 ~0.5M tokens（远低于上次 LLM 直单 3.9M）；**预算不是瓶颈，信号才是**；因此**不再追加 LLM 预算**。

## 限制 / 归因（避免过度外推）

- 我们无清算簇/leader_sync 数据（main 有 liquidation estimator/radar；我们 liquidations 为空）；hit_and_run 退化为 kinetic；目标锚点只用 macro VAH + macro HVN/LVN（main 的 anchors_above/below 来自其完整观察，可能含更多节点）；无 micro anchors/target 合并 → 阶段 2/3 的 `no_target`/`too_far` 偏多，可能低估模板触发率；但即使把触发率提高，阶段 1/2 的毛 edge≈0 与方向≈50% 意味着费用仍会压穿。
- 阶段 2 的方向/模板是确定性代理（pullback=trend intensity 符号；dle=POC 反向；hit=CVD/bar），不是 LLM；阶段 3 才是 LLM。两者都没 edge。
- 阶段 1 的 CVD divergence 条件过严（n≈1–4）；cvd_momentum 用我们 feature 的 `cvd_intensity_ratio`（数值尺度与 main 不同），阈值用分位；OI/LS/funding 方向弱（与 E3 一致）。
- 我们未启用 main 的 front-run 偏移（当前 main 代码也未见实际使用）、confidence 评分未参与筛选（仅作 veto/审计），Guardian 执行层未接；这些不改变「毛 edge≈0」的结论（只影响执行/成本）。
- 样本 regime 限制：29d/60d 为下跌/震荡段；180d 1h_4h 为 BTC 熊/震荡；XAUT 180d 仅 8.5 个月；不能排除其他市场/时期/数据源。

## 决策与下一步

1. **不整合**任何阶段 1–3 组件进生产；保留为研究脚本/报告（可复现）；不实盘；不再花 LLM/参数/prompt 预算。
2. 继续维持 [长期记忆](long-term-memory.md) 的暂停结论；若未来重启，优先**换问题/换数据**而不是换模板/调参：
   - 非方向性（波动/风险/regime 预测）；相对价值（BTC/XAUT）；订单簿/清算流/leader 等新数据源；
   - 或先补全 main 式观察面（清算簇估计器、更多结构节点、micro anchors）再做一次 0-LLM 诊断——但必须先有因子/数据层面的毛 edge 证据，才值得再开 LLM 预算。
3. 可保留的工程资产：阶段 1/2/3 脚本 + prompt + 归档结果，作为将来「gate → classifier → 确定性几何 → veto → eval_v2」的基线实现。

## 复现

```bash
# 阶段1（0 LLM；含 XAUT 180d feature 已建在 /tmp/bs_xaut_1h_4h）
python3 scripts/stage1_factor_gate.py
# 阶段2（0 LLM）
python3 scripts/stage2_geometry_engine.py
# 阶段3（约 209 次 LLM；~2 分钟；需 DEEPSEEK_API_KEY）
python3 scripts/stage3_llm_classifier.py --workers 8
```
