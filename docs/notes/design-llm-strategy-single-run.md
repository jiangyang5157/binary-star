# LLM Strategy — single-run design (v0, discussion draft)

> 2026-12-24 · status: **design only**, not implemented, no live/orders.
>
> This is a deliberate new research track: let an LLM interpret the full
> point-in-time dataset itself, instead of naming a strategy/template or
> requiring an existing rule strategy to emit a proposal. Each run is one
> frozen snapshot → one LLM call → one structured candidate decision.
> Nothing in this document changes `StrategyDecision`, `PortfolioDecision`,
> `OrderIntent`, execution, or any live binding.

## 1. Goal / non-goals

### Goal

Add a **"LLM single run"** button to the local Tools page:

1. fetch the latest data up to the most recent closed 1h bar;
2. prepare Step2 Observation and the four current Step2F forecasts for that
   exact information cutoff;
3. construct one deterministic `LLMStrategyInput` from them;
4. call DeepSeek Flash once with a frozen, minimal policy contract;
5. record and show a JSON decision: **`HOLD`** or **one LIMIT plan with SL/TP**;
6. validate only mechanical/order-format constraints and preserve provenance.

The point is to find out what the model can discover from our data when we do
not give it a strategy menu. The single-run output is a **research proposal**,
not an order.

### Non-goals for this version

- No live order, no simulated submission, no `OrderIntent`, no change to any
  StrategyDecision / portfolio / execution / live binding.
- No strategy templates, named setups, indicator recipes, direction gates, RR
  thresholds, confidence scores, or critic/debate loop.
- No quality evaluation yet; first make the pipeline, input and output clean
  and inspectable. Evaluation (fill model, fees, folds, OOS) comes later.
- No automatic looping. One click = one frozen 1h state = one LLM call.
- No screenshot/image in v1. Text-only first; image ablation is future work.

## 2. What main taught us (read-only, `main@707958013`)

### 2.1 Current main: LLM classifier → deterministic geometry/veto

`main` has gone through a refactor. Its current separation:

- LLM returns only `{direction, template, thesis}`. It **never outputs price,
  size, or risk**.
- Python `geometry_builder` builds entry/tp/sl; `veto_chain` (V1–V5),
  `MathFactChecker` (blocking) and a 4-factor confidence score are deterministic.
- A Sniper gate filters when to call the LLM; classifier is one call
  (`temperature=0`), with `strategy_intent`, observation JSON, and precomputed
  regime states as input.
- A session record stores `{final_decision, pipeline:{classifier, veto,
  math_check}, observation, metadata:{version_control, config_snapshot}}`.
  Prompt/hash/commit are recorded; planning vs auditing is reconstructable.
- The old multi-round planner + Critic LLM was removed. The main docs say the
  old design had 18 CRITIC_CODES / 19 repair tags and was too bloated, with
  authority inversion and prompt drift. **Current main has no LLM critic.**

### 2.2 What is worth borrowing

| Idea | Why we keep it |
|---|---|
| one call, one frozen decision | cheap, replayable, no multi-round drift |
| explicit authority boundary | the experiment is isolated from live execution |
| store the whole evidence chain | `decision → observation refs → prompt/model → raw response` |
| JSON-only decision with a tiny schema | machine-checkable and debuggable |
| `thesis` as a short rationale | useful for later error analysis, not treated as hidden reasoning |
| provenance in the record | prompt hash, model, input hash, cutoff, observation/forecast keys |
| HOLD is a first-class action | previous pilot traded too much despite mediocre outlook |
| structured data, not prose rules | fewer rules, more room for the model to discover |

### 2.3 What we deliberately do not copy

- **The old Critic / debate loop** (18 codes, 19 repairs, multiple rounds).
  Too much procedural logic for a discovery experiment.
- **The old Session Analyst free-text planner's authority inversion**: the
  previous implementation let LLM prices survive even when math was broken.
  We keep LLM price authorship, but only in a **read-only research artifact**
  and with mechanical validation. Never live.
- **The template menu + deterministic geometry + confidence formula**.
  Those encode a strategy. We want the model to discover its own structure.
- **Sniper gates / confluence / pre-LLM thresholds**. Not needed for a manual
  single run; adding them now would reduce the visible decision surface.
- **Precomputed `IS_*`/`HAS_*` strategy states as instructions.** They can bias
  the model toward main's old strategy ideas. Keep factual Step2 regimes, but
  do not feed a strategy checklist.

### 2.4 Our prior LLM-as-strategy pilot: remembered failure, not a reason to add rules

