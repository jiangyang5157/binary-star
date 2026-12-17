# Config / Prompt / 架构评审（2026-12-18）

> 范围：`config/` 目录、prompt 归属、命名/路径、timeframe profile、策略插件、symbol customize、进化 patch 的 symbol overrides。**本轮只评审 + 提议，不改 config/代码**（除新增本文件）。
> 结论：**不建议“把 prompts 全部平铺到 config 根”或全局重命名**；建议按“归属”整理 prompt（全局/策略/实验分开）、做少量路径纠正与优先级修正；现有四大架构方向正确，但有几处需要修。

## 1. Config 里没有用/价值低/误导的项

| 项 | 现状 | 建议 |
|---|---|---|
| `labs/prompts/classifier_master.md`、`classifier_brief_sniper.md`、`strategy_master.md`、`strategy_vp_structure.md` | **`src/` 0 引用**；仅 `scripts/llm_strategy_pilot.py` / `stage3_llm_classifier.py` 实验脚本用；`strategy_vp_structure` 甚至没有对应 `config/strategies/vp_structure` | 移到 `labs/prompts/`（或对应策略目录）；不要留在全局 `prompts/` 造成“策略配置很散”的误解；若采纳再进策略 bundle |
| `config/system.yaml` → `data.derive.liquidations: true` | `backfill_archive.py` 明确“liquidations 不回填”；所有数据根 `liquidations` 为空，v2 `available=false` | 改为 `false` + 注释“历史不可回填；需 estimator/前向采集”，或真正实现采集；不要留 `true` |
| `config/strategies/vp_range/config.yaml` → `require_rejection`（及 `edge_zone_atr` 附近逻辑） | feature `last` 只有 `close/open_time/volume`，没有 `open/high/low`；`bar_open=bar_close=bar_low=bar_high=price` → `require_rejection` 恒真、touch 退化为 close 比较；vp_range 几乎不交易（已审计） | 先修 feature `last` OHLC 或删除/禁用该策略；在修复前该配置项行为上无价值 |
| `config/strategies/vp_trend/config.yaml` → `target_source` | config 写 `micro`，代码默认 `macro`（config 生效，但默认值不一致） | 默认与 config 对齐；或把默认放 config 一处 |
| `config/system.yaml` 注释 | 写 `strategies/<name>/{config,schema,symbols}.yaml`，实际是 `config.yaml` + `schema.yaml` + `symbols/<SYMBOL>.yaml`（且 `symbols` 与执行层 `config/symbols/` 同名易混） | 修正注释 + 重命名（见 §3） |
| `config/timeframes/*_v2/` | 研究期 clone（15m_1h_v2 / 1h_4h_v2）；`read.mode: llm` 但还没跑 read；数据根是复制 raw（无 manifest） | 明确为 research profile；验证后要么替换 legacy 要么删 clone；用 manifest/profile 工具补 v2 根 |
| `read.prompt` per-profile | 代码支持（`profile.prompt_path`），当前 4 个 profile 都没设；默认 `config/prompts/market_read.md` | 保留为“profile 专属 read prompt”入口（不是死配置），v2/LLM 阶段可使用 |
| `strategies/<name>/symbols/<SYM>.yaml` | 代码/测试/进化都支持，但仓库当前没有实际文件 | 不是死功能；缺真实用例；重命名 `overrides/` 并补文档/示例 |
| `config/exit_policy_schema.yaml` `partial_tp` | 未列入 schema（设计如此：v1 不参与网格/提议） | 保持文档说明即可，不算 dead |
| `config/visual.yaml` / `system.yaml`（llm.advice、network、derive、long_short_ratio_period）/ `config/execution.yaml` | grep 均有消费者；visual 键在 `chart.py`/`chart_generator.py` 均被读取 | 无需清理；`visual.liquidation_heatmap.*` 在 liquidations 为空时无实际效果，属数据缺口非配置死项 |

## 2. Prompt 应该怎么放？（回答“是否全部平铺 config / 策略 prompt 放策略下”）

**不建议把 `config/prompts/` 全部平铺到 `config/` 根**：prompt 是“合同/版本资产”，不是普通 YAML 标量；平铺会让根目录更乱、也丢失“全局 vs 策略/实验”的归属语义。建议按**归属**放：

