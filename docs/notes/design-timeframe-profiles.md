# 周期无关架构设计：Timeframe Profiles（调查 + 方案）

> 2026-12-16 · 先调查再设计；**本文件只做调查/设计，未改代码/配置/数据**。
> 背景：当前 `micro=15m / macro=1h / 决策 30m`；E0–E2 证明 30m 策略族毛 edge≈0、费用 0.59R/笔，且大量参数按 15m/1h 调。用户提出：借换周期之机把「周期相关」做成**可切换的 profile 架构**——能用 macro/micro/时长算的就自动算，不能算的显式配置好，未来换周期不牵一发动全身。

## 0. 先对齐命名/顺序（不是「跳过 1h/4h」）

- 当前：`micro=15m`，`macro=1h`，决策网格 = 2×micro = **30m**（backtest manifest `default_grid_step=2`）。
- 我说的「4h/1h」= **macro=4h、micro=1h、决策 4h**（micro×4；即你说的 1h/4h）。**下一步先做这个**，不是直接跳 4h/1d。
- 之后再考虑「macro=1d、micro=4h、决策 4h 或 1d」（需要 1d warmup，BTC 才够历史；XAUT 仅 ~8.5 个月）。
- 以后统一写作 **`micro/macro`**（如 `1h/4h` = micro 1h、macro 4h），不再混用 `4h/1h`。

## 1. 调查：哪些地方和「周期」耦合

### 1.1 已经自适应（可复用，不用大改）
- **LLM prompt 周期**：`config/prompts/market_read.md` 已有 `<<MACRO_INTERVAL>>`/`<<MICRO_INTERVAL>>`，`read.py build_prompt` 从 `cfg.data.timeframes` 填；chart/read snapshot 也用 config 的 interval。
- **pending 超时 → fill_window**：`pending_timeout_macro_bars` → `pending_timeout_minutes` → `pending_fill_window`（按 macro/micro 比换算 micro bars）；audit/backtest/live 共用（概念上自适应）。
- **manifest**：记录 `timeframes`、`default_grid_step`；`verify_manifest` 发现 config 周期 ≠ manifest 会抛 `ManifestMismatch`（已提示「换周期请新建数据根」）。
- **策略/exit 大部分是 ATR/R 尺度**：`structural_buffer_atr`、`min_sl_atr`、`max_entry_distance_atr`、`min_va_atr`、`edge_zone_atr`、`min_rr`、exit `breakeven_r/trail_*/partial_tp` → 语义上可跨周期（数值仍需重验）。
- **成本/口径**：`audit_cost_params` 从 execution/symbol 读（fee/SL buffer）；`audit_key` 含 `audit_params_hash`。

### 1.2 需要「由 macro/micro/时长计算」的（当前写死或 bar 数）
| 项 | 现在 | 问题 |
|---|---|---|
| 特征窗口 | `distill.py` 默认 `window={macro_bars:336, micro_bars:240}`；`distill.yaml` **没有 window 段** | 336×1h=14d / 240×15m=2.5d；换周期后同 bar 数=不同日历跨度（336×4h=56d；336×1d=336d）；且**不在 distill 文件 hash 里** |
| 决策网格 | `system.yaml grid_step: 4` 默认；backtest manifest=2 | 应等于 `决策间隔 / micro`（30m→2；4h→4 micro） |
| 派生 lookback | `window_at` 写死 `OI[-2:]`、`LS[-1:]`、`funding[-1:]`（`derived_digest_inputs` 同） | 是「最后 2 行/1 行」而非时长；4h/1d 决策下语义变（2h 变？） |
| `vp_range.quality_lookback_bars: 32` | 32 根 micro（8h） | 换周期=32×1h=32h / 32×4h=5.3d；应按「时长→bars」或 profile 重定 |
| pending 等待 | `execution.yaml pending_timeout_macro_bars: 2`（=2h） | 可算，但应明确是「时长」还是「macro bars」；且**未进 audit key**（见 1.4） |
| live/gate 决策间隔 | `gate.py`/`live_runner.py` 默认 15m；`core.pulse.interval_minutes=15.0` | **没跟 manifest/grid step 对齐**：backtest 决策 30m、live 默认 15m（现存不一致） |
| UI/CLI 标签 | `run.js` 写 `×15m/×1h`；`run.html` 选项 15m/30m/1h；`run.py`/`pipeline_api` 文本 | 换周期后显示错 |
| chart/prompt 其他 | prompt 已有 interval 占位；chart 用 config interval | 但 prompt 里「趋势/结构」叙述与视觉窗口长度可能需按 profile 重写/校验 |
| 数据/归档范围 | `history` 30d；`distill` warmup 14d+2.5d | 新 profile warmup 需按窗口时长重新算；XAUT 历史仅 ~8.5 个月 |

