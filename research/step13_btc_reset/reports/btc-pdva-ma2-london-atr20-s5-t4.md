# Hard Gate — btc-pdva-ma2-london-atr20-s5-t4

- verdict: **REJECT**
- symbol: BTCUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53940

| metric | standard | no-timeout |
|---|---:|---:|
| n | 118 | 87 |
| net_r | -0.325 | 39.3 |
| net_r_before_interest | 3.036 | 43.76 |
| avg_r | -0.003 | 0.452 |
| win_rate | 0.3559 | 0.3218 |
| pf | 1.0399443080968647 | 1.6749656975092584 |
| max_dd_r | -19.85198412755129 | -15.234305029077987 |
| timeout_n | 43 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.2468 | 0.054 |
| quarter_ratio | 0.333 | 0.889 |
| interest_drag_r | 3.361 | 4.459 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ❌ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ✅ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- standard_net_r>0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._
