# TODO — BinaryStar（2027-01-01 Standardized）

> **Snapshot**: release `v27.1.1` · branches `develop` / `main` · **528 tests passed** (`./scripts/check.sh`: `pyflakes` + full `src/` `mypy` + `node --check` + `config_validate.py` + `pytest` incl. 8-page Chrome CDP smoke test) · **0 files ≥ 1,000 LOC** · full 9-stage pipeline hardened + Pure-LLM zero legacy glue + native multi-timeframe `config/timeframes/<profile>/` inheritance (`15m_1h` & `1h_4h`) + Form A cross-process dynamic symbol lease (`symbol_lease.py`) & optional Workspace peer badges.
> **Live status**: 3-symbol uncorrelated Real Live LLM core (`XAUTUSDT`, `BTCUSDT` direct USDT Margin, `ZECUSDT`; `ETHUSDT` & `SOLUSDT` disabled via UI toggle; unified `cap=$1000`, `risk=1.0%`) via `gemini-flash-lite-latest` (unified `llm_strategy_v3` · `decision_posture: balanced` + `payload_profile: compact_b` + `min_rr_net: 1.15`) + One-Shot ExitPolicy v2 + adaptive `15s idle / 5s active` heartbeat.
> **Docs**: [`docs/IMPLEMENTATION_PROGRESS.md`](docs/IMPLEMENTATION_PROGRESS.md) · [`docs/notes/current-workflows.md`](docs/notes/current-workflows.md) · [`docs/README.md`](docs/README.md).

---

## P0 — Critical Bugs (Audit 2026-12-25 — All 9 Fixed)

- [x] **[P0-1]** `BinanceMarginBroker._poll()` now passes signed `net_qty` (and verifies fill direction matches `p["side"]`) into `get_avg_entry_price()`.
- [x] **[P0-2]** `BinanceMarginClient.get_avg_entry_price()` pagination rewritten to walk backward via `endTime = min_time - 1` with `trade["id"]` dedup and `max_pages = 5`.
- [x] **[P0-3]** `BinanceMarginBroker` applies configured `net_qty_tolerance` consistently so Cross Margin dust & accrued SHORT interest never lock exit detection.
- [x] **[P0-4]** Deterministic `newClientOrderId` (`make_client_order_id(execution_ref)`) + `AmbiguousOrderError` handling preserves ledger `submitted` state on timeouts so `_adopt_submitted_position()` / `reconcile()` recovers instead of leaving naked orphans.
- [x] **[P0-5]** `place_oco_order()` and `execute_market_close()` reuse `floor_qty` from `src/execution/manual_margin.py` on `SELL` exits and enforce `qty >= min_order_qty`.
- [x] **[P0-6]** `fill_ts` derived from Binance server time (`transactTime` / opening trade `time` / order `updateTime`) with `CLOCK_SKEW_MS = 5000` + `entry_last_trade_id` exit matching.
- [x] **[P0-7]** Hard-rejected `live_loop*` runs in `build_live_view()`, `submit_otoco_order()`, `POST /api/tools/llm-strategy/submit-live`, `GET /api/tools/llm-strategy/latest`, and `llm_strategy.js`; `otoco_submit.py` now reuses `manual_margin` helpers (zero duplication).
- [x] **[P0-8]** Automated LLM `LIMIT` orders now set `entry_ref = limit_price` in `live_decision.py` and `preview_sizing()` prefers `limit_price` for `limit` orders (aligned with `LiveLoop._open_risk()`).
- [x] **[P0-9]** `window_at()` enforces exact micro/macro bar freshness; `LLMLiveCycle` refreshes `cross_assets` peers, passes `expected_cutoff_ms`, and verifies `decision_as_of_ms == cutoff_ms` before arming cooldown.

---

## P1 — High-Priority Bugs (Audit 2026-12-25 — All 18 Fixed)

