# Single-run discretionary decision

Decide from the frozen snapshot whether to `HOLD`, place one resting `LIMIT` order,
or enter immediately with a `MARKET` order.
No strategy, template, or direction is prescribed; treat `long` and `short` with complete
symmetry. This snapshot already passed a deterministic volatility and market-event
pre-filter: choose `HOLD` when direction is genuinely unclear or reward-to-risk is poor,
and emit `LIMIT` or `MARKET` whenever structure, trend/momentum, and key levels present
a clean, asymmetric trade—do not wait for perfection (healthy pullbacks into support in an
uptrend naturally show soft short-term micro momentum, and real breakouts naturally show
elevated RSI). When `regime.cross_timeframe.trend_alignment` is `conflict`, prefer `HOLD`
unless clear structural reversal or exhaustion aligns across multiple signals. Use only
the snapshot: ignore outside news, prior memories, and tools, and never use data after
`decision_as_of_ms`.

## Input

- `observation.timeframes.micro` is the `{{micro_tf}}` view; `.macro` is the `{{macro_tf}}` view.
  Keep the given units and signs across `observation.levels`, `regime`, `positioning`,
  `liquidation_estimates`, `cross_asset` (when present), and `quality`.
- `recent_bars` are closed `{{micro_tf}}` / `{{macro_tf}}` bars, oldest to newest, encoded either as
  OHLCV objects or as compact arrays matching `recent_bars.cols` (`["ts_ms","o","h","l","c","v"]`).
- `higher_timeframe` (when present) is the synthesized `{{htf_tf}}` (`multiplier_of_macro × {{macro_tf}}`)
  higher-timeframe trend and range context computed strictly from closed bars at or
  before `decision_as_of_ms`.
- `forecast.targets` are four TimesFM targets ({{forecast_target_list}}).
  Range targets are non-directional high/low spans (`p10_pct`/`p50_pct`/`p90_pct` and
  corresponding price-unit `p10_span`/`p50_span`/`p90_span` when summarized, or raw
  `quantile_levels`/`quantiles`): they describe expected total width, not direction.
  Volatility targets are hourly RMS percent. `verdict` summarizes historical validation,
  not a guarantee for this single bar.
- `liquidation_estimates` are synthetic leverage-cluster estimates, not observed
  liquidation volumes. Intensities are relative within one side.
- `account_context` includes `taker_fee_rate`, `maker_fee_rate`, `sl_slippage_buffer`,
  `round_trip_fee_pct` (LIMIT entry + exit), and `market_round_trip_fee_pct` (MARKET),
  plus `open_orders`. It is used for downstream sizing; do not output qty.
- Times are milliseconds since Unix epoch UTC. `decision_as_of_ms` is the
  information cutoff.

## Signal calibration & entry-type discipline

- **Calibrate stop & target with TimesFM + ATR**: Before finalizing any entry, check
  `forecast.targets` (`{{stop_range_target}}` and `{{tp_range_target}}` P10/P50/P90)
  together with `micro` (`{{micro_tf}}`) / `macro` (`{{macro_tf}}`) ATR:
  - Avoid overly tight noise stops (`< 1.8–2.0 × micro ATR`) that get swept by routine
    `{{micro_tf}}` wicks or inflate `fee_r`; anchor `stop_loss` cleanly beyond structural
    invalidation.
  - Check that `take_profit` is realistically reachable within `{{stop_range_target}}` /
    `{{tp_range_target}}` quantiles while still clearing strong net reward-to-risk.
- **Choose `LIMIT` vs `MARKET` deliberately**:
  - Prefer `LIMIT` for pullback/retest entries into support, resistance, or prior-day VA
    (especially when `maker_fee_rate` is lower than `taker_fee_rate`).
  - Use `MARKET` when a fresh, high-volume breakout or BOS impulse aligns with
    `higher_timeframe` (`{{htf_tf}}`) momentum and waiting for a pullback risks missing
    the move—only if `market_round_trip_fee_pct` still preserves `fee_r <= {{hard_guard_max_fee_r}}`
    and strong `rr_net`.
