# Step6 — XAUT 254d strategy reset

- `build_features.py` → `data/xaut_features.pkl` (local, ignored); all canonical XAUT observations (24,414; 2026-04-09 → 2026-12-19).
- `lab.py` — XAUT fast research simulator (next-open market/limit, pending, one-position, SL-first, gap/slip, fee 0.075%, slip 1 USD).
- `explore_trend.py` — XAUT short/long trend exploration (~2,880 configs); `explore_mr.py` — long/short mean reversion; `explore5.py` etc.
- `strategies/xaut_trend_pullback_short.py` + `configs/xaut_trend_pullback_short.yaml` — active XAUT research asset (short-only trend-pullback, limit EMA21, 5ATR stop, 20R target, 72h research horizon).
- `reports/xaut-trend-pullback-short.md` — asset report; `reports/xaut-mean-reversion-negative.md` — negative evidence.
- All research only; no XAUT live binding change; no orders.
- `walkforward.py` — expanding walk-forward for XAUT Trend Pullback Short (fixed OOS n36 +28.25R PF2.01; WF-selected n35 +11.52R PF1.41; lab semantics).
- `reports/xaut-val-reclaim-long.md` — **mean-reversion long** asset (macro VAL reclaim): n45 +13.565R, PF1.49, DD−6.78; long-only.
- `reports/xaut-vah-rejection-short.md` — **mean-reversion short high-win** asset (macro VAH rejection in bullish_stack): n22 +5.164R, win63.6%, PF1.51, DD−4.21; short-only.

## Current XAUT assets

1. **Trend Pullback Short** (short-only trend) — n49 +32.724R, PF1.95, DD−11.06; WF fixed OOS n36 +28.25R PF2.01.
2. **VAL Reclaim Long** (long-only mean-reversion) — n45 +13.565R, PF1.49, DD−6.78.
3. **VAH Rejection Short** (short-only high-win mean-reversion) — n22 +5.164R, win63.6%, PF1.51, DD−4.21.

All research only; no XAUT live binding change.

## Production releases / XAUT live binding (2026-12-21)

- `src/pipeline/strategy_decision/xaut_trend_pullback_short.py`, `xaut_val_reclaim_long.py`; releases `config/strategies/xaut_trend_pullback_short_r1.yaml`, `xaut_val_reclaim_long_r1.yaml`.
- XAUT binding: trend short priority 10 + VAL reclaim long priority 20; max_positions=1/priority; VAH Rejection Short not bound.
- parity 2957/2957 and 559/559; tests 228; config_validate 0/0; no live start/orders; no position timeout live.
