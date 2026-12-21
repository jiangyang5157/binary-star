# Hard Gate — btc-align-fast

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53930

| metric | standard | no-timeout |
|---|---:|---:|
| n | 63 | 62 |
| net_r | 34.071 | 34.273 |
| net_r_before_interest | 36.136 | 36.63 |
| avg_r | 0.541 | 0.553 |
| win_rate | 0.2857 | 0.2742 |
| pf | 1.643413911661421 | 1.638379642800212 |
| max_dd_r | -14.773071171194514 | -14.773071171194514 |
| timeout_n | 3 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0328 | -0.0926 |
| quarter_ratio | 0.875 | 0.625 |
| interest_drag_r | 2.065 | 2.358 |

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
