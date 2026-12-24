# LLM Strategy — single-run design (v0, implemented research tool)

> 2026-12-24 · status: **v0 research tool implemented**, later extended with
> explicit user-confirmed live LIMIT submission (see §12; it supersedes the
> earlier "read-only / no live" statements in this document).
> Code: `src/pipeline/llm_strategy/`, prompt: `config/prompts/llm_strategy_v1.md`,
> config: `config/llm_strategy.yaml`, UI: Tools → "LLM 单次策略".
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
not an order until the user explicitly confirms the live popup (§12).

### Non-goals for this version

- v0 originally had no live order. That was later replaced by explicit,
  user-confirmed live LIMIT + OCO submission through the independent OTOCO
  sender (§12); it still does not change StrategyDecision / portfolio.
- No strategy templates, named setups, indicator recipes, direction gates, RR
  thresholds, confidence-based scoring, or critic/debate loop. A self-reported
  `confidence` is recorded as a diagnostic only; it is uncalibrated and never
  used for sizing, filtering, ranking, or gate decisions.
- No quality evaluation yet; first make the pipeline, input and output clean
  and inspectable. Evaluation (fill model, fees, folds, OOS) comes later.
- No automatic looping. One click = one frozen 1h state = one LLM call.
- No screenshot/image input: the snapshot is text-only by design; images are
  out of scope (not a planned ablation).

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
  and with mechanical validation. Later (§12) a human may explicitly confirm
  a LIMIT for live execution; the validator is advisory and never changes it.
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
   validity, a short rationale, and a record-only self-reported confidence.
   No size, leverage, or multi-leg orders.
4. **Validation, not a strategy.** Code checks structure, finite numbers, and
   order direction and computes neutral facts; it never edits the decision or
   decides whether the trade idea is good.
5. **Record first.** Save exactly what the model saw, what it returned, what
   we validated, and the identities of the input artifacts.
6. **Explicit execution only.** v0 had no execution path. Later (§12) an
   explicitly user-confirmed LIMIT becomes a standalone margin OTOCO ticket
   (LIMIT entry + qty-matched OCO); no strategy/portfolio binding is written.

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

**Run state (confirmed).** A single run assumes `position = flat`, no pending
or open orders, and considers exactly one candidate LIMIT order. It does not
support add-on, hedge, reversal or scale-in. The LLM run does not read any old
`strategy_decision`; live submission refuses if the symbol already has a
pending order or position.

### 4.2 Where it lives

Implemented namespace:

```text
src/pipeline/llm_strategy/   input builder, model call, validator, record
data/live_fut_15m/<SYMBOL>/llm_strategy_run/<cutoff>_<key>.json
API: /api/tools/llm-strategy/{single-run,prepare-chat,import-chat}
```

It is **not** `src/pipeline/strategy_decision/` and does not create
`strategy_decision`, `portfolio_decision`, `order_intent` or `execution`
artifacts. If the experiment later succeeds, a separate promotion decision is
needed.

## 5. Input — `LLMStrategyInput/v1`

### 5.1 Structure

Exact top-level contract for v1 (nested observation slices are the existing
Observation fields, copied without reinterpretation):

```json
{
  "schema": "llm_strategy_input/v1",
  "symbol": "XAUTUSDT",
  "timeframe": "1h",
  "decision_as_of_ms": 1798088400000,
  "information_cutoff_ms": 1798088400000,
  "observation_bar_open_ms": 1798087500000,
  "reference_price": 3624.16,
  "account_context": {
    "position": "flat", "open_orders": 0,
    "risk_pct": 1.0,
    "cap_usdt": 5000.0,
    "taker_fee_rate": 0.00075
  },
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
  "provenance": {
    "observation_key": "...", "forecast_keys": {"range_24h": "..."},
    "input_hash": "..."
  }
}
```

Required field rules:

