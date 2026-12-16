# 主分支（main，双子星 BinaryStar）Session/LLM 抓方向与下单方式分析 + 借鉴计划

> 2026-12-17 · 分析对象：`main` 分支 HEAD `70795801`（+ 其历史；`develop` 是我们当前分支）。分析期间只读 main，未在 main 上改动；分析后回到 `develop` 记录本报告。
> 目标：弄清「之前双子星 session LLM 怎么抓方向和单子」；提炼可借鉴的 LLM 逻辑；给出在**保住我们多周期 profile / 进化 / 蒸馏架构**前提下拿过来最有价值部分的计划。

---

## 0. 先纠正一个记忆点：双子星有两代「LLM 给单子」方式

| | **旧（Phase-1 重构前，`c7c9065c^` / 2026-12-12 前）** | **新（当前 main，`70795801`）** |
|---|---|---|
| LLM 角色 | **Session Analyst 直接给交易蓝图**（方向 + entry/tp/sl） + **Critic LLM 对抗审计**（18 个 CRITIC_CODES，可 TERMINAL 否决） | **单次分类器**：只输出 `{direction, template, thesis}`，**不输出任何价格** |
| 方向 | LLM 自由判断（读 observation + regime states + 图 + debate history），可被 Critic 修复/否决 | LLM 分类器读市场地图 + 预先算好的 regime states + strategy_intent |
| 单子 | LLM 输出 `tactical_parameters{current_price, entry, take_profit, stop_loss, projected_holding_hours, projected_waiting_hours}`，用工具 `calculate_trade_geometry` 自检 | **Python `geometry_builder` 确定性算 entry/tp/sl/RR**；LLM 不碰数字；再经 Python `veto_chain` / `MathFactChecker` |
| LLM 次数 | `max_rounds=2`：Session_Planning → Critic → Session_Synthesis → Critic（+可能再 synthesis），最多约 5 次 | **1 次**（gate 通过才调用） |
| 为什么改 | 权威倒置：LLM 写价格；MathChecker 只建议不拒绝；Critic LLM 可放过确定性错误；NaN 甚至能让 confidence=100；5 次自由文本互相漂移；13 维黑盒 confidence；状态多处重复实现；6 个数据缺失炸弹（见 `refactor-stability-plan-20261212.md` / `refactor-phase1-design-20261212.md`） | 权威倒置修复；LLM 只在离散空间（direction × template）做选择；几何/否决/数学/置信度全 Python、可审计 |

**所以「之前双子星让 LLM 提供单子」确有其事（旧版 SessionAnalyst 直接给 entry/tp/sl），但主分支自己也因为不可靠而把它改掉了**；现在 main 的方案是「LLM 选方向+模板，Python 算单子」。这和我们 LLM-as-strategy 薄 pilot（让 LLM 直出订单）失败（净 −24.98R、no_fill 70%）的教训一致，值得高度重视。

---

## 1. 旧版 Session LLM 怎么抓方向与单子（Pre-Phase-1）

### 1.1 流程
```
sniper daemon（2min pulse，10 探测器 + confluence + pre-AI gate）
  → WAKE → SessionEngine
      MarketObserver.observe()：采集 + 蒸馏（宏观 1h×336、微观 15m×192；VP/指标/结构节点/CVD/OI/LS/funding/清算簇/wick skew/regime states）
      DebateLoop(max_rounds=2):
        R1: Session_Planning（LLM，带工具 calculate_trade_geometry）
            → MathFactChecker.verify（只返回 compliance_verdict：rr_is_valid / sl_is_shielded / atr_volatility_is_logical）
            → Critic LLM（18 CRITIC_CODES，veto_level = PASS|WEAK|CONSTRUCTIVE|TERMINAL）
        R2: Session_Synthesis（LLM 按 critic 的 invalidations 修复）
            → Critic ...
      若 TERMINAL 持续 → 强制 NEUTRAL；若 PASS/未 TERMINAL → Session_Synthesis 最后定稿
      _finalize_and_sanitize：覆盖 projected_hours / rr_ratio（**entry/tp/sl 仍是 LLM 原文**）
      compute_confidence：13 维黑盒 0–100（anchor quality/betweenness/entry proximity/vacuum、flow alignment/regime fit/TP proportional/polarity、holding/wait/squeeze/sentiment 等）
      三道 Gate：opinion 方向性 + confidence ≥ 40 + entry/tp/sl 非空 → MarginOrderExecutor.sync_with_opinion
      Guardian：breakeven / exit ladder / trailing / 合成 OCO / 应急平仓；audit（确定性 MFE/MAE 等）→ Evolver
```

