# 单策略 Run + Strategy Overrides 全局影响分析与布局设计（2026-12-18）

> 背景：用户提议 ① 每个 run 只能选 **一个策略**；② 把根目录 `config/symbols/<SYM>.yaml` 合并进 `config/strategies/<name>/overrides/<SYM>.yaml`；③ override 文件既含“全局/外部 overrides”又含“策略专属 overrides”，布局要能支持任意外部 overrides；④ 此改动 impact 大，要求全局过一遍。
> 本文是设计 + 全量影响清单，**未改代码/配置**。

## 0. 结论（先看）

> **2026-12-18 复审更新**：初版推荐 per-symbol `config/instruments/<SYM>.yaml`；用户指出“加/删 symbol 要加多个 YAML”。复审后改为 **A′：单一 `config/instruments.yaml` 注册表（symbol 列表 + 品种基线）**，不再按 symbol 拆文件；strategy override 仅在有差异时存在。详见 §2b；原 per-symbol A 降为不推荐，B/C 作为取舍备选。

1. **单策略 Run 是对的**：与 strategy-specific prompt/read、strategy 级 exit/execution、进化 patch 都更一致；移除同一 ts 的多策略 arbitration，key/artifact/审计归属清晰。建议：**run identity = (profile, data_root, symbol, strategy, ts)**，`--strategy` 单选；删 `--strategies`/`arbitrate`/`others`；旧多策略 artifacts 只读保留。
2. **不让根目录 symbol 配置完全消失，但也不再按 symbol 拆文件**：`precision_qty/precision_price/min_order_qty/sl_slippage_buffer/net_qty_tolerance` 是**品种/交易所事实**，不是策略选择；删掉会导致每个策略 override 复制品种参数、跨策略漂移、data 采集/dashboard/healthcheck 等非策略命令没有解析入口。**推荐 A′：一个共享 `config/instruments.yaml`（symbol 注册表 + 品种基线；加 symbol = 改 1 个 YAML 的一条；删 = 删一条 + 校验 orphan override）；`config/strategies/<name>/overrides/<SYM>.yaml` 只在需要差异时存在，可覆盖任意 domain（strategy/execution/exit_policy/read/外部）；缺省继承 instruments/全局。** 这样既保留品种事实单一来源/符号清单，也满足“一个 run 一个策略、override 文件包含全局+策略+外部 overrides”。若你更重视“每个 (策略,symbol) 文件完全自包含、支持与否由文件存在声明”，可接受 B（每策略 override 自带全部字段，N 文件 + lint 防漂移）。
3. **Override layout 建议**：领域命名空间 + 显式 `overrides:` 容器（不是平铺顶层 key），保留 `schema`/`symbol`/`meta`；`overrides.<domain>` 任意外部 domain 可扩展；已知 domain 由各自 schema 校验；未知 domain 保留并原样传给 resolver/外部消费者；整份 override 进 hash。
4. **最大 impact 不是配置文件本身，而是 4 个身份/优先级链**：
   - `resolve(symbol, strategy, domain)`：品种基线 ⊕ profile defaults ⊕ strategy 默认 ⊕ strategy overrides(default ⊕ symbol)；
   - **exit/execution 从 symbol 级变为 strategy-aware** → `load_exit_policy/audit_cost_params/exit_policy_hash/audit_params_hash` 都要带 `strategy`；audit key/报告/进化/评估全变；
   - **decision key** 从 `strategy_versions`（dict）变为单策略 `(name, version)`；audit/patch/evolve/dashboard 读旧格式需要兼容或迁移；
   - **evolution/patch 写回**：exit 从 `config/symbols/<SYM>.yaml` 写进 strategy override 的 `exit_policy` domain；strategy 写进 `strategy` domain；统一写盘/备份/校验；profile override 优先级坑必须一起修。
5. **实施必须分阶段**（先兼容 resolver + 新 layout，再切单策略 workflow，再迁 key/旧 artifacts，最后删旧路径），不要一次性全局替换；先写 `config-map`/契约；每阶段有测试。

## 1. Override 文件布局（推荐）

```yaml
# config/strategies/<name>/overrides/BTCUSDT.yaml
schema: 1
symbol: BTCUSDT                # 自检用；与文件名不一致 → 报错
# 可选：meta 不进生效配置（但可进文件 hash/审计记录）
meta:
  note: "2026-12-18 手动调整"
# 所有 override 都放 namespaces 下（支持任意外部 domain）
overrides:
  strategy:                    # 策略参数；schema = config/strategies/<name>/schema.yaml
    min_rr: 1.2
    target_source: macro
  execution:                   # 执行/品种参数（原 config/symbols/<SYM>.yaml 的 execution 部分）
    precision_qty: 4
    precision_price: 1
    min_order_qty: 0.001
    sl_slippage_buffer: 10.0
    net_qty_tolerance: 0.0001
  exit_policy:                 # exit 覆盖；schema = config/exit_policy_schema.yaml（deep merge；trail 逐键）
    breakeven_r: 1.5
    trail: {start_r: 0.5, distance_r: 1.5}
  # 以下是“外部任意 overrides”示例（按消费者注册/读取；未知 domain 保留）
  read:                        # 未来 LLM/classifier 策略：只允许预注册 prompt_variant，禁止 free-text
    prompt_variant: base
  # risk: { ... }              # 目前无仓位/风险 domain；以后可加
```

可选：`config/strategies/<name>/overrides/default.yaml`（同 layout，所有 symbol 共享；先于 `<SYM>.yaml` 应用），避免多 symbol 重复；不需要就不建。

