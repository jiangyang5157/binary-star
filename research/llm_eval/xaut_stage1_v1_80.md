# LLM Strategy Offline Eval (stage1_v1_with_fc) — XAUTUSDT

## Light Gate Summary
- cutoffs scanned: `654` · raw hits: `252` · cooldown skipped: `88` · selected: **`164`** (25.1%)
- reasons: `{'fresh_macro_breakout': 21, 'fresh_macro_volume_surge': 84, 'near_prior_day_va': 40, 'positioning_extreme': 29, 'vol_expansion': 73}`

## Results (XAUTUSDT · timeout=72h)

- runs: `80` (ok `80` / invalid `0` / error `0`)
- decisions: **HOLD `19` (23.8%)** · **LIMIT `61` (76.2%)** (long `19` / short `42`)
- limit fills: **73.8%** · expired unfilled: `16` · live hard-guard pass: **18.0%** (blocked `50`: `{'fee_r_above_max': 50}`)
- tokens & cost: miss `1,423,150` / hit `61,440` / out `374,909` → **off-peak ¥2.92 / peak ¥5.85**

| view | n | net R | avg R | win | PF | maxDD R | fee R | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| counterfactual (all) | 45 | -24.115 | -0.536 | 28.9% | 0.45 | -27.25 | 20.00 | 14/31/0 |
| counterfactual (hard-guard) | 8 | 1.235 | 0.154 | 50.0% | 1.26 | -2.38 | 1.54 | 4/4/0 |
| 1-pos replay (raw) | 41 | -20.930 | -0.510 | 29.3% | 0.47 | -22.66 | 17.90 | 13/28/0 |
| 1-pos replay (hard-guard) | 8 | 1.235 | 0.154 | 50.0% | 1.26 | -2.38 | 1.54 | 4/4/0 |

| side | proposals | fill rate | n | net R | avg R | win | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| long | 19 | 73.7% | 14 | -13.357 | -0.954 | 14.3% | 0.19 |
| short | 42 | 73.8% | 31 | -10.758 | -0.347 | 35.5% | 0.61 |

- rationale citations: `levels_sr`=79, `volume_vp`=46, `timesfm_forecast`=43, `rsi_momentum`=42, `positioning`=42, `atr_volatility`=40, `ema_trend`=28, `prior_day_va`=20, `liquidation_est`=2
