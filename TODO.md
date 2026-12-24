# TODO — BinaryStar（2026-12-25 Standardized）

> **Snapshot**: branch `exp` (synced with `develop` @ `3c0bd6368`) · **324 tests passed** · `scripts/config_validate.py` 0 errors / 0 warnings.
> **Live status**: 4-symbol Paper Live LLM (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XAUTUSDT`) running via `gemini-flash-lite-latest` (11-day forward test).
> **Docs**: [`docs/IMPLEMENTATION_PROGRESS.md`](docs/IMPLEMENTATION_PROGRESS.md) · [`docs/notes/current-workflows.md`](docs/notes/current-workflows.md) · [`docs/README.md`](docs/README.md) · archive: [`docs/archive/TODO-2026-12-20.md`](docs/archive/TODO-2026-12-20.md).
>
> **Operational Note during 11-day Paper Live**: Do **not** leave `/live` or `/logs` open 24/7 in a browser tab until **P1-14** is fixed (15s polling rotates `app.jsonl` every ~24–36h).

---

## P0 — Critical Bugs (Must Fix Before Real Live)

> Verified by full read-only codebase audit on 2026-12-25. Fix all P0 items before enabling any automated Real Live money.

- [ ] **[P0-1] `BinanceMarginBroker._poll()` passes unsigned `abs(net_qty)` to `get_avg_entry_price()` on SHORT fills**
  - **Files**: `src/execution/binance_broker.py:32-35, 141-145`, `src/infrastructure/binance/margin_client.py:390-400, 454-508`
  - **Impact**: `_fifo_avg_entry()` infers side from the sign of `net_qty`. Every live SHORT fill searches `BUY` trades instead of `SELL` trades, corrupting entry price or returning `0.0` (which immediately triggers **P0-2**).
  - **Fix**: Pass signed `net_qty` (and verify sign matches `p["side"]`) into `get_avg_entry_price()`.

- [ ] **[P0-2] Infinite `while True` pagination loop & duplicate-trade FIFO corruption in `BinanceMarginClient.get_avg_entry_price()`**
  - **Files**: `src/infrastructure/binance/margin_client.py:472-505`
  - **Impact**: Binance `margin/myTrades` with `fromId` paginates **ascending**, yet line 489 sets `from_id = min_id - 1` and appends without dedup. When trade IDs have gaps (always true on Binance) and FIFO returns `0.0`, it loops forever fetching the same 500 trades → OOM or Binance IP ban (`-1003`).
  - **Fix**: Paginate backward using `endTime = min_time - 1`, deduplicate by `trade["id"]`, bound `max_pages` (e.g. 5), and break if no new trade IDs arrive.

- [ ] **[P0-3] `BinanceMarginBroker` ignores `net_qty_tolerance` — dust & hourly SHORT interest permanently lock exit detection**
  - **Files**: `src/execution/binance_broker.py:32-44, 141-172`, `src/infrastructure/binance/margin_client.py:180-208`
  - **Impact**: Cross Margin SHORTs accrue hourly base-asset interest and non-BNB LONGs deduct base-asset fees. Post-OCO residual dust (e.g. `-0.0000005` BTC) makes `_poll()` see `net > 0` forever, locking the symbol in a phantom open position and blocking future trades.
  - **Fix**: Apply configured `net_qty_tolerance` (from `config/instruments.yaml`) consistently in `get_symbol_position()` / `_fetch_net_qty()` so `abs(net_qty) < tolerance` is treated as flat.

- [ ] **[P0-4] Network timeout on `place_market_order()` / `place_limit_order()` unconditionally marks ledger `cancelled` → naked orphan position**
  - **Files**: `src/execution/binance_broker.py:253-256, 280-283`, `src/execution/execution_runner.py:265-301, 437-465`
  - **Impact**: All exceptions (including `ReadTimeout` after Binance accepted/filled the order) return `None`, causing `_maybe_enter()` to write `cancelled` to the ledger. This breaks `_adopt_submitted_position()`, leaving a live position tracked as an orphan with `sl=None, tp=None` (no OCO).
  - **Fix**: Pass deterministic `newClientOrderId` (derived from `execution_ref`); distinguish definite `ClientError` rejections from ambiguous network/5xx timeouts; verify via `get_margin_order()` / `get_position()` before recording `cancelled`.

- [ ] **[P0-5] `place_oco_order()` and `execute_market_close()` use `round()` instead of directional `floor` → `-2010 Insufficient balance` leaves LONG naked**
  - **Files**: `src/infrastructure/binance/margin_client.py:253, 522`, `config/instruments.yaml:31-35`
  - **Impact**: If BNB runs out and base-asset commission leaves `0.00999` BTC, `round(0.00999, 4) = 0.0100` causes both OCO and emergency market close to fail `-2010` every 15s, leaving the LONG unprotected.
  - **Fix**: Floor `SELL` exit quantities (`math.floor(qty * 10**p_qty) / 10**p_qty`) and verify `qty >= min_order_qty` before submitting.

- [ ] **[P0-6] `fill_ts` stamped with local clock after HTTP return (and placement time for LIMITs) → exit-detection deadlock on clock skew**
  - **Files**: `src/execution/binance_broker.py:154, 193, 261, 288, 344`, `src/execution/execution_runner.py:98, 231, 286`
  - **Impact**: If host clock is 1–2s ahead of Binance server time (or a fast emergency close runs), `exit_trade["time"] > since` returns empty and `_poll()` raises `RuntimeError("exit detected but closing trades unavailable")` every 15s forever.
  - **Fix**: Capture `fill_ts` from Binance server time (`transactTime` / opening trade `time` / order `updateTime`) and tolerate clock skew (or filter by `trade["id"] > entry_last_trade_id`).

- [ ] **[P0-7] LiveLoop `LIMIT` runs appear as unsubmitted Tools OTOCO tickets → duplicate real-money order risk**
  - **Files**: `src/dashboard/api/tools.py:366-380, 444-476`, `src/pipeline/llm_strategy/otoco_submit.py:88-105`, `src/dashboard/static/llm_strategy.js:247-255, 357-380`
  - **Impact**: `LiveLoop` saves runs into `<SYM>/llm_strategy_run/` without writing `llm_strategy_submission/`. Opening `/tools` shows an active "提交 Live LIMIT + OCO" button for a run `LiveLoop` already placed, risking a duplicate real-money Binance order.
  - **Fix**: Reject `transport.kind == "live_loop"` in `build_live_view()` / `submit_otoco_order()`, and filter or clearly badge & disable live submission for `live_loop` runs in `/api/tools/llm-strategy/latest` and `llm_strategy.js`.

- [ ] **[P0-8] Automated LLM `LIMIT` orders are systematically undersized (~45%) because `preview_sizing()` uses `entry_ref` instead of `limit_price`**
  - **Files**: `src/pipeline/llm_strategy/live_decision.py:112, 139`, `src/execution/sizing.py:51, 62-63`, `src/execution/live_loop.py:319-322`
  - **Impact**: Confirmed live on 2026-12-24 15:00Z BTCUSDT order (`ref=49040.8`, `limit=48500`, `sl=47900`, `risk=$10`): sized `0.0082 BTC` instead of `0.0148 BTC` (actual risk `$4.92` instead of `$9.96`), and valid orders near `min_order_qty` can be falsely skipped.
  - **Fix**: Set `entry_ref = limit_price` for `LIMIT` in `live_decision.py` AND make `preview_sizing()` prefer `intent.limit_price` when `order_type == "limit"`.

- [ ] **[P0-9] `window_at()` does not verify bar freshness/alignment → stale `cross_asset` on ETH/SOL, duplicate observations, and silent stale-cutoff LLM runs + false 4h cooldowns**
  - **Files**: `src/store/history.py:363-367, 382`, `src/stages/observation.py:38-53`, `src/pipeline/llm_strategy/live_decision.py:267-268, 305-346`, `src/pipeline/llm_strategy/runner.py:103-123`, `src/infrastructure/binance/client.py:164-171`
  - **Impact**: Observed live at 15:00Z: ETH/SOL baked stale BTC (`48456.7` vs `49040.8`) with `available: True`; BTC wrote two different observation files for the same bar; and if a Binance kline fetch fails (`[]`), `LLMLiveCycle` silently re-runs a 1h-old cutoff and arms a false 4h cooldown.
  - **Fix**: Enforce `micro[-1]["open_time"] == ts` and `macro[-1]["open_time"] == macro_cutoff` in `window_at()`; pass `expected_cutoff_ms` to `run_single_llm_strategy`/`prepare_run` and verify `decision_as_of_ms == cutoff_ms` before arming cooldown; refresh `cross_assets` peers or degrade stale peers to `available=False`.

---

## P1 — High-Priority Bugs (Fix When Paper Live Stops)

### Execution, Broker & Loop Concurrency

- [ ] **[P1-1] Live exit fee ignores `commissionAsset` (treats BNB/base qty as USDT) and omits entry fee**
  - **Files**: `src/execution/binance_broker.py:203, 355`, `src/pipeline/execution_outcome_audit.py:31-33`
  - **Fix**: Sum both entry and exit fills; convert each `commission` to USDT via `1.0` (USDT), fill `price` (base), or live ticker (`BNB` etc.). Also incorporate Margin borrow interest into actual P&L / R.

- [ ] **[P1-2] Live `MARKET` orders lack live-price `(sl, tp)` bracket & staleness check and sit unprotected up to 15s**
  - **Files**: `src/execution/binance_broker.py:71-112`, `src/execution/execution_runner.py:449-470`, `src/execution/live_loop.py:621, 662`
  - **Fix**: Reject `MARKET` intents in `preflight_order()` if live ticker is outside `(sl, tp)` (with buffer) or stale (>5m); poll fill + place OCO immediately after `place_market_order()` instead of waiting 15s.

- [ ] **[P1-3] Real Live cancels `LIMIT` orders 15 minutes early vs Paper Live**
  - **Files**: `src/execution/execution_runner.py:192-196, 444`, `src/execution/live_loop.py:585`, `src/pipeline/llm_strategy/live_decision.py:62`
  - **Fix**: Anchor `expires_ts` to cutoff (`view.ts + bar_ms`) when comparing against wall-clock `now` (or compare against `latest_closed_grid_ts`).

- [ ] **[P1-4] `cancel_all_symbol_orders()` clears `broker._pending` before `ExecutionRunner` verifies `get_position()` → split-brain & unprotected fill**
  - **Files**: `src/execution/binance_broker.py:385-395`, `src/execution/execution_runner.py:211-247`
  - **Fix**: Only clear `broker._pending` after flat is confirmed (or verify order status via `get_margin_order()` before clearing).

- [ ] **[P1-5] `has_active_exit_orders()` compares rounded `orig_qty` against raw `pos.qty` (`1e-9` tol) → duplicate OCO or failed emergency close**
  - **Files**: `src/execution/binance_broker.py:307-333`, `src/execution/execution_runner.py:499-534`
  - **Fix**: Compare against floored executable lot qty (allow 1 lot step / tolerance) and call `cancel_all_symbol_orders()` **before** `execute_market_close()` on emergency exit.

- [ ] **[P1-6] Graceful shutdown & `LiveLoop.stop()` leave resting orders live on Binance**
  - **Files**: `src/execution/live_loop.py:659-663, 680-701, 881-897`, `src/dashboard/server.py:30-38, 427-452`
  - **Fix**: Run `cancel_pending_for_stop()` in `_run()`'s `finally:` block so slow LLM ticks don't skip cancellation on `join()` timeout; move loop shutdown into FastAPI `_lifespan` covering both `live_status()` and `paper_status()`.

- [ ] **[P1-7] Concurrency & retry storms: global `_LOCK` freezes Dashboard on start; `_FORECAST_LOCK` starves fill/OCO polling & lacks Tools lock coordination; failed TimesFM spins every 15s**
  - **Files**: `src/execution/live_loop.py:586-621, 793-867`, `src/pipeline/llm_strategy/live_decision.py:39, 195-230, 325-343`, `src/pipeline/forecast/ondemand.py:96-126`, `src/dashboard/api/tools.py:20`
  - **Fix**: Release `_LOCK` during `reconcile()` / initial `tick()`; unify TimesFM lock via `fcntl.flock(<DATA_ROOT>/forecast.lock)`; check snapshots before loading TimesFM weights and return non-zero if `skipped > 0`; catch forecast/prepare errors in `LLMLiveCycle` with bounded retries; decouple fill/OCO polling from slow `cycle_fn`.

- [ ] **[P1-8] Partial `LIMIT` fill records stale qty before cancelling remainder & can strand `< min_order_qty` fills**
  - **Files**: `src/execution/binance_broker.py:138-165`
  - **Fix**: Cancel remainder **first**, re-fetch final `net_qty` and avg entry price, then emit `BrokerEvent("fill")`; on exit report `qty_sum` from closing trades.

- [ ] **[P1-9] Paper Live `_paper_tick()` skips intermediate bars on delay/outage and runs `cycle_fn` before `runner.on_bar()`**
  - **Files**: `src/execution/live_loop.py:520-555`
  - **Fix**: Replay all unseen closed bars in chronological order (`_last_paper_bar_ts < open_time <= ts`) and process bar exits before `LLMLiveCycle` checks `has_open_position_fn()`.

### LLM & Forecast Pipeline

- [ ] **[P1-10] `_refresh_forecast_subprocess` clobbers `env["DATA_ROOT"]` with `system.yaml`'s default root**
  - **Files**: `src/pipeline/llm_strategy/live_decision.py:213-216`
  - **Fix**: Pass `env["DATA_ROOT"] = str(data_root_for(cfg))`.

- [ ] **[P1-11] YAML `thinking: false` is silently ignored, Gemini 3/`-latest` cannot disable thinking, and Gemini config keys are not forwarded**
  - **Files**: `src/pipeline/llm_strategy/runner.py:82-92, 302-308`, `src/pipeline/llm_strategy/eval_offline.py:337-347`, `src/pipeline/llm_strategy/client.py:143-160`
  - **Fix**: Normalize `thinking` with `"" if v is None else str(v).strip().lower()`; send `{"thinkingLevel": "MINIMAL"}` when disabling on Gemini 3; forward `thinking_budget`, `thinking_level`, `retry_503_delay_seconds`.

- [ ] **[P1-12] `higher_timeframe` (4h resampled) is 1–3h stale on 75% of hourly cutoffs (no timestamp) and allows partial first/gap buckets**
  - **Files**: `src/pipeline/llm_strategy/input.py:82-157`
  - **Fix**: Require `count == multiplier` per bucket and either anchor rolling 4h buckets to `cutoff_ms` or expose explicit `last_bar_close_ms` / `lag_hours`.

- [ ] **[P1-13] `LLMDecisionSource.latest()` parses every ~160 KB JSON file twice every 15s, and Paper Live shares `llm_strategy_run/` cooldowns with Real Live**
  - **Files**: `src/pipeline/llm_strategy/live_decision.py:43, 177-192, 287-302`, `src/pipeline/llm_strategy/runner.py:140-160`
  - **Fix**: Scan filenames newest-first with mtime cache; separate `transport.mode` (`paper` vs `live`) so Paper Live never seeds Real Live cooldowns; use `round()` for fractional `cooldown_hours`.

### Dashboard, Notifications & Security

- [ ] **[P1-14] 11-day log self-destruction: `/live` 15s polling floods `app.jsonl` (~15 MB/day) and wipes real trading logs every 24–36h**
  - **Files**: `src/dashboard/server.py:257-284`, `src/dashboard/api/dashboard.py:643-648`, `src/dashboard/static/dashboard.js:738, 789-794`, `src/utils/run_log.py:36, 103-104`
  - **Fix**: Skip `log_api_flow` for high-frequency 2xx read GETs (`/api/live`, `/api/live/preflight`, `/api/audits`, `/api/meta`, `/api/bindings`), drop routine `preflight` success logs, and keep 7–14 rotated log files in `run_log.py`.

- [ ] **[P1-15] LLM `MARKET` orders render as `"HOLD — no LLM order."` in `/decisions` Detail and hide side/levels in `/tools`**
  - **Files**: `src/dashboard/static/dashboard.js:160-181`, `src/dashboard/api/dashboard.py:352`, `src/dashboard/static/llm_strategy.js:97-115, 255-257`
  - **Fix**: Handle `MARKET` alongside `LIMIT` in both views (`isOrder = src === "LIMIT" || src === "MARKET"`), displaying `Ref entry`, `Stop loss`, `Take profit`, and noting manual OTOCO is LIMIT-only.

- [ ] **[P1-16] Order-intent email hides `order_type` / `limit_price` / `timeout` in HTML and computes wrong entry & R:R for LLM `LIMIT` orders**
  - **Files**: `src/notifications/order_email.py:94-103, 129-137, 176-203, 264-276`
  - **Fix**: Use effective entry (`limit_price` for `limit`, `entry_ref` for `market`) in `_reward_risk()` and both renderers; render `Order type`, `Limit price`, `Current price`, and `Timeout` in HTML and plain text; include LLM rationale snippet.

- [ ] **[P1-17] Dashboard data integrity gaps: `/api/live/preflight` ignores `strategy_mode`; closed `paper_live` audits missing from `/decisions`; manual Tools run hides same-bar `LiveLoop` decision**
  - **Files**: `src/dashboard/api/dashboard.py:136-156, 244-247, 269-299, 600-653`, `src/dashboard/static/dashboard.js:680-686, 738`, `src/pipeline/execution_outcome_audit.py:83`
  - **Fix**: Add `strategy_mode` to `/api/live/preflight` + `LLMDecisionSource.latest_selected()` and avoid redundant 15s polling; merge `_paper_live_actual_rows()` into `_audit_map()` (and hoist outside symbol loop in `dashboard_overview()`); stop collapsing `llm_rows` via `_latest_by_ts()`.

- [ ] **[P1-18] XSS via no-op `esc()` in `forecast_chart.js` and `<span` bypass in `dashboard.js`**
  - **Files**: `src/dashboard/static/forecast_chart.js:20, 361-364, 508-516, 551`, `src/dashboard/static/dashboard.js:268-269`
  - **Fix**: Delegate `forecast_chart.js` `esc()` to `BSv2.util.esc` with real `&<>"'` fallback; mark the single pre-escaped audit badge explicitly instead of checking `indexOf("<span") === 0`.

---

## P2 — Polish, Edge Cases & Tech Debt

- [ ] **UI / Frontend hygiene**:
  - `src/dashboard/static/tools.js:268, 318`: switching TimesFM symbol prints `"[object Event]"` in notice (`sel.onchange = () => loadForecast()`).
  - `dashboard.js:35`, `llm_strategy.js`, `tools.js`: parse non-JSON HTTP error bodies (429/401/403/500) safely via `r.text()` instead of throwing `SyntaxError`.
  - `dashboard.js:845-898`: `/logs` auto-refresh polls 20,000 rows in background tabs, ignores `#lg-window`, reloads on uncheck, and slices after `esc()` (corrupting `&quot;`).
  - `dashboard.js:789-794` & `live_loop.py:558`: add `inFlight` guard to `pollLive()`; set `last_mark_price` in `_paper_tick()` when pending limit exists so it doesn't show `"mark unavailable"`.
  - `dashboard.py:289-307, 492-501`, `llm_decision_adapter.py:17, 85`, `dashboard.js:26, 92, 236`: show `llm_strategy_run` & `paper_live` counts on `/data` and `/overview`; badge `live_loop` runs as `"LLM live"` (not `"LLM single-run"`); wire `#v2-latest-actual` row clicks.
- [ ] **Input & API validation**:
  - `runner.py:163-170`, `live_submit.py:49-52`: validate `run_id` against `^[A-Za-z0-9_-]{1,64}$` before glob/path join.
  - `live_loop.py:514-542, 580-620`: add bounded retry + exponential backoff when `cycle_fn` fails.
  - `src/infrastructure/binance/client.py:7, 85-94`: import and retry `ServerError` (5xx); catch `(ClientError, ServerError, RequestException)` consistently across all market-data fetchers.
- [ ] **Execution edge cases**:
  - `binance_broker.py:209-213, 302-304` + `margin_client.py:523`: store rounded `tp`/`sl` in `_tracked` so TP fills aren't misclassified as `"manual"`.
  - `execution_runner.py:192-196, 439` + `binance_broker.py:137-165`: poll `get_margin_order()` when a pending `MARKET` order has `net == 0` so expired/rejected MARKET orders don't stay stuck forever.
  - `reconciler.py:39-41`: verify `pos.side == open_state["submitted"]["side"]` so an opposite manual flip doesn't get inverted SL/TP attached.
- [ ] **Offline Eval & Data pipeline**:
  - `eval_offline.py:610-620, 745, 821`: include `MARKET` in `hard_guard_pass_rate` denominator and markdown summary; read Gemini `cached_tokens` / `thoughts_tokens`.
  - `runner.py:103-123` / `input.py:203-213`: support `include_forecast=False` without requiring TimesFM files on disk.
  - `history.py:226-234` & `ondemand.py:69-71`: check per-kind derived freshness (not `max()`) and trigger 60-day backfill whenever `len(existing) < 1200`.

---

## Roadmap & Ideas (Post-11-Day Forward Test)

### 1. Mobile / Voice-Assisted Manual Margin CLI (Safe, Independent of Paper Live)
- [ ] Build standalone `scripts/manual_margin_order.py` (zero edits to runtime/Dashboard):
  - `status <SYM>`: read-only live Binance Cross Margin position, open orders, and ticker price.
  - `otoco <SYM> <long|short> --qty --entry --sl --tp`: independent native Binance Cross Margin OTOCO (`POST /sapi/v1/margin/order/otoco`, ignores existing positions, exact qty).
  - `oco <SYM> --sl --tp [--qty]`: attach OCO TP/SL to an existing naked Binance position (auto-reads position qty and applies safe directional `floor` to avoid `-2010`).
  - `cancel <SYM>` / `close <SYM>`: cancel open orders or market-close.
  - Mandatory `--dry-run` preview by default; requires explicit `--execute` after user confirmation.

### 2. Legacy Step4 Python Strategy Retirement Plan (Ordered Decoupling)
> Execute after stopping Paper Live so live runs stay untouched.
- [ ] **Phase 1 — Extract zero-Step4 shared primitives**:
  - Move `cost_model(symbol)` out of `src/pipeline/strategy_decision/config.py:440-448` → `src/execution/audit_params.py` (repoint 7 callers).
  - Move `simulate_selected()` out of `src/pipeline/strategy_decision/outcome_audit.py` → `src/execution/bar_simulator.py` (used by `eval_offline.py`).
- [ ] **Phase 2 — Decouple Symbol Universe & Bindings**:
  - Drive `_symbols()` / `_bindings()` in `src/dashboard/api/dashboard.py` from `config/instruments.yaml` + `forecast.view.supported_symbols()` (remove dependency on `config/strategy_decision.yaml`).
  - Update `scripts/config_validate.py` to validate LLM universe instead of Step4 bindings.
- [ ] **Phase 3 — Retire Step4 Execution & Dashboard UI**:
  - Flip `LiveLoop` default `strategy_mode` to `"llm"`; remove `Python Rules (Deterministic)` option on `/live`, `Research (counterfactual)` default on `/performance` (switch to `actual_all`), and Step4 columns on `/data` & `/decisions`.
  - Keep read-only path keys in `src/store/` if old historical artifacts remain on disk, or archive `src/stages/strategy_decision.py`, `src/stages/portfolio_outcome_audit.py`, and `scripts/step4_*.py`.

### 3. Strategy & Execution Profitability Research (After 11-Day Paper Data)
- [ ] **11-day Paper Live 4-symbol review**: analyze actual HOLD rate, LIMIT vs MARKET fill rate, win rate, net R, `fee_r`, and per-symbol attribution (`BTC`, `ETH`, `SOL`, `XAUT`) before sizing real capital.
- [ ] **Fee & pair optimization**: check `BTCFDUSD` / `ETHFDUSD` / `SOLFDUSD` (0% maker fee on Binance Spot Margin) vs USDT liquidity and margin availability.
- [ ] **Real-money small canary** (only after all P0s + P1-1..P1-8 are fixed): test 1 tiny real-money LIMIT + cancel + partial-fill + OCO + SHORT borrow/repay lifecycle end-to-end on Binance Cross Margin.
- [ ] **Unified offline orchestrator & evolution**: only consider prompt/gate tuning after resolved actual outcome audits exist.

---

## Current Baseline (Implemented @ `3c0bd6368`)

- [x] **Canonical data**: `data/live_fut_15m/`, profile `15m_1h_m15`, 15m/1h grid; 4 symbols (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XAUTUSDT`) with 60d history + Step2 Observations + Step2F TimesFM forecasts.
- [x] **LLM Strategy Engine**: Gemini native adapter (`gemini-flash-lite-latest`, `temperature: 1.0`, `thinking: enabled/high`, `16384` tokens, 429 fail-fast, 503 single retry) + DeepSeek preset; `Default to HOLD` prompt supporting `HOLD` / `LIMIT` / `MARKET`; dynamic `round_trip_fee_pct` & `4×` higher-timeframe summary; Light Gate (`enable_positioning_extreme: False`, 4h cooldown) + Hard Guard (`fee_r <= 0.25`).
- [x] **LLM Live Loop**: `LLMDecisionSource` + `LLMLiveCycle` wired into `LiveLoop` (`strategy_mode="llm"` default), safe unfilled pending-order replacement with post-cancel atomic re-check, Paper Live & Real Live Gmail alerts.
- [x] **Manual LLM Single-Run**: API & `chat_manual` channels in `/tools` (default `Cap USDT = 1000`), independent native Binance Cross Margin OTOCO submission.
- [x] **Dashboard v2**: redesigned UX across 8 pages with dynamic symbol discovery & pipeline visualization.
- [x] **Tests**: 324 passed (`pytest`), `scripts/config_validate.py` 0 errors / 0 warnings.

## Explicitly Not Doing / Retired

- Daily-loss halt (not part of current semantics).
- Old Sniper/Guardian/LiveRunner/Step3 `observation_read`; legacy dashboard.
- Trailing overlay / partial TP (v1); revisit only as a separate design.
