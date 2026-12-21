# Hard Gate — eth-short-mr-hrsi70-atr60-s4-t6

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31963

| metric | standard | no-timeout |
|---|---:|---:|
| n | 204 | 109 |
| net_r | -2.363 | 11.64 |
| net_r_before_interest | 1.5 | 16.928 |
| avg_r | -0.012 | 0.107 |
| win_rate | 0.3284 | 0.1743 |
| pf | 1.01053573178247 | 1.1766768600276978 |
| max_dd_r | -31.349870307349782 | -22.81109107100588 |
| timeout_n | 66 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2007 | -0.2815 |
| quarter_ratio | 0.5 | 0.625 |
| interest_drag_r | 3.863 | 5.288 |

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