- [x] **[P1-1]** Live exit fee now sums both entry + exit fills and converts `commission` to USDT using `commissionAsset` (`USDT`, base asset `price`, `BNB` ticker). *(Hourly margin borrow interest is intentionally out of scope: ~$0.02–$0.14 `< 0.02R` on intraday holds does not justify added exchange-accounting complexity.)*
- [x] **[P1-2]** Live `MARKET` orders check live ticker inside `(sl, tp)` in `preflight_order()` and immediately poll fill + `_protect_open()` right after submission.
- [x] **[P1-3]** Real Live `LIMIT` expiry anchored to cutoff (`view.ts + bar_ms`) so 1h limits get the full 60 minutes.
- [x] **[P1-4]** `cancel_all_symbol_orders()` no longer clears `broker._pending` prematurely; cleared only after `get_position() is None`.
- [x] **[P1-5]** `has_active_exit_orders()` compares against floored executable lot qty (with lot-step/tolerance margin) and emergency close cancels open orders before `execute_market_close()`.
- [x] **[P1-6]** `LiveLoop._run()` cancels pending orders in `finally:` on stop; FastAPI `_lifespan` gracefully stops both `live_status()` and `paper_status()` loops under all launch modes.
- [x] **[P1-7]** Released global `_LOCK` during `reconcile()` / initial `tick()`; unified cross-process `forecast_lock` (`fcntl.flock`) across `live_decision.py` & `tools.py`; `ondemand.py` checks snapshots before loading TimesFM weights; `LLMLiveCycle` bounds per-cutoff retries.
- [x] **[P1-8]** Partial `LIMIT` fill cancels remainder FIRST, re-fetches final `net_qty` and avg entry, and reports `qty_sum` from closing trades on exit.
- [x] **[P1-9]** Paper Live `_paper_tick()` replays all unseen closed bars chronologically before `cycle_fn` checks `has_open_position_fn()` and populates `last_mark_price` for pending limit orders.
- [x] **[P1-10]** `_refresh_forecast_subprocess` sets `env["DATA_ROOT"] = str(data_root_for(cfg))`.
- [x] **[P1-11]** Normalized YAML `thinking: false`, added Gemini 3 `thinkingLevel: "MINIMAL"` disable path, and forwarded `thinking_budget`, `thinking_level`, `retry_503_delay_seconds`.
- [x] **[P1-12]** `higher_timeframe` resampling drops partial buckets (`count == multiplier`), rolling-anchors buckets to `cutoff_ms`, and exposes `last_bar_close_ms`.
- [x] **[P1-13]** Optimized `LLMDecisionSource.latest()` / added `latest_selected()` with newest-first filename scan + mtime cache; isolated Paper vs Real Live via `transport.mode`; fixed fractional `cooldown_hours`.
- [x] **[P1-14]** Silenced noisy 2xx polling GETs (`/api/live`, `/api/live/preflight`, `/api/audits`, `/api/meta`, `/api/bindings`) from `app.jsonl`, removed routine `preflight` action logs, and expanded `run_log.py` rotation to 10 backups.
- [x] **[P1-15]** Rendered LLM `MARKET` orders properly in `/decisions` Detail and `/tools` (instead of `"HOLD — no LLM order."`).
- [x] **[P1-16]** Order-intent emails (HTML + text) now use effective entry (`limit_price` for `limit`), compute accurate R:R, and display `Order type`, `Limit price`, `Current price`, and `Pending timeout`.
- [x] **[P1-17]** Added `strategy_mode` to `/api/live/preflight` (LLM-aware + frontend cache); merged `_paper_live_actual_payloads()` into `_audit_map()`; preserved same-bar `LiveLoop` + manual LLM runs in `_all_decisions()`.
- [x] **[P1-18]** Fixed no-op `esc()` XSS in `forecast_chart.js` and replaced fragile `indexOf("<span")` bypass in `dashboard.js`.

---

## P2 — Polish, Edge Cases & Remaining Tech Debt

- [x] **Completed in 2026-12-25 P0/P1 sweep**:
  - `tools.js` `"[object Event]"` fix; safe non-JSON HTTP error parsing across `dashboard.js`/`llm_strategy.js`/`tools.js`.
  - `/logs` `#lg-window`, `document.hidden` + `inFlight` guards, slice-before-`esc()`; `pollLive()` `inFlight` guard; `"LLM live"` badge & `/data` + `/overview` LLM/Paper counts.
  - `run_id` regex validation (`^[A-Za-z0-9_-]{1,64}$`); `cycle_fn` bounded retries + exponential backoff; `BinanceFuturesClient` `ServerError` (5xx) retry/handling.
  - Rounded `tp`/`sl` stored in `_tracked`; `reconcile()` side-mismatch check (`status="side_mismatch"`).
  - `eval_offline.py` `MARKET` denominator + Gemini `cached_tokens`/`thoughts_tokens`; `include_forecast=False` without TimesFM files; per-kind derived freshness in `history.py`; `< 1200` 60d backfill in `ondemand.py`.
- [x] **Completed in 2026-12-26 Wave 2 execution hardening**:
  - `binance_broker.py` / `execution_runner.py`: poll `get_margin_order()` when a pending `MARKET` order stays `net == 0` across 2 polls and clear expired/cancelled/rejected orders cleanly.
  - `live_loop.py`: added non-blocking `async_cycle` worker thread in `start_live()` so 15s fill/OCO/One-Shot heartbeat never stalls behind TimesFM/LLM cycles.