```
config/
  system.yaml / execution.yaml / visual.yaml / exit_policy_schema.yaml
  prompts/                         # 只放系统级、策略无关的合同
    market_read.md                 # 全局 read（默认）
    evolution_advice.md            # 进化提议（系统级）
  timeframes/<id>/
    profile.yaml
    distill.yaml
    prompt.md                      # 可选：该 profile 的 read 覆盖（profile.read.prompt）
  strategies/<name>/
    config.yaml                    # 新增可选: prompt: prompt.md / kind: rule|classifier
    schema.yaml
    prompt.md                      # 策略专属 brief / classifier 合同（若有）
    overrides/<SYMBOL>.yaml        # per-symbol 策略覆盖（原 symbols/ 改名）
  symbols/<SYMBOL>.yaml            # 执行/exit 默认（不是 prompt）
labs/prompts/                      # 实验 prompt（ classifier_master、strategy_master、brief_sniper 等）
```

原则：
- **谁被配置，prompt 跟谁走**：全局 read → `config/prompts/`；策略思路/分类器合同 → `config/strategies/<name>/prompt.md`；profile 特定 read → `config/timeframes/<id>/prompt.md`；实验 → `labs/`。
- **strategy 自包含**：一个策略 = `config.yaml + schema.yaml + prompt.md + overrides/`；`config.yaml` 声明 `prompt: prompt.md`（可选）与 `kind`；不靠隐式全局 prompt。
- **per-symbol prompt 默认不做 free-text**：symbol 只做参数/exit/策略覆盖；若确需差异，用 `prompt_variant: base|aggressive|...` 选**预注册**变体，并进 strategy hash/key；禁止 `config/symbols/<SYM>/prompt.md` 自由文本（会让 key/成本/审计爆炸）。
- **prompt 版本化**：prompt 文本进 `strategy_hash`（策略 prompt）或 read key（read prompt，已有）；改 prompt = 新版本/新 key；strategy prompt 与 `enabled`/`allowed_macro` 一样**不参与自动进化**（或仅预注册变体选择）。
- 当前实验 prompt 的归属：
  - `classifier_master.md` + `classifier_brief_sniper.md` → `labs/prompts/` 或未来 `config/strategies/<name>/prompt.md`（若做 classifier 策略）；
  - `strategy_master.md`（框架合同，可升为系统 prompt）+ `strategy_vp_structure.md` → 对应策略目录；
  - 不建议保留在全局 `config/prompts/`。

## 3. 命名 / 路径：要不要全局改？

**不建议做一次全局大改**（路径进 profile hash/read key/测试/文档；无收益的 churn）。只做**消除歧义、低成本**的纠正：

1. **`config/strategies/<name>/symbols/` → `config/strategies/<name>/overrides/`**：当前仓库没有任何实际 override 文件 → 现在改成本最低；同步改 `base.py`、`symbol_strategy_patch.py`、`patch.py`、`evolution.py`、tests、注释/文档（`config/symbols/` 继续表示执行/exit 的 per-symbol 配置）。这样两个 `symbols` 不再混淆。
2. **`profile.strategy_overrides` → `strategy_defaults`（或 `profile_strategy_defaults`）**：现在名字叫 override，但它优先级**高于 symbol override**（`load_strategy_config`: global ⊕ symbol ⊕ profile；profile 最后），会让进化写出的 symbol override 被 profile 静默盖掉。建议：语义改为 profile 默认值，优先级 **global < profile defaults < symbol overrides**（最具体赢），并改 `base.load_strategy_config`/`strategy_hash`/测试；或禁止同 key 同时出现在 profile 与 symbol override。
3. **修正 `config/system.yaml` 注释目录树**（`{config,schema,symbols}.yaml` → `{config.yaml,schema.yaml,prompt.md,overrides/<SYM>.yaml}`），避免误导。
4. 可选（不强制）：`config/symbols/` → `config/instruments/`；`exit_policy_schema.yaml` → `config/schemas/exit_policy.yaml`；收益有限，等下一次大重构再做，并加兼容读取。
5. 命名规则：**配置名 = 消费者/归属 + 角色**；避免同一个词（symbols）表示两个层；schema 统一后缀 `*_schema.yaml` 或集中 `config/schemas/`；路径保持相对 `config/` 并集中常量（目前 prompt/strategy/exit schema 路径分散在 read/evolution/base/keys/profile 多处，建议一个 `src/pipeline/config_paths.py`）。

## 4. 四大 topic 架构是否优雅？

