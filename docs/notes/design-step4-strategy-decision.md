# Step 4 — strategy_decision 设计草案（v0.1；未实现）

> **Historical / superseded（2026-12-19 后续注）**：本文记录 v0.1/v0.2 设计期（`vp_regime` + Step3 read A/B）。后续主线改为 `ema_adx_band_btc_v1` / `ema_macro_trend_xaut_v1`，Step3 已退役、`read_mode=required` 被拒绝，vp_regime 仅作 research 模块保留；文中 "未实现"、read A/B、旧根 `15m_1h` 命令/数据等已过时。当前见 [`README.md`](../../README.md)、[`step4-btc-v1.md`](step4-btc-v1.md)、[`step4-xaut-v1.md`](step4-xaut-v1.md)；本文仅作设计历史。

> 2026-12-19（v0.2：单策略 `vp_regime` + 两 branch）。状态：**v0.2 核心已实现 + 0-LLM baseline 已跑**（见 §8）；Step1–3 冻结不动；Step1/Step2（`d21a9df9`）与 Step3 v1.1（`8c84b841`）冻结不动；接口边界见 `design-step4-interface-contract.md`。
> 本文件把 Step4 从“接口契约”落成可实现的设计：输入、schema、策略 v0、风控/退出、key/artifact、0-LLM baseline、read A/B。

## 1. 责任与边界

**Step4 = strategy-specific 的本地确定性决策层**：消费 Step2 Observation（主输入）+ 按 `read_mode` 消费 Step3 `observation_read`（可选/必需）+ 策略配置/当前状态 → 本地规则 → 确定性 risk/exit/cost gate → **OrderIntent / HOLD**；实际下单仍由现有 execution/loop/adapter。

- **LLM 不拥有 order 权**：Step3 read 只作可选输入；不读 read 的数字作为 entry/sl/tp/qty；所有数值由本地从 Observation 计算。
- **不读旧 feature/distill/read/decision**；不写旧 `decision`；新 artifact/新 key。
- **0-LLM lane 始终存在**：`read_mode=none` 策略不依赖 Step3；用于 baseline/debug/回放/LLM 故障对照。
- **v0 只做 OrderIntent**：不直接调用交易所；先 0-LLM baseline 回测；read A/B 之后再做 live/execution 集成。

## 2. 命名 / 版本 / 配置 / 产物

- 包：`src/pipeline/strategy_decision/`（`config.py`, `schema.py`, `strategies/vp_regime.py`（trend/range 两 branch）, `risk.py`, `builder.py`）；stage：`src/stages/strategy_decision.py`。
- 配置：`config/strategy_decision.yaml`（策略参数、`read_mode`、risk、cost gate、执行/退出模拟口径；可后续加 profile/symbol 覆盖；**不复用旧策略 config/base**）。
- 版本：`STRATEGY_DECISION_VERSION = "1"`（新常量/新 key，不复用旧 `DECISION_VERSION`/`decision_key`）。
- 产物：`<data_root>/<SYM>/strategy_decision/<UTC ts>_<key>.json`（`strategy_decision` 新 artifact stage；immutable）。
- Key（建议；不含尚未用的东西）：
  ```
  strategy_decision_key = H("strategy_decision",
      observation_key, strategy_id, strategy_hash,
      read_mode, observation_read_key_or_empty, decision_version,
      risk_hash, cost_model_hash)
  ```
  `strategy_hash` = canonical(strategy params + STRATEGY_DECISION_VERSION + 规则实现版本)；`risk_hash` = canonical(risk/exit gate params)；`cost_model_hash` = canonical(taker_fee_rate, sl_slippage_buffer 等执行成本参数)；不含策略外状态（持仓/账户状态另有状态文件/simulation 驱动）；`read_mode`/`read_key` 进 key 保证 A/B 不混。
- v0 **单策略 per decision**（一条 artifact 只对应一个 `strategy_id`；不做多策略仲裁；旧多策略 legacy 不复活）；**v0 只有 `vp_regime`**（内部 trend/range branch）；`--strategy vp_regime`（或默认）；不并行跑两个策略。
- `--read-mode` 不覆盖策略要求：策略配置里的 `read_mode` 是契约（`required` 时缺失 fail-closed）；可用实验 variant `read_mode` 配置/`--variant` 记录。v0 baseline 两策略均 `read_mode: none`；read-aware variant 另配 `required`。

