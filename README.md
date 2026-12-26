# BinaryStar — Totally-LLM Live Trading & Research Framework

> Current snapshot: **2026-12-26** · branch `exp` · **390 tests passed** · `config_validate.py` 0 errors / 0 warnings.
> Start with [`docs/README.md`](docs/README.md) · status: [`docs/IMPLEMENTATION_PROGRESS.md`](docs/IMPLEMENTATION_PROGRESS.md) · workflows: [`docs/notes/current-workflows.md`](docs/notes/current-workflows.md) · roadmap: [`TODO.md`](TODO.md).

---

## Architecture at a Glance

BinaryStar pairs a **rule-free LLM decision brain** with a **deterministic mathematical & execution exoskeleton**:

```text
Step1 Raw History (15m/1h klines + futures derived)
  ├─→ Step2 Observation (strategy-agnostic 8-slice snapshot, zero-lookahead)
  │     └─→ Light Gate (deterministic Python filter + profile macro-bar cooldown)
  └─→ Step2F TimesFM 3.0 (4 dynamic 1h volatility/range templates, warm worker)
                │
                ▼
      LLM Strategy Engine (Gemini Flash / DeepSeek · HOLD | LIMIT | MARKET)
                │
                ▼
      Hard Guard (structural check + fee_r <= 0.25 + rr_gross >= 1.0 + sizing)
                │
                ▼
      Execution Core (OrderIntent → ExecutionRunner → Paper / Binance Cross Margin)
                ├─→ 15s Fast-Heartbeat One-Shot ExitPolicy v2 (70% @ +1.0R → BE +0.15R → runner >= 2.0R)
                ├─→ Stablecoin FX Bridge + Depeg Circuit Breaker (USDT / FDUSD / USDC)
                └─→ ExecutionLedger → execution_outcome_audit / llm_outcome_audit → Dashboard v2
```

- **Active Universe (5 symbols)**: `BTCUSDT`, `ETHUSDT`, `SOLUSDT`, `XAUTUSDT`, `ZECUSDT` (registered in `config/instruments.yaml`; adding a new symbol only requires editing `instruments.yaml`).
- **Retired Legacy Layer**: Step3 (`observation_read`) and Step4 (`strategy_decision/` 16 Python rule strategies) have been fully retired and removed (preserved in Git history).
- **Single Source of Truth Configs**:
  - `config/instruments.yaml` — universe, precision, `min_order_qty`, optional USD-stablecoin `execution_symbol` (`USDT` / `FDUSD` / `USDC`), maker/taker fees, `max_stablecoin_depeg_pct`.
  - `config/llm_strategy.yaml` — LLM provider/model/thinking, `light_gate:` thresholds & macro-bar cooldowns, `hard_guard:` rails.
  - `config/execution.yaml` — `taker_fee_rate` and `one_shot_exit:` parameters.
  - `config/system.yaml` & `config/timeframes/` — canonical data root (`data/live_fut_15m/`), active profile (`15m_1h_m15`), `cross_assets`.
  - `config/observation.yaml` — Step2 Observation indicators/levels/positioning config.
  - `config/forecast_inputs/` — 4 canonical 1h targets synthesized dynamically in code (optional `<spec_id>.yaml` overrides).

---

## Live & Paper Live Execution

- **Per-Symbol `LiveLoop`**: dedicated 15s heartbeat thread + non-blocking `async_cycle` worker so fill detection, OCO protection, and One-Shot management never stall behind TimesFM/LLM calls.
- **Paper Live vs Real Live**: identical decision, Light Gate, TimesFM, Hard Guard, sizing, and One-Shot logic; Paper Live uses `PaperBroker` + isolated `paper_live/` ledger and never touches Binance.
- **Named Multi-Presets & Batch Controls**: `/live` persists named presets in `<DATA_ROOT>/live_presets.json` (`Save`, `Save As…`, `Del`, `Start All`, `Stop All`), always gated by explicit confirmation listing every symbol, mode, cap, and risk %.
- **Fail-Closed Safety Invariants**:
  - Deterministic `newClientOrderId` (`bs_<ref>`) + `AmbiguousOrderError` query recovery.
  - Pre-cancel `protected(ok=False)` ledger write + multi-layer OCO / orig_sl fallback / emergency market close so no position is left naked.
  - `Stop` cancels unfilled resting entries only after the loop is quiescent and **never** auto-closes open positions or removes Binance OCO orders.
  - Symmetric stablecoin FX conversion + 0.5% depeg circuit breaker for `FDUSD`/`USDC` execution pairs.
