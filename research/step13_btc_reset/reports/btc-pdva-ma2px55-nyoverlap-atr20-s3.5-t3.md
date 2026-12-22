# Hard Gate — btc-pdva-ma2px55-nyoverlap-atr20-s3.5-t3

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53942

| metric | standard | no-timeout |
|---|---:|---:|
| n | 42 | 41 |
| net_r | 18.769 | 16.145 |
| net_r_before_interest | 19.825 | 17.55 |
| avg_r | 0.447 | 0.394 |
| win_rate | 0.4762 | 0.3902 |
| pf | 1.8691543390133407 | 1.6206396174621136 |
| max_dd_r | -6.263907234437781 | -9.033984924123283 |
| timeout_n | 11 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0014 | -0.0947 |
| quarter_ratio | 0.875 | 0.875 |
| interest_drag_r | 1.056 | 1.404 |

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