### 1.3 只能「显式配置 + 按周期重新校准」的（不能自动算）
- **指标 bar 长度**：`ema_periods [9,21,50,200]`、`rsi_period 14`、`kdj 9/3/3`、`bollinger 20`、`keltner 20`、`atr_period 14`、`trend_lookback 20`、`volume_ma_period 21`、`cvd_window 48`、`volatility_baseline_window 50`、VP `resolution_bins 300`/node 阈值。
  - **不能机械 ÷4 或 ×4**：EMA/RSI 的平滑依赖 bar 数；15m 的 EMA9=2.25h，若「日历等价」变 1h 的 EMA2 就失去意义。应按目标周期重新选（如 4h 的 EMA 9/21/50/200 = 1.5/3.5/8/33d，天然适合波段）。
- **regime 阈值**：`trend_intensity 0.2/0.4`、`volatility_ratio 1.25/2.2`、`squeeze 1.0`、`volume_participation 1.0`、CVD 0.25/0.5、LS 1.5/0.6 —— 依赖各周期指标分布，**必须用新周期数据重校准**（预注册分位/分布规则，不在 test 上调）。
- **策略数值**：ATR/R 参数（buffer/min_sl/max_entry/min_rr/edge/va）虽然尺度无关，但 ATR 时间尺度变了，**仍需按新周期验证**；`target_source`/`allowed_macro`/`quality_lookback` 需重定。
- **执行**：`sl_slippage_buffer`（价格单位，BTC 10/XAUT 1）是交易所微观滑点、不随周期变，但相对更宽止损占比变小；`partial_tp`/BE/trail 是 R 尺度可保留；`pending_timeout` 应改时长（如 2h→8h/1 macro bar）并进 key。
- **read/LLM**：若用 LLM read，prompt/visual/模型需按新周期适配（新 `read_key`、重读、预算）；**rule-read 0 LLM 可先绕过**（但 rule 的 EMA/regime 也是 bar 数，见 1.3）。

### 1.4 版本/key 缺口（做 profile 前必须修，否则会静默复用旧产物）
1. **`distill_version` 没覆盖 window 默认值与 profile/interval**：`distill_version = DISTILL_VERSION + canon_hash(distill.yaml)`；window 默认 336/240 不在文件里 → 改窗口/周期（若不动 distill.yaml）**不会换 feature key** → 错复用旧 feature/read。
2. **`audit_key` 没覆盖 pending timeout/fill_window / micro 周期**：`audit_params_hash` 只有 fee+SL buffer；把 pending 2h 改成 8h（或换 profile）会改变成交/结果，但 audit key 不变 → 静默复用旧 audit。应把 `fill_window`（或 execution/profile hash）纳入 audit key。
3. **`read_key` 的 prompt_hash 是模板原文 hash，不含填进去的 interval/时长**：若 profile 只改时间/提示（feature key 未变），可能复用旧 read。应把 profile hash（或 filled prompt hash）纳入 read key。
4. **`strategy_hash` 只含 global⊕symbol 配置**：若 profile 提供策略覆盖（如 quality lookback 时长→bars），必须把 profile 解析后的生效值纳入 hash。
5. **同一数据根混 profile**：`latest_decisions` 按 ts+created_at 取最新；不同 profile 的 ts 可能重叠 → 混用。应「一个 profile 一个数据根」+ manifest 记录 `profile/profile_hash/decision_interval` 并在 `verify_manifest` 校验。
6. **live/backtest 网格不一致**：manifest step=2（30m）vs live gate 默认 15m；profile 应统一 `decision_interval` → backtest grid = live decide interval。

## 2. 方案：Timeframe Profile（目标架构）

### 2.1 核心思想
- 引入 **profile**：一套自洽的「周期 + 决策间隔 + 窗口 + 指标长度 + regime 阈值 + 策略/exit 覆盖 + execution 超时 + 派生 lookback」配置。
- **当前 15m/1h 视为 legacy 默认 profile**，配置文件/公式保持兼容（现有 29.4d read/decision/audit key **不变**）；新 profile 用 `config/timeframes/<id>/` + **独立数据根**（manifest 记录 profile）。
- 代码只从 **profile resolved config** 读取；不再散落写死 15m/1h/336/240/32/2h。