- [x] **Completed in 2026-12-27 Full-Pipeline Bottom-Up Hardening (Phases 1–5)**:
  - **Step 2 Observation & Indicators**: exact rolling MAD in `cci`, rightmost plateau pivots, flat-bar neutral oscillators, fixed CHoCH `ms_bias`, fixed VP resistance polarity & dict/object reader, OI expansion carry-forward & suffix sweep in liquidation estimates, gap-safe cross-asset returns, O(log N) `bisect` `HistoryCache`, non-destructive `--force`, active `validate_observation_config()`.
  - **Step 2F TimesFM Forecast**: stderr drain thread + unbuffered binary `os.read` IPC in `warm_worker.py` (zero pipe deadlock), fixed GARCH(1,1) unconditional variance formula, TOCTOU dummy-write fix, bounded `target_series` slice, tail-seek `ondemand.py`, timestamp contiguity checks in evaluation.
  - **Step 3c Hard Guard & Sizing**: `Decimal ROUND_DOWN` `floor_decimal_qty`, slippage-inclusive `effective_risk_per_unit`, maker+taker vs 2×taker parity, fail-closed `cap_usdt <= 0` & exchange `MIN_NOTIONAL` (`$5.0`), `min_rr_net=0.85`, stop/limit distance sanity caps, MARKET staleness TTL (`300s`), HOLD structural check, strict YAML validation, telemetry confidence sanitization.
  - **Step 3a Light Gate & Step 3b LLM Engine**: `fresh_macro_breakout` recognizes `bos`/`choch`/`donchian_break`, directional `positioning_extreme`, compact `build_llm_prompt_payload` (zero SHA/UI/false-flag bloat), Gemini `responseSchema` + 5xx/Timeout transient retries, markdown fence stripping & `MAX_TOKENS` non-cached handling, execution-anchored post-order cooldown, complete cooldown gate-event telemetry, live retryable cutoff recovery, aligned prompt docs.
  - **Step 4 Execution Core & LiveLoop**: thread-safe cached `has_open_position_fn` (zero cross-thread HTTP), `ExecutionLedger` mtime cache, `-1007`/`-1001` & partial-close `AmbiguousOrderError` resolution, 90% + `STOP_LOSS` order-type `has_active_exit_orders`, buffered `stop_limit` preflight, fee-dust & resting-LIMIT cancel detection, offline `FILLED`+`CLOSED` reconcile recovery, `LiveLoop` transient equity resilience + Paper Live equity compounding & audit parity + stopped unresolved auto-unblock.
- [x] **Completed in 2026-12-27 Engineering Polish Sweep**:
  - **Email UX/UI Redesign & Full Lifecycle Alerts**: redesigned `src/notifications/order_email.py` (600px mobile-first inline-CSS with R-multiple rail, One-Shot v2 card, Light Gate/4h HTF/Regime/TimesFM context, hidden preheader) + added `src/notifications/trade_lifecycle_email.py` (`FILLED`, `ONE-SHOT +1R`, `CLOSED` with 2-leg breakdown) gated by `ExecutionRunner(notify_lifecycle=True)` in `LiveLoop`.
  - **Per-Call Stateless LLM Provider Fallback**: added `fallback` (`gemini -> deepseek-flash`) in `config/llm_strategy.yaml`, `client.py`, `runner.py`, and `config_validate.py`; every bar still tries primary Gemini first and only fails over on transient 5xx/timeout/429 errors when `DEEPSEEK_API_KEY` is configured.
  - **Pure-LLM Zero Legacy Glue**: removed all remaining `portfolio_decision` / `strategy_decision` glue across `src/dashboard/`, `src/execution/decision_sources.py`, `src/execution/paper_replay.py`, `src/store/`, and stale `.pyc` files.
  - **One-Command Quality Gate**: added `scripts/check.sh` (`pyflakes` + `mypy` 11 core contracts + `node --check` + `config_validate.py` + `pytest -q`, 446 passed).
  - **Pre-Fill TP Invalidation (`cancel_pending_on_tp_hit: true`)**: automatically cancels unfilled `LIMIT` entries across Real Live, Paper Live, and counterfactual `bar_simulator` if price reaches `take_profit` before filling (with deep-pullback guard so `tp < ref` bounce orders never self-cancel).
  - **Modular `live_decision.py` Decomposition**: extracted `src/pipeline/llm_strategy/decision_source.py` (`LLMDecisionSource`) and `src/pipeline/llm_strategy/cooldown.py` (`evaluate_pre_gate_cooldown`), trimming `live_decision.py` from 833 → 340 lines with full re-export compatibility.
  - **Automated Ops Suite (macOS `launchd`)**: added `src/notifications/ops_digest_email.py`, `scripts/ops_daily_digest.py` (daily 08:30 health/PnL/disk/error digest email), `scripts/ops_weekly_gc.py` (weekly Sunday 04:00 180d safe GC + email), and `scripts/ops_schedule.py` (`install`/`status`/`uninstall`).
  - **Full `src/` `mypy` Static Type Gate**: expanded `scripts/check.sh` `[2/5]` from 11 core files to full `mypy --ignore-missing-imports src/` (0 errors across all modules in `src/`).
  - **Headless Chrome Dashboard E2E Smoke Test**: added `tests/unit/test_dashboard_browser_smoke.py` driving headless Chrome via stdlib CDP across all 8 Dashboard routes (`/overview`, `/live`, `/decisions`, `/audits`, `/performance`, `/data`, `/logs`, `/tools`) against isolated `DATA_ROOT=tmp_path`, asserting zero JS exceptions, zero `console.error`s, zero `Load failed:` banners, `/decisions` `LLM Live`/`LLM Single Run` source options, and single `All` option on `/logs`.