**保留 key**：`schema`、`symbol`、`meta`、`overrides`。**domain 命名**：`^[a-z][a-z0-9_]*$`；已知 domain：`strategy`/`execution`/`exit_policy`/`read`；未知 domain 允许（resolver 原样返回，外部模块自取/自校验）；**禁止**在 `overrides` 里放与保留 key 同名项。
**合并语义**：映射 deep merge；标量/列表 replace；`null` = 清除该 override（回退下层）；未知 domain 不合并（整块 replace/透传）。**校验**：加载时对各 known domain 校验（类型/范围/schema）；未知 domain 只做结构检查；patch 写回前二次校验；schema 升级用 `schema` 版本迁移。
**外部 overrides API**（建议新模块 `src/pipeline/overrides.py`）：
```python
load_override(strategy, symbol) -> {"schema", "symbol", "overrides", "meta", "hash"}
resolve_domain(strategy, symbol, domain) -> merged value   # 已知/未知 domain 通用
resolve_execution(strategy, symbol) / resolve_exit(strategy, symbol)
resolve_override_layers(strategy, symbol) -> {layer: {...}} # 调试/UI/进化展示
```
**resolver 层顺序（建议）**：
```
builtin defaults
  ⊕ config/execution.yaml (exit_policy 基线与 fee)
  ⊕ config/instruments/<SYM>.yaml (品种/执行基线)
  ⊕ profile defaults（仅 timeframe-coupled：如 vp_range.quality_lookback_bars；profile.strategy_defaults）
  ⊕ config/strategies/<name>/config.yaml (策略全局默认；enabled/allowed_macro 等非 schema 项)
  ⊕ config/strategies/<name>/overrides/default.yaml (可选，strategy-wide)
  ⊕ config/strategies/<name>/overrides/<SYMBOL>.yaml (symbol override)
```
即 **最具体赢**：`global < profile defaults < strategy config < strategy default override < symbol override`；profile 不再压过 symbol（修当前 `profile.strategy_overrides` 的坑）。

## 2. 根目录 `config/symbols/` 的取舍

| 方案 | 内容 | 优点 | 缺点 |
|---|---|---|---|
| A 推荐 | `config/symbols/` → `config/instruments/<SYM>.yaml`（只品种/执行基线：precision、min_qty、sl_slippage_buffer、net_qty_tolerance；exit policy 全局默认在 execution.yaml，可按需放品种默认）；全部 per-run override（策略/exit/execution/read）在 strategy override | 单一事实源；非策略命令（采集/仪表盘/健康检查/执行器）可直接解析；strategy override 可覆盖一切；不复制 | 多一层 instruments 概念；strategy override 非“完整文件”，需理解继承 |
| B 完全合并 | 删 `config/symbols`；每个 strategy 的 `overrides/<SYM>.yaml` 必须含 execution/exit 全部字段 | run 只需读一个文件 | 每个策略复制品种参数（BTC precision 改动要改 N 个策略）；非策略命令/跨策略一致性风险；新 symbol/新策略易漏；不推荐 |
| C 折中 | 保留 `config/symbols/<SYM>.yaml` 名字作为品种基线；strategy override 覆盖任意 domain | 改动小 | 与 `overrides/<SYM>` 两个 symbol 文件仍易混；用户希望合并 |

**建议 A′（复审后）**：**单一 `config/instruments.yaml`** 注册表（不是每 symbol 一个文件）：
```yaml
# config/instruments.yaml
schema: 1
symbols:
  BTCUSDT: {precision_qty: 4, precision_price: 1, min_order_qty: 0.001, sl_slippage_buffer: 10.0, net_qty_tolerance: 0.0001}
  XAUTUSDT: {precision_qty: 3, precision_price: 1, min_order_qty: 0.01, sl_slippage_buffer: 1.0, net_qty_tolerance: 0.0001}
```
- **加 symbol** = 在 `instruments.yaml` 加 1 条；**删 symbol** = 删 1 条（`config validate` 报 orphan override / 未知 symbol 引用，提示清理）。
- 只有需要该策略差异的 symbol 才建 `config/strategies/<name>/overrides/<SYM>.yaml`（strategy/execution/exit_policy/read/外部 domain 都可放）；无 override 时策略用全局/默认。
- 非策略命令（data 采集、dashboard 符号列表、healthcheck、executor cfg 缺省）从 instruments.yaml 得到 symbol universe + 品种基线；策略/exit 解析按 strategy 叠加 override。
- 若你更看重“**每个 (策略,symbol) 完全自包含**、支持/不支持由 override 文件存在声明”，则选 **B**（N 文件，每份含 execution/exit/strategy；用 lint/validate 保证同 symbol 的 precision/min_qty/slippage 一致；非策略命令用 union 或额外 symbol list）；代价是 N 文件与复制/漂移。
- **C（备选）**：`config/symbols/<SYM>.yaml` 单文件含 `instruments:` + `strategies.<name>.overrides:`，加/删 symbol=1 文件、不复制；但策略 override 分散到 symbol 目录，strategy bundle 不自包含，进化写 symbol 文件；若你优先“1 symbol 1 文件”可选。
- **不推荐**：per-symbol `config/instruments/<SYM>.yaml`（A 原形：加 symbol 多一个文件）；完全无共享基线且无 symbol 清单的 B 变体。
- 兼容期：resolver 同时读旧 `config/symbols/<SYM>.yaml`（作为品种基线）+ 旧 `strategies/<name>/symbols/<SYM>.yaml`；迁移完成后删除旧路径。
- exit policy：全局 `execution.yaml` 默认；per-symbol 默认可留在 instruments（或 execution.yaml）；strategy override 的 `exit_policy` 最终生效；`load_exit_policy(symbol, strategy)` 新签名（strategy 可空 → 兼容旧）。
- 非策略命令：`all_symbols()` 读 `config/instruments/`（若目录不存在回退旧 symbols）；dashboard/healthcheck/executor cfg 不传 strategy 时用基线；传 strategy 时叠加 override。

## 3. 单策略 Run：设计与影响

