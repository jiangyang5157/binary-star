# 策略 + 蒸馏审计（0 LLM、只读）

> 2026-12-17 · 数据：主根 `backtest` BTC/XAUT 29.4d（LLM read，最新 decisions+audits v3）；`1h_4h` 180d shadow（rule read，1089 decisions / 63 audits）。0 LLM；未改策略代码/配置/参数。
> 目的：先找**结构与用法缺陷**，再决定最小改动；不做参数搜索。

## 0. 一句话结论

当前系统实际上是 **`vp_trend`（占订单 95–99%）+ LLM/rule read 定方向**；`vp_range` 几乎不交易；**VP 只被用于挂单/目标价位，没有用来决定 regime/direction**；read（LLM 或 rule=EMA/regime）才是方向来源，而 read 方向≈50%；加上 no_fill 43–53%、MFE≥1R 仅 ~30%、MFE≥2R 几乎为 0 → 现有 exit/参数调整空间很小。**VP 是否有用还没被公平检验**；下一步应该用 VP 来定义 read/regime 并修 `vp_range` 的确认 bug，而不是继续在现有结构上加指标。

## 1. 漏斗与订单（最新 decisions）

| 指标 | BTC 29.4d（LLM） | XAUT 29.4d（LLM） | BTC 180d `1h_4h`（rule） |
|---|---:|---:|---:|
| decisions | 1409 | 1409 | 1089 |
| read.micro=HOLD | 681（48%） | 835（59%） | 812（75%） |
| orders | 222 | 40 | 64 |
| 其中 vp_trend / vp_range | 219 / **3** | 39 / **1** | 52 / **12** |
| 方向 SHORT / LONG | 206 / 16 | 28 / 12 | 37 / 27 |
| read.macro 分布 | DOWN 652 / RANGE 500 / COILING 171 / UP 84 / CHAOS 2 | DOWN 412 / RANGE 552 / COILING 205 / UP 213 / CHAOS 27 | RANGE 348 / DOWN 317 / UP 244 / COILING 180 |
| no_fill | 96/222（43%） | 17/40（43%） | 34/64（53%） |
| closed（tp/sl） | 126 | 23 | 29 |
| tp / sl | 21 / 105 | 3 / 20 | 7 / 22 |
| win% | 27% | 22% | 31% |
| MFE≥1R / ≥2R / ≥3R | 38 / 3–4 / 1（分母 126） | 13 / 4 / 2（分母 23） | 9 / 0 / 0（分母 29） |
| bars_held 中位 | 2 根 15m（30m） | 10 根 15m（2.5h） | ≈?（4h 决策，持仓短） |
| target RR 中位 / max | 1.8 / 36.9 | 1.9 / 12.0 | 1.75 / 31.2 |

**HOLD 原因（BTC → XAUT → 1h_4h）**：
- `vp_range: macro not allowed`：909 / 857 / 741（RANGE 以外不做 fade；但 RANGE 决策也大多被 VA/edge/quality 拒：458 / 506 / 336）
- `vp_trend: LLM micro=HOLD`（或 rule micro HOLD）：681 / 835 / 812 —— **最大闸门是 read.micro=HOLD**
- `vp_trend: no target anchor`：260 / 275 / 179
- `vp_trend: order failed self-validation`：125 / 150 / 46
- `vp_trend: macro not allowed`：118 / 100 / 0
- `vp_range: low-confidence macro read`：39 / 45 / 0
- 结论：`vp_range` 条件过严/几乎无样本；`vp_trend` 的订单主要由 read.micro/macro 决定，其次被 target/validation 拒。

## 2. 具体缺陷（按严重度）

### D1（bug）`vp_range` 的「拒绝 K 线确认」实际失效
- `vp_range/strategy.py` 从 `ctx.features.micro["last"]` 读 `open/high/low/close`；但 `distill` 的 `last` 只写 `close/open_time/volume`（无 OHLC）。
- 于是 `bar_low=bar_high=bar_open=bar_close=price` → `long_reject/short_reject` 恒为真；`touch` 只看 close，不看 K 线 high/low。`require_rejection` 形同虚设。
- 影响：`vp_range` 的「拒绝确认」逻辑从未生效；修好后可能**更少**成交（RANGE 本就样本极少）。修法：在 `distill` 的 `last` 增加 open/high/low（会改 feature/distill 版本；0 LLM 重建）或 `vp_range` 直接从 `ctx.raw.micro[-1]` 取 OHLC（改策略代码 → strategy_hash 变更 → 新 decision/audit；0 LLM 可重建）。
- 另：`quality_lookback_bars` 32 根 micro（当前 8h）vs macro VA 窗口 336 根 1h（14d）——突破检查只看最近 8h，与 VA 的 14d 尺度不一致。