### 1.2 旧 prompt 的核心「方向+单子」逻辑（`config/prompts/session.md`、`critic.md`、`binary_star.md`）
- **输出 schema**：`opinion: BULLISH|BEARISH|NEUTRAL` + `tactical_parameters{current_price, entry, take_profit, stop_loss, projected_holding_hours, projected_waiting_hours}` + `reasoning_chain` + `critic_impact`。
- **工具**：`calculate_trade_geometry`（强制 IS_PLANNING 调用）输入 current_price/entry/tp/sl/atr_macro/poc/vah/val；输出 rr、entry/sl/tp 的 ATR 距离、SL 到 POC/VAH/VAL 距离（负值=SL 在锚点外侧，BULLISH 至少一个负；BEARISH 对称）。用于减少数学幻觉，但**最终价格仍是 LLM 给的**。
- **核心规则（大量）**：
  - **Shield Law / Betweenness**：止损必须在结构锚点（HVN/POC/VAH/VAL）外侧，且锚点在 entry 与 SL 之间；不用弱节点；不把 SL 放在清算簇前/上，要放到簇外侧；强趋势且锚点太远时允许 Kinetic Shield（纯 ATR 动态止损，≥1.0×atr_macro）。
  - **front-run 规则**：entry 不放在清算簇/HVN 精确价位，按 `breakout_frontrun_atr` 前抢；TP 也前抢结构位。
  - **Momentum Surge**：`IS_TREND_STRONG + HAS_CVD_MOMENTUM + HAS_VOLUME_SURGE` 全真 → 必须市价追（entry=current_price，kinetic stop ≥1.0 ATR），禁止浅回踩；任一不真 → 动量追单禁止。
  - **Exhaustion Fading (DLE)**、**Sweep & Fade**（穿刺清算簇+动量衰竭）、**Liquidity Hunt**（squeeze 时打 VA 外真空）、**CHAOS Override**（只 hit-and-run，压缩 TP 到最近边界）。
  - **Temporal physics**：按 ATR 速度估算 projected holding/waiting hours。
  - **19 个 TACTICAL_REPAIR_PATTERNS**：critic 打 `[ORDER_PHYSICS]`、`[STRUCTURAL_TRAP]`、`[ANCHOR_VIOLATION]`、`[MATH_VIOLATION]`、`[RETAIL_LONG_SQUEEZE]`、`[GRAVITY_EXHAUSTION]`、`[FLOW_VIOLATION]`、`[LIQUIDITY_VOID]`、`[PROTOCOL_VIOLATION]` 等后按对应协议重定位/压缩/反转/NEUTRAL。
- **Critic（18 codes）**：`[PRISTINE]`/`[JUSTIFIED_INACTION]` PASS；`[ORDER_PHYSICS]`/`[STRUCTURAL_TRAP]`/`[ANCHOR_VIOLATION]`/`[PROTOCOL_VIOLATION]` TERMINAL；`[MATH_VIOLATION]`/`[INACTION_BIAS]`/`[OPPORTUNITY_DENIAL]`/`[TREND_STARVATION]`/`[RETAIL_*_SQUEEZE]`/`[GRAVITY_EXHAUSTION]`/`[VOLATILITY_CHOP]`/`[FLOW_VIOLATION]`/`[OVER_EXTENSION]`/`[LIQUIDITY_VOID]` CONSTRUCTIVE（需 Session_Synthesis 修复）；`[CVD_ABSORPTION]` WEAK。
- **规模**：`session.md` 约 300 行、`critic.md` 约 100 行、另有 `binary_star.md` 共享系统 preamble；这本身就是 prompt bloat 的典型：19 个 repair tag + 18 个 critic code 相互纠缠。

