# Hard Gate — btc-pdva-ma2px55-nyoverlap-atr60-s3.5-t3

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53943

| metric | standard | no-timeout |
|---|---:|---:|
| n | 31 | 30 |
| net_r | 14.844 | 17.395 |
| net_r_before_interest | 15.766 | 18.661 |
| avg_r | 0.479 | 0.58 |
| win_rate | 0.4839 | 0.4333 |
| pf | 2.0423821351516454 | 1.994958955753946 |
| max_dd_r | -3.3523364730796175 | -4.8628003450485 |
| timeout_n | 11 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0005 | -0.0654 |
| quarter_ratio | 0.875 | 0.875 |
| interest_drag_r | 0.922 | 1.266 |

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
