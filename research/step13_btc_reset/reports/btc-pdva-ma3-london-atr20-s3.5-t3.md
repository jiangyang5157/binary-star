# Hard Gate — btc-pdva-ma3-london-atr20-s3.5-t3

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53944

| metric | standard | no-timeout |
|---|---:|---:|
| n | 42 | 38 |
| net_r | 15.637 | 11.885 |
| net_r_before_interest | 16.724 | 13.185 |
| avg_r | 0.372 | 0.313 |
| win_rate | 0.4762 | 0.3684 |
| pf | 1.695207072031995 | 1.4893702916625542 |
| max_dd_r | -6.833449361183124 | -6.986437516613474 |
| timeout_n | 9 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0731 | -0.2082 |
| quarter_ratio | 0.556 | 0.444 |
| interest_drag_r | 1.087 | 1.3 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ❌ |
| quarter_positive_ratio>=min | ❌ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- bootstrap_p05>min
- quarter_positive_ratio>=min

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._
