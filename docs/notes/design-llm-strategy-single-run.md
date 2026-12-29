# LLM Strategy Contract & Single-Run Architecture

> Synced: **2026-12-30** · Code source of truth: `src/pipeline/llm_strategy/` (`contract.py`, `input.py`, `validation.py`, `runner.py`, `live_decision.py`, `chat.py`, `light_gate.py`) + `config/llm_strategy.yaml` + `config/prompts/llm_strategy_v1.md`.

## 1. Core Boundary (`Default to HOLD`)

- **No Python directional rules**: Python prepares zero-lookahead facts, runs local TimesFM volatility/range forecasts, enforces deterministic math rails, and executes orders. The LLM performs synthesis and emits either `HOLD` or one explicit trade plan (`LIMIT` or `MARKET`).
- **Contract boundary**: Both **Live Loop** (`1h` macro cadence, Light Gate pre-filtered) and **`/tools` Single Run** (`api` or `chat_manual`, no Light Gate) emit the same immutable `llm_strategy_run/v1` record.
- **Hot-reloaded prompt**: `runner.py:load_prompt_text()` reads `config/prompts/llm_strategy_v1.md` fresh per run and records `prompt_hash` for exact reproducibility.

## 2. Input Contract — `LLMStrategyInput/v1`

Built by `src/pipeline/llm_strategy/input.py` with strict zero-lookahead cutoff (`cutoff_ms`):
1. **8-slice Step2 Observation**: trend/regime, momentum, volatility, volume profile (`POC/VAH/VAL`), structure & prior-day levels, estimated liquidation clusters, futures positioning (funding, OI, L/S, taker), and cross-asset peers (`BTC` / `XAUT`).
2. **Recent bars & HTF context**: recent `15m` / `1h` candles plus rolling `4h` HTF summary.
3. **TimesFM 3.0 risk quantiles** (`include_forecast=True` in Live; optional `--no-forecast` in offline eval): non-directional `24h` & `72h` `log_range` and `log_rv` quantiles (`q10/q50/q90`). Never treated as directional price targets.
4. **Execution cost & account context**: `maker_fee_rate`, `taker_fee_rate`, `sl_slippage_bps`, `risk_pct`, `cap_usdt` / equity risk base, and `execution_symbol` (e.g. `BTCUSDT -> BTCFDUSD`).

## 3. Output Contract (`HOLD | LIMIT | MARKET`)

Structured JSON enforced via Gemini `responseSchema` (and validated in Python for all providers including DeepSeek fallback & `chat_manual`):
- `reference_price`: numeric reference price from `LLMStrategyInput`
- `action`: `"HOLD"` | `"LIMIT"` | `"MARKET"`
- `order`: `null` when `action == "HOLD"`, otherwise an object:
  - `side`: `"long"` | `"short"`
  - `limit_price` (required for `LIMIT`; omitted/null for `MARKET`)
  - `stop_loss`, `take_profit`
  - `valid_for_hours` (required for `LIMIT`; integer/numeric `<= 72`)
- `confidence` *(optional, record-only; never used in sizing)*
- `rationale`: concise natural-language justification citing objective market facts

## 4. Structural Validation, Facts, Sizing & Hard Guard

Every non-`HOLD` response passes two deterministic Python layers (`validation.py`) before producing an `OrderIntent`:
1. **Structural Validation + Facts + Sizing**:
   - Strict price geometry (`SL < Entry < TP` for `long`, `TP < Entry < SL` for `short`), non-crossing `LIMIT` check, Decimal lot sizing (`step_size`, `min_qty`, `MIN_NOTIONAL`), and `fee_r` / `rr_gross` / `rr_net` computation.
2. **Unattended Hard Guard (`config/llm_strategy.yaml -> hard_guard`)**:
   - `fee_r <= 0.25`
   - `rr_gross >= 1.0` and fee/slippage-adjusted `rr_net >= 0.85`
   - `stop_distance_pct <= 25.0`, `limit_distance_pct <= 15.0`
   - `MARKET` freshness TTL (`max_market_age_seconds <= 300`) & `LIMIT` validity ceiling (`max_limit_valid_macro_bars: 24.0`, scaling with active macro bar, e.g. `24h` on `15m/1h`, `96h` on `1h/4h`)
   - Blocked orders are persisted as `HOLD` in the post-guard `DecisionView` with explicit `hard_guard:*` reason codes while retaining the raw LLM proposal for counterfactual auditing.

## 5. Persistence — `llm_strategy_run/v1`

Saved under `data/live_fut_15m/<SYMBOL>/llm_strategy_run/<UTC_ts>_<run_id>.json` (e.g. `20261229T060000Z_<run_id>.json`):
- `transport`: `{kind, mode}` (`kind`: `"live_loop"` | `"api"` | `"chat_manual"`; `mode`: `"live"` | `"paper"` on `live_loop` runs)
- `model`, `prompt_id`, `prompt_hash`, `input_hash`, `request_hash`, `config_fingerprint`, `provenance`, `runtime_ms`
- `response`: `{raw_text, reasoning_text, finish_reason, usage, response_id, latency_ms}`
- `decision`: parsed JSON proposal (`{reference_price, action, order, confidence, rationale}`)
- `validation`, `facts`, `sizing`, `hard_guard`

## 6. `chat_manual` & Independent Manual OTOCO (`/tools`)

- **`chat_manual` workflow (`src/pipeline/llm_strategy/chat.py`)**: builds the exact `LLMStrategyInput/v1` + system prompt bundle so you can copy it into any external LLM UI and paste the JSON response back through the identical validator/facts/sizing/persistence pipeline.
- **Manual OTOCO isolation (`src/execution/manual_margin.py`)**: `/tools` allows explicit-confirm submission of a **single-run** `LIMIT` plan as a Binance Cross Margin OTOCO (`LIMIT` entry + `OCO` SL/TP), stored separately in `llm_strategy_submission/`. It strictly rejects `live_loop` runs so manual tickets never collide with automated `LiveLoop` ledgers.
