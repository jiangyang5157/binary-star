# config/strategies

## Current live-bound releases (2026-12-24)

- `btc_pdva_r1.yaml` — BTC `btc_pdva` (long+short); current live binding, priority 10.
- `xaut_pdva_short_r1.yaml` — XAUT `xaut_pdva_short` (short-only); current live binding, priority 10.

These are the only releases bound in `config/strategy_decision.yaml`. Old releases (`ema_adx_band_btc_v1`, `ema_macro_trend_xaut_v1`, `btc_trend_pullback_limit_r1`, `xaut_trend_pullback_short_r1`, `xaut_val_reclaim_long_r1`, `eth_funding_short_r1`, etc.) are historical/archive only unless re-bound explicitly.
ETH live binding is removed (2026-12-24): `eth_fund_short_r1.yaml` and the older ETH
releases remain archived for research only, not live-bound. Live symbols are BTCUSDT
and XAUTUSDT only.

## Release contract

- Each release declares `order_types` / `default_order_type`; current live releases use `market`.
- `strategy_decision` / `portfolio_decision` read these only via `config/strategy_decision.yaml`.
- Execution routes strictly by each `OrderIntent`; it does not auto-pick market vs limit.

## Related

- Review and current risks: [`docs/reviews/full-project-code-review-2026-12-23.md`](../../docs/reviews/full-project-code-review-2026-12-23.md)
- Data/state cleanup: [`docs/reviews/state-integrity-and-root-unification-2026-12-23.md`](../../docs/reviews/state-integrity-and-root-unification-2026-12-23.md)
