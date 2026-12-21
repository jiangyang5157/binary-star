# Hard Gate — xaut-step7-ny-pdvah-short

- verdict: **REJECT**
- symbol: XAUTUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: —

| metric | standard | no-timeout |
|---|---:|---:|
| n | 60 | 49 |
| net_r | 2.93 | 17.896 |
| net_r_before_interest | 5.654 | 21.295 |
| avg_r | 0.049 | 0.365 |
| win_rate | 0.4 | 0.449 |
| pf | 1.1214890820907617 | 1.5788407627268024 |
| max_dd_r | -11.506354156039189 | -9.420156027079432 |
| timeout_n | 9 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.3391 | -0.0958 |
| quarter_ratio | 0.667 | 1.0 |
| interest_drag_r | 2.724 | 3.398 |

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
