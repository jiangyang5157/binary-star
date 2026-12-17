# 蒸馏 v2 设计：VP 支撑/阻力区 + derived 序列 + flow/micro（侧车收集层）

> 2026-12-17 · 目的：在**不动 legacy feature/read/strategy/键**的前提下，先把「有价值、可算、可验证」的蒸馏数据收集起来；LLM 进不进、order 用不用，由后续 0-LLM 诊断 + 策略测试决定。
> 实现：`scripts/distill_v2_probe.py`（原型/收集）；诊断：[exp-distill-v2.md](exp-distill-v2.md)；样本：`docs/notes/evidence/distill-v2-sample-*.json`；数据：`/tmp/distill_v2/<dataset>.jsonl.gz`（5 个数据集，~7.8k ts，约 5.6MB gz）。

## 1. 为什么做侧车（不直接改 feature）

- 现有 `feature` 的 key = `(window hashes, distill_version)`；`15m_1h` 是 legacy 数据根，**改 distill 字段会改 key / 破坏旧 read/decision/audit 兼容**。
- 现有 `window_at` 把 derived 截断到 profile lookbacks（如 OI 4 行、LS 1 行、funding 1 行），**raw 里的 5193 行小时 OI/LS、621 行 funding 没被用上**。
- 所以 v2 先做**侧车数据层**：只读 raw history + 现有 feature 的网格/ATR/regime；输出独立 `distill_v2` 记录，自带版本与字段；等测试证明有价值后，再决定：
  1. 升级为新 profile/scheme 的 `feature/distill`（legacy 根保留旧 v1）；
  2. 或作为 LLM observation 的输入（与 feature 分开，不污染策略 key）；
  3. 或仅保留为研究数据，不进生产。

## 2. 数据内容（每 ts 一条）

### 2.1 VP 支撑/阻力区（核心新增）
- 计算：`VolumeProfileAnalyzer`（与 feature 同配置：VA 0.68、300 bins、HVN/LVN 阈值 0.3/0.1、gap 0.5 ATR、最多 5 节点）。
- 窗口：**macro 当前窗口** + **macro 上一等效滚动窗口**（同一 lookback 向前平移一个窗口）+ **micro 当前节点**（来自 feature structure，ATR 宽度 ±0.25）；后续可加 previous-day/session、prior micro。
- 每个 HVN/LVN 节点扩展为**区间 zone**：按 profile 直方图邻接 bin 扩展（HVN：volume ≥ 0.3×max；LVN：≤0.1×max），输出 `low/high/center/width_atr/strength/volume_share`。
- 每个 zone 算：`side`（现价上方=resistance，下方=support，内部=at_price）、`dist_atr`、`touches/holds/breaks/last_touch`（最近 120 micro bars 内触碰统计：support 收盘>上沿=hold、<下沿=break；resistance 对称）、`role`（broken/support/resistance）。
- `vp.evolution`（macro 当前 vs 前窗）：`poc_shift_atr/vah_shift_atr/val_shift_atr/va_width_chg_atr/va_overlap/price_vs_va`。
- `vp.nearest_support / nearest_resistance`：现价上下最近的 zone（含 source/type/strength/touches/holds/breaks/width/dist_atr）。

### 2.2 derived 序列（之前被截断的 raw 全部利用）
- OI：`last`、`delta_pct` 1h/4h/24h、7d 分位、24h delta 的 z（历史窗口）。
- LS ratio：`last`、1h/4h/24h 变化、7d 分位、z。
- funding：`last`、24h 均值/累计、7d 分位、距上次结算小时数。
- liquidations：当前 raw **缺失**，显式 `available: false`；不伪造；后续用 estimator/新采集（见 §5）。

### 2.3 flow / micro（现有 K 线可算）
- 收益：1/4/8/24 bar。
- taker/CVD：最近 bar taker imbalance、CVD proxy 4/8/24（quote-weighted taker imbalance）、8-bar 价格-CVD 背离（bull_div/bear_div）。
- 大单：`avg trade quote = quote_volume/trades` 的 30-bar z、当前均值。
- 量能：quote_volume 30-bar z、feature volume participation。
- 蜡烛：CLV（收盘位置）、上/下影占比、body、wick_skew。
- 波动：24-bar realized vol、24-bar range/ATR、range 位置、ATR micro/macro。
- RSI/trend：RSI、micro/macro trend intensity。
- regime：原 feature 12 布尔（供上下文/分组）。

