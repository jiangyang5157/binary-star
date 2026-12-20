# Hard Gate — xaut-trend-3r

- verdict: **REJECT**
- symbol: XAUTUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31692

| metric | standard | no-timeout |
|---|---:|---:|
| n | 57 | 41 |
| net_r | 1.263 | 6.203 |
| net_r_before_interest | 4.126 | 8.988 |
| avg_r | 0.022 | 0.151 |
| win_rate | 0.4561 | 0.3659 |
| pf | 1.116405821489005 | 1.2859166031053764 |
| max_dd_r | -14.508399830736945 | -12.354344689308247 |
| timeout_n | 16 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2974 | -0.338 |
| quarter_ratio | 0.667 | 0.667 |
| interest_drag_r | 2.863 | 2.785 |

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
