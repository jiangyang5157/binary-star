# Hard Gate — eth-short-s5-t4-atr60-rsi50

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31959

| metric | standard | no-timeout |
|---|---:|---:|
| n | 138 | 87 |
| net_r | 7.542 | 5.322 |
| net_r_before_interest | 9.703 | 7.79 |
| avg_r | 0.055 | 0.061 |
| win_rate | 0.3406 | 0.2299 |
| pf | 1.1140001563697173 | 1.1097412538981148 |
| max_dd_r | -13.911117028838405 | -16.958415269974218 |
| timeout_n | 46 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1762 | -0.2866 |
| quarter_ratio | 0.75 | 0.5 |
| interest_drag_r | 2.161 | 2.468 |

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