### 3.1 新 run 语义
- `run_one(symbol, ts, strategy: str, ...)`；`run_many(...)` 同；CLI `--strategy NAME`（必填或由 profile/system `default_strategy`/`enabled` 解析）；移除 `--strategies` 列表 & `arbitrate`（旧 artifact 保留只读）。
- `default_strategy(symbol)`: 显式 `default_strategy`（system/profile）优先；否则若 enabled 恰好 1 个就用它；若多个 enabled 且未指定 → **报错要求显式选择**（禁止静默 RR-max/多选）；`enabled: false` 仍表示该 symbol 上不可用。
- `decision` schema v2：`strategy: {name, version, config_hash}`, `action`, `chosen`；不再有 `strategies: {..}`/`actions: [...]`/`chosen` 多策略竞争；`decision_key = H("decision", read_key, strategy.name, strategy.version, DECISION_VERSION)`。
- `audit`：由 decision 得到 `strategy`；`audit_key = H("audit", decision_key, exit_policy_hash(strategy,symbol), audit_params_hash(strategy,symbol), AUDIT_VERSION)`；`audit_params_hash` 包含 `sl_slippage_buffer`（来自 execution baseline+strategy override）与 fee/profile/fill_window；**exit/execution 的 strategy override 必须进 audit/decision 相关 hash**，否则同 symbol 不同策略同 key。
- `patch/evolve`：不再需要 `others`/`arbitrate`；只评估当前策略；`make_strategy(name, overrides, symbol)`；报告含 `strategy`、`overrides_hash`、`execution/exit` 哈希、`profile_hash`；apply 写 strategy override 域（`strategy`/`exit_policy`，必要时 execution）；旧 multi-strategy 报告不适用（版本/结构拒绝）。
- read：规则策略共用全局 read（保持成本）；strategy 若自带 prompt/classifier（`kind: classifier` 或 `prompt:`/`read:` domain），read 变为 strategy-aware（read key 含 strategy prompt hash；rule read 不变）；全局 `market_read.md` 仍是默认；详细方案在 LLM/order 阶段定。
- live/执行：**一个 live run = 一个 strategy（× 其 symbols）**；不同策略同时跑同一 symbol/账户会争抢仓位/OCO，必须明确隔离（不同账户/子账户，或仅允许一个 run，或以后做 allocator）——单策略 run 不自动解决跨 run 冲突，需写入操作约束/锁。

### 3.2 全局影响清单（“全局过一遍”）

| 层 | 文件/模块 | 受影响点 |
|---|---|---|
| Config/解析 | `src/pipeline/symbol_config.py`、`src/execution/exit_policy.py`、`src/strategies/base.py`、`src/pipeline/profile.py`、新 `overrides.py`/`config_paths.py` | 加载基线→instruments；`load_exit_policy/audit_cost_params/exit_policy_hash` 增 `strategy`；strategy override 解析/合并/precedence；profile `strategy_defaults`；路径集中化 |
| Keys/身份 | `src/store/keys.py` | `strategy_versions`→单 `strategy_version`；`decision_key`/`audit_key`/`exit_policy_hash`/`audit_params_hash` 签名；`DECISION_VERSION`/`AUDIT_VERSION`/`EVOLVE_VERSION` bump；旧 key 兼容 |
| Workflow stages | `stages/decision.py`、`run.py`、`audit.py`、`patch.py`、`simulate.py`、`common.py`、`pipeline/arbitrate.py` | 单策略参数/默认选择；去 `--strategies`/actions/arbitrate/others；audit/exit 解析带 strategy；event log/run summary |
| 策略/进化 | `strategies/base.py`、`symbol_strategy_patch.py`、`symbol_exit_patch.py`、`pipeline/evolution.py`、`stages/patch.py` | override 新 layout/统一 patcher；进化目标/展示/校验/apply；strategy hash 含 prompt/override；旧路径兼容 |
| 执行/实盘 | `execution/exit_policy.py`、`guardian_adapter.py`/executor、live loop/server（`dashboard/api/loop_control.py`、run loop） | executor_cfg/exit policy 需 strategy；单策略进程模型；跨 run/账户冲突约束 |
| Dashboard/UI | `dashboard/api/pipeline_api.py`、`tools.py`、`core.py`、`audits.py`、`loop_control.py`、`static/{run,decision,decisions,live,performance,logs}.js`、`templates/run.html` | `_symbol_config`/config 端点返回 instruments+strategy overrides；策略多选→单选/必选；默认策略；旧 decision schema 兼容；显示 override 层；run 页/loop 控制 |
| 数据/产物兼容 | `backtest/` legacy artifacts、`/tmp` shadows、decision/audit/patch JSON | 旧多策略 decision/audit 不可用新 key 复算；旧 artifacts 只读保留；新 run 用新 schema/root；评估/查询要识别旧/新格式；报告引用 |
| 测试 | `test_symbol_config.py`、`test_patch_evolution.py`、`test_timeframe_profile.py`、`test_store_stages.py`、`test_pipeline_data.py`、`test_dashboard_*`、JS runtime 测试、系统测试 | 路径/优先级/签名/单策略/新 layout/迁移/旧 artifact 读取；新增 resolver/override/patch/precedence 测试 |
| 脚本/工具 | `scripts/*`（backtest/evolve/eval/healthcheck/validate/stage/LLM pilots 等） | 多策略 CLI→单策略；`load_symbol_config`/`load_exit_policy`/`audit_cost_params` 调用改；报告/路径 |
| 文档 | `docs/architecture.md`、`evolution-system.md`、`long-term-memory.md`、`design-distill-v2.md`、`config-architecture-review.md`、本文件、README、config-map | 新配置树、优先级、workflow、迁移说明 |