---

## Roadmap & Ideas (Post-11-Day Forward Test)

### 1. Mobile / Voice-Assisted Manual Margin CLI
- [x] Built shared `src/execution/manual_margin.py` + `scripts/manual_margin_order.py` (`status`, `otoco`, `oco`, `cancel`, `close`, default `--dry-run`, explicit `--execute`) + unit tests (`test_manual_margin.py`).

### 2. Legacy Step4 Python Strategy Retirement Plan (Completed 2026-12-26 Wave 1)
- [x] **Phase 1 — Extract zero-Step4 shared primitives**:
  - Moved `cost_model(symbol)` into `src/execution/audit_params.py` and `simulate_selected()` (with One-Shot ExitPolicy support) into `src/execution/bar_simulator.py`; repointed active execution/audit/LLM/dashboard callers.
- [x] **Phase 2 — Decouple Symbol Universe & Bindings**:
  - Driven `_symbols()` / `_bindings()` in `src/dashboard/api/dashboard.py` purely from `config/instruments.yaml` + `forecast.view.supported_symbols()` + LLM/ExitPolicy configs (zero dependency on `config/strategy_decision.yaml`).
  - Updated `scripts/config_validate.py` to validate LLM strategy, Light Gate, One-Shot ExitPolicy, instruments, observation, and forecast specs.
- [x] **Phase 3 — Retire Step4 Execution & Dashboard UI**:
  - Flipped `LiveLoop` / `start_live` / `start_paper_live` default `strategy_mode` to `"llm"`; removed `Python Rules` selector from `/live`, replaced `/performance` default with `Actual — Live`, and rebuilt `/data` & `/audits` for LLM-first workflows (legacy read-only artifact loaders preserved for historical files).

### 3. Active Prioritized Roadmap (2026-12-31 Strategy, LLM & Prompt Audit)

#### P0 — Immediate Engineering Fixes (Zero Overfitting Risk)
- [x] **[P0-1] Calibrate `sl_slippage_buffer` in `config/instruments.yaml`**: lowered `ZECUSDT` (`4.0 → 1.0`, ~0.11% of price, previously 0.47% / 23× BTC distorting sizing by -23% and R accounting) and `SOLUSDT` (`0.1 → 0.05`, ~0.08% of price).
- [x] **[P0-3] Sync `TODO.md` & `docs/IMPLEMENTATION_PROGRESS.md`**: updated branch (`develop`/`main`), test count, adaptive `15s/5s` heartbeat, Dec 30–31 Dashboard HUD / Telemetry / Obsidian Email upgrades, and consolidated P0/P1/P2 roadmap.
- [x] **[P0-2] LLM Prompt Payload Slimming (`payload_profile`: `full` / `compact_a` / `compact_b` in `src/pipeline/llm_strategy/input.py`)**:
  - Full untouched canonical `LLMStrategyInput` always persists on disk; wire projection supports `full` (legacy), `compact_a` (100% lossless dedup + 2D bar rows), and `compact_b` (orthogonal high-SNR slimming + price-unit TimesFM `p10/p50/p90_span`, cutting median prompt tokens `22.1K → 12.9K`, `-41.7%`).
  - Controlled 5-arm A/B on 59 identical snapshots (`BTC 25 + XAUT 20 + ZEC 14`, 295/295 `ok`) proved `compact_b` swept lossless `compact_a` 3-0 across all symbols (`+2.75R` vs `-1.73R` One-Shot; `+3.40R` vs `-5.46R` Pure TP/SL).