## 3. 输出 schema：`strategy_decision/v1` + `OrderIntent`

**Artifact envelope**（建议）：
```json
{
  "key": "...", "stage": "strategy_decision", "schema": "strategy_decision/v1",
  "symbol": "BTCUSDT", "ts": 1796052600000,
  "observation_key": "...", "observation_ref": "observation/...",
  "strategy_id": "vp_regime", "strategy_hash": "...", "strategy_version": "1", "branch": "trend|range|none",
  "read_mode": "none", "read_used": false, "observation_read_key": null,
  "regime_context": {"macro_trend": "down", "micro_alignment": "bearish_stack"},
  "decision": {
    "action": "enter|hold", "side": "long|short|none",
    "order_intent": null | {
      "order_type": "limit|market",
      "entry": 0.0, "stop_loss": 0.0, "take_profit": 0.0,
      "risk_pct": 0.5, "reward_risk": 1.8, "reward_risk_net": 1.5,
      "pending_timeout_min": 120, "max_entry_distance_atr": 1.0
    },
    "reason": "...", "reason_codes": ["..."],
    "evidence": [{"observation_path": "...", "note": "..."}],
    "degraded": false, "degraded_reason": null
  },
  "risk": {"checks": {"rr_net": true, "sl_atr": true, "entry_distance": true, "cost": true, "read_gate": true}, "notes": []},
  "config_hashes": {"risk": "...", "cost": "...", "strategy": "..."},
  "created_at": "..."
}
```
- `action=hold` 时 `order_intent=null`、`side=none`、`reason_codes` 必填（如 `no_macro_trend`, `not_near_level`, `no_trigger`, `rr_too_low`, `read_unavailable`, `read_conflict`, `risk_gate`）。
- **OrderIntent 只给本地计算值**（entry/SL/TP 来自 Observation levels/ATR；`risk_pct` 来自 risk 配置；qty 由 execution/backtest 根据 equity/risk 计算；**v0 artifact 不写 qty/账户余额**，回测用 R-normalized 结果；将来 live/execution 再接）。`pending_timeout_min` 来自 profile/配置。
- `degraded=true`（如 `read_mode=required` 但 read 不可用/无效）→ `action="hold"`、`degraded_reason="observation_read_unavailable"`；**不产生新 order**。已有持仓的退出/风控由执行层/exit 策略处理（Step4 v0 只做新入场 OrderIntent；退出/平仓策略另节）。
- 严格校验：action/side/order 一致性；enter 时 `long: sl < entry < tp`、`short: tp < entry < sl`；`risk_pct >0`；数量/有限数值；`hold` 时无 order；`read_used` 与 `read_mode`/key 一致；额外字段拒绝（同 Step3 风格）。

## 4. 策略 v0：**一个 `vp_regime`**（trend + range 两个互斥 branch；v0.2 修订）

> 2026-12-19 与 owner 对齐：Step4 当前主要目的是 **测试 Step3 + 调试 Step1→4 全 flow + 得到一个相对正确的 Step4 策略**；不是先做两个策略做多策略比较。因此 v0 **只做一个策略 `vp_regime`**（内部两个 regime branch），不做 `vp_trend`/`vp_range` 两个独立策略、不做多策略仲裁。
> 两个 branch **互斥**（由 macro regime flags 选择）、共享同一份 risk/exit/cost gate；决策 artifact 记录 `branch: trend|range`，A/B 与 eval 可按 branch 拆看。**不合并规则为 OR 乱叠**：趋势走回撤逻辑、区间走 fade 逻辑，不会同时生效。
> 参数是初始值（未校准），之后按 baseline/ablation 调；v0 不堆指标（EMA/ADX/regime flags 只作过滤，BOS/形态触发，VP/levels 锚点/目标）。

### 4.0 策略选择（先判断 branch）

- `regime.flags.macro_trend_range == true` → **range branch**（`vp_regime` 的 range 分支）。
- 否则 `regime.flags.macro_trending == true`（或 `macro.trend.adx.state` 非 weak 且 `macro_trend_up/down` 明确）→ **trend branch**。
- 两者都不满足/矛盾/数据质量不满足 → `action=hold, reason_code=no_regime`。
- 记录 `branch`，并记录 branch 判定用到的 Observation 路径；若 `macro_trend_range` 与 `macro_trending` 同时为 true（异常）→ 保守 hold（`regime_ambiguous`）。
- 只使用 `timeframes.macro`/`regime.flags` 做 branch 选择；用 `micro` 做触发/锚点/ATR；两者都来自当前 Observation（无未来/无 read）。