### 2.4 记录 schema（简）
```json
{"dataset":"btc_180d","symbol":"BTCUSDT","ts":...,"price":...,"atr_macro":...,"atr_micro":...,
 "vp":{"zones":[{...}],"evolution":{...},"nearest_support":{...},"nearest_resistance":{...},"support_count":..,"resistance_count":..},
 "flow":{"ret":{...},"taker":{...},"large_trade":{...},"volume":{...},"candle":{...},"volatility":{...},"rsi":{...},"trend":{...}},
 "derived_series":{"oi":{...},"ls":{...},"funding":{...},"liquidations":{"available":false,"count_24h":0}},
 "regime":{...},"fwd":{"4":...,"24":...}}
```

## 3. 本轮 0-LLM 诊断结论（详见 exp-distill-v2.md）

- 覆盖：5 数据集（BTC/XAUT 29d、BTC 60d、BTC/XAUT 180d；共 ~7.9k ts）；zones 平均 17–20 个/ts；nearest support/resistance 覆盖 68–88% / 91–100%；OI/LS/funding、flow 字段 100% 覆盖；liquidations 全缺（available=false）。
- **VP 区作为支撑/阻力**：
  - 180d：resistance 4h“守住上沿”61.8%、24h 27.1%；support 4h 51.5%、24h 22.4%；方向收益近 0（±0.1% 内）→ **区间有“触碰/守住/突破”结构，但不自带方向 edge**。
  - 29d/60d（下跌 regime）：support 做多方向为负、resistance 做空方向为正（24h 方向为正 59–61%、+0.8–1.1%）；这是下跌市偏空 beta，不是 zone alpha；180d 同口径不成立。
  - **prior 窗口 zone**：60d resistance prior n=57：24h 方向正 94.7% / +1.74%（诱人但小样本 + 下跌段）；XAUT 29d prior n=14/32；180d prior resistance 方向为正 42%/34%（不成立）→ 目前**不稳健**，不能当信号，只能作 LLM 语境/候选目标池。
- **derived/flow 与未来**（Pearson；仅描述）：
  - `LS last` 与未来收益负相关（BTC 29d −0.30、BTC 60d −0.21、BTC 180d −0.22、XAUT 29d −0.27）、与未来 |收益| 正相关（+0.28~+0.42）→ LS 更像**波动/反向风险指标**，不是方向信号；与“散户极端”一致。
  - `OI delta24` 与未来 24h 收益负相关（BTC 29d −0.39、60d −0.25、180d −0.10），与 |收益| 正相关（+0.17~+0.29）→ regime 依赖（下跌市 OI 增→跌）；可作风险/波动语境。
  - `rv24` 与未来 |收益| 强正相关（+0.23~+0.41）→ 波动聚集，可用于风险/仓位/目标；`cvd8` 弱正（+0.04~+0.11）；`large_trade_z`、`funding`、`wick_skew` 在 180d/29d 不稳定。
  - 结论：**derived（LS/OI/rv）对“波动/风险/regime”有信息；对方向仍弱**；与之前 E3/方向审计一致。
- 对 LLM/order 的含义：
  - VP zones 适合作为 **LLM 的结构语境 + order 层的候选锚点/目标/止损位**（例如 support 上方入场、stop 在 zone 下沿外、target 下一个 zone），可缓解之前 `no_target`/`too_far`；
  - 但不建议把“zone 触碰=交易信号”直接写成策略；prior-zone 线索需更多样本/OOS；
  - LS/OI/rv 可作为 LLM 的**风险/波动上下文**，或策略的风险过滤器（非方向）。

## 4. 进 LLM / order 的门槛（按测试结果与策略决定）