#### P1 — Offline A/B Validated Strategy & Prompt Upgrades (Promoted to Live)
- [x] **[P1-1] `config/prompts/llm_strategy_v2.md` + `payload_profile: compact_b` Promoted to Live**:
  - Eliminated example JSON anchoring (`24h`/`0.65`), fixed Dec 29 94%-HOLD paralysis while preserving `long`/`short` symmetry (`13L/16S`, both positive) and `conflict` restraint, achieved `100%` TimesFM `p50_span/p90_span` + One-Shot `+1.0R` verification on entries, and reduced `< 2.0 × micro ATR` noise stops from `47% → 0%`.
  - Flipped 59-snapshot One-Shot Net R from `-6.901R` (`v1_pre_full`, `35.7%` WR, `0 TP`) → **`+2.747R`** (`61.9%` WR, `PF 1.315`, `7 TP / 6 BE / 8 SL`, `+9.65R` lift).
- [x] **[P1-2] Tightened `hard_guard.min_rr_net` (`0.85 → 1.15`)**: 0-LLM replay improved or held flat across all 5 arms, lifting `v2 + compact_b` further to **`+3.280R` (`n=19, PF 1.427`)**.

#### P2 — Hold Steady Until 10-Day Live Sample (`n >= 20–30` Trades)
- [ ] **[P2-1] 10-day Live 3-symbol review (`XAUTUSDT`, `BTCUSDT`, `ZECUSDT`) & first `scripts/evolution_run.py` cycle**:
  - Analyze actual HOLD rate, LONG vs SHORT balance, LIMIT vs MARKET fill rate, win rate, Net R, `fee_r`, MFE/MAE distribution, `valid_for_hours` distribution.
  - **Keep `one_shot_exit` (`70% @ +1.0R + BE +0.15R + max(orig_tp, 2.0R)`) UNCHANGED until `n >= 20–30` live trades**: `70%@1R` ranked #1 across 60d Gemini Flash (`exit_study_v2`: `+0.80R` vs `50%@1R` `-0.65R` vs baseline `-8.31R`), 80-pt BTC DeepSeek (`+7.37R`), and 12/29 live replay. Re-evaluate only via 0-LLM counterfactual replay in `evolution_run.py`.
  - Keep 3 uncorrelated core symbols (`XAUT + BTC + ZEC`, direct `USDT` Margin) without global concurrency lock; only revisit correlated-crypto concurrent risk cap if `ETH`/`SOL` are re-enabled.
  - *2026-12-29 First-Principles Audit notes*:
    - **ExitPolicy vindicated**: 0-token replay on 14 resolved `live_loop` trades confirmed current `One-Shot 70% @ +1.0R + BE +0.15R` ranked #1 (`50%` win, `-3.24R` USDT / `-2.19R` 0%-Maker) vs Pure TP/SL (`-3.36R`), BE-Only (`-4.63R`), and `50% @ +1.2R` (`-5.97R`).
    - **Prompt long-bias fixed live (hot-reloaded via `prompt_hash`)**: balanced examples (`LIMIT long` + `MARKET short`) and added explicit symmetry & `mixed`/`conflict` restraint guidance.
- [ ] **[P2-2] Retire legacy `config/prompts/llm_strategy_v1.md` & `llm_strategy_v2.md` (post-10-day unified `v3` live validation)**:
  - Currently retained strictly as offline A/B baselines and zero-friction rollback safety nets (live uses unified `llm_strategy_v3.md` with `decision_posture: balanced` on `15m_1h` and `strict` on `1h_4h`).
  - Once unified `llm_strategy_v3.md` + `payload_profile: compact_b` passes the 10-day live review (`n >= 20–30`), delete `config/prompts/llm_strategy_v1.md` & `llm_strategy_v2.md` and update remaining fallback/test/doc references (`src/evolution/telemetry.py`, `tests/unit/test_llm_pipeline_p0_p1_fixes.py`, `docs/notes/design-llm-strategy-single-run.md`).
- [x] **[P2-3] Multi-Timeframe `1h/4h` Swing Standby Profile (`BTCUSDT + XAUTUSDT`)**:
  - Universal parameterization + native `config/timeframes/<profile>/` inheritance (`llm_strategy.yaml`, `execution.yaml`, `observation.yaml`) + de-biased Pure-LLM template `config/prompts/llm_strategy_v3.md` + TimesFM `range_96h` / `volatility_96h` complete.
  - 143-day 400-cutoff (`228 BTC + 172 XAUT`) offline validation locked **`50%@1.5R + BE +0.15R`** in `config/timeframes/1h_4h/execution.yaml` (both BTC `+2.09R` SEQ / DD `-2.98R` & XAUT `+1.51R` SEQ positive; `+1.0R` variants underperformed on 4h swings). Standby profile ready without touching `15m/1h` live.
