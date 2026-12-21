# Hard Gate — eth-short-s5-t3-atr60-rsi60

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31964

| metric | standard | no-timeout |
|---|---:|---:|
| n | 96 | 62 |
| net_r | 13.705 | 16.417 |
| net_r_before_interest | 15.293 | 18.384 |
| avg_r | 0.143 | 0.265 |
| win_rate | 0.4271 | 0.3387 |
| pf | 1.2915010562398124 | 1.4233003910171917 |
| max_dd_r | -10.299687918363158 | -7.649749236940295 |
| timeout_n | 33 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1024 | -0.1212 |
| quarter_ratio | 0.75 | 0.75 |
| interest_drag_r | 1.589 | 1.967 |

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
