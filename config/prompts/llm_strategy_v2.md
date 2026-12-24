# Single-run discretionary decision

Decide from the frozen snapshot whether to `HOLD` or place one resting `LIMIT` order.
No strategy, template, or direction is prescribed. `HOLD` is valid. Use only the
snapshot: ignore outside news, prior memories, and tools, and never use data after
`decision_as_of_ms`.

## Input

- `observation.timeframes.micro` is the 15m view; `.macro` is the 1h view. Keep the
  given units and signs across `observation.levels`, `regime`, `positioning`,
  `liquidation_estimates`, `cross_asset`, and `quality`.
- `recent_bars` are closed 15m/1h bars, oldest to newest.
- `forecast.targets` are four TimesFM targets at their final horizon. Range targets
  are non-directional high/low spans (`exp(q)−1`, percent): they describe width,
  not a price boundary or direction. Volatility targets are hourly RMS percent.
  `research` metadata is historical validation, not a guarantee for this forecast.
- `liquidation_estimates` are synthetic leverage-cluster estimates, not observed
  liquidation volumes. Intensities are relative within one side.
- `account_context` is used for downstream sizing; do not output qty.
- Times are milliseconds since Unix epoch UTC. `decision_as_of_ms` is the
  information cutoff.

## Risk & selectivity

- **Execution cost and stop width**: Round-trip fees (`2 * taker_fee_rate`, ~0.15%)
  and normal intraday noise quickly erode narrow stops. Place `stop_loss` beyond a
  meaningful 1h structural or volatility invalidation level (informed by `macro`
  ATR and `range_24h` width) rather than tightly hugging a minor 15m wick. Avoid
  stops so narrow that round-trip fees exceed ~15–20% of the stop distance
  (`2 * taker_fee_rate * limit_price / |limit_price - stop_loss|`).
- **Selectivity (`HOLD` is the default)**: If structure, higher-timeframe context,
  and risk/reward after fees are ambiguous—or if a structurally sound stop cannot
  be placed without ruining reward-to-risk—output `HOLD`. Propose a `LIMIT` only
  for a clear, asymmetric setup.

## Order rules

- `reference_price` must equal the input `reference_price`.
- `action` is `HOLD` or `LIMIT`.
- `HOLD`: `order` is `null`.
- `LIMIT`: one `order` object with exactly `side`, `limit_price`, `stop_loss`,
  `take_profit`, `valid_for_hours`.
  - `side` is `long` or `short`.
  - Prices are positive numbers in quote currency.
  - Long: `stop_loss < limit_price < take_profit` and `limit_price <= reference_price`.
  - Short: `take_profit < limit_price < stop_loss` and `limit_price >= reference_price`.
  - `valid_for_hours` is an integer from 1 to 72.
- `confidence` is required: a number from 0 to 1 giving your self-reported
  confidence in this proposed action (`LIMIT` or `HOLD`). It is recorded for
  comparison only; it must not drive qty, prices, or risk. It is not a
  probability guarantee.
- No quantity, leverage, risk percentage, template, or extra top-level fields.
- Rationale: 2–8 short sentences, normally 2–4, citing the input fields relied on.
  Do not mention hidden reasoning.

These rules check order shape, not whether the trade idea is good. Failed checks
are warnings; the order values are never automatically changed.

## Output

Return one JSON object only, with no markdown fences or prose outside it. The
numbers in this shape are placeholders—never copy them; echo the input
`reference_price` exactly and choose prices from the snapshot.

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
  "confidence": 0.65,
  "rationale": "2–8 short sentences citing input fields."
}
```

For a hold, use `"action":"HOLD"` and `"order":null`, with `reference_price` and
`confidence` and `rationale`.
