# Current workflows — 2026-12-24

> This is the single map for **what runs today**. See
> [../IMPLEMENTATION_PROGRESS.md](../IMPLEMENTATION_PROGRESS.md) for status and
> gaps, and [../README.md](../README.md) for the documentation index.

## 1. Layers and ownership

```text
Step1 raw history (klines + derived)
   ├─→ Step2 Observation (蒸馏/state, strategy-agnostic)
   │        └─→ Step4 Python strategy → decision (strategy_decision / portfolio_decision)
   │                                              └─→ OrderIntent → ExecutionRunner → broker
   └─→ Step2F ForecastInput → TimesFM → Forecast (quantiles only)
                                                └─→ context for LLM single-run
LLM single-run → HOLD / LIMIT proposal → (explicit confirmation) → independent OTOCO sender → Binance margin
(working LIMIT → post-fill OCO TP/SL, qty = ticket qty; separate from LiveLoop/ExecutionLedger)
```

Step2 Observation is state, not an action. Step2F Forecast is distribution, not
a direction or order. The Python Step4 strategy is deterministic 0-LLM. The LLM
single-run is a separate proposal source; it does not write
`strategy_decision`/`portfolio_decision`.

## 2. Main live Python workflow (real Live / Paper Live)

```text
LiveLoop.tick (per symbol, default 15s)
  ├─ Live: run_decision_cycle
  │    ensure_history(symbol, last ~3 days)
  │    observation.run(timestamp)
  │    strategy_decision.run(timestamp)   # if >1 release: portfolio_decision
  │
  ├─ decision_source_for(symbol)
  │    portfolio_decision if present else strategy_decision,
  │    filtered to decisions at/after the session start
  │
  ├─ ExecutionRunner
  │    DecisionView → OrderIntent → sizing → broker
  │    ExecutionRunner reconciles, protects, expires, records ledger
  │
  └─ broker (PaperBroker or BinanceMarginBroker)
        fill → OCO/SL-TP policy → execution_outcome_audit
```

- `LiveLoop` has one thread, broker, runner, ledger per symbol; one owner per
  symbol. The independent LLM OTOCO ticket is not part of that model.
- Current profile is `15m_1h_m15`: 15m decision grid, 1h macro.
- `strategy_decision.run` writes `strategy_decision` for a single release and
  `portfolio_decision` for multi-release selection. `decision_source_for` uses
  portfolio when present else single.
- Current live bindings: BTCUSDT → `btc_pdva_r1`; XAUTUSDT → `xaut_pdva_short_r1`.
- Paper Live uses the same chain with `PaperBroker` and a separate paper ledger.
- There is **no Arm/Disarm step** anymore; Start is per symbol and live
  credentials are required. There is no global daily-loss halt / flatten-all.

## 3. Step2 Observation / 蒸馏 workflow

```text
Step1 window (15m/1h klines + derived history)
  → observation builder (config/profile hash)
  → observation/<ts>_<key>.json
```

- `src/stages/observation.py` (`obs_stage.run`) reads current Step1 raw data;
  no future data.
- Slices: `context`, `timeframes` (micro/macro), `levels`, `positioning`,
  `liquidation_estimates`, `cross_asset`, `regime`, `quality`.
- It computes indicators, structure/levels, VP, positioning, cross-asset
  relations, regime flags, events/patterns; no strategy/action/order.
- `liquidation_estimates` is an **estimate** from OHLCV/OI/taker flow, not
  observed liquidation events.
- Spec: [design-step2-observation.md](design-step2-observation.md) and
  [design-liquidation-estimates.md](design-liquidation-estimates.md).
- Step3 `observation_read` (LLM visual read) is retired; current `read_mode:
  none`. Do not restore from archive without a new design.

## 4. TimesFM / Step2F forecast workflow

```text
Step1 raw history
  → ForecastInput snapshot (exact point-in-time numeric input)
  → TimesFM 3.0 (research backend)
  → Forecast artfact with q10..q90
  → /tools read-only viewer
```