### 3.3 风险与迁移策略
- **兼容优先**：新增 resolver（读旧 symbols + 新 overrides；旧 `strategies/<name>/symbols/` 作为 legacy 层）与 strategy-aware 新签名（strategy 参数可空，空=基线，兼容旧调用）；先让旧路径/旧测试全绿，再切单策略；新 decision/audit key 版本 bump，旧 artifacts 只读；先 shadows/新根验证，不覆盖 legacy root。
- **不一次性删根 symbol**：先建 `instruments/` + resolver；所有调用点改完、测试/报告确认后，再移除 `config/symbols`；策略 override 写回统一到新 layout（旧 `symbols/` 文件迁移或拒绝新写）。
- **优先级坑先修**：profile defaults 不再压过 symbol override；否则进化 symbol patch 失效。
- **单策略 behavior 变化**：同一 ts 不再有跨策略 RR 竞争 → 交易/审计结果与旧 multi-strategy 不可直接对比；需新 baseline；旧审计保留；不能用旧 multi-strategy 报告 apply。
- **跨 run 实盘冲突**：写清“一 run 一策略”；同一账户多 run 需互斥（锁/账户隔离）；否则同时下单/Guardian 冲突。
- **不要做**：不要为了“一个文件”把品种参数复制到每个策略；不要 free-text prompt/任意 overrides 直接进 key 而不 hash；不要不改 key 版本直接切（旧 artifacts 混淆）；不要同时删旧路径与新 key 兼容层。

## 4. 建议实施顺序（P0–P3）

- **P0 契约与兼容层（不改 workflow）**：写 `config-map.md`；新 `overrides.py`/`config_paths.py`；新 layout `strategies/<name>/overrides/<SYM>.yaml`（`overrides:` 域）+ `config/instruments/<SYM>.yaml`；resolver 同时兼容旧 `config/symbols` 与旧 `strategies/<name>/symbols`；`load_exit_policy/audit_cost_params/exit_policy_hash/audit_params_hash` 加可选 `strategy`；**不改变现有 key/行为**；tests。
- **P1 优先级/写回/进化**：修 profile defaults < symbol override；统一 override patcher（strategy/exit/execution domain）；evolution 展示/校验/apply 新 layout；旧 symbol patcher 迁移/委托；补测试。
- **P2 单策略 workflow**：decision/audit/run/CLI/dashboard/live 切单策略；新 decision schema/version/key；移除 arbitrate/others/--strategies；旧 artifacts 只读兼容；更新脚本/测试/文档；新 shadow baseline。
- **P3 清理**：迁移/移除 `config/symbols` 旧文件与旧 strategy symbols 路径；v2 profiles/旧策略清理；实盘跨 run 约束；全量回归。
- **LLM/order 重构**（独立线）：raw 可观测性修复、strategy prompt/kind、distill v2 observation/read A/B、候选选择实验——需 P2 的单策略身份（strategy + prompt hash + overrides hash）作为基础。

## 5. 需要你拍板的点

1. **品种基线/符号管理**：选 **A′ 单一 `config/instruments.yaml` + 仅差异 override**（复审推荐），还是 **B 完全自包含 override（N 文件，无共享基线）**，或 **C symbol 单文件含 strategies 映射**？
2. **override 的“全局/外部”语义**：`overrides.<domain>` 任意 domain（推荐，含 `default.yaml` 可选）是否满足你的“外部任何 overrides”？还是你希望 top-level 直接 domain keys（更平铺但易与元数据冲突）？

## 6. 实施进度（2026-12-18）

### P0 已落地（兼容层；旧 key/行为不变）
- **instruments 注册表**：`config/instruments.yaml`（BTCUSDT/XAUTUSDT 的 precision/min_qty/sl_slippage_buffer/net_qty_tolerance）；`symbol_config.py` 新增 `load_instruments/instrument_base`，`load_symbol_config(symbol, strategy=None)` 读取 `instruments ⊕ legacy config/symbols ⊕ strategy override.execution`；`all_symbols()` = instruments ∪ legacy symbols。
- **override resolver**：`src/pipeline/overrides.py`（`load_override_doc/resolve_override/override_layers/effective_override_hash/known_override_symbols`）；layout `{schema, symbol, meta, overrides:{strategy, execution, exit_policy, read, <任意外部 domain>}}`；保留 key/域名校验/未知域透传；可选 `overrides/default.yaml` 先于 symbol 应用。
- **策略解析/优先级**：`strategies/base.py` 现在顺序 **global config < profile defaults（strategy_defaults/strategy_overrides）< legacy symbols/<SYM>.yaml < 新 override.strategy**（修 profile 压过 symbol 的坑）；`strategy_hash` 纳入生效 config + 可选 `prompt.md` + 新 override 文件 hash（无 prompt/override 时旧 hash 不变）；`load_strategy_config` 支持 profile 的 `strategy_defaults` 别名。
- **exit/execution strategy-aware**：`load_exit_policy(symbol, strategy=None)`、`audit_cost_params(..., strategy=None)`、`audit_params(..., strategy=None)`；`keys.exit_policy_hash/audit_params_hash/audit_key/legacy_audit_key` 加可选 `strategy`；无 strategy 调用 = 旧行为（旧 hash/键不变，已验证 vp_trend `102f9534a178`、vp_range `89191ec3b014`）。
- **校验工具**：`scripts/config_validate.py`（override 文件校验 + orphan/未知 symbol 警告）；当前输出 0 errors/0 warnings。
- **测试**：`tests/unit/test_overrides.py`（instruments/legacy 兼容、域解析/未知域、优先级、default 层、exit/execution/keys、校验错误）；全量 **352 passed**。
- **未做（P1/P2）**：旧 `config/symbols` 尚未迁移/删除；`symbol_exit_patch`/`symbol_strategy_patch` 仍写旧路径；`decision` 仍多策略（`--strategies`/arbitrate）；dashboard/run/live 未切单策略；`config/symbols` 与 instruments 暂时并存（compat），P1 清理。

