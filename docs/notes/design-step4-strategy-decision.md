# Step 4 — strategy_decision 设计草案（v0.1；未实现）

> 2026-12-19。状态：**设计草案，等确认后开工实现**；Step1/Step2（`d21a9df9`）与 Step3 v1.1（`8c84b841`）冻结不动；接口边界见 `design-step4-interface-contract.md`。
> 本文件把 Step4 从“接口契约”落成可实现的设计：输入、schema、策略 v0、风控/退出、key/artifact、0-LLM baseline、read A/B。

## 1. 责任与边界

**Step4 = strategy-specific 的本地确定性决策层**：消费 Step2 Observation（主输入）+ 按 `read_mode` 消费 Step3 `observation_read`（可选/必需）+ 策略配置/当前状态 → 本地规则 → 确定性 risk/exit/cost gate → **OrderIntent / HOLD**；实际下单仍由现有 execution/loop/adapter。

- **LLM 不拥有 order 权**：Step3 read 只作可选输入；不读 read 的数字作为 entry/sl/tp/qty；所有数值由本地从 Observation 计算。
- **不读旧 feature/distill/read/decision**；不写旧 `decision`；新 artifact/新 key。
- **0-LLM lane 始终存在**：`read_mode=none` 策略不依赖 Step3；用于 baseline/debug/回放/LLM 故障对照。
- **v0 只做 OrderIntent**：不直接调用交易所；先 0-LLM baseline 回测；read A/B 之后再做 live/execution 集成。

## 2. 命名 / 版本 / 配置 / 产物

- 包：`src/pipeline/strategy_decision/`（`config.py`, `schema.py`, `strategies/vp_trend.py`, `strategies/vp_range.py`, `risk.py`, `builder.py`）；stage：`src/stages/strategy_decision.py`。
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
- v0 **单策略 per decision**（一条 artifact 只对应一个 `strategy_id`；不做多策略仲裁；旧多策略 legacy 不复活）；`--strategy vp_trend|vp_range`；多策略 A/B 用不同运行/artifact。
- `--read-mode` 不覆盖策略要求：策略配置里的 `read_mode` 是契约（`required` 时缺失 fail-closed）；可用实验 variant `read_mode` 配置/`--variant` 记录。v0 baseline 两策略均 `read_mode: none`；read-aware variant 另配 `required`。

## 3. 输出 schema：`strategy_decision/v1` + `OrderIntent`