### 2.2 Profile 文件结构（建议）
```
config/timeframes/
  1h_4h/
    profile.yaml        # 周期/决策间隔/窗口时长/pending 时长/派生 lookback/策略覆盖
    distill.yaml        # 该 profile 的 features 配置（结构/指标/regime/window；完整独立）
    prompt.md?          # 可选：该 profile 的 market_read prompt（无则用基础模板 + interval 变量）
    # 策略：沿用 config/strategies/*/config.yaml（ATR/R 参数）；profile 只放需要按周期的覆盖（如 quality_lookback_minutes、allowed_macro 默认）
```
`profile.yaml` 示例（4h 决策 = micro 1h / macro 4h）：
```yaml
schema: 1
id: 1h_4h
timeframes: {micro: 1h, macro: 4h}
decision_interval: 4h          # → grid_step = 4h / 1h = 4 micro bars
windows: {micro_hours: 60, macro_hours: 336}   # 日历时长 → bars = hours/interval；校验 ≥ 指标 warmup
# 也可允许显式 bars；但默认用时长，避免 336 bars 在不同周期变成 14d vs 336d
execution:
  pending_timeout: 4h          # 或 macro_bars: 1；→ fill_window = 4h/1h = 4 micro bars（进 audit key）
derived:
  lookbacks: {open_interest_hours: 4, long_short_ratio_hours: 1, funding_hours: 8}  # 转成 rows
strategy_overrides:
  vp_range: {quality_lookback_minutes: 480}   # 8h → 8 根 1h
  vp_trend: {}                 # ATR/R 参数沿用；按新周期验证
read:
  mode: rule_momentum          # 0 LLM 实验；正式可切 llm（需重读预算）
```
- `distill.yaml` 每个 profile 独立（`window` 可以显式写 bars，或由 profile 的 `windows` 计算后注入 effective config；**effective distill 的 canonical hash 进 `distill_version`**）。
- `windows` 用「时长→bars」：`bars = round(hours*60 / interval_minutes)`；打印/校验实际覆盖的日历时长，避免舍入漂移；每 profile 的指标 warmup（如 EMA200 + lookback）必须 ≤ window，否则启动校验报错。

### 2.3 「自动算 vs 配置 vs 不变」分类（回答需求）
| 类别 | 项 | 规则 |
|---|---|---|
| **自动算（macro/micro/时长）** | 决策网格 step | `decision_interval / micro_interval`（必须整数 ≥1） |
| | 特征窗口 bars | `windows.*_hours` → bars；校验 ≥ 指标 warmup；注入 effective distill |
| | pending timeout / fill_window | `execution.pending_timeout`（时长）→ micro bars；进入 audit key |
| | derived lookback rows | `derived.lookbacks`（时长）÷ 派生数据行间隔（OI/LS 1h、funding 8h）→ 取最后 N 行 |
| | `quality_lookback_bars` | `quality_lookback_minutes / micro_minutes`（≥1） |
| | chart/prompt/labels | 由 intervals 渲染；prompt 模板变量；UI 显示由 profile |
| | live decide interval / gate / pulse | **同 `decision_interval`**（修现存 15m vs 30m 不一致） |
| | warmup/归档长度 | `max(windows, indicator warmup)` + 余量；归档脚本按 profile 算 |
| **显式配置（profile/distill）** | 指标 bar 长度 | EMA/RSI/KDJ/BB/KC/ATR/trend_lookback/volume_ma/cvd/vol_baseline/VP bins | 每个 profile 明确值 + 选择理由（不机械缩放） |
| | regime 阈值 | 每个 profile 用新周期数据**重校准**并记录来源/分位 |
| | 策略/exit 数值 | ATR/R 参数沿用当前值作起点，按新周期验证；profile 可覆盖 `allowed_macro`/`target_source`/`quality_lookback` |
| | `sl_slippage_buffer` | 每 symbol 价格单位（交易所微观），默认沿用；可选 profile 覆盖 |
| | fee / precision / min qty | 不变 |
| **不变（scale-free）** | exit R 倍数（BE/trail/partial）、min_rr、ATR 乘数、fee、audit 口径 | 语义保留；数值仍需新周期验证 |