### P1a 已落地（2026-12-18；仍兼容旧文件，未切 dashboard/evolution）
- **exit 基线迁入 instruments.yaml**：BTC `trail.start_r=0.5`、XAUT `breakeven_r=1.5,tail.distance_r=1.5` 写入 `config/instruments.yaml`；`load_exit_policy` 叠加顺序为 `execution.yaml 默认 ⊕ instruments.exit_policy ⊕ legacy config/symbols 覆盖 ⊕ strategy override.exit_policy`；**旧 exit_policy_hash/audit_params_hash 完全不变**（BTC `c19b59950c1b`/`0c7a778b689f`，XAUT `4f4a79398e06`/`319e7e165eef`）。
- **统一 override patcher**：新 `src/pipeline/override_patch.py::patch_override(symbol, strategy, domains, root, backup, dry_run)`：单文件写 `config/strategies/<name>/overrides/<SYM>.yaml`，支持 `strategy/execution/exit_policy/read/任意外部 domain`；strategy 按 `schema.yaml` 校验、execution/exit 字段白名单；与现有 override deep merge；未变键 skipped、全部未变 ValueError；原子写 + 可选 `.bak`；返回 written/skipped/file/hash/backup。**尚未把 `stages/patch.apply_overrides`/evolution 切到它**（旧 `symbol_exit_patch`/`symbol_strategy_patch` 仍写 legacy `config/symbols` 与 `strategies/<name>/symbols/`；pytest 兼容通过）。
- **测试**：`tests/unit/test_override_patch.py`（单文件多域写回、二次合并/跳过/备份、schema/域/字段校验、未知外部域）；全量 **360 passed**。
- **P1b 待做**：`stages/patch.apply_overrides` / `evolution.py` 切换新 patcher（写 `overrides.strategy/exit_policy` 并更新报告/展示/冲突校验/受影响 symbol）；`symbol_exit_patch`/`symbol_strategy_patch` 改为委托/标记 legacy；dashboard static `run.js` 路径文案与 API `_symbol_config`/patches 展示切新 layout；删除/迁移 `config/symbols` 与 `strategies/*/symbols` 旧文件后跑全量回归（旧 key hash 应保持）。

### P1b 已落地（2026-12-18；后端切新 layout + 移除旧 config/symbols）
- **删除 legacy `config/symbols/*.yaml`**（BTC/XAUT）；品种基线/exit 基线已在 `config/instruments.yaml`；legacy 读取代码仍保留（若未来临时放回文件仍兼容）。
- **`stages/patch.apply_overrides` 切新 patcher**：strategy+exit 单文件写入 `config/strategies/<name>/overrides/<SYM>.yaml`；写前 schema 校验；与当前生效值相同的键先剔除（全同 → "无需写回"）；返回 `files` 为新文件路径、`backup`、新 `strategy_version`/`exit_policy_hash`（strategy-aware；exit-only 不改 strategy_hash）；`old` 为当前生效值。
- **exit hash/报告 strategy-aware**：`patch_selection`/`exit_policy_info`/`apply_patch_report`/patches endpoint 的 exit hash 用 `keys.exit_policy_hash(symbol, strategy=...)`；`effective_exit_values(root, symbol, strategy)` 支持 instruments+legacy+override；`exit_policy` 支持 flat `trail_start_r/trail_distance_r`（evolution schema 口径）与 nested `trail`。
- **`strategy_hash` 不再包含 exit/execution override hash**（保持 decision key 稳定：exit-only patch 不改策略版本；exit/execution 由 audit_params_hash/exit_policy_hash 捕获）；策略 override 仍在 merged config/prompt 中体现。
- **dashboard 后端**：`pipeline_api` patches `config_match` 用 strategy-aware exit hash；`tools` 的 `symbol_configured` 识别 instruments registry。
- **迁移**：仓库原有一个 tracked legacy `config/strategies/vp_trend/symbols/XAUTUSDT.yaml`（structural_buffer_atr=2.0, min_rr=1.3）→ 已迁到 `config/strategies/vp_trend/overrides/XAUTUSDT.yaml`（overrides.strategy），生效值与 strategy_hash 保持旧值（`6cdd8b47b746`）；删除旧 symbols 目录。
- **测试**：更新 `test_patch_evolution`/`test_overrides` 预期到新文件/新语义；全量 **360 passed**；真实 repo 清理测试产生的 stray override。
- **仍待 P1c/P2**：dashboard 前端 `run.js` 路径文案与 patches/run 展示还写旧路径/generic；`symbol_exit_patch`/`symbol_strategy_patch`/`effective_exit_values` 旧工具保留（供兼容/旧测试）；旧 patcher 不再被 apply 调用；单策略 workflow（P2）未开始。

### P1c 已落地（2026-12-18；dashboard 前端文案 + patcher 清理）
- `src/dashboard/static/run.js`：写回路径/确认文案/来源 tooltip 全部切到 `config/strategies/<name>/overrides/<SYM>.yaml`（strategy+exit 同文件）；exit 来源提示改为 instruments 基线或 strategy override；不再出现 `config/symbols/` 与 `.../symbols/`。
- `stages/patch.py` 移除对 legacy patcher 的 import（apply 只走 `override_patch`）；`symbol_exit_patch.py`/`symbol_strategy_patch.py` 标记 DEPRECATED，仅保留 legacy 兼容/旧测试工具（`effective_exit_values` 等）。
- `tests/unit/test_dashboard_js_runtime.py` harness 更新到新路径；全量 **360 passed**。
- **P2 待做**：单策略 workflow（decision/audit/run/CLI/dashboard/live、新 decision schema/key 版本、旧多策略 artifacts 只读、移除 `--strategies`/arbitrate/others）。v2 profiles 仍 research shadows（生产默认 legacy 15m_1h）。

### P2a 已落地（2026-12-18；单策略入口 + 兼容 shape）
- **决策/推荐**：
  1. 多策略 enabled 且未显式指定 → **报错要求 `--strategy`**（不静默多选/不 RR 仲裁）：避免误跑错策略/错 prompt/错 override；推荐。
  2. **决策 artifact 暂用兼容 shape**：`strategies` 仍为 `{name: version}`（单 entry）、`actions` 单元素、`chosen` 不变，额外加 `strategy`/`mode:"single"`；key 仍用 `decision_key(read_key, {name: version})`。分析：单策略 dict 与旧多策略 key 天然不同；audit/eval/dashboard 读取不破；避免一次大版本迁移；推荐。P2b 再决定是否 bump DECISION_VERSION/去多策略字段。
  3. CLI：`--strategy` 为 P2 单策略入口（省略时 `resolve_strategy`：恰好 1 个 enabled 才自动，多个必须显式）；`--strategies` 仅作为 legacy 兼容保留（dashboard/旧脚本），P2b 移除；推荐渐进切换。
  4. API：`build_decision(..., single=True)` / `run_one`/`run_many(..., single=True)` 可选；不加 `single` 时旧多策略路径不变（保护旧测试/旧脚本）。