- **不直接进 LLM**：先做 0-LLM 验证（已开始）；LLM 输入只加入有诊断价值/策略会用到的字段（避免把 20 个 zone 全塞进去）。
- **order 层候选化**：如果策略要用 S/R，先定义 zone 候选几何（锚点/止损/目标）并 0-LLM 回测；验证后再让 LLM 在候选方向/模板/zone ID 中选（LLM 不写价格）。
- **feature/distill 正式化**：若 v2 字段被证明有用，建新 distill scheme/profile（非 legacy）并重跑 shadow；legacy `15m_1h`/旧键不动。
- **LLM raw 层修复**（上一轮审计）仍待做：raw response/reasoning/usage/finish_reason/prompt/observation 落盘、空/解析失败重试不缓存、参数进 key；在重新启用 LLM 前完成。

## 5. 缺口 / 下一步

- 缺：liquidations 历史（`available:false`）；orderbook/大单 flow probe/2min bar；prior-day/session VP 与 prior micro；zone 的 age/首次形成时间、接受度（时间/成交量在区内）更精细；多品种仅 BTC/XAUT。
- 下一步（按顺序）：
  1. 深化 0-LLM 诊断：zone 强度/触碰/acceptance/width 分组 + 控制距离/regime 的对照；prior 窗口 OOS；LS/OI/rv 的波动/regime 条件价值；
  2. 决定哪些字段进 feature/distill v2（新 scheme）与 LLM observation；建 v2 observation 快照落盘；
  3. order 层：候选几何（zone 锚点/目标/止损）+ 策略回测（0-LLM），再决定 LLM 是否/如何参与选择；
  4. liquidations estimator 或前向采集；1d/更高周期上下文；必要时补 5m。

## 6. 深化诊断后的字段取舍（2026-12-17，详见 exp-distill-v2-deep.md）

- **保留为 P0 风险/波动语境**：`rv24`（5/5 数据集高波动分位→未来 |收益| 更高，前后半段一致）、`ls_last`（高 LS→|收益| 更高且收益偏低，5/5；180d 半段不稳）、`oi_delta24`（4/5 |收益| 更高，regime 依赖）。用途：LLM 风险上下文、策略风险/仓位/波动过滤，**不作方向信号**。
- **VP 区**：当前窗口 zone 对置换安慰剂的 S/R 优势不稳定；prior 窗口 support 在 XAUT 29d/BTC 180d 略好（60.4% vs 28.1%；68.5% vs 44.6%）但 BTC 60d 反向 → 仅作 LLM 结构语境 + order 候选锚点/目标/止损池，**不作独立信号**；`strength_hi` 略优但不一致；完整 zone 列表留作数据，不整包塞 LLM。
- **低价值/暂缓**：`cvd8` 弱、`funding_last` / `large_trade_z` 跨数据集不一致；`liquidations` 仍缺（下一步 estimator/前向采集）。
- **下一步**：① zone 锚点候选几何 0-LLM 回测（可执行性/费用/RR/保护，而非期待 edge）；② 把 P0/P1 字段落进 feature v2 / LLM observation（新 scheme，legacy 不动）；③ 重开 LLM 前修 raw 可观测性（raw/reasoning/usage/observation 落盘、失败不缓存、参数进 key）。

## 7. zone 候选几何 0-LLM 回测（exp-zone-order-probe.md）后的设计结论

- zone 边界可作限价入场、区间外止损、对侧 zone 目标：built/成交率/结构 RR 提高（fade 成交 65–85%，avgRR 1.7–5.7），但**默认窄止损让 fee_R 失控**（BTC 29d zone_fade fee +93.61R / net −78.90R；BTC 60d fee +261.48R）；加 `min_risk_atr=1.5`（对齐 main `stop_loss_buffer_min`）后亏损收敛但仍全负，且**不优于 ATR 基线**（BTC 180d −8.77 vs −8.75；BTC 60d −35.87 vs −36.63）。
- XAUT 因 ATR 小 + taker 0.1%/边，单笔 fee_R 可接近/超过 1R → 1h/4h 结构上不可行，需加宽止损/加长持有/maker/或放弃该品种。
- **order 层硬性要求**：候选几何必须带 **成本感知约束**（最小风险距离/最小 risk%、fee_R 上限、成本后 RR、目标覆盖费用）；否则只是“高 RR 的亏钱单”。
- 需要方向/选择 edge（目前仍无）；LLM 参与只在候选集/方向上，不能替代 edge。下一步：fee_R 约束下候选几何 + 过滤 → P0/P1 进 feature v2/observation → 修 LLM raw 可观测性 → LLM 小规模选择实验。