### 4.1 trend branch（原 vp_trend；趋势回撤，limit only）

**方向/背景（必须同时满足）**
- Long：`timeframes.macro.trend.alignment == "bullish_stack"`（或 `regime.flags.macro_trend_up`）；Short：`"bearish_stack"`/`macro_trend_down`。
- `regime.flags.macro_trending == true`；`macro.trend.adx.value >= min_macro_adx`（初始 `15`）。
- 不要求 macro structure 必须同向（常滞后/混合）；记录 `macro_structure_bias` 供后续 ablation，不硬过滤。

**位置（回撤，不追）**
- Long：`levels.nearest_support` 存在，`0 <= dist_atr <= max_entry_distance_atr`（初始 `1.0`），`price > nearest_support.low`（未破位）；Short 对称用 `levels.nearest_resistance`（`price < resistance.high`）。
- 缺失/距离不符 → hold（`no_level`/`too_far`）。

**触发（micro 结构确认）**
- Long：micro 最近 `BOS/CHoCH` 为 bull 且 `age_bars <= trigger_max_age`（初始 `4`；取 `micro.trend.market_structure.events` 中最近 bos/choch）**或** micro patterns 最近 `pattern_max_age`（`2`）内有 bullish reversal（`bullish_engulfing`/`hammer`/`morning_star`/`bullish_harami`/`tweezer`）；Short 对称（bearish）。
- 没有 trigger → hold（`no_trigger`）。

**入场/止损/目标**
- Entry：**limit only**，Long = `nearest_support.center`，Short = `nearest_resistance.center`（不追 market；`allow_market` 留待 v0.2+ ablation）。
- `atr = timeframes.micro.volatility.atr.value`；`buffer = structural_buffer_atr * atr`（初始 `1.0`）；Long SL = `entry - buffer`；Short SL = `entry + buffer`。
- TP：Long = `levels.resistance` 中 `center > entry` 的最近 band center；Short = `levels.support` 中 `center < entry` 的最近；无目标 → hold；`target_source` 默认 levels 对侧 band（POC/VAH/VAL 可作 ablation）。
- 校验：`risk=|entry-sl|`；`risk/atr >= min_sl_atr`（`0.5`）；`|entry-price|/atr <= max_entry_distance_atr`（`1.0`）；`reward_risk >= min_rr`（`1.2`）；**cost gate**：`fee_rt = 2*taker_fee_rate`（`execution.yaml` 0.00075/边（BNB 折扣实际；未折扣 0.001））；`net_reward = |tp-entry| - fee_rt*entry`；`net_risk = |entry-sl| + sl_slippage_buffer`（`instruments.yaml` 绝对价格：BTC 10/XAUT 1.0）；`reward_risk_net = net_reward/net_risk >= min_rr_net`（`1.2`）；不满足 → hold（`rr_too_low`/`cost_gate`）。
- `risk_pct` 来自 risk 配置（初始 `0.5%`）；`pending_timeout_min` 来自 profile / 配置；`qty` 由 execution/backtest 按 risk_pct 计算（v0 artifact 不写 qty）。

### 4.2 range branch（原 vp_range；价值区边界回归，limit only）

- 背景：`regime.flags.macro_trend_range == true`；macro VP `val`/`vah` 有效且 `val < price < vah`；VA 宽度 ≥ `min_va_atr * micro_atr`（初始 `2.0`）。
- 位置：Long 靠近 macro VAL（`price - val <= edge_zone_atr * micro_atr`，初始 `0.5`）；Short 靠近 macro VAH（`vah - price <= edge_zone_atr * micro_atr`）。
- 触发：micro 最近 `pattern_max_age`（`2`）有 rejection：Long `hammer`/`bullish_engulfing`/`morning_star`，Short `shooting_star`/`bearish_engulfing`/`evening_star`。
- 入场：Long limit = `macro.vp.val`，Short = `macro.vp.vah`；SL = entry ∓ `structural_buffer_atr * micro_atr`（初始 `0.75`）；TP = `macro.vp.poc`（默认；需 ≥ min RR）；`max_entry_distance_atr` 初始 `1.5`；cost/RR gate 同 §4.1（使用相同 fee、slippage、min_rr/min_rr_net）。
- 范围保护（Observation-only；Step4 不读 raw）：要求 `timeframes.macro.vp.price_location == "in_va"` 且 `val < price < vah`；macro VP 缺失/无效 → hold。旧 raw 最近 N bars 的破位检查暂不在 Step4 内做（若需要，由 execution/backtest 层另加；不改变输入边界）。
- 仅 limit；不做 chase / 反手；v0 不依赖 read（`read_mode=none` baseline）。

