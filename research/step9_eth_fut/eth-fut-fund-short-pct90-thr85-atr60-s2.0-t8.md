# Hard Gate — eth-fut-fund-short-pct90-thr85-atr60-s2.0-t8

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 51399

| metric | standard | no-timeout |
|---|---:|---:|
| n | 49 | 43 |
| net_r | 42.876 | 43.173 |
| net_r_before_interest | 44.33 | 45.379 |
| avg_r | 0.875 | 1.004 |
| win_rate | 0.3469 | 0.2558 |
| pf | 2.22348745890361 | 2.220846661818643 |
| max_dd_r | -7.126056824118882 | -8.698020315590124 |
| timeout_n | 10 | 0 |
| tp_fail | 1 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.1396 | 0.177 |
| quarter_ratio | 0.625 | 0.625 |
| interest_drag_r | 1.455 | 2.206 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ✅ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ❌ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- tp_exceedance==0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._