## 8. 成本感知候选几何探针（exp-cost-aware-order-probe.md）后的设计结论

- 原始 zone 候选 risk% 仅 0.19–0.48%、fee_R 0.41–1.03R → 必须加成本 floor：`min_risk_atr=1.5` + `min_risk_pct`（0.8/1.2/2.0%）+ `fee_R≤0.25/0.17/0.10` + `net_rr≥0.8/1.0`；target 优先对侧 zone，不足则 measured 满足 net RR。
- 约束后净亏大幅收敛（C1/C2/C3），但 60 行仅 5 行 net 为正且全部 gate FAIL、折/周窗不稳；ATR 基线多数持平或优于 zone → **成本约束是硬门槛，但不产生 edge；zone 无稳定增量**。
- XAUT 修正：1.5 ATR 下 fee_R≈1R 不可行；需 risk 1.2–2.0% 价格（宽止损）才降到 fee_R≤0.17，且仍全负；非绝对不可做，但当前不优先，需单独假设（更长持有/maker/策略）。
- **order 层定稿方向**：成本感知硬门槛（min risk% / fee_R / 成本后 RR）必须内置；名义 RR 不作标准；在找到选择 edge 前不再扩几何参数；下一步：P0/P1 蒸馏落 feature v2/observation → 修 LLM raw 可观测性 → 小规模 LLM 选择实验（进不进按测试/策略决定）。

## 9. Feature v2 落地（2026-12-18；新 scheme，legacy 不动）

- **代码**：`src/pipeline/distill.py` 在 `schema_version >= 2` 时附加 `FeaturePack.v2`；`src/stages/feature.py` 输出 `features.v2`；`tests/unit/test_distill_v2.py` 验证 legacy 输出不变 + v2 字段。
- **新 profile**：`config/timeframes/15m_1h_v2/{profile,distill}.yaml`、`1h_4h_v2/{profile,distill}.yaml`；`key_era: profile`、`schema_version: 2`、derived lookbacks OI 30h / LS 30h / funding 168h；`read.mode: llm`（尚未跑 read）。
- **v2 内容**：`features.v2 = {version:2, flow, derived_series, vp}`：
  - flow：ret 1/4/8/24、CVD/taker 4/8/24 + divergence、large_trade z、volume z、wick/CLV/body、rv24/range/range_pos、rsi；
  - derived_series：OI 1/4/24 delta + pct、LS delta/pct/z、funding last/mean24/sum24/pct、liquidations available/count；
  - vp：macro/micro 的 poc/vah/val/va_width_atr、zones（low/high/width_atr/strength/volume_share/side/dist_atr/touches/holds/breaks/last_touch/role）、nearest_support/resistance；`prior` 侧车才有（feature 窗口仅当前窗）。
- **构建**：`/tmp/bs_15m_1h_v2`（BTC 1411 / XAUT 1410 ts）、`/tmp/bs_1h_4h_v2`（BTC/XAUT 各 1089）；`scripts/feature_v2_stats.py` 统计：[exp-feature-v2.md](exp-feature-v2.md)。v2 覆盖 100%（flow/rv24/cvd8/OI/LS/funding）；zones 平均 6.3–7.4；nearest S/R 覆盖 52–74% / 76–100%；liquidations 仍缺。
- **兼容性**：legacy `15m_1h` / `1h_4h`、旧 feature/read/decision/audit 键与输出不变；`test_timeframe_profile` 更新 profile 列表（新增两个 v2 profile）；342 tests pass。
- **边界**：v2 目前只落 feature；read/LLM observation/策略尚未切到 v2；prior-window zones/完整 zones 仍在侧车 distill_v2；下一步 raw 可观测性修复 → observation/read A/B → LLM 选择实验（按测试/策略决定是否引入 LLM）。