### D2 `vp_range` 实际上没在跑
- BTC 29.4d 只有 3 单（XAUT 1 单），1h_4h 180d 12 单（6 closed，−1.67R）。RANGE 决策有 500（BTC）/348（1h_4h），但 VA 内+靠近边缘+未破+拒绝+宽度条件叠加后几乎不剩。
- 因此当前系统结论基本 = `vp_trend` 的结论；`vp_range` 的「震荡 fade 有效吗」**尚未被验证**。

### D3 方向/regime 来自 read，不是 VP；VP 只用于价位
- `vp_trend`：方向/regime 完全来自 `read.macro/micro`；VP 只用于「最近 micro 结构位」入场与「最近 macro 结构位」目标 + ATR 止损。
- `vp_range`：regime 来自 `read.macro=RANGE`；VP 用于 VA 边界/宽度/质量；但 read 的 RANGE 判定（LLM 或 rule 的 EMA/regime）不是 VP 判定的。
- **rule read 完全不用 VP**：只用 macro EMA9/50 + regime booleans + micro EMA9/21/RSI/close；它却是 60d/180d 基线（P0-3 rule ≈/优于 LLM）。所以「VP 不如 EMA/均线」这个判断**还没被测过**：VP 目前没参与方向/regime。
- 观察到 VP 状态有一定区分度（BTC 已平仓样本）：SHORT 且价格在 macro VA 内：77 单、胜率 30%、−7.8R；SHORT 且已在 VAL 下方（追空/破位）：39 单、胜率 18%、−21.8R；SHORT 在 POC 上方：8 单、胜率 25%、−1.5R。样本小，但提示「**用 VP 位置过滤/定义 regime**」值得预注册测试，而不是只把 VP 当价位用。

### D4 入场机制：限价单在结构位 + 远距离 → no_fill 43–53%，且逆向选择
- `vp_trend` 限价挂在最近 micro 结构位（POC/VAH/VAL/HVN/LVN），`max_entry_distance_atr=2.5`；`no_fill` 43%（BTC）/53%（1h_4h）。
- 成交的往往是价格真回到了该位；未成交占近一半订单，使样本进一步缩小；market 单极少（LLM micro=MARKET 仅 6/1409；规则 read 无 market）。
- `E1` 里 `max_entry_distance_atr=1.0` 把 accepted 亏损从 −29.8 缩到 −19.28（60d shadow），方向对但仍负；说明「少而近」可能优于「多而远」，需要和 VP 过滤一起测。

### D5 目标/exit 与「大目标」名不副实；MFE 分布显示多数单从未到 1R
- `vp_trend` 的 `target_source=macro` 实际取**最近的 macro 结构位**（`macro_targets[0]` / `[-1]`），不是「大目标」；`micro` 同理取最近；两者差异可能只是「哪套 VP 位更近」。
- 实际：TP 21 vs SL 105（BTC）、3 vs 20（XAUT）、7 vs 22（1h_4h）；MFE≥1R 仅 30–31%；MFE≥2R 3–4/126、0/29 → `partial_tp @2R` 几乎从不触发；BE/trail @1R 只覆盖 ~30% 单；`bars_held` 中位 2 根 15m（BTC）→ 大多数单很快止损/离场。
- 因此：**先修入场/方向（read/VP），再谈 exit/target**；否则只调 exit 是在 ~30% 的样本上优化，且 60d 已证明不稳健。

### D6 蒸馏产出大量「没用于决策」的东西（less is more 的证据）
- 策略实际用：VP structure（POC/VAH/VAL/HVN/LVN）、ATR（micro/macro）、raw micro（vp_range 拒绝确认，且目前读不到 OHLC）、read.macro/micro/confidence。
- 策略**未用**：EMA[9,21,50,200]（只用间接经 read）、RSI（经 read）、KDJ、Bollinger、Keltner、CVD、volume_participation、volatility_expansion、squeeze（仅经 regime 布尔进 rule read）、trend_intensity（经 regime/rule）、OI/LS/funding（仅进 LLM feature JSON；rule/策略都不用）、HVN/LVN 用于价位、liquidations 为空。
- rule read 用：regime（IS_TREND/STRONG/CHAOS/SQUEEZING）、macro EMA9/50、micro EMA9/21/RSI/close；**不用 VP、CVD、KDJ、BB、KC、vol、OI/LS/funding**。
- `cvd_intensity_threshold=0.25` 在 legacy 与 1h_4h 都从不触发（2 个周期占比均≈0）→ CVD 目前是纯冗余；`HAS_VOLUME_SURGE`、`HAS_RETAIL_*`、`HAS_ABSORPTION_RISK` 无策略/规则使用。
- 结论：不是「算得多=有用」；当前真正影响决策的只有 **VP 结构 + ATR + read**。要加 CVD/量能/RSI，必须**先有明确假设**（例如「VP 突破/接受 + CVD 同向」）并做增量检验；否则只会让 read/策略逻辑更乱。

