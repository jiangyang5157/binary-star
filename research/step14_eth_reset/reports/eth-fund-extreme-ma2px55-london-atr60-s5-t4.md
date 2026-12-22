# Hard Gate — eth-fund-extreme-ma2px55-london-atr60-s5-t4

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 53948

| metric | standard | no-timeout |
|---|---:|---:|
| n | 64 | 49 |
| net_r | 19.215 | 15.149 |
| net_r_before_interest | 20.358 | 17.166 |
| avg_r | 0.3 | 0.309 |
| win_rate | 0.4062 | 0.2857 |
| pf | 1.555555931728425 | 1.4636838550523394 |
| max_dd_r | -6.549199220914195 | -8.381655745782849 |
| timeout_n | 22 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0379 | -0.1895 |
| quarter_ratio | 0.875 | 0.625 |
| interest_drag_r | 1.143 | 2.017 |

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
