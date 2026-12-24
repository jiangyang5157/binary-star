# XAUT range24 risk-overlay — pre-result analysis plan

> 2026-12-24. Research only; no live change.
> Written after generating the trade-time forecasts, before joining them to outcomes.

## Question

Can the `XAUTUSDT` `range24` forecast add economic value as a **risk-size overlay**
on the existing live strategy `xaut_pdva_short_r1`?

- No new entry logic; same 79 trades, same SL/TP/exits.
- Overlay scales the per-trade risk multiplier only; it cannot change side or direction.
- It must not add leverage or increase risk.

## Sample

- Frozen baseline replay: `research_audit.py` on the current XAUT release/params
  with 72h research horizon → 79 trades, net +37.867R (reproduced from the Gate report).
- Map each trade's decision timestamp to the latest completed 1h bar:
  `origin = floor(decision_ts / 1h) * 1h − 1h`.
- 74/79 trades have enough 1h context for `range24`; the first 5 (before the
  XAUT 1024h context is available) stay at baseline risk.
- Forecasts use existing `xaut_log_range24_1h_t1024_h24_v1` / `timesfm3_mlx_research`.
  Values `q10/q50/q90` are `(exp(x)−1)×100` of future24h high/low span.

## Pre-set overlay variants

The strategy plans a short with SL above and TP below. Let:

```text
risk_word       = |tp − sl| / entry × 100       # the full planned SL→TP corridor, %
forecast_range  = q50 of range24, in percent
```

### R1 — corridor-scaled de-risk (primary)

If the forecast median24h high-low span already exceeds the planned SL→TP corridor,
reduce size proportionally; never increase above baseline, never go below half:

```text
multiplier = clip(risk_word / forecast_range, 0.5, 1.0)
```

Rationale: the risk geometry was calibrated on ATR, not on predicted 24h path width.
This uses no fitted threshold on the outcome.

### R2 — top-quartile hard de-risk (exploratory, in-sample cut)

```text
multiplier = 0.5 if forecast_range >= 75th percentile of the 74 trade-time forecasts
             else 1.0
```

This cut is descriptive only (estimated from the same small sample), not a
deployable rule.

### C1 — ATR-only control

Apply the same top-quartile hard de-risk using **current ATR%** instead of the
TimesFM range forecast. ATR% is derived as `|sl − entry| / entry / 3.5 × 100`
(the strategy uses a 3.5×ATR stop). This tells us whether range24 adds anything
beyond a simpler volatility measure.

## Metrics

- same trades; `n` unchanged; win rate/exit reasons unchanged;
- net R in baseline-R units after applying each multiplier (`Σ multiplier×pnl_r`);
- average scaled R and `net_r_scaled / Σ multiplier` (PnL per unit risk taken);
- max drawdown of the scaled R curve and netR/|maxDD|;
- per-trade paired bootstrap 95% CI for the difference in scaled netR, and
  subperiod consistency (split columns present in the replay CSV);
- `n` of multipliers <1 and average multiplier.

These are exploratory economics; threshold choice is not validated. No Policy,
OrderIntent, or live risk change follows from this run.