- [x] **Live-only One-Shot Exit Management (`ExitPolicy` v2 — implemented in `config/execution.yaml -> one_shot_exit`)**:
  - Calibrated from 165-point 60d same-source Gemini Flash MFE study (`research/llm_eval/exit_study_v2/report.md`): **50% of baseline SL losers reached `≥ +1.0R` before reversing**; 15s one-shot 70% partial TP + BE `+0.15R` + `max(orig_tp, 2.0R)` flipped Net R from `-8.31R` → **`+0.80R`** (`+9.11R` swing) and cut Max DD by 68% (`8.31R → 2.69R`).
  - Runs on the **15-second fast heartbeat** (`LiveLoop` / `ExecutionRunner` only; never touches `/tools` manual OTOCO), persists `partial_exit` in `ExecutionLedger` for restart idempotency, falls back to pure breakeven if split `< min_order_qty` or `< $10`, and preserves multi-layer OCO/emergency-close fallbacks so no position is ever left naked.
- [x] **Real-money SHORT & edge-case Canary**: verified end-to-end on Binance Cross Margin (`XAUTUSDT` `ex_8b764fbf2bb50901`, 2026-12-29): SHORT LIMIT `0.277 @ 3599.40` → fill → OCO → 15s One-Shot `+1.0R` triggered @ `3573.69` (70% `0.193` partial repay + `0.084` re-armed OCO at `BE +0.15R = 3595.56`) → BE close & full repay with zero dust (`+$3.77` net / `+0.53R`; LONG LIMIT → fill → OCO also verified live on `SOLUSDT` 2026-12-25).
- [x] **USD-Stablecoin Execution Mapping (`USDT` data → optional `FDUSD` / `USDC` execution)**: implemented per-symbol `execution_symbol`, `maker_fee_rate`, `max_stablecoin_depeg_pct` in `config/instruments.yaml`, `split_symbol()` in `symbol_utils.py`, symmetric FX bridge + fail-closed `0.5%` depeg circuit breaker in `BinanceMarginBroker`, validation in `config_validate.py`, and display on `/data`. *(Capability retained in code; `BTCUSDT` currently executes directly on `USDT` after Binance Cross Margin FDUSD borrow pool `-3045` rejections.)*
- [x] **Totally-LLM v2 Evolution Layer (Implemented 2026-12-27 — Audit-Driven, 0-LLM A/B Verified, Human-Gated)**:
  - Built `src/evolution/` (`telemetry.py`, `path_metrics.py`, `analyzer.py`, `proposals.py`, `applier.py`, `report.py`) + CLIs `scripts/evolution_run.py` & `scripts/evolution_apply.py` + formal spec `docs/notes/design-evolution-layer.md`.
  - Enriched `bar_simulator.py`, `llm_outcome_audit.py`, `execution_outcome_audit.py`, `runner.py`, and `live_decision.py` with native `mfe_r` / `mae_r` / `time_to_mfe_bars` / `capture_ratio` / `entry_slippage_r`, `config_fingerprint` generation IDs, flat `attribution` tags, and permanent `gate_events.jsonl` telemetry.
  - Strictly read-only diagnostics with `n < 15 -> INSUFFICIENT_SAMPLE` guard, Actual vs Counterfactual execution-leak & manual-close accounting, 24h post-HOLD/gate-skip opportunity-cost check, 0-LLM historical replay A/B proposals for allowlisted YAML configs only (Prompt/code mutation hard-blocked via `PermissionError`), pre-change snapshots, and one-command `--rollback`.
  - **4-Layer North Star** (run first real evolution cycle after 10-day 5-symbol live data): **L1 Config/Gate/FDUSD** → **L2 Objective Context** → **L3 Exit/Execution** → **L4 Model Upgrades / Objective Track Record**.

### 4. Dashboard `/data`, `/audits` & `/performance` Modernization (Completed 2026-12-26 Wave 3–4)
- [x] **P0 — `/performance` & `/audits` Live-First Fixes**:
  - Switched `/performance` default Source to `Actual — Live` with segmented pills (`Live | Paper | Live+Paper | LLM Audit`) + time window pills (`7D | 30D | All`).
  - Replaced single-row `By release` with dynamic **By Symbol** horizontal Net R attribution bars (`n`, Net R bar, Net $, Win%).
  - Re-balanced KPI cards to a clean `4×2` (8 cards) grid with `TP / BE / SL / MANUAL` composition bar, **One-Shot trigger rate**, and `LIMIT vs MARKET` breakdown; updated equity-curve dot colors (`TP` green, `BE`/profit `MANUAL` teal, `SL` red).
  - Added `MANUAL` filter & `manual_n` to `/audits`; enriched `execution_outcome_audit` (Live + Paper) & `/audits` detail view with **One-Shot `partial_exit` two-leg timeline**, `order_type`, and real `fill_wait_bars`.
