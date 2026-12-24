# BinaryStar — deterministic trading + research

> Current snapshot: **2026-12-24**. Start with the docs index:
> [`docs/README.md`](docs/README.md) · current status:
> [`docs/IMPLEMENTATION_PROGRESS.md`](docs/IMPLEMENTATION_PROGRESS.md).
> The old 2026-12-22 README is at
> [`docs/archive/README-2026-12-22.md`](docs/archive/README-2026-12-22.md).

## Status

- Decision / execution path: **0-LLM deterministic**.
- Current live releases (2 symbols):

| symbol | release | strategy | side | priority |
|---|---|---|---|---:|
| BTCUSDT | `btc_pdva_r1` | `btc_pdva` | long+short | 10 |
| XAUTUSDT | `xaut_pdva_short_r1` | `xaut_pdva_short` | short-only | 10 |

ETH live binding was removed on 2026-12-24. ETH releases remain archived for research,
and ETH data/instruments are still retained in the broader data registry.

- **Paper Live + real Live** share the same decision/risk path; Paper uses a separate `paper_live/` ledger and no Binance orders.
- **ENTER order-intent email** is sent for both modes (Gmail SMTP, HTML + plain text; not TP/SL, not fill confirmation). See [`docs/notes/order-email-2026-12-23.md`](docs/notes/order-email-2026-12-23.md).
- `Stop` cancels an unfilled pending entry after the loop is quiescent; unresolved pending/position keeps the stopped card and blocks mode switching / same-symbol restart. No auto-close / no flatten.
- **No Arm/Disarm step**; live Start is per symbol after selecting Live. Dashboard is local-only (`127.0.0.1`); `DASHBOARD_TOKEN`/CSRF hardening is a known pending security item.
- Tests: **306 passed**; latest code includes the Forecast layer, TimesFM tools viewer/
  on-demand refresh, LLM single-run + live LIMIT submission + Decisions adapter,
  and the Step2 liquidation-estimate tests. See
  [`docs/IMPLEMENTATION_PROGRESS.md`](docs/IMPLEMENTATION_PROGRESS.md).
- Research status: Gate is still **in-sample**; current strategies are canaries, not out-of-sample validated. Read the review before real size: [`full-project-code-review-2026-12-23.md`](docs/reviews/full-project-code-review-2026-12-23.md).

## What the system is

- **Step1 data / Step2 Observation**: 15m decision grid + 1h macro; 0-LLM. Step2 also includes
  explicitly-labelled estimated liquidation clusters (not actual liquidation events).
- **Step3 observation_read**: retired; only `read_mode: none`.
- **Step4 strategy_decision / portfolio_decision**: deterministic single/multi-strategy selection.
- **Outcome audit**: `portfolio_outcome_audit` = selected-decision counterfactual; `execution_outcome_audit` = actual fills/fees.
- **Execution core**: `OrderIntent → ExecutionRunner → PaperBroker/BinanceMarginBroker → FixedSlTpPolicy → ExecutionLedger → Reconciler`.
- **Live loops**: `LiveLoop` per symbol; Paper Live uses `PaperBroker`, real Live uses `BinanceMarginBroker` (Binance Spot Margin Cross execution / USD-M futures data).
- **Dashboard**: `/overview`, `/live`, `/decisions`, `/audits`, `/performance`, `/data`, `/logs`, `/tools`.

## Data root — canonical and unified (2026-12-23)

Canonical root: **`data/live_fut_15m/`**, profile `15m_1h_m15`, `config/system.yaml data.root`.

| Symbol | observations | coverage (UTC) | 15m history | 1h history |
|---|---:|---|---:|---:|
| BTCUSDT | 69,549 | 2024-12-26 → 2026-12-24 | 71,156 | 17,789 |
| XAUTUSDT | 24,562 | 2026-04-09 → 2026-12-24 | 26,178 | 6,544 |
| ETHUSDT (research only) | 68,187 | 2025-01-08 → 2026-12-22 | 69,778 | 17,444 |

- BTC/ETH 720d observation caches were hardlinked from `data/research/*_fut_15m_720d` into the canonical live root; existing live observations were not overwritten.
- `data/live_fut_15m/ROOT_MANIFEST.json` (gitignored) records coverage, hashes and git SHA.
- New Gate records include `root_provenance` (root, observation count/first/last, hashes, git SHA).
- XAUT has only the available ~254d; do not describe it as 720d.
- Details: [`state-integrity-and-root-unification-2026-12-23.md`](docs/reviews/state-integrity-and-root-unification-2026-12-23.md).

## Current data layout

```text
data/
  live_fut_15m/                  # canonical live root (all symbols; 15m decision grid)
  research/
    btc_fut_15m_720d/            # BTC 720d research artifacts
    eth_fut_15m_720d/            # ETH 720d research artifacts
    sol_fut_15m_720d/            # SOL research (not live-bound)
    eth_fut_15m_2020_2026/       # old ETH long-history research root (archive candidate)
```

