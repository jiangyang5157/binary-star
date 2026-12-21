# Hard Gate — eth-fut-fund-short-z90-thr1-atr60-s2.5-t8

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 51396

| metric | standard | no-timeout |
|---|---:|---:|
| n | 50 | 45 |
| net_r | 35.344 | 51.71 |
| net_r_before_interest | 36.592 | 53.266 |
| avg_r | 0.707 | 1.149 |
| win_rate | 0.32 | 0.2667 |
| pf | 1.9960302271649886 | 2.4133938233755807 |
| max_dd_r | -8.011327110449095 | -8.868379498333027 |
| timeout_n | 11 | 0 |
| tp_fail | 1 | 1 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | 0.0433 | 0.1892 |
| quarter_ratio | 0.625 | 0.625 |
| interest_drag_r | 1.248 | 1.556 |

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
