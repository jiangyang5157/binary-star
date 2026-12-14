# Config 地图（config-map）

> 目的：说清 4 个 YAML 各管什么、谁读什么、以及"为什么有些配置看起来重复/混乱"。
> 本文是文档，不改任何配置。若要重构配置分组，先读这里。

---

## 0. v3 配置（新链路，当前主线）

| 文件 | 职责 | 读者 |
|---|---|---|
| `config/system.yaml` | 数据根/周期/quote/网络/LLM/保留数 | `src/pipeline/data.py`、`run.py`、backtest |
| `config/distill.yaml` | 指标参数 / regime 阈值 / derived 派生 | `src/pipeline/distill.py` |
| `config/execution.yaml` | **ExitPolicy（breakeven/trailing/partial TP）+ `symbols` 按标的覆盖** | `src/execution/exit_policy.py`、backtest、`execution/loop.py` |
| `config/prompts/market_read.md` | LLM 读盘 prompt + 严格枚举契约 | `src/pipeline/read.py` |
| `config/strategies/<name>/config.yaml` | 单策略参数（策略自校验） | `src/strategies/<name>/strategy.py` |
| `config/symbols/<SYMBOL>.yaml` | **每标的执行参数**（精度/数量/滑点缓冲 + exit_policy 覆盖） | `src/pipeline/symbol_config.py`、`src/execution/*` |

**加载顺序**：`system.yaml` 先加载为系统配置；`distill.yaml` / `strategies/*` 独立加载；
`config/symbols/<SYMBOL>.yaml` 提供该标的的执行参数与 `exit_policy` 覆盖，
由 `load_symbol_config` / `executor_cfg` / `load_exit_policy(symbol)` 消费；
`execution.yaml` 只保留**默认值**。

---

## 1. 四个文件的分工（**旧链路**，过渡期仍在跑）

| 文件 | 一句话职责 | 典型内容 |
|---|---|---|
| `global_config.yaml` | **系统/基础设施 + sniper 检测层** | `trade_management`、`network`、`llm`、`binary_star`、`sniper`、`guardian`、`sandbox` |
| `strategy_config.yaml` | **策略/决策层** | `strategy_intent`、`analysis_window`、`topography_parameters`、`regime_parameters`、`risk_management`、`temporal_parameters`、`audit_review` |
| `symbol_config.yaml` | **每 symbol 的交易精度 + 覆盖** | `precision_*`、`min_order_qty`、`sl_slippage_buffer` + `overrides` |
| `visual_config.yaml` | **图表渲染** | 颜色、DP、VP 平滑、趋势线、清算热力图 |

> 一句话心智模型：
> - **global = "机器怎么跑"**（网络/LLM/sniper 探测与唤醒）
> - **strategy = "策略怎么判断"**（regime/风险/几何/审计）
> - **symbol = "每个币的差异"**（精度 + 覆盖）
> - **visual = "图长什么样"**

---

## 2. 加载与合并顺序

```mermaid
flowchart LR
    G["global_config.yaml"] --> M["deep_merge(global, strategy)<br/>strategy 优先"]
    S["strategy_config.yaml"] --> M
    M --> R["deep_merge(combined, symbol.overrides)<br/>symbol 优先"]
    SY["symbol_config.yaml"] --> R
    R --> FINAL["最终解析配置"]
    V["visual_config.yaml"] -.独立加载.-> CHART["ChartGenerator"]
```

关键函数（`src/utils/config_io.py` + `src/config/symbol_resolver.py`）：

| 函数 | 读什么 | 行为 |
|---|---|---|
| `load_config()` | `strategy_config.yaml` | raise on error |
| `load_global_config()` | `global_config.yaml` | warn on error（daemon 安全） |
| `load_combined_config()` | global ⊕ strategy | **strategy 赢** |
| `resolve_config(base, symbol)` | combined ⊕ symbol.overrides | **symbol 赢** |
| `load_and_resolve_for_symbol()` | 上面一整条 | 最终单 symbol 配置 |

优先级从低到高：**global < strategy < symbol.overrides**。

---

## 3. 谁读哪个 section

### global_config.yaml

| section | 干什么 | 主要消费者 |
|---|---|---|
| `trade_management.quote_currency` | 计价资产（USDT） | 到处（prompt 注入、下单、dashboard） |
| `trade_management.risk_per_trade` | 默认每单风险% | `order_executor`（仓位）、`tools` |
| `trade_management.taker_fee_rate` | 手续费率 | `order_executor`、`tools`、`effective_entry_delta` |
| `trade_management.net_qty_tolerance` | FLAT 判定阈值 | `order_executor` |
| `network.binance` | 超时/重试 | exchange clients |
| `llm` | provider/model/temp/retry | `BinaryStarConfig`、`AIFactory`、`resolve_api_key` |
| `llm.agents.session` | classifier 的 role_prompt | `SessionConfig` → `SessionAgent` |
| `llm.agents.evolver` | evolver 的 role_prompt | `EvolverConfig` → `EvolverAgent` |
| `binary_star.system_instruction` | 共享 system prompt（binary_star.md） | `BinaryStarOrchestrator` |
| `binary_star.confidence_threshold` | 通知/进化置信度门槛 | `SessionNotifier` |
| `sniper.heartbeat` | pulse 间隔/watchdog/gap reset | `SniperDaemon` |
| `sniper.probes` | squeeze/CVD growth/vol growth 探测 | `SniperTrigger` |
| `sniper.proximity` | 结构接近度（vah_val_atr/liq_atr） | `SniperTrigger`（boundary_test/liquidation_hunt） |
| `sniper.signal_stack` | 探测器权重/衰减/阈值 + 闸门 | `SniperTrigger`（**唯一消费者**） |
| `guardian.exit_ladder` | Guardian 止盈阶梯 | `order_executor` |
| `sandbox` | 影子重放打分 | `FitnessEvaluator` / `EvolverSandbox` |