Archived record:
[design](../archive/legacy-2026-12/notes/design-llm-strategy-and-evolution.md),
[pilot](../archive/legacy-2026-12/notes/exp-llm-strategy-pilot.md).
It used a ~9.8k-char prompt, 545 8h-grid calls, BTC only, `deepseek-flash`,
temperature 0.2, with a master prompt + a VP strategy brief + hard geometry
validator. Results: HOLD only 17%; 397 accepted orders / 117 closed;
**no_fill 70%**; net −24.98R, fees +26.42R; directions below base.

Lessons for this design:

- HOLD must be explicitly legitimate; do not force a trade at every snapshot.
- A far-away limit can look good and never fill: fill semantics must eventually
  be evaluated (fees / no-fill / expiry), but **do not encode reward rules now**.
- Do not add a pile of restrictions to a prompt to compensate. First observe
  what the model chooses with a minimal contract; add constraints only from
  measured failure modes.

## 3. Design principles

1. **One decision time, one snapshot.** Every input field refers to the same
   1h information cutoff. No data after the cutoff.
2. **Data, not strategy.** No template list, no required indicators, no
   `direction` mandates, no pre-written entry/exit rules. The model may choose
   any setup it sees in the observations and forecasts.
3. **Minimal output.** `HOLD` or one `LIMIT` order with side, limit, SL, TP,
   validity. No size, leverage, confidence theater, multi-leg orders.
4. **Only mechanical validation.** Code checks structure, finite numbers, and
   order direction; it does not decide whether the trade idea is good.
5. **Record first.** Save exactly what the model saw, what it returned, what
   we validated, and the identities of the input artifacts.
6. **No execution path.** The entire feature is read-only research. No
   `OrderIntent`, no execution, no strategy/live binding.

## 4. Single-run workflow

```text
Tool button: "LLM single run" (symbol)
  │
  ├─ 1. fetch / ensure data       Step1 15m + 1h + derived → latest closed 1h
  ├─ 2. ensure Step2 Observation  latest snapshot at the same cutoff
  ├─ 3. ensure Step2F Forecasts   four current targets at the same cutoff
  ├─ 4. build LLMStrategyInput    frozen; hash; no mutation of source artifacts
  ├─ 5. call LLM ×1               DeepSeek Flash, JSON mode, no tools
  ├─ 6. parse + mechanical validate
  └─ 7. persist run record        return candidate decision + provenance
```

The fetch + Step2 + Step2F work should reuse the existing on-demand refresh
path (the same path as "拉取最新行情并预测"), not a second implementation.
The UI should show stages (`fetching → observation → forecast → LLM → saving`)
and must stop before the LLM call if the data/snapshot isn't actually current.

### 4.1 Time contract

Use the **information cutoff**, not the bar's open time, as the public
decision time:

```text
latest closed 1h bar: open_time T, close = T+1h
information_cutoff  : T+1h
latest 15m bar      : open_time = cutoff−15m, closes at cutoff
```

Step2 Observation's `ts` is the last 15m bar's open; its actual information
time is `observation.ts + 15m`. So the current `context.as_of 04:45` and
`Step2F cutoff 05:00` are the **same information moment**, not stale/future.
The LLM input calls this moment `decision_as_of_ms` and includes:

```json
"decision_as_of_ms": 1798088400000,
"observation_bar_open_ms": 1798087500000,
"information_cutoff_ms": 1798088400000
```

Invariants before the call:

- `latest_1h_bar.open_time + 1h == information_cutoff_ms`;
- `observation.ts + 15m == information_cutoff_ms`;
- every included forecast has the same `information_cutoff_ms`;
- all forecasts used are the final horizon of their spec (24h or 72h target).

If these fail, do not pass the state to the LLM as current.

### 4.2 Where it lives

New research-only namespace (names indicative, not yet implemented):

```text
src/pipeline/llm_strategy/   input builder, model call, validator, record
data/live_fut_15m/<SYMBOL>/llm_strategy_run/<cutoff>_<key>.json
API: /api/tools/llm-strategy/single-run
```

It is **not** `src/pipeline/strategy_decision/` and does not create
`strategy_decision`, `portfolio_decision`, `order_intent` or `execution`
artifacts. If the experiment later succeeds, a separate promotion decision is
needed.

## 5. Input — `LLMStrategyInput/v1`

### 5.1 Structure

Conceptual payload (fields can be trimmed after seeing token usage):

