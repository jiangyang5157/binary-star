# Hard Gate — eth-short-s5.0-t4.0-atr60

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31954

| metric | standard | no-timeout |
|---|---:|---:|
| n | 94 | 56 |
| net_r | 24.374 | 28.383 |
| net_r_before_interest | 26.025 | 30.603 |
| avg_r | 0.259 | 0.507 |
| win_rate | 0.4362 | 0.3214 |
| pf | 1.5171719428891586 | 1.7593068357310397 |
| max_dd_r | -9.299687918363153 | -7.649749236940295 |
| timeout_n | 37 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0353 | -0.021 |
| quarter_ratio | 0.75 | 0.75 |
| interest_drag_r | 1.652 | 2.22 |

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
