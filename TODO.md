# TODO — BinaryStar（2026-12-25 Standardized）

> **Snapshot**: branch `exp` / `develop` (`fdb8dd9f4`) · **409 tests passed** · `scripts/config_validate.py` 0 errors / 0 warnings.
> **Live status**: 5-symbol Real Live LLM (`BTCUSDT` $1000, `ETHUSDT` $800, `SOLUSDT` $800, `XAUTUSDT` $1000, `ZECUSDT` $600; all `risk=1.0%`) via `gemini-flash-lite-latest` + One-Shot ExitPolicy v2.
> **Docs**: [`docs/IMPLEMENTATION_PROGRESS.md`](docs/IMPLEMENTATION_PROGRESS.md) · [`docs/notes/current-workflows.md`](docs/notes/current-workflows.md) · [`docs/README.md`](docs/README.md) · archive: [`docs/archive/TODO-2026-12-20.md`](docs/archive/TODO-2026-12-20.md).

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

## P1 — High-Priority Bugs (Audit 2026-12-25 — 18 Fixed; 1 Exchange-Accounting Follow-Up Open)

- [x] **[P1-1a]** Live exit fee now sums both entry + exit fills and converts `commission` to USDT using `commissionAsset` (`USDT`, base asset `price`, `BNB` ticker).
- [ ] **[P1-1b] Margin borrow interest accounting**: collect actual Cross Margin hourly borrow interest from Binance and include in actual audit / net R before trusting Real Live P&L.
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
- [ ] **Remaining P2**:
  - `execution_runner.py` / `binance_broker.py`: poll `get_margin_order()` when a pending `MARKET` order has `net == 0` after 1–2 ticks so expired/STP-cancelled MARKET orders don't linger.
  - `live_loop.py` / `live_decision.py`: decouple slow `cycle_fn` from fill/OCO polling (background thread) so symbols with resting LIMIT orders never wait behind multi-symbol TimesFM refreshes.
  - Optional repeatable browser smoke tests for Dashboard.

---

## Roadmap & Ideas (Post-11-Day Forward Test)

### 1. Mobile / Voice-Assisted Manual Margin CLI
- [x] Built shared `src/execution/manual_margin.py` + `scripts/manual_margin_order.py` (`status`, `otoco`, `oco`, `cancel`, `close`, default `--dry-run`, explicit `--execute`) + unit tests (`test_manual_margin.py`).

### 2. Legacy Step4 Python Strategy Retirement Plan (Execute After 11-Day Paper Test)
- [ ] **Phase 1 — Extract zero-Step4 shared primitives**:
  - Move `cost_model(symbol)` out of `src/pipeline/strategy_decision/config.py:440-448` → `src/execution/audit_params.py` (repoint remaining callers; `otoco_submit.py` already decoupled).
  - Move `simulate_selected()` out of `src/pipeline/strategy_decision/outcome_audit.py` → `src/execution/bar_simulator.py`.
- [ ] **Phase 2 — Decouple Symbol Universe & Bindings**:
  - Drive `_symbols()` / `_bindings()` in `src/dashboard/api/dashboard.py` from `config/instruments.yaml` + `forecast.view.supported_symbols()` (remove dependency on `config/strategy_decision.yaml`).
  - Update `scripts/config_validate.py` to validate LLM universe instead of Step4 bindings.
- [ ] **Phase 3 — Retire Step4 Execution & Dashboard UI**:
  - Flip `LiveLoop` default `strategy_mode` to `"llm"`; remove `Python Rules (Deterministic)` option on `/live`, `Research (counterfactual)` default on `/performance` (switch to `actual_all`), and Step4 columns on `/data` & `/decisions`.
  - Keep read-only path keys in `src/store/` if historical artifacts remain on disk, or archive `src/stages/strategy_decision.py`, `src/stages/portfolio_outcome_audit.py`, and `scripts/step4_*.py`.

