# Hard Gate — eth-fut-short-rsi60-atr40-s2.5-t8

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 42587

| metric | standard | no-timeout |
|---|---:|---:|
| n | 172 | 114 |
| net_r | 12.148 | 24.086 |
| net_r_before_interest | 15.234 | 28.031 |
| avg_r | 0.071 | 0.211 |
| win_rate | 0.2093 | 0.1579 |
| pf | 1.1004807879806964 | 1.2599334151956938 |
| max_dd_r | -20.26870630232954 | -20.24930063741923 |
| timeout_n | 22 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2548 | -0.2533 |
| quarter_ratio | 0.75 | 0.625 |
| interest_drag_r | 3.086 | 3.945 |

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