### 4.1 全局 Timeframe Profile 切换：**方向正确，8/10，需补 3 点**
- 优雅处：profile 显式 bundle（profile.yaml + distill.yaml + 可选 prompt）；时长→bar 数；key_era（legacy 保旧键 / profile 新键）；manifest 绑 scheme_hash；strategy_overrides；`profile list/show/validate/use/init` CLI；warmup 由指标推导；换周期数据根隔离。比 main 的硬编码 1h/15m 好得多。
- 需修：
  1. **profile vs symbol 优先级**（见 §3.2）——目前是隐藏坑；进化 symbol patch 可能被 profile 覆盖。
  2. **`_v2` 是研究 clone，不是长期架构**：v2 通过新 profile 名并存；验证后应升级/替换/删除；避免 `_v3` 无限增殖。同时 v2 shadow root 缺 manifest（只复制 raw），要使用 audit/eval/live 前需 `profile`/manifest 建好。
  3. **read mode 是 profile 级**：策略若含 LLM classifier（strategy-specific prompt），需要 strategy-level `kind`/prompt/read 语义；否则 LLM 策略无法与 rule 策略在同一 profile 共存。建议 strategy 声明 `kind: rule|classifier`，classifier 自带 prompt、不依赖全局 read（或 read 可被 strategy 覆盖）；read key/decision key 纳入 strategy prompt hash。
- 不建议加 per-symbol timeframe（会让 key/manifest/审计组合爆炸）；需要不同周期就换 profile + 独立数据根。

### 4.2 策略灵活带入系统：**7/10，方向对，缺“策略 bundle/声明”**
- 优雅处：策略 = `src/strategies/<name>/strategy.py` + `config/strategies/<name>/{config,schema}.yaml`；`enabled` 发现；per-symbol override；`profile.strategy_overrides`；decision 用 `strategy_versions` 进 key；arbitrate 简单（HOLD 过滤，RR 最大）；新策略只需加目录+配置。
- 问题：
  - 无显式 registry/manifest：靠目录扫描；`default_strategies` 空仓库 fallback 硬编码 `["vp_trend","vp_range"]`（删/改名策略会静默坏）；建议 `system.yaml`/`profile` 显式 `strategies: [..]` 或删除 fallback + 启动报错。
  - 策略 prompt/kind 不在 bundle；strategy_hash 只 hash 代码+config（不含 prompt）；LLM 策略无法声明自己的 prompt/read 需求。
  - 仲裁仅 RR 最大；多策略语义不同（趋势/均值回归/classifier）时没有显式 priority/权重；可加可选 `priority`（config，不进进化或进 schema）或明确“同 ts 只允许一个策略出单/优先策略”规则。
  - `enabled`/`allowed_macro` 不进 schema 是正确的（不可自动进化）；但文档要写清。

### 4.3 Symbol customize 配置/prompt：**7/10，配置层清晰，prompt 层缺失（多数是合理缺失）**
- 现有：执行/exit → `config/symbols/<SYM>.yaml`（precision/qty/buffer/exit_policy）；策略参数 → `config/strategies/<name>/overrides/<SYM>.yaml`（原 symbols）；策略 enable/disable 可按 symbol；profile 层参数；evolution 只写 symbol override。
- Prompt/model 目前是全局（或 profile read prompt），**没有 per-symbol prompt/model**：建议保持；如需 symbol 差异，用**预注册 prompt variant 选择**（`prompt_variant` in strategy override），而不是 symbol 自由文本 prompt；model/temperature 全局（否则 key/成本/审计爆炸）。
- 命名冲突（两个 symbols）必须解决（§3.1）；`config/symbols/` 仍是执行/exit 的合理归属。
- 缺真实 per-symbol override 用例（代码/测试有，仓库文件无）；补示例/文档即可。

### 4.4 进化 patch 的 symbol overrides：**8/10，做得好，需修优先级与 prompt 边界**
- 好：symbol-scoped（不改 global）；schema 白名单/域校验；行级 patch 保注释；写前/写后二次校验；strategy_hash / exit_policy_hash 更新并进报告；apply 需报告 accepted+未 applied+版本匹配；`enabled`/`allowed_macro`/`partial_tp` 不可动；有测试覆盖。
- 问题：
  1. **优先级坑**：profile override 目前压过 symbol override → 若 profile 里出现同 key，进化写入的 symbol override 不生效；修 §3.2。
  2. **prompt 进化**：当前 branch 只有 advice prompt（不写 prompt）；设计稿主张 prompt 冻结 + 结构化旋钮/预注册变体。若未来允许 prompt 变化，必须是**预注册变体选择**、进 strategy/decision key、不可 free-text append；不要恢复 main 式的 prompt anchor 自由替换（会重演 prompt 膨胀）。
  3. schema 位置（`config/exit_policy_schema.yaml` vs `strategies/*/schema.yaml`）可统一到 `config/schemas/`；路径常量分散，建议 `config_paths.py`。
  4. 建议加 `.bak`/原子写（当前行级 patch 可接受，但配置是核心资产）；补“profile 与 symbol 同 key”冲突测试。