### 3. Strategy & Real-Money Readiness (After 10-Day 5-Symbol Live Data)
- [ ] **10-day Live 5-symbol review**: analyze actual HOLD rate, LIMIT vs MARKET fill rate, win rate, net R, `fee_r`, MFE/MAE distribution, `valid_for_hours` distribution (consider `max_valid_for_hours` cap if LLM emits stale 48–72h limits), and per-symbol attribution (`BTC`, `ETH`, `SOL`, `XAUT`, `ZEC`) to recalibrate `cap_usdt` weights (e.g., evaluate lowering `XAUT` from `$1000` to `$600` and scaling `SOL`/`ZEC`).
- [x] **Live-only One-Shot Exit Management (`ExitPolicy` v2 — implemented in `config/execution.yaml -> one_shot_exit`)**:
  - Calibrated from 165-point 60d same-source Gemini Flash MFE study (`research/llm_eval/exit_study_v2/report.md`): **50% of baseline SL losers reached `≥ +1.0R` before reversing**; 15s one-shot 70% partial TP + BE `+0.15R` + `max(orig_tp, 2.0R)` flipped Net R from `-8.31R` → **`+0.80R`** (`+9.11R` swing) and cut Max DD by 68% (`8.31R → 2.69R`).
  - Runs on the **15-second fast heartbeat** (`LiveLoop` / `ExecutionRunner` only; never touches `/tools` manual OTOCO), persists `partial_exit` in `ExecutionLedger` for restart idempotency, falls back to pure breakeven if split `< min_order_qty` or `< $10`, and preserves multi-layer OCO/emergency-close fallbacks so no position is ever left naked.
- [ ] **Real-money SHORT & edge-case Canary**: verify SHORT borrow/repay + partial-fill + dust tolerance end-to-end on Binance Cross Margin (LONG LIMIT → fill → OCO already verified live on `SOLUSDT` 2026-12-25).
- [ ] **Fee & pair optimization**: evaluate `BTCFDUSD` / `ETHFDUSD` / `SOLFDUSD` (0% maker fee on Binance Spot Margin) vs USDT liquidity and margin availability.
- [ ] **Totally-LLM 4-Layer Evolution Principles (North Star — Audit-Driven, Zero Rule-Bloat)**:
  - **Layer 1 — Config / Gate / Universe (Highest ROI, Zero Prompt Noise)**: slice resolved actual audits by symbol, Light Gate trigger, session/hour, cooldown, and `LIMIT` vs `MARKET`; prune negative-expectancy triggers/symbols and calibrate Hard Guard (`max_fee_r`, `min_rr_gross`).
  - **Layer 2 — Objective Context Engineering (Better Eyes, No Rules)**: improve input signal-to-noise via A/B ablation (e.g. TimesFM on vs off, removing noisy fields, adding high-value objective market facts) without encoding directional rules.
  - **Layer 3 — Execution & Exit Layer (Independent of LLM)**: calibrate One-Shot Partial TP + Breakeven via MFE distribution, limit-order `valid_for_hours` expiry via fill-age decay, and fee/pair upgrades (`FDUSD`).
  - **Layer 4 — Model Upgrades & Objective Track-Record Feedback (Most Conservative)**: upgrade underlying reasoning models via blind A/B; **never append ad-hoc trading rules to System Prompt**; if feedback is added, prefer a concise objective `recent_track_record` summary of the last 5–10 closed trades on that symbol, gated by a 60–100 point offline blind A/B benchmark.

### 4. Dashboard `/data`, `/audits` & `/performance` Modernization (2026-12-25 Review)
- [ ] **P0 — `/performance` & `/audits` Live-First Fixes**:
  - Switch `/performance` default Source from legacy `Research (counterfactual)` to `Actual — Live`, using segmented pills (`Live | Paper | Live+Paper | Legacy`) + time window filter (`7D | 30D | All`).
  - Replace single-row `By release` with **By Symbol** horizontal comparison table/bars (`n`, Net R bar, Net USDT, Win%, PF) across `BTC / ETH / SOL / XAUT / ZEC` to guide `cap` tuning.
  - Re-balance KPI cards from `4+4+1` (9 cards) to a clean `4×2` (8 cards) grid adding `TP / BE / SL / MANUAL` composition bar, **One-Shot trigger rate**, and `LIMIT vs MARKET` breakdown.
  - Fix `/performance` equity-curve dot colors so profitable `BE` (teal/green) and `MANUAL` trades are distinguished from losses/neutral; optionally add an underwater drawdown strip.
  - Fix `/audits` Outcome filter missing `MANUAL` (`audits.html`) and add `manual_n` to `/api/audits` counts.
  - Enrich `execution_outcome_audit` + `/audits` detail view with **One-Shot `partial_exit` two-leg timeline** (entry → `+1.0R` 70% partial exit → 30% runner exit) and accurate `fill_wait_bars` (currently hardcoded `1`).
