# Hard Gate — eth-short-s5-t5-atr60-rsi60

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31961

| metric | standard | no-timeout |
|---|---:|---:|
| n | 90 | 42 |
| net_r | 22.221 | 13.073 |
| net_r_before_interest | 23.93 | 15.398 |
| avg_r | 0.247 | 0.311 |
| win_rate | 0.4333 | 0.2381 |
| pf | 1.492045683646401 | 1.453119261897464 |
| max_dd_r | -9.394519698851813 | -12.586404274583543 |
| timeout_n | 40 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.064 | -0.3806 |
| quarter_ratio | 0.75 | 0.625 |
| interest_drag_r | 1.709 | 2.324 |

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