### 1.3 旧版的已知问题（为什么被重构）
- **权威倒置**：真正下单的 entry/tp/sl 是 LLM 自由浮点；MathFactChecker 只返回布尔不拒绝；该布尔交给 Critic LLM 自由裁决；`_finalize_and_sanitize` 只覆盖 holding/waiting/rr，**不重写坐标**；Gate 只查 opinion/conf/非空，不校验几何。极端案例：NaN/Inf → compliance 为空 → 13 维 confidence 计算里 `rr_is_valid is False` 不成立 → **NaN 可能拿 100 分通过**。
- **状态多处重复实现**（shared / critic / confidence / math 各一套，比较符还不一致）→ LLM 看到的状态与 Python 评分判据可能不同。
- **13 维黑盒 confidence**、**5 次自由文本**互相漂移、**6 个数据缺失炸弹**、**prompt 极长**。
- **离线结果也不支持旧模板**：Phase-2 回测移除 `momentum`（84 样本胜率约 10%、9:1 被扫）、`sweep_and_fade`（0/15 TP）、`liquidity_hunt`（突破入场违反限价单物理）；`pullback` 离线所有组合负期望（目前仍保留观察）。

---

## 2. 当前 main（Phase-1/2 后，`70795801`）怎么做

### 2.1 两段式：Sniper（确定性唤醒）→ Classifier LLM（离散选择）→ 确定性几何/否决/数学/置信度

**A. Sniper / 因子层（0 LLM，2 分钟 pulse）**
- 观察窗口：macro 1h ×336、micro 15m ×192；VP `value_area_width=0.84`、节点 3 个、ATR21、BB21、KC21、量 MA21、CVD 4 根、趋势/波动窗口 24 根、funding 24h、OI delta、LS ratio、wick skew、liquidation clusters（`liquidation_estimator`/radar）、结算/清算数据。
- **10 个检测器 / 5 类**：FLOW（`cvd_momentum`, `cvd_divergence`, `cvd_absorption`）、SIZE（`large_trade`）、ENERGY（`volatility_surge`, `squeeze`）、STRUCTURAL（`boundary_test`, `liquidation_hunt`）、POSITIONING（`positioning_extreme`）、CROSS-SYMBOL（`leader_sync`，目前 `CROSS_CORRELATIONS` 为空，实际 0 触发）。
- 每个检测器输出 0–1 连续分 + 方向；按权重/半衰期叠加成 confluence：`1 − ∏(1 − s·weight)`；方向来源（provenance）有 `SIGNAL_SOURCES`（4 个 flow 类检测器其实来自同一份 CVD 读数，不能按 4 个独立源计票）；`independent_sources()` 统一计算。
- **Gate（pre-AI）**：`trigger_threshold=0.34 × regime_modifier`（trending .85 / ranging 1.0 / squeeze .75 / chaos 1.5）；`emergency_threshold=0.80` 单信号直通；`directional_sanity`（逆势无 CVD 确认拒绝）、`chaos_survival`；`min_active_non_trend=3`（XAUT/BTC override）、`min_active_trend=1`；`min_sources_*` 默认 0 关闭；adaptive cooldown（trending 20m/ranging 40m/squeeze 20m/chaos 60m；NEUTRAL ×0.8；新信号强度>1.6× 或 ≥3 个独立 detector 可破；structural fingerprint 需 VAH/VAL/POC 移位>0.5 ATR 或价格漂移>0.7 ATR 或 ATR 变化>30%）；probes（CVD/波动增长阻尼、squeeze multiplier）；2min pulse、gap reset、watchdog。
- **因子证据（主分支 docs，样本都小）**：`sniper_volatility_capture_20261014.md`：实际只有 3 个检测器在工作（cvd_momentum 26%、large_trade 13%、cvd_absorption 9%），其余常年不 fire；`squeeze` 方向恒 NEUTRAL 对 confluence 贡献=0；`cvd_divergence` 有 K 线换手伪影（已改指标口径）；daemon 实际覆盖率 52%（笔记本电池休眠）；所有阈值改动经质量门禁后 edge 消失/为负，不改 config；**gate 参数自 2026-09-18 标记 FROZEN**。

**B. LLM 分类器（1 次，gate PASS 才调）**：`config/prompts/classifier.md` + `binary_star.md`
- 输入：Market Map `{observation_json}`、`PRE-COMPUTED STATES`（12 个 `IS_*`/`HAS_*` 布尔，用给定值不重算）、`strategy_intent`、可选宏观/微观视觉快照（图或文本）。
- 输出（RAW JSON）：`{direction: BULLISH|BEARISH|NEUTRAL, template: pullback|dle_mean_reversion|hit_and_run|none, thesis: ≤400 字符引用状态名}`；**明确禁止输出价格/entry/sl/tp/size**。
- 规则：`IS_CHAOS` → 只许 `hit_and_run`；`IS_SQUEEZING` → 只许 `dle_mean_reversion`；`pullback` 需 `IS_TREND`；不做强 CVD 反向（`HAS_BULL_FLOW`/`HAS_BEAR_FLOW`）；数据缺失/矛盾 → NEUTRAL；`none` 时 direction 必须 NEUTRAL；temperature 0（代码里 `classify` 用 `temperature=0.0`）。
- 模板仍保留 3 个：`pullback`（强趋势回踩结构位）、`dle_mean_reversion`（震荡/无强趋势，向 POC/对侧回归）、`hit_and_run`（chaos 清算簇短反抽）；已删 momentum / sweep_and_fade / liquidity_hunt。

