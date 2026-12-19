# Performance metrics — R, cumulative performance, USDT

## R（risk multiple / R-multiple）

- 每笔交易先定义 **initial risk**（风险单位）：
  `risk_unit = |entry − stop_loss| + sl_slippage_buffer`（价格点；取自 `outcome.risk_unit`）
- `gross_r = (exit − entry) × side_sign / risk_unit`
- `fee_r = fee / risk_unit`
- `net_r = gross_r − fee_r = pnl_r`
- `+1R` = 赚到等于初始风险的钱；`−1R` = 亏掉初始风险；`0R` = 打平（fee 已计入 net_r）。
- `cumulative net R` = 已平仓 audits 的 `pnl_r` 简单求和（不是复利、不是账户权益）。
- R 是 **风险归一化** 指标，方便 research counterfactual 与 actual executed 对比；不是 USDT 金额。

## USDT

- `risk_usdt = qty × risk_unit`
- `net_usdt = qty × net`（`net` 是价格点口径；含 fee；实际执行/模拟执行都有 qty）
- **research `portfolio_outcome_audit` 是 selected counterfactual，没有 qty/capital** → `net_usdt` / `risk_usdt` 为 `null`；不能用 USDT 图表比较 research。actual 才有 USDT。
- 这也不是账户实时 equity（realtime equity 是 account snapshot；没有逐笔 balance/deposit/interest 历史，不能伪造账户 equity 曲线）。

## Performance 图表（2026-12-19 优化）

- 改名 **Cumulative performance**（不是 Equity，避免把 R 当账户权益）。
- Metric toggle：**Cumulative net R** / **Cumulative net PnL (USDT)**；USDT 仅在 actual 有 qty 时可用，research 会明确提示。
- X 轴按 `exit_ts` 时间；每个点 = 一笔已平仓 audit，颜色按 `exit_reason`（TP 绿 / SL 红 / timeout 金 / other 灰）；hover 显示 symbol / side / release / R / USDT / `decision_ref` / `execution_ref` / mode / basis。
- 空状态：actual 无成交 → “No actual closed trades yet…”；research 无 → “No resolved research outcomes yet.”
- 所有 actual/research 仍分 basis；不要混算。

## Why "actual" used to include paper — and source split (2026-12-19)

- `basis=executed_order` means **ledger execution actual** (passed through `ExecutionRunner`/`ExecutionLedger`), not "real money". `PaperBroker` and `BinanceMarginBroker` share the same execution path; `mode` is `paper` or `live`. So old paper replay produced `execution_outcome_audit` rows with `mode=paper`; `actual` included both.
- That is useful for testing but misleading for live performance. Performance/Audits Source now splits:
  - `Research (counterfactual)`
  - `Actual — live` (`basis=actual&mode=live`)
  - `Actual — paper` (`basis=actual&mode=paper`)
  - `Actual — all (paper + live)` (`basis=actual`, default API behavior)
  - `All (mixed…)`
- API: `GET /api/step4/{performance,audits}?basis=...&mode=live|paper`; `basis_label` reflects actual live/paper/all. Badges show `ACTUAL (live)` / `ACTUAL (paper)`.
- Use **Actual — live** for real-money performance; don't mix paper.


## Where does "paper actual" / old "live paper" come from? (2026-12-19)

- There is **no live paper loop**. The current `/live` page only starts real-money `LiveLoop` (`mode=live`, BinanceMarginBroker) after Arm + per-symbol Start.
- Paper actual is produced only by explicit **historical paper replay**: `POST /api/step4/live/run` → `run_paper_replay()` → `ExecutionRunner` + `PaperBroker` + `PaperLedger` → `execution_outcome_audit` with `mode=paper`. There is no UI button for it after cleanup; it is for testing the execution path, not live performance.
- Old QA paper replay (XAUT +1.954R, mode=paper) was archived to `research/step4/archive/paper_actual_xaut_20261216/`; canonical actual/ledger now 0. `Actual — paper` was removed from the main Performance/Audits UI to avoid confusion; API mode=paper remains for paper-testing.
