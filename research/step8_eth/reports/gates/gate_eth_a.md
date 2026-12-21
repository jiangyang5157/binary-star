# Hard Gate — eth-trend-short-atr40-s2.5-t8

- verdict: **REJECT**
- symbol: ETHUSDT · standard=72.0h · borrow_apr=0.1
- n_trials after: 31953

| metric | standard | no-timeout |
|---|---:|---:|
| n | 171 | 118 |
| net_r | 31.882 | 41.757 |
| net_r_before_interest | 35.081 | 45.785 |
| avg_r | 0.186 | 0.354 |
| win_rate | 0.2164 | 0.1695 |
| pf | 1.2326571656606085 | 1.4121607174497601 |
| max_dd_r | -18.104978962398587 | -16.89779652185701 |
| timeout_n | 21 | 0 |
| tp_fail | 0 | 0 |
| sl_fail | 0 | 0 |
| bootstrap_p05 | -0.1696 | -0.1704 |
| quarter_ratio | 0.75 | 0.625 |
| interest_drag_r | 3.199 | 4.028 |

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