| field | source / rule |
|---|---|
| `schema` | constant `llm_strategy_input/v1` |
| `symbol`, `timeframe` | `XAUTUSDT`, `1h` (v1) |
| `decision_as_of_ms`, `information_cutoff_ms` | Step2F cutoff; both equal |
| `observation_bar_open_ms` | latest Step2 Observation `ts`; equals cutoff − 15m |
| `reference_price` | latest Step2 `context.last_price`; this exact number must be echoed by the LLM |
| `account_context` | deterministic per-run snapshot: `position=flat`, `open_orders=0`, `risk_pct` (UI Risk %, default 1.0), `cap_usdt` (UI Cap USDT, default 500, required), `taker_fee_rate` (execution config, read-only) |
| `observation` | exactly these eight slices of the latest Step2 Observation: `context`, `timeframes`, `levels`, `positioning`, `liquidation_estimates`, `cross_asset`, `regime`, `quality`; values copied verbatim, no extra selections |
| `recent_bars.15m` | exactly the last 32 closed 15m bars (ascending); each has `ts_ms,open,high,low,close,volume` |
| `recent_bars.1h` | exactly the last 48 closed 1h bars (ascending); same six fields |
| `forecast.information_cutoff_ms` | must equal `decision_as_of_ms` |
| `forecast.targets` | the four current Tool targets in order `range_24h, volatility_24h, volatility_72h, range_72h`; each target has `target_id`, `spec_id`, `horizon_hours`, `unit`, `available`, `quantile_levels`, `quantiles`, `research`; `quantiles` is the final horizon row in **display units** (range: `exp(q)−1` percent; vol: `exp(q)` percent per hour) |
| `provenance` | `observation_key`, `forecast_keys`, `input_hash`; hash computed over canonical JSON of the input, excluding the hash field |

No arbitrary "max payload bytes" gate in v1. The payload is bounded by the exact
list rules above; record actual prompt/input token usage. If it is too large for
the model, treat that as an operational error and adjust the selection rule
later — do not silently trim fields.

### 5.2 What actually goes in

- **Step2 `micro` + `macro` distillation**, the **whole structured snapshot**
  of both timeframes, as source fields — not selected strategy hints. Keep
  units and sign conventions unchanged from Observation.
- `levels` (POC/VAH/VAL, nearest support/resistance, HVN/LVN zones and
  sources), `regime`, `positioning`, `liquidation_estimates`, `cross_asset`,
  `quality`; include the existing lists verbatim (no extra strategy filtering).
- **Recent raw bars**: exactly the last 48×1h and 32×15m to give the model
  actual path shape without feeding the 1024-value forecast-input arrays.
- **Step2F**: all four current Tool targets (`range_24h`, `volatility_24h`,
  `volatility_72h`, `range_72h`) at their final horizon. Include all nine
  quantiles if available, plus horizon/unit/research status. Never give the 24
  or 72 rolling-step rows as if they were a forward path; only the final
  target row is the intended 24h/72h horizon; always carry its research
  status (only XAUT `range_24h` currently passes the strong-baseline gate).
- If a target is unavailable, keep its absence explicit (`null` + reason) —
  don't silently omit it.
- `account_context` is deterministic, operator-supplied input: flat position +
  `risk_pct` + `cap_usdt` (required) + fee. The LLM may see it to
  keep its plan realistic, but it must not compute qty from it (see §7.4).
- Include warnings from the source (`is_latest`, market data age, failed
  validity checks) so the model can decide whether to HOLD.

### 5.3 What does not go in

- `ForecastInputSnapshot`'s 1024-value arrays; raw Step1 full histories.
- Old strategy decisions, current rule signals, main's templates, any
  LLM-generated bias from previous runs.
