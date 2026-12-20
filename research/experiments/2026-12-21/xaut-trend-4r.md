# Hard Gate — xaut-trend-4r

- verdict: **REJECT**
- symbol: XAUTUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31690

| metric | standard | no-timeout |
|---|---:|---:|
| n | 52 | 25 |
| net_r | 4.81 | 9.37 |
| net_r_before_interest | 7.712 | 12.574 |
| avg_r | 0.093 | 0.375 |
| win_rate | 0.4423 | 0.36 |
| pf | 1.2310366466817864 | 1.6332151246088966 |
| max_dd_r | -12.505127079481875 | -11.245887910588028 |
| timeout_n | 16 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.3043 | -0.3672 |
| quarter_ratio | 0.667 | 1.0 |
| interest_drag_r | 2.902 | 3.204 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ❌ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- n>=min_n
- bootstrap_p05>min

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._