### 4.3 `read_mode=required` 的消费策略（A/B 用；先定义后实现）

- **只作过滤器/否决，不参与数值**：候选 OrderIntent 已由本地规则生成；仅当 read **有效且通过 grounding**：
  - 方向一致：Long 要求 `bias == "bullish"`；Short 要求 `bias == "bearish"`（neutral 不放行）；
  - `confidence >= min_read_confidence`（初始 `0.55`）；
  - `timeframe_alignment != "conflicting"`；
  - horizon 不硬限制（可配置；A/B 可加 `horizon=both` 实验）。
  - read 缺失/无效/不符/低 confidence/conflicting → **不出新 order**（`action=hold` + `degraded`/`degraded_reason="observation_read_unavailable"` 或 `read_gate` 原因；不静默忽略 read）。
- **read 不修改 entry/SL/TP/size**；`read_used=true`、`observation_read_key` 进 key；A/B 同策略/同参数（同 `vp_regime`、branch 不变）：`read_mode=none` vs `required`；按 `branch` 拆看结果。
- `read_mode=optional` v0 不做（schema 可留字段）。
- branch 由 Observation 正常选择；read 只过滤已生成的订单，不改变 branch 选择（避免 read 影响 regime 归类；除非将来单独实验）。

## 5. 风控 / 退出 / 成本 / 回测口径

- **Risk gate（确定性，先于 OrderIntent）**：`min_rr_net`、`min_sl_atr`、`max_entry_distance_atr`、`risk_pct`（默认 `0.5%`/trade；v0 用 R-normalized 报告，qty 由 execution/backtest 由 risk_pct 计算）；单 symbol 同时最多 1 个 pending/open（v0）；已有 open position/pending → 不出新入场（由 exit/执行层管理）；数据质量（`quality.ok`/warnings、`window` complete）不满足 → hold；`read_mode=required` gate 见 §4.3。
- **退出（v0 回测/执行）**：入场 pending → 成交后固定 SL/TP；未成交 `pending_timeout_min` 过期取消；若同一 bar 同时触及 SL/TP → **保守按 SL first**（或按最坏假设）；bar 内无法确定顺序的用保守；无 trailing/partial in v0（后续单独实验）；已有持仓的退出由现有 execution/exit 模块（不改）；Step4 只负责新入场 OrderIntent + 风控校验。
- **成本**：`config/execution.yaml taker_fee_rate`（当前 0.001/边）；`symbol_config` `sl_slippage_buffer` 为**绝对价格单位**（`config/instruments.yaml`：BTC 10 / XAUT 1.0；沿用旧 audit 成本口径）；`cost_model_hash` 进 key；不忽略成本。
- **回测/eval 脚本（新，0-LLM baseline；不是 workflow/CI）**：`scripts/eval_strategy_decision.py`：
  - 读已有 `observation` artifact / 构建（Step2 冻结批量缓存）；对每个 ts 逐策略跑 Step4（0 LLM）→ OrderIntent；
  - 模拟：pending limit 命中（bar low/high 与 entry 关系；unfilled→timeout）、TP/SL 首个触达（保守 SL first）、fee/slippage；不做 compounding（R 记账）或固定 risk_pct；
  - 输出：trade count、fill rate、win rate、avg R、net R、fee/slippage drag、max DD、hold reason 分布、per-strategy；样本小/regime 限定，不宣称 edge；
  - v0 只用旧根 15m_1h（~29d 有效网格）；之后 1h_4h/新根再扩展。
  - **A/B**：`read_mode=none` vs `required` 在同一 ts/策略/参数；需要先有 read artifacts（LLM 预算；先小样本 N=10–20 或候选 gating）；对比 net R / win / avg R / 回撤 / 交易数 / read 成本；不把 read 成本混进 R，单列 tokens/latency。