- `src/pipeline/forecast/`: `input.py`, `runner.py`, `targets.py`, `view.py`,
  `evaluation.py`, `ondemand.py`.
- Inputs come from Step1 raw data, **not** Step2 Observation.
- Four current single-run forecast targets: `range_24h`, `volatility_24h`,
  `volatility_72h`, `range_72h` (final-horizon 9 quantiles only in LLM input).
- Range targets are non-directional realized high/low span; volatility targets
  are hourly RMS. They are not price direction, TP/SL bounds or path
  probabilities.
- Existing evidence is research-only: one supervised candidate
  `XAUTUSDT range_24h`; no target is approved as a Policy rule. See
  [design-timesfm-system-integration.md](design-timesfm-system-integration.md)
  and `research/forecast_eval/README.md`.
- The Tools forecast path is **on demand** (not a continuous scheduler):
  `POST /api/tools/forecast/refresh?symbol=...` calls existing Step1/obs context
  prep, selects the latest closed 1h bar, builds a snapshot and runs the
  forecast stage via `.venv-forecast` (or `FORECAST_PYTHON`).
- No forecast target writes StrategyDecision or orders directly. Step2F values
  appear as context inside LLM single-run input.

## 5. LLM single-run workflow

```text
POST /api/tools/llm-strategy/single-run?symbol=...
  → refresh_forecast_view (fetch latest + Step1/obs context)
  → prepare observation at decision cutoff
  → LLMStrategyInput/v1 (frozen JSON)
  → one DeepSeek Flash call (thinking=high; no tools)
  → strict JSON → structural validation (advisory)
  → facts + deterministic sizing
  → llm_strategy_run/<cutoff>_<run_id>.json
```

Input: eight Step2 slices, 48×1h + 32×15m recent bars, four forecast target
final-horizon quantiles (display units), account context, provenance/hash.

Output: `HOLD` or one resting `LIMIT` with
`side / limit_price / stop_loss / take_profit / valid_for_hours`, a rationale,
and a record-only `confidence` (0–1, self-reported; validation does not read
it; never used for sizing, filtering, ranking, or gating). No qty from the LLM.
Validation warnings do not remove the ticket or block submission; the LLM
values are never auto-edited.

**Independent live OTOCO submission path (not paper):**

```text
user clicks 「提交 Live LIMIT + OCO」 → confirmation modal
  → POST /api/tools/llm-strategy/submit-live
  → shared ticket builder: OrderIntent (limit) + preview_sizing
  → BinanceMarginClient.place_otoco_order_response
  → working LIMIT entry + post-fill OCO (TP/SL), both quantities = ticket.qty
```

- One `run_id` submits at most once (a verified no-order `retryable`
  rejection is the exception); submission record is
  `llm_strategy_live_submission/v1`.
- The independent sender does not read or modify the broker position. Existing
  BTC/margin positions are external and do not block the ticket. The OCO
  pending quantity is exactly this ticket's qty; existing quantity is not
  protected or changed by it. It does not start a manual LiveLoop and must not
  write the live `execution/ledger.jsonl`.
- `valid_for_hours` becomes an absolute expiry from decision cutoff. The OTOCO
  working order is GTC; the submission monitor cancels an unfilled working
  ticket at expiry. A partially filled working order is flagged for manual
  protection rather than cancelled into an unprotected partial position.
- `risk_pct` (Risk %, default 1.0) and `cap_usdt` (Cap USDT, default 500, required) are
  Tools inputs at run/prepare time, frozen into `account_context`; `risk_budget`
  is derived (`cap_usdt * risk_pct / 100`), not LLM output. `taker_fee_rate`
  remains read-only from execution config. Legacy records with
  `risk_budget_usdt/max_notional_usdt` are still readable.
- OTOCO submission state is stored with the submission (`order_list_id`,
  working order id, list/working status, filled qty/price). Status is refreshed
  from Binance and the background monitor runs while a ticket is pending or
  filled. The old manual-only LiveLoop submission code is removed; ordinary
  live strategy one-position rules are unchanged.
