# Hard Gate — eth-fut-fund-short-pct90-thr85-atr60-s2.5-t7

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 51398

| metric | standard | no-timeout |
|---|---:|---:|
| n | 44 | 34 |
| net_r | 29.327 | 52.98 |
| net_r_before_interest | 30.629 | 54.54 |
| avg_r | 0.667 | 1.558 |
| win_rate | 0.3636 | 0.3529 |
| pf | 2.027064920350651 | 3.175563403099472 |
| max_dd_r | -6.151638860212829 | -7.387582184477548 |
| timeout_n | 12 | 0 |
| tp_fail | 1 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0196 | 0.6114 |
| quarter_ratio | 0.5 | 0.625 |
| interest_drag_r | 1.302 | 1.56 |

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
