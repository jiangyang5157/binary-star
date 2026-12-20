# Step5 — BTC 720d strategy reset

- `build_features.py` → `data/btc_720d_features.pkl` (local, ignored; Observation-derived features for 69,398 obs).
- `lab.py` — fast research simulator (next-open market / limit-with-pending, one-position, SL-first, gap/slip, 48h, fee 0.075%).
- `explore*.py` — diagnosis/hypothesis exploration (results in `data/explore*_results.csv`).
- `strategies/trend_pullback_limit.py` — production-shaped sequence strategy for research audit.
- `configs/btc_trend_pullback_limit_trending.yaml` — current trend asset (limit at EMA21, 2.5 ATR, 6R, macro_trending; 72h research/audit horizon single-sourced in release; live no timeout).
- `reports/btc-trend-pullback-limit.md` — trend asset report.
- All research only; no live binding/orders.

- `reports/mean-reversion-negative.md` — mean-reversion families tested; no high-win/small-R asset; CVD short asset archived.
- `walkforward.py` — expanding-window walk-forward checks for the trend-pullback family; added walk-forward section to the trend report.
- **ARCHIVED**: `archive/cvd-divergence-short/` — short-only CVD divergence/exhaustion (n63 +21.996R, PF1.59, DD−8.94); archived by user; not active, not productionized. **Active candidate: BTC Trend Pullback Limit only.**
- `reports/btc-timeout-sensitivity.md` — exact 24h-multiple timeout sweep; 72h best balance; post-hoc caveat; research/audit vs live timeout semantics.
