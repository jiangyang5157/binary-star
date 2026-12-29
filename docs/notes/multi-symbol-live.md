# Multi-Symbol Live Architecture

> Synced: **2026-12-30** · Code: `src/execution/live_loop.py`, `src/execution/live_registry.py`, `src/execution/live_snapshot.py`, `src/dashboard/api/live_routes.py`, `src/dashboard/static/dash_live.js`.

## 1. Execution Model

- **One independent `LiveLoop` per enabled symbol**: isolated thread, broker, runner, ledger, position, and pending state.
- **Universe (`config/instruments.yaml`)**: 5 registered symbols (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XAUTUSDT`, `ZECUSDT`); active uncorrelated live core is **`BTCUSDT`, `XAUTUSDT`, `ZECUSDT`** (`ETHUSDT` & `SOLUSDT` disabled via UI toggle, preserving historical audits).
- **Single-process ownership**: Dashboard runs with `--no-reload`; `fcntl.flock` on `data/live_fut_15m/live.lock` prevents concurrent live owners, and `forecast.lock` serializes local TimesFM warm-worker refreshes (`10m` idle auto-exit).

## 2. Concurrency & Safety

- **Two-speed loop**:
  - **15s fast heartbeat**: monitors fills, verifies/arms exchange OCO, evaluates **One-Shot ExitPolicy v2** (`+1.0R` → close `70%` → SL `+0.15R` BE → runner TP `>= 2.0R`), and cancels stale unfilled `LIMIT`s on pre-fill TP hit (`cancel_pending_on_tp_hit`).
  - **Non-blocking `async_cycle` worker**: runs 1h macro history refresh → Step2 Observation → Light Gate → TimesFM → LLM → Hard Guard without stalling the 15s heartbeat.
- **Immutable snapshots**: `GET /api/live` reads snapshots from `live_snapshot.py` (including read-only `pipeline_trace` & `one_shot` state) and never calls Binance synchronously on HTTP requests.
- **Clean shutdown**: `stop()` cancels unfilled pending orders without closing open positions or touching exchange OCOs; FastAPI `_lifespan` cleanly stops all loops on server exit.
- **Stablecoin FX execution routing**: `BTCUSDT` executes on `BTCFDUSD` (`maker_fee_rate: 0.0`, `taker_fee_rate: 0.00075`, fail-closed `0.5%` depeg breaker via `stablecoin_fx.py`) while signals and audits remain on `BTCUSDT`.
- **Risk sizing**: per-symbol `risk_pct` (default `1.0%`) and `cap_usdt` (caps both risk base and notional). No global daily-loss halt or `max_concurrent_positions`.

## 3. Dashboard `/live` Controls (`dash_live.js`)

- Top mode switcher (`Live` vs `Paper Live`) + simplified **`Save` / `Start All` / `Stop All`** batch bar backed by `data/live_fut_15m/live_presets.json`.
- Per-symbol **`Enable / Disable`** toggle (locked while running or with open/pending orders): disabled symbols collapse in place, are skipped by `Start All`, and are hidden from `/overview`.
- Each active card displays the animated 6-node `.strat-pipe`, `pipeline_trace` status line, TradingView-style risk/reward price lane (`SL / Entry / Mark / +1R / TP`), collapsible `⚙ Config` drawer (`Risk %`, `Cap USDT`, and direct `logs ↗` deep-link to `/logs?symbol=<SYM>`).
- Verified under `./scripts/check.sh` (**490 passed**, including 8-page desktop & `375px` mobile Chrome CDP smoke test).
