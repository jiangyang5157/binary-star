# Hard Gate — eth-fut-short-mr-hrsi70-atr60-s4-t6

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 42593

| metric | standard | no-timeout |
|---|---:|---:|
| n | 206 | 106 |
| net_r | -7.995 | 13.745 |
| net_r_before_interest | -4.241 | 18.866 |
| avg_r | -0.039 | 0.13 |
| win_rate | 0.335 | 0.1792 |
| pf | 0.9702194111567823 | 1.2044182199902582 |
| max_dd_r | -32.63133356811088 | -19.62705873294737 |
| timeout_n | 67 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2267 | -0.2623 |
| quarter_ratio | 0.5 | 0.625 |
| interest_drag_r | 3.754 | 5.121 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ❌ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- standard_net_r>0
- bootstrap_p05>min

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._
