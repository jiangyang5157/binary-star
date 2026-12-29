# Structured Logging Design (`app.jsonl`)

> Synced: **2026-12-30** · Code: `src/utils/run_log.py`, `scripts/log_query.py`, `src/dashboard/static/dashboard.js` (`initLogs`).

## 1. Storage & Guarantees

- **File**: `data/live_fut_15m/logs/app.jsonl` (gitignored, JSONL append-only, auto-rotates at **10 MB × 10 backups**).
- **Diagnostics only**: Logs are never the source of truth for positions or PnL (`execution/ledger.jsonl` and Binance Cross Margin are). Logging failures never interrupt trading.
- **Quiet polling**: Routine 2xx dashboard GET polls are suppressed to keep log volume clean and readable.
- **Timestamp convention**: `ts` is log write time (UTC ISO); business bar/event times use `cutoff_ms`, `decision_ts`, `event_ts`, or `exit_ts`.

## 2. Correlation Keys

| Key | Source | Purpose |
|---|---|---|
| `run_id` | Live session / stage run | Groups all events for one loop session (`live_...` / `paper_...`) |
| `flow_id` / `request_id` | Dashboard middleware (`X-Request-ID`) | Correlates a UI action with downstream backend events |
| `execution_ref` | `ExecutionRunner` (`ex_...`) | Tracks full trade lifecycle: `order_submitted → fill → protect → partial_exit → exit → actual_audit` |
| `decision_ref` | LLM strategy run (`llm_strategy_run:<id>`) | Links LLM decision, Hard Guard result, execution, and audit |
| `symbol` | Caller | Per-symbol filtering (used by `/live` `logs ↗` deep-links) |

## 3. Active Components

| Component | Key Events |
|---|---|
| `history` | `start` / `done` / `warn` / `error` (klines & futures derived sync) |
| `observation` | `start` / `done` / `skipped` / `error` |
| `forecast` | TimesFM warm-worker refresh, idle exit, fallback/error |
| `llm_strategy` | `cycle_skipped` (gate/cooldown/open_position), `light_gate_hit`, `llm_call`, failover, `hard_guard`, `forecast_refresh_error` |
| `live` | `session_start` / `session_stop`, `decision_cycle_done` / `error` |
| `risk` | `account_equity` / `equity_error` (fail-closed: never opens new positions when equity fetch fails) |
| `execution` | `reconcile`, `order_submitted`, `fill`, `protect`, `partial_exit` (One-Shot +1R), `exit`, `order_cancelled`, `pending_replaced`, `decision_skipped`, `order_skipped`, `error` |
| `execution_outcome_audit` / `llm_outcome_audit` | `start` / `done` / `actual` / `outcome` / `error` |
| `email` | Async ENTER / lifecycle / digest SMTP send & error |
| `dashboard` / `server` | Startup, mutating actions, errors, `client_error` |

## 4. Querying Logs

- **Dashboard `/logs`**: defaults to the **last 1 hour** window (`limit=20000`), supports Level / Symbol / Component / Search filters, client-side pagination (`50 / 100 / 250`), optional 10s auto-refresh toggle, and URL deep-link prefill (`/logs?symbol=BTCUSDT` or `&q=<run_id>`, linked directly from `/live` Config `logs ↗`).
- **CLI**: `python3 scripts/log_query.py --symbol BTCUSDT --level warn --json` (or `--flow <id>` / `--run <id>`).
- **Security**: Secrets (`BINANCE_API_*`, `*_API_KEY`, `SMTP_PASS`) are never written to logs.
