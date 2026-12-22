# Hard Gate — btc-pdva-ma2px55-nyoverlap-atr40-s3.5-t3

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53941

| metric | standard | no-timeout |
|---|---:|---:|
| n | 35 | 34 |
| net_r | 17.624 | 16.685 |
| net_r_before_interest | 18.549 | 17.925 |
| avg_r | 0.504 | 0.491 |
| win_rate | 0.4857 | 0.4118 |
| pf | 2.0345927677598863 | 1.8063944393446598 |
| max_dd_r | -5.002033584164893 | -5.996150360809532 |
| timeout_n | 10 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0226 | -0.0893 |
| quarter_ratio | 1.0 | 0.875 |
| interest_drag_r | 0.925 | 1.24 |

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
