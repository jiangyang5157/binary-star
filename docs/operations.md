# 操作手册（v3 新链路）

> 日常操作速查。数据维护细节见 [`data-sop.md`](data-sop.md)，配置见 [`config-map.md`](config-map.md)。

## 1. 新标的初始化（一次性）

```bash
python3 -m src.backtest.history BTC --days 30          # 1) 建 history/
python3 -m src.backtest.llm_compare BTC --strategies vp_structure,value_fade --stride 1 --all   # 2) 建 reads/（~$0.9）
python3 -m src.backtest.analyze BTC --strategies vp_structure,value_fade --all                   # 3) 基线分析
```

## 2. 日常决策（单次，不下单）

```bash
python3 -m src.pipeline.run XAUT --strategies vp_structure,value_fade
```
输出：macro/micro/reasoning + 每个策略的 Action + 仲裁后的 chosen。

## 3. 数据增量（每周/每天）

```bash
python3 -m src.backtest.history XAUT                          # 追加 K 线
python3 -m src.backtest.llm_compare XAUT --strategies vp_structure,value_fade --stride 1 --all   # 只补新决策点
python3 -m src.backtest.analyze XAUT --strategies vp_structure,value_fade --all                 # 刷新分析
```

## 4. 审计 / 进化 / 扫描

```bash
# 按策略/版本汇总（含 MAE/MFE/持仓/回撤/未成交接近度）
python3 -m src.backtest.audit XAUT --strategies vp_structure,value_fade --all

# 提议→样本内选优→样本外验证（--apply 才写回 config）
python3 -m src.backtest.evolve XAUT --strategy vp_structure --all --exit-grid '{"breakeven_r":[0.0,1.0,1.5],"trail_distance_r":[1.0,2.0,3.0]}'

# 参数扫描（策略参数 或 exit_policy 参数）
python3 -m src.backtest.sweep XAUT --strategy vp_structure --read llm --all --exit-grid '{"trail_distance_r":[1.0,2.0,3.0]}'
```

## 5. 执行循环

### CLI（dry-run，有限 tick）
```bash
python3 -m src.execution.loop XAUT --strategies vp_structure,value_fade --ticks 3
```

### Dashboard Live Loop（推荐）
`http://127.0.0.1:8090/`（= `/live` = `/v3`，新架构已转正）→ "Live Loop" 面板：
- 输入 cap（默认 100 USDT）/ risk（默认 1 USDT），勾选 dry-run；
- Start/Stop；状态落盘 `storage/prod/<SYMBOL>/loop_state.json`；
- Gate 默认每 15m（新蜡烛收盘）决策；持仓管理每 tick 都跑 ExitPolicy。

**live 下单**（取消 dry-run）走 `MarginOrderExecutor(manual_balance_usdt=cap, risk_per_trade_override=risk)`。
⚠️ live 路径尚未在真实交易所验证过——先用 dry-run 跑通，再切 live 并盯首单。

## 6. 关键约定

- **窗口冻结**：`storage/prod/<SYMBOL>/reads/_window.json` 固定回测起点，别删/改；
- **exit 参数**：改 `config/execution.yaml → exit_policy.symbols`（按标的覆盖），不要改默认值；
- **进化**：`evolve` 默认只提议不写回；确认 holdout 通过后再 `--apply`；
- **实盘**：新 loop 目前 dry-run；接真实 executor 前必须先 testnet/paper 验证。