- 实现：`common.resolve_strategy`；`decision.build_decision(single=True)`（要求恰好 1 个策略、payload 加 `strategy/mode`）；`run.run_one/run_many(single=True)`；`run.py` CLI 加 `--strategy`、默认按 resolve_strategy 单策略、保留 `--strategies` legacy；`tests/unit/test_single_strategy.py`。
- 验证：单策略 key 与旧多策略 key 不同、payload 兼容、`run_one(single=True)` 生效；全量 **362 passed**。
- **P2b 待做**：dashboard Run/Live/Decisions/Performance/Patches 切单选策略（不再发 `--strategies`）；audit/query/eval/patch 中依赖多策略（`others`/arbitrate/`actions`）的清理；是否 bump decision schema/key 版本；旧多策略 artifacts 只读兼容；scripts 更新；新 shadow baseline。

### P2b 已落地（2026-12-18；单策略端到端 + 兼容保留；dashboard/UI 单选留 P2c）
- **分析/推荐（本轮决策）**：
  1. **单策略链路先打通、旧多策略只读兼容**：验证了 single decision → audit；单策略 decision 的 `actions` 只有目标策略一个 → `patch_selection` 的 `others` 自动为空，不再有跨策略 `arbitrate` 干扰；旧多策略 decision（`strategies` 多 entry/`actions` 多元素）仍可被 `build_decision`（legacy 路径）/查询/旧报告读取。推荐继续保留兼容 shape，不立刻 bump `DECISION_VERSION`。
  2. **dashboard/UI/loop 单选推迟为 P2c**：`run.js`/`run.html` 策略多选、`core.py`/`loop_control.py`/`pipeline_api.py` 的 `strategies=` 参数、JS harness 与 `test_dashboard_*` 覆盖面大；与 P2b 的后端链路混在一起会放大回归风险。推荐拆成独立 P2c：API 支持单 `strategy`（默认 resolve）→ JS 单选 → 移除 `--strategies`/`others`/arbitrate（保留旧 artifacts 只读）→ 更新 mock/JS 测试。**`--strategies` 目前仅作为 legacy 兼容保留**，新 CLI 默认已走 `--strategy`/`resolve_strategy` 单策略。
  3. **旧多策略决策的只读兼容**：不迁移旧产物、不删除旧字段读取；新 run 均为单策略；在 P2c 完成迁移前，dashboard 仍能读旧/新两种 decision。
- 验证：`tests/unit/test_single_strategy.py` 增加 single run+audit 链与 legacy multi 兼容测试；全量 **363 passed**（见提交）。单策略 key 与多策略 key 不同；单策略单子/审计可走通；旧多策略 build_decision 仍可用。
- **P2c 待做**：dashboard API/JS/loop 单选切流；移除 `--strategies` 与 `arbitrate/others` 活跃路径；旧 artifacts 只读；mock/JS harness 更新；新 shadow baseline。

### P2c 已落地（2026-12-18 后端单策略 API；前端单选与 legacy 移除留 P2d）
- **分析/推荐（本轮决策）**：
  1. **后端 API 先支持单策略、保留 legacy 参数**：`/api/run/plan/{sym}`、`/api/run/{sym}`、`/api/backtest/plan/{sym}` 新增 `strategy` 单值参数（默认 `resolve_strategy`；多 enabled 未指定仍报错）；`/api/loop/start` 增加 `strategy`，校验所有 symbol 上该策略均启用；`/api/core` run job 增加 `single_strategy`（别名）→ 子进程用 `--strategy`。旧 `strategies` 参数暂保留，dashboard 前端仍发旧参数，旧测试/JS harness 不破。推荐：**先让新 API 可用、再切前端**，否则一次改 API+JS+harness 风险大。
  2. **前端 `run.js`/`run.html` 多选→单选 + 移除 `--strategies`/`arbitrate`/`others` 活跃路径拆 P2d**：涉及多选 checkbox DOM、URL 参数、plan/run/loop 调用、JS harness、`test_dashboard_flow` 期望（`--strategies vp_trend,vp_range`），建议独立一次改完并同步测试；本轮不做半切。
  3. **仍不 bump `DECISION_VERSION`**：单策略 decision 兼容 shape（P2a/P2b）已可被旧读取；等 P2d 前端/脚本切完、确认无外部依赖后再决定是否清理多策略字段/版本。
- 实现：`pipeline_api`（backtest_plan/run_plan/run_once 单 strategy 参数与校验；run_once single 透传）；`core`（`single_strategy` → `--strategy`；校验恰好 1 个）；`loop_control`（`strategy` 单值校验）；`test_single_strategy` 增加 dashboard plan 单策略/非法/多值 400 测试。
- 验证：全量 **364 passed**（见提交）；新 API `GET /api/run/plan/BTC?ts=...&strategy=vp_trend` 返回 `strategies=["vp_trend"]`；`nope`/逗号多值 → 400。
- **P2d 待做**：`run.js`/`run.html`/`live.js` 单选；loop/run 前端改传 `strategy`；移除活跃 `--strategies`/`arbitrate`/`others`；更新 JS harness/`test_dashboard_flow`/mock/scripts；新 shadow baseline；评估 bump `DECISION_VERSION`。

