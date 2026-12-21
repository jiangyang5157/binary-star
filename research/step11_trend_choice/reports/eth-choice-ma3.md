# Hard Gate — eth-choice-ma3

- verdict: **PASS**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53933

| metric | standard | no-timeout |
|---|---:|---:|
| n | 59 | 51 |
| net_r | 35.518 | 54.56 |
| net_r_before_interest | 37.024 | 56.56 |
| avg_r | 0.602 | 1.07 |
| win_rate | 0.3051 | 0.2549 |
| pf | 1.8281824919822247 | 2.333645769323254 |
| max_dd_r | -8.902186222625787 | -10.86252323896191 |
| timeout_n | 11 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0211 | 0.2229 |
| quarter_ratio | 0.5 | 0.625 |
| interest_drag_r | 1.506 | 2.0 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ✅ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- none

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._
