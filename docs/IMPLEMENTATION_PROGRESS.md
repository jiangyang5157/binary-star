# Implementation Progress — 2026-12-27

> Current verified snapshot on branch `exp`: **436 unit tests passed** (`pytest -q`),
> `scripts/config_validate.py` **0 errors / 0 warnings**, all JS modules pass `node --check`.
> Workflow map: [notes/current-workflows.md](notes/current-workflows.md) · Index: [README.md](README.md).

---

## Status at a Glance

| Area | Status | What exists now |
|---|---|---|
| **Step1 Data / History** | Implemented | Canonical root `data/live_fut_15m/`, profile `15m_1h_m15`, 15m/1h klines + 5 paginated futures derived streams; per-symbol thread+flock lock, O(1) tail-append & tail-seek I/O, OHLC/derived sanity validation, fail-loud klines & clean session lifecycle |
| **Step2 Observation** | Implemented & Hardened | Strategy-agnostic 8-slice observation (VP, prior-day levels, regime, positioning, swept liquidation clusters, gap-safe cross-asset peers, quality); strict zero-lookahead, O(log N) `bisect` cache, validated config |
| **Step2F TimesFM 3.0** | Implemented & Hardened | 4 dynamic 1h target templates (`log_range24/72`, `log_rv24/72`) synthesized for every instrument in `config/instruments.yaml`; deadlock-free binary-IPC persistent warm worker (`warm_worker.py`, 10m idle auto-exit, one-shot fallback) serialized via `forecast_lock` |
| **Step3 / Step4 Legacy** | **Retired & Removed** | Old `observation_read` and 16 deterministic Python rule strategies (`src/pipeline/strategy_decision/`, `config/strategies/`, `config/strategy_decision.yaml`) removed; preserved in Git history |
| **LLM Strategy Engine** | Implemented & Hardened | Gemini native adapter (`gemini-flash-lite-latest`, `responseSchema`, thinking high, 16k tokens, 429 fail-fast, 5xx/timeout retry) + DeepSeek preset; compact prompt projection; `HOLD` / `LIMIT` / `MARKET`; strict YAML-validated `light_gate` (all breakout variants, exec-anchored cooldown) & `hard_guard` (`rr_gross`, `rr_net`, `fee_r`, distance caps, MARKET TTL, Decimal sizing + `MIN_NOTIONAL`) |
| **Execution Core** | Implemented & Hardened | Modular `ExecutionRunner` + `runner_reconcile` (offline fill/close recovery) + `one_shot_manager` (ambiguous partial recovery + multi-fallback OCO) + `BinanceMarginBroker` (`-1007`/`-1001` recovery, stop-type 90% OCO check, fee-dust & limit-cancel handling) + `PaperBroker` (compounded equity + actual audit) + cached `ExecutionLedger` |
| **One-Shot ExitPolicy v2** | Implemented & Live | 15s fast-heartbeat `OneShotPartialBePolicy` (`config/execution.yaml`): at `+1.0R`, closes 70% at market, moves SL to `+0.15R` BE, sets runner TP to `max(orig_tp, 2.0R)` with multi-layer OCO/emergency fallback |
| **USD-Stablecoin Mapping** | Implemented (USDT active) | Optional per-symbol `execution_symbol` (`USDT` / `FDUSD` / `USDC`), `maker_fee_rate`, symmetric FX bridge, and 0.5% depeg circuit breaker; all 5 live symbols stay on `USDT` by default |
| **Live / Paper Live** | Running (5 symbols) | Per-symbol `LiveLoop` + `live_registry` + `live_snapshot` with non-blocking `async_cycle`; named multi-presets (`live_presets/v2`) + `Start All / Stop All` batch controls |
| **Manual Margin CLI & Tools** | Implemented | Shared `src/execution/manual_margin.py` powering `scripts/manual_margin_order.py` (`status`/`otoco`/`oco`/`cancel`/`close`, dry-run default) and `/tools` explicit-confirm OTOCO |
| **Outcome Audits** | Implemented | Unified `src/audit/store.py` (logical-key dedup + filled/`no_fill` split): actual `execution_outcome_audit` (Live + Paper, One-Shot timeline + actual `no_fill` fill-rate tracking) & auto-synced counterfactual `llm_outcome_audit` (maker/taker fees, MFE/MAE, attribution) |
| **Dashboard v2** | Implemented | Modular FastAPI routes (`dashboard.py`, `analytics_routes.py`, `live_routes.py`, `tools.py`) and 5 modular JS files (`dash_core.js`, `dash_views.js`, `dash_analytics.js`, `dash_live.js`, `dashboard.js`) |
| **Notifications & Logging** | Implemented | Gmail HTML + text order-intent alerts; structured `data/logs/app.jsonl` with 10-file rotation and quiet 2xx polling |

---

## Active Live Universe (`config/instruments.yaml`)

All 5 symbols run the unified LLM Live workflow (`USDT` execution pairs, unified `cap=$1,000`, `risk=1.0%`, `1h` macro boundary + `15s` One-Shot heartbeat):

`BTCUSDT` · `ETHUSDT` · `SOLUSDT` · `XAUTUSDT` · `ZECUSDT`

Adding a new symbol requires only adding its entry to `config/instruments.yaml` (TimesFM 1h targets, Dashboard universe, and Live presets adapt automatically).

---

## Open Post-10-Day Items (see `TODO.md`)

1. **10-day 5-symbol Live review**: evaluate HOLD rate, LIMIT vs MARKET fill rate, win rate, net R, `fee_r`, MFE/MAE, `valid_for_hours` distribution, per-symbol `cap_usdt` weights, and whether to toggle zero-maker `FDUSD` execution pairs.
2. **Real-money SHORT Canary**: verify live Cross Margin SHORT borrow → One-Shot 70% partial repay → remaining 30% BE OCO full close end-to-end (LONG LIMIT → fill → OCO already verified live).
3. **Optional Engineering Follow-Ups**: Playwright browser E2E smoke tests; `[P1-1b]` margin borrow interest accounting (deferred as low-impact for 1h holding periods).
