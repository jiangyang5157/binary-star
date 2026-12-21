# Hard Gate — btc-choice-ma3-vp-poc-notrending

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53934

| metric | standard | no-timeout |
|---|---:|---:|
| n | 63 | 62 |
| net_r | 34.263 | 34.657 |
| net_r_before_interest | 36.198 | 36.869 |
| avg_r | 0.544 | 0.559 |
| win_rate | 0.3016 | 0.2742 |
| pf | 1.6404995930776936 | 1.641599003061959 |
| max_dd_r | -10.959056726455719 | -10.959056726455719 |
| timeout_n | 3 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0721 | -0.0804 |
| quarter_ratio | 0.75 | 0.75 |
| interest_drag_r | 1.935 | 2.211 |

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