### 2.4 版本 / key / 数据根规则（关键）
- **当前 legacy profile**：`config/distill.yaml`、`system.yaml`、`execution.yaml`、`strategies/*` 原样；`distill_version`/`strategy_hash`/`audit_params_hash`/prompt/visual **公式与值不变** → 现有 29.4d 产物、shadow 60d 产物都继续有效（回归测试锁 hash）。
- **新 profile**：
  - `profile_hash = H("profile", {id, timeframes, decision_interval, windows, distill_effective_canon, strategy_effective, execution_timeout, derived_lookbacks, prompt/read mode, visual})`。
  - `distill_version = f"{DISTILL_VERSION}-{canon_hash(effective_distill)}-{profile_hash}"`（当前 legacy 不加 profile 段）；`feature_key` 自动变 → `read_key` 自动变。
  - `read_key`：LLM 模式为 `H("read", feature_key, model, prompt_hash(effective/filled), visual_hash, READ_VERSION, profile_hash)`；rule 模式为 `H("read", feature_key, rule_ver, profile_hash)`（无需 LLM；规则版本常量）。
  - `strategy_hash`：effective strategy config = base ⊕ symbol ⊕ profile overlay → 自动进 hash。
  - `audit_params_hash = H("audit_params", fee, SL buffer, pending_fill_window, profile_hash)`（若实现时担心旧 key：新公式只用于 profile 或 bump AUDIT_VERSION；推荐一次性 bump `AUDIT_VERSION=3` 并重算 audit 0 LLM；旧 v1/v2 audit 保留）。
  - `manifest`：加 `profile`/`profile_hash`/`decision_interval`/`grid_step`；`verify_manifest` 校验（换 profile/换周期 → 拒绝旧根，提示新建数据根）。
  - 数据根：**一个 profile 一个数据根**（如 `backtest/` legacy 当前；`backtest_1h_4h/`）；`BINARY_STAR_DATA_ROOT` 指定；目录结构不变（history/feature/read/decision/audit/patch/live/logs）。
  - 归档长度/前导：warmup + 目标天数；由 profile 计算；`scripts/backfill_archive.py` 按 profile 的 intervals→klines 拉 1h/4h/1d。

### 2.5 落地阶段（建议；先设计确认再动手）
- **P1 配置解析层**：profile resolver（legacy 默认 / `config/timeframes/<id>`）；时长→bars 工具（window/decision/pending/quality/derived）；`system/config` 加载 resolved；**当前 key/hash 不变**回归测试；文档。
- **P2 键/清单/执行对齐**：manifest profile；`distill_version`/`strategy_hash`/`read_key`/`audit_params_hash`（含 fill_window）；`AUDIT_VERSION` bump+重算（0 LLM）；gate/live decision interval = profile decision interval；UI/CLI 标签去硬编码；测试。
- **P3 归档扩展**：`backfill_archive.py` 支持 `--intervals`/任意 `--total-days`/profile warmup；4h/1d klines；metrics/funding；shadow 验证。
- **P4 第一个新 profile `1h_4h`**：用 180–360d BTC 归档（XAUT 180d）→ 按分布重校准 regime/指标；rule-read 0 LLM → v2 评估/gross vs fee/folds；对比 30m。只有毛 edge 覆盖成本才谈后续。
- **P5（仅当 P4 有信号）**：XAUT 4h/1h 180d；LLM read 对照（预算）；若 official 迁移：新数据根/新 profile、旧数据保留。
- **1d/4h**：只在 4h/1h 有信号后做 BTC（需 ~700–1000d 归档；XAUT 历史不够）。

## 3. 关键结论（给决策）
1. 你的担心正确：**直接换周期会坏在一堆 bar 数参数上**；且现有代码还有 4 个 key/对齐缺口（distill window 未 hash、audit 未含 fill_window、prompt 未含 interval/profile、live 决策间隔 15m 与 backtest 30m 不一致）。
2. 建议**先做 profile 架构（P1–P2，0 LLM、当前 legacy 完全兼容）**，再做 **`1h_4h`（micro=1h/macro=4h）** 的归档+重校准+rule-read 实验；**不直接跳 4h/1d**。
3. 周期迁移不会自动创造 edge；P4 仍以「毛 edge 能否覆盖成本」为唯一标准；不过则回到策略逻辑/数据源/停止。
4. 不改当前 `backtest/`、当前 config 值、当前 read/decision/audit；新 profile 用新数据根 shadow 起步。

## 4. 实施状态（2026-12-16）

### 已完成：P1–P2（commit 见 git log；当前 legacy 完全兼容、0 LLM）
- **P1 profile 解析**：`src/pipeline/profile.py`（legacy 默认 + `config/timeframes/<id>/{profile,distill}.yaml`）；
  - 新 profile `1h_4h` 骨架（micro=1h / macro=4h / 决策 4h；windows micro 240h→240 bars、macro 840h→210 bars，满足 EMA200 warmup；pending 240min→fill_window 4；derived OI 4h/LS 1h/funding 8h；vp_range quality 480min→8 bars；**distill/regime 阈值待 P4 按 4h/1h 重校准**）。
  - `windows` 用「时长→bars」并校验 ≥ 指标 warmup；`decision_interval_minutes → grid_step`；`pending_timeout_minutes → fill_window`；`derived_lookbacks` 时长→行数；`strategy_overrides`（`quality_lookback_minutes→bars`）。
  - `load_system_config` 对非 legacy profile 覆盖 intervals/limits/grid_step；`load_distill_config`/`window_bars`/`window_at`/`pending_*`/`strategy config` 全部走 profile。