- An existing submission normally blocks the same run. An explicitly
  `retryable: true` rejected submission (verified no order was sent, e.g. the
  2026-12-24 orphan false-filled incident) may reuse the same ticket through
  the OTOCO sender after a fresh confirm; the new record keeps `retried_from`.
- No real-money canary of this path has been performed; tests use fake brokers.

### Channel switch — API vs chat_manual

`config/llm_strategy.yaml` has a default `channel: chat_manual`; the Tools
Channel select can override per run (API or Chat manual). Both the LLM and
TimesFM Symbol selects default to BTCUSDT and contain no blank option.

```text
API:       single-run → DeepSeek API → finalize → llm_strategy_run
chat_manual:
  prepare-chat → llm_strategy_chat_request (awaiting_chat)
       → [copy/download bundle, paste into any chat, paste raw reply back]
       → import-chat → finalize (same parser/validator/facts/sizing)
       → llm_strategy_run (transport.kind=chat_manual)
```

- `POST /api/tools/llm-strategy/prepare-chat?symbol=...` uses the same
  `refresh_forecast_view` + Step2 input path; it never calls an LLM API.
- The bundle wraps the unchanged `llm_strategy_v1` system prompt plus the same
  frozen input JSON; `input_hash`, `prompt_hash`, `request_hash` are identical
  to the API plan. `chat_bundle_hash` records the actual copied text.
- `POST /api/tools/llm-strategy/import-chat` accepts the raw reply
  (`{symbol, request_id, raw_text}`); it never switches channel for the
  request. Optional provider/model/chat-url labels exist only for API callers,
  not the standard UI (chat can be any LLM).
- A pending chat request also freezes its `account_context` (Risk % / Cap
  USDT) into the prompt/input. The UI shows that frozen value and warns when
  the current top inputs differ. Import always uses the request snapshot; to
  apply new inputs, prepare a new chat prompt/request first.
- Pending requests are resumable after reload via
  `GET /api/tools/llm-strategy/latest` (`channel`, `chat_request`).
- `/latest` and `list_runs` order by `decision_as_of_ms` (then `created_at`,
  `run_id`), not file mtime: importing an old chat request never becomes the
  newest decision.
- Chat record transport is `{"kind":"chat_manual","request_id":...,
  "chat_bundle_hash":...,"usage":null}` (optional labels only if supplied).
  `model.id` is `chat_manual`; the configured API model label is kept as
  `model.configured_model` (not displayed as the chat model). Chat records
  hide model/thinking-high in UI; legacy records with old `model.id` are shown
  as `chat manual · model unknown`. `run_id` is the request_id
  (`chat_<hex>`) so API and chat results never share the same record.
- One request can be imported once; invalid JSON is saved as an invalid record
  (no retry/reimport is silently performed).
- Chat records feed the same Decisions adapter and the same confirmed live
  submission path.

## 6. Audit workflow

### 6.1 Research counterfactual (`portfolio_outcome_audit`)

```text
portfolio_decision (selected) / strategy_decision (enter)
  → selected_from_payload
  → simulate_selected: future raw bars, fixed SL/TP, timeout, fees/slip
  → resolved portfolio_outcome_audit artifact
```

- `basis=selected_decision`, `counterfactual=true`.
- This is not actual fill truth; it does not read execution owner/busy state.
- `dashboard /api/audits/run` runs `audit_symbol(source="auto")` for the
  current Python decision source.
- Current LLM single-run **has no counterfactual audit generator**.

### 6.2 Actual execution (`execution_outcome_audit`)

```text
LiveLoop / ExecutionLedger (actual fills, exits, fees)
  → execution_outcome_audit (basis=executed_order)
```

- Separate from the research counterfactual and from Paper Live's separate
  ledger.
