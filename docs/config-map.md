# Config Map

## 文件分工

| 文件 | 负责 | 谁读 |
|---|---|---|
| `system.yaml` | `data`（root/quote/timeframes/runs_keep）+ `network` + `llm` | pipeline/data、pipeline/run、pipeline/read |
| `distill.yaml` | 指标参数 / regime 阈值 / derived | pipeline/distill |
| `execution.yaml` | `exit_policy` 默认 + `taker_fee_rate` | execution/exit_policy、execution/executor、dashboard/tools |
| `visual.yaml` | 图表样式（chart/volume_profile） | pipeline/chart、analyzer/chart_generator |
| `prompts/market_read.md` | LLM 读盘 prompt | pipeline/read |
| `strategies/<name>/config.yaml` | 策略参数（策略自校验） | strategies/base.load_strategy_config |
| `symbols/<SYMBOL>.yaml` | 精度 / 数量 / 滑点 + `exit_policy` 覆盖 | pipeline/symbol_config |

## 加载与合并

- **每层各自加载自己的文件**，没有全局合并器（旧链路的 `global_config.yaml` 合并已删除）。
- **symbol 覆盖 execution**：`load_exit_policy(symbol=...)` 以 `execution.yaml` 的 `exit_policy` 为 base，逐键被 `symbols/<SYMBOL>.yaml` 的 `exit_policy` 覆盖。
- **策略自校验**：`strategies/base.load_strategy_config` 只读 `config/strategies/<name>/config.yaml`，参数缺失/非法由策略自己报错。
- **system.yaml 的 `runs_keep`**：pipeline 保留的最近 runs 数（dashboard 懒加载）。

## 改配置速查

| 想改 | 改哪 |
|---|---|
| 回测/Run 保留多少 runs | `system.yaml` → `data.runs_keep` |
| 指标 / regime 阈值 | `distill.yaml` |
| 默认 exit（breakeven/trail/partial） | `execution.yaml` → `exit_policy` |
| 某 symbol 的 exit 覆盖 | `symbols/<SYMBOL>.yaml` → `exit_policy` |
| 某 symbol 精度/数量/滑点 | `symbols/<SYMBOL>.yaml` |
| 策略参数 | `config/strategies/<name>/config.yaml` |
| LLM 读盘 prompt | `config/prompts/market_read.md` |
| 图表样式 | `visual.yaml` |