- A strategy brief, screening thresholds, forced RR/ATR constraints.
- Untrusted text/news. Image/screenshot input is out of scope: the snapshot is
  the text JSON only.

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
- the output is a research proposal; a human may explicitly confirm a LIMIT
  for live submission, and the execution layer computes qty;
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
- **thinking mode: enabled** for strategy analysis, with `reasoning_effort:
  high` and a 65,536-token completion budget (DeepSeek's default for thinking).
  The earlier 900/4096-token runs failed because `max_tokens` includes reasoning
  tokens and the whole budget was spent before any content. A non-thinking
  `thinking: {"type":"disabled"}` mode is kept only as a cheap smoke/A-B
  variant; it is not the default. Record thinking/effort/max_tokens per run.
- no tools / no web / no image in v1
- `max_output_tokens` sufficient for the small JSON object only
- no automatic retry on semantic rejection (a JSON parse retry can be a later
  option; it must be counted)

## 7. Output — one LIMIT plan or HOLD

Model returns **only**:

```json
{
  "reference_price": 3624.16,
  "action": "LIMIT",
  "order": {
    "side": "long",
    "limit_price": 3600.00,
    "stop_loss": 3580.00,
    "take_profit": 3650.00,
    "valid_for_hours": 24
  },
  "confidence": 0.65,
  "rationale": "2-8 short sentences citing the fields used."
}
```

or:

```json
{"reference_price": 3624.16, "action": "HOLD",
 "order": null, "confidence": 0.55, "rationale": "2-8 short sentences."}
```

- `reference_price`: required echo of the input's frozen `reference_price`;
  this is the current-price anchor for the run, not a prediction. The model
  must copy it exactly; a mismatch is a structural error.
- `side`: `long|short`; only a resting `LIMIT` in v1.
- `limit_price`, `stop_loss`, `take_profit`: plain quote-currency numbers.
- `valid_for_hours`: integer **1–72**. It says how long the resting order is
  valid; it is not a profit target. 72h is the longest Step2F horizon available
  in the input (not a quality claim: XAUT `range_24h` is the only target
  currently passing the strong-baseline gate). Do not accept a horizon beyond
  what the model can see. It does not have to equal a forecast horizon;
  shorter is allowed.
- `confidence`: prompt-requested LLM self-report from 0 to 1 for the proposed
  `HOLD`/`LIMIT`, stored only as `decision.confidence`. Validation does not
  read it: missing or out-of-range confidence produces no validation warning,
  and it never changes qty, prices, sizing, filtering, or ranking. It is not
  a probability guarantee.
- No `qty`, `leverage`, `risk_percent`, or `template`.
- `rationale`: short, public explanation, not hidden chain-of-thought. Usually
  2–4 short sentences are plenty; allow up to 8 and cap around 600 characters.
  It should reference specific input fields; this is for debugging, not a
  validated causal claim.

### 7.1 Structural validator only — it never changes the LLM decision

The LLM's decision is the final proposal. Python validates only whether it is a
well-formed order; it must not change side/prices, round to a valid level,
replace a proposal with HOLD, or add a separate quality verdict. Invalid →
record `status=invalid` and keep the original proposal with reasons.

- JSON parse; `action` exactly `HOLD` or `LIMIT`; no unknown action.
- `reference_price` matches the frozen input `reference_price`; rationale is
  present.
- HOLD → `order` must be `null`.
- LIMIT → `order` present with only allowed fields; finite positive numbers;
  valid side.
- Long: `stop_loss < limit_price < take_profit`.
- Short: `take_profit < limit_price < stop_loss`.
- Long limit must be at/below the frozen reference price; short limit at/above
  it (a crossed "limit" is not a resting limit).
- `valid_for_hours` in 1–72 (no requirement that it equal the forecast horizon).
- Do not require a particular RR, ATR distance, structure anchor, trend
  alignment, or direction. Those are **strategy quality**, not order validity,
  and are explicitly out of scope for v1.

### 7.2 Python facts — annotations, not a verdict

After structural validity, Python produces a separate, deterministic facts
block from the frozen input + LLM order. It never edits the order and never
turns it into HOLD. It also does not say "good/bad trade": it only states
measurable relationships from the data.

Minimum useful facts:

- **price geometry**: `rr_gross = |TP−entry| / |entry−SL|`,
  `risk_pct`, `reward_pct`, entry distance from reference price in % and
  ATR units (label both micro15m ATR and macro1h ATR; do not pick one silently).
- **cost fact**: `fee_R ≈ 2 × fee × entry / |entry−SL|` using the configured
  taker fee; label it gross-R vs fee_R (no minimum threshold).
- **Step2 level relations**: for nearest support/resistance, POC/VAH/VAL
  (include which timeframe each comes from): is the level between entry and
  SL, between entry and TP, or beyond; distance from entry/SL/TP in ATR/%.
  This lets the user see "SL is below/inside/beyond this level" without Python
  calling it protected or invalid.
- **liquidation relations**: nearest long/short estimated clusters to
  entry/SL/TP; whether any cluster lies between SL and entry or entry and TP;
  always label them synthetic estimates.
- **Step2F context**: for range forecasts, display order distances as a
  fraction of q50 and against the q10–q90 range; for volatility forecasts,
  show q10/q50/q90 with their unit. Also record `valid_for_hours` vs the
  forecast horizon (24/72h). These are comparisons, not probabilities: range
  is a non-directional high-low span.
- **time/provenance**: decision as-of, observation/forecast keys, unit
  conversions, quality warnings, and whether all data share one cutoff.

These facts are neutral statements for the reader and later evaluation. They
are not gates, rankings, confidence scores, or advice. A value like "SL is
0.4 ATR below nearest support" is factual; "SL is unprotected" would be a
strategy verdict and must not be emitted.

Concretely, the facts block uses numbers and fixed enums, not judgement prose:

| Factual output | Do not output |
|---|---|
| `SL is 0.4 ATR below nearest support` | `SL is protected` |
| `RR gross = 1.2` | `RR is too low` |
| `cluster lies between entry and SL` | `liquidation is a magnet` |
| `TP distance = 1.4 × range24 q50` | `TP is likely / reasonable` |
| `valid_for_hours = 24; forecast horizon = 72h` | `holding window is appropriate` |

The renderer may lay these fields out in a readable sentence, but it must keep
the same neutral wording. Validator failure uses the word "invalid" only for
structural failure, never for a low-quality trade idea.

### 7.3 One-call policy

- One user click → one LLM call. No critic, no self-review, no second
  "synthesis" round, no prompt surgery.
- If the response is invalid: preserve it and the reason; no hidden retry.
- If the model returns HOLD: accept and show it; `confidence` is still
  recorded, but never gates the action.
- Re-clicking on the same frozen input should reuse the stored run by key
  (prompt_hash, model, settings, input_hash) rather than spend another call.
  An explicit force-new request can sample again in a later iteration.

### 7.4 Deterministic sizing — a separate step after validation

Do **not** add `qty`, `cap` or `risk` to the LLM output. `risk_pct` and
`cap_usdt` are per-run operator inputs (`account_context` above), and qty is
derived after the proposal is structural-valid. This keeps "LLM decision" and
"position sizing" separate and makes sizing auditable.

Use the existing execution sizing convention rather than inventing a second
one. Conceptually:

```text
risk_budget       = cap_usdt * risk_pct / 100
effective_delta   = |entry−SL| + round-trip taker fees on entry   # same as existing sizer
qty_by_risk       = risk_budget / effective_delta
qty_by_cap        = cap_usdt / entry
qty_raw           = min(qty_by_risk, qty_by_cap)
qty               = floor_to_symbol_step(qty_raw)
```

`sizing` is a separate derived block, not part of `decision`:

```json
{
  "qty_by_risk": 0.034,
  "qty_by_cap": 1.38,
  "qty": 0.034,
  "notional": 122.4,
  "effective_delta": 736.0,
  "estimated_max_loss_usdt": 25.0,
  "binding_constraint": "risk",
  "feasible": true
}
```

- `binding_constraint`: `risk | notional | min_qty | none`.
- If `qty` rounds to zero or below venue `min_order_qty`, set
  `sizing.feasible=false` and show the reason. Do **not** change the LLM order
  or replace it with HOLD.
- Rounding/lot rules come from symbol config; record their version/config hash.
- Sizing is implemented as a separate derived block (`sizing`), never part of
  the LLM decision. It is visible on the Tools ticket/popup; the Decisions
  detail intentionally omits it.

### 7.5 Evaluation contract — next step, after single runs are clean

Evaluation must not call the LLM again. It reads the saved proposals as-is.

- Universe: frozen decisions/runs, one per `decision_as_of`; report
  `n_runs`, valid/invalid counts, **HOLD rate**, valid LIMIT count, **fill
  rate**, TP/SL/timeout/waiting/no-fill counts.
- Fill: reuse the existing audit v3 convention (15m micro path, conservative
  SL-before-TP ordering, gaps, fee, configured SL slippage). A LIMIT is
  pending for at most its `valid_for_hours`; after fill, check TP/SL. No
  re-calling the model.
- R: calculate gross R, fee R, net R; report total/expectancy, max DD,
  bootstrap CI, and time folds. Use the same cost/slippage definitions as
  the existing audit, not a new "research-only" cost model.
- Confidence was removed from v1; if a later version adds it, calibrate it only
  as an exploratory diagnostic and never use it as a gate.
- This single-run UI is not where the estimate lives: a single observation
  says nothing about HOLD rate or fill rate. Those need the historical batch
  replay after the single-run record format is stable.

## 8. Run record — `llm_strategy_run/v1`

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
  "request": {
    "messages": [
      {"role": "system", "content": "..."},
      {"role": "user", "content": "..."}
    ],
    "params": {"temperature": 0.0, "response_format": {"type": "json_object"},
               "max_tokens": 0}
  },
  "input_hash": "...",
  "provenance": {"observation_key": "...", "forecast_keys": {}},
  "input": {},
  "response": {"raw_text": "...", "usage": {}, "finish_reason": "..."},
  "validation": {"valid": true, "errors": []},
  "decision": {"reference_price": 3624.16, "action": "HOLD",
               "order": null, "confidence": 0.55, "rationale": "..."},
  "facts": {
    "rr_gross": null,
    "risk_pct": null,
    "fee_R": null,
    "level_relations": [],
    "forecast_context": {}
  },
  "runtime_ms": 0,
  "read_only": true
}
```

Store the exact `input` and `raw_text` for debugging. Never write these fields
into canonical strategy/order artifacts. `status=invalid` must stay invalid;
it is not HOLD-for-execution.

**Save the actual request messages**, captured at call time: the two rendered
`messages` (system + user) and request parameters (`model`, temperature,
response_format/max_tokens) exactly as sent. Keep `prompt_id/prompt_hash` as a
template reference, but do not rely on reconstructing the messages later from
a template and the input. Hash the captured messages (`request_hash`) and
record it too. Never store API keys or request headers. This is the minimum
needed for a faithful replay/debug of what the LLM actually saw.

If the provider returns `reasoning_content` (thinking mode), store it separately
as `response.reasoning_text` for prompt debugging. It is not part of
`decision`, is not parsed as the order, and is not an input to the validator.

## 9. Minimal UI in Tools

A small section beneath the forecast viewer, separate from the standard
strategy layer:

- symbol picker (same supported symbols); button **"LLM single run"**;
- during run: step statuses (fetch → Observation → forecast → LLM → save);
- result card:
  - `as_of`, reference price, `HOLD` / `LIMIT LONG` / `LIMIT SHORT`, prices,
    structural validity;
  - **LLM decision block** exactly as returned (order + rationale);
  - separately **Python facts block**: RR/risk%/fee_R, level/liquidation/forecast
    relations with neutral labels; clearly marked "facts, not advice";
  - expandable raw JSON / input / prompt hash for debugging;
- v0 originally showed a read-only research proposal with no execute button.
  This was superseded by §12: the ticket now shows cap/risk and a
  **"提交 Live LIMIT + OCO"** button that opens a confirmation popup.

## 10. Decisions to confirm before implementation

Suggested defaults (all easy to change in design):

1. Symbols: **XAUTUSDT** and **BTCUSDT**; both Tools Symbol selects default
   to **BTCUSDT** and have no blank option.
2. Timeframe: **1h decisions** with 15m micro context.
3. Output: **single LIMIT only** (no market orders in v1).
4. `valid_for_hours` is model-provided within **1–72h** (max = longest
   available forecast horizon, not a quality claim); not fixed and not
   required to equal it.
5. Include bounded recent raw bars in addition to Step2 summary? — default yes
   (48×1h + 32×15m), to let the model see path shape.
6. Include all four current Step2F targets or only `range24`? — default all four,
   with research status; Step2F remains optional in the input type for ablation.
7. No screenshot/image input; text-only snapshot by design.
8. `rationale`: target 2–4 short sentences, allow up to 8 (≤~600 chars).
9. Output `reference_price` (echo of the input anchor) and `confidence`
   (0–1 requested by the prompt; record-only, not read by validation, never
   used for sizing or gates).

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

## 12. Explicit live LIMIT + OCO submission (added after UX review)

The user explicitly required **live**, not paper, and made Python validation
advisory for the ticket. The route is:

```text
LLM LIMIT → ticket (cap/risk/qty) → user clicks 「提交 Live LIMIT + OCO」
          → popup → POST /api/tools/llm-strategy/submit-live
          → independent OTOCO sender → Binance margin
