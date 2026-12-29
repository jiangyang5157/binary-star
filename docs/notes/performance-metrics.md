# Performance Metrics — R, USDT & Attribution

> Synced: **2026-12-30** · Source of truth: `src/audit/performance.py`, `src/audit/store.py`, `src/dashboard/api/analytics_routes.py`, `src/dashboard/static/dash_analytics.js`.

## 1. R-Multiple Definitions

- **Initial risk unit**: `risk_unit = |entry − stop_loss| + sl_slippage_buffer` (price units, from `outcome.risk_unit`)
- `gross_r = (exit − entry) × side_sign / risk_unit`
- `fee_r = fee / risk_unit`
- `net_r = gross_r − fee_r = pnl_r`
- **Two-leg One-Shot ExitPolicy**: weighted blend of the `70%` partial exit at `+1.0R` and the `30%` runner exit (`TP`, `BE +0.15R`, or `MANUAL`), net of both legs' fees.
- **Cumulative Net R**: arithmetic sum of closed `pnl_r` (risk-normalized performance, not compounded account equity).

## 2. USDT PnL vs Realtime Equity

- `risk_usdt = qty × risk_unit`
- `net_usdt = qty × net_price_pnl` (includes fees; populated on executed trades with real or paper `qty`).
- **Actual executed trades** (`Live` / `Paper`) have both `Net R` and `Net PnL (USDT)`.
- **Counterfactual `LLM Audit`** (`llm_outcome_audit`) replays 15m candles with the same One-Shot ExitPolicy and cost model to measure signal quality in `R`; USDT charts require executed `qty`.
- **Realtime Equity** on `/overview` & `/live` comes from live Binance Cross Margin account snapshots and is never faked from trade-only cumulative PnL (which excludes deposits/withdrawals/borrow interest).

## 3. Data Sources & Default Isolation (`/performance` & `/audits`)

Real Live, Paper Live, and LLM Counterfactual audits are strictly isolated and never mixed by default:

| UI View | API Query | Data Source |
|---|---|---|
| **Actual — Live** *(default)* | `basis=actual&mode=live` | `data/live_fut_15m/<SYM>/execution_outcome_audit/` |
| **Actual — Paper** | `basis=actual&mode=paper` | Derived read-only from `data/live_fut_15m/paper_live/<SYM>/execution/ledger.jsonl` |
| **LLM Audit** | `basis=llm` | `data/live_fut_15m/<SYM>/llm_outcome_audit/` — **isolated to `live_loop` by default**; optional **`+ Single Run`** toggle includes `/tools` manual single runs |

## 4. Dashboard `/performance` Features

- Live-first KPIs: Net R, Net USDT, Win Rate, Profit Factor, Max DD, Avg Win/Loss R, Fee Drag (`fee_r`), One-Shot trigger rate, and `LIMIT vs MARKET` breakdown.
- Shaded cumulative curve (`Net R` / `Net USDT` toggle) with per-point `exit_reason` coloring (`TP` / `BE` / `SL` / `MANUAL`).
- Dynamic **By Symbol** Net R attribution bars and `TP / BE / SL / MANUAL` outcome composition.
