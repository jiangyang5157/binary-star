# Hard Gate — eth-fut-fund-short-pct90-thr85-atr60-s2.5-t8-max20

- verdict: **PASS**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 51401

| metric | standard | no-timeout |
|---|---:|---:|
| n | 43 | 33 |
| net_r | 32.289 | 56.277 |
| net_r_before_interest | 33.585 | 58.253 |
| avg_r | 0.751 | 1.705 |
| win_rate | 0.3488 | 0.3333 |
| pf | 2.085410273305297 | 3.3056982724313304 |
| max_dd_r | -6.151638860212829 | -8.392956662989462 |
| timeout_n | 10 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0174 | 0.5913 |
| quarter_ratio | 0.571 | 0.714 |
| interest_drag_r | 1.297 | 1.976 |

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
