# Hard Gate — sol-breakout-short-ma2slope-all-n20-atr60-vr12-s5-t8

- verdict: **REJECT**
- symbol: SOLUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53953

| metric | standard | no-timeout |
|---|---:|---:|
| n | 136 | 59 |
| net_r | 20.573 | 40.55 |
| net_r_before_interest | 22.927 | 44.018 |
| avg_r | 0.151 | 0.687 |
| win_rate | 0.3529 | 0.2034 |
| pf | 1.2729895356440486 | 1.895385280810554 |
| max_dd_r | -18.865464946123502 | -16.86129500043964 |
| timeout_n | 56 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1396 | -0.0372 |
| quarter_ratio | 0.667 | 0.444 |
| interest_drag_r | 2.355 | 3.469 |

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
