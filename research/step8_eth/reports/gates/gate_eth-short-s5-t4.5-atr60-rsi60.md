# Hard Gate — eth-short-s5-t4.5-atr60-rsi60

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31966

| metric | standard | no-timeout |
|---|---:|---:|
| n | 92 | 52 |
| net_r | 21.676 | 25.004 |
| net_r_before_interest | 23.352 | 27.326 |
| avg_r | 0.236 | 0.481 |
| win_rate | 0.4239 | 0.2885 |
| pf | 1.4603008724242423 | 1.6968614388599434 |
| max_dd_r | -9.204447454741203 | -9.43208800380134 |
| timeout_n | 37 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0708 | -0.0518 |
| quarter_ratio | 0.75 | 0.75 |
| interest_drag_r | 1.677 | 2.322 |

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