**C. 确定性几何（`geometry_builder.py`）**
- 输入：direction/template/observation（current_price、atr_macro、POC/VAH/VAL/HVN/LVN、清算簇、trend/vol_exp、regime/risk config）；`atr` 固定用 **atr_macro**。
- 锚点/目标：`_anchor_entries` = POC（若在现价同侧）、HVN/LVN、同侧清算簇，按距现价近→远；`_targets` = VAH + 上方节点（BULLISH）/ VAL + 下方节点（BEARISH）按近→远。
- 规则：`entry` 用最近锚点（限价），`stop = entry ∓ structural_buffer_atr × atr`；`hit_and_run` 用清算簇±0.5 ATR，若无则市价+kinetic；**若锚点距现价 > `max_entry_distance_atr`（1.2）或没有可用锚点**：在 `IS_TREND_STRONG` 时回退 **market entry + kinetic shield**（`entry=current_price`，stop ≥1.0 ATR），否则拒绝。
- 硬校验 `_finalize`：ORDER_PHYSICS（BULLISH: entry≤price, tp>entry, sl<entry；BEARISH 对称）；`|entry−price|/atr ≤ max_entry_distance_atr`；`rr ≥ min_rr`（trending 1.2 / ranging 1.0；chaos ×0.65）；任一不满足 → `reject(reason)`，上层 NEUTRAL（不勉强成交）。
- 与旧版不同：**LLM 不再给 entry/tp/sl，也不再有 front-run 自由裁量**（几何代码里固定用锚点+ATR buffer；front-run 参数仍存在于配置但当前 `_structural_entry` 未见使用，见代码注）。

**D. 否决链/数学/置信度**
- `veto_chain.apply_vetoes`：V1 DATA（current_price/atr_macro/结构锚点）；V2 GEOMETRY；V3 FLOW（有强 CVD 时方向必须与 CVD 同向，`sweep_and_fade` 已删）；V4 STRUCTURE（entry 不超 max_entry_distance_atr）；V5 ENERGY（chaos 只 hit_and_run、squeeze 只 dle；pullback 需 IS_TREND；强趋势禁止 mean-reversion）。全 Python。
- `MathFactChecker.verify`：blocking 项（sl_is_shielded、rr_is_valid、holding time、structural armor）；blocking → NEUTRAL，不进下单；`confidence_calculator` 4 因子 0–100：RR 质量 45 + 锚点/止损屏蔽 30 + 数据完整 15 + 时间合理 10；NEUTRAL=0。
- 执行：`qty = risk_usdt / effective_delta`，`effective_delta = |entry−sl| + 2×taker_fee_rate×entry`（risk_per_trade 0.5%，taker 0.001）；OTOCO 入场 + Guardian（breakeven / exit ladder / trailing / 应急平仓）；止损只向有利移动；audit 确定性重放：`is_filled`、TP/SL、MFE/MAE、`mae_stress_tier`（PINPOINT/STANDARD/LUCK/LOGIC_FAILURE）、`is_justified_surrender`、`is_catastrophic_miss`。

**E. Evolver（当前 main）**
- 输入：audit reports + active config + prompts + 预计算状态（`IS_BATCH_SIGNIFICANT`、`IS_FAILURE_RATIO_ALARM`、`HAS_SYSTEMIC_PATHOLOGY`、`VETO_SUPPRESSION`、`HAS_STRUCTURAL_AMNESTY`、`IS_PROFIT_EVAPORATION`、`IS_CATASTROPHIC_NEUTRAL_MISS`、`IS_CATASTROPHIC_UNFILLED_MISS`、fill_rate/near_miss/mae_stress/veto_reason/time_calibration）。
- 只允许两类改动：**config_patch** 只能改 `MUTABLE_CONFIG_KEYS` 白名单（约 30 个数值：regime/risk/geometry/audit 阈值，见 `src/utils/evolution_utils.py`），写前 `.bak`、白名单在写原语里强制；**semantic_refinement** 只允许替换 `classifier.md` / `binary_star.md` 中 `anchor_text` 精确子串。
- **Anti-overfitting law**：只有 `HAS_SYSTEMIC_PATHOLOGY`（最小样本+比例）或单个 catastrophe flag 才改；优先参数硬化、反对 instruction bloat（"Zero-entropy comes from fewer knobs, not more paragraphs"）；任何会导致 >5% 历史 Pristine 失效的改动是 Overfit Poison，丢弃。
- 注意：这是**人工/LLM 提议 + 白名单**，不是自动化无约束搜索；与我们的设计稿「master 冻结 + brief 人写短版本 + 结构化旋钮」一致。