```json
{
  "schema": "llm_strategy_input/v1",
  "symbol": "XAUTUSDT",
  "timeframe": "1h",
  "decision_as_of_ms": 1798088400000,
  "information_cutoff_ms": 1798088400000,
  "observation_bar_open_ms": 1798087500000,
  "reference_price": 3624.16,
  "observation": {
    "timeframes": {"micro": {}, "macro": {}},
    "regime": {},
    "positioning": {},
    "liquidation_estimates": {},
    "cross_asset": {},
    "quality": {}
  },
  "recent_bars": {"15m": [], "1h": []},
  "forecast": {
    "information_cutoff_ms": 1798088400000,
    "targets": [
      {
        "target_id": "range_24h",
        "horizon_hours": 24,
        "unit": "high_low_span_pct",
        "quantile_levels": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
        "quantiles": [1.23, 1.50, 1.70, 1.95, 2.44, 2.80, 3.10, 3.60, 4.56],
        "research": {"verdict": "strong_baseline_passed", "coverage_80": 0.78}
      }
    ]
  },
  "quality": {"warnings": [], "missing": []},
  "provenance": {
    "observation_key": "...", "forecast_keys": {"range_24h": "..."},
    "input_hash": "..."
  }
}
```

### 5.2 What actually goes in

- **Step2 `micro` + `macro` distillation**, the **whole structured snapshot**
  of both timeframes, as source fields — not selected strategy hints. Keep
  units and sign conventions unchanged from Observation.
- `levels` (POC/VAH/VAL, nearest support/resistance, HVN/LVN zones and
  sources), `regime`, `positioning`, `liquidation_estimates`, `cross_asset`,
  `quality`; if a large list must be capped, state the cap explicitly.
- **Recent raw bars**: a bounded tail (e.g. last 48×1h and 32×15m) to give the
  model actual path shape without feeding the 1024-value forecast-input arrays.
- **Step2F**: all four current Tool targets (`range_24h`, `volatility_24h`,
  `volatility_72h`, `range_72h`) at their final horizon. Include all nine
  quantiles if available, plus horizon/unit/research status. Never give the 24
  or 72 rolling-step rows as if they were a forward path; only the final
  target row is the validated horizon.
- If a target is unavailable, keep its absence explicit (`null` + reason) —
  don't silently omit it.
- Include warnings from the source (`is_latest`, market data age, failed
  validity checks) so the model can decide whether to HOLD.

### 5.3 What does not go in

- `ForecastInputSnapshot`'s 1024-value arrays; raw Step1 full histories.
- Old strategy decisions, current rule signals, main's templates, any
  LLM-generated bias from previous runs.
- A strategy brief, screening thresholds, forced RR/ATR constraints.
- Untrusted text/news. If later we add images, they are rendered from the same
  snapshot at runtime; not v1.

### 5.4 Optionality

