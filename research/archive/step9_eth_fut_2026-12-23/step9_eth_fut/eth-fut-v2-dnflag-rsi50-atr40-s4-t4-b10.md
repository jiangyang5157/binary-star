# Hard Gate — eth-fut-v2-dnflag-rsi50-atr40-s4-t4-b10

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 42592

| metric | standard | no-timeout |
|---|---:|---:|
| n | 205 | 123 |
| net_r | 3.802 | 35.834 |
| net_r_before_interest | 7.497 | 40.125 |
| avg_r | 0.019 | 0.291 |
| win_rate | 0.3268 | 0.2846 |
| pf | 1.0536532630760556 | 1.4228847631619919 |
| max_dd_r | -18.947965256572477 | -18.891292971936366 |
| timeout_n | 51 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1755 | -0.0318 |
| quarter_ratio | 0.5 | 0.875 |
| interest_drag_r | 3.695 | 4.291 |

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