---

## 3. 「方向还不错」能否核实？——证据盘点（诚实）

- **没有找到会话/审计档案**：当前 main checkout 的 `data/` 只有 `BTCUSDT/manifest.json`、`XAUTUSDT/manifest.json`、`data/logs/app.jsonl`；`scripts/archive_sessions.py` 期望的 `data/prod/sessions/`、`<data_root>/sessions/` 不存在；全仓/工作区未找到 session JSON；git 里也没有（数据 gitignore）。**所以无法从仓库复算「双子星方向胜率/盈亏」**。
- **docs 里能找到的数字都很小/混合**：
  - `sniper_gate_evidence_20260917.md`：12.5 天、22 wake、19 sessions；`sniper_gate_analysis_20260917.md`：XAUT 8 笔成交 **6 SL / 0 TP**；BTC 6 次 session **全部 NEUTRAL、0 交易**。
  - `sniper_gate_findings_20260922.md`：新窗口 3.65 天；BTC 有 1 次 NEUTRAL 漏掉 +8.60 ATR；XAUT 出现 1 次 AI 反向覆盖信号并亏损；结论「问题已转移到 session 层」。
  - `sniper_volatility_capture_20261014.md`：26 天日历/13.43 天实际运行；只有 3 个检测器在工作；任何阈值改动都没过质量门禁；edge 消失/为负。
  - `refactor-phase1-design_20261212.md`：238 份历史 audit 上，91.6% 能造出合规几何；`momentum` 有效率 48.5%、RR 中位 2.31；`pullback/dle` 有效率 27.3%、RR 中位 2.20；主要拦截 too_far/no_anchor/no_target/rr_low。
  - 后续 Phase-2：`momentum` 离线 84 样本 ~10% 胜率（9:1 被扫）；`sweep_and_fade` 0/15 TP；`pullback` 离线所有组合负期望（当前仍保留观察）；`liquidity_hunt` 不可能满足限价物理。
- **结论**：主分支的「方向不错」目前是**记忆/观察，不是仓库内可验证的统计**；现有文档证据不支持把它当作已验证 edge。**可以借鉴的是它的设计/因子/风控/审计/进化方法论，而不是假设它已有 alpha**。若要移植，必须在我们自己的 29d/60d/180d shadow 上重新做 0-LLM 诊断 + OOS。

---

## 4. 我们分支 vs 主分支：各自强项（整合时保留什么）

| 维度 | 我们（develop） | 主分支（main） |
|---|---|---|
| 数据/时间框架 | **显式 Timeframe Profile**（15m_1h/1h_4h；时长→bars；窗口/warmup/派生/执行全部 profile 化；manifest 绑定 scheme；旧键兼容） | 硬编码 `analysis_window` 1h×336 / 15m×192 + config 全局；pulse 2min；无 profile |
| 特征/蒸馏 | feature pack（VP 0.68、EMA/RSI/KDJ/BB/KC/ATR/CVD/vol/trend/squeeze/regime + OI/LS/funding） | 观察面更广：VP 0.84、节点/ATR/BB/KC、wick skew、OI delta、LS/funding、清算簇/radar、flow probes；CVD/大单/结构/位置/跨币种等 10 检测器 |
| 策略 | 规则策略 vp_trend/vp_range（已证伪；vp_range OHLC bug） | 模板 pullback/dle/hit_and_run（部分离线负期望）；**LLM 分类器只选方向/模板** |
| LLM 输出契约 | read（macro/micro）+ 我们试过 LLM 直出订单（v1 失败） | **LLM 只输出 direction/template/thesis；不碰价格**；deterministic geometry |
| 否定/风控 | 我们的 validator（对 LLM 直出订单较宽，pilot 0 拒绝、no_fill 70%）；eval v2 严格门禁 | **5 层确定性 veto + blocking math + 4 因子透明 confidence + 强 HOLD/NEGATIVE 规则** |
| 评估/审计 | audit v3（fee 0.001/边 + SL buffer + fill/profile key）；eval v2（单仓位/folds/周窗/bootstrap/门禁）；**严格可复现/旧键兼容** | audit 确定性 MFE/MAE/压力分级/是否错失；**session/audit JSON 可回放**（但档案不在本仓库） |
| 进化 | 我们设计稿：master 冻结 + brief 短版本 + 结构化旋钮/变体 + v2 OOS 门禁；尚未实现 prompt 进化；旧 numeric grid 已停 | Evolver 只改白名单数值 + prompt anchor 精确定位替换；备份+白名单+防过拟合法则；**已实现** |
| 执行 | 简化 ExitPolicy/单仓位；实盘暂停 | 完整 OTOCO + Guardian（breakeven/exit ladder/trailing/应急平仓）+ 审计；risk 0.5%、fee 0.1%/边（同我们） |
| 因子验证 | 我们做了 E3（OI/LS 方向弱）、方向基线/VP read/XAUT OOS/LLM 直单 pilot | 主分支自己大量小样本 A/B（gate/信号 stack）、阈值 FROZEN；**很多检测器实际不工作** |