- `source_key` is the submitted decision_ref. For an LLM live order that is
  `llm_strategy_run:<run_id>`, so the Decisions page links its actual audit to
  the corresponding LLM run automatically.
- Dashboard `/api/audits` and `/api/performance` expose research vs actual and
  live/paper where applicable.

## 7. Dashboard / Decisions adapter

- `/api/decisions` merges Python `strategy_decision` + `portfolio_decision` and
  LLM proposals via a read-only adapter.
- Source filter: All / Strategy / Portfolio / LLM single-run.
- For LLM: raw `LIMIT` → common `action=enter`, `HOLD` → `hold`; original
  `source_action` and the `LLM single-run` badge remain visible.
- Key: `llm_strategy_run:<run_id>` = execution `decision_ref`.
- LLM rows have no portfolio priority/suppression and are not “selected”.
- Detail shows LLM order, rationale, validation, sizing, live submission,
  audit, provenance. `/tools` still contains the full run/input raw view.
- Per source+timestamp the latest run is kept; old same-cutoff duplicates are
  hidden.
- Historical XAUT `portfolio_decision` artifacts no longer hide newer
  `strategy_decision` records (the Decisions log now merges both Python
  sources).

## 8. Auxiliary / alternative flows (“alt flows”)

There is no module/command literally named `alt_flow` in this repository.
These are the actual side/alternative flows beside the main live loop:

1. **On-demand forecast refresh** — Tools POST refresh: Step1 update + context
   observation + latest closed 1h snapshot + TimesFM; writes forecasts, no order.
2. **On-demand LLM single-run** — one frozen input, one model call; optional
   explicit live LIMIT submit; not part of the scheduled local strategy cycle.
3. **Independent LLM OTOCO ticket** — after explicit confirmation, a working
   margin LIMIT plus post-fill OCO for exactly the ticket qty; separate from
   LiveLoop/ExecutionRunner and unaffected by existing broker positions.
4. **Paper Live** — same loop with PaperBroker and separate paper ledger.
5. **Offline research harness/Gate** — `scripts/research_audit.py`,
   `scripts/experiment_gate.py`; no live side effects; recorded in
   `research/experiments.jsonl`.
6. **Historical paper replay** — `POST /api/paper/replay` (API-only) for
   replaying saved decisions/history; not a real-money flow.
7. **Audits** — research counterfactual via `/api/audits/run`; actual audit
   automatically follows the execution ledger.
8. **Data refresh/backfill** — `ensure_history` and stage CLIs; runs on demand.

## 9. Artifact map (canonical root `data/live_fut_15m/`)

```text
<SYMBOL>/history/{15m,1h}.jsonl              Step1 raw
<SYMBOL>/history/derived/…                   OI/funding/LS/taker derived
<SYMBOL>/observation/<ts>_<key>.json           Step2 Observation
<SYMBOL>/strategy_decision/<ts>_<key>.json     Python strategy decision
<SYMBOL>/portfolio_decision/<ts>_<key>.json    Python portfolio decision
forecast_input/<input_spec>/<ts>_<key>.json    frozen forecast input
forecast/<model_profile>/<ts>_<key>.json       TimesFM quantiles
<SYMBOL>/execution/ledger.jsonl                execution facts
<SYMBOL>/portfolio_outcome_audit/…             counterfactual audit
<SYMBOL>/execution_outcome_audit/…             actual audit
<SYMBOL>/llm_strategy_run/<ts>_<run>.json      LLM proposal record
<SYMBOL>/llm_strategy_submission/<run_id>.json confirmed live submission
logs/app.jsonl                                 structured logs
```

## 10. Verification commands

```bash
python3 -m pytest -q
python3 scripts/config_validate.py

python3 -m src.stages.history --help
python3 -m src.stages.observation --help
python3 -m src.stages.strategy_decision --help
python3 -m src.stages.portfolio_outcome_audit --help
python3 -m src.stages.forecast --help
python3 scripts/research_audit.py --help
python3 scripts/experiment_gate.py --help
```