- **候选 gating（v1.2 可选，不在 v0）**：策略先用 `candidate` 条件筛 ts → 只对候选调 read；必须事前定义并记录；不在本轮实现。

## 6. 实现增量 & 验收

| 增量 | 内容 | 验收 |
|---|---|---|
| **4.0 设计（本文件）** | 确认下行 open decisions；不碰 Step1–3 | 设计确认 |
| 4.1 核心 | `strategy_decision` 包/config/schema/risk/key/artifact/CLI；**`vp_regime` 单一策略（trend + range 两 branch）**；`read_mode=none` baseline；tests（fake/纯本地） | 0 LLM；schema/OrderIntent 校验；branch 互斥/hold 原因；cost gate；单测；config_validate 增加 Step4 校验 |
| 4.2 baseline eval | `scripts/eval_strategy_decision.py`（0 LLM）；旧根 `15m_1h` 跑 0-LLM baseline；报告 `research/step4/reports/step4-baseline-eval.md` | trade/net R/胜率/费用/回撤/hold 原因；不宣称 edge；可比、可复跑 |
| 4.3 read A/B | `read_mode=required` + 过滤策略；生成 read（需 LLM 预算）；同策略 A/B | read 前后净 R/胜率/回撤/样本；read 成本；不显著/变差则 v0 保持 none |
| 4.4 执行/live（可选，后续） | 接入现有 execution/loop；实际下单/退出 | 单独评审；不改 Step1–3 |

## 7. 需要你确认的 open decisions（我的默认建议）

1. **命名**：`strategy_decision` 包/新 stage/新 key/新 config；单策略 per artifact（`--strategy`），不做多策略仲裁。
2. **v0 只做一个 `vp_regime`**（trend/range 两互斥 branch，branch 进 artifact；不做两个独立策略/不多策略仲裁）；`read_mode=none` baseline；**limit-only**，market/chase 留待后续。
3. **策略初始参数**：按 §4 的默认（trend：`min_macro_adx 15`、`max_entry_distance_atr 1.0`、`structural_buffer_atr 1.0`、`min_sl_atr 0.5`、`min_rr 1.2`、`min_rr_net 1.2`；range：`edge_zone_atr 0.5`、`structural_buffer_atr 0.75`、`min_va_atr 2.0`、`max_entry_distance_atr 1.5`；共用 `risk_pct 0.5%`、`min_rr_net 1.2`、`pending_timeout_min` 取 profile）——都是先验起点，之后按 baseline/ablation 调。
4. **read usage**：`required` 只作 filter/veto（bias 同向 + confidence ≥0.55 + alignment != conflicting；horizon 不硬限制）；不改 entry/sl/tp/size；缺失/低信心→hold/fail-closed；`optional` v0 不做。
5. **退出/成本**：v0 固定 SL/TP（+limit pending timeout）；fee 用 `execution.yaml` 0.00075/边（BNB 折扣实际；未折扣 0.001），slippage buffer 用 `symbol_config` / 默认 0.25 ATR；同一 bar 同时触 SL/TP 按 SL 先（保守）；不做 trailing/partial。
6. **数据/区间**：baseline 先旧根 `15m_1h` 全有效网格；之后 1h_4h/新根。新 `strategy_decision` 不改 Step1–3；执行层集成放最后。

> 修订记录：v0.1 曾提议 `vp_trend`/`vp_range` 两个独立策略（便于归因）；v0.2 按 owner 的 Step4 目的（测 Step3 + 全 flow 调试）改为**单一 `vp_regime`**、branch 记录；旧 `vp_trend`/`vp_range` 仅作规则假设参考。

> 以上接受后，下一步实现 4.1（`vp_trend` baseline），跑 4.2 0-LLM baseline；read A/B 等 baseline 出来再花 LLM 预算。

## 8. v0.2 实现 & 0-LLM baseline 结果（2026-12-19）