---

## 5. 建议拿过来的「最有价值 LLM 逻辑」（不是原样搬）

1. **权威边界（最重要）**：LLM 只做**离散判断**（direction + template + thesis），**不产出价格**；价格/仓位/止损/目标由确定性层基于结构/ATR 计算。→ 旧版 LLM 直接给 entry/tp/sl 已被主分支自己废弃；我们 LLM-as-strategy v1（LLM 直出订单）也失败（−24.98R、no_fill 70%）。这是对我们最有价值的一课。
2. **Pre-LLM 确定性 Gate / Sniper 信号栈**：先用因子 confluence + 方向/来源广度 + regime 阈值 + cooldown + 结构指纹过滤，只在「值得」时调用 LLM；把 LLM 从「每 30m/4h 固定调用」变成**事件驱动**，降成本 + 降噪声。移植时用我们的 feature/regime/VP/CVD/OI/LS/funding，检测器/阈值/权重 profile 化，不硬编码 1h/15m。
3. **几何/结构规则**：Shield Law/betweenness（SL 必须在有效结构锚点外侧、锚点在 entry 与 SL 之间）、锚点池（POC/VAH/VAL/HVN/LVN/清算簇）、front-run ATR 偏移、max entry distance、RR-first（regime 相关 min RR；chaos discount）、kinetic shield（强趋势/无锚点时市价+ATR 止损）、market/limit 物理约束；这些是我们 `vp_trend`/`vp_range` 缺的（我们之前 target 取最近位、vp_range OHLC bug、no_fill 43–70%）。
4. **确定性 veto + blocking math + 透明 confidence**：5 层否决（数据/几何/flow/结构/能量）和 4 因子 0–100 confidence；替代我们不透明的 LLM read confidence 与宽松 validator；可审计、可回放。
5. **模板/剧本按 regime**：pullback / dle_mean_reversion / hit_and_run（+ 未来 profile 可配）；但**不要复活已证伪模板**（momentum/sweep/liquidity_hunt）；模板的 ATR/R 与窗口用 profile 解析；每个模板单独 OOS 评估。
6. **因子/特征补充（按证据，不堆指标）**：wick skew（拒绝/耗尽）、OI delta、liquidation clusters（主分支用 estimator/radar；我们 liquidations 为空，需要评估可得性/估计器）、large_trade/avg trade size、CVD divergence/absorption 的窗口口径、volume participation、volatility/squeeze、boundary test、positioning extreme、leader sync（BTC/XAUT 跨品种；当前 main 0 触发）；**来源去重**（同一 CVD 读数别当 4 个独立源）；先做 0-LLM 单因子诊断/增量检验，再决定加入蒸馏。
7. **审计/复盘 taxonomy + Evolver 输入**：MFE/MAE、MAE stress tier、justified surrender、catastrophic miss、veto suppression/profit evaporation；我们的 audit v3 可扩展这些字段；让「进化」基于可解释状态而非纯 R。
8. **Evolver 纪律**：白名单数值（regime/risk/geometry/audit）+ prompt anchor 精确替换 + 备份 + 防过拟合法则（先参数硬化，不加 prose；>5% Pristine 失效即 poison）；与我们设计稿一致；**但保留我们的 v2 门禁/OOS/folds/周窗/成本口径与 profile-scoped patch**。
9. **执行层（仅当恢复实盘）**：OTOCO + Guardian（breakeven/exit ladder/trailing/应急平仓）+ `effective_delta` 含双边费的风险仓位；现阶段可先不接，保留设计参考。
10. **观察面与可视化**：双面板 macro/micro 图（价格+VP+实时价+清算热图；量+动量）、flow probe 落盘（唯一不可恢复数据）、precomputed states；我们已有 chart/prompt，可选择性补。