### P2d 已落地（2026-12-18；前端单选 + loop 单选；legacy 参数保留一周期）
- **分析/推荐（本轮决策）**：
  1. **前端用 radio 单选、保留原 DOM 容器/选择器**（`#b-strategies`/`#r-strategies`/`#ctl-strategies` 仍存在，只改为 `input[type=radio]`）：JS harness 用 `querySelectorAll("#... input:checked")` 取选中项，取第一个即可；避免改 DOM id/结构导致大规模 harness 重写。推荐且已采用。
  2. **请求参数切单值**：run plan/run 改传 `strategy=`；backtest 计算任务改传 `single_strategy=`（core alias → `--strategy`）；live loop 改传 `strategy=`；后端 P2c 已支持；不再由 UI 发逗号多值。推荐。
  3. **保留 legacy `--strategies`/API `strategies` 参数一周期**：`run.py` legacy CLI、core `_job_cmd` legacy `strategies`、API `strategies` 仍接受（旧脚本/旧 mock/测试用），但 UI 已不再使用；推荐在确认无外部脚本后一次性移除（P2e/P3），避免现在硬删导致旧脚本/报告工具瞬间中断。
  4. **不立刻删 `arbitrate.py`/`others`**：单策略 decision 的 `actions` 只有一个 → `others` 自动为空、`arbitrate([action])` 无跨策略竞争；旧多策略 artifacts 仍需读取/旧 patch 测试仍覆盖；推荐等旧 artifacts/旧 mock 退场后与 legacy 参数一起清理。
  5. **仍不 bump `DECISION_VERSION`**：兼容 shape 已被旧 audit/query/dashboard 读取；先让单策略 UI/脚本稳定 + 新 shadow baseline 验证，再决定是否 bump/清理多策略字段。
- 实现：`run.js`（`#b-strategies`/`#r-strategies` radio；`selectedStrategies` 取单个；backtest plan/run 用 `strategy`；job 用 `single_strategy`；run plan/run URL 用 `strategy`）；`live.js`（`#ctl-strategies` radio；`controlStrategies` 单元素；loop start POST 用 `strategy`）；`run.html` label 改 `Strategy`；`test_dashboard_flow` 增加 `_job_cmd(single_strategy=...)` 用法断言；`test_dashboard_js_runtime` job URL 断言改 `single_strategy=vp_range`。
- 验证：`node --check` 通过；JS runtime 21 tests 通过；全量 **364 passed**；工作区干净。
- **P2e/P3 待做**：移除 legacy `--strategies`/API `strategies`/core legacy 分支与 `arbitrate.py`/`others`；清理 legacy patcher 模块与脚本/mocks 多策略；新单策略 shadow baseline；评估 `DECISION_VERSION`/字段清理；之后转 LLM raw 可观测性 + strategy prompt/kind + v2 observation/read A/B。

### P2e 已落地（2026-12-18；移除活跃多策略 CLI/任务入口；旧 artifacts 读取保留）
- **分析/推荐（本轮决策）**：
  1. **CLI/任务入口彻底单策略**：`run.py --strategies` 与 `decision.py --strategies` 移除，统一 `--strategy`（默认 `resolve_strategy`；多 enabled 必须显式）；`dashboard core._job_cmd` 不再产出 `--strategies`，job 只传 `single_strategy`（legacy `strategies` 单值会转换，多值 400）；`execution/loop.py` CLI 改 `--strategy`（`--strategies` 仅单值 alias，多值拒绝）。分析：dashboard/前端已 P2d 切单值，继续保留 CLI 多值入口只会让新旧路径分叉；推荐移除。**已采用**。
  2. **内部 API 的 list 参数暂留**：`build_decision/run_one/run_many` 的 `strategies=[...]` 仍保留（旧 mock/测试/旧 artifacts 读取/旧 patch 评估需要；单策略路径走 `single=True` 或单元素 list）；`arbitrate.py`/`others`/旧 patcher 模块也保留为 legacy 只读/测试工具。分析：旧多策略 mock decisions 与 `test_patch_evolution` 仍用它们；硬删会同时破坏旧 artifact 兼容与测试；推荐在 P3 清理旧 artifacts/mock 时一起删。**暂保留**。
  3. **仍不 bump `DECISION_VERSION`**：新 run 为单策略，旧 artifacts 兼容 shape 可读；先跑单策略 shadow baseline，确认无旧多策略依赖后再决定字段清理/版本。
- 实现：`run.py`、`decision.py` CLI 去 `--strategies`/加单 `--strategy`（decision.run 支持 `strategy=`、build_decision single=True）；`execution/loop.py` CLI 单策略；`core._job_cmd` 只产出 `--strategy`，多值 legacy 抛错，`start_job` 校验恰好 1 个；`test_dashboard_flow` `_job_cmd` 断言更新（单值 `--strategy`、多值 ValueError）。
- 验证：全量 **364 passed**；`node --check` 之前已通过；工作区干净。
- **P3 待做**：旧多策略 mock/scripts 清理；`arbitrate`/`others`/旧 patcher/`run_one/run_many` list 路径退场；`tests` legacy 依赖清理；新单策略 shadow baseline（按 strategy×symbol×profile 评估）；`DECISION_VERSION`/字段清理决策；之后 LLM raw 可观测性 + strategy prompt/kind + v2 observation/read A/B。

### P3 部分落地（2026-12-18；单策略 shadow baseline 重放；旧 mock/arbitrate 清理暂缓）
- **分析/推荐**：
  1. **先做单策略 shadow baseline 重放（0 LLM）**：验证单策略 decision→simulate 链路与各策略独立表现；比先删旧 mock/arbitrate 更能回答“切单策略本身是否改变结果”。**已做**（1/16 抽样以控运行时间：83 ts，vp_trend 9 单/5 closed −1.30R，vp_range 0 单；门禁 FAIL；链路正常）。推荐正式 baseline 用全量/1/4 重跑。
  2. **旧 mock/arbitrate/legacy patcher 清理暂缓**：`arbitrate.py`/`others`/旧 patcher/多策略 mock 仍被旧 artifacts 只读与 `test_patch_evolution` 使用；单策略新路径已走 single=True，不依赖它们；硬删风险大、收益低。推荐在旧 mock/scripts 退场时统一删除（P3b），保留 `config/symbols` 读取 fallback 兼容。
