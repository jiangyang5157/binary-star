# Hard Gate — eth-fund-ma2-nyoverlap-f82-atr25-s5-t6

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53949

| metric | standard | no-timeout |
|---|---:|---:|
| n | 81 | 47 |
| net_r | 24.873 | 29.405 |
| net_r_before_interest | 26.617 | 32.555 |
| avg_r | 0.307 | 0.626 |
| win_rate | 0.4568 | 0.2553 |
| pf | 1.6482168220798976 | 1.8781865123136787 |
| max_dd_r | -9.38401476572611 | -7.4522021723829415 |
| timeout_n | 41 | 0 |
| tp_fail | 1 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0182 | -0.0881 |
| quarter_ratio | 0.875 | 0.875 |
| interest_drag_r | 1.743 | 3.15 |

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