---

## 6. 计划：在 develop 上分阶段拿到价值，同时保住多周期/蒸馏/进化

### 原则
- **不原样搬** main 的配置/prompt/1h-15m 硬编码；学习其**分离/门禁/几何/否决/审计/进化纪律**。
- 保住我们的 **Timeframe Profile**（15m_1h/1h_4h/4h_1d 可扩；窗口/时长→bars/warmup/派生/执行/键全部 profile 化；manifest scheme 隔离）、**eval_v2 严格门禁**（成本/单仓位/folds/周窗/bootstrap/OOS）、**audit v3 可复现**、**蒸馏作为唯一特征源**、**LLM 预算治理**。
- 所有新逻辑先 **shadow + 0-LLM 诊断**；LLM 只在有假设+预算上限时小规模跑；不实盘；不改旧产物。
- 不复制 main 的 root 4 YAML/硬编码；新配置进 `config/timeframes/<id>/` / strategy schema；prompt 仍 master(冻结)+brief(短人写)+结构化旋钮（见设计稿）。

### 阶段 0（本次）：记录分析 + 计划
- 本报告 + 更新 long-term memory/README；不改代码/配置；回到 develop。✅

### 阶段 1（0 LLM，先做；约 1–2 天）：因子/信号诊断 + Gate 反事实
- 把 main 的检测器家族映射到我们的 feature（先做不需要新数据/可计算的：CVD momentum/divergence、volume participation、volatility expansion/squeeze、boundary test、wick skew（需加）、OI delta、LS/funding、trend/regime、结构位/ATR；liquidation clusters 先评估数据/估计器是否可靠，不行则跳过；leader_sync 需跨品种，BTC/XAUT 可试）。
- 用 29d 主根 + 60d/180d shadow 做单因子：触发率、未来 1h/4h/24h 收益/方向（vs base）、MFE/MAE、分 regime、OOS 分折；来源去重；看哪些有真实增量/门控价值（预期很多无效：我们 E3 已见 OI/LS 弱；main 自己只有 3 个 detector 常工作）。
- 设计 **deterministic gate**（confluence + regime 阈值 + 来源广度 + cooldown/fingerprint，参数 profile 化）；用反事实测：相比「每格都调用/交易」，gate 的 wake 率、选出的子集 vs base 的期望差、成本节省；**不通过则停**。
- 产出：`docs/notes/exp-sniper-factor-diagnostics.md`；0 LLM。

### 阶段 2（0 LLM，约 1–2 天）：确定性模板/几何/否决/置信度引擎
- 新模块（不接生产）：`geometry`（模板 pullback/dle_mean_reversion/hit_and_run；锚点池 POC/VAH/VAL/HVN/LVN/清算簇；Shield Law/betweenness、front-run、max entry、RR-first/regime min RR、kinetic fallback；ATR=profile macro ATR） + `veto`（V1–V5） + `math` blocking + `confidence`（4 因子/可扩展）；参数全部由 profile + strategy schema 提供（不硬编码 1h/15m）。
- 先用现有 read/rule 方向输入跑模板（**不调 LLM**）或 oracle 方向做上界；与我们 vp_trend/vp_range 对比；在 29d/60d/180d shadow 上评估成本后 net/folds/周窗/bootstrap；检验“geometry+veto 能否把毛 edge/费用结构改善（更宽的 ATR 风险、更合理目标）”。
- 同时修 `vp_range` OHLC bug（作为模板替换前的诊断基线）；但模板若胜出可整体替换旧策略家族。
- 产出：引擎 + 报告；0 LLM。