- 实现：`scripts/single_strategy_baseline.py`（复制 backtest 根→`/tmp/bs_single_baseline`，主根不动；复用 read；单策略 `build_decision` + `simulate_order`；eval_v2 口径）；报告 `exp-single-strategy-baseline.md`。
- 验证：0 LLM；report 生成；主根未动；全量测试待跑（本轮仅新增脚本/文档）。
- **待做**：全量单策略 baseline；P3b 旧 mock/arbitrate/patcher 清理；`DECISION_VERSION` 决策；非方向/ablation LLM 实验（若继续 LLM）。

### P3b 已落地（2026-12-18；旧 patcher 清理 + 1/4 单策略 baseline）
- **分析/推荐**：
  1. **旧 patcher 模块可以删**：`symbol_exit_patch.py`/`symbol_strategy_patch.py` 已被 `override_patch` 取代（apply/evolution 不再 import）；仅 `test_patch_evolution` 还从旧模块 import `effective_exit_values`。推荐：把 `effective_exit_values` 移入 `symbol_config.py`（调试/旧测试工具），删除两个旧模块；**已执行**。
  2. **`arbitrate.py`/`others`/旧多策略 mock 暂缓删**：`patch_selection` 对旧多策略 artifacts 仍使用；`test_patch_evolution` mock 仍依赖；单策略新路径不依赖；推荐随旧 mock/artifacts 退场一起清（P3c）。**未删**。
  3. **单策略 baseline 用 1/4 抽样（329 ts）**：全量预计 ~6 分钟；1/4 足以判断方向与费用结构；**已跑**（0 LLM）。结果：vp_trend 49 单/28 closed、net −3.19R（gross +7.39 / fee +10.58）、test +4.79（9 笔）、门禁 FAIL；vp_range 1 单 −1.26R；单策略不产生 edge；费用仍是主要漏损（fee/closed ≈0.38R）。
- 实现：`effective_exit_values` 移入 `symbol_config.py`；删除 `src/pipeline/symbol_exit_patch.py`、`src/pipeline/symbol_strategy_patch.py`；`test_patch_evolution` import 更新；`scripts/single_strategy_baseline.py --every 4` 输出 `exp-single-strategy-baseline.md`。
- 验证：全量测试见提交；主根未动；本轮 0 LLM；v2 A/B 仍是最新 LLM 结果（方向低于 base）。**下一步**：可选全量 baseline（--every 1）；P3c 旧 mock/arbitrate 清理；`DECISION_VERSION` 决策；非方向/ablation LLM 实验需新假设与预算。

### P3c 已落地（2026-12-18；单策略路径与 arbitrate/others 解耦；旧多策略代码冻结只读；DECISION_VERSION 不变）
- **分析/推荐（本轮决策）**：
  1. **单策略路径显式绕过跨策略仲裁**：`patch_selection` 识别单策略 decision（`strategy`/`mode=single` 或 actions≤1）→ `others=[]`、候选评估直接 `chosen_a = action`，不调用 `arbitrate`；旧多策略 decision（无 `strategy` 字段且 actions>1）仍走 legacy `others→arbitrate`（旧 artifacts 只读兼容/旧 patch 测试）。**已实现**（新路径不再依赖仲裁代码）。
  2. **旧多策略 mock/`arbitrate`/`others` 不删除，冻结为 legacy**：`scripts/build_mock.py` 仍被 dashboard/patch 旧测试使用；旧多策略 artifacts 需要只读评估；删它们要重写大量夹具且不改变新路径。推荐保留并标 LEGACY；若以后彻底弃用旧 artifacts，再整批删除。**已采用**（模块 docstring 标 LEGACY）。
  3. **`DECISION_VERSION` 保持不变（不 bump）**：单策略 compat shape（`strategies` 单 entry + `strategy`/`mode` + 单 `actions`）已被旧 audit/query/dashboard 读取；bump 会要求迁移旧 artifacts/旧 dashboard，收益低。推荐：**不 bump**；未来只有删除旧多策略字段/旧 artifacts 时才升版本。**已决定**。
  4. **P3 收尾结论**：单策略架构改造（P0–P3c）在活跃路径上完成；旧多策略代码冻结只读；平台可进入冻结/维护，或仅在有新假设时做非方向研究。
- 实现：`src/stages/patch.py` 单策略 guard（`single` 标记、不构造 others/不 arbitrate）；`src/pipeline/arbitrate.py`、`scripts/build_mock.py` 标 LEGACY；无功能变更到旧多策略路径。
- 验证：全量测试见提交（371 passed）；0 LLM；主根未动；1/4 baseline 结果不变（vp_trend 49 单/28 closed −3.19R；vp_range 1 单 −1.26R）。
- **后续建议**：**冻结平台 / 不做方向 LLM**；若继续研究，只做有新假设的非方向（rv24/LS/OI → 波动/风险/regime）或 prompt 块级 ablation，并控制预算；若满 6–8 周无新证据则正式归档方向 LLM 路线。

### meta 约定（2026-12-18 清理）

- `meta` **可选**；只放真实结构化信息（如 `rationale` / `owner` / `ticket`）；**不写迁移记录、变更历史、参数值复述**（历史在 git，参数值在文件本身）。
- 空 `meta` 不落盘：`override_patch` 新建/更新时，若 meta 为空则省略该 key；已有非空 meta 保留。
- `meta` 参与 override 文档 hash（`effective_override_hash`），但不进 `strategy_hash`/`exit_policy_hash`/audit key → 清理 meta 不改策略/exit/审计 hash；避免无意义 churn。
- 文件用途用简短 YAML 注释说明（不进解析/哈希）；迁移/历史写 git commit message 与设计文档。
