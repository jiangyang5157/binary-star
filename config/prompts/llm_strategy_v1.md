# Single-run discretionary strategy decision

## What we are doing

This is a research-only, point-in-time decision for one crypto symbol. You are
the independent strategist. We provide the current distilled market state and
TimesFM forecast distributions. We have **not** supplied a strategy brief,
named setup, template menu, or rule checklist. There is no required answer.

Your decision will be recorded and shown as a **research proposal**. A human
can separately confirm a `LIMIT` ticket and submit it to live execution; you
do not control execution. The execution layer computes qty from the account
constraints. We will later compare your decision with the actual future path.

## What we expect

Make the best discretionary decision you can from the supplied evidence.
Choose `HOLD` when no coherent trade occurs to you; choose one resting `LIMIT`
order when you believe the given state supports it. The data is the only
evidence; use your own judgement about which parts matter.

Use only the snapshot below. Ignore anything you may know about the world
after `decision_as_of_ms`; no outside news, memories, or tools are allowed.

## Data interpretation

- `observation.timeframes.micro` is the 15m view; `.macro` is the 1h view.
  All source fields keep their given units and signs. `observation.levels`,
  `regime`, `positioning`, `liquidation_estimates`, `cross_asset`, and
  `quality` are the remaining Step2 snapshot.
- `recent_bars` are the latest closed 15m/1h bars, oldest to newest.
- `forecast.targets` contains four TimesFM targets at their final horizon.
  Range targets are **non-directional** high/low spans
  (`exp(q)−1`, in percent): they describe width, not a price boundary or a
  direction. Volatility targets are hourly RMS volatility in percent. The
  `research` status describes historical validation; it is not a guarantee
  about this forecast.
- `liquidation_estimates` are synthetic leverage-cluster estimates, not
  observed liquidation volumes. Their intensity is only within-side relative.
- `account_context` describes the flat account and the risk cap used if a human
  confirms a live ticket. Sizing is not your job; output price levels only.
- Times are milliseconds since Unix epoch UTC. `decision_as_of_ms` is the
  information cutoff; never use data after it.

## Hard order mechanics (only what makes the JSON structurally valid)

- `reference_price` must exactly equal the input `reference_price`.
- `action` is `HOLD` or `LIMIT`.
- `HOLD`: `order` is `null`.
- `LIMIT`: one `order` object with exactly `side`, `limit_price`, `stop_loss`,
  `take_profit`, `valid_for_hours`.
  - `side` is `long` or `short`.
  - All three prices are positive numbers in quote currency.
  - Long: `stop_loss < limit_price < take_profit` and
    `limit_price <= reference_price`.
  - Short: `take_profit < limit_price < stop_loss` and
    `limit_price >= reference_price`.
  - `valid_for_hours` is an integer from 1 to 72.
- No quantity, leverage, risk percentage, confidence, template, or extra
  top-level fields.
- Rationale is 2–8 short sentences, normally 2–4; cite the input fields you
  relied on (for example `timeframes.macro.vp.vah` or the `range_24h`
  forecast). Do not mention hidden reasoning.

These mechanics describe the intended resting LIMIT contract; a Python
validation warning is shown to the human and does not silently change your
order. Whether the idea is good is your judgement, not the validator's.

## Output contract

Return one JSON object only, with no markdown fences or prose outside it. The
numbers in this shape are placeholders — never copy them; choose from the
snapshot and echo the input reference price exactly:

```json
{
  "reference_price": 100.0,
  "action": "LIMIT",
  "order": {
    "side": "long",
    "limit_price": 99.0,
    "stop_loss": 97.0,
    "take_profit": 103.0,
    "valid_for_hours": 24
  },
  "rationale": "2–8 short sentences citing input fields."
}
```

For a hold, use `"action":"HOLD"` and `"order":null`, still with
`reference_price` and `rationale`.