- [x] **P1 — `/data` (Data & Config) Full LLM Rebuild**:
  - Runtime Brain cards (Profile, LLM Engine, Light Gate + macro-bar cooldown, One-Shot ExitPolicy, Hard Guard), Instruments & Execution Specs table, and Pipeline & Artifact Health table (Raw Klines latest, Observations, TimesFM Forecast readiness/freshness, LLM Runs/Audits, Actual Audits/Ledger); removed legacy fake Step4 bindings.
- [x] **P2 — LLM Counterfactual Audit (`llm_outcome_audit`, incl. Single Run)**:
  - Added `src/stages/llm_outcome_audit.py` evaluating `llm_strategy_run` (`live_loop` + Tools `api` / `chat_manual` Single Runs) on 15m forward bars with active One-Shot ExitPolicy; wired into `/audits` `Run LLM Audit` button (single symbol or all symbols).

---

## Current Baseline (Implemented)

- [x] **Canonical data**: `data/live_15m_1h/`, profile `15m_1h`, 15m/1h grid; 5 symbols (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XAUTUSDT`, `ZECUSDT`) with 60d history + Step2 Observations + Step2F TimesFM forecasts.
- [x] **LLM Strategy Engine**: Gemini native adapter (`gemini-flash-lite-latest`, `temperature: 1.0`, `thinking: enabled/high`, `16384` tokens, 429 fail-fast, 503 single retry) + DeepSeek preset; `Default to HOLD` prompt supporting `HOLD` / `LIMIT` / `MARKET`; dynamic `round_trip_fee_pct` & cutoff-anchored `4×` higher-timeframe summary; profile-driven Light Gate (`enable_positioning_extreme: False`, macro-bar boundary & outcome-aware cooldown: `2×macro` after ORDER, `2×macro` after HOLD with fresh breakout/volume_surge bypass) + Hard Guard (`fee_r <= 0.25`).
- [x] **LLM Live Loop**: `LLMDecisionSource` + `LLMLiveCycle` with paper/live mode isolation, non-blocking `async_cycle` decoupling, pending `MARKET` exchange-inactive cleanup, safe unfilled pending-order replacement with post-cancel atomic re-check, 15s One-Shot ExitPolicy v2 (`70% @ +1.0R`, `BE +0.15R`, `max(orig_tp, 2.0R)`), Paper Live & Real Live Gmail alerts.
- [x] **Manual Margin CLI & Tools**: shared `manual_margin.py` core powering both `scripts/manual_margin_order.py` and `/tools` OTOCO submission (isolated from `live_loop`).
- [x] **Dashboard v2 (LLM-First)**: fully modernized `/data`, `/audits`, `/performance`, `/live` with dynamic `By Symbol` attribution, `llm_outcome_audit` (incl. Single Run), One-Shot two-leg timelines, and quiet 10-file log rotation.
- [x] **Architectural Elegance & Flexibility Polish (Completed 2026-12-26)**:
  1. **YAML Single Source of Truth**: moved `light_gate` & `hard_guard` configs into `config/llm_strategy.yaml` with validated loaders (`load_light_gate_config`, `load_hard_guard_config`) wired into LiveLoop, Hard Guard, `/api/data`, and `config_validate.py`.
  2. **Dynamic Forecast 1h Templates**: replaced 20 redundant per-symbol forecast YAMLs with 4 canonical 1h templates synthesized dynamically for any symbol in `config/instruments.yaml` (adding a new coin now needs only 1 edit in `instruments.yaml`).
  3. **Full Legacy Step4 & Research Archival/Removal**: relocated 48 historical BTC/XAUT TimesFM ablation YAMLs out of `config/` into `research/forecast_eval/specs/` (leaving `config/` with 15 strictly active files) and cleanly removed retired Step4 Python rules (`src/pipeline/strategy_decision/`, `src/pipeline/overrides.py`, `src/stages/strategy_decision.py`, `src/stages/portfolio_outcome_audit.py`, `config/strategies/`, `config/strategy_decision.yaml`, 8 legacy Step4 scripts, and 8 Step4-only test files).
  4. **Deep God-Module Decomposition (Zero 1,000-Line Files Remaining)**:
     - `src/dashboard/api/dashboard.py` (1,097 → 233 lines) split with acyclic `common.py` (305), `analytics_routes.py` (411) & `live_routes.py` (435).
     - `src/execution/binance_broker.py` (1,188 → 794 lines) split with `stablecoin_fx.py`, `exit_classifier.py`, `binance_orders.py`.
     - `src/execution/execution_runner.py` (1,141 → 609 lines) split with `one_shot_manager.py`, `runner_reconcile.py`.
     - `src/execution/live_loop.py` (1,164 → 663 lines) split with `live_snapshot.py`, `live_registry.py`.
     - `src/dashboard/static/dashboard.js` (1,186 → 145 lines) split into 5 page-scoped JS modules (`dash_core.js`, `dash_views.js`, `dash_analytics.js`, `dash_live.js`, `dashboard.js`).
  5. **TimesFM Warm Worker, Named Multi-Presets & Safe Data GC**: added lazy persistent `.venv-forecast` warm worker (`src/pipeline/forecast/warm_worker.py`, 10-min idle auto-exit + automatic one-shot fallback), `live_presets/v2` named multi-presets + explicit-confirmation `Start All` / `Stop All`, and `scripts/data_gc.py` (safe `--dry-run` default retention & orphan forecast cache GC).
- [x] **Dec 30–31 Dashboard HUD, Telemetry & Ops Polish**:
  - **Adaptive Heartbeat Cadence**: `config/execution.yaml -> heartbeat` (`idle_tick_seconds: 15.0`, `active_tick_seconds: 5.0`) validated in `config_validate.py` and surfaced live across `/overview`, `/live`, and `/data`.
  - **Real-Time Stage & Cooldown Telemetry**: `LLMLiveCycle` emits granular `active_stage` (`feed` | `gate` | `forecast` | `llm`) read live in `LiveLoop.status()` and cleared before background `_sync_counterfactual_audit()` sweeps; `live_snapshot.py` exposes active `cooldown` (`HOLD CD` / `ORDER CD`), `live_routes.py` exposes dynamic `timeframe` & `light_gate` thresholds.
  - **Overview & Live HUD Modernization**: extracted `dash_overview_fx.js` (orbital starfield, photonic pipeline, real-proportion Precision Telemetry Rails, Light Gate ATR% energy rail on flat pods, rounded-join polyline `RUNNING CURVE` with single-row mobile symbol switcher pills); unified `/live` Precision Telemetry Rail anchored on `orig_sl → TP`, streamlined 6-node pipeline (`Feed → Gate → TimesFM → LLM → Guard → OCO`), concise trace line, and global live-ticking macro bar countdown.
  - **Obsidian Dark HUD Email Suite**: upgraded all 6 email templates (`ENTER`, `FILLED`, `ONE-SHOT +1R`, `CLOSED`, Daily Digest, Weekly GC) with local+UTC timestamps, `BTCFDUSD` exec pill, UI-disabled symbol awareness, and raw HTTP-500 HTML sanitization.
- [x] **2027-01-01 Multi-Timeframe & Code Review Hardening (`v27.1.1`)**:
  - Cleanly migrated canonical data root to `data/live_15m_1h/` and canonical profile to `15m_1h` (including per-symbol `manifest.json`), retired legacy 30m grid, unified both `15m_1h` and `1h_4h` onto `llm_strategy_v3.md` (`decision_posture: balanced | strict`), and added read-only `[15m/1h]` / `[1h/4h]` tab-title & sidebar badges.
  - Resolved full Code Review P0/P1 sweep: `1h_4h` close-aligned grid phase (`latest_closed_grid_ts` / `stages.common.grid_ts` / `_paper_tick`), cross-process `(BINANCE_API_KEY, symbol)` Real Live & OTOCO lock, isolated `paper_replay` root + 409 active-session guard, `async_cycle` Order Intent email fix, `PaperBroker` `orig_tp <= trigger_r` parity, `profile_id` plumbing & `config_fingerprint` per-profile hashing, UTF-8 `TokenAuthMiddleware`, and Dashboard `/decisions` Cap / `/overview` `7D` Fee / `/data` `1h_4h` freshness / `/logs` window & Paper status fixes.
  - Implemented Form A cross-process multi-timeframe coordination (`src/execution/symbol_lease.py`): per-profile peer locks, dynamic active-trade slot leases with `kill -9` fail-closed `last_claim` recovery, 4h higher-timeframe priority barrier (0ms overhead in single-process mode), read-only `Held by <profile>` `/live` & `/overview` indicators, and optional `PEER_DASHBOARD_URLS` sidebar Workspace links.
- [x] **Tests**: 528 passed (`pytest`, with session-scoped SMTP block in `tests/conftest.py`), `scripts/config_validate.py` 0 errors / 0 warnings.

## Explicitly Not Doing / Retired

- Daily-loss halt (not part of current semantics).
- Global `max_concurrent_positions` cross-symbol cap (explicitly opted out; managed via 5-symbol selection and per-symbol `cap_usdt`).
- Old Sniper/Guardian/LiveRunner/Step3 `observation_read`; legacy dashboard.
- Continuous tight trailing / early breakeven (historically caused 73.5% of BTC stops with 76% later hitting original TP; superseded by the One-Shot Partial TP + Breakeven + Runner research item above).