### D7 「edge」高度依赖少数大赢家 & 样本脆弱
- 订单 RR 中位 1.8 但 win 27%、MFE≥2R 极少；存在 max RR 36.9/31.2 的极端单；P0-5 已示 28d 近门禁候选在 60d/周窗/6 折/bootstrap 不稳健；E0 显示 gross≈+0.05R/笔 vs fee≈0.59R/笔。
- 1h_4h 180d：accepted 24 单，gross +0.11R/笔，fee +0.41R/笔，所有折/周窗负，P=0.031。
- 结论：没有稳定毛 edge；**不要**把希望寄托在 exit/参数或少数离群单上。

## 3. 建议的下一步（最小假设，预注册；0 LLM 先做）

优先级从高到低（先 VP/read/入场，后 exit/特征；避免大网格）：
- **H1（最高）VP 定义 read/regime**：用 VP 结构替代或补充 rule read：macro 用「价格相对 VA/POC 的接受/拒绝 + VA 位置/斜率 + 结构破位」判 TREND/RANGE；micro 用「边缘/拒绝/接受」判 LONG/SHORT/HOLD；保持 **VP + ATR 最小集**。在 60d shadow 与 1h_4h 180d 上 0 LLM 对比现 rule/LLM read；直接检验「VP 比 EMA/均线靠谱吗」。
- **H2 修 `vp_range` 确认 bug + 单独评估**：修 OHLC 来源后，在 RANGE 决策上单独评估 `vp_range`（不看 vp_trend）；与 H1 的 VP-range 定义合并；若仍无 edge → 放弃 VA fade 或重做。
- **H3 入场机制**：限价>2 ATR 太远 → 对比「限价 ≤1 ATR / 小回撤」与「突破/市价确认」；结合 H1 VP 状态（例如避免价格已在 VAL 下方追空）；看 no_fill/毛 edge 是否改善。
- **H4 目标/exit 最后**：修「macro 目标=最近位」语义（明确目标应是哪个 VP 位/多少 RR）；BE/trail/partial 在 H1–H3 有毛 edge 后再调；先别动。
- **H5 特征做减法/加法纪律**：KDJ/BB/KC/CVD 等未用项先不进入策略/规则；若要加（CVD/量能/RSI），一次只加 1 个、带明确方向假设、必须显示增量；CVD 阈值需先让它能在样本触发。LLM read 暂不投。
- **H6 修复 MAE/MFE 口径疑点**：当前 audit 里部分 SL 单 `mae_r=0`、`mfe_r=0`（可能只统计 bar 边界/已平仓快照），做 MFE 统计前先确认 simulate 的 MAE/MFE 定义。

## 4. 与「周期参数」的关系
- 策略内 bar 数参数已移出：`vp_range.quality_lookback_bars` 从 `config/strategies/vp_range/config.yaml`（及 schema/进化白名单）移除，改由 profile 的 `quality_lookback_minutes: 480` 换算（15m_1h→32 bars；1h_4h→8 bars）；15m_1h 的 strategy_hash `89191ec3b014` 不变。
- 其余策略参数（ATR 乘数、R/R、ratio、布尔、`target_source`/`allowed_macro`）**语义上与周期无关**，保留为共享默认；需要按周期调整时用 `profile.strategy_overrides` 覆盖（如 `allowed_macro`、`min_rr`、风险宽度）。
- **跨 profile 写回风险**：进化/apply 会改共享 `config/strategies` 与 `config/execution`，目前只在 15m_1h 开放（非 legacy profile 的 evolve/apply 已加 guard）；若未来要在 1h_4h 等 profile 上进化，需要把 patch 写到该 profile 的 `strategy_overrides`（profile-scoped patch），否则会污染 15m_1h。
- `vp_trend` docstring 里仍写「15m/1h」；改 docstring 会改 AST→strategy_hash→现有 decision 全部变旧版本（0 LLM 可重建，但不要顺手改）；等策略重构时一起做并视作新策略版本。