- **P2 keys / manifest / audit / live 对齐**：
  - `distill_version`：legacy = 旧公式不变；新 profile = effective distill + profile_hash。
  - `read_key`：legacy 不变；新 profile 追加 profile_hash；`prompt_hash` 支持 profile prompt；read 产物记录 `profile/profile_hash`；stale 检查含 profile。
  - `strategy_hash`/`load_strategy_config`：包含 profile 生效覆盖（legacy 无覆盖 → 不变）。
  - `audit_params_hash`：新增 `pending_timeout_minutes`、`fill_window`、`profile`、`profile_hash`；`AUDIT_VERSION` **2→3**；主根 audit 已重算 v3（BTC 222 / XAUT 40，0 LLM；总额与 v2 一致：all −48.94/−19.00；旧 v1/v2 保留）；旧 v2 patch 报告现在被 apply guard 拒绝（当前 0 条 v3 报告）。
  - `manifest`：新 profile 写 `profile/profile_hash/decision_interval_minutes` + `default_grid_step=grid_step`；`verify_manifest` 拒绝跨 profile / 跨 grid / legacy↔profile 混用 → 必须独立数据根。
  - **live/gate/pulse 决策间隔**：`live_runner`/`start_runners` 默认由 profile/manifest 推导（legacy = manifest step×micro = 30m；新 profile = decision_interval）；`health.pulse.interval_minutes` 同步；修复此前 live 默认 15m vs backtest 30m 的不一致。
  - `/api/health` 增加 `profile`（id/legacy/micro/macro/decision_interval/windows/read_mode）；backtest plan 增加 profile/intervals/decision interval、`step_minutes`/`warmup_days` 由 profile 推导；Run 页 raw 说明用 plan intervals。
  - 测试：`tests/unit/test_timeframe_profile.py`（legacy 快照 hash 不变、1h_4h 解析/时长→bars、key/read profile、manifest 隔离/拒绝、错误校验）；全量 334+ 测试。
- **未做 / 后续**：
  - **P3**：`backfill_archive.py` 扩展（4h/1d klines、任意天数、warmup 前导、profile 驱动）；目前仅 15m/1h/60d 验证过。
  - **P4**：`1h_4h` 的 distill/regime 重校准 + **rule_momentum read 模式**（profile 已留 `read.mode` 字段，目前实现仅支持 `llm`；rule-read 待 P4 落 `read` 合成与 key/产物）；180–360d BTC 归档 shadow、v2 评估。
  - UI：`run.html` 的步长下拉标签（15m/30m/1h）仍为 legacy 文案（后端 step/decision 已按 profile）；其他工具页/文档中的 15m/1h 字面量、`build_mock` 的 cost_model 新字段、`scripts` 硬编码 15m 假设待清理。
  - 1d/4h（micro=4h/macro=1d）与 XAUT profile 未建；XAUT 归档仅 ~8.5 个月。

### 已完成：P3–P4（2026-12-16 晚；0 LLM）
- **P3 归档扩展**：`scripts/backfill_archive.py` 新增 `--profile --fresh --from/--to/--total-days --apply` 新根模式：
  - klines 用 monthly zip（当前月/缺月回退 daily）、metrics daily（5m→小时 OI/LS）、funding monthly；
  - raw_start = target_start − profile warmup（1h_4h: 35d+1d）；按 symbol 写 `history/{micro,macro}.jsonl` + derived + manifest；
  - 本次产出：BTC 180d（target 2026-06-13..2026-12-10；raw 2026-05-08 起）：1h 5193 bars、4h 1299 bars、OI/LS 5193、funding 621 → `/tmp/bs_1h_4h_legacy`。
- **P4a rule_momentum read（0 LLM）**：`src/pipeline/read.py::rule_market_read`（与 P0-3 同口径）+ `keys.RULE_READ_VERSION/rule_read_key`；`read_key_for`/`build_read`/`current_versions`/stale/`run`/plan 估计按 `profile.read.mode` 分派；rule read 产物带 `read_mode=rule_momentum`，不渲染图表/不调 LLM。
- **P4b 校准**：`scripts/calibrate_profile.py`（写报告 [exp-1h_4h-calibration.md](exp-1h_4h-calibration.md)）：按 legacy regime 占比校准 1h_4h 阈值（calib 前 60%=653 ts；holdout=436）：
  - trend 0.199 / strong 0.389；vol base 1.161 / extreme 2.511；squeeze 0.976；volpart 0.962；CVD 保留 0.25/0.5（legacy 旧阈值从不触发，占比≈0）；
  - regime 占比 legacy→1h_4h calib：TREND 0.536→0.533、STRONG 0.181→0.179、EXPANDING 0.201→0.202、CHAOS 0.014→0.015、SQUEEZING 0.253→0.253、VOL_SURGE 0.377→0.377；holdout 有漂移（EXPANDING 0.271）。
  - **架构修正**：manifest 改为绑定 `scheme_hash`（只含周期/网格/窗口/派生 lookback，即「数据形状」）；`profile_hash`（含 distill/策略/read 模式）变化时 **不要求新建数据根**（feature/read/audit key 自动变）；重校准后复用同一 raw 根。