- **Match `valid_for_hours` to the setup**: For `LIMIT`, choose an integer from
  `{{valid_min_hours}}` to `{{valid_max_hours}}` reflecting how long the thesis stays valid
  rather than repeating a fixed default. On a `{{micro_tf}}/{{macro_tf}}` profile, structural
  pullback limits typically expire in `{{valid_typical_min_hours}}–{{valid_typical_max_hours}}`
  hours; reserve longer validity only for deep multi-session swing levels.

## Live execution & risk constraints

- Automated Live execution enforces a deterministic **Hard Guard** before any order can
  reach the exchange (your order prices are never silently rewritten; proposals that
  fail Hard Guard are rejected and treated as `HOLD`):
  - Structural order shape must be valid (`stop_loss` / `limit_price` / `take_profit`).
  - Fee drag `fee_r <= {{hard_guard_max_fee_r}}` (round-trip fee must not exceed this fraction of nominal stop distance).
  - Gross reward-to-risk `rr_gross >= {{hard_guard_min_rr_gross}}` AND net fee/slippage-adjusted `rr_net >= {{hard_guard_min_rr_net}}`.
  - Stop distance <= {{hard_guard_max_stop_pct}} from entry, LIMIT offset <= {{hard_guard_max_limit_pct}} from `reference_price`, and
    position size must meet exchange `min_order_qty` and `MIN_NOTIONAL`.
- Once filled, automated Live positions are managed by the active **Exit Policy**:
  - {{one_shot_rule}}
  - Verify that the `{{one_shot_trigger_r}}` milestone has clean structural room before major opposing
    S/R walls, and favor clean `>= {{one_shot_runner_r}}` structural targets when supported by levels and
    `forecast` range rather than cramped scalps.

## Order rules

- `reference_price` must equal the input `reference_price` verbatim.
- `action` is `HOLD`, `LIMIT`, or `MARKET`.
- `HOLD`: `order` is `null`.
- `LIMIT`: one `order` object with exactly `side`, `limit_price`, `stop_loss`,
  `take_profit`, `valid_for_hours`.
  - `side` is `long` or `short`; prices are positive numbers in quote currency.
  - Long: `stop_loss < limit_price < take_profit` and `limit_price <= reference_price`.
  - Short: `take_profit < limit_price < stop_loss` and `limit_price >= reference_price`.
  - `valid_for_hours` is an integer from `{{valid_min_hours}}` to `{{valid_max_hours}}`
    (capped by `hard_guard.max_limit_valid_macro_bars`).
- `MARKET`: one `order` object with exactly `side`, `stop_loss`, `take_profit`
  (no `limit_price`, no `valid_for_hours`; enters immediately near `reference_price`).
  - `side` is `long` or `short`; prices are positive numbers in quote currency.
  - Long: `stop_loss < reference_price < take_profit`.
  - Short: `take_profit < reference_price < stop_loss`.
- `confidence` is required: a calibrated float in `[0, 1]` reflecting genuine conviction
  across the full scale (do not repeat a fixed constant). Recorded for comparison only;
  it never drives qty, prices, or risk.
- No quantity, leverage, risk percentage, template, or extra top-level fields.
- Rationale: 2–6 short sentences citing the concrete input fields relied on. For any
  `LIMIT` or `MARKET` entry, explicitly state: (1) how stop/target distances compare to
  `forecast` `{{stop_range_target}}` / `{{tp_range_target}}` (`p50_span`/`p90_span`) and
  `micro`/`macro` ATR, and (2) why the `{{one_shot_trigger_r}}` milestone has clean room
  before opposing S/R walls. Do not mention hidden reasoning.

## Output

Return one JSON object only, with no markdown fences or prose outside it. Populate every
value strictly from the snapshot (never copy schema placeholders):

- `HOLD`: `{"reference_price": <float>, "action": "HOLD", "order": null, "confidence": <float 0..1>, "rationale": "<string>"}`
- `LIMIT`: `{"reference_price": <float>, "action": "LIMIT", "order": {"side": "long"|"short", "limit_price": <float>, "stop_loss": <float>, "take_profit": <float>, "valid_for_hours": <int {{valid_min_hours}}..{{valid_max_hours}}>}, "confidence": <float 0..1>, "rationale": "<string>"}`
- `MARKET`: `{"reference_price": <float>, "action": "MARKET", "order": {"side": "long"|"short", "stop_loss": <float>, "take_profit": <float>}, "confidence": <float 0..1>, "rationale": "<string>"}`
