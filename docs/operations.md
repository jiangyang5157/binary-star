# 操作手册

> 日常操作速查。数据维护细节见 [`data-sop.md`](data-sop.md)。

## 1. 新标的初始化（一次性）

```bash
python3 -m src.backtest.history BTC --days 30          # 1) 建 history/
python3 -m src.backtest.llm_compare BTC --strategies vp_trend,vp_range --stride 1 --all   # 2) 建 reads/（~$0.9）
python3 -m src.backtest.analyze BTC --strategies vp_trend,vp_range --all                   # 3) 基线分析
```

## 2. 日常决策（单次，不下单）

```bash
python3 -m src.pipeline.run XAUT --strategies vp_trend,vp_range
```
输出：macro/micro/reasoning + 每个策略的 Action + 仲裁后的 chosen。

## 3. 数据增量（每周/每天）

```bash
python3 -m src.backtest.history XAUT                          # 追加 K 线
python3 -m src.backtest.llm_compare XAUT --strategies vp_trend,vp_range --stride 1 --all   # 只补新决策点
python3 -m src.backtest.analyze XAUT --strategies vp_trend,vp_range --all                 # 刷新分析
```

## 4. 审计 / 进化 / 扫描

```bash
# 按策略/版本汇总（含 MAE/MFE/持仓/回撤/未成交接近度）
python3 -m src.backtest.audit XAUT --strategies vp_trend,vp_range --all

# 提议→样本内选优→样本外验证（--apply 才写回 config）
python3 -m src.backtest.evolve XAUT --strategy vp_trend --all --exit-grid '{"breakeven_r":[0.0,1.0,1.5],"trail_distance_r":[1.0,2.0,3.0]}'

# 参数扫描（策略参数 或 exit_policy 参数）
python3 -m src.backtest.sweep XAUT --strategy vp_trend --read llm --all --exit-grid '{"trail_distance_r":[1.0,2.0,3.0]}'
```

## 5. Dashboard

```bash
python3 -m src.dashboard.server --port 8090            # http://127.0.0.1:8090
```

## 6. 执行循环

### CLI（dry-run，有限 tick）
```bash
python3 -m src.execution.loop XAUT --strategies vp_trend,vp_range --ticks 3
```

### Dashboard Live Loop（推荐）
`http://127.0.0.1:8090/`（= `/live`）→ "Live Loop" 面板：
- 输入 cap（默认 100 USDT）/ risk（默认 1 USDT），勾选 dry-run；
- Start/Stop；状态落盘 `data/prod/<SYMBOL>/loop_state.json`；
- Gate 默认每 15m（新蜡烛收盘）决策；持仓管理每 tick 都跑 ExitPolicy。

**live 下单**（取消 dry-run）走 `MarginOrderExecutor(manual_balance_usdt=cap, risk_per_trade_override=risk)`。
⚠️ live 路径尚未在真实交易所验证过——先用 dry-run 跑通，再切 live 并盯首单。

## 7. 关键约定

- **窗口冻结**：`data/prod/<SYMBOL>/reads/_window.json` 固定回测起点，别删/改；
- **exit 参数**：改 `config/execution.yaml → exit_policy.symbols`（按标的覆盖），不要改默认值；
- **进化**：`evolve` 默认只提议不写回；确认 holdout 通过后再 `--apply`；
- **实盘**：新 loop 目前 dry-run；接真实 executor 前必须先 testnet/paper 验证。

## 8. 配置速查

| 文件 | 负责 | 谁读 |
|---|---|---|
| `system.yaml` | data（root/quote/timeframes/runs_keep）+ network + llm | pipeline/data、pipeline/run、pipeline/read |
| `distill.yaml` | 指标参数 / regime 阈值 / derived | pipeline/distill |
| `execution.yaml` | `exit_policy` 默认 + `taker_fee_rate` + `pending_timeout_macro_bars`（挂单等成交窗口，macro bar 数） | execution/exit_policy、executor、dashboard/tools |
| `visual.yaml` | 图表样式 | pipeline/chart |
| `prompts/market_read.md` | LLM 读盘 prompt | pipeline/read |
| `strategies/<name>/config.yaml` | 策略参数（策略自校验） | strategies/base |
| `symbols/<SYMBOL>.yaml` | 精度/数量/滑点 + `exit_policy` 覆盖 | pipeline/symbol_config |

**改哪个**：回测保留数 → `system.yaml`；指标/regime → `distill.yaml`；默认 exit → `execution.yaml`；
单标的 exit 覆盖/精度/滑点 → `symbols/<SYMBOL>.yaml`；策略参数 → `config/strategies/<name>/config.yaml`。
**合并**：每层只读自己的文件（无全局合并）；`load_exit_policy(symbol=...)` 以 `execution.yaml` 为 base、逐键被 `symbols/<SYMBOL>.yaml` 覆盖。

**timeout 语义**（回测与 live 统一）：`pending_timeout_macro_bars`（默认 2）= 限价单最多等 2 根 macro bar（2h = 8 根 15m micro bar，按 `system.yaml` 的 macro/micro 周期比换算）；没等到 → 撤单（回测 `no_fill` / live `entry_timeout`）。**成交后不设 timeout**，由 SL/TP + ExitPolicy 结束；数据走完仍未出场 → `open`（未决，不计入已平仓统计，补足数据后重算）。
