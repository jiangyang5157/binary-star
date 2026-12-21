# Hard Gate — eth-short-s5-t3.5-atr60-rsi60

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31965

| metric | standard | no-timeout |
|---|---:|---:|
| n | 96 | 62 |
| net_r | 18.941 | 22.343 |
| net_r_before_interest | 20.563 | 24.367 |
| avg_r | 0.197 | 0.36 |
| win_rate | 0.4271 | 0.3226 |
| pf | 1.3923513556279536 | 1.547834805654072 |
| max_dd_r | -9.799687918363158 | -7.649749236940295 |
| timeout_n | 35 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0637 | -0.0722 |
| quarter_ratio | 0.75 | 0.75 |
| interest_drag_r | 1.622 | 2.024 |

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
