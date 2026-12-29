# Dashboard Observable Pipeline & HUD Contracts

> Synced: **2026-12-30** · All phases implemented in `src/execution/live_snapshot.py`, `src/dashboard/static/dash_live.js`, and `src/dashboard/static/dash_overview.js`.

## 1. Design Principle

Visualize **only real read-only backend state**—never fake timers, never guess active stages, and never let UI observability snapshots affect order execution or risk logic.

## 2. Read-Only `pipeline_trace` Contract (`/api/live`)

Captured per symbol by `capture_live_snapshot()` without calling Binance or creating extra disk files:

```json
"pipeline_trace": {
  "state": "idle | ok | skipped | invalid | retryable | error",
  "cutoff_ms": 1798416000000,
  "started_at_ms": 1798416001200,
  "finished_at_ms": 1798416004800,
  "elapsed_ms": 3600,
  "skip_reason": "light_gate | light_gate_cooldown | open_position | not_macro_boundary | forecast_error | null",
  "error": null,
  "in_flight": false,
  "retry_count": 0,
  "next_retry_at_ms": null,
  "gate": {"cutoff_ms": 1798416000000, "triggered": false, "reasons": [], "blocked_reason": "low_volatility", "metrics": {"micro_atr_pct": 22.1}},
  "llm": {"cutoff_ms": 1798416000000, "run_id": "r1", "status": "ok", "raw_action": "LIMIT", "confidence": 0.62},
  "guard": {"evaluated": true, "allowed": false, "blocks": ["fee_r_above_max"], "decision_ref": "llm_strategy_run:r1", "ts": 1798415100000}
}
```

- `gate` and `llm` preserve the most recent real evaluation with their own `cutoff_ms` across subsequent skip cycles.
- `llm.raw_action` (`HOLD | LIMIT | MARKET`) is kept distinct from post-guard `last_decision` so the UI clearly separates *LLM HOLD* from *Hard Guard blocked*.

## 3. Read-Only `one_shot` Snapshot Contract

Normalized from `ledger.partial_exit` + `policy.one_shot_cfg` into each session snapshot:

```json
"one_shot": {
  "enabled": true, "trigger_r": 1.0, "partial_frac": 0.7, "be_offset_r": 0.15,
  "triggered": true,
  "partial_exit": {"ts": 0, "price": 0, "partial_qty": 0, "remaining_qty": 0, "new_sl": 0, "new_tp": 0}
}
```

## 4. UI Realization

- **`/live` (`dash_live.js`)**:
  - 6-node animated `.strat-pipe` (`1h Bar → Gate → TimesFM → LLM → Guard → One-Shot OCO`) lights up strictly to the last real stage and animates wires only when `in_flight=true`.
  - TradingView-style risk/reward `positionLane` displays `SL / Entry / Mark / +1R (or BE) / TP` and One-Shot state.
  - Collapsible `⚙ Config` drawer holds `Risk %`, `Cap USDT`, and a minimal `logs ↗` deep-link (`/logs?symbol=<SYM>`).
- **`/overview` (`dash_overview.js`)**:
  - **Live Neural Flow** topology HUD scoped exclusively to currently running symbols: 2-row Telemetry Ribbon (`Live Equity`, `Open PnL`, `Session / 7D / All` Running Net, `Active Risk`), SVG neural pipeline (`Feed → TimesFM 3.0 → Gate → Gemini Core → Running Symbol Pods` with embedded sparklines), and a compact **Running Telemetry Strip** (combined cumulative R curve + bidirectional R attribution bars), with 15s heartbeat, live 1h countdowns, and click-through to `/live#sym-<SYMBOL>`.
