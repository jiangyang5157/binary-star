# LLM Strategy TimesFM A/B — BTCUSDT

## Light Gate Summary
- cutoffs scanned: `654` · raw hits: `232` · cooldown skipped: `70` · selected: **`162`** (24.8%)
- reasons: `{'fresh_macro_breakout': 18, 'fresh_macro_volume_surge': 77, 'near_prior_day_va': 55, 'positioning_extreme': 21, 'vol_expansion': 53}`

## A: With TimesFM Forecast (BTCUSDT · timeout=72h)

- runs: `80` (ok `80` / invalid `0` / error `0`)
- decisions: **HOLD `22` (27.5%)** · **LIMIT `58` (72.5%)** (long `18` / short `40`)
- limit fills: **75.9%** · expired unfilled: `14` · live hard-guard pass: **62.1%** (blocked `22`: `{'fee_r_above_max': 22}`)
- tokens & cost: miss `1,433,199` / hit `59,392` / out `331,094` → **off-peak ¥2.76 / peak ¥5.52**

| view | n | net R | avg R | win | PF | maxDD R | fee R | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| counterfactual (all) | 44 | -0.561 | -0.013 | 43.2% | 0.98 | -12.66 | 10.10 | 19/25/0 |
| counterfactual (hard-guard) | 26 | 2.953 | 0.114 | 46.2% | 1.18 | -6.76 | 4.21 | 12/14/0 |
| 1-pos replay (raw) | 38 | -7.277 | -0.192 | 36.8% | 0.75 | -14.18 | 9.01 | 14/24/0 |
| 1-pos replay (hard-guard) | 23 | -1.381 | -0.060 | 39.1% | 0.92 | -8.28 | 3.78 | 9/14/0 |

| side | proposals | fill rate | n | net R | avg R | win | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| long | 18 | 83.3% | 15 | -1.875 | -0.125 | 40.0% | 0.83 |
| short | 40 | 72.5% | 29 | 1.313 | 0.045 | 44.8% | 1.07 |

- rationale citations: `levels_sr`=78, `timesfm_forecast`=50, `rsi_momentum`=46, `positioning`=37, `atr_volatility`=35, `volume_vp`=35, `ema_trend`=33, `prior_day_va`=14, `liquidation_est`=3

## B: Without TimesFM Forecast (BTCUSDT · timeout=72h)

- runs: `80` (ok `80` / invalid `0` / error `0`)
- decisions: **HOLD `15` (18.8%)** · **LIMIT `65` (81.2%)** (long `21` / short `44`)
- limit fills: **76.9%** · expired unfilled: `15` · live hard-guard pass: **47.7%** (blocked `34`: `{'fee_r_above_max': 34}`)
- tokens & cost: miss `1,342,182` / hit `61,440` / out `295,186` → **off-peak ¥2.52 / peak ¥5.05**

| view | n | net R | avg R | win | PF | maxDD R | fee R | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| counterfactual (all) | 50 | -17.156 | -0.343 | 34.0% | 0.61 | -21.32 | 16.06 | 17/33/0 |
| counterfactual (hard-guard) | 20 | -1.569 | -0.078 | 40.0% | 0.89 | -6.94 | 3.71 | 8/12/0 |
| 1-pos replay (raw) | 44 | -15.163 | -0.345 | 34.1% | 0.61 | -20.53 | 14.56 | 15/29/0 |
| 1-pos replay (hard-guard) | 17 | -1.029 | -0.060 | 41.2% | 0.91 | -6.12 | 3.20 | 7/10/0 |

| side | proposals | fill rate | n | net R | avg R | win | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| long | 21 | 85.7% | 18 | -12.860 | -0.714 | 22.2% | 0.31 |
| short | 44 | 72.7% | 32 | -4.296 | -0.134 | 40.6% | 0.83 |

- rationale citations: `levels_sr`=80, `rsi_momentum`=46, `volume_vp`=40, `positioning`=38, `ema_trend`=37, `atr_volatility`=33, `prior_day_va`=15, `liquidation_est`=3, `cross_asset`=2