### strategy_config.yaml

| section | 干什么 | 主要消费者 |
|---|---|---|
| `strategy_intent` | 策略意图文案 | classifier prompt + evolver prompt |
| `analysis_window` | K 线 lookback/周期 | `MarketObserver` |
| `topography_parameters` | VP/指标/结构节点/传感器/清算 | `MarketObserver` |
| `regime_parameters` | **regime 阈值**（趋势/波动/量/CVD/失衡/结构） | `RegimeConfig` → `compute_shared_regime_states`（classifier 的状态 + veto/math/geometry）；**部分 sniper 探测器也直接读 `regime_cfg`** |
| `risk_management` | **风险/几何阈值**（min_rr/buffer/entry 距离/持有） | `RiskConfig` → `geometry_builder`、`veto_chain`、`math_fact_checker`、`confidence_calculator` |
| `temporal_parameters` | 持有/等待时间模型 | `math_fact_checker` |
| `audit_review` | 审计阈值（MAE/miss/slippage） | `AuditConfig` → `audit_assembler`、`evolver_agent` |

### symbol_config.yaml

| 字段 | 干什么 | 消费者 |
|---|---|---|
| `precision_qty` / `precision_price` | 数量/价格精度 | `order_executor`、`tools` |
| `min_order_qty` | 最小下单量 | `order_executor` |
| `sl_slippage_buffer` | 止损滑点缓冲 | `order_executor` |
| `overrides.*` | 深合并到 global+strategy 之上 | `resolve_config` |

### visual_config.yaml

| section | 干什么 | 消费者 |
|---|---|---|
| `chart` / `chart_layout` | 面板/颜色/轴 | `ChartGenerator` |
| `volume_profile` | VP 平滑/宽度 | `ChartGenerator` |
| `chart_trendline` | 趋势线峰值/窗口 | `ChartGenerator` |
| `liquidation_heatmap` | 清算热力图 | `ChartGenerator` |

---

## 4. 混乱的根源：两套 "regime 词汇表"

`trigger.py` 同时读两套 regime 参数，**同名概念各有一个键、各有一个值**，部分靠注释手动对齐：

| 概念 | 决策层键（strategy） | sniper 键（global） | 读处 |
|---|---|---|---|
| **极端 CVD** | `regime_parameters.micro_sentiment.cvd_intensity_extreme` | `sniper.signal_stack.thresholds.cvd_extreme_threshold` | trigger.py:989 读前者、:881 读后者 |
| **Volume participation** | `regime_parameters.volume.min_volume_participation_ratio` = **1.0** | `sniper.signal_stack.thresholds.volume_participation_threshold` = **1.5** | trigger.py:1156 读前者、:1074/:1479 读后者 |
| **Squeeze** | `regime_parameters.volatility.squeeze_threshold` / `squeeze_audit_threshold` | `sniper.probes.squeeze_trigger_multiplier` | 各读各的 |

symbol_config.yaml 的注释里甚至写着"**对齐 sniper cvd_extreme_threshold**"——即这两个键是**人工保持同步**的。

**为什么会这样**：系统先有 sniper（检测/唤醒），后加 Binary Star（决策层）。决策层需要自己的 regime 阈值，于是新增了 `regime_parameters`；但 sniper 没被统一，它自己留了一套 `signal_stack.thresholds`。两套从未合并，随时间漂移。

> 注意区分：`cvd_intensity_threshold`（regime）≠ `cvd_extreme_threshold`（sniper）。前者是"普通 CVD 动量"门槛（classifier 的 HAS_CVD_MOMENTUM 用），后者是"极端 CVD"门槛（sniper 探测器用）。名字像，但语义不同。

---

## 5. 改配置速查表

| 想改… | 编辑 |
|---|---|
| classifier 的 regime 状态 / 否决 / 几何的 regime 阈值 | `strategy_config.yaml` → `regime_parameters` |
| 仓位、RR、入场距离、持有上限 | `strategy_config.yaml` → `risk_management` |
| sniper 唤醒门槛（confluence 阈值、regime 修正、紧急覆盖、min_active/min_sources） | `global_config.yaml` → `sniper.signal_stack.gate` |
| 探测器灵敏度（权重/衰减/探测器阈值） | `global_config.yaml` → `sniper.signal_stack`（weights/decay/thresholds）+ `probes`/`proximity` |
| 冷却/cooldown | `global_config.yaml` → `sniper.signal_stack.cooldown` |
| 某个 symbol 的特殊覆盖 | `symbol_config.yaml` → `<SYMBOL>.overrides` |
| 图表外观 | `visual_config.yaml` |

---

## 6. 待办（未来重构方向，暂不做）

- 把"regime 词汇表"收敛成**单一来源**：删掉 `sniper.signal_stack.thresholds` 里与 `regime_parameters` 重复的键，让 sniper 探测器统一读 `regime_cfg`（它已在部分这么做）。
- 移除三处人工同步：`cvd_extreme`、`volume_participation`、`squeeze`。
- 风险：改 merge 顺序或键名可能产生**静默行为变化**，须配合 `sniper_gate_replay.py` / `sniper_signal_latency.py` 复核 fire 率后再动。

*相关代码：`src/utils/config_io.py`（加载/合并）、`src/config/symbol_resolver.py`（symbol 覆盖）、`src/config/loader.py` + `src/config/sub_configs.py`（dataclass 映射）、`src/sniper/trigger.py`（sniper 消费）、`src/analyzer/{regime_states,veto_chain,geometry_builder,math_fact_checker,confidence_calculator}.py`（决策层消费）。*