- **P4c 全链路（真实产物，0 LLM）**：`feature → rule read → decision → audit → eval`（脚本 `scripts/eval_profile_run.py`）：
  - `1h_4h` BTC 180d：1089 decisions；64 orders（29 closed / 32 no_fill / 0 open accepted）；accepted 24 closed；
  - **net −7.10R**（all −7.29R）；**gross +2.65R（+0.110R/笔）**；fee +9.75R（+0.406R/笔）；avg risk 0.646%；win 29.2%；breakeven fee 0.000272/边；
  - test −2.31R；3 折 [−3.49,−1.30,−2.31]；6 折全负；4 周窗 [−2.66,−0.89,−2.33,−1.22]；bootstrap 95% CI [−14.94,+0.32] P(>0)=0.031；**零基线门禁 FAIL**。
  - 对比 legacy 30m 60d：每笔净 −0.296 vs −0.573；每笔 fee −0.406 vs −0.591；每笔毛 +0.110 vs +0.053 → **高周期确实改善了成本比例与每笔亏损，但毛 edge 仍 < fee，且所有折/周窗为负**；4h accepted 样本仅 24 笔/180d，仍偏少；[exp-1h_4h-baseline.md](exp-1h_4h-baseline.md)。
- **结论**：`1h/4h` + 校准 regime 仍未产生成本后正期望；**不迁移生产、不花 LLM、不实盘**；下一步应换策略逻辑/数据源（或测试更宽风险/更严格入场/4h/1d，但需先有毛 edge 假设，而非继续调参）。
- **仍未做/优雅度欠账**：UI `run.html` 步长下拉与部分工具页 15m/1h 字面量、无 profile 选择器/初始化命令（仍靠 env+手写 profile 目录+新数据根）；`build_mock`/P0 脚本仍是 legacy-only；rule read 仅 `rule_momentum`；XAUT 180d 未跑；1d/4h 未建；决策/审计全链路在 180d 上约 6 分钟（可优化）。

## 5. P5 优雅度收口：显式 profile（所有周期一视同仁）+ CLI + 命名统一

### 5.1 回应「`config/timeframes/<id>/{profile,distill}.yaml` 算什么 overrides？15m_1h 在哪？」
- 之前确实是半吊子：只有新 profile 显式（`1h_4h/`）；当前 15m/1h 是**隐式 legacy**（直接用 `config/system.yaml` + `config/distill.yaml` + `config/execution.yaml`，`profile.py` 里特判拼出来）——所以看不到 `15m_1h`，用户问得对。
- 现在**所有 profile 都显式、平等**：
```
config/timeframes/
  15m_1h/                # 当前生产 profile（原隐式 legacy 的显式化；键/哈希完全不变）
    profile.yaml         # 周期/决策/窗口/pending/derived/策略覆盖/read 模式（无注释、无 description）
    distill.yaml         # 原根目录 distill 的内容（单一来源）
  1h_4h/                 # 下一个 profile（命名统一为 <micro>_<macro>；配置等价）
    profile.yaml
    distill.yaml         # 已按 legacy regime 占比校准
config/system.yaml       # data.profile: "15m_1h"（显式默认）；已删除 data.timeframes / data.grid_step
config/execution.yaml    # 仅 exit_policy / taker_fee_rate；已删除 pending_timeout_macro_bars
config/distill.yaml      # 已删除（不再有根目录 distill 副本）
```
- **不再有隐式 legacy 构造**：`profile.py` 统一从 profile 目录解析；只有 `key_era` 一个兼容开关：
  - `15m_1h`：`key_era: legacy` → `distill_version 1-0f78ad4b75bd`、read_key、strategy_hash、audit_params_hash `0c7a778b689f`、prompt/visual 等**与旧完全一致**（`key_profile=""`；现有 read/decision/audit 继续有效；manifest 无 profile 也兼容）。
  - 新 profile：`key_era: profile` → `key_profile=id`、`profile_hash/scheme_hash` 进 distill/read/audit key；`scheme_hash` 只含数据形状（周期/网格/窗口/派生 lookback），重校准 distill/改策略/改 read 模式**不需要新建数据根**。