## 5. 建议实施顺序（最小风险）

- **P0（小改、无 key 变化；建议马上做）**：
  1. 实验 prompt 移出 `config/prompts/` → `labs/prompts/`（或对应策略目录）；
  2. `strategies/<name>/symbols/` → `overrides/`（无现存文件，改代码/测试/文档）；
  3. 修 `system.yaml` 注释、`liquidations: true` 误导、`target_source` 默认、删除硬编码 fallback；
  4. 写 `docs/notes/config-map.md`（当前无 config map；main 有），把 4+1 个配置域、优先级、key 影响写清。
- **P1（语义修正 + 测试；在 LLM/order 重构前做）**：
  1. profile vs symbol 优先级：global < profile defaults < symbol overrides；`strategy_overrides` 改名；更新 hash/tests；
  2. 策略 bundle 声明：`kind` + `prompt:`（可选）+ prompt hash 进 `strategy_hash`（与 `enabled`/schema 关系）；per-profile prompt 保留；
  3. classifier/LLM 策略的 read 语义（strategy 自带 prompt；不依赖全局 read 或可覆盖）；
  4. 补 symbol override / prompt version 测试与示例。
- **P2（LLM raw + order 阶段）**：raw 可观测性修复；strategy prompt variant/结构化旋钮；进化含 prompt variant hash；不要 free-text prompt 进化。
- **P3（清理）**：v2 验证后升级/删除 clone；建 v2 manifest；修复或退役 vp_range/vp_trend；统一 schema 路径。

## 6. 一句话回答

- Config 里确实有几样**没价值/误导**：实验 prompts（应移出）、`liquidations: true`（实际没数据）、vp_range 的 `require_rejection`（OHLC bug 导致无行为价值）、system.yaml 注释/两个 symbols 命名；
- **不要平铺 prompts、不要全局重命名**；按归属放：全局 `config/prompts/`、策略 `config/strategies/<name>/prompt.md`、profile 可选 `timeframes/<id>/prompt.md`、实验 `labs/prompts/`；仅做 `symbols→overrides`、优先级/命名小修；
- 四大架构：**TF profile 最成熟（修优先级/v2 生命周期/read mode）；策略插件不错但缺 bundle 声明/prompt/仲裁策略；symbol 配置清晰但 prompt 缺失（应保持预注册变体）；进化 symbol overrides 做得好，但 profile 优先级坑与 prompt 边界要定死**。

## 7. 执行状态（2026-12-18 更新）

- **已执行（P0 prompt 归位）**：实验 prompts `classifier_master.md`、`classifier_brief_sniper.md`、`strategy_master.md`、`strategy_vp_structure.md` 已从 `config/prompts/` 移到 `labs/prompts/`；`config/prompts/` 只保留生产全局合同 `market_read.md`、`evolution_advice.md`；lab 脚本与报告路径已同步；`labs/prompts/README.md` 说明规则。**策略相关 prompt 的最终归属：`config/strategies/<name>/prompt.md`**（策略 bundle；`strategy_hash` 已包含存在的 `prompt.md`；若未来策略自带 LLM/classifier，将 prompt 放这里，不再回全局 `config/prompts/`）；profile 专属 read 可放 `config/timeframes/<id>/prompt.md`（`read.prompt`）；per-symbol 仅预注册 `prompt_variant`，不做 free-text。
- **已执行**：A′ overrides P0–P1c + P2a–P2c（instruments 注册表、strategies/<name>/overrides/<SYM>.yaml、apply/evolution 新 layout、单策略入口/API/后端单策略）。**待做**：P2d 前端单选/移除 legacy 活跃路径；`--strategies` 兼容清理；`config/symbols` 旧读取 fallback 保留；config-map 文档可补。

### 补：四个实验 prompt 的层级归属（2026-12-18）
- **系统/框架级（若采纳）**：`strategy_master.md`（LLM-as-strategy 共享 master 合同）、`classifier_master.md`（classifier 共享合同）→ 采纳后放 `config/prompts/`（或共享 master 目录）；它们与具体策略无关。
- **策略级（若采纳）**：`strategy_vp_structure.md`（VP Structure 策略 brief）→ `config/strategies/vp_structure/prompt.md`；`classifier_brief_sniper.md` → `config/strategies/<name>/prompt.md`。
- 当前四者都在 `labs/prompts/`，因为对应方案尚未被采纳/未接线；`strategy_vp_structure.md` **不是**系统级 prompt。