`forecast` is optional in the input type (an A/B switch for later: "with vs
without Step2F"). The normal single-run button includes it. This is only a
data ablation; it is not a signal filter.

The input builder is deterministic and read-only. Its hash includes the
observation key, forecast keys, unit conversion and the short list of recent
bars. The original artifacts remain authoritative; this view is never written
back into Observation/Forecast storage.

## 6. Prompt contract

One frozen system/contract prompt, no strategy brief. The prompt says:

- you are making one discretionary XAUT decision from a point-in-time dataset;
- destination is a read-only research proposal, **no order will be executed**;
- choose HOLD or ONE resting LIMIT order with SL/TP;
- use only the provided snapshot and forecasts; no outside/current web facts;
- price levels are your choice and must be consistent with your own reasoning;
- HOLD is allowed and expected when you cannot justify a trade;
- return exactly one JSON object of the schema; no markdown.

No prompt instructions about which indicator, trend, level, timeframe or setup
to use. The entire "strategy" is the model's own synthesis.

Operational choices to freeze and record:

- model: `deepseek-flash` (from config, not hard-coded in examples)
- temperature: `0.0` for the first version; if retries are needed for
  non-determinism, record them separately
- no tools / no web / no image in v1
- `max_output_tokens` sufficient for the small JSON object only
- no automatic retry on semantic rejection (a JSON parse retry can be a later
  option; it must be counted)

## 7. Output — one LIMIT plan or HOLD

Model returns **only**:

```json
{
  "action": "LIMIT",
  "order": {
    "side": "long",
    "limit_price": 3600.00,
    "stop_loss": 3580.00,
    "take_profit": 3650.00,
    "valid_for_hours": 24
  },
  "rationale": "2-4 short sentences citing the fields used."
}
```

or:

```json
{"action": "HOLD", "order": null, "rationale": "2-4 short sentences."}
```

- `side`: `long|short`; only a resting `LIMIT` in v1.
- `limit_price`, `stop_loss`, `take_profit`: plain quote-currency numbers.
- `valid_for_hours`: integer 1–168 (outer mechanical bound). It says how long
  the resting order is valid; it is not a profit target.
- No `qty`, `leverage`, `risk_percent`, `confidence`, or `template`.
- `rationale`: short, public explanation, not hidden chain-of-thought. It
  should reference specific input fields; this is for debugging, not a
  validated causal claim.

### 7.1 Mechanical validator only

Reject → record `status=invalid`; do **not** silently manufacture a HOLD.

- JSON parse; `action` exactly `HOLD` or `LIMIT`; no unknown action.
- HOLD → `order` must be `null` (rationale required).
- LIMIT → `order` present with only allowed fields; finite positive numbers;
  valid side.
- Long: `stop_loss < limit_price < take_profit`.
- Short: `take_profit < limit_price < stop_loss`.
- Long limit must be at/below the frozen reference price; short limit at/above
  it (a crossed "limit" is not a resting limit).
- `valid_for_hours` in 1–168.
- Do not require a particular RR, ATR distance, structure anchor, trend
  alignment, or direction. Those are **strategy quality**, not order validity,
  and are explicitly out of scope for v1.

The validator may compute display-only facts (RR, percent distances). They are
not gates yet.

### 7.2 One-call policy

- One user click → one LLM call. No critic, no self-review, no second
  "synthesis" round, no prompt surgery.
- If the response is invalid: preserve it and the reason; no hidden retry.
- If the model returns HOLD: accept and show it; no `confidence` field forcing
  false precision.
- Re-clicking on the same frozen input should reuse the stored run by key
  (prompt_hash, model, settings, input_hash) rather than spend another call.
  An explicit force-new request can sample again in a later iteration.

## 8. Run record — `LLMStrategyRun/v1`

One JSON file per run under a **research-only** path; it does not participate
in live decisions. Suggested shape:

```json
{
  "schema": "llm_strategy_run/v1",
  "run_id": "...",
  "created_at": "2026-12-24T05:00:10Z",
  "symbol": "XAUTUSDT",
  "decision_as_of_ms": 1798088400000,
  "information_cutoff_ms": 1798088400000,
  "status": "ok | invalid | error",
  "model": {"id": "deepseek-flash", "temperature": 0.0},
  "prompt_id": "llm_strategy_v1",
  "prompt_hash": "...",
  "input_hash": "...",
  "provenance": {"observation_key": "...", "forecast_keys": {}},
  "input": {},
  "response": {"raw_text": "...", "usage": {}, "finish_reason": "..."},
  "validation": {"valid": true, "reasons": []},
  "decision": {"action": "HOLD", "order": null, "rationale": "..."},
  "runtime_ms": 0,
  "read_only": true
}
```

Store the exact `input` and `raw_text` for debugging. Never write these fields
into canonical strategy/order artifacts. `status=invalid` must stay invalid;
it is not HOLD-for-execution.

## 9. Minimal UI in Tools

A small section beneath the forecast viewer, separate from the standard
strategy layer:

- symbol picker (same supported symbols); button **"LLM single run"**;
- during run: step statuses (fetch → Observation → forecast → LLM → save);
- result card:
  - `as_of`, `HOLD` / `LIMIT LONG` / `LIMIT SHORT`, prices, validity, RR (display);
  - rationale;
  - expandable raw JSON / input / prompt hash for debugging;
- big disclaimer: **read-only research proposal, not an order**;
- no "execute" button, no "auto arm", no change to Decisions/Live pages.

## 10. Decisions to confirm before implementation

Suggested defaults (all easy to change in design):

1. First symbol: **XAUTUSDT** only; allow BTC later.
2. Timeframe: **1h decisions** with 15m micro context.
3. Output: **single LIMIT only** (no market orders in v1).
4. `valid_for_hours` is model-provided (1–168) or fixed? — default allow
   model-provided within bound.
5. Include bounded recent raw bars in addition to Step2 summary? — default yes
   (48×1h + 32×15m), to let the model see path shape.
6. Include all four current Step2F targets or only `range24`? — default all four,
   with research status; Step2F remains optional in the input type for ablation.
7. No screenshot/image in v1.

## 11. Later, after this design is stable

- freeze model/prompt and record first-run evidence; inspect HOLD rate, fill
  semantics, schema failures, cost, latency;
- build deterministic replayer/simulator around saved proposals (fees, SL/TP
  fill, pending expiry) without asking LLM again;
- only then decide whether to add constraints/prompt variants; do not tune
  prompts or add logic before the single-run record is clean.

### Reading list (main, read-only)

- `main@707958013:docs/architecture.md` — current classifier + geometry/veto.
- `main@707958013:config/prompts/classifier.md` / `binary_star.md` — current
  LLM boundary and input/output style.
- pre-Phase1 `main@c7c9065c^`: `config/prompts/session.md`, `critic.md`,
  `binary_star.md` — old direct-order session and removed critic; kept here as
  history, **not to copy**.
- our earlier docs in `docs/archive/legacy-2026-12/notes/`: LLM-as-strategy
  design + pilot results.