- 已实现：`src/pipeline/strategy_decision/`（config/vp_regime/builder）、`src/stages/strategy_decision.py`、`config/strategy_decision.yaml`、新 `strategy_decision` artifact/key/version（`STRATEGY_DECISION_VERSION="1"`）；`scripts/eval_strategy_decision.py`；tests `tests/unit/test_strategy_decision.py`；config_validate 增加 Step4 校验。
- 已跑（旧参考根副本 `/tmp/step4_eval_root`，15m_1h，0 LLM）：
  - Step2 批量：1411 observation（4 workers，36.9s）；Step4 `vp_regime --read-mode none`：1411 decisions（~103s 初版；已减少一次重复 decide）；已平仓 40 单。
  - baseline：**enter signals 93；pending timeout 21；busy skipped 32；closed 40；win rate 20.0%；avg R -0.794；net R -31.745；gross R -17.1；fee drag 14.7R；max DD -32.48R**。
  - 按 branch：trend 38 closed / net -28.859R / win 21.1% / avg -0.759R；range 2 closed / net -2.886R / win 0%。
  - hold 原因（top）：risk_gate 434（含 rr_net_failed 342、rr_failed 206、entry_distance_failed 112 等）、no_trigger 283、regime_ambiguous 240、not_at_edge 153、no_regime 136、outside_va 46、macro_adx_low 26。
  - 说明：这是**初始参数 baseline**，不是 edge 结论；费用/净 RR gate 与 RR 失败表明参数/结构需要后续 baseline 调优或 read A/B；当前先验证 flow/key/artifact/模拟器。range 仅 2 单，range branch 需要先看 regime/参数是否过严。
- **第一轮迭代（结构性，非网格调参；0 LLM）**：trend 加 `min_entry_distance_atr 0.25`；range 接受 Observation-only touch-reject（最近 micro bar 触边+收盘不反向，不读 raw）。重跑 1411 decisions：90 trend enter / 3 range enter / 40 closed **不变**（新过滤的候选本就通不过 RR/cost gate）；`entry_distance_failed` 112→154；net R 仍 −31.745R。结论：**停止在 40 笔样本上继续调阈值**；当前 v0 规则假设无 edge；flow/key/risk/模拟器可用。详见 `step4-baseline-eval.md` §5。
- 下一步（需 owner 定）：**A) 小样本 read_mode=required A/B**（现有 93 个 enter 候选；先取 20–30 个候选，约 20k tokens/次；只看 read 是否改善信号质量，不宣称盈利）或 **B) 重做 Step4 策略假设/结构**。我的建议：先 A（本轮主要目的测 Step3/flow），A/B 无改善再 B。

## 9. 小样本 read A/B（2026-12-19；预注册 24 个候选；0 LLM 评估，read 生成 24 个 LLM 调用）

- 候选：baseline `read_mode=none` 的 enter 信号按时间升序前 24 个（预注册，不看 read 结果）；只在这 24 个 ts 上两臂模拟：none vs required（同策略/同参数/同模拟器；read 只 filter/veto）。
- 结果（`research/step4/reports/step4-read-ab.md`）：
  - none：24 decisions → 24 enter → **13 closed**，win 23.1%，net **−10.385R**，avg −0.799R，gross −4.8R，fee 5.6R，maxDD −10.39R；
  - required：24 decisions → **22 enter**（2 个被 gate：1 个 `alignment=conflicting`，1 个 read unavailable）→ **11 closed**，win 18.2%，net **−10.329R**，avg −0.939R，gross −5.7R，fee 4.6R，maxDD −11.44R；
  - 差异：net R +0.056R（基本不变），少 2 单、胜率更低；**未见 read 过滤改善信号质量的证据**（n 极小，不能证明 read 无用）。
- Read 成本：24 候选 → 23 成功 read（1 失败：ts 1795584600000，2 attempts，无 artifact）；successful read 含 7 条 attempts=2；usage_total **in 549,950 / out 151,191 / total 701,141 tokens**；失败 attempts 未计 → 实际约 32 attempts、>701k tokens。
- 结论/下一步：**不把 required read 加进当前 vp_regime**；回到 **B：重做/迭代 Step4 策略假设**（先 0-LLM；trend 触发/目标/回补、range regime 定义等）；等 baseline 至少 gross 不显著为负、信号数合理，再考虑 read A/B 或候选 gating/compact Step3。Step3 保持冻结；不做进一步 Step3 成本优化（除未来有明确需求）。