- 数据根：`15m_1h` → `backtest/`（现有）；新 profile → `backtest_<id>`（manifest profile 校验拒绝混用）；`profile show` 会打印数据根/归档提示。
- 命名统一：`15m_1h`、`1h_4h`、未来 `4h_1d`；早期实验名已统一为 `1h_4h`（旧 key 的历史 shadow 在 `/tmp/bs_1h_4h_legacy`，重跑按新 id 重建数据根）。

### 5.2 Profile CLI（`python3 -m src.pipeline.profile`）
```
list                         # 列出所有 profile（周期/决策/窗口/warmup/read/era；标当前）
show [id]                    # 解析后的完整生效配置 + 数据根/归档提示
validate [id]                # 校验文件/周期/决策间隔/窗口≥warmup/pending/derived/read
use <id> [--dry-run]         # 切换 system.yaml data.profile（提示数据根）
init <new_id> --from <base>  # 从现有 profile 复制脚手架（自动 key_era=profile + 下一步提示）
```
- `init` 后流程：改 profile.yaml/distill.yaml（周期/窗口；regime 需按新周期校准）→ `validate` → `backfill_archive --profile <id> --fresh ...` → feature/read/decision/audit → 评估；不再靠手写两文件+猜字段。
- UI：`run.html` 步长下拉改为通用 `1×/2×/4×micro`（按当前 profile 解释；`run.js` raw 标签已用 plan intervals）；`/api/health` 带 profile。

### 5.3 优雅度自评（诚实）
- **已干净**：单一 profile 目录/单一 distill 来源；所有 profile 显式；key/audit/manifest 自动跟 profile；15m_1h 零破坏；重校准不换数据根；CLI 可发现/校验/切换/脚手架；测试 340。
- **仍不够优雅（有意保留/待做）**：
  - `key_era: legacy` 特判（15m_1h 之外无）——为了旧产物兼容，必须保留；文档/测试锁定。
  - 数据根仍靠 env（`BINARY_STAR_DATA_ROOT`），CLI 只给提示；未做「profile 自动绑定并创建数据根」。
  - `build_mock` / P0 脚本仍是 15m/1h legacy-only；`config/execution.yaml`/`system.yaml` 里保留旧字段作兼容镜像（注释标明 canonical=profile）。
  - 新 profile 的 LLM read（prompt/visual 适配 + 预算）未接；目前只有 `rule_momentum`。
  - 无 UI profile 选择器（改 system.yaml/CLI 切换 + 重启）；`run.html` 标签已通用但仍非按 profile 动态渲染。
  - 性能：180d 4h 全链路 ~6 分钟；未缓存/并行。
  - 命名：历史报告/`/tmp/bs_1h_4h_legacy` 仍带 `1h_4h`（文档已注明）。

### 5.4 下一步：回到策略/蒸馏本身（不再先折腾周期）
- 用户判断：4h/1d 数据少；策略可能本身有大缺陷/focus 不对/用多用少/蒸馏有空间 → 下一阶段做 **策略+蒸馏审计**（0 LLM）：
  1. **用途矩阵**：distill 产出（EMA/RSI/KDJ/BB/KC/ATR/CVD/vol/VP/HVN/LVN/VAH/VAL/regime 12 booleans/OI/LS/funding）vs `vp_trend`/`vp_range`/rule-read/LLM prompt 实际使用的字段；找出「算了没用/用了没用对」；
  2. **策略逻辑审计**：`vp_trend` 入场（结构位、回踩/追单、EMA/RSI/regime 过滤）、`vp_range` fade/rejection、仲裁（trend vs range、HOLD 比例）、target_source、SL/TP、exit（BE 1R/trail 1R/partial 2R）逐个对照 E0 证据（moved SL、BE 过早、TP 太近、方向准确率≈50%）；
  3. **证据切分**：按 regime/direction/strategy/exit_reason/入场距离/ATR/RR/持有时间 的毛/净 R、MAE/MFE、胜率；看 edge 是否集中在某子集/被谁吃掉；
  4. **蒸馏空间**：regime 阈值/指标长度（含 CVD 从不触发、vol/trend 占比）、VP bins/结构节点、派生数据（OI/LS/funding 目前基本没用）、read（rule vs LLM 方向准确率≈50%）；
  5. 输出：缺陷清单 + 可检验的 2–3 个最小策略/蒸馏改动假设（预注册，0 LLM），再决定是否动策略代码/参数。
- 不再优先：4h/1d（数据少、已证 1h/4h 无成本后正期望）、LLM 预算、生产迁移。

### 5.5 profile.yaml 的定位 & 根目录 YAML 是否与周期无关

