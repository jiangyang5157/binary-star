# Multi-symbol Live Architecture（2026-12-26 Synced）

## Overview

- The `/live` page runs **one independent `LiveLoop` per symbol** (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XAUTUSDT`, `ZECUSDT`): independent thread, broker, runner, ledger, owner, position, and pending state.
- Supports both per-symbol **Start / Stop** and batch **Start All / Stop All** backed by named multi-symbol presets (`live_presets/v2` stored in `data/live_fut_15m/live_presets.json`).
- Single dashboard/server process (`--no-reload`); concurrent ownership is prevented via `fcntl.flock` on `data/live_fut_15m/live.lock`.

## Backend concurrency & safety model

- **1 symbol = 1 heartbeat thread + 1 non-blocking `async_cycle` worker**:
  - The 15-second heartbeat handles fill detection, OCO protection, and One-Shot ExitPolicy v2 without ever blocking on TimesFM or Gemini network latency.
  - `status()` reads an immutable snapshot captured by `src/execution/live_snapshot.py` (never calls Binance on HTTP requests).
  - Session lifecycle management lives in `src/execution/live_registry.py` (typed via `LiveLoopHandle` protocol).
  - `stop()` signals `stop_event`, cancels pending orders in `finally:`, and joins cleanly; FastAPI `_lifespan` stops both live and paper sessions on server shutdown.
- **Process & forecast locks**: `data/live_fut_15m/live.lock` guards live ownership; `data/live_fut_15m/forecast.lock` serializes cross-process TimesFM refreshes (`warm_worker.py`, 10-min idle auto-exit).
- **Account aggregate**: `GET /api/live` aggregates `account` (`equity_usdt`, `open_risk_usdt`, `pending_risk_usdt`, `notional_usdt`, `open_positions`, `running_symbols`). Risk is governed per symbol via `cap_usdt` and `risk_pct` (default `1.0%`), with no global daily-loss halt or `max_concurrent_positions`.
- **Execution pair flexibility**: each symbol maps signal data (`USDT`) to its configured `execution_symbol` (`USDT` by default; optionally `FDUSD`/`USDC` via `stablecoin_fx.py`).

## UI highlights (`/live` — `dash_live.js`)

- Top preset bar (`default` + custom named presets) with Save / Select / Delete and explicit-confirmation **Start All** / **Stop All**.
- Per-symbol card: status badge (`LLM live`), `run_id`, cycles/last cycle, owner/pending/position, latest LLM decision (`ENTER` / `HOLD` + Light Gate / reason), lifecycle rail (`Selected → Pending → Entered → Protected → Closed`), price lane (`SL / Entry / TP / Mark` + unrealized R + One-Shot partial status), Risk % / Cap inputs, and auto-refresh with `inFlight` + `document.hidden` guards.
- Real-time equity fetched at Start and on decision cycles (`1h` macro cadence), never on every 15s tick.

## Verification

- Verified under full suite (`pytest -q`, 390 tests passed) and `scripts/config_validate.py` (0 errors / 0 warnings).
- Per-symbol ledgers and artifacts are isolated under `data/live_fut_15m/<SYMBOL>/`; structured logs share `data/live_fut_15m/logs/app.jsonl` via process-local locking.
