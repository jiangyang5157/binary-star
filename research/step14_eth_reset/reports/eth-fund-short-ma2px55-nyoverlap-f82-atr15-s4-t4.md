# Hard Gate — eth-fund-short-ma2px55-nyoverlap-f82-atr15-s4-t4

- verdict: **PASS**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53951

| metric | standard | no-timeout |
|---|---:|---:|
| n | 37 | 34 |
| net_r | 30.878 | 30.738 |
| net_r_before_interest | 31.732 | 31.806 |
| avg_r | 0.835 | 0.904 |
| win_rate | 0.5135 | 0.4118 |
| pf | 2.872408786325474 | 2.467363180175887 |
| max_dd_r | -5.491523430242033 | -6.696692935199582 |
| timeout_n | 11 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.2744 | 0.1932 |
| quarter_ratio | 0.625 | 0.625 |
| interest_drag_r | 0.854 | 1.068 |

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
