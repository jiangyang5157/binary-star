# Hard Gate — eth-fut-fund-short-z90-thr1-atr60-s2.5-t8-max20

- verdict: **PASS**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 51402

| metric | standard | no-timeout |
|---|---:|---:|
| n | 49 | 44 |
| net_r | 32.567 | 52.729 |
| net_r_before_interest | 33.788 | 54.249 |
| avg_r | 0.665 | 1.198 |
| win_rate | 0.3061 | 0.2727 |
| pf | 1.8923766818956596 | 2.478001836440449 |
| max_dd_r | -8.011327110449104 | -8.868379498333027 |
| timeout_n | 9 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.018 | 0.2173 |
| quarter_ratio | 0.714 | 0.714 |
| interest_drag_r | 1.22 | 1.519 |

## Criteria

| criterion | pass |
|---|---|
| no_timeout_net_r>0 | ✅ |
| standard_net_r>0 | ✅ |
| n>=min_n | ✅ |
| bootstrap_p05>min | ✅ |
| quarter_positive_ratio>=min | ✅ |
| tp_exceedance==0 | ✅ |
| sl_exceedance==0 | ✅ |
| interest:net_r>0 | ✅ |

## Reject reasons

- none

_Research hard gate; no LLM; no live; deterministic. Interest is a sensitivity estimate, not booked PnL._