```

### Behaviour

- Any parseable `LIMIT` with finite positive prices and `valid_for_hours > 0`
  shows the ticket and submit button, even when `validation.valid == false`.
  Validation is shown as a warning in the ticket and popup. The LLM numbers are
  never silently changed.
- `facts` and `sizing` are still computed when `validation.valid == false` if
  the numeric fields are readable. Missing/unparseable orders have no ticket.
- The popup shows side, limit/SL/TP, qty, notional, risk %, risk budget, cap,
  estimated max loss, validity, and all validation warnings; the explicit
  confirm button is the only execution consent gate (no redundant checkbox).
- The submit is sent by the dedicated `otoco_submit.py`, **not** a manual
  LiveLoop or ExecutionRunner. It uses the shared `build_live_view()` ticket
  (OrderIntent validation + `preview_sizing`) and the shared cost/slippage
  helper for the SL-limit price.
- Binance Spot Margin OTOCO: a working LIMIT entry and a post-fill OCO pair.
  `workingQuantity == pendingQuantity == ticket.qty`; the OCO protects only
  this ticket's qty. It does not read or adopt an existing broker position,
  so existing BTC/margin holdings neither block the ticket nor get modified.
- The normal LiveLoop/ExecutionRunner one-owner-per-symbol rule is unchanged
  and remains separate. This ticket does not write the live
  `execution/ledger.jsonl`.
- `qty` shown is the same `preview_sizing` calculation shared with the normal
  execution path; `risk_budget = cap_usdt * risk_pct / 100`.
- `valid_for_hours` becomes `valid_until_ms` from `decision_as_of_ms`.
  Expired tickets are refused. The OTOCO working order is GTC; a monitor
  cancels an unfilled ticket at expiry. A partially filled working ticket at
  expiry is flagged for manual protection rather than cancelled into a naked
  partial position.
- One `run_id` can submit at most once; the submission record enforces it
  (an explicitly verified no-order `retryable` rejection is the exception).
  Confirmations and OTOCO state are written as
  `llm_strategy_live_submission/v1` under
  `data/live_fut_15m/<SYMBOL>/llm_strategy_submission/<run_id>.json`
  (`submission_kind=otoco`, `order_list_id`, statuses and fill data). Status
  is refreshed from Binance by the background monitor.
- A submission normally blocks a second submit for the same run. An explicitly
  `retryable: true` rejected submission (verified that no order was sent) can
  be retried through the OTOCO sender after fresh confirmation; the new
  submission records `retried_from`.

**Account input update (2026-12-24):** the old config block
`account.risk_budget_usdt / max_notional_usdt` was removed. The Tools page now
has `/live`-style `Risk %` (default 1.0) and `Cap USDT` (default 500, required for
single-run, because there is no live equity lookup). The frozen
`account_context` stores those two values; `risk_budget_usdt` is derived and
displayed, not an editable config field. Legacy records with the old
`risk_budget_usdt/max_notional_usdt` fields are still readable by the
compatibility helper (`account_cap_risk`).
- `live_available()` is required; the legacy `live_armed()` flag is not used by
  the current dashboard live path and is not a new gate. The dashboard's
  `/api/live` "armed" field is currently just `live_available()`.
- Not bypassed: `OrderIntent.validation_error()` (mechanical order contract),
  min qty, notional cap, broker price-band preflight and broker rejection.
  Failing these yields an explicit submission error; it never fabricates or
  rewrites an LLM order.

### Bug fixed during this pass

`load_executor_config` did not read `config/execution.yaml taker_fee_rate`
(0.00075) and fell back to the dataclass default 0.001. This made
`ExecutionRunner` size a different qty from the LLM ticket's `size_proposal`.
`load_executor_config` now reads the configured fee, and the independent
OTOCO ticket shares `build_live_view`/`preview_sizing` with the normal path.

### Not tested against Binance

Automated tests use a fake broker and never call Binance. No real live order
was sent during this implementation; the browser check opened the popup but
did not press confirm.

## 13. Decisions page adapter

`/api/decisions` merges LLM single-run proposals without changing either source
schema:

- `strategy_decision` / `portfolio_decision` keep their existing normalization.
- `llm_strategy_run` is mapped read-only by
  `src/dashboard/llm_decision_adapter.py`: LLM `LIMIT` → common `enter`,
  `HOLD` → `hold`; `source_action` preserves the raw label for display.
- `entry` uses `limit_price`, and `order_intent` includes the same
  `order_type/entry/stop_loss/take_profit/risk_pct/pending_timeout_min` names
  consumed by the decisions detail view.
- Each source+timestamp keeps its latest run (by `created_at`), so old
  same-cutoff experiments do not appear as contradictory duplicate decisions.
  The source filter is `portfolio | strategy | llm` (or all), and the common
  `action` filter continues to be `enter | hold`.
- The row key is `llm_strategy_run:<run_id>`, equal to the execution
  `decision_ref`. That makes an actual `execution_outcome_audit` (whose
  `source_key` is the decision_ref) findable by `_audit_map`; the audit UI
  labels it with the LLM single-run source. The same audit rows continue to
  flow into `/api/audits` and `/api/performance`; no audit schema changed.
- LLM rows have no portfolio priority or suppression and are not labelled as
  portfolio-selected candidates. Their detail view is LLM-specific: rationale,
  validation warnings, live submission, audit, provenance. Deterministic
  sizing/cap/risk stays on the Tools ticket, not in this decision detail.

## 14. chat_manual channel (2026-12-24)

Goal: use a chat subscription/UI (DeepSeek Chat, Gemini, Antigravity, …) for
the same strategy task without calling the LLM API, while using the same
prompt, same frozen input, same output contract and same saved record.

### Configuration and entry

`config/llm_strategy.yaml`:

```yaml
channel: chat_manual  # default: api | chat_manual
```

- The Tools page has a **Channel** selector (`API` / `Chat (manual)`) initialized
  from this config default; changing the select is a per-run override and does
  not edit the YAML.
- API mode keeps the old `POST /api/tools/llm-strategy/single-run` path.
- Chat mode calls `POST /api/tools/llm-strategy/prepare-chat` (same data
  refresh) and **never invokes `call_deepseek`**.

### Prepare (`llm_strategy_chat_request/v1`)

`src/pipeline/llm_strategy/chat.py` builds the same `runner.build_call_plan`:

- `input`: the same `LLMStrategyInput/v1` bytes and `input_hash`;
- `messages`: the same system prompt + user JSON, `prompt_hash`,
  `request_hash`;
- `chat_bundle_text`: the prompt wrapped for single-input chat UIs:
  `<SYSTEM_INSTRUCTIONS>…</SYSTEM_INSTRUCTIONS>` +
  `<USER_MESSAGE>…</USER_MESSAGE>`, plus “return only JSON; no tools”;
- `chat_bundle_hash` records the exact text handed to the chat.

The request is persisted under
`<data_root>/<SYMBOL>/llm_strategy_chat_request/<request_id>.json` with status
`awaiting_chat`. `request_id` is `chat_<16 hex>` and becomes the eventual
`run_id`, so it cannot collide with an API run. One pending request can be
resumed after page reload: `/api/tools/llm-strategy/latest` returns
`channel` and the current pending `chat_request` for the symbol.

### User operations

1. Channel defaults to `Chat (manual)`; click **准备 chat prompt** (switch to
   API only when you want the API path);
2. copy the full prompt (or download `.txt`) and open a fresh chat;
3. paste the bundle, wait for the reply, copy the raw reply;
4. paste it into the Tools textarea;
5. click **导入回复**.

The UI also shows an `awaiting_chat` panel with the request id, as-of time and
input hash. The browser handles copy/download locally.

### Import and record

`POST /api/tools/llm-strategy/import-chat` with
`{symbol, request_id, raw_text}` calls
`import_chat_response`. It uses `runner.finalize_model_response`: the exact
same `json.loads → validate_proposal → compute_facts → size_proposal` path as
the API. The saved record is the same `llm_strategy_run/v1` schema (and same
path), with additions:

```json
"transport": {
  "kind": "chat_manual",
  "request_id": "chat_…",
  "chat_bundle_hash": "…",
  "usage": null,
  "imported_at": "…"
}
```

- `response.raw_text` is the exact pasted reply; `usage`, `finish_reason`,
  `response_id`, `latency_ms`, `runtime_ms` are `null` (chat UIs do not provide
  API metadata; never fabricate it).
- Invalid JSON is saved as an invalid record with `decision: null`, facts/sizing
  `null` — same as API failure; not HOLD.
- A request can be imported once (`imported` status); re-import is refused if
  not awaiting. If the reply was bad, prepare a new request.
- Chat records appear in `/decisions` through the same LLM adapter and use the
  same confirmed live submission path (`llm_strategy_run:<run_id>`).

The standard UI asks for no provider/model/chat-URL labels: chat is an
arbitrary LLM. `model.id` is `chat_manual` and the configured API plan model is
kept only as `model.configured_model`; `request.params` keeps the frozen plan
for provenance. The import API still accepts optional labels for external
callers.

Legacy chat records created before this cleanup may contain the old
`model.id = deepseek-flash`; the Tools header and Decisions adapter treat all
`transport.kind = chat_manual` rows as model unknown and show `chat manual`.
The Live submit strip shows the frozen `risk` and `cap` only; qty remains in
the sizing preview and is recalculated by `preview_sizing` on submission.

### What is intentionally not done

- No browser automation/cookie/session scrape, no harness-specific API, no
  secret/chat token in config or records. Chat quota is used by the operator,
  never an API token.
- No claim that chat outputs are identical to API outputs: different system
  context/model version/sampling may exist. The achieved equivalence is
  prompt/input/hash provenance, JSON contract, validator, facts, sizing and
  saved record schema.