`data/` is gitignored. Research observations now share inodes with live root via hardlinks.

## Research workflow

- Every Gate verdict is recorded in `research/experiments.jsonl`; current Gate is in-sample and uncorrected for ~54k trials. Treat PASS as "eligible for frozen forward test", not production validation.
- 3–4 day/order frequency target was researched extensively; no high-frequency standalone configuration passed the exact Gate. Do not force frequency by relaxing the Gate.
- Missing: true OOS, order-flow / L2, real fill/slippage production validation. Paper Live is a forward-clock replay, not real execution proof.
- Use `scripts/research_audit.py` for audited runs; do not use lab scans as Gate evidence. See the review report for the next research plan.

## Execution / live rules

- One owner per symbol: open position owns the symbol; no new entry/reversal while open.
- `market` entries: new ENTER cancels older pending + new execution_ref. `limit` entries: resting limit is held until fill/timeout. Old pending `cancelled` is not actual audit.
- Fixed SL/TP via OCO; no live position timeout (research audit uses 72h standard and no-timeout runs).
- Risk base = cap if set, else account equity; risk default 1% (UI/config). Cap is also notional cap. No global/daily-loss halt; cap > equity can mean effective risk > chosen %.
- No daily-loss halt, no flatten-all; `Stop` does not auto-close a position.
- State-integrity fixes: broker reject → ledger `cancelled`; OCO idempotency via active-order check; Stop cancels pending; downtime fills/closes reconstructed from broker trades. Limitations: Paper restart with open position remains `missing_position` (safe blocked); no Reconcile/Flatten UI; live fee/avg-entry accounting still pending.

## Dashboard

```bash
python3 -m src.dashboard.server --host 127.0.0.1 --port 8123 --no-reload
```

- `/live`: Paper Live / Live mode switch; Start/Stop per symbol; no Arm/Disarm; mode switch locks while sessions are running or unresolved.
- `/audits` and `/performance`: research vs actual (live/paper) modes; paper actual is separate from live actual.
- Order-intent email samples: [`docs/samples/order-intent-paper.html`](docs/samples/order-intent-paper.html), [`docs/samples/order-intent-live.html`](docs/samples/order-intent-live.html).
- Security TODO: set `DASHBOARD_TOKEN` and add CSRF/Origin checks before exposing beyond localhost; never expose port 8123 publicly.

## Forecast layer — experimental Step 2F

- Strategy-independent prediction layer: `ForecastInputSnapshot → TimesFM Forecast → offline quality evaluation`.
- It reads Step1 raw data, not Step2 Observation. No deterministic Policy or
  order wiring exists; its forecasts appear only as context in LLM single-run.
- Design: [`docs/notes/design-step2f-forecast.md`](docs/notes/design-step2f-forecast.md)
- First report: [`research/forecast_eval/README.md`](research/forecast_eval/README.md)
- Read-only dashboard viewer: `/tools` → “TimesFM 风险预测” (GET
  `/api/tools/forecast?symbol=...`). It reads the latest stored TimesFM forecast cache and
  shows `range24` / `vol24/72` plus a separate market background snapshot; it never places orders or
  writes forecasts. Stale forecasts are explicitly marked.
- “拉取最新行情并预测” button → POST `/api/tools/forecast/refresh?symbol=...`: first calls
  Step1 `ensure_history` to pull missing 1h/15m klines + derived, rebuilds the latest 15m
  Observation for market context, then picks the latest **closed** 1h bar, builds the existing
  immutable snapshot, and runs the same forecast stage for the four risk-target specs.
  It uses `FORECAST_PYTHON` if set, otherwise `.venv-forecast/bin/python`. If the bar is
  already forecast and wall-clock current, it returns `already_latest`; no order or strategy
  state is changed.
- Local research model weights (gitignored): `.models/timesfm-3.0-pytorch-297aa8f8/`.
  TimesFM 3.0 weights are non-commercial/non-production; do not bind them to live.
- Use a separate ML environment: `python3 -m venv .venv-forecast && .venv-forecast/bin/pip install -e '.[forecast-mlx]'`.
  A fresh checkout can populate the pinned local checkpoint with
  `hf download google/timesfm-3.0-pytorch --revision 297aa8f81ab7e152fa70c00de64e2da596d50572 --local-dir .models/timesfm-3.0-pytorch-297aa8f8`.
  Then run `python -m src.stages.forecast run --spec <id> --model <id> --from <ISO> --to <ISO>`
  and `python -m src.stages.forecast evaluate --spec <id> --model <id> --stride-hours <h> --output <json>`.

## LLM single-run research (v0)

