# TimesFM result JSON and artifact boundaries

## What exists now

The project has **two separate data products**; they are deliberately not merged:

1. **Step2 Observation** (`<DATA_ROOT>/<SYMBOL>/observation/<ts>_<key>.json`)
   - distilled/structured market observation per symbol/ts;
   - includes indicators, levels, positioning, cross-asset context and optional
     `liquidation_estimates` (derived, not actual liquidation events).

2. **TimesFM Forecast** (`<DATA_ROOT>/forecast/<model_profile_id>/<ts>_<key>.json`)
   - one target spec at a time;
   - contains `quantiles` for the requested horizon, plus input key and model/version hashes;
   - does not contain any trading decision, SL/TP, size or order.

The bridge is `forecast_input` (`<DATA_ROOT>/forecast_input/<input_spec_id>/<ts>_<key>.json`),
which records the exact point-in-time numeric input snapshot. Step2 and TimesFM input are
parallel branches of Step1; Forecast does **not** read Observation.

## Capability summary JSON

`research/forecast_eval/timesfm_capability_summary.json` is a **versioned research summary**,
not a live prediction record and not an OrderIntent. It exists so a later Policy can select
which forecast specs are worth trying without re-reading research prose.

Top-level fields:

- `scope`: symbol/grid/context/model and evaluation sample;
- `artifacts`: path templates for Observation, ForecastInput and Forecast;
- `targets`: one entry per target family with:
  - `spec_id`, `target_transform`, `horizon_hours`, unit;
  - `metrics` for forecast, persistence baseline, unconditional baseline and relative gains;
  - `checks`: persistence-gate pass and unconditional-baseline check;
  - `verdict`, `candidate_use`, `caveat`, and report path.
- `recommended_next_research` and `other_findings`.

Current scope: BTCUSDT and XAUTUSDT 1h, T=1024, 24h/72h targets, TimesFM 3.0 research
profile, 2026-09-01..2026-12-19 at 4h evaluation stride (659 origins). This is
exploratory research evidence, not out-of-sample trading proof. XAUT uses its own summary at
`research/forecast_eval/xaut/timesfm_capability_summary.json`.

After the EWMA/GARCH/HAR follow-up the summary verdict changed from `risk_candidate`
to `strong_baseline_not_cleared` for the two 24h candidates, and
`rejected_by_strong_baseline` for both 72h candidates. No target is cleared for Policy.
The XAUT summary has one cleared candidate (`range_24h`) after the same screen; this is a
research candidate, not a policy approval.

## Reading and using

1. A future policy chooses a `targets.<id>.spec_id` from the summary according to its
   use (for example risk sizing uses volatility/range, never direction).
2. It obtains real predictions by `forecast_input` → model → `forecast` for the needed
   timestamps. Forecasts are not generated continuously by a scheduler.
3. The policy must preserve the forecast key, model profile hash, input key, horizon and
   units in its decision evidence. Do not collapse quantiles into a single self-invented
   "confidence".
4. Nothing in the summary is itself an order or permission to trade.

All existing forecast artifacts were produced by research batches at sampled origins
(none are committed; `data/` is local). The current Step2 code includes
`liquidation_estimates`, but existing observation files built before that config change
must be rebuilt under the new config hash/key before relying on that field.

The summary can be regenerated after re-running evaluation:

```bash
python3 scripts/build_forecast_capability_summary.py
python3 scripts/build_forecast_capability_summary.py --symbol XAUTUSDT
```

System-level role and the read-only validation path for any future use:
[`design-timesfm-system-integration.md`](design-timesfm-system-integration.md).
