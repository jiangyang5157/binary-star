# Live operations — 2026-12-29

> Current operator instructions for the Pure-LLM Live system (5 registered symbols; 3 uncorrelated core active by default via per-symbol `Enable/Disable` toggle).
> There is **no Arm/Disarm step** in the dashboard; Real Live starts per symbol or via **Start All** after Binance credentials check and explicit confirmation.
> See [current-workflows.md](current-workflows.md) for the end-to-end flow.

## Start the dashboard

```bash
cd /Users/yangjiang/workspace/binary-star
./scripts/run_dashboard.sh
```

- `run_dashboard.sh` starts only the dashboard server (`http://127.0.0.1:8123`); it never auto-starts Live loops or places orders.
- Open `http://127.0.0.1:8123/live`. Toggle each symbol `Enable / Disable`, configure per-symbol `Risk %` and `Cap USDT`, click **Save** (persisted in `data/live_fut_15m/live_presets.json`), then click per-symbol **Start Live** or batch **Start All** (automatically skips disabled symbols; explicit confirmation). Without Binance Cross Margin credentials the page reports LIVE NOT CONFIGURED; Paper Live still works.
- Keep the Terminal open. The wrapper runs `caffeinate -s -i -w <pid>` so macOS will not idle-sleep (`--no-caffeinate` disables it).
- Do not launch a second server against `data/live_fut_15m/`: `data/live_fut_15m/live.lock` (`fcntl.flock`) refuses concurrent live ownership.
- Stopping the server gracefully stops in-memory loops (via FastAPI `_lifespan`) and cancels unfilled pending orders. Open positions are **not** auto-closed; exchange-side SL/TP OCO orders remain active on Binance.

## Active runtime & safety model

- **Universe (`config/instruments.yaml`)**: 5 registered (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XAUTUSDT`, `ZECUSDT`); active uncorrelated live core is `BTCUSDT`, `XAUTUSDT`, `ZECUSDT` (`ETHUSDT` and `SOLUSDT` disabled via UI toggle, preserving historical audits).
- **Strategy Engine**: Pure-LLM (`config/llm_strategy.yaml`, Gemini native `gemini-flash-lite-latest` with optional stateless DeepSeek failover, `llm_strategy_v1` prompt hot-reloaded per cycle), guarded by YAML-configured **Light Gate** (macro-bar boundary & outcome-aware cooldown: `4×macro` after ORDER, `2×macro` after HOLD with fresh breakout/volume_surge bypass) and **Hard Guard** (`fee_r <= 0.25`, `min_rr_gross >= 1.0`, `min_rr_net >= 0.85`).
- **Two-speed loop**:
  - **15-second fast heartbeat**: monitors fills, places/verifies OCO protection, and evaluates **One-Shot ExitPolicy v2** (`config/execution.yaml`: at `≥ +1.0R`, closes `70%` at market, moves SL to `entry + 0.15R`, and lifts runner TP to `max(orig_tp, 2.0R)` — persisted in ledger for restart idempotency).
  - **Non-blocking `async_cycle` worker**: runs history refresh → Step2 Observation → Light Gate → warm-worker TimesFM → LLM so the 15s execution heartbeat never stalls.
- **One owner per symbol**: an open position blocks new entries; a resting unfilled `LIMIT` can only be safely replaced after post-cancel atomic re-check confirms zero fill.
- **Execution pair & stablecoin mapping**: signal/research stays on `USDT` perpetual data; each symbol optionally supports `execution_symbol` (`FDUSD` / `USDC`) with live FX bridge & fail-closed depeg circuit breaker (`max_stablecoin_depeg_pct: 0.5%`). Currently **`BTCUSDT` routes live execution to `BTCFDUSD` (`maker_fee_rate: 0.0`, `taker_fee_rate: 0.00075`)**; other symbols execute on `USDT`.
- **Risk sizing**: risk base = `cap_usdt` if set, else real-time Cross Margin equity; `cap_usdt` also caps notional. No daily-loss halt and no global `max_concurrent_positions`.
- **Paper Live isolation**: uses `PaperBroker`, `transport.mode="paper"`, and separate ledger `data/live_fut_15m/paper_live/<SYM>/execution/ledger.jsonl`. Real Live and Paper Live cannot run simultaneously.
- **Manual OTOCO isolation**: confirmed single-run LIMIT orders from `/tools` or `scripts/manual_margin_order.py` use the independent OTOCO path and reject `live_loop` runs.

## Check status, logs & storage GC

```bash
curl -s http://127.0.0.1:8123/api/live | python3 -m json.tool
lsof -nP -iTCP:8123 -sTCP:LISTEN
tail -f data/live_fut_15m/logs/app.jsonl
python3 scripts/data_gc.py          # safe dry-run check for old observation/forecast caches
```

- `/live` auto-refreshes; verify per-symbol `running`, `cycles`, `pending`, `position`, `blocked`, and `last_error`.
- `/logs` reads `data/live_fut_15m/logs/app.jsonl` (10 MB × 10 rotating backups; routine 2xx polling GETs silenced).
- `/performance` defaults to `Actual — Live` with dynamic **By Symbol** Net R attribution; `/audits` shows two-leg One-Shot timelines and supports on-demand **Run LLM Audit** (`llm_outcome_audit`).

## Stop & recovery

- Per symbol: **Stop Live**, or batch **Stop All** — cancels unfilled pending orders and stops new cycles without closing open positions.
- Avoid manually trading active live symbols on the same Cross Margin account while Live loops are running (a manual fill can be detected as an external/orphan position); transferring USDT / FDUSD / BNB collateral in/out is fine.
- On restart, `reconcile()` aligns ledger state with Binance Cross Margin balances/orders, cancels stale pending orders (`restart_pending_cleanup`), and preserves existing exchange OCO protection.

## Relevant files

- `scripts/run_dashboard.sh` — foreground launcher + macOS caffeinate
- `scripts/data_gc.py` — safe retention & orphan cache garbage collector (`--dry-run` default)
- `src/execution/live_loop.py` — per-symbol `LiveLoop` with non-blocking `async_cycle`
- `src/execution/one_shot_manager.py` — 15s One-Shot ExitPolicy v2 manager
- `docs/notes/current-workflows.md` — current end-to-end flow and artifact map
- `docs/IMPLEMENTATION_PROGRESS.md` — implemented status & post-10d roadmap