**Artifact envelope**（建议）：
```json
{
  "key": "...", "stage": "strategy_decision", "schema": "strategy_decision/v1",
  "symbol": "BTCUSDT", "ts": 1796052600000,
  "observation_key": "...", "observation_ref": "observation/...",
  "strategy_id": "vp_trend", "strategy_hash": "...", "strategy_version": "1",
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

## 4. 策略 v0（两个假设；初始参数，未校准，仅作为 baseline 起点）

> v0 只做 **VP + 趋势/区间过滤 + 结构触发**；**不做指标堆叠**（不加 RSI/MACD/StochRSI/CCI/cross 等条件）；EMA/ADX/regime flags 只作过滤，BOS/形态作触发，VP/levels 作位置/锚点。参数先给默认，后续只通过 A/B/ablation 调；不根据旧样本微调。

### 4.1 `vp_trend`（趋势回撤；先实现这个）

**方向/背景（必须同时满足）**
- Long：`timeframes.macro.trend.alignment == "bullish_stack"`（或 `regime.flags.macro_trend_up`）；Short：反向。`regime.flags.macro_trending == true`；`macro.trend.adx.value >= min_macro_adx`（默认 `15`，初始值）。
- 不用 LLM；不要求 macro structure 必须同向（它常滞后/混合；但若 `macro.trend.alignment` 与 macro structure bias 明确相反，可加 `macro_structure_conflict` hold 理由？v0 先记录，不硬过滤——设计待样本验证）。

**位置（回撤，不追）**
- Long：`levels.nearest_support` 存在，`0 <= dist_atr <= max_entry_distance_atr`（默认 `1.0`），且 `price > nearest_support.low`（未破位）；Short 对称用 `levels.nearest_resistance`（`price < resistance.high`）。
- 若 `levels.nearest_support`/`resistance` 缺失 → hold（`no_level`）。

**触发（micro 结构确认）**
- Long：micro 最近 `BOS/CHoCH` 为 bull 且 `age_bars <= trigger_max_age`（默认 `4`；取 `micro.trend.market_structure.events` 中最近的 bos/choch）**或** micro patterns 最近 `pattern_max_age`（`2`）内有 bullish reversal（`bullish_engulfing`/`hammer`/`morning_star`/`bullish_harami`/`tweezer`）；Short 对称（bearish）。
- 没有 trigger → hold（`no_trigger`）。

**入场/止损/目标**
- Entry：v0 **limit only**，Long = `nearest_support.center`，Short = `nearest_resistance.center`（不追 market；`allow_market` 留待 v0.2 ablation）。
- `atr = timeframes.micro.volatility.atr.value`；`buffer = structural_buffer_atr * atr`（默认 `1.0`）；Long SL = `entry - buffer`；Short SL = `entry + buffer`。
- TP：Long = 从 `levels.resistance`（`center > entry`）按距离最近的 band center；Short = `levels.support`（`center < entry`）按距离最近；若 `target_source: micro` 可用 micro VP POC/VAH/VAL 替代；v0 默认用 **levels 的对侧 band**（避免用 LLM/远端 macro 目标太远）；没有目标 → hold。
- 校验：`risk = |entry - sl|`；`risk/atr >= min_sl_atr`（`0.5`）；`|entry-price|/atr <= max_entry_distance_atr`（`1.0`）；`reward_risk >= min_rr`（`1.2`）；**cost gate**：`fee_rt = 2*taker_fee_rate`（从 `config/execution.yaml`，当前 0.001/边）；`net_reward = |tp-entry| - fee_rt*entry`；`net_risk = |entry-sl| + sl_slippage_buffer`（`sl_slippage_buffer` 为 `config/instruments.yaml` 的**绝对价格单位**：BTC 10 / XAUT 1.0；见 §5）；`reward_risk_net = net_reward/net_risk >= min_rr_net`（默认 `1.2`）；不满足 → hold（`rr_too_low`/`cost`）。
- 返回 OrderIntent（含 `risk_pct` 来自风险配置；`pending_timeout_min` 来自配置/ profile execution.pending_timeout_minutes）。

### 4.2 `vp_range`（价值区边界回归；后实现）

- 背景：`regime.flags.macro_trend_range == true`（或 `macro.trend.adx.value < 20` 且 `macro_trending=false`）；macro VP `val/vah` 有效且 `val < price < vah`；VA 宽度 ≥ `min_va_atr * micro_atr`（默认 `2.0`）。
- 位置：Long 靠近 macro VAL（`price - val <= edge_zone_atr*micro_atr`，默认 `0.5`）；Short 靠近 macro VAH。
- 触发：micro 最近 `pattern_max_age`（`2`）有 rejection：Long `hammer`/`bullish_engulfing`/`morning_star` 或 lower-wick ≥ `rejection_wick_ratio`（`0.4`）；Short 对称（shooting_star/bearish_engulfing/evening_star 或 upper-wick）。
- 入场：Long limit = `macro.vp.val`，Short = `macro.vp.vah`；SL = entry ∓ `structural_buffer_atr * micro_atr`（默认 `0.75`）；TP = `macro.vp.poc`（或对侧 VP 边；默认 POC，目标更近；需 ≥ min RR）；`reward_risk_net`/cost gate 同 §4.1；`max_entry_distance_atr` 默认 `1.5`。
- 范围破坏保护：最近 `quality_lookback_bars`（`32`）micro bars 的 high/low 不能超过 macro VAH/VAL ± `quality_tolerance_atr`（`0.25`）→ 否则 hold（`va_broken_recently`）。无数据 → hold。
- 仅 limit；不做 chase / 反手；v0 不依赖 read（`read_mode=none`）。

### 4.3 `read_mode=required` 的消费策略（A/B 用；先定义后实现）

- **只作过滤器/否决，不参与数值**：候选 OrderIntent 已由本地规则生成；仅当 read **有效且通过 grounding**：
  - 方向一致：Long 要求 `bias == "bullish"`（或 `bias=="neutral"` 且 `confidence` 低于阈值？默认不允许 neutral 放行；见下）；Short 要求 `bearish`；
  - `confidence >= min_read_confidence`（默认 `0.55`）；
  - `timeframe_alignment != "conflicting"`；
  - `horizon` 不要求必须 `both`（可配置 `require_horizon: micro|macro|both`）——建议 baseline 只要求方向一致+confidence+alignment；
  - read 缺失/无效/`bias` 不符/低 confidence/conflicting → **不出新 order**（`action=hold`, `degraded`/`reason_codes`，不静默忽略 read）。
- **read 不修改 entry/sl/tp/size**；`read_used=true`，`observation_read_key` 进 key；A/B 同策略/同参数：`read_mode=none` vs `required`。
- `read_mode=optional` 仅实验用（缺失记录 `read_used=false`），默认不启用；v0 不实现 optional 也许更简单（schema 可留）。**待确认**。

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
| 4.1 核心 | `strategy_decision` 包/config/schema/risk/key/artifact/CLI；`vp_trend` 先；`vp_range` 后；`read_mode=none` baseline；tests（fake/纯本地） | 0 LLM；schema/OrderIntent 校验；hold 原因；cost gate；单测；旧 Step3 artifact 可读；config_validate 增加 Step4 校验 |
| 4.2 baseline eval | `scripts/eval_strategy_decision.py`（0 LLM）；旧根 `15m_1h` 跑 0-LLM baseline；报告 `docs/notes/step4-baseline-eval.md` | trade/net R/胜率/费用/回撤/hold 原因；不宣称 edge；可比、可复跑 |
| 4.3 read A/B | `read_mode=required` + 过滤策略；生成 read（需 LLM 预算）；同策略 A/B | read 前后净 R/胜率/回撤/样本；read 成本；不显著/变差则 v0 保持 none |
| 4.4 执行/live（可选，后续） | 接入现有 execution/loop；实际下单/退出 | 单独评审；不改 Step1–3 |

## 7. 需要你确认的 open decisions（我的默认建议）

1. **命名**：`strategy_decision` 包/新 stage/新 key/新 config；单策略 per artifact（`--strategy`），不做多策略仲裁。
2. **v0 顺序**：先 `vp_trend`，后 `vp_range`；基线都 `read_mode=none`；**limit-only**，market/chase 留待 v0.2。
3. **策略初始参数**：按 §4 的默认（`min_macro_adx 15`、`max_entry_distance_atr 1.0`、`structural_buffer_atr 1.0`、`min_sl_atr 0.5`、`min_rr 1.2`、`min_rr_net 1.2`、`risk_pct 0.5%`、`pending_timeout_min` 取 profile）——都是先验起点，之后按 baseline/ablation 调。
4. **read usage**：`required` 只作 filter/veto（bias 同向 + confidence ≥0.55 + alignment != conflicting；horizon 不硬限制）；不改 entry/sl/tp/size；缺失/低信心→hold/fail-closed；`optional` v0 不做。
5. **退出/成本**：v0 固定 SL/TP（+limit pending timeout）；fee 用 `execution.yaml` 0.001/边，slippage buffer 用 `symbol_config` / 默认 0.25 ATR；同一 bar 同时触 SL/TP 按 SL 先（保守）；不做 trailing/partial。
6. **数据/区间**：baseline 先旧根 `15m_1h` 全有效网格；之后 1h_4h/新根。新 `strategy_decision` 不改 Step1–3；执行层集成放最后。

> 以上接受后，下一步实现 4.1（`vp_trend` baseline），跑 4.2 0-LLM baseline；read A/B 等 baseline 出来再花 LLM 预算。