- `/tools` → “LLM 单次策略” → **LLM single run**: fetches the latest 1h/15m data,
  prepares the Step2 market snapshot and the four TimesFM forecasts at one
  information cutoff, calls DeepSeek Flash once, and shows `HOLD` or a
  `LIMIT` proposal with separate Python facts and deterministic sizing. A
  `LIMIT` ticket can be submitted **live** only after the user ticks the
  confirmation in the in-page popup. It is sent as an independent
  Binance Spot Margin OTOCO: a working LIMIT entry plus a post-fill OCO at
  TP/SL for exactly the ticket qty. The independent sender does not check or
  alter existing positions and does not enter the normal LiveLoop. HOLD places
  nothing and the LLM run does not write StrategyDecision / PortfolioDecision.
- **Channel** (config default + per-page override):
  `channel: chat_manual` in `config/llm_strategy.yaml`; UI Channel can switch
  to **API**. Chat manual never calls the API: it saves an
  `llm_strategy_chat_request/v1` with the same frozen prompt/input, gives a
  copy/download prompt bundle for any chat UI, then imports the pasted raw
  reply through the same validator/facts/sizing/record path. See
  [docs/notes/design-llm-strategy-single-run.md](docs/notes/design-llm-strategy-single-run.md#14-chat_manual-channel-2026-12-24).
- **Risk % / Cap USDT** are entered on Tools per run, matching `/live`:
  Risk % defaults to 1.0, Cap USDT defaults to 500 and is required for
  single-run (no live equity lookup), and
  `risk_budget = cap_usdt * risk_pct / 100`. `taker_fee_rate` is
  read-only from `config/execution.yaml`; there is no account sizing block in
  `config/llm_strategy.yaml`.
- Tools section order: **LLM 单次策略 → TimesFM 风险预测 → Position size**.
  Both the LLM and TimesFM Symbol selects default to **BTCUSDT** and have no
  blank `—` option; Position size keeps its generic blank option.
- Python validation is advisory in the ticket/popup and never removes the
  submit button; the execution layer's unavoidable OrderIntent/broker checks
  still apply. A run_id can be submitted at most once (submission-record
  enforced); only a verified no-order rejection marked `retryable` may retry
  the same ticket. A normal live strategy session or an existing broker
  position does not block this independent OTOCO ticket.
- Each run is saved as `llm_strategy_run/v1` under
  `data/live_fut_15m/<SYMBOL>/llm_strategy_run/` with the exact request
  messages, raw response, hashes, validation, facts and sizing.
- Live confirmations are saved as `llm_strategy_live_submission/v1` under
  `data/live_fut_15m/<SYMBOL>/llm_strategy_submission/`.
- The Decisions page includes LLM runs via a read-only adapter: `LIMIT` maps to
  the common `enter`, `HOLD` to `hold`, and the raw `LIMIT/HOLD` label stays
  visible. Source filter includes **LLM single-run**; its detail keeps the LLM
  rationale, validation and live-submission state. Deterministic sizing stays
  on the Tools ticket (not in the Decisions detail). OTOCO fill state lives in
  the submission record; it is not yet wired into `execution_outcome_audit`.
- Design: [`docs/notes/design-llm-strategy-single-run.md`](docs/notes/design-llm-strategy-single-run.md).
  Config: `config/llm_strategy.yaml`; prompt: `config/prompts/llm_strategy_v1.md`.
- Requires `DEEPSEEK_API_KEY`. v1 uses `thinking: enabled`, `reasoning_effort:
  high`, and a 65,536-token completion budget so the model can reason before
  returning the JSON decision; the token parameter is recorded per run.

## Common commands

```bash
python3 -m pytest -q
python3 scripts/config_validate.py

# research audit (example)
python3 scripts/research_audit.py --root data/live_fut_15m --symbol ETHUSDT \
  --config research/step14_eth_reset/configs/eth_fund_short.yaml \
  --sequence-strategy research/step14_eth_reset/strategies/eth_fund_short.py:eth_fund_short \
  --split full --timeout-hours 0

# Gate (requires config/sequence/exchange-info)
python3 scripts/experiment_gate.py --symbol BTCUSDT \
  --config config/strategies/btc_pdva_r1.yaml \
  --sequence-strategy research/step13_btc_reset/strategies/btc_pdva.py:btc_pdva_r1 \
  --exchange-info research/diagnostics/2026-12-21/btc_exchange_info.json \
  --root data/live_fut_15m --label <label>
```

## Reports / archive

- [Full review + R&D report](docs/reviews/full-project-code-review-2026-12-23.md)
- [State fixes + root unification](docs/reviews/state-integrity-and-root-unification-2026-12-23.md)
- Old README archive: [`docs/archive/README-2026-12-22.md`](docs/archive/README-2026-12-22.md)
- Old 30m reports in `research/step4/` remain historical only; old 30m roots were removed.