### 阶段 3（小预算 LLM，仅当阶段 1–2 证明 gate/几何有希望）：Classifier + 确定性几何
- 仅在 **gate WAKE** 时调 LLM；**1 次/事件**（不是每 30m/4h）；输入：我们的 feature/VP/derived/最近 bars + 预计算 regime states + strategy_intent；输出 `{direction, template, thesis}`（不输出价格）；master 冻结 + brief 简短；prompt_hash/model/validator_version 进 key；raw 响应落盘。
- 评估：同一 v2 门禁（成本/单仓位/folds/周窗/bootstrap/OOS）+ 与「rule 方向 + 确定性几何」「旧 LLM 直单 pilot」「旧 vp 策略」对比；预算上限（先估算，按 wake 数；如 100–300 次调用）；**不调 prompt、不扩模板预算**；若不过 → 结论：该路线也不成立，停止。
- 可对比：same events 下 classifier vs rule/VP 方向哪个好；模板分布；veto/geometry 拒绝原因。

### 阶段 4（只有阶段 3 有 OOS 正期望才做）：整合进我们的架构
- 作为新 strategy family（profile-aware；`strategy.kind=classifier`）接入 decision/eval/audit；保留旧 vp 策略；
- 多周期验证：1h_4h/BTC 180d、15m_1h/BTC+XAUT 29d/60d、4h_1d（若归档够）；XAUT 180d（~8.5mo）；
- 进化：保留 v2 门禁；patch scope = 结构化旋钮（detector weights/thresholds、gate 参数、geometry/risk/exit）+ 预注册 prompt 变体；master 冻结；brief 人写短版本；profile-scoped patch；prompt_hash/版本/预算记录；
- 审计升级：加 MFE/MAE stress tier、veto suppression、profit evaporation、catastrophic miss 等状态供 evolver；
- 实盘：只在 OOS+shadow 稳健后另议；执行层可借鉴 Guardian（OTOCO/breakeven/ladder/trailing/应急）但要再审计。

### 阶段 5（可选/以后）：执行层与运维
- 仅恢复实盘时移植 Guardian/effective_delta 等；保留我们的 profile/审计/预算。

---

## 7. 结论（一句话）
- 主分支最有价值的是：**「因子/信号 gate 决定何时花 LLM + LLM 只选方向/模板 + Python 确定性几何/否决/数学/置信度 + 可审计 MFE/MAE + 白名单式进化」**，不是旧版「LLM 直接给 entry/tp/sl」；旧版正因为不可靠才被他们自己重构。
- 它没有可验证的「方向 edge」档案（本仓库无 sessions/audits；文档样本小且混合）；不要假设它已验证。
- **建议**：按阶段 1→2（0 LLM）先验证因子/几何/gate 是否有价值；只有通过才做阶段 3（小预算 classifier，gate WAKE 才调）；全程保住我们的 profile/蒸馏/audit v2/进化治理/档案与预算上限；不过就停。

---

## 附：参考位置（main）
- 架构：`docs/architecture.md`、`docs/config-map.md`
- 旧 session/critic/协议：`config/prompts/session.md`、`critic.md`、`binary_star.md`（旧版本在 `c7c9065c^` / `d9bd63f8^`）；`docs/adversarial-debate-protocol.md`
- Phase 0/1 重构：`docs/refactor-stability-plan-20261212.md`、`docs/refactor-phase1-design-20261212.md`；提交 `c7c9065c`、`42a31cc5`、`d9bd63f8`、`61de1523`、`bb4671c7`、`781b8cb5`、`0253d8f4`
- 当前 flow：`src/agent/session_agent.py`、`src/agent/binary_star_orchestrator.py`、`src/analyzer/geometry_builder.py`、`veto_chain.py`、`math_fact_checker.py`、`confidence_calculator.py`、`regime_states.py`、`src/sniper/trigger.py`、`daemon.py`
- 配置：`config/global_config.yaml`、`strategy_config.yaml`、`symbol_config.yaml`、`config/prompts/classifier.md`、`evolver.md`
- 因子/信号证据：`docs/sniper_signal_stack_redesign_20261014.md`、`sniper_volatility_capture_20261014.md`、`sniper_gate_evidence_20260917.md`、`sniper_gate_findings_20260922.md`（旧 docs 在 `d9bd63f8^`；当前 working tree 仅保留 3 个 docs）
- 进化：`src/agent/evolver_agent.py`、`src/utils/evolution_utils.py`（`MUTABLE_CONFIG_KEYS`）、`config/prompts/evolver.md`
- 主分支无 session/audit 档案：`data/` 仅 manifest/logs；`scripts/archive_sessions.py` 期望 `data/prod/sessions/`，未找到。
