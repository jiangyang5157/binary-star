# Current Workflows — 2026-12-31

> Single map for **what runs today** in BinaryStar (Pure-LLM architecture).
> See [../IMPLEMENTATION_PROGRESS.md](../IMPLEMENTATION_PROGRESS.md) for status and [../README.md](../README.md) for the doc index.

---

## 1. End-to-End Architecture

```text
Step1 Raw History (15m/1h klines + futures derived)
  ├─→ Step2 Observation (8-slice strategy-agnostic snapshot at cutoff_ms)
  │     └─→ Light Gate (config/llm_strategy.yaml: ATR + trigger + macro-bar cooldown)
  └─→ Step2F TimesFM 3.0 (4 dynamic 1h targets via warm_worker.py, serialized by forecast_lock)
                │
                ▼
      LLM Strategy Engine (Gemini Flash / DeepSeek · llm_strategy_v2 + compact_b · HOLD | LIMIT | MARKET)
                │  persisted: <DATA_ROOT>/<SYM>/llm_strategy_run/<ts>_<run_id>.json (full canonical snapshot)
                ▼
      Hard Guard (config/llm_strategy.yaml: structural + fee_r <= 0.25 + rr_gross >= 1.0 + rr_net >= 1.15 + sizing)
                │
                ▼
      ExecutionRunner (OrderIntent → sizing → PaperBroker / BinanceMarginBroker)
        ├─→ Adaptive 15s/5s Heartbeat: fill polling, OCO protection, One-Shot Partial TP + BE (config/execution.yaml)
        ├─→ Stablecoin FX Bridge + 0.5% depeg circuit breaker (when execution_symbol != symbol)
        └─→ ExecutionLedger → execution_outcome_audit (actual) & llm_outcome_audit (counterfactual)
```

---

## 2. Automated LLM Live / Paper Live Workflow

Per-symbol `LiveLoop` (`src/execution/live_loop.py` + `live_registry.py` + `live_snapshot.py`):

1. **Adaptive Fast Heartbeat (`15s` idle / `5s` active — `LiveLoop.tick`)**:
   - Polls broker for pending fills, active exits, and `mark_price`.
   - When a position is open, executes `one_shot_manager.manage_open_one_shot()` (One-Shot ExitPolicy v2: at `+1.0R`, cancels old OCO after recording `protected(ok=False)`, closes 70% at market, moves SL to `+0.15R` BE, sets runner TP to `max(orig_tp, 2.0R)` with multi-layer fallback so no position is ever left naked).
   - Never stalls behind slow TimesFM/LLM calls (dispatched on a dedicated non-blocking `async_cycle` worker thread).
2. **Macro-Bar Decision Cycle (`LLMLiveCycle` in `src/pipeline/llm_strategy/live_decision.py`)**:
   - Keeps local history fresh (`ensure_history`, last 3 days).
   - If a position is already open → skip Gate/TimesFM/LLM immediately.
   - Only evaluates on closed macro bar boundaries (`cutoff_ms % macro_ms == 0`, e.g. top of each 1h bar under `15m_1h_m15`).
   - Enforces outcome-aware macro-bar cooldown from `config/llm_strategy.yaml` (`2×macro` after ORDER; `2×macro` after HOLD with immediate bypass on fresh `breakout` / `volume_surge`).
   - Refreshes `cross_assets` peers (`BTCUSDT`, `XAUTUSDT`), builds Step2 Observation, evaluates Light Gate.
   - On Gate hit: refreshes TimesFM 1h forecast via `warm_worker.py` (under `forecast_lock`), calls LLM once, writes `llm_strategy_run/v1` with `transport: {kind: "live_loop", mode: "live"|"paper"}`.
3. **Execution (`LLMDecisionSource` → `ExecutionRunner`)**:
   - Reads only `transport.kind == "live_loop"` matching active `mode` (`live` vs `paper` strictly isolated).
   - Enforces `check_live_hard_guard()` from `config/llm_strategy.yaml`.
   - Submits `LIMIT` or `MARKET` via `BinanceMarginBroker` (`binance_orders.py` + `stablecoin_fx.py`) or `PaperBroker`, sends ENTER & lifecycle email notifications (`order_email.py` + `order_email_html.py` + `trade_lifecycle_email.py`), and writes `ExecutionLedger`.
4. **Startup Reconciliation & Recovery (`runner_reconcile.py`)**:
   - Cleans up stale unfilled pending orders on restart, promotes offline fills, reconstructs offline exits from exchange trades (`exit_classifier.py`), hydrates One-Shot partial state, and resolves ambiguous timeouts via deterministic `newClientOrderId`.

---

## 3. Manual Tools Single-Run & CLI Workflow

- **`/tools` → LLM Single Run**:
  - Supports `api` (direct LLM call) or `chat_manual` (exports frozen prompt bundle for external chat UI, imports pasted reply through identical validator/facts/sizing).
  - Writes `llm_strategy_run/v1` with `transport.kind = "api" | "chat_manual"` (strictly excluded from automated `LiveLoop` execution).
  - Optional explicit-confirmation independent Binance Cross Margin OTOCO submission via `src/execution/manual_margin.py` (`otoco_submit.py`).
- **Manual Margin CLI (`scripts/manual_margin_order.py`)**:
  - Commands: `status`, `otoco`, `oco`, `cancel`, `close` (default `--dry-run`, explicit `--execute`).

---

## 4. Outcome Audits & Performance Attribution

- **Actual Audits (`execution_outcome_audit`)**: built by `src/stages/execution_outcome_audit.py` from real Live (`<DATA_ROOT>/<SYM>/execution/`) and Paper Live (`<DATA_ROOT>/paper_live/<SYM>/execution/`) ledgers, including One-Shot two-leg `partial_exit` timelines and real fees.
- **LLM Counterfactual Audits (`llm_outcome_audit`)**: built by `src/stages/llm_outcome_audit.py` over persisted `llm_strategy_run` records (Live + Paper + Tools Single Run) using `src/execution/bar_simulator.py` with the active One-Shot ExitPolicy config; auto-synced by `LiveLoop` and also triggerable on-demand from `/audits` → **Run LLM Audit**.
- **Dashboard `/overview` & `/performance`**: `/overview` (`dash_overview.js`) renders the real-time **Live Neural Flow** topology HUD scoped to running symbols (`Session | 7D | All`); `/performance` defaults to `Actual — Live` with segmented basis (`Live | Paper | Live+Paper | LLM Audit`—with `LLM Audit` defaulting to `live_loop` only + optional `+ Single Run` toggle), time window (`7D | 30D | All`), `4×2` KPI grid, shaded equity curve, and dynamic `By Symbol` attribution bars. JSON directory reads are backed by an incremental `(mtime_ns, size)` cache (`src/store/io.py:scan_json_dir`).
