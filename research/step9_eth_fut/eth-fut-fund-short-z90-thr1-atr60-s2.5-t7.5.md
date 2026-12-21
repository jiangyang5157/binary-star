# Hard Gate — eth-fut-fund-short-z90-thr1-atr60-s2.5-t7.5

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 51400

| metric | standard | no-timeout |
|---|---:|---:|
| n | 50 | 47 |
| net_r | 35.362 | 52.268 |
| net_r_before_interest | 36.532 | 53.72 |
| avg_r | 0.707 | 1.112 |
| win_rate | 0.32 | 0.2766 |
| pf | 1.993513252628118 | 2.3861189407079553 |
| max_dd_r | -8.011327110449095 | -9.35332033750705 |
| timeout_n | 10 | 0 |
| tp_fail | 1 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0499 | 0.2407 |
| quarter_ratio | 0.625 | 0.625 |
| interest_drag_r | 1.17 | 1.453 |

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