- **`profile.yaml` = 时间尺度/切换配置**（不是策略参数）：声明 `timeframes`、`decision_interval_minutes`、`windows`（时长→bars）、`execution.pending_timeout_minutes`、`derived_lookbacks`（时长→行数）、`strategy_overrides`（按周期覆盖策略参数）、`read.mode`、`key_era`。**换周期 = 换 profile 目录**；策略逻辑/参数仍在 `config/strategies/`，profile 只按需覆盖。
- **根目录现在只有 3 个 YAML**（`config/distill.yaml` 已删除；`data.timeframes/grid_step` 已从 system.yaml 删除；`pending_timeout_macro_bars` 已从 execution.yaml 删除）：

| 文件 | 定位 | 与周期有关吗？ |
|---|---|---|
| `config/system.yaml` | 全局运行时：symbol/数据根/profile 选择器/派生采集/网络/LLM | **基本无关**。`data.profile` 是选择器（指向 profile）；`data.derive.long_short_ratio_period: 1h` 是**全局数据粒度契约**（派生行按小时；profile 的 lookback 按时长换算行数，假设此粒度）——不是交易周期 |
| `config/execution.yaml` | 执行层：exit_policy（R 倍数）+ taker fee | **无关**。stop/trail/BE/partial 都是 R 倍数（scale-free；数值可跨周期，语义不变）；费用与周期无关；pending 已移入 profile |
| `config/visual.yaml` | 图表样式 | **基本无关（仅视觉）**。`chart_trendline.window/peak_count` 是**图表绘制的 bar 数**（不参与特征/策略/决策；只影响图表视觉并进 visual_hash→read_key）——残留项，若未来给不同 profile 不同图表长度可移入 profile |
| `config/strategies/*/config.yaml` + `symbols/*.yaml` | 策略默认参数/按 symbol 覆盖（非根目录 YAML） | **部分相关**：ATR/R 参数尺度无关但数值是按 15m/1h 调过的；`vp_range.quality_lookback_bars` 是 bar 数（1h_4h 已在 profile 里用 `quality_lookback_minutes` 覆盖）；根本解决是后续策略/参数审计（当前阶段）而非再拆文件 |
| `config/timeframes/<id>/distill.yaml` | 该 profile 的特征/指标/regime 配方 | **强相关**：指标 bar 长度、VP、regime 阈值都按周期；已移入 profile |
| `config/timeframes/<id>/profile.yaml` | 该 profile 的时间尺度/切换配置 | **强相关**：见上 |
| `config/prompts/*.md`、`config/symbols/*.yaml` | 读盘 prompt、品种精度/滑点 | 基本无关；prompt 用 `<<MACRO_INTERVAL>>/<<MICRO_INTERVAL>>` 占位；profile 可覆盖 prompt 路径 |

- 结论：**周期相关内容已收口到 `config/timeframes/<id>/`（profile+distill）**；根目录只剩「全局运行时/执行/视觉」；残留的 `long_short_ratio_period`（数据粒度契约）与 `chart_trendline.window`（视觉）已标注、不参与策略/决策。

### 5.6 策略内「与周期相关」的参数怎么处理（已落地部分）
- **分类**：
  - **bar 数 / 时间尺度**（只对某周期有意义）→ 必须移出 `config/strategies/`，放 profile，用**时长**声明：`quality_lookback_minutes → quality_lookback_bars` 由 profile 换算。已做：`vp_range.quality_lookback_bars` 从策略 config/schema/进化白名单移除；`15m_1h` profile 加 `quality_lookback_minutes: 480`（→32 bars，strategy_hash 不变）；`1h_4h` 已有 480（→8 bars）。
  - **ATR / R / ratio / 布尔 / 方向选择**（语义与周期无关）→ 留在策略 config 作共享默认；需要按周期调整时用 `profile.strategy_overrides`（如 `allowed_macro`、`min_rr`、风险宽度、`target_source`）。数值可随周期重验，但不需要换单位。
  - **策略逻辑**（`micro/macro` 抽象字段）→ 与周期无关；但 `vp_trend`/`vp_range` 的 docstring 仍写 15m/1h（AST 进 strategy_hash；改=新策略版本，留到策略重构时一起做）。
- **进化/写回**：当前 patch 写的是共享 `config/strategies` 与 `config/execution`；非 legacy profile 上 evolve/apply 已加 guard 拒绝（避免污染 15m_1h）。未来若在 1h_4h 上进化，应把 patch 写入该 profile 的 `strategy_overrides`（profile-scoped patch）——尚未实现。
- **审计报告**：策略+蒸馏审计见 [strategy-distill-audit.md](strategy-distill-audit.md)（0 LLM；含 `vp_range` 拒绝确认 bug、VP 未参与 read/regime、no_fill/MFE 等证据与最小假设）。
