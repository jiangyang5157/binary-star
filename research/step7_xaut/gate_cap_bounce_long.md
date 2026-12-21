# Hard Gate — xaut-step7-cap-bounce-long

- verdict: **REJECT**
- symbol: XAUTUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: —

| metric | standard | no-timeout |
|---|---:|---:|
| n | 32 | 32 |
| net_r | 6.313 | 6.11 |
| net_r_before_interest | 7.208 | 7.075 |
| avg_r | 0.197 | 0.191 |
| win_rate | 0.5938 | 0.5625 |
| pf | 1.508389430233804 | 1.4330973162162999 |
| max_dd_r | -4.728366854691156 | -4.7283668546911555 |
| timeout_n | 4 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1559 | -0.1884 |
| quarter_ratio | 0.667 | 1.0 |
| interest_drag_r | 0.896 | 0.965 |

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
