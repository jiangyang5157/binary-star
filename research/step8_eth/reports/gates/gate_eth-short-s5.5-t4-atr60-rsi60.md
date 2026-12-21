# Hard Gate — eth-short-s5.5-t4-atr60-rsi60

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31967

| metric | standard | no-timeout |
|---|---:|---:|
| n | 90 | 50 |
| net_r | 15.983 | 24.929 |
| net_r_before_interest | 17.551 | 27.204 |
| avg_r | 0.178 | 0.499 |
| win_rate | 0.4333 | 0.32 |
| pf | 1.3646327481583258 | 1.7580049014385433 |
| max_dd_r | -9.27671213761154 | -7.590679183224676 |
| timeout_n | 37 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.0955 | -0.0041 |
| quarter_ratio | 0.75 | 0.75 |
| interest_drag_r | 1.569 | 2.275 |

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