- [ ] **P1 — `/data` (Data & Config) Full LLM Rebuild (Bundle with Step4 Retirement)**:
  - **Runtime Brain cards**: active Profile (`micro / macro`), LLM Engine (`provider`, `model`, `temperature`, `thinking`, `reasoning_effort`, `prompt_id`), Light Gate (trigger flags + `cooldown_macro_bars` / `hold_cooldown_macro_bars` + `fresh_event_bypass`), One-Shot ExitPolicy (`trigger_r`, `partial_frac`, `be_offset_r`, `min_runner_tp_r`, `min_notional_usdt`), Hard Guard (`max_fee_r`, `min_rr_gross`).
  - **Instruments & Risk Specs table**: per-symbol `precision_qty/price`, `min_order_qty`, `sl_slippage_buffer`, `taker_fee_rate`, `cross_assets`.
  - **Pipeline Health table**: per-symbol Raw Klines latest bar, Observation coverage, **TimesFM Forecast freshness**, `llm_strategy_run` count, Live/Paper ledger & actual audit counts; remove misleading legacy Step4 bindings (`btc_pdva_r1` / `xaut_pdva_short_r1`), `Decision grid: 15 min`, and `72h timeout`.
- [ ] **P2 — LLM Counterfactual Audit (Single Run + Unfilled/HOLD Loop)**:
  - Wire `llm_strategy_run` (`api` / `chat_manual` Single Runs + `live_loop` unfilled `LIMIT` & `HOLD` decisions) into Dashboard `Run audit` using 15m forward bars + One-Shot exit policy, replacing legacy Step4-only `portfolio_outcome_audit` button behavior.

---

## Current Baseline (Implemented)

- [x] **Canonical data**: `data/live_fut_15m/`, profile `15m_1h_m15`, 15m/1h grid; 5 symbols (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XAUTUSDT`, `ZECUSDT`) with 60d history + Step2 Observations + Step2F TimesFM forecasts.
- [x] **LLM Strategy Engine**: Gemini native adapter (`gemini-flash-lite-latest`, `temperature: 1.0`, `thinking: enabled/high`, `16384` tokens, 429 fail-fast, 503 single retry) + DeepSeek preset; `Default to HOLD` prompt supporting `HOLD` / `LIMIT` / `MARKET`; dynamic `round_trip_fee_pct` & cutoff-anchored `4×` higher-timeframe summary; profile-driven Light Gate (`enable_positioning_extreme: False`, macro-bar boundary & outcome-aware cooldown: `4×macro` after ORDER, `2×macro` after HOLD with fresh breakout/volume_surge bypass) + Hard Guard (`fee_r <= 0.25`).
- [x] **LLM Live Loop**: `LLMDecisionSource` + `LLMLiveCycle` with paper/live mode isolation, safe unfilled pending-order replacement with post-cancel atomic re-check, 15s One-Shot ExitPolicy v2 (`70% @ +1.0R`, `BE +0.15R`, `max(orig_tp, 2.0R)`), Paper Live & Real Live Gmail alerts.
- [x] **Manual Margin CLI & Tools**: shared `manual_margin.py` core powering both `scripts/manual_margin_order.py` and `/tools` OTOCO submission (isolated from `live_loop`).
- [x] **Dashboard v2**: redesigned UX across 8 pages with dynamic symbol discovery, `MARKET` & `BE` support, paper audit linking, and quiet 10-file log rotation.
- [x] **Tests**: 409 passed (`pytest`, with session-scoped SMTP block in `tests/conftest.py`), `scripts/config_validate.py` 0 errors / 0 warnings.

## Explicitly Not Doing / Retired

- Daily-loss halt (not part of current semantics).
- Global `max_concurrent_positions` cross-symbol cap (explicitly opted out; managed via 5-symbol selection and per-symbol `cap_usdt`).
- Old Sniper/Guardian/LiveRunner/Step3 `observation_read`; legacy dashboard.
- Continuous tight trailing / early breakeven (historically caused 73.5% of BTC stops with 76% later hitting original TP; superseded by the One-Shot Partial TP + Breakeven + Runner research item above).
