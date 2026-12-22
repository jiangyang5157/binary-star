# Hard Gate — sol-breakout-short-ma3-all-n20-atr60-vr12-s5-t8

- verdict: **REJECT**
- symbol: SOLUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53955

| metric | standard | no-timeout |
|---|---:|---:|
| n | 140 | 60 |
| net_r | 19.273 | 39.476 |
| net_r_before_interest | 21.66 | 43.009 |
| avg_r | 0.138 | 0.658 |
| win_rate | 0.35 | 0.2 |
| pf | 1.2485140514859745 | 1.8572673551151506 |
| max_dd_r | -19.846208366313345 | -16.858012859028403 |
| timeout_n | 58 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1329 | -0.0627 |
| quarter_ratio | 0.667 | 0.444 |
| interest_drag_r | 2.386 | 3.534 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ❌ |
| tp_exceedance==0 | ❌ |
| sl_exceedance==0 | ❌ |
| interest:net_r>0 | ✅ |

## Reject reasons

- bootstrap_p05>min
- quarter_positive_ratio>=min
- tp_exceedance==0
- sl_exceedance==0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._
