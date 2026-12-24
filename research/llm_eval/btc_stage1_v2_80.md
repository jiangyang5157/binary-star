# LLM Strategy Offline Eval (stage1_v2_with_fc) — BTCUSDT

## Light Gate Summary
- cutoffs scanned: `654` · raw hits: `232` · cooldown skipped: `70` · selected: **`162`** (24.8%)
- reasons: `{'fresh_macro_breakout': 18, 'fresh_macro_volume_surge': 77, 'near_prior_day_va': 55, 'positioning_extreme': 21, 'vol_expansion': 53}`

## Results (BTCUSDT · timeout=72h)

- runs: `80` (ok `80` / invalid `0` / error `0`)
- decisions: **HOLD `48` (60.0%)** · **LIMIT `32` (40.0%)** (long `4` / short `28`)
- limit fills: **46.9%** · expired unfilled: `17` · live hard-guard pass: **100.0%** (blocked `0`: `{}`)
- tokens & cost: miss `1,440,703` / hit `68,608` / out `292,504` → **off-peak ¥2.61 / peak ¥5.22**

| view | n | net R | avg R | win | PF | maxDD R | fee R | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| counterfactual (all) | 15 | -3.454 | -0.230 | 26.7% | 0.69 | -6.63 | 1.95 | 4/10/1 |
| counterfactual (hard-guard) | 15 | -3.454 | -0.230 | 26.7% | 0.69 | -6.63 | 1.95 | 4/10/1 |
| 1-pos replay (raw) | 11 | -3.270 | -0.297 | 27.3% | 0.64 | -6.14 | 1.50 | 3/8/0 |
| 1-pos replay (hard-guard) | 11 | -3.270 | -0.297 | 27.3% | 0.64 | -6.14 | 1.50 | 3/8/0 |

| side | proposals | fill rate | n | net R | avg R | win | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| long | 4 | 25.0% | 1 | -1.149 | -1.149 | 0.0% | 0.00 |
| short | 28 | 50.0% | 14 | -2.305 | -0.165 | 28.6% | 0.77 |

- rationale citations: `levels_sr`=80, `atr_volatility`=53, `rsi_momentum`=52, `positioning`=38, `timesfm_forecast`=35, `volume_vp`=32, `ema_trend`=28, `prior_day_va`=20, `liquidation_est`=1
