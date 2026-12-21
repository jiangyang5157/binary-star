# Hard Gate — eth-align-fast

- verdict: **PASS**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53932

| metric | standard | no-timeout |
|---|---:|---:|
| n | 57 | 49 |
| net_r | 37.775 | 56.733 |
| net_r_before_interest | 39.235 | 58.698 |
| avg_r | 0.663 | 1.158 |
| win_rate | 0.3158 | 0.2653 |
| pf | 1.9217273565220039 | 2.457523442809188 |
| max_dd_r | -8.88179348839842 | -9.787057261681394 |
| timeout_n | 11 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0264 | 0.2714 |
| quarter_ratio | 0.5 | 0.625 |
| interest_drag_r | 1.46 | 1.965 |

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