- **Notifications**: HTML + plain-text Gmail alerts on every Live and Paper Live `ENTER` order intent (`src/notifications/order_email.py`).
- **Manual Margin CLI**: `scripts/manual_margin_order.py` (`status`, `otoco`, `oco`, `cancel`, `close`; default `--dry-run`, explicit `--execute`) sharing `src/execution/manual_margin.py` with `/tools` single-run OTOCO submission.

---

## Dashboard v2

```bash
./scripts/run_dashboard.sh
# or: python3 -m src.dashboard.server --host 127.0.0.1 --port 8123 --no-reload
```

- **`/overview`**: live status banner, actual & LLM audit KPIs, recent decisions & audits.
- **`/live`**: Paper Live / Live switcher, named multi-presets, `Start All` / `Stop All`, per-symbol lifecycle rail, position price lane (with BE badge), and sizing preflight.
- **`/tools`**: LLM Single Run (`api` or `chat_manual` prompt export/import, plus explicit-confirm independent OTOCO), TimesFM 1h risk forecast viewer/refresh, and Position Size calculator.
- **`/decisions`**: unified feed of `LLM live` and `LLM single-run` decisions with rationale, validation, facts, and linked outcome.
- **`/audits`**: Actual (Live / Paper) and LLM Counterfactual (`llm_outcome_audit`, incl. Single Run) audits with `Run LLM Audit`, `MANUAL` filter, and One-Shot two-leg exit timelines.
- **`/performance`**: Live-first (`Actual — Live` default) `4×2` KPIs, equity curve, `By Symbol` attribution bars, `TP / BE / SL / MANUAL` composition, One-Shot rate, and `LIMIT vs MARKET` breakdown.
- **`/data`**: live Runtime Brain cards (Profile, LLM, Light Gate, One-Shot ExitPolicy, Hard Guard), Instruments & Execution Pair table, and Pipeline & Artifact Health.
- **`/logs`**: structured `data/live_fut_15m/logs/app.jsonl` viewer (10-file rotation, quiet 2xx polling).

> Security note: Dashboard binds to `127.0.0.1` only. Never expose port `8123` publicly without adding authentication/CSRF protection.

---

## TimesFM 3.0 Forecast Runtime

TimesFM runs inside an isolated `.venv-forecast` environment via a **lazy persistent warm worker** (`src/pipeline/forecast/warm_worker.py`) serialized by cross-process `forecast_lock` (`<DATA_ROOT>/forecast.lock`):
- Keeps MLX weights warm across symbols, exits automatically after 10 minutes idle to free GPU memory, and falls back seamlessly to one-shot `python -m src.stages.forecast refresh` on any IPC error.
- Setup on a fresh checkout:
  ```bash
  python3 -m venv .venv-forecast && .venv-forecast/bin/pip install -e '.[forecast-mlx]'
  hf download google/timesfm-3.0-pytorch --revision 297aa8f81ab7e152fa70c00de64e2da596d50572 \
    --local-dir .models/timesfm-3.0-pytorch-297aa8f8
  ```

---

## Common Commands

```bash
# Validate all configs, instruments, LLM/Light Gate/Hard Guard/One-Shot, and dynamic forecast templates
python3 scripts/config_validate.py

# Run full unit test suite (SMTP globally blocked in tests/conftest.py)
python3 -m pytest -q

# Syntax-check all modular dashboard JS files
node --check src/dashboard/static/*.js

# Run LLM counterfactual audit across persisted Live + Single Run decisions
python3 -m src.stages.llm_outcome_audit --symbol BTCUSDT

# Manual Binance Cross Margin CLI (dry-run by default)
python3 scripts/manual_margin_order.py status --symbol BTCUSDT

# Safe data GC for old observation & orphan forecast JSON caches (dry-run by default)
python3 scripts/data_gc.py --keep-days 30
```
