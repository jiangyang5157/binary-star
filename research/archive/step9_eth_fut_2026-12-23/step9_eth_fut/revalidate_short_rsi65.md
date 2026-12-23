# Hard Gate — eth-fut-revalidate-short-rsi65

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 42585

| metric | standard | no-timeout |
|---|---:|---:|
| n | 114 | 84 |
| net_r | 2.366 | 34.64 |
| net_r_before_interest | 4.476 | 37.59 |
| avg_r | 0.021 | 0.412 |
| win_rate | 0.2193 | 0.1786 |
| pf | 1.0453622041723287 | 1.4885400538494828 |
| max_dd_r | -16.093682497533607 | -14.564795717256674 |
| timeout_n | 19 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.3305 | -0.1971 |
| quarter_ratio | 0.5 | 0.625 |
| interest_drag_r | 2.11 | 2.95 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- bootstrap_p05>min

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._
