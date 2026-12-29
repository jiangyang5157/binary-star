# Implementation Progress — 2026-12-29

> Current verified snapshot on branch `exp`: **453 tests passed** (`./scripts/check.sh`: `pyflakes` + full `src/` `mypy` + `node --check` + `config_validate.py` + `pytest` incl. 8-page desktop/`375px` mobile Chrome CDP smoke test).
> Code hygiene: **0 files ≥ 1,000 LOC** across `src/**/*.py` and `src/dashboard/static/*.js`.
> Workflow map: [notes/current-workflows.md](notes/current-workflows.md) · Index: [README.md](README.md).

---

## Status at a Glance

| Area | Status | What exists now |
|---|---|---|
| **Step1 Data / History** | Implemented | Canonical root `data/live_fut_15m/`, profile `15m_1h_m15`, 15m/1h klines + 5 paginated futures derived streams; per-symbol thread+flock lock, O(1) tail-append & tail-seek I/O, incremental `(mtime_ns, size)` JSON dir cache (`src/store/io.py`) |
| **Step2 Observation** | Implemented & Hardened | Strategy-agnostic 8-slice observation (VP, prior-day levels, regime, positioning, swept liquidation clusters, gap-safe cross-asset peers, quality); strict zero-lookahead, O(log N) `bisect` cache, validated config |
| **Step2F TimesFM 3.0** | Implemented & Hardened | 4 dynamic 1h target templates (`log_range24/72`, `log_rv24/72`) synthesized for every instrument in `config/instruments.yaml`; deadlock-free binary-IPC persistent warm worker (`warm_worker.py`, 10m idle auto-exit, one-shot fallback) serialized via `forecast_lock` |
| **Step3 / Step4 Legacy** | **Retired & Removed** | Old `observation_read` and 16 deterministic Python rule strategies (`src/pipeline/strategy_decision/`, `config/strategies/`, `config/strategy_decision.yaml`) removed; preserved in Git history |
| **LLM Strategy Engine** | Implemented & Hardened | Gemini native adapter (`gemini-flash-lite-latest`, `responseSchema`, thinking high, 16k tokens, 429 fail-fast, 5xx/timeout retry) + stateless per-call DeepSeek failover; symmetric LONG/SHORT & `mixed/conflict` restraint prompt (`llm_strategy_v1.md`, hot-reloaded with `prompt_hash`); YAML-validated `light_gate` & `hard_guard` |
| **Execution Core** | Implemented & Hardened | Modular `ExecutionRunner` + `runner_reconcile` + `one_shot_manager` + `BinanceMarginBroker` (`binance_orders.py`, `stablecoin_fx.py`, `exit_classifier.py`) + `PaperBroker` + cached `ExecutionLedger` + pre-fill TP invalidation (`cancel_pending_on_tp_hit`) |
| **One-Shot ExitPolicy v2** | Live-Verified | 15s fast-heartbeat `OneShotPartialBePolicy` (`config/execution.yaml`): at `+1.0R`, closes 70% at market, moves SL to `+0.15R` BE, sets runner TP to `max(orig_tp, 2.0R)` — **verified live on SHORT Canary (`XAUTUSDT`, `+$3.77`, zero dust)** and ranked #1 in 0-token offline replay |
| **USD-Stablecoin Mapping** | **Live (`BTCFDUSD`)** | `BTCUSDT` actively routed to `BTCFDUSD` (`maker_fee_rate: 0.0`, `taker_fee_rate: 0.00075`, fail-closed `0.5%` depeg breaker) while signals & audits stay on `BTCUSDT` |
| **Live / Paper Live** | Running (3 active core) | Per-symbol `LiveLoop` + `live_registry` + `live_snapshot` (read-only `pipeline_trace` & `one_shot`); per-symbol `Enable/Disable` toggle (`live_presets.json`), simplified `Save / Start All / Stop All` batch controls |
| **Manual Margin CLI & Tools** | Implemented | Shared `src/execution/manual_margin.py` powering `scripts/manual_margin_order.py` (`status`/`otoco`/`oco`/`cancel`/`close`, dry-run default) and `/tools` explicit-confirm OTOCO |
| **Outcome Audits & Evolution** | Implemented | Unified `src/audit/store.py` (actual `execution_outcome_audit` + auto-synced counterfactual `llm_outcome_audit` with MFE/MAE & attribution); v2 Evolution Layer (`src/evolution/`, `scripts/evolution_run.py`, `scripts/evolution_apply.py`) |
| **Dashboard v2** | Modernized (8 views) | Modular FastAPI routes (`dashboard.py`, `analytics_routes.py`, `live_routes.py`, `tools.py`) and 6 modular JS files (`dash_core.js`, `dash_overview.js`, `dash_views.js`, `dash_analytics.js`, `dash_live.js`, `dashboard.js`): Live Neural Flow `/overview` HUD, animated `.strat-pipe` & risk/reward price lanes on `/live`, bidirectional `/audits ↔ /decisions` links, `live_loop`-isolated `LLM Audit` on `/performance` |
| **Notifications & Ops** | Implemented | Split `order_email.py` + `order_email_html.py`, full lifecycle alerts (`trade_lifecycle_email.py`), macOS `launchd` daily health digest (08:30) & weekly 180d safe GC (Sun 04:00), quiet 10-file JSONL log rotation |

---

## Active Live Universe (`config/instruments.yaml`)

5 symbols registered; **3 uncorrelated core symbols active in Live** (`cap=$1,000`, `risk=1.0%`, `1h` macro boundary + `15s` One-Shot heartbeat), with `ETHUSDT` & `SOLUSDT` disabled via UI toggle (preserving historical audits):

- **Active**: `BTCUSDT` *(exec: `BTCFDUSD`, 0% Maker)* · `XAUTUSDT` · `ZECUSDT`
- **Disabled (UI toggle)**: `ETHUSDT` · `SOLUSDT`

Adding a new symbol requires only adding its entry to `config/instruments.yaml` (TimesFM 1h targets, Dashboard universe, and Live cards adapt automatically).

---

## Open Items (see `TODO.md`)

1. **10-day 3-symbol Live review (`BTCFDUSD`, `XAUTUSDT`, `ZECUSDT`)**: evaluate post-fix LONG/SHORT balance, HOLD rate, LIMIT fill rate, Net R, `fee_r`, MFE/MAE, run offline 3-way A/B (`24k + Flash-Lite` vs `4k + Flash-Lite` vs `4k + Flash/Pro` + TimesFM ablation), and run the first `scripts/evolution_run.py` cycle.
2. **`[P1-1b]` Margin borrow interest accounting (Deferred / Low Priority)**: ~`$0.02–$0.14` (`< 0.02R`) on short intraday holds; revisit only if switching to multi-day swings.
