# Order Management Architecture (`src/execution/`)

> Synced: **2026-12-30** · Ports-and-adapters execution core shared by Real Live, Paper Live, and offline replay.

## 1. Architecture Flow

```text
LLMDecisionSource (llm_strategy_run/v1)
                │
                ▼
      OrderIntent (frozen contract: LONG|SHORT, LIMIT|MARKET, SL, TP, risk_pct)
                │
                ▼
      ExecutionRunner (one symbol = one owner; sizing; safe pending replace)
        ├── runner_reconcile.py   # startup & periodic broker ↔ ledger reconciliation
        ├── one_shot_manager.py   # +1.0R partial close (70%) + BE (+0.15R) + runner TP lift
        ├── exit_policies.py      # OneShotPartialBePolicy / FixedSlTpPolicy
        ├── Broker protocol       # BinanceMarginBroker | PaperBroker
        │     ├── binance_orders.py   # idempotent clientOrderId + AmbiguousOrderError recovery
        │     ├── stablecoin_fx.py    # USDT → FDUSD/USDC live FX + fail-closed 0.5% depeg breaker
        │     └── exit_classifier.py  # exchange OCO/fill exit-reason classification
        └── ExecutionLedger       # append-only JSONL (live & paper_live strictly isolated)
                │
                ▼
      execution_outcome_audit (actual realized fills, fees, Net R & Net USDT)
```

## 2. Core Invariants

- **One owner per symbol (`execution_ref`)**:
  - **Open position**: blocks all new entries (including reverse signals) and never auto-closes the existing position; exits are governed solely by exchange OCO + `OneShotPartialBePolicy`.
  - **Unfilled pending `LIMIT`**: a newer `ENTER` cancels the old pending order, performs an atomic post-cancel zero-fill re-check (`runner_reconcile.py`), marks it `cancelled` in ledger, and submits the new order. `HOLD` leaves pending orders resting.
  - **Pre-fill TP invalidation (`cancel_pending_on_tp_hit`)**: cancels an unfilled `LIMIT` if price reaches `take_profit` before filling (across Real Live, Paper Live, and counterfactual replay).
- **Risk sizing**:
  - `risk_base = cap_usdt` if configured, else live Binance Cross Margin equity (or fixed `1000 USDT` in Paper Live).
  - `risk_usdt = risk_base × risk_pct`; `cap_usdt` also caps max notional.
  - Decimal lot sizing (`step_size`, `min_qty`, `MIN_NOTIONAL`); orders below minimum size skip cleanly (`below_min_qty` / `size_zero`) without rounding up.
  - No global daily-loss halt and no global `max_concurrent_positions`.
- **Fail-closed protection**:
  - Every filled entry arms exchange OCO protection; if OCO placement fails across retries, emergency market-close fallback triggers.
  - `stablecoin_fx.py` fails closed (`strict=True`) on new entries when `|FX − 1.0| > max_stablecoin_depeg_pct` (`0.5%`), while keeping existing position exits operational (`strict=False`).
- **One-Shot ExitPolicy v2 (`config/execution.yaml`)**:
  - Triggered at most once per trade at `≥ +1.0R` unrealized profit: closes `70%` at market, moves SL to `entry + 0.15R` (covering fees), and lifts runner TP to `max(original_tp, 2.0R)`. Persisted via `partial_exit` ledger event for restart idempotency.
- **Manual OTOCO isolation (`src/execution/manual_margin.py`)**:
  - Powers `scripts/manual_margin_order.py` and `/tools` manual single-run OTOCO tickets, strictly rejecting `live_loop` runs.
