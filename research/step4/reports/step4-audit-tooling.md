# Step4 研究 audit 工具（2026-12-19；0 LLM）

> 目的：调试新策略/调参时，把 **P&L、fillability、逐笔行为、完整性/未来函数、分组诊断** 分开看；不只看 win/net。
> 所有脚本只读 `data/` + 现有 Step4 代码，不调 LLM，不写生产 artifact。

## 1. `scripts/step4_data_audit.py`（数据/字段覆盖审计）

```bash
DATA_ROOT=data python3 scripts/step4_data_audit.py --root data \
  --out research/step4/reports/step4-data-audit.md --json-out research/step4/reports/step4-data-audit.json
```

检查：
- 每 symbol `n / bad_json / ts 范围 / dev-val 计数 / 月份分布`；
- 新策略依赖字段是否非空：EMA 8/21/55/200、crosses、ADX、ATR、donchian brokes/upper/lower、bandwidth_percentile、squeeze.state、volatility.state、macro alignment、regime flags；
- regime / vol_state / squeeze_state / donchian breakouts 分布；
- quality warnings（liquidations / optional taker-top 缺失）；
- 用途：避免策略偷偷用只在近 30d 存在的字段（taker/top LS 只有 1411/8717 obs 有，不能作为全期条件）。

**2026-12-19 结果**：BTC/XAUT 各 8717；dev 5664 / val 3053；bad_json 0；上述字段全部非空；BTC regime range 2580 / trend_up 2652 / trend_down 3485；donchian breakouts 831（BTC）；taker/top 只近段 1411 obs 可用（quality warning 7306 条旧段）；详见 `step4-data-audit.md`。

## 2. `scripts/step4_strategy_audit.py`（策略/订单/逐笔审计）

```bash
DATA_ROOT=data python3 scripts/step4_strategy_audit.py --root data \
  --variants research/step4/configs/ema_trend_round3.yaml --variant-id ema_adx28_atr2p0 \
  --split full --out research/step4/reports/step4-audit-ema-adx28.md \
  --csv-out research/step4/reports/step4-audit-ema-adx28.trades.csv --json-out research/step4/reports/step4-audit-ema-adx28.json
```

输出：
1. **P&L**：n / win / net R / gross R / fee R / avg R / avgWin / avgLoss / payoff / PF / worst trade / maxConsecLoss / maxDD / TP/SL；
2. **Funnel/fillability**：enter → busy → active → filled → closed/open_end → timeout；fill_rate / timeout_rate / signal_fill_rate / avg fill wait；
3. **Integrity checks（自动，✅/❌）**：
   - funnel 守恒：`enter=busy+active`、`active=timeout+filled`、`filled=closed+open_end`；
   - 每笔：SL<entry<TP（long）/ TP<entry<SL（short）；market 成交 = 下一根 micro bar open；limit 成交 bar 必须触价；fill_ts > signal ts；exit_ts ≥ fill_ts；
   - exit：TP 价格 == tp；SL 价格 == sl∓sl_slippage_buffer；exit_reason ∈ {tp, sl}；
   - 复算 risk_unit / fee / gross / R 与记录一致（容差）；
   - 无重复 ts、无重叠持仓（下一笔 fill_ts > 前一笔 exit_ts）、signal 不在持仓中；
   - 无 NaN；无未来填充；
4. **分组诊断**：by side / exit_reason / macro_regime / ADX bucket / vol_state / squeeze_state / fill_wait_bucket / hold_bucket / hour_bucket；每组 n/net/gross/fee/win/avg/avgWin/avgLoss/payoff/PF/worst；
5. **Trade ledger**（Markdown 前 N 笔 + CSV 全部）：ts/UTC、side、branch、entry/exit、R/grossR/feeR、fill wait、hold bars、ADX、regime、vol/squeeze。

**2026-12-19 在 `ema_adx28_atr2p0`（最接近盈亏平衡的候选）上验证**：BTC/XAUT 全部 funnel 与逐笔完整性检查通过；无未来/重叠/价格不一致；输出 `step4-audit-ema-adx28.md/.trades.csv/.json`。

## 3. 与 research runner 的关系

- `step4_research.py`：多 variant 对比、dev/val、P&L + fillability + payoff/PF/tail 的主表（探索阶段用）。
- `step4_strategy_audit.py`：单 variant 深挖（逐笔/分组/完整性）。
- `step4_data_audit.py`：字段/覆盖/质量前置检查。
- 建议流程：data audit → research（预注册变体）→ strategy audit 对候选 → 再决定是否继续/停止；任何候选必须同时通过 P&L（net/expectancy/payoff/PF/tail）与 fillability/样本量检查。
