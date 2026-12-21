# Hard Gate — eth-fut-fund-short-pct90-thr85-atr60-s2.5-t8

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 51395

| metric | standard | no-timeout |
|---|---:|---:|
| n | 44 | 35 |
| net_r | 35.061 | 54.197 |
| net_r_before_interest | 36.385 | 56.21 |
| avg_r | 0.797 | 1.548 |
| win_rate | 0.3636 | 0.3143 |
| pf | 2.220075789106088 | 3.0584173313477008 |
| max_dd_r | -6.151638860212829 | -8.392956662989462 |
| timeout_n | 12 | 0 |
| tp_fail | 1 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0923 | 0.5306 |
| quarter_ratio | 0.5 | 0.625 |
| interest_drag_r | 1.325 | 2.013 |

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
