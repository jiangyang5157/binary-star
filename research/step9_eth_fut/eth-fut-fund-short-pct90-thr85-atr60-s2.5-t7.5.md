# Hard Gate — eth-fut-fund-short-pct90-thr85-atr60-s2.5-t7.5

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 51397

| metric | standard | no-timeout |
|---|---:|---:|
| n | 44 | 35 |
| net_r | 32.201 | 48.926 |
| net_r_before_interest | 33.507 | 50.894 |
| avg_r | 0.732 | 1.398 |
| win_rate | 0.3636 | 0.3143 |
| pf | 2.1235703547283697 | 2.8627222372970724 |
| max_dd_r | -6.151638860212829 | -8.407587630772294 |
| timeout_n | 12 | 0 |
| tp_fail | 1 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0563 | 0.4349 |
| quarter_ratio | 0.5 | 0.625 |
| interest_drag_r | 1.307 | 1.968 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ✅ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ❌ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- tp_exceedance==0

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._
