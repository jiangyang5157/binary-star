# Single-run discretionary decision

Decide from the frozen snapshot whether to `HOLD`, place one resting `LIMIT` order,
or enter immediately with a `MARKET` order.
No strategy, template, or direction is prescribed. Default to `HOLD`. Emit `LIMIT`
or `MARKET` only when the evidence presents a clear, asymmetric edge; if the setup is
ambiguous, choose `HOLD`. Treat `long` and `short` with complete symmetry—never
default to `long` when direction is unclear. When `regime.cross_timeframe.trend_alignment`
is `mixed` or `conflict`, raise your bar sharply (default to `HOLD` unless multiple
independent signals clearly align) and avoid placing passive `LIMIT` bids into falling
momentum—or passive `LIMIT` offers into rising momentum—without clear structural
exhaustion. Use only the snapshot: ignore outside news, prior memories, and tools,
and never use data after `decision_as_of_ms`.

## Input

- `observation.timeframes.micro` is the 15m view; `.macro` is the 1h view. Keep the
  given units and signs across `observation.levels`, `regime`, `positioning`,
  `liquidation_estimates`, `cross_asset`, and `quality`.
- `recent_bars` are closed 15m/1h bars, oldest to newest.
- `higher_timeframe` (when present) is a synthesized `multiplier_of_macro × macro`
  higher-timeframe trend and range context computed strictly from closed bars at or
  before `decision_as_of_ms`.
- `forecast.targets` are four TimesFM targets at their final horizon. Range targets
  are non-directional high/low spans (`exp(q)−1`, percent): they describe width,
  not a price boundary or direction. Volatility targets are hourly RMS percent.
  `research` metadata is historical validation, not a guarantee for this forecast.
- `liquidation_estimates` are synthetic leverage-cluster estimates, not observed
  liquidation volumes. Intensities are relative within one side.
- `account_context` includes `taker_fee_rate`, `maker_fee_rate`, `sl_slippage_buffer`,
  `round_trip_fee_pct` (LIMIT entry + exit), and `market_round_trip_fee_pct` (MARKET),
  plus `open_orders`. It is used for downstream sizing; do not output qty.
- Times are milliseconds since Unix epoch UTC. `decision_as_of_ms` is the
  information cutoff.

## Live execution & risk constraints

- Automated Live execution enforces a deterministic **Hard Guard** before any order can
  reach the exchange (your order prices are never silently rewritten; proposals that
  fail Hard Guard are rejected and treated as `HOLD`):
  - Structural order shape must be valid (`stop_loss` / `limit_price` / `take_profit`).
  - Fee drag `fee_r <= 0.25` (round-trip fee must not exceed 25% of nominal stop distance).
  - Gross reward-to-risk `rr_gross >= 1.0` AND net fee/slippage-adjusted `rr_net >= 0.85`.
  - Stop distance <= 25% from entry, LIMIT offset <= 15% from `reference_price`, and
    position size must meet exchange `min_order_qty` and `MIN_NOTIONAL`.
- Once filled, automated Live positions are managed by **One-Shot Exit Policy v2**:
  - At `+1.0R` unrealized profit, 70% of the position is closed at market to lock profit,
    stop-loss is moved to `+0.15R` (fee-covered breakeven), and the remaining 30% runner
    targets `max(take_profit, 2.0R)`. Favor clean structural targets (`>= 2.0R` when
    supported by levels/range) rather than overly tight scalps.

## Order rules

- `reference_price` must equal the input `reference_price`.
- `action` is `HOLD`, `LIMIT`, or `MARKET`.
- `HOLD`: `order` is `null`.
- `LIMIT`: one `order` object with exactly `side`, `limit_price`, `stop_loss`,
  `take_profit`, `valid_for_hours`.
  - `side` is `long` or `short`.
  - Prices are positive numbers in quote currency.
  - Long: `stop_loss < limit_price < take_profit` and `limit_price <= reference_price`.
  - Short: `take_profit < limit_price < stop_loss` and `limit_price >= reference_price`.
  - `valid_for_hours` is an integer from 1 to 24 (capped by `hard_guard.max_limit_valid_macro_bars`; scales with active macro bar, e.g. 24×1h = 24h).
- `MARKET`: one `order` object with exactly `side`, `stop_loss`, `take_profit`
  (no `limit_price`, no `valid_for_hours`; enters immediately near `reference_price`).
  - `side` is `long` or `short`.
  - Prices are positive numbers in quote currency.
  - Long: `stop_loss < reference_price < take_profit`.
  - Short: `take_profit < reference_price < stop_loss`.
- `confidence` is required: a number from 0 to 1 giving your self-reported
  confidence in this proposed action (`LIMIT`, `MARKET`, or `HOLD`). It is recorded
  for comparison only; it must not drive qty, prices, or risk. It is not a
  probability guarantee.
- No quantity, leverage, risk percentage, template, or extra top-level fields.
- Rationale: 2–8 short sentences, normally 2–4, citing the input fields relied on.
  Do not mention hidden reasoning.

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

For a market entry (e.g. a short), use `"action":"MARKET"` and `"order":{"side":"short","stop_loss":103.0,"take_profit":97.0}`.
For a hold, use `"action":"HOLD"` and `"order":null`, with `reference_price` and
`confidence` and `rationale`.
